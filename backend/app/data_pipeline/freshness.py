"""Data freshness and staleness checks."""

from datetime import UTC, datetime, timedelta


def is_stale(
    last_updated: datetime,
    *,
    threshold_days: int = 30,
    now: datetime | None = None,
) -> bool:
    """Return True if a listing's last_updated timestamp exceeds threshold_days."""
    ref = now or datetime.now(UTC)
    ts = last_updated if last_updated.tzinfo is not None else last_updated.replace(tzinfo=UTC)
    return (ref - ts) > timedelta(days=threshold_days)
