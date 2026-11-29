"""Admin City Onboarding Wizard and navbar city selector."""

import csv
import io

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required
from sqlalchemy import select
from werkzeug.wrappers import Response as WerkzeugResponse

from app.db.models.geo import Area, AreaUnitDefinition, City, CitySetting, LocationAlias
from app.geo.resolver import normalize_location_text
from app.permissions.decorators import require_permission
from app.permissions.policy import record_audit

admin_cities_bp = Blueprint("admin_cities", __name__)


@admin_cities_bp.post("/set-city")
@login_required
def set_city() -> WerkzeugResponse:
    city_name = request.form.get("city_name", "").strip()
    if city_name:
        session["selected_city"] = city_name
    return redirect(request.referrer or url_for("portal.discover"))


@admin_cities_bp.get("/admin/cities")
@require_permission("admin.cities.manage")
def list_cities() -> str:
    cities = g.db.scalars(select(City).order_by(City.id)).all()
    settings = {s.city_id: s for s in g.db.scalars(select(CitySetting)).all()}
    areas = g.db.scalars(select(Area).order_by(Area.city_id, Area.name)).all()
    return render_template("admin/cities.html", cities=cities, settings=settings, areas=areas)


@admin_cities_bp.post("/admin/cities/create")
@require_permission("admin.cities.manage")
def create_city() -> WerkzeugResponse:
    name = request.form.get("name", "").strip()
    province = request.form.get("province", "Punjab").strip()
    status = request.form.get("status", "active")
    if status not in {"draft", "active", "inactive"}:
        status = "draft"
    min_comps = max(1, int(request.form.get("min_comps_for_valuation", "5") or "5"))
    comm_pct = float(request.form.get("default_commission_pct", "1.0") or "1.0")

    if not name:
        flash("City name is required.", "danger")
        return redirect(url_for("admin_cities.list_cities"))
    if g.db.scalar(select(City).where(City.name == name)) is not None:
        flash(f"City '{name}' already exists.", "warning")
        return redirect(url_for("admin_cities.list_cities"))

    city = City(
        name=name,
        province=province,
        country="Pakistan",
        latitude=request.form.get("latitude", type=float),
        longitude=request.form.get("longitude", type=float),
        status=status,
    )
    g.db.add(city)
    g.db.flush()
    g.db.add(
        CitySetting(
            city_id=city.id,
            default_commission_pct=comm_pct,
            min_comps_for_valuation=min_comps,
        )
    )
    record_audit(
        g.db,
        actor_user_id=current_user.id,
        action="admin_create_city",
        resource_type="city",
        resource_id=str(city.id),
        after_json={"name": name, "status": status},
    )
    g.db.commit()
    flash(f"City '{name}' onboarded.", "success")
    return redirect(url_for("admin_cities.list_cities"))


@admin_cities_bp.post("/admin/cities/<int:city_id>/toggle")
@require_permission("admin.cities.manage")
def toggle_city_status(city_id: int) -> WerkzeugResponse:
    city = g.db.get(City, city_id)
    if city is None:
        flash("City not found.", "danger")
        return redirect(url_for("admin_cities.list_cities"))
    city.status = "inactive" if city.status == "active" else "active"
    record_audit(
        g.db,
        actor_user_id=current_user.id,
        action="admin_toggle_city",
        resource_type="city",
        resource_id=str(city.id),
        after_json={"status": city.status},
    )
    g.db.commit()
    flash(f"City '{city.name}' status set to {city.status}.", "info")
    return redirect(url_for("admin_cities.list_cities"))


@admin_cities_bp.post("/admin/cities/<int:city_id>/import-areas")
@require_permission("admin.areas.manage")
def import_areas_csv(city_id: int) -> WerkzeugResponse:
    city = g.db.get(City, city_id)
    if city is None:
        flash("City not found.", "danger")
        return redirect(url_for("admin_cities.list_cities"))

    csv_file = request.files.get("file")
    if csv_file is None or not csv_file.filename:
        flash("Please upload an areas CSV file.", "danger")
        return redirect(url_for("admin_cities.list_cities"))

    text = csv_file.read().decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    added = 0
    for row in reader:
        code = (row.get("canonical_code") or "").strip()
        name = (row.get("name") or "").strip()
        if not code or not name:
            continue
        if g.db.scalar(select(Area).where(Area.canonical_code == code)) is not None:
            continue
        area = Area(
            city_id=city.id,
            canonical_code=code,
            name=name,
            phase=(row.get("phase") or "").strip() or None,
            latitude=float(row["latitude"]) if row.get("latitude") else None,
            longitude=float(row["longitude"]) if row.get("longitude") else None,
            is_active=True,
        )
        g.db.add(area)
        g.db.flush()
        marla_sqft = float(row.get("marla_sqft") or 272.25)
        g.db.add(AreaUnitDefinition(area_id=area.id, marla_sqft=marla_sqft, kanal_marlas=20))

        aliases_raw = row.get("aliases") or f"{name} {city.name}"
        for alias in aliases_raw.split("|"):
            a_clean = alias.strip()
            norm = normalize_location_text(a_clean)
            if (
                norm
                and g.db.scalar(
                    select(LocationAlias).where(LocationAlias.normalized_alias == norm)
                )
                is None
            ):
                g.db.add(
                    LocationAlias(
                        city_id=city.id,
                        area_id=area.id,
                        alias_text=a_clean,
                        normalized_alias=norm,
                        language="en",
                    )
                )
        added += 1

    g.db.commit()
    flash(f"Imported {added} areas for {city.name}.", "success")
    return redirect(url_for("admin_cities.list_cities"))
