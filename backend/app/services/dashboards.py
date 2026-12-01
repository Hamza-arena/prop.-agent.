"""Role-scoped server-aggregated dashboard KPIs, 12 Chart.js datasets, and CSV export."""

import csv
import io
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import ReviewQueue
from app.db.models.auth import User
from app.db.models.crm import Inquiry, Viewing
from app.db.models.geo import City
from app.db.models.listings import Property
from app.db.models.sales import (
    Booking,
    Commission,
    Installment,
    Offer,
    Payment,
    PaymentPlan,
    Sale,
    WaitingListEntry,
)
from app.permissions.policy import has_permission


def build_dashboard_payload(
    db: Session,
    *,
    user: User,
    city_id: int | None = None,
    property_type: str | None = None,
    agent_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict[str, Any]:
    """Compute role-scoped KPIs and 12 Chart.js datasets directly from PostgreSQL/SQLite."""
    can_all = has_permission(db, user, "analytics.dashboard_all")
    is_agent = (not can_all) and has_permission(db, user, "customers.view_own")
    is_customer = (not can_all) and (not is_agent)

    prop_filters = []
    if city_id is not None:
        prop_filters.append(Property.city_id == city_id)
    if property_type:
        prop_filters.append(Property.property_type == property_type)
    if is_agent:
        prop_filters.append(Property.listed_by_user_id == user.id)
    elif can_all and agent_id is not None:
        prop_filters.append(Property.listed_by_user_id == agent_id)

    total_properties_count = int(
        db.scalar(select(func.count(Property.id)).where(*prop_filters)) or 0
    )
    available_properties_count = int(
        db.scalar(
            select(func.count(Property.id)).where(
                *prop_filters, Property.status.in_(("available", "active"))
            )
        )
        or 0
    )
    sold_properties_count = int(
        db.scalar(select(func.count(Property.id)).where(*prop_filters, Property.status == "sold"))
        or 0
    )
    for_sale_count = int(
        db.scalar(select(func.count(Property.id)).where(*prop_filters, Property.purpose == "sale"))
        or 0
    )
    for_rent_count = int(
        db.scalar(select(func.count(Property.id)).where(*prop_filters, Property.purpose == "rent"))
        or 0
    )
    avg_price_pkr = float(
        db.scalar(select(func.avg(Property.price_pkr)).where(*prop_filters)) or 0.0
    )
    prop_by_id: dict[int, Property] = {}

    sale_stmt = select(Sale)
    if is_agent:
        sale_stmt = sale_stmt.where(Sale.agent_id == user.id)
    elif is_customer:
        sale_stmt = sale_stmt.where(Sale.buyer_user_id == user.id)
    elif can_all and agent_id is not None:
        sale_stmt = sale_stmt.where(Sale.agent_id == agent_id)

    all_sales = list(db.scalars(sale_stmt).all())
    filtered_sales: list[Sale] = []
    for s in all_sales:
        if city_id is not None or property_type:
            p = prop_by_id.get(s.property_id) or db.get(Property, s.property_id)
            if p is None:
                continue
            if city_id is not None and p.city_id != city_id:
                continue
            if property_type and p.property_type != property_type:
                continue
        sold_day = s.sold_at.date() if isinstance(s.sold_at, datetime) else s.sold_at
        if date_from and sold_day < date_from:
            continue
        if date_to and sold_day > date_to:
            continue
        filtered_sales.append(s)

    active_sales = [s for s in filtered_sales if s.status != "cancelled"]
    sale_ids = [s.id for s in active_sales]

    offer_stmt = select(Offer)
    if is_agent:
        offer_stmt = offer_stmt.where(Offer.agent_id == user.id)
    elif is_customer:
        offer_stmt = offer_stmt.where(Offer.submitted_by_user_id == user.id)
    offers = []
    for o in db.scalars(offer_stmt).all():
        if city_id is not None or property_type:
            p = db.get(Property, o.property_id)
            if p is None:
                continue
            if city_id is not None and p.city_id != city_id:
                continue
            if property_type and p.property_type != property_type:
                continue
        offers.append(o)

    payments: list[Payment] = []
    installments: list[Installment] = []
    commissions: list[Commission] = []
    if sale_ids:
        payments = list(db.scalars(select(Payment).where(Payment.sale_id.in_(sale_ids))).all())
        plan_ids = list(db.scalars(select(PaymentPlan.id).where(PaymentPlan.sale_id.in_(sale_ids))).all())
        if plan_ids:
            installments = list(db.scalars(select(Installment).where(Installment.payment_plan_id.in_(plan_ids))).all())
        commissions = list(db.scalars(select(Commission).where(Commission.sale_id.in_(sale_ids))).all())

    # 1. Sales Trend (monthly)
    monthly_counts: dict[str, int] = defaultdict(int)
    monthly_rev: dict[str, float] = defaultdict(float)
    velocity_days_by_month: dict[str, list[int]] = defaultdict(list)
    for s in active_sales:
        ym = s.sold_at.strftime("%Y-%m")
        monthly_counts[ym] += 1
        monthly_rev[ym] += float(s.sale_price_pkr)
        p = prop_by_id.get(s.property_id) or db.get(Property, s.property_id)
        if p and p.created_at and s.sold_at:
            delta = (s.sold_at.date() - p.created_at.date()).days
            velocity_days_by_month[ym].append(max(0, delta))
    sorted_months = sorted(monthly_counts.keys())
    sales_trend = {
        "labels": sorted_months,
        "counts": [monthly_counts[m] for m in sorted_months],
        "revenue_pkr": [round(monthly_rev[m], 2) for m in sorted_months],
    }

    # 2. Sales Velocity (avg days to sell)
    sales_velocity = {
        "labels": sorted_months,
        "avg_days": [
            round(sum(velocity_days_by_month[m]) / len(velocity_days_by_month[m]), 1)
            if velocity_days_by_month[m]
            else 0.0
            for m in sorted_months
        ],
    }

    # 3. Inventory Status Donut (SQL-aggregated)
    status_rows = db.execute(
        select(Property.status, func.count(Property.id))
        .where(*prop_filters)
        .group_by(Property.status)
    ).all()
    status_counts = {str(st): int(cnt) for st, cnt in status_rows}
    inv_labels = sorted(status_counts.keys())
    inventory_donut = {"labels": inv_labels, "counts": [status_counts[k] for k in inv_labels]}

    # 4. Remaining Available by City & Type (SQL-aggregated)
    cities_map = {c.id: c.name for c in db.scalars(select(City)).all()}
    rem_rows = db.execute(
        select(Property.city_id, Property.property_type, func.count(Property.id))
        .where(*prop_filters, Property.status.in_(("available", "active")))
        .group_by(Property.city_id, Property.property_type)
    ).all()
    rem_buckets: dict[str, int] = defaultdict(int)
    for cid, ptype, cnt in rem_rows:
        cname = cities_map.get(cid, "Lahore") if cid else "Lahore"
        rem_buckets[f"{cname} · {ptype}"] += int(cnt)
    rem_labels = sorted(rem_buckets.keys())
    remaining_by_city_type = {"labels": rem_labels, "counts": [rem_buckets[k] for k in rem_labels]}

    # 5. Sales by Property Type
    type_counts: dict[str, int] = defaultdict(int)
    type_rev: dict[str, float] = defaultdict(float)
    for s in active_sales:
        p = prop_by_id.get(s.property_id) or db.get(Property, s.property_id)
        ptype = p.property_type if p else "unknown"
        type_counts[ptype] += 1
        type_rev[ptype] += float(s.sale_price_pkr)
    t_labels = sorted(type_counts.keys())
    sales_by_type = {
        "labels": t_labels,
        "counts": [type_counts[k] for k in t_labels],
        "revenue_pkr": [round(type_rev[k], 2) for k in t_labels],
    }

    # 6. Pending Payments Aging + Collected vs Expected
    collected_pkr = sum((p.amount_pkr for p in payments if p.status == "recorded"), Decimal("0.00"))
    overdue_pkr = sum(
        (max(Decimal("0.00"), i.amount_due_pkr - i.amount_paid_pkr) for i in installments if i.status == "overdue"),
        Decimal("0.00"),
    )
    pending_pkr = sum(
        (
            max(Decimal("0.00"), i.amount_due_pkr - i.amount_paid_pkr)
            for i in installments
            if i.status in {"pending", "partial"}
        ),
        Decimal("0.00"),
    )
    payments_aging = {
        "labels": ["Collected", "Pending", "Overdue"],
        "amounts_pkr": [float(collected_pkr), float(pending_pkr), float(overdue_pkr)],
    }

    # 7. Sales Funnel
    inq_count = len(db.scalars(select(Inquiry.id)).all()) if not is_customer else 0
    view_count = len(db.scalars(select(Viewing.id)).all()) if not is_customer else 0
    book_count = len(db.scalars(select(Booking.id)).all()) if not is_customer else len(active_sales)
    sales_funnel = {
        "labels": ["Inquiries", "Viewings", "Offers", "Bookings", "Sales"],
        "counts": [inq_count, view_count, len(offers), book_count, len(active_sales)],
    }

    # 8. Offers per Property (top 8)
    offers_per_prop_map: dict[int, int] = defaultdict(int)
    for o in offers:
        offers_per_prop_map[o.property_id] += 1
    top_offer_props = sorted(offers_per_prop_map.items(), key=lambda x: -x[1])[:8]
    offers_per_property = {
        "labels": [f"Property #{pid}" for pid, _ in top_offer_props],
        "counts": [cnt for _, cnt in top_offer_props],
    }

    # 9. Waiting-List Depth
    wait_entries = list(db.scalars(select(WaitingListEntry).where(WaitingListEntry.status == "active")).all())
    wait_map: dict[int, int] = defaultdict(int)
    for w in wait_entries:
        if is_customer and w.user_id != user.id:
            continue
        wait_map[w.property_id] += 1
    top_wait = sorted(wait_map.items(), key=lambda x: -x[1])[:8]
    waiting_list_depth = {
        "labels": [f"Property #{pid}" for pid, _ in top_wait],
        "counts": [cnt for _, cnt in top_wait],
    }

    # 10. Asking vs Sold vs AI Estimate
    comp_sales = active_sales[:10]
    asking_vs_sold = {
        "labels": [f"Sale #{s.id}" for s in comp_sales],
        "asking_pkr": [float(s.asking_price_snapshot_pkr or s.sale_price_pkr) for s in comp_sales],
        "sold_pkr": [float(s.sale_price_pkr) for s in comp_sales],
        "ai_estimate_pkr": [float(s.ai_estimate_snapshot_pkr or 0) for s in comp_sales],
    }

    # 11. Agent Performance
    agent_rev: dict[str, float] = defaultdict(float)
    agent_cnt: dict[str, int] = defaultdict(int)
    if not is_customer:
        users_map = {u.id: u.full_name for u in db.scalars(select(User)).all()}
        for s in active_sales:
            aname = users_map.get(s.agent_id, "Unassigned") if s.agent_id else "Unassigned"
            agent_rev[aname] += float(s.sale_price_pkr)
            agent_cnt[aname] += 1
    ag_labels = sorted(agent_rev.keys())
    agent_performance = {
        "labels": ag_labels,
        "counts": [agent_cnt[a] for a in ag_labels],
        "revenue_pkr": [round(agent_rev[a], 2) for a in ag_labels],
    }

    # 12. Pending Work
    overdue_inst_count = sum(1 for i in installments if i.status == "overdue")
    open_offers_count = sum(1 for o in offers if o.status in {"submitted", "countered", "waitlisted"})
    review_queue_count = (
        len(db.scalars(select(ReviewQueue.id).where(ReviewQueue.status == "pending")).all()) if can_all else 0
    )
    pending_work = {
        "labels": ["Overdue Installments", "Open Offers", "Pending Reviews"],
        "counts": [overdue_inst_count, open_offers_count, review_queue_count],
    }

    total_revenue_pkr = sum((s.sale_price_pkr for s in active_sales), Decimal("0.00"))
    total_commission_pkr = sum((c.amount_pkr for c in commissions if c.status != "cancelled"), Decimal("0.00"))

    return {
        "scope": "organization" if can_all else ("agent" if is_agent else "customer"),
        "kpis": {
            "total_properties": total_properties_count,
            "available_properties": available_properties_count,
            "sold_properties": sold_properties_count,
            "for_sale_count": for_sale_count,
            "for_rent_count": for_rent_count,
            "avg_price_pkr": round(avg_price_pkr, 2),
            "active_sales": len(active_sales),
            "total_revenue_pkr": float(total_revenue_pkr),
            "collected_pkr": float(collected_pkr),
            "pending_pkr": float(pending_pkr + overdue_pkr),
            "overdue_pkr": float(overdue_pkr),
            "total_commission_pkr": float(total_commission_pkr),
            "open_offers": open_offers_count,
        },
        "charts": {
            "sales_trend": sales_trend,
            "sales_velocity": sales_velocity,
            "inventory_donut": inventory_donut,
            "remaining_by_city_type": remaining_by_city_type,
            "sales_by_type": sales_by_type,
            "payments_aging": payments_aging,
            "sales_funnel": sales_funnel,
            "offers_per_property": offers_per_property,
            "waiting_list_depth": waiting_list_depth,
            "asking_vs_sold": asking_vs_sold,
            "agent_performance": agent_performance,
            "pending_work": pending_work,
        },
    }


def export_dashboard_csv(payload: dict[str, Any]) -> str:
    """Export KPI summary and chart series as CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["section", "metric", "value"])
    for k, v in payload["kpis"].items():
        writer.writerow(["kpi", k, v])
    for cname, cdata in payload["charts"].items():
        labels = cdata.get("labels", [])
        for idx, lbl in enumerate(labels):
            vals = [str(v[idx]) for k, v in cdata.items() if k != "labels" and idx < len(v)]
            writer.writerow([cname, lbl, " | ".join(vals)])
    return buf.getvalue()
