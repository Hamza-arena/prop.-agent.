"""WSGI entrypoint for Flask application."""

import logging
import os
import threading

from sqlalchemy import select

from app.flask_app import create_flask_app

app = create_flask_app()


def _promote_bootstrap_superadmin() -> None:
    """Idempotently promote an existing user specified by BOOTSTRAP_SUPERADMIN_EMAIL."""
    email = os.environ.get("BOOTSTRAP_SUPERADMIN_EMAIL", "").strip().lower()
    if not email:
        return
    try:
        from app.db.models.auth import Role, User
        from app.db.session import get_session_factory
        from app.permissions.policy import record_audit
        from app.permissions.registry import seed_roles_and_permissions

        with get_session_factory()() as db:
            seed_roles_and_permissions(db)
            role = db.scalar(select(Role).where(Role.name == "super_admin"))
            user = db.scalar(select(User).where(User.email == email))
            if role is not None and user is not None and user.role_id != role.id:
                old_role = db.get(Role, user.role_id)
                user.role_id = role.id
                user.is_active = True
                user.status = "active"
                user.permissions_version = (user.permissions_version or 1) + 1
                record_audit(
                    db,
                    actor_user_id=None,
                    action="superadmin_bootstrapped",
                    resource_type="user",
                    resource_id=str(user.id),
                    target_type="user",
                    target_id=str(user.id),
                    before_json={"role": old_role.name if old_role else None},
                    after_json={"role": "super_admin"},
                )
                db.commit()
    except Exception as exc:
        logging.getLogger(__name__).warning("Bootstrap superadmin skipped/failed: %s", exc)


def _background_startup_tasks() -> None:
    _promote_bootstrap_superadmin()
    try:
        from scripts.seed_db import DEFAULT_CSV_PATH, seed_from_csv

        if DEFAULT_CSV_PATH.is_file():
            seed_from_csv(DEFAULT_CSV_PATH, limit=5000, batch_size=1000)
    except Exception as exc:
        logging.getLogger(__name__).warning("Background CSV seed skipped/failed: %s", exc)


threading.Thread(target=_background_startup_tasks, daemon=True).start()
