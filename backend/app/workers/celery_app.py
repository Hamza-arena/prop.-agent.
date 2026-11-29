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


@celery_app.task(name="propagent.ping")  # type: ignore[untyped-decorator]
def ping() -> str:
    """Health-check task for Celery worker."""
    return "pong"
