"""Phase 4 tests: AI Chat conversations, encrypted memory CRUD, toggles, cascade delete, feedback, SSE."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v2.deps import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from app.core.config import Settings
from app.db.base import Base
from app.db.models.auth import Role
from app.db.models.canonical import ChatFeedback, Conversation, MemoryEntry
from app.main import create_app
from app.permissions.registry import seed_roles_and_permissions


def _setup_app() -> tuple[TestClient, sessionmaker]:  # type: ignore[type-arg]
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    with factory() as db:
        seed_roles_and_permissions(db)
        if db.scalar(select(Role).where(Role.name == "system_service")) is None:
            db.add(Role(name="system_service", description="Internal service identity"))
        db.commit()

    app = create_app(
        Settings(
            app_env="test",
            secret_key="test-secret-key-at-least-32-characters-long",
            field_encryption_key="test-field-key-at-least-32-characters-long",
            database_url="sqlite:///:memory:",
            llm_provider="none",
        )
    )
    app.state.engine = engine
    return TestClient(app), factory


def _signup_and_headers(
    client: TestClient, *, email: str, display_name: str
) -> dict[str, str]:
    password = "VeryStrongPassword123!"
    r_up = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "password": password,
            "display_name": display_name,
        },
    )
    assert r_up.status_code == 201, r_up.text
    r_in = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert r_in.status_code == 200, r_in.text
    csrf = client.cookies.get(CSRF_COOKIE_NAME)
    assert csrf is not None
    return {CSRF_HEADER_NAME: csrf}


def test_conversations_messages_summary_and_cross_user_isolation() -> None:
    client, _ = _setup_app()
    headers_a = _signup_and_headers(client, email="buyer1@example.com", display_name="Buyer One")

    # Create two conversations (one with PII in title)
    c1 = client.post(
        "/api/v1/chat/conversations",
        json={"title": "DHA Phase 6 call 0300-1234567", "memory_enabled": True},
        headers=headers_a,
    )
    assert c1.status_code == 201, c1.text
    c1_data = c1.json()
    assert "0300-1234567" not in c1_data["title"]
    conv_id = c1_data["id"]

    c2 = client.post(
        "/api/v1/chat/conversations",
        json={"title": "Bahria Town Plot", "memory_enabled": False},
        headers=headers_a,
    )
    assert c2.status_code == 201

    # List & search filter
    listed = client.get("/api/v1/chat/conversations", params={"q": "Bahria"})
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["title"] == "Bahria Town Plot"

    # Post message & list messages
    m1 = client.post(
        f"/api/v1/chat/conversations/{conv_id}/messages",
        json={"content": "Find 10 marla house in DHA Phase 6 CNIC 35202-1234567-1"},
        headers=headers_a,
    )
    assert m1.status_code == 201, m1.text
    m1_data = m1.json()
    assert m1_data["role"] == "assistant"
    assert "35202-1234567-1" not in m1_data["content"]

    msgs = client.get(f"/api/v1/chat/conversations/{conv_id}/messages")
    assert msgs.status_code == 200
    assert msgs.json()["total"] == 2
    assert msgs.json()["items"][0]["role"] == "user"
    assert "35202-1234567-1" not in msgs.json()["items"][0]["content"]

    # Refresh context summary & delete summary
    ref = client.post(f"/api/v1/chat/conversations/{conv_id}/refresh-context", headers=headers_a)
    assert ref.status_code == 200
    del_sum = client.delete(f"/api/v1/chat/conversations/{conv_id}/summary", headers=headers_a)
    assert del_sum.status_code == 200
    assert del_sum.json()["status"] == "completed"

    # Cross-user isolation: another user gets 404
    _signup_and_headers(client, email="buyer2@example.com", display_name="Buyer Two")
    r_other = client.get(f"/api/v1/chat/conversations/{conv_id}")
    assert r_other.status_code == 404


def test_encrypted_memory_toggles_and_cascade_delete() -> None:
    client, factory = _setup_app()
    headers = _signup_and_headers(client, email="investor@example.com", display_name="Investor")

    # Create conversation with memory_enabled=True
    conv_res = client.post(
        "/api/v1/chat/conversations",
        json={"title": "Lahore Investment", "memory_enabled": True},
        headers=headers,
    )
    assert conv_res.status_code == 201
    conv_id = conv_res.json()["id"]

    # Create global and conversation-scoped memory entries (with PII)
    mem_global = client.post(
        "/api/v1/chat/memory",
        json={"content": "Budget 5 crore PKR, contact 0321-7654321", "memory_type": "preference"},
        headers=headers,
    )
    assert mem_global.status_code == 201, mem_global.text
    mem_global_id = mem_global.json()["id"]
    assert "0321-7654321" not in mem_global.json()["content"]

    mem_scoped = client.post(
        "/api/v1/chat/memory",
        json={
            "content": "Prefer DHA Phase 6 corner plot",
            "memory_type": "context",
            "conversation_id": conv_id,
        },
        headers=headers,
    )
    assert mem_scoped.status_code == 201
    mem_scoped_id = mem_scoped.json()["id"]

    # Verify DB stores encrypted bytes, not plaintext
    with factory() as db:
        rows = list(db.scalars(select(MemoryEntry)).all())
        assert len(rows) == 2
        for row in rows:
            assert b"Budget" not in row.encrypted_content
            assert b"DHA Phase 6" not in row.encrypted_content

    # By default memory_global_enabled is False -> 0 memory items applied
    msg_off = client.post(
        f"/api/v1/chat/conversations/{conv_id}/messages",
        json={"content": "What should I buy?"},
        headers=headers,
    )
    assert msg_off.status_code == 201
    assert "Active memory items applied: 0" in msg_off.json()["content"]

    # Enable global memory via /api/v1/users/preferences
    pref_on = client.patch(
        "/api/v1/users/preferences",
        json={"memory_global_enabled": True, "area_unit": "marla", "buyer_investor_mode": "investor"},
        headers=headers,
    )
    assert pref_on.status_code == 200
    assert pref_on.json()["memory_global_enabled"] is True

    msg_on = client.post(
        f"/api/v1/chat/conversations/{conv_id}/messages",
        json={"content": "Suggest plots now"},
        headers=headers,
    )
    assert msg_on.status_code == 201
    assert "Active memory items applied: 2" in msg_on.json()["content"]

    # Patch conversation to memory_enabled=False -> overrides global -> 0 items applied
    conv_off = client.patch(
        f"/api/v1/chat/conversations/{conv_id}",
        json={"memory_enabled": False},
        headers=headers,
    )
    assert conv_off.status_code == 200
    assert conv_off.json()["memory_enabled"] is False

    msg_conv_off = client.post(
        f"/api/v1/chat/conversations/{conv_id}/messages",
        json={"content": "Check again"},
        headers=headers,
    )
    assert msg_conv_off.status_code == 201
    assert "Active memory items applied: 0" in msg_conv_off.json()["content"]

    # Edit & list memory
    patched_mem = client.patch(
        f"/api/v1/chat/memory/{mem_global_id}",
        json={"content": "Updated budget 6 crore PKR", "enabled": True},
        headers=headers,
    )
    assert patched_mem.status_code == 200
    assert patched_mem.json()["content"] == "Updated budget 6 crore PKR"

    listed_mem = client.get("/api/v1/chat/memory")
    assert listed_mem.status_code == 200
    assert listed_mem.json()["total"] == 2

    # Cascade soft-delete on conversation delete: scoped memory deleted, global memory kept
    del_conv = client.delete(f"/api/v1/chat/conversations/{conv_id}", headers=headers)
    assert del_conv.status_code == 200
    assert del_conv.json()["status"] == "completed"

    listed_after = client.get("/api/v1/chat/memory")
    assert listed_after.status_code == 200
    assert listed_after.json()["total"] == 1
    assert listed_after.json()["items"][0]["id"] == mem_global_id
    assert listed_after.json()["items"][0]["id"] != mem_scoped_id

    with factory() as db:
        conv_row = db.scalar(select(Conversation))
        assert conv_row is not None
        assert conv_row.deleted_at is not None

    # Delete remaining global memory
    del_mem = client.delete(f"/api/v1/chat/memory/{mem_global_id}", headers=headers)
    assert del_mem.status_code == 200


def test_feedback_and_sse_task_stream() -> None:
    client, factory = _setup_app()
    headers = _signup_and_headers(client, email="fb@example.com", display_name="Feedback User")

    conv = client.post(
        "/api/v1/chat/conversations",
        json={"title": "Feedback Session"},
        headers=headers,
    ).json()
    msg = client.post(
        f"/api/v1/chat/conversations/{conv['id']}/messages",
        json={"content": "Estimate value"},
        headers=headers,
    ).json()

    fb = client.post(
        f"/api/v1/chat/messages/{msg['id']}/feedback",
        json={"rating": 1, "comment": "Helpful call 0300-9998887"},
        headers=headers,
    )
    assert fb.status_code == 201, fb.text
    assert fb.json()["rating"] == 1
    assert fb.json()["message_id"] == msg["id"]

    with factory() as db:
        row = db.scalar(select(ChatFeedback))
        assert row is not None
        assert row.trace_id
        assert row.comment is not None
        assert "0300-9998887" not in row.comment

    # SSE stream
    task_id = uuid.uuid4()
    sse = client.get(f"/api/v1/chat/tasks/{task_id}/events")
    assert sse.status_code == 200
    assert sse.headers["content-type"].startswith("text/event-stream")
    assert "event: progress" in sse.text
    assert "event: completed" in sse.text
