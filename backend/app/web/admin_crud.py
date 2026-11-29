"""Generic Admin CRUD blueprint covering all non-append-only SQLAlchemy tables."""

import json
from typing import Any

from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import delete, insert, select, update
from werkzeug.wrappers import Response as WerkzeugResponse

from app.db.base import Base
from app.permissions.decorators import require_permission
from app.permissions.policy import record_audit

admin_crud_bp = Blueprint("admin_crud", __name__, url_prefix="/admin/crud")

APPEND_ONLY_TABLES: frozenset[str] = frozenset(
    {
        "audit_log",
        "login_attempts",
        "property_status_history",
        "offer_events",
        "customer_activity",
        "agent_steps",
    }
)


@admin_crud_bp.get("")
@require_permission("admin.settings.manage")
def index() -> str:
    tables = sorted(Base.metadata.tables.keys())
    return render_template(
        "admin/crud.html",
        tables=tables,
        append_only_tables=APPEND_ONLY_TABLES,
        selected_table=None,
        columns=[],
        rows=[],
        is_append_only=False,
    )


@admin_crud_bp.get("/<table_name>")
@require_permission("admin.settings.manage")
def view_table(table_name: str) -> str | tuple[str, int]:
    if table_name not in Base.metadata.tables:
        return "Unknown table", 404
    tbl = Base.metadata.tables[table_name]
    columns = [c.name for c in tbl.columns]
    raw_rows = g.db.execute(select(tbl).limit(50)).mappings().all()
    rows = [{k: row[k] for k in columns} for row in raw_rows]
    return render_template(
        "admin/crud.html",
        tables=sorted(Base.metadata.tables.keys()),
        append_only_tables=APPEND_ONLY_TABLES,
        selected_table=table_name,
        columns=columns,
        rows=rows,
        is_append_only=table_name in APPEND_ONLY_TABLES,
    )


@admin_crud_bp.post("/<table_name>/create")
@require_permission("admin.settings.manage")
def create_row(table_name: str) -> WerkzeugResponse | tuple[str, int]:
    if table_name not in Base.metadata.tables:
        return "Unknown table", 404
    if table_name in APPEND_ONLY_TABLES:
        flash(f"Table '{table_name}' is append-only; manual inserts are disabled.", "error")
        return redirect(url_for("admin_crud.view_table", table_name=table_name))

    tbl = Base.metadata.tables[table_name]
    payload_raw = (request.form.get("payload_json") or "{}").strip()
    try:
        payload: dict[str, Any] = json.loads(payload_raw)
        if not isinstance(payload, dict):
            raise ValueError("Payload must be a JSON object")
        valid_cols = {c.name for c in tbl.columns}
        clean = {k: v for k, v in payload.items() if k in valid_cols}
        g.db.execute(insert(tbl).values(**clean))
        record_audit(
            g.db,
            actor_user_id=current_user.id,
            action="admin_crud_create",
            resource_type=table_name,
            after_json=clean,
        )
        g.db.commit()
        flash(f"Row created in {table_name}.", "success")
    except Exception as exc:
        g.db.rollback()
        flash(f"Create failed: {exc}", "error")
    return redirect(url_for("admin_crud.view_table", table_name=table_name))


@admin_crud_bp.post("/<table_name>/<int:row_id>/update")
@require_permission("admin.settings.manage")
def update_row(table_name: str, row_id: int) -> WerkzeugResponse | tuple[str, int]:
    if table_name not in Base.metadata.tables:
        return "Unknown table", 404
    if table_name in APPEND_ONLY_TABLES:
        flash(f"Table '{table_name}' is append-only; updates are forbidden.", "error")
        return redirect(url_for("admin_crud.view_table", table_name=table_name))

    tbl = Base.metadata.tables[table_name]
    if "id" not in tbl.c:
        flash("Table has no integer 'id' primary key.", "error")
        return redirect(url_for("admin_crud.view_table", table_name=table_name))

    payload_raw = (request.form.get("payload_json") or "{}").strip()
    try:
        payload: dict[str, Any] = json.loads(payload_raw)
        valid_cols = {c.name for c in tbl.columns if c.name != "id"}
        clean = {k: v for k, v in payload.items() if k in valid_cols}
        g.db.execute(update(tbl).where(tbl.c.id == row_id).values(**clean))
        record_audit(
            g.db,
            actor_user_id=current_user.id,
            action="admin_crud_update",
            resource_type=table_name,
            resource_id=str(row_id),
            after_json=clean,
        )
        g.db.commit()
        flash(f"Row #{row_id} updated in {table_name}.", "success")
    except Exception as exc:
        g.db.rollback()
        flash(f"Update failed: {exc}", "error")
    return redirect(url_for("admin_crud.view_table", table_name=table_name))


@admin_crud_bp.post("/<table_name>/<int:row_id>/delete")
@require_permission("admin.settings.manage")
def delete_row(table_name: str, row_id: int) -> WerkzeugResponse | tuple[str, int]:
    if table_name not in Base.metadata.tables:
        return "Unknown table", 404
    if table_name in APPEND_ONLY_TABLES:
        flash(f"Table '{table_name}' is append-only; deletes are forbidden.", "error")
        return redirect(url_for("admin_crud.view_table", table_name=table_name))

    tbl = Base.metadata.tables[table_name]
    if "id" not in tbl.c:
        flash("Table has no integer 'id' primary key.", "error")
        return redirect(url_for("admin_crud.view_table", table_name=table_name))

    try:
        g.db.execute(delete(tbl).where(tbl.c.id == row_id))
        record_audit(
            g.db,
            actor_user_id=current_user.id,
            action="admin_crud_delete",
            resource_type=table_name,
            resource_id=str(row_id),
        )
        g.db.commit()
        flash(f"Row #{row_id} deleted from {table_name}.", "success")
    except Exception as exc:
        g.db.rollback()
        flash(f"Delete failed: {exc}", "error")
    return redirect(url_for("admin_crud.view_table", table_name=table_name))
