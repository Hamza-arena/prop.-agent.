"""Offers, waiting list, sales, and payments blueprint."""

from decimal import Decimal, InvalidOperation

from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import select
from werkzeug.wrappers import Response as WerkzeugResponse

from app.db.models.listings import Property
from app.db.models.sales import Installment, Offer, Payment, PaymentPlan, Receipt, Sale
from app.permissions.decorators import require_permission
from app.permissions.policy import has_permission
from app.services.sales import (
    cancel_sale,
    get_customer_waiting_position,
    get_sale_balance,
    issue_refund,
    record_payment,
    respond_to_offer,
    submit_offer,
    void_payment,
)

sales_bp = Blueprint("sales", __name__)


def _parse_decimal(raw: str | None, default: Decimal | None = None) -> Decimal | None:
    if raw is None or not raw.strip():
        return default
    try:
        return Decimal(raw.strip().replace(",", ""))
    except InvalidOperation:
        return None


@sales_bp.get("/offers")
@require_permission("offers.view_own")
def offers_index() -> str:
    db = g.db
    can_view_all = has_permission(db, current_user, "offers.view_all")
    stmt = select(Offer).order_by(Offer.created_at.desc())
    if not can_view_all:
        stmt = stmt.where(
            (Offer.submitted_by_user_id == current_user.id) | (Offer.agent_id == current_user.id)
        )
    offers = list(db.scalars(stmt.limit(100)).all())

    wait_positions: dict[int, dict[str, int]] = {}
    for offer in offers:
        pos = get_customer_waiting_position(db, property_id=offer.property_id, user_id=offer.submitted_by_user_id)
        if pos is not None:
            wait_positions[offer.id] = pos

    available_props = list(
        db.scalars(
            select(Property)
            .where(Property.status.in_(("available", "active", "under_offer")))
            .order_by(Property.id.desc())
            .limit(50)
        ).all()
    )
    prop_ids = list({o.property_id for o in offers})
    props_by_id: dict[int, Property] = {}
    if prop_ids:
        for p in db.scalars(select(Property).where(Property.id.in_(prop_ids))).all():
            props_by_id[p.id] = p

    trend_map: dict[str, int] = {}
    type_map: dict[str, int] = {}
    rank_labels: list[str] = []
    rank_values: list[int] = []
    for o in reversed(offers):
        ym = o.created_at.strftime("%Y-%m")
        trend_map[ym] = trend_map.get(ym, 0) + 1
        p = props_by_id.get(o.property_id)
        ptype = (p.property_type if p else "other").title()
        type_map[ptype] = type_map.get(ptype, 0) + 1
        if o.id in wait_positions:
            rank_labels.append(f"Offer #{o.id}")
            rank_values.append(wait_positions[o.id]["position"])

    offers_charts = {
        "trend": {"labels": sorted(trend_map.keys()), "counts": [trend_map[k] for k in sorted(trend_map.keys())]},
        "rank": {"labels": rank_labels, "ranks": rank_values},
        "types": {"labels": sorted(type_map.keys()), "counts": [type_map[k] for k in sorted(type_map.keys())]},
    }
    return render_template(
        "sales/offers.html",
        offers=offers,
        props_by_id=props_by_id,
        wait_positions=wait_positions,
        available_props=available_props,
        offers_charts=offers_charts,
        can_respond=has_permission(db, current_user, "offers.respond"),
    )


@sales_bp.get("/offers/create-form")
@require_permission("offers.create")
def offers_create_form() -> str:
    """Render the offer drawer form with the same inventory choices as the offers page."""
    properties = list(
        g.db.scalars(
            select(Property)
            .where(Property.status.in_(("available", "active", "under_offer")))
            .order_by(Property.id.desc())
            .limit(50)
        ).all()
    )
    return render_template("sales/_offer_form.html", properties=properties)


@sales_bp.post("/offers/submit")
@require_permission("offers.create")
def offers_submit() -> str | tuple[str, int] | WerkzeugResponse:
    db = g.db
    prop_id = request.form.get("property_id", type=int)
    amount = _parse_decimal(request.form.get("offer_amount_pkr"))
    token = _parse_decimal(request.form.get("token_amount_pkr"), Decimal("0.00"))
    financing = (request.form.get("financing_type") or "cash").strip()
    notes = (request.form.get("notes") or "").strip()

    prop = db.get(Property, prop_id) if prop_id else None
    if prop is None or amount is None or token is None:
        if request.headers.get("HX-Request") == "true":
            return "Valid property and offer amount are required.", 422
        flash("Valid property and offer amount are required.", "error")
        return redirect(url_for("sales.offers_index"))

    try:
        offer = submit_offer(
            db,
            prop=prop,
            actor=current_user,
            offer_amount_pkr=amount,
            token_amount_pkr=token,
            financing_type=financing,
            notes=notes,
        )
        db.commit()
        if request.headers.get("HX-Request") == "true":
            position = get_customer_waiting_position(db, property_id=offer.property_id, user_id=current_user.id)
            return render_template("sales/_offer_row.html", offer=offer, prop=prop, wait_position=position)
        flash("Offer submitted and added to waiting list.", "success")
    except ValueError as exc:
        db.rollback()
        if request.headers.get("HX-Request") == "true":
            return str(exc), 422
        flash(str(exc), "error")
    return redirect(url_for("sales.offers_index"))


@sales_bp.post("/offers/<int:offer_id>/respond")
@require_permission("offers.respond")
def offers_respond(offer_id: int) -> WerkzeugResponse:
    db = g.db
    offer = db.get(Offer, offer_id)
    if offer is None:
        flash("Offer not found.", "error")
        return redirect(url_for("sales.offers_index"))

    action = (request.form.get("action") or "").strip()
    counter_amount = _parse_decimal(request.form.get("counter_amount_pkr"))
    notes = (request.form.get("notes") or "").strip()
    try:
        result = respond_to_offer(
            db,
            offer=offer,
            actor=current_user,
            action=action,
            counter_amount_pkr=counter_amount,
            notes=notes,
        )
        db.commit()
        if result.get("sale") is not None:
            flash(f"Offer #{offer.id} accepted and Sale #{result['sale'].id} created.", "success")
        else:
            flash(f"Offer #{offer.id} updated ({action}).", "success")
    except ValueError as exc:
        db.rollback()
        flash(str(exc), "error")
    return redirect(url_for("sales.offers_index"))


@sales_bp.get("/sales")
@require_permission("sales.view_own")
def sales_index() -> str:
    db = g.db
    can_view_all = has_permission(db, current_user, "sales.view_all")
    stmt = select(Sale).order_by(Sale.sold_at.desc())
    if not can_view_all:
        stmt = stmt.where((Sale.buyer_user_id == current_user.id) | (Sale.agent_id == current_user.id))
    sales = list(db.scalars(stmt.limit(100)).all())
    balances = {s.id: get_sale_balance(db, s) for s in sales}
    return render_template(
        "sales/sales.html",
        sales=sales,
        balances=balances,
        can_cancel=has_permission(db, current_user, "sales.cancel"),
        can_record_payment=has_permission(db, current_user, "payments.record"),
    )


@sales_bp.post("/sales/<int:sale_id>/cancel")
@require_permission("sales.cancel")
def sales_cancel(sale_id: int) -> WerkzeugResponse:
    db = g.db
    sale = db.get(Sale, sale_id)
    if sale is None:
        flash("Sale not found.", "error")
        return redirect(url_for("sales.sales_index"))
    reason = (request.form.get("reason") or "Cancelled by authorized staff").strip()
    try:
        cancel_sale(db, sale=sale, actor=current_user, reason=reason)
        db.commit()
        flash(f"Sale #{sale.id} cancelled and property reopened.", "success")
    except ValueError as exc:
        db.rollback()
        flash(str(exc), "error")
    return redirect(url_for("sales.sales_index"))


@sales_bp.get("/payments")
@require_permission("payments.view_own")
def payments_index() -> str:
    db = g.db
    can_view_all = has_permission(db, current_user, "payments.view_all")
    sale_stmt = select(Sale).where(Sale.status != "cancelled").order_by(Sale.id.desc())
    if not can_view_all:
        sale_stmt = sale_stmt.where((Sale.buyer_user_id == current_user.id) | (Sale.agent_id == current_user.id))
    sales = list(db.scalars(sale_stmt.limit(50)).all())
    sale_ids = [s.id for s in sales]

    payments: list[Payment] = []
    receipts_by_payment: dict[int, Receipt] = {}
    installments: list[Installment] = []
    if sale_ids:
        payments = list(
            db.scalars(select(Payment).where(Payment.sale_id.in_(sale_ids)).order_by(Payment.created_at.desc())).all()
        )
        pay_ids = [p.id for p in payments]
        if pay_ids:
            for r in db.scalars(select(Receipt).where(Receipt.payment_id.in_(pay_ids))).all():
                receipts_by_payment[r.payment_id] = r
        plan_ids = list(db.scalars(select(PaymentPlan.id).where(PaymentPlan.sale_id.in_(sale_ids))).all())
        if plan_ids:
            installments = list(
                db.scalars(
                    select(Installment)
                    .where(Installment.payment_plan_id.in_(plan_ids))
                    .order_by(Installment.due_date.asc())
                ).all()
            )

    return render_template(
        "sales/payments.html",
        sales=sales,
        payments=payments,
        receipts_by_payment=receipts_by_payment,
        installments=installments,
        can_record=has_permission(db, current_user, "payments.record"),
        can_void=has_permission(db, current_user, "payments.void"),
        can_refund=has_permission(db, current_user, "payments.refund"),
    )


@sales_bp.post("/payments/record")
@require_permission("payments.record")
def payments_record() -> WerkzeugResponse:
    db = g.db
    sale_id = request.form.get("sale_id", type=int)
    amount = _parse_decimal(request.form.get("amount_pkr"))
    method = (request.form.get("payment_method") or "bank_transfer").strip()
    ref = (request.form.get("reference_no") or "").strip()
    sale = db.get(Sale, sale_id) if sale_id else None
    if sale is None or amount is None:
        flash("Valid sale and payment amount are required.", "error")
        return redirect(url_for("sales.payments_index"))
    try:
        _, receipt = record_payment(db, sale=sale, actor=current_user, amount_pkr=amount, payment_method=method, reference_no=ref)
        db.commit()
        flash(f"Payment recorded. Receipt {receipt.receipt_number} issued.", "success")
    except ValueError as exc:
        db.rollback()
        flash(str(exc), "error")
    return redirect(url_for("sales.payments_index"))


@sales_bp.post("/payments/<int:payment_id>/void")
@require_permission("payments.void")
def payments_void(payment_id: int) -> WerkzeugResponse:
    db = g.db
    payment = db.get(Payment, payment_id)
    if payment is None:
        flash("Payment not found.", "error")
        return redirect(url_for("sales.payments_index"))
    reason = (request.form.get("reason") or "Voided by finance/admin").strip()
    try:
        void_payment(db, payment=payment, actor=current_user, reason=reason)
        db.commit()
        flash(f"Payment #{payment.id} voided.", "success")
    except ValueError as exc:
        db.rollback()
        flash(str(exc), "error")
    return redirect(url_for("sales.payments_index"))


@sales_bp.post("/payments/<int:payment_id>/refund")
@require_permission("payments.refund")
def payments_refund(payment_id: int) -> WerkzeugResponse:
    db = g.db
    payment = db.get(Payment, payment_id)
    if payment is None:
        flash("Payment not found.", "error")
        return redirect(url_for("sales.payments_index"))
    amount = _parse_decimal(request.form.get("amount_pkr"), payment.amount_pkr)
    reason = (request.form.get("reason") or "Refund issued").strip()
    if amount is None:
        flash("Invalid refund amount.", "error")
        return redirect(url_for("sales.payments_index"))
    try:
        issue_refund(db, payment=payment, actor=current_user, amount_pkr=amount, reason=reason)
        db.commit()
        flash(f"Refund issued for Payment #{payment.id}.", "success")
    except ValueError as exc:
        db.rollback()
        flash(str(exc), "error")
    return redirect(url_for("sales.payments_index"))
