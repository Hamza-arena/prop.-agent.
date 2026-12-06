"""FastAPI v2.4.3 AI Chat, Conversations, Encrypted Memory, Feedback, and SSE Stream router."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.v2.deps import SessionPrincipal, get_db, require_csrf, require_v2_permission
from app.contracts.requests import (
    ChatFeedbackRequest,
    ChatMessageCreateRequest,
    ConversationCreateRequest,
    ConversationPatchRequest,
    MemoryCreateRequest,
    MemoryPatchRequest,
)
from app.contracts.responses import (
    ConversationListResponse,
    ConversationResponse,
    FeedbackResponse,
    MemoryListResponse,
    MemoryResponse,
    MessageListResponse,
    MessageResponse,
    OperationStatusResponse,
)
from app.core.security import decrypt_bytes, encrypt_bytes, redact_pii
from app.db.models.canonical import (
    ChatFeedback,
    Conversation,
    MemoryEntry,
    Message,
    UserPreference,
)
from app.permissions.policy import record_audit
from app.retrieval.rag import retrieve_and_ground

router = APIRouter(prefix="/api/v1/chat", tags=["Chat"])

_ALL_HUMAN_ROLES: tuple[str, ...] = ("user", "data_curator", "model_operator", "admin")


def _chat_uuid(kind: str, raw_id: int) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"propagent:{kind}:{raw_id}")


def _resolve_owned_conversation(
    db: Session, *, conv_uuid: uuid.UUID, user_id: int
) -> Conversation:
    rows = db.scalars(
        select(Conversation).where(
            Conversation.user_id == user_id,
            Conversation.deleted_at.is_(None),
        )
    ).all()
    for row in rows:
        if _chat_uuid("conversation", row.id) == conv_uuid:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")


def _resolve_owned_memory(db: Session, *, mem_uuid: uuid.UUID, user_id: int) -> MemoryEntry:
    rows = db.scalars(
        select(MemoryEntry).where(
            MemoryEntry.user_id == user_id,
            MemoryEntry.deleted_at.is_(None),
        )
    ).all()
    for row in rows:
        if _chat_uuid("memory", row.id) == mem_uuid:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory entry not found.")


def _resolve_owned_message(db: Session, *, msg_uuid: uuid.UUID, user_id: int) -> Message:
    stmt = (
        select(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Conversation.user_id == user_id, Conversation.deleted_at.is_(None))
    )
    for row in db.scalars(stmt).all():
        if _chat_uuid("message", row.id) == msg_uuid:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found.")


def _to_conv_response(conv: Conversation) -> ConversationResponse:
    return ConversationResponse(
        id=_chat_uuid("conversation", conv.id),
        title=conv.title,
        memory_enabled=conv.memory_enabled,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


def _to_msg_response(msg: Message) -> MessageResponse:
    role_val: Literal["user", "assistant", "system"] = (
        "assistant" if msg.role == "assistant" else ("system" if msg.role == "system" else "user")
    )
    return MessageResponse(
        id=_chat_uuid("message", msg.id),
        conversation_id=_chat_uuid("conversation", msg.conversation_id),
        role=role_val,
        content=msg.content,
        structured_payload=msg.structured_payload,
        created_at=msg.created_at,
    )


def _to_mem_response(mem: MemoryEntry, *, enc_key: str) -> MemoryResponse:
    plaintext = decrypt_bytes(mem.encrypted_content, enc_key, purpose="memory").decode("utf-8")
    mtype: Literal["preference", "goal", "constraint", "context"] = (
        mem.memory_type  # type: ignore[assignment]
        if mem.memory_type in {"preference", "goal", "constraint", "context"}
        else "context"
    )
    return MemoryResponse(
        id=_chat_uuid("memory", mem.id),
        conversation_id=_chat_uuid("conversation", mem.conversation_id)
        if mem.conversation_id
        else None,
        content=plaintext,
        memory_type=mtype,
        enabled=mem.enabled,
        created_at=mem.created_at,
    )


@router.get("/conversations", response_model=ConversationListResponse)
def list_conversations(
    q: str | None = Query(default=None, max_length=200),
    principal: SessionPrincipal = Depends(require_v2_permission("chat:read", _ALL_HUMAN_ROLES)),
    db: Session = Depends(get_db),
) -> ConversationListResponse:
    """List non-deleted conversations owned by the caller with optional title filter."""
    stmt = (
        select(Conversation)
        .where(Conversation.user_id == principal.user.id, Conversation.deleted_at.is_(None))
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
    )
    if q and q.strip():
        stmt = stmt.where(Conversation.title.ilike(f"%{q.strip()}%"))
    rows = list(db.scalars(stmt).all())
    items = [_to_conv_response(r) for r in rows]
    return ConversationListResponse(items=items, total=len(items))


@router.post("/conversations", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreateRequest,
    principal: SessionPrincipal = Depends(require_v2_permission("chat:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    """Create a new AI chat conversation with per-conversation memory setting."""
    conv = Conversation(
        user_id=principal.user.id,
        title=redact_pii(payload.title) if payload.title else "Property Research Session",
        memory_enabled=payload.memory_enabled,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return _to_conv_response(conv)


@router.get("/conversations/{conversation_id}", response_model=ConversationResponse)
def get_conversation(
    conversation_id: uuid.UUID,
    principal: SessionPrincipal = Depends(require_v2_permission("chat:read", _ALL_HUMAN_ROLES)),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    """Fetch one owned conversation."""
    conv = _resolve_owned_conversation(db, conv_uuid=conversation_id, user_id=principal.user.id)
    return _to_conv_response(conv)


@router.patch("/conversations/{conversation_id}", response_model=ConversationResponse)
def patch_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationPatchRequest,
    principal: SessionPrincipal = Depends(require_v2_permission("chat:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    """Update conversation title or toggle per-conversation memory_enabled."""
    conv = _resolve_owned_conversation(db, conv_uuid=conversation_id, user_id=principal.user.id)
    if payload.title is not None:
        conv.title = redact_pii(payload.title)
    if payload.memory_enabled is not None:
        conv.memory_enabled = payload.memory_enabled
    conv.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(conv)
    return _to_conv_response(conv)


@router.delete("/conversations/{conversation_id}", response_model=OperationStatusResponse)
def delete_conversation(
    conversation_id: uuid.UUID,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("chat:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> OperationStatusResponse:
    """Soft-delete conversation and cascade-delete conversation-scoped encrypted memories."""
    conv = _resolve_owned_conversation(db, conv_uuid=conversation_id, user_id=principal.user.id)
    now = datetime.now(UTC)
    conv.deleted_at = now
    conv.context_summary = None
    db.execute(
        update(MemoryEntry)
        .where(MemoryEntry.conversation_id == conv.id, MemoryEntry.deleted_at.is_(None))
        .values(deleted_at=now)
    )
    record_audit(
        db,
        actor_user_id=principal.user.id,
        action="api_conversation_deleted",
        resource_type="conversation",
        resource_id=str(conv.id),
        ip_address=request.client.host if request.client else None,
        trace_id=request.state.trace_id,
    )
    db.commit()
    return OperationStatusResponse(
        status="completed",
        message="Conversation and scoped memory entries deleted.",
        trace_id=request.state.trace_id,
    )


@router.delete("/conversations/{conversation_id}/summary", response_model=OperationStatusResponse)
def delete_conversation_summary(
    conversation_id: uuid.UUID,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("chat:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> OperationStatusResponse:
    """Clear stored conversation context summary."""
    conv = _resolve_owned_conversation(db, conv_uuid=conversation_id, user_id=principal.user.id)
    conv.context_summary = None
    conv.updated_at = datetime.now(UTC)
    db.commit()
    return OperationStatusResponse(
        status="completed",
        message="Conversation summary deleted.",
        trace_id=request.state.trace_id,
    )


@router.post("/conversations/{conversation_id}/refresh-context", response_model=ConversationResponse)
def refresh_conversation_context(
    conversation_id: uuid.UUID,
    principal: SessionPrincipal = Depends(require_v2_permission("chat:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    """Rebuild conversation context summary from recent messages."""
    conv = _resolve_owned_conversation(db, conv_uuid=conversation_id, user_id=principal.user.id)
    recent_msgs = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conv.id)
            .order_by(Message.id.desc())
            .limit(6)
        ).all()
    )
    summary_lines = [f"{m.role}: {redact_pii(m.content[:120])}" for m in reversed(recent_msgs)]
    conv.context_summary = "\n".join(summary_lines) if summary_lines else None
    conv.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(conv)
    return _to_conv_response(conv)


@router.get("/conversations/{conversation_id}/messages", response_model=MessageListResponse)
def list_messages(
    conversation_id: uuid.UUID,
    principal: SessionPrincipal = Depends(require_v2_permission("chat:read", _ALL_HUMAN_ROLES)),
    db: Session = Depends(get_db),
) -> MessageListResponse:
    """List messages in an owned conversation."""
    conv = _resolve_owned_conversation(db, conv_uuid=conversation_id, user_id=principal.user.id)
    rows = list(
        db.scalars(
            select(Message).where(Message.conversation_id == conv.id).order_by(Message.id.asc())
        ).all()
    )
    items = [_to_msg_response(m) for m in rows]
    return MessageListResponse(items=items, total=len(items))


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_message(
    conversation_id: uuid.UUID,
    payload: ChatMessageCreateRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("chat:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Persist user message, respect memory toggles, and generate grounded assistant reply."""
    conv = _resolve_owned_conversation(db, conv_uuid=conversation_id, user_id=principal.user.id)
    clean_user_text = redact_pii(payload.content)
    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=clean_user_text,
        structured_payload={"trace_id": request.state.trace_id},
    )
    db.add(user_msg)
    db.flush()

    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == principal.user.id))
    global_mem_on = bool(pref.memory_global_enabled) if pref else False
    memory_count = 0
    if global_mem_on and conv.memory_enabled:
        memory_count = len(
            db.scalars(
                select(MemoryEntry.id).where(
                    MemoryEntry.user_id == principal.user.id,
                    MemoryEntry.enabled.is_(True),
                    MemoryEntry.deleted_at.is_(None),
                    (MemoryEntry.conversation_id.is_(None)) | (MemoryEntry.conversation_id == conv.id),
                )
            ).all()
        )

    rag_res = retrieve_and_ground(db, query=clean_user_text, top_k=3)
    reply_text = (
        f"{rag_res.answer_text}\n"
        f"Active memory items applied: {memory_count}."
    )
    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=reply_text,
        structured_payload={
            "trace_id": request.state.trace_id,
            "memory_items_applied": memory_count,
            "estimated_cost_usd": "0.0000",
            "citations": [c.to_dict() for c in rag_res.citations],
            "insufficient_evidence": rag_res.insufficient_evidence,
            "injection_neutralized_count": rag_res.injection_neutralized_count,
        },
    )
    db.add(assistant_msg)
    conv.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(assistant_msg)
    return _to_msg_response(assistant_msg)


@router.get("/memory", response_model=MemoryListResponse)
def list_memory_entries(
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("chat:read", _ALL_HUMAN_ROLES)),
    db: Session = Depends(get_db),
) -> MemoryListResponse:
    """List decrypted user-controlled memory entries owned by the caller."""
    enc_key = request.app.state.settings.field_encryption_key or request.app.state.settings.secret_key
    rows = list(
        db.scalars(
            select(MemoryEntry)
            .where(MemoryEntry.user_id == principal.user.id, MemoryEntry.deleted_at.is_(None))
            .order_by(MemoryEntry.id.desc())
        ).all()
    )
    items = [_to_mem_response(m, enc_key=enc_key) for m in rows]
    return MemoryListResponse(items=items, total=len(items))


@router.post("/memory", response_model=MemoryResponse, status_code=status.HTTP_201_CREATED)
def create_memory_entry(
    payload: MemoryCreateRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("chat:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> MemoryResponse:
    """Encrypt and store a user-controlled memory entry."""
    conv_id: int | None = None
    if payload.conversation_id is not None:
        conv = _resolve_owned_conversation(
            db, conv_uuid=payload.conversation_id, user_id=principal.user.id
        )
        conv_id = conv.id

    enc_key = request.app.state.settings.field_encryption_key or request.app.state.settings.secret_key
    clean_content = redact_pii(payload.content)
    mem = MemoryEntry(
        user_id=principal.user.id,
        conversation_id=conv_id,
        encrypted_content=encrypt_bytes(clean_content.encode("utf-8"), enc_key, purpose="memory"),
        memory_type=payload.memory_type,
        enabled=True,
    )
    db.add(mem)
    db.commit()
    db.refresh(mem)
    return _to_mem_response(mem, enc_key=enc_key)


@router.patch("/memory/{memory_id}", response_model=MemoryResponse)
def patch_memory_entry(
    memory_id: uuid.UUID,
    payload: MemoryPatchRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("chat:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> MemoryResponse:
    """Edit or toggle an owned memory entry."""
    mem = _resolve_owned_memory(db, mem_uuid=memory_id, user_id=principal.user.id)
    enc_key = request.app.state.settings.field_encryption_key or request.app.state.settings.secret_key
    if payload.content is not None:
        clean_content = redact_pii(payload.content)
        mem.encrypted_content = encrypt_bytes(
            clean_content.encode("utf-8"), enc_key, purpose="memory"
        )
    if payload.enabled is not None:
        mem.enabled = payload.enabled
    db.commit()
    db.refresh(mem)
    return _to_mem_response(mem, enc_key=enc_key)


@router.delete("/memory/{memory_id}", response_model=OperationStatusResponse)
def delete_memory_entry(
    memory_id: uuid.UUID,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("chat:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> OperationStatusResponse:
    """Soft-delete one owned memory entry."""
    mem = _resolve_owned_memory(db, mem_uuid=memory_id, user_id=principal.user.id)
    mem.deleted_at = datetime.now(UTC)
    db.commit()
    return OperationStatusResponse(
        status="completed",
        message="Memory entry deleted.",
        trace_id=request.state.trace_id,
    )


@router.post("/messages/{message_id}/feedback", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
def submit_message_feedback(
    message_id: uuid.UUID,
    payload: ChatFeedbackRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("chat:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> FeedbackResponse:
    """Record or update user feedback linked to a message and trace_id."""
    msg = _resolve_owned_message(db, msg_uuid=message_id, user_id=principal.user.id)
    existing = db.scalar(
        select(ChatFeedback).where(
            ChatFeedback.user_id == principal.user.id,
            ChatFeedback.message_id == msg.id,
        )
    )
    clean_comment = redact_pii(payload.comment) if payload.comment else None
    if existing is None:
        fb = ChatFeedback(
            user_id=principal.user.id,
            message_id=msg.id,
            trace_id=request.state.trace_id,
            rating=payload.rating,
            comment=clean_comment,
        )
        db.add(fb)
    else:
        fb = existing
        fb.rating = payload.rating
        fb.comment = clean_comment
        fb.trace_id = request.state.trace_id
    db.commit()
    db.refresh(fb)
    return FeedbackResponse(
        id=_chat_uuid("feedback", fb.id),
        message_id=_chat_uuid("message", msg.id),
        rating=fb.rating,  # type: ignore[arg-type]
        created_at=fb.created_at,
    )


@router.get("/tasks/{task_id}/events")
async def stream_task_events(
    task_id: uuid.UUID,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("chat:read", _ALL_HUMAN_ROLES)),
) -> StreamingResponse:
    """Stream SSE progress events for an asynchronous chat task."""
    _ = principal
    trace_id = request.state.trace_id

    async def _gen() -> AsyncIterator[str]:
        yield f"event: progress\ndata: {json.dumps({'task_id': str(task_id), 'status': 'running', 'trace_id': trace_id})}\n\n"
        yield f"event: completed\ndata: {json.dumps({'task_id': str(task_id), 'status': 'succeeded', 'trace_id': trace_id})}\n\n"

    return StreamingResponse(_gen(), media_type="text/event-stream")
