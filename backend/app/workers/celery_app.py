"""Celery background worker configuration."""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "propagent",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Karachi",
    enable_utc=True,
)


@celery_app.task(name="propagent.ping")
def ping() -> str:
    """Health-check task for Celery worker."""
    return "pong"


@celery_app.task(name="propagent.expire_stale_offers")
def expire_stale_offers_task() -> int:
    """Expire stale open offers."""
    from app.db.session import get_session_factory
    from app.services.sales import expire_stale_offers

    factory = get_session_factory()
    with factory() as db:
        count = expire_stale_offers(db)
        db.commit()
        return count


@celery_app.task(name="propagent.mark_overdue_installments")
def mark_overdue_installments_task() -> int:
    """Mark past-due installments as overdue."""
    from app.db.session import get_session_factory
    from app.services.sales import mark_overdue_installments

    factory = get_session_factory()
    with factory() as db:
        count = mark_overdue_installments(db)
        db.commit()
        return count
