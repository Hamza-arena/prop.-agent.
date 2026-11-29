"""Tests for Phase 4 Inventory state machine, sold lock, and CRM encryption/scoping/audit."""

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.auth import AuditLog, Role, User
from app.db.models.crm import CustomerIdentity
from app.db.models.listings import DataSource, Property
from app.flask_app import create_flask_app
from app.permissions.registry import seed_roles_and_permissions
from app.services.crm import reveal_customer_identity
from app.services.inventory import (
    InvalidStatusTransitionError,
    SoldPropertyLockedError,
    ensure_property_editable,
    transition_property_status,
)


def test_inventory_state_machine_and_crm_encryption_scoping() -> None:
    db_url = "sqlite:///:memory:"
    engine = create_engine(
        db_url, connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    import app.flask_app as fa

    orig_factory = fa.get_session_factory
    fa.get_session_factory = lambda _url=None: factory  # type: ignore[assignment]

    with factory() as db:
        seed_roles_and_permissions(db)
        roles = {r.name: r for r in db.scalars(select(Role)).all()}
        agent1 = User(
            email="agent1@crm.test",
            full_name="Agent One",
            hashed_password=hash_password("StrongPass123!"),
            role_id=roles["sales_agent"].id,
            is_active=True,
            status="active",
        )
        agent2 = User(
            email="agent2@crm.test",
            full_name="Agent Two",
            hashed_password=hash_password("StrongPass123!"),
            role_id=roles["sales_agent"].id,
            is_active=True,
            status="active",
        )
        sa = User(
            email="sa@crm.test",
            full_name="Super Admin",
            hashed_password=hash_password("StrongPass123!"),
            role_id=roles["super_admin"].id,
            is_active=True,
            status="active",
        )
        db.add_all([agent1, agent2, sa])
        db.flush()

        src = DataSource(name="CRM Test", source_type="manual", license_terms_note="Test", terms_acknowledged=True)
        db.add(src)
        db.flush()
        prop = Property(
            source_id=src.id,
            title="Test Property",
            property_type="house",
            purpose="sale",
            price_pkr=50_000_000,
            original_area_value=10,
            original_area_unit="marla",
            area_sqft=2722.5,
            price_per_sqft=18365.47,
            raw_location_text="DHA",
            status="available",
        )
        db.add(prop)
        db.flush()

        # Invalid transition rejected
        with pytest.raises(InvalidStatusTransitionError):
            transition_property_status(db, prop=prop, to_status="nonexistent", actor_user_id=agent1.id)

        # Valid transition to sold locks property
        transition_property_status(db, prop=prop, to_status="sold", actor_user_id=agent1.id, reason="Sold")
        with pytest.raises(SoldPropertyLockedError):
            ensure_property_editable(prop)
        db.commit()

    app = create_flask_app(
        Settings(
            app_env="test",
            secret_key="test-secret-key-at-least-32-characters-long",
            field_encryption_key="field-encryption-secret-key-32-chars",
            database_url=db_url,
        )
    )
    app.config["WTF_CSRF_ENABLED"] = False
    fa.get_session_factory = orig_factory
    client = app.test_client()

    # Agent 1 creates customer with CNIC
    client.post("/login", data={"email": "agent1@crm.test", "password": "StrongPass123!"})
    resp = client.post(
        "/customers/create",
        data={
            "full_name": "Bilal Khan",
            "customer_type": "buyer",
            "phone": "0300-1112233",
            "cnic": "35202-7654321-9",
            "address": "Street 5 DHA Phase 6",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"35202-*******-9" in resp.data
    assert b"35202-7654321-9" not in resp.data  # Masked by default
    client.post("/logout")

    # Agent 2 cannot view Agent 1's customer (403)
    client.post("/login", data={"email": "agent2@crm.test", "password": "StrongPass123!"})
    assert client.get("/customers/1").status_code == 403
    client.post("/logout")

    # Raw DB stores encrypted CNIC (not plaintext), and Super Admin reveal writes audit log
    with factory() as db:
        ident = db.scalar(select(CustomerIdentity).where(CustomerIdentity.customer_id == 1))
        assert ident is not None
        assert ident.cnic_encrypted is not None
        assert "35202-7654321-9" not in ident.cnic_encrypted

        sa_user = db.scalar(select(User).where(User.email == "sa@crm.test"))
        assert sa_user is not None
        from app.db.models.crm import Customer

        cust = db.get(Customer, 1)
        assert cust is not None
        revealed = reveal_customer_identity(
            db,
            actor=sa_user,
            customer=cust,
            field_key="field-encryption-secret-key-32-chars",
            reason="KYC verification",
        )
        assert revealed["cnic"] == "35202-7654321-9"
        db.commit()

        audit = db.scalar(
            select(AuditLog).where(AuditLog.action == "customer_identity_reveal")
        )
        assert audit is not None
