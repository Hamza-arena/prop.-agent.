"""Staff console blueprint for inventory listing CRUD and lifecycle status transitions."""

from datetime import UTC, datetime

from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import select
from werkzeug.wrappers import Response as WerkzeugResponse

from app.data_pipeline.normalizers import (
    normalize_area_sqft,
    normalize_property_type,
    parse_pkr_amount,
)
from app.db.models.geo import Area, AreaUnitDefinition, City
from app.db.models.listings import DataSource, Property
from app.permissions.decorators import require_permission
from app.permissions.policy import has_permission
from app.services.inventory import (
    InvalidStatusTransitionError,
    SoldPropertyLockedError,
    ensure_property_editable,
    transition_property_status,
)

inventory_bp = Blueprint("inventory", __name__, url_prefix="/console/properties")


@inventory_bp.get("")
@require_permission("properties.view_internal")
def list_inventory() -> str:
    stmt = select(Property).order_by(Property.id.desc()).limit(100)
    if not has_permission(g.db, current_user, "properties.edit_any"):
        stmt = stmt.where(
            (Property.listed_by_user_id == current_user.id) | (Property.listed_by_user_id.is_(None))
        )
    props = g.db.scalars(stmt).all()
    cities = g.db.scalars(select(City).where(City.status == "active").order_by(City.name)).all()
    areas = g.db.scalars(select(Area).where(Area.is_active.is_(True)).order_by(Area.name)).all()
    return render_template("console/properties.html", props=props, cities=cities, areas=areas)


@inventory_bp.post("/create")
@require_permission("properties.create")
def create_listing() -> WerkzeugResponse:
    title = request.form.get("title", "").strip()
    area_id = request.form.get("area_id", type=int)
    ptype_raw = request.form.get("property_type", "house")
    purpose = request.form.get("purpose", "sale")
    price_raw = request.form.get("price", "").strip()
    area_val = request.form.get("area_value", "").strip()
    area_unit = request.form.get("area_unit", "marla")
    status = request.form.get("status", "available")
    if status not in {"draft", "available"}:
        status = "available"

    try:
        price_pkr = parse_pkr_amount(price_raw)
        ptype = normalize_property_type(ptype_raw)
        area_obj = g.db.get(Area, area_id) if area_id else None
        unit_def = (
            g.db.scalar(
                select(AreaUnitDefinition).where(AreaUnitDefinition.area_id == area_obj.id)
            )
            if area_obj
            else None
        )
        marla_sqft = unit_def.marla_sqft if unit_def else 272.25
        sqft, orig_val, orig_unit = normalize_area_sqft(area_val, area_unit, marla_sqft=marla_sqft)
    except ValueError as exc:
        flash(f"Invalid listing input: {exc}", "danger")
        return redirect(url_for("inventory.list_inventory"))

    src = g.db.scalar(select(DataSource).where(DataSource.name == "Staff Console Entry"))
    if src is None:
        src = DataSource(
            name="Staff Console Entry",
            source_type="manual",
            license_terms_note="Internal sales agent entry.",
            terms_acknowledged=True,
            reliability_score=0.90,
        )
        g.db.add(src)
        g.db.flush()

    now = datetime.now(UTC)
    prop = Property(
        source_id=src.id,
        observed_at=now,
        city_id=area_obj.city_id if area_obj else None,
        area_id=area_obj.id if area_obj else None,
        listed_by_user_id=current_user.id,
        title=title[:300],
        description=request.form.get("description", "").strip(),
        property_type=ptype,
        purpose=purpose if purpose in {"sale", "rent"} else "sale",
        price_pkr=price_pkr,
        original_area_value=orig_val,
        original_area_unit=orig_unit,
        area_sqft=sqft,
        price_per_sqft=round(price_pkr / max(sqft, 1.0), 2),
        bedrooms=request.form.get("bedrooms", type=int),
        bathrooms=request.form.get("bathrooms", type=int),
        raw_location_text=area_obj.name if area_obj else "Lahore",
        location_confidence=1.0 if area_obj else 0.5,
        completeness_score=0.90,
        status=status,
        last_updated=now,
    )
    g.db.add(prop)
    g.db.commit()
    flash(f"Listing #{prop.id} created ({prop.status}).", "success")
    return redirect(url_for("inventory.list_inventory"))


@inventory_bp.post("/<int:property_id>/edit")
@require_permission("properties.edit_own")
def edit_listing(property_id: int) -> WerkzeugResponse:
    prop = g.db.get(Property, property_id)
    if prop is None:
        flash("Property not found.", "danger")
        return redirect(url_for("inventory.list_inventory"))
    if prop.listed_by_user_id not in (None, current_user.id) and not has_permission(
        g.db, current_user, "properties.edit_any"
    ):
        flash("You can only edit your own listings.", "danger")
        return redirect(url_for("inventory.list_inventory")), 403  # type: ignore[return-value]

    try:
        ensure_property_editable(prop)
        new_title = request.form.get("title", "").strip()
        if new_title:
            prop.title = new_title[:300]
        new_price = request.form.get("price", "").strip()
        if new_price:
            prop.price_pkr = parse_pkr_amount(new_price)
            prop.price_per_sqft = round(prop.price_pkr / max(prop.area_sqft, 1.0), 2)
        g.db.commit()
        flash(f"Listing #{prop.id} updated.", "success")
    except (SoldPropertyLockedError, ValueError) as exc:
        g.db.rollback()
        flash(str(exc), "danger")
    return redirect(url_for("inventory.list_inventory"))


@inventory_bp.post("/<int:property_id>/status")
@require_permission("properties.change_status")
def change_status(property_id: int) -> WerkzeugResponse:
    prop = g.db.get(Property, property_id)
    if prop is None:
        flash("Property not found.", "danger")
        return redirect(url_for("inventory.list_inventory"))

    to_status = request.form.get("to_status", "").strip()
    reason = request.form.get("reason", "").strip() or "Status updated from console"
    try:
        transition_property_status(
            g.db,
            prop=prop,
            to_status=to_status,
            actor_user_id=current_user.id,
            reason=reason,
        )
        g.db.commit()
        flash(f"Property #{prop.id} transitioned to {to_status}.", "success")
    except InvalidStatusTransitionError as exc:
        g.db.rollback()
        flash(str(exc), "danger")
    return redirect(url_for("inventory.list_inventory"))
