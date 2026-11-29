"""Canonical permission registry and default role-permission matrix."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.auth import Permission, Role, RolePermission

# (key, category, description)
PERMISSION_DEFINITIONS: tuple[tuple[str, str, str], ...] = (
    # Properties
    ("properties.view_public", "properties", "View public available listings"),
    ("properties.view_internal", "properties", "View internal/draft/withdrawn listings"),
    ("properties.create", "properties", "Create property listings"),
    ("properties.edit_own", "properties", "Edit own property listings"),
    ("properties.edit_any", "properties", "Edit any property listing"),
    ("properties.delete", "properties", "Delete property listings"),
    ("properties.change_status", "properties", "Transition property lifecycle status"),
    # Customers
    ("customers.view_own", "customers", "View assigned customers"),
    ("customers.view_all", "customers", "View all customers"),
    ("customers.create", "customers", "Create customer records"),
    ("customers.edit", "customers", "Edit customer records"),
    ("customers.delete", "customers", "Delete/anonymize customer records"),
    ("customers.reveal_identity", "customers", "Reveal encrypted CNIC/identity (audited)"),
    ("customers.export", "customers", "Export customer CSV (audited)"),
    ("customers.merge", "customers", "Merge duplicate customers"),
    # Offers
    ("offers.create", "offers", "Submit property offers"),
    ("offers.view_own", "offers", "View own offers and waiting-list position"),
    ("offers.view_all", "offers", "View all offers"),
    ("offers.respond", "offers", "Accept, reject, or counter offers"),
    ("offers.manage_waiting_list", "offers", "Manage property waiting lists"),
    # Sales & Payments
    ("sales.create", "sales", "Create bookings and sales"),
    ("sales.view_own", "sales", "View own sales"),
    ("sales.view_all", "sales", "View all sales"),
    ("sales.cancel", "sales", "Cancel a sale"),
    ("payments.record", "payments", "Record payments"),
    ("payments.view_own", "payments", "View own payments"),
    ("payments.view_all", "payments", "View all payments"),
    ("payments.void", "payments", "Void receipts/payments"),
    ("payments.refund", "payments", "Issue refunds"),
    ("payments.issue_receipt", "payments", "Issue payment receipts"),
    # Analytics & Reports
    ("analytics.dashboard_own", "analytics", "View own dashboard metrics"),
    ("analytics.dashboard_all", "analytics", "View organization-wide dashboards"),
    ("analytics.reports_own", "analytics", "Generate and download own reports"),
    ("analytics.reports_all", "analytics", "View all reports"),
    ("analytics.export", "analytics", "Export analytics data"),
    # AI Tools
    ("ai.research", "ai", "Run multi-agent AI research"),
    ("ai.valuation", "ai", "Run ML property valuation"),
    ("ai.investment_sim", "ai", "Run investment simulator"),
    ("ai.document_review", "ai", "Upload and review own documents via OCR"),
    # Admin
    ("admin.users.view", "admin", "View user list"),
    ("admin.users.create", "admin", "Create/invite users"),
    ("admin.users.edit", "admin", "Edit users"),
    ("admin.users.assign_role", "admin", "Assign or change user roles"),
    ("admin.users.suspend", "admin", "Suspend or activate users"),
    ("admin.users.delete", "admin", "Soft-delete or purge users"),
    ("admin.permissions.grant", "admin", "Grant or lock permissions for Co-Admins/users"),
    ("admin.cities.manage", "admin", "Create, edit, activate/deactivate cities"),
    ("admin.areas.manage", "admin", "Manage areas and sub-areas"),
    ("admin.cost_profiles.manage", "admin", "Edit city/province cost profiles"),
    ("admin.data.import", "admin", "Import CSV/JSON property data"),
    ("admin.review_queue.resolve", "admin", "Resolve human review queue items"),
    ("admin.models.view", "admin", "View ML model registry"),
    ("admin.models.retrain", "admin", "Trigger ML model retraining"),
    ("admin.eval.run", "admin", "View and run evaluation suites"),
    ("admin.settings.manage", "admin", "Manage application settings"),
    ("admin.audit.view", "admin", "View security audit log"),
)

ALL_PERMISSION_KEYS: tuple[str, ...] = tuple(p[0] for p in PERMISSION_DEFINITIONS)

ROLE_DEFAULTS: dict[str, tuple[str, ...]] = {
    "super_admin": ALL_PERMISSION_KEYS,
    "co_admin": (
        # Co-Admins start with read-only public/internal view + own AI/dashboard;
        # admin capabilities are explicitly granted/locked by Super Admin.
        "properties.view_public",
        "properties.view_internal",
        "analytics.dashboard_own",
        "analytics.reports_own",
        "ai.research",
        "ai.valuation",
        "ai.investment_sim",
        "ai.document_review",
    ),
    "sales_agent": (
        "properties.view_public",
        "properties.view_internal",
        "properties.create",
        "properties.edit_own",
        "properties.change_status",
        "customers.view_own",
        "customers.create",
        "customers.edit",
        "offers.create",
        "offers.view_own",
        "offers.respond",
        "offers.manage_waiting_list",
        "sales.create",
        "sales.view_own",
        "payments.record",
        "payments.view_own",
        "payments.issue_receipt",
        "analytics.dashboard_own",
        "analytics.reports_own",
        "ai.research",
        "ai.valuation",
        "ai.investment_sim",
        "ai.document_review",
    ),
    "customer": (
        "properties.view_public",
        "offers.create",
        "offers.view_own",
        "payments.view_own",
        "analytics.dashboard_own",
        "analytics.reports_own",
        "ai.research",
        "ai.valuation",
        "ai.investment_sim",
        "ai.document_review",
    ),
}


def seed_roles_and_permissions(db: Session) -> None:
    """Idempotently seed all 4 canonical roles, all permissions, and role_permissions."""
    role_map: dict[str, Role] = {r.name: r for r in db.scalars(select(Role)).all()}
    for role_name in ("super_admin", "co_admin", "sales_agent", "customer"):
        if role_name not in role_map:
            role = Role(name=role_name, description=role_name.replace("_", " ").title())
            db.add(role)
            db.flush()
            role_map[role_name] = role

    perm_map: dict[str, Permission] = {p.key: p for p in db.scalars(select(Permission)).all()}
    for key, category, desc in PERMISSION_DEFINITIONS:
        if key not in perm_map:
            perm = Permission(key=key, category=category, description=desc)
            db.add(perm)
            db.flush()
            perm_map[key] = perm

    existing_links = {
        (rp.role_id, rp.permission_id) for rp in db.scalars(select(RolePermission)).all()
    }
    for role_name, keys in ROLE_DEFAULTS.items():
        role_id = role_map[role_name].id
        for key in keys:
            perm_id = perm_map[key].id
            if (role_id, perm_id) not in existing_links:
                db.add(RolePermission(role_id=role_id, permission_id=perm_id))
                existing_links.add((role_id, perm_id))
    db.flush()
