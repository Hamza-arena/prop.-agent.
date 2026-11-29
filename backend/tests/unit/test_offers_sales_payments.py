"""Tests for Phase 5 Offers, Waiting List, Sales, Installments, Receipts, Refunds, and Cancellations."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.auth import Role, User
from app.db.models.listings import DataSource, Property
from app.db.models.sales import Commission, Offer
from app.flask_app import create_flask_app
from app.permissions.registry import seed_roles_and_permissions
from app.services.sales import (
    accept_offer_and_create_sale,
    cancel_sale,
    expire_stale_offers,
    get_customer_waiting_position,
    get_sale_balance,
    issue_refund,
    mark_overdue_installments,
    record_payment,
    submit_offer,
    void_payment,
)


def test_offers_waiting_list_atomic_sale_payments_and_cancellation() -> None:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    import app.flask_app as fa

    orig_factory = fa.get_session_factory
    fa.get_session_factory = lambda _url=None: factory  # type: ignore[assignment]

    with factory() as db:
        seed_roles_and_permissions(db)
        roles = {r.name: r for r in db.scalars(select(Role)).all()}
        agent = User(
            email="agent@sales.test",
            full_name="Sales Agent",
            hashed_password=hash_password("StrongPass123!"),
            role_id=roles["sales_agent"].id,
            is_active=True,
            status="active",
        )
        buyer1 = User(
            email="buyer1@sales.test",
            full_name="Buyer One",
            hashed_password=hash_password("StrongPass123!"),
            role_id=roles["customer"].id,
            is_active=True,
            status="active",
        )
        buyer2 = User(
            email="buyer2@sales.test",
            full_name="Buyer Two",
            hashed_password=hash_password("StrongPass123!"),
            role_id=roles["customer"].id,
            is_active=True,
            status="active",
        )
        admin = User(
            email="admin@sales.test",
            full_name="Super Admin",
            hashed_password=hash_password("StrongPass123!"),
            role_id=roles["super_admin"].id,
            is_active=True,
            status="active",
        )
        db.add_all([agent, buyer1, buyer2, admin])
        db.flush()

        ds = DataSource(name="manual", source_type="manual", license_terms_note="Internal manual entry")
        db.add(ds)
        db.flush()
        prop = Property(
            source_id=ds.id,
            title="10 Marla House DHA Phase 6",
            property_type="house",
            purpose="sale",
            price_pkr=50_000_000,
            original_area_value=10,
            original_area_unit="marla",
            area_sqft=2250.0,
            price_per_sqft=22222.22,
            raw_location_text="DHA Phase 6, Lahore",
            status="available",
            listed_by_user_id=agent.id,
        )
        db.add(prop)
        db.commit()

        # 1. Two buyers submit offers -> waiting list ranks higher offer #1
        offer_low = submit_offer(
            db, prop=prop, actor=buyer1, offer_amount_pkr=Decimal("47000000"), token_amount_pkr=Decimal("1000000")
        )
        offer_high = submit_offer(
            db, prop=prop, actor=buyer2, offer_amount_pkr=Decimal("49000000"), token_amount_pkr=Decimal("2000000")
        )
        db.commit()

        pos_b2 = get_customer_waiting_position(db, property_id=prop.id, user_id=buyer2.id)
        pos_b1 = get_customer_waiting_position(db, property_id=prop.id, user_id=buyer1.id)
        assert pos_b2 == {"position": 1, "total": 2}
        assert pos_b1 == {"position": 2, "total": 2}

        # 2. Accept top offer -> atomic Sale + PaymentPlan + Commission + property sold + competing rejected
        sale = accept_offer_and_create_sale(
            db, offer=offer_high, actor=agent, down_payment_pkr=Decimal("9000000"), installment_count=2
        )
        db.commit()

        db.refresh(prop)
        db.refresh(offer_low)
        assert prop.status == "sold"
        assert sale.sale_price_pkr == Decimal("49000000")
        assert sale.is_transaction_price is True
        assert offer_low.status == "rejected"
        comm = db.scalar(select(Commission).where(Commission.sale_id == sale.id))
        assert comm is not None and comm.amount_pkr == Decimal("980000.00")

        # 3. Double sale prevention
        with pytest.raises(ValueError):
            accept_offer_and_create_sale(db, offer=offer_low, actor=agent)

        # 4. Payment recording + overpayment guard + sequential receipts + void + refund
        p1, r1 = record_payment(db, sale=sale, actor=agent, amount_pkr=Decimal("9000000"), payment_method="pay_order")
        db.commit()
        assert r1.receipt_number.startswith("RCP-")
        assert get_sale_balance(db, sale)["remaining_pkr"] == Decimal("40000000.00")

        with pytest.raises(ValueError, match="exceeds remaining balance"):
            record_payment(db, sale=sale, actor=agent, amount_pkr=Decimal("45000000"))

        void_payment(db, payment=p1, actor=admin, reason="Cheque bounced")
        db.commit()
        assert get_sale_balance(db, sale)["remaining_pkr"] == Decimal("49000000.00")

        p2, _ = record_payment(db, sale=sale, actor=agent, amount_pkr=Decimal("5000000"))
        ref = issue_refund(db, payment=p2, actor=admin, amount_pkr=Decimal("5000000"), reason="Buyer requested refund")
        db.commit()
        assert ref.amount_pkr == Decimal("5000000")

        # 5. Sale cancellation reopens property and promotes next waiting list buyer
        canc = cancel_sale(db, sale=sale, actor=admin, reason="Mutual cancellation")
        db.commit()
        db.refresh(prop)
        db.refresh(sale)
        assert sale.status == "cancelled"
        assert prop.status == "available"
        assert canc.promoted_waiting_entry_id is not None

        # 6. Stale offer expiry & overdue installments
        stale_offer = Offer(
            property_id=prop.id,
            submitted_by_user_id=buyer1.id,
            offer_amount_pkr=Decimal("46000000"),
            status="submitted",
            expires_at=datetime.now(UTC) - timedelta(days=1),
        )
        db.add(stale_offer)
        db.flush()
        assert expire_stale_offers(db) >= 1
        assert mark_overdue_installments(db, as_of=date.today() + timedelta(days=400)) >= 1
        db.commit()

    # 7. Route RBAC & privacy: customer sees only own waiting position & cannot respond/cancel
    try:
        app = create_flask_app(
            Settings(app_env="development", secret_key="test-secret-key-at-least-32-chars-long", database_url="sqlite:///:memory:")
        )
        app.config["WTF_CSRF_ENABLED"] = False
        client = app.test_client()
        client.post("/login", data={"email": "buyer1@sales.test", "password": "StrongPass123!"})

        resp_offers = client.get("/offers")
        assert resp_offers.status_code == 200
        assert b"Buyer Two" not in resp_offers.data
        assert b"49,000,000" not in resp_offers.data

        resp_accept = client.post(f"/offers/{offer_low.id}/respond", data={"action": "accept"})
        assert resp_accept.status_code == 403
        resp_pay = client.post("/payments/record", data={"sale_id": 1, "amount_pkr": "1000"})
        assert resp_pay.status_code == 403
    finally:
        fa.get_session_factory = orig_factory
