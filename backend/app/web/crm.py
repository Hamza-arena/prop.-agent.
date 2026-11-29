"""CRM blueprint: Customer list, Customer 360, encrypted identity reveal, notes, viewings, export, merge."""

from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user
from sqlalchemy import select
from werkzeug.wrappers import Response as WerkzeugResponse

from app.db.models.crm import (
    Customer,
    CustomerActivity,
    CustomerContact,
    CustomerIdentity,
    CustomerNote,
    Inquiry,
    Viewing,
)
from app.permissions.decorators import require_permission
from app.services.crm import (
    can_access_customer,
    export_customers_csv,
    list_accessible_customers,
    log_customer_interaction,
    merge_customers,
    reveal_customer_identity,
    set_customer_identity,
)

crm_bp = Blueprint("crm", __name__, url_prefix="/customers")


@crm_bp.get("")
@require_permission("customers.view_own")
def list_customers() -> str:
    q = request.args.get("q", "").strip()
    customers = list_accessible_customers(g.db, current_user, query=q)
    return render_template("crm/customers.html", customers=customers, query=q)


@crm_bp.post("/create")
@require_permission("customers.create")
def create_customer() -> WerkzeugResponse:
    full_name = request.form.get("full_name", "").strip()
    ctype = request.form.get("customer_type", "buyer")
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()
    cnic = request.form.get("cnic", "").strip()
    address = request.form.get("address", "").strip()

    if len(full_name) < 2:
        flash("Customer full name is required.", "danger")
        return redirect(url_for("crm.list_customers"))

    cust = Customer(
        full_name=full_name,
        customer_type=ctype if ctype in {"buyer", "seller", "investor"} else "buyer",
        assigned_agent_id=current_user.id,
        kyc_complete=bool(cnic and phone),
    )
    g.db.add(cust)
    g.db.flush()

    if phone:
        g.db.add(CustomerContact(customer_id=cust.id, contact_type="phone", contact_value=phone, is_primary=True))
    if email:
        g.db.add(CustomerContact(customer_id=cust.id, contact_type="email", contact_value=email, is_primary=False))
    if cnic or address:
        field_key = str(current_app.config["FIELD_ENCRYPTION_KEY"])
        set_customer_identity(g.db, customer_id=cust.id, field_key=field_key, cnic=cnic or None, address=address or None)

    log_customer_interaction(
        g.db,
        customer=cust,
        actor_user_id=current_user.id,
        activity_type="customer_created",
        summary="Customer profile created.",
    )
    g.db.commit()
    flash(f"Customer '{full_name}' created.", "success")
    return redirect(url_for("crm.customer_360", customer_id=cust.id))


@crm_bp.get("/<int:customer_id>")
@require_permission("customers.view_own")
def customer_360(customer_id: int) -> tuple[str, int] | str:
    cust = g.db.get(Customer, customer_id)
    if cust is None:
        return render_template("errors/error.html", code=404, title="Customer Not Found"), 404
    if not can_access_customer(g.db, current_user, cust):
        return render_template("errors/error.html", code=403, title="Access Denied"), 403

    contacts = g.db.scalars(select(CustomerContact).where(CustomerContact.customer_id == cust.id)).all()
    ident = g.db.scalar(select(CustomerIdentity).where(CustomerIdentity.customer_id == cust.id))
    notes = g.db.scalars(
        select(CustomerNote).where(CustomerNote.customer_id == cust.id).order_by(CustomerNote.id.desc())
    ).all()
    activities = g.db.scalars(
        select(CustomerActivity)
        .where(CustomerActivity.customer_id == cust.id)
        .order_by(CustomerActivity.id.desc())
    ).all()
    inquiries = g.db.scalars(select(Inquiry).where(Inquiry.customer_id == cust.id)).all()
    viewings = g.db.scalars(select(Viewing).where(Viewing.customer_id == cust.id)).all()
    return render_template(
        "crm/customer_360.html",
        cust=cust,
        contacts=contacts,
        ident=ident,
        notes=notes,
        activities=activities,
        inquiries=inquiries,
        viewings=viewings,
        revealed=None,
    )


@crm_bp.post("/<int:customer_id>/reveal")
@require_permission("customers.reveal_identity")
def reveal_identity(customer_id: int) -> tuple[str, int] | str | WerkzeugResponse:
    cust = g.db.get(Customer, customer_id)
    if cust is None:
        return render_template("errors/error.html", code=404, title="Customer Not Found"), 404
    reason = request.form.get("reason", "").strip()
    if not reason:
        flash("A typed reason is required to reveal identity.", "danger")
        return redirect(url_for("crm.customer_360", customer_id=customer_id))

    field_key = str(current_app.config["FIELD_ENCRYPTION_KEY"])
    revealed = reveal_customer_identity(
        g.db,
        actor=current_user,
        customer=cust,
        field_key=field_key,
        reason=reason,
        ip_address=request.remote_addr,
    )
    g.db.commit()
    contacts = g.db.scalars(select(CustomerContact).where(CustomerContact.customer_id == cust.id)).all()
    ident = g.db.scalar(select(CustomerIdentity).where(CustomerIdentity.customer_id == cust.id))
    notes = g.db.scalars(select(CustomerNote).where(CustomerNote.customer_id == cust.id)).all()
    activities = g.db.scalars(
        select(CustomerActivity)
        .where(CustomerActivity.customer_id == cust.id)
        .order_by(CustomerActivity.id.desc())
    ).all()
    return render_template(
        "crm/customer_360.html",
        cust=cust,
        contacts=contacts,
        ident=ident,
        notes=notes,
        activities=activities,
        inquiries=[],
        viewings=[],
        revealed=revealed,
    )


@crm_bp.post("/<int:customer_id>/notes")
@require_permission("customers.edit")
def add_note(customer_id: int) -> WerkzeugResponse:
    cust = g.db.get(Customer, customer_id)
    if cust is None or not can_access_customer(g.db, current_user, cust):
        flash("Customer not found or access denied.", "danger")
        return redirect(url_for("crm.list_customers"))
    text = request.form.get("note_text", "").strip()
    if text:
        g.db.add(CustomerNote(customer_id=cust.id, author_user_id=current_user.id, note_text=text))
        log_customer_interaction(
            g.db,
            customer=cust,
            actor_user_id=current_user.id,
            activity_type="note_added",
            summary="Added CRM note.",
        )
        g.db.commit()
    return redirect(url_for("crm.customer_360", customer_id=customer_id))


@crm_bp.get("/export")
@require_permission("customers.export")
def export_csv() -> Response:
    customers = list_accessible_customers(g.db, current_user)
    csv_text = export_customers_csv(g.db, actor=current_user, customers=customers)
    g.db.commit()
    return Response(
        csv_text,
        mimetype="text/csv",
        headers={"Content-Disposition": 'attachment; filename="customers_export.csv"'},
    )


@crm_bp.post("/merge")
@require_permission("customers.merge")
def merge() -> WerkzeugResponse:
    primary_id = request.form.get("primary_id", type=int)
    dup_id = request.form.get("duplicate_id", type=int)
    p = g.db.get(Customer, primary_id) if primary_id else None
    d = g.db.get(Customer, dup_id) if dup_id else None
    if p and d:
        merge_customers(g.db, actor=current_user, primary=p, duplicate=d)
        g.db.commit()
        flash(f"Merged customer #{d.id} into #{p.id}.", "success")
    return redirect(url_for("crm.list_customers"))
