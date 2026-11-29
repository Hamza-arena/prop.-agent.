"""Offers, waiting list, atomic booking/sale conversion, payment plans, receipts, refunds, and cancellations."""

from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_DOWN, Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Valuation
from app.db.models.auth import User
from app.db.models.listings import Property
from app.db.models.sales import (
    Booking,
    Commission,
    Installment,
    Offer,
    OfferEvent,
    Payment,
    PaymentPlan,
    Receipt,
    Refund,
    Sale,
    SaleCancellation,
    WaitingListEntry,
)
from app.permissions.policy import record_audit
from app.services.inventory import transition_property_status


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _compute_priority_score(offer_amount: Decimal, token_amount: Decimal, financing_type: str) -> Decimal:
    bonus = Decimal("1.05") if financing_type == "cash" else Decimal("1.00")
    token_factor = (token_amount / offer_amount * Decimal("100")) if offer_amount > 0 else Decimal("0")
    return ((offer_amount / Decimal("100000")) * bonus + token_factor).quantize(Decimal("0.0001"))


def recompute_waiting_list(db: Session, property_id: int) -> list[WaitingListEntry]:
    """Re-rank active waiting list entries for a property by offer priority_score DESC, created_at ASC."""
    entries = list(
        db.scalars(
            select(WaitingListEntry)
            .where(WaitingListEntry.property_id == property_id, WaitingListEntry.status == "active")
        ).all()
    )
    if not entries:
        return []
    offer_ids = [e.offer_id for e in entries if e.offer_id is not None]
    offers_by_id: dict[int, Offer] = {}
    if offer_ids:
        for o in db.scalars(select(Offer).where(Offer.id.in_(offer_ids))).all():
            offers_by_id[o.id] = o

    def _sort_key(entry: WaitingListEntry) -> tuple[Decimal, datetime]:
        o = offers_by_id.get(entry.offer_id) if entry.offer_id else None
        score = -o.priority_score if o else Decimal("0")
        created = o.created_at if o else entry.created_at
        return (score, created)

    entries.sort(key=_sort_key)
    for idx, entry in enumerate(entries, start=1):
        entry.rank_position = idx
    db.flush()
    return entries


def get_customer_waiting_position(db: Session, *, property_id: int, user_id: int) -> dict[str, int] | None:
    """Return only the caller's rank and total waiting count without exposing other buyers."""
    entries = list(
        db.scalars(
            select(WaitingListEntry)
            .where(WaitingListEntry.property_id == property_id, WaitingListEntry.status == "active")
            .order_by(WaitingListEntry.rank_position.asc())
        ).all()
    )
    if not entries:
        return None
    for entry in entries:
        if entry.user_id == user_id:
            return {"position": entry.rank_position, "total": len(entries)}
    return None


def submit_offer(
    db: Session,
    *,
    prop: Property,
    actor: User,
    offer_amount_pkr: Decimal,
    token_amount_pkr: Decimal = Decimal("0.00"),
    financing_type: str = "cash",
    customer_id: int | None = None,
    agent_id: int | None = None,
    expires_days: int = 7,
    notes: str = "",
) -> Offer:
    """Submit an offer on an available/under_offer property and update waiting list ranking."""
    if prop.status in {"sold", "archived", "withdrawn"}:
        raise ValueError(f"Cannot submit offer on property with status '{prop.status}'")
    if offer_amount_pkr <= 0:
        raise ValueError("Offer amount must be positive")
    if token_amount_pkr < 0 or token_amount_pkr > offer_amount_pkr:
        raise ValueError("Token amount must be between 0 and offer amount")

    score = _compute_priority_score(offer_amount_pkr, token_amount_pkr, financing_type)
    offer = Offer(
        property_id=prop.id,
        customer_id=customer_id,
        submitted_by_user_id=actor.id,
        agent_id=agent_id or prop.listed_by_user_id,
        offer_amount_pkr=offer_amount_pkr,
        token_amount_pkr=token_amount_pkr,
        financing_type=financing_type,
        status="submitted",
        priority_score=score,
        expires_at=_utcnow() + timedelta(days=expires_days),
    )
    db.add(offer)
    db.flush()

    db.add(
        OfferEvent(
            offer_id=offer.id,
            actor_user_id=actor.id,
            event_type="submitted",
            amount_pkr=offer_amount_pkr,
            notes=notes,
        )
    )
    db.add(
        WaitingListEntry(
            property_id=prop.id,
            offer_id=offer.id,
            customer_id=customer_id,
            user_id=actor.id,
            rank_position=999,
            status="active",
        )
    )
    db.flush()
    recompute_waiting_list(db, prop.id)
    record_audit(
        db,
        actor_user_id=actor.id,
        action="offer_submitted",
        resource_type="offer",
        resource_id=str(offer.id),
        after_json={"property_id": prop.id, "offer_amount_pkr": str(offer_amount_pkr)},
    )
    return offer


def _build_installments(
    db: Session,
    *,
    plan: PaymentPlan,
    total_amount_pkr: Decimal,
    down_payment_pkr: Decimal,
    installment_count: int,
    start_date: date,
) -> list[Installment]:
    remaining = total_amount_pkr - down_payment_pkr
    items: list[Installment] = []
    seq = 1
    if down_payment_pkr > 0:
        dp = Installment(
            payment_plan_id=plan.id,
            sequence_no=seq,
            due_date=start_date,
            amount_due_pkr=down_payment_pkr,
            status="pending",
        )
        db.add(dp)
        items.append(dp)
        seq += 1

    count = max(1, installment_count)
    if remaining > 0:
        base_amt = (remaining / Decimal(count)).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
        allocated = Decimal("0.00")
        for idx in range(count):
            due = start_date + timedelta(days=30 * (idx + 1))
            amt = (remaining - allocated) if idx == count - 1 else base_amt
            allocated += amt
            inst = Installment(
                payment_plan_id=plan.id,
                sequence_no=seq,
                due_date=due,
                amount_due_pkr=amt,
                status="pending",
            )
            db.add(inst)
            items.append(inst)
            seq += 1
    db.flush()
    return items


def accept_offer_and_create_sale(
    db: Session,
    *,
    offer: Offer,
    actor: User,
    down_payment_pkr: Decimal | None = None,
    installment_count: int = 1,
    commission_rate_pct: Decimal = Decimal("2.000"),
) -> Sale:
    """Atomically accept an offer, create Booking + Sale + PaymentPlan + Commission, and mark property sold."""
    prop = db.scalar(select(Property).where(Property.id == offer.property_id).with_for_update())
    if prop is None:
        raise ValueError("Property not found")
    if prop.status in {"sold", "archived", "withdrawn"}:
        raise ValueError(f"Property {prop.id} is already '{prop.status}'")

    existing_sale = db.scalar(
        select(Sale).where(Sale.property_id == prop.id, Sale.status.in_(("active", "completed")))
    )
    if existing_sale is not None:
        raise ValueError("Property already has an active or completed sale")

    now = _utcnow()
    offer.status = "accepted"
    offer.responded_at = now
    db.add(OfferEvent(offer_id=offer.id, actor_user_id=actor.id, event_type="accepted", amount_pkr=offer.offer_amount_pkr))

    # Reject competing open offers while keeping their waiting-list standby rows for potential cancellation fallback
    competing = list(
        db.scalars(
            select(Offer).where(
                Offer.property_id == prop.id,
                Offer.id != offer.id,
                Offer.status.in_(("submitted", "countered", "waitlisted")),
            )
        ).all()
    )
    for other in competing:
        other.status = "rejected"
        other.responded_at = now
        db.add(
            OfferEvent(
                offer_id=other.id,
                actor_user_id=actor.id,
                event_type="rejected",
                notes="Competing offer accepted",
            )
        )

    winning_wait = db.scalar(select(WaitingListEntry).where(WaitingListEntry.offer_id == offer.id))
    if winning_wait is not None:
        winning_wait.status = "promoted"
    recompute_waiting_list(db, prop.id)

    booking = Booking(
        property_id=prop.id,
        offer_id=offer.id,
        customer_id=offer.customer_id,
        buyer_user_id=offer.submitted_by_user_id,
        agent_id=offer.agent_id,
        token_amount_pkr=offer.token_amount_pkr,
        status="converted_to_sale",
    )
    db.add(booking)
    db.flush()

    latest_val = db.scalar(
        select(Valuation).where(Valuation.property_id == prop.id).order_by(Valuation.created_at.desc())
    )
    ai_snapshot = Decimal(str(latest_val.estimate_pkr)) if latest_val else None

    sale = Sale(
        property_id=prop.id,
        booking_id=booking.id,
        offer_id=offer.id,
        customer_id=offer.customer_id,
        buyer_user_id=offer.submitted_by_user_id,
        agent_id=offer.agent_id,
        sale_price_pkr=offer.offer_amount_pkr,
        asking_price_snapshot_pkr=Decimal(str(prop.price_pkr)),
        ai_estimate_snapshot_pkr=ai_snapshot,
        is_transaction_price=True,
        status="active",
        sold_at=now,
    )
    db.add(sale)
    db.flush()

    dp_amt = down_payment_pkr if down_payment_pkr is not None else offer.token_amount_pkr
    plan = PaymentPlan(
        sale_id=sale.id,
        total_amount_pkr=sale.sale_price_pkr,
        down_payment_pkr=dp_amt,
        installment_count=max(1, installment_count),
    )
    db.add(plan)
    db.flush()
    _build_installments(
        db,
        plan=plan,
        total_amount_pkr=sale.sale_price_pkr,
        down_payment_pkr=dp_amt,
        installment_count=installment_count,
        start_date=now.date(),
    )

    if sale.agent_id is not None:
        comm_amt = (sale.sale_price_pkr * commission_rate_pct / Decimal("100")).quantize(Decimal("0.01"))
        db.add(
            Commission(
                sale_id=sale.id,
                agent_id=sale.agent_id,
                rate_pct=commission_rate_pct,
                amount_pkr=comm_amt,
                status="pending",
            )
        )

    transition_property_status(
        db,
        prop=prop,
        to_status="sold",
        actor_user_id=actor.id,
        reason=f"Sold via offer #{offer.id}",
    )
    record_audit(
        db,
        actor_user_id=actor.id,
        action="sale_created",
        resource_type="sale",
        resource_id=str(sale.id),
        after_json={"property_id": prop.id, "sale_price_pkr": str(sale.sale_price_pkr)},
    )
    db.flush()
    return sale


def respond_to_offer(
    db: Session,
    *,
    offer: Offer,
    actor: User,
    action: str,
    counter_amount_pkr: Decimal | None = None,
    notes: str = "",
) -> dict[str, Any]:
    """Respond to an offer (counter, reject, withdraw, or accept)."""
    if offer.status in {"accepted", "rejected", "withdrawn", "expired"}:
        raise ValueError(f"Offer #{offer.id} is already '{offer.status}'")

    if action == "accept":
        sale = accept_offer_and_create_sale(db, offer=offer, actor=actor)
        return {"offer": offer, "sale": sale}

    if action == "counter":
        if counter_amount_pkr is None or counter_amount_pkr <= 0:
            raise ValueError("Counter amount must be positive")
        offer.status = "countered"
        offer.offer_amount_pkr = counter_amount_pkr
        offer.priority_score = _compute_priority_score(counter_amount_pkr, offer.token_amount_pkr, offer.financing_type)
        offer.responded_at = _utcnow()
        db.add(
            OfferEvent(
                offer_id=offer.id,
                actor_user_id=actor.id,
                event_type="countered",
                amount_pkr=counter_amount_pkr,
                notes=notes,
            )
        )
        recompute_waiting_list(db, offer.property_id)
    elif action in {"reject", "withdraw"}:
        offer.status = "rejected" if action == "reject" else "withdrawn"
        offer.responded_at = _utcnow()
        db.add(OfferEvent(offer_id=offer.id, actor_user_id=actor.id, event_type=offer.status, notes=notes))
        wait = db.scalar(select(WaitingListEntry).where(WaitingListEntry.offer_id == offer.id))
        if wait is not None:
            wait.status = "removed"
        recompute_waiting_list(db, offer.property_id)
    else:
        raise ValueError(f"Unsupported offer action '{action}'")

    db.flush()
    return {"offer": offer, "sale": None}


def get_sale_balance(db: Session, sale: Sale) -> dict[str, Decimal]:
    """Compute exact total paid, refunded, and remaining balance for a sale."""
    paid = db.scalar(
        select(func.coalesce(func.sum(Payment.amount_pkr), 0)).where(
            Payment.sale_id == sale.id,
            Payment.status == "recorded",
        )
    )
    paid_dec = Decimal(str(paid or 0)).quantize(Decimal("0.01"))
    remaining = max(Decimal("0.00"), sale.sale_price_pkr - paid_dec)
    return {"sale_price_pkr": sale.sale_price_pkr, "paid_pkr": paid_dec, "remaining_pkr": remaining}


def record_payment(
    db: Session,
    *,
    sale: Sale,
    actor: User,
    amount_pkr: Decimal,
    payment_method: str = "bank_transfer",
    reference_no: str = "",
    notes: str = "",
) -> tuple[Payment, Receipt]:
    """Record a payment against a sale, allocate to installments, prevent overpayment, and issue a receipt."""
    if sale.status == "cancelled":
        raise ValueError("Cannot record payment on a cancelled sale")
    if amount_pkr <= 0:
        raise ValueError("Payment amount must be positive")

    bal = get_sale_balance(db, sale)
    if amount_pkr > bal["remaining_pkr"]:
        raise ValueError(f"Payment {amount_pkr} exceeds remaining balance {bal['remaining_pkr']}")

    now = _utcnow()
    plan = db.scalar(select(PaymentPlan).where(PaymentPlan.sale_id == sale.id))
    target_installment_id: int | None = None
    if plan is not None:
        unpaid = list(
            db.scalars(
                select(Installment)
                .where(Installment.payment_plan_id == plan.id, Installment.status != "paid")
                .order_by(Installment.sequence_no.asc())
            ).all()
        )
        left = amount_pkr
        for inst in unpaid:
            if left <= 0:
                break
            if target_installment_id is None:
                target_installment_id = inst.id
            owed = inst.amount_due_pkr - inst.amount_paid_pkr
            apply_amt = min(left, owed)
            inst.amount_paid_pkr += apply_amt
            left -= apply_amt
            if inst.amount_paid_pkr >= inst.amount_due_pkr:
                inst.status = "paid"
                inst.paid_at = now
            else:
                inst.status = "partial"

    payment = Payment(
        sale_id=sale.id,
        installment_id=target_installment_id,
        recorded_by_user_id=actor.id,
        amount_pkr=amount_pkr,
        payment_method=payment_method,
        reference_no=reference_no,
        status="recorded",
        paid_at=now,
        notes=notes,
    )
    db.add(payment)
    db.flush()

    receipt_no = f"RCP-{now.year}-{payment.id:06d}"
    receipt = Receipt(
        payment_id=payment.id,
        receipt_number=receipt_no,
        issued_by_user_id=actor.id,
        amount_pkr=amount_pkr,
        status="issued",
        issued_at=now,
    )
    db.add(receipt)

    if bal["remaining_pkr"] - amount_pkr == Decimal("0.00"):
        sale.status = "completed"

    record_audit(
        db,
        actor_user_id=actor.id,
        action="payment_recorded",
        resource_type="payment",
        resource_id=str(payment.id),
        after_json={"sale_id": sale.id, "amount_pkr": str(amount_pkr), "receipt_number": receipt_no},
    )
    db.flush()
    return payment, receipt


def void_payment(db: Session, *, payment: Payment, actor: User, reason: str) -> Payment:
    """Void a recorded payment and its receipt, recalculating installment paid state."""
    if payment.status == "voided":
        raise ValueError("Payment is already voided")
    payment.status = "voided"
    receipt = db.scalar(select(Receipt).where(Receipt.payment_id == payment.id))
    if receipt is not None:
        receipt.status = "voided"
        receipt.void_reason = reason

    sale = db.get(Sale, payment.sale_id)
    if sale is not None and sale.status == "completed":
        sale.status = "active"

    # Recompute installment allocations from remaining recorded payments
    if sale is not None:
        plan = db.scalar(select(PaymentPlan).where(PaymentPlan.sale_id == sale.id))
        if plan is not None:
            installments = list(
                db.scalars(
                    select(Installment)
                    .where(Installment.payment_plan_id == plan.id)
                    .order_by(Installment.sequence_no.asc())
                ).all()
            )
            for inst in installments:
                inst.amount_paid_pkr = Decimal("0.00")
                inst.status = "pending"
                inst.paid_at = None
            total_valid = Decimal(
                str(
                    db.scalar(
                        select(func.coalesce(func.sum(Payment.amount_pkr), 0)).where(
                            Payment.sale_id == sale.id,
                            Payment.status == "recorded",
                        )
                    )
                    or 0
                )
            )
            left = total_valid
            for inst in installments:
                if left <= 0:
                    break
                apply_amt = min(left, inst.amount_due_pkr)
                inst.amount_paid_pkr = apply_amt
                left -= apply_amt
                inst.status = "paid" if apply_amt >= inst.amount_due_pkr else "partial"

    record_audit(
        db,
        actor_user_id=actor.id,
        action="payment_voided",
        resource_type="payment",
        resource_id=str(payment.id),
        after_json={"reason": reason},
    )
    db.flush()
    return payment


def issue_refund(
    db: Session,
    *,
    payment: Payment,
    actor: User,
    amount_pkr: Decimal,
    reason: str,
    sale_cancellation_id: int | None = None,
) -> Refund:
    """Issue a refund against a payment (capped at payment amount)."""
    if amount_pkr <= 0 or amount_pkr > payment.amount_pkr:
        raise ValueError("Refund amount must be between 0 and payment amount")
    refund = Refund(
        payment_id=payment.id,
        sale_cancellation_id=sale_cancellation_id,
        issued_by_user_id=actor.id,
        amount_pkr=amount_pkr,
        reason=reason,
        status="issued",
    )
    payment.status = "refunded"
    db.add(refund)
    record_audit(
        db,
        actor_user_id=actor.id,
        action="refund_issued",
        resource_type="refund",
        resource_id=str(payment.id),
        after_json={"amount_pkr": str(amount_pkr), "reason": reason},
    )
    db.flush()
    return refund


def cancel_sale(
    db: Session,
    *,
    sale: Sale,
    actor: User,
    reason: str,
    promote_next_waitlist: bool = True,
) -> SaleCancellation:
    """Cancel an active sale, reopen the property, and promote the next waiting-list buyer."""
    if sale.status == "cancelled":
        raise ValueError("Sale is already cancelled")

    sale.status = "cancelled"
    for comm in db.scalars(select(Commission).where(Commission.sale_id == sale.id)).all():
        comm.status = "cancelled"

    prop = db.get(Property, sale.property_id)
    if prop is not None and prop.status == "sold":
        transition_property_status(
            db,
            prop=prop,
            to_status="available",
            actor_user_id=actor.id,
            reason=f"Sale #{sale.id} cancelled: {reason}",
            allow_sale_cancellation_reopen=True,
        )

    promoted_id: int | None = None
    if promote_next_waitlist:
        next_entry = db.scalar(
            select(WaitingListEntry)
            .where(WaitingListEntry.property_id == sale.property_id, WaitingListEntry.status == "active")
            .order_by(WaitingListEntry.rank_position.asc())
        )
        if next_entry is not None:
            next_entry.status = "promoted"
            promoted_id = next_entry.id
            if next_entry.offer_id is not None:
                next_offer = db.get(Offer, next_entry.offer_id)
                if next_offer is not None:
                    next_offer.status = "submitted"
                    db.add(
                        OfferEvent(
                            offer_id=next_offer.id,
                            actor_user_id=actor.id,
                            event_type="waitlisted",
                            notes=f"Promoted from waiting list after sale #{sale.id} cancellation",
                        )
                    )
            recompute_waiting_list(db, sale.property_id)

    cancellation = SaleCancellation(
        sale_id=sale.id,
        cancelled_by_user_id=actor.id,
        reason=reason,
        promoted_waiting_entry_id=promoted_id,
    )
    db.add(cancellation)
    record_audit(
        db,
        actor_user_id=actor.id,
        action="sale_cancelled",
        resource_type="sale",
        resource_id=str(sale.id),
        after_json={"reason": reason, "promoted_waiting_entry_id": promoted_id},
    )
    db.flush()
    return cancellation


def expire_stale_offers(db: Session) -> int:
    """Expire open offers whose expires_at is in the past."""
    now = _utcnow()
    stale = list(
        db.scalars(
            select(Offer).where(
                Offer.status.in_(("submitted", "countered", "waitlisted")),
                Offer.expires_at.is_not(None),
                Offer.expires_at < now,
            )
        ).all()
    )
    for offer in stale:
        offer.status = "expired"
        db.add(OfferEvent(offer_id=offer.id, event_type="expired", notes="Offer expired automatically"))
        wait = db.scalar(select(WaitingListEntry).where(WaitingListEntry.offer_id == offer.id))
        if wait is not None:
            wait.status = "expired"
    db.flush()
    return len(stale)


def mark_overdue_installments(db: Session, *, as_of: date | None = None) -> int:
    """Mark pending/partial installments past their due date as overdue."""
    cutoff = as_of or _utcnow().date()
    rows = list(
        db.scalars(
            select(Installment).where(
                Installment.status.in_(("pending", "partial")),
                Installment.due_date < cutoff,
            )
        ).all()
    )
    for inst in rows:
        inst.status = "overdue"
    db.flush()
    return len(rows)
