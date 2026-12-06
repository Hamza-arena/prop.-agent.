"""Source reliability scoring and timestamp freshness semantics."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Literal

ReliabilityStatus = Literal["unrated", "provisional", "established", "degraded"]


def compute_source_reliability(
    *,
    sample_size: int,
    reliability_score: float,
    last_sync: datetime | None,
    stale_days: int = 30,
    now: datetime | None = None,
) -> ReliabilityStatus:
    """Classify a data source's operational reliability status."""
    if sample_size <= 0:
        return "unrated"

    ref = now or datetime.now(UTC)
    if last_sync is not None:
        sync_dt = last_sync if last_sync.tzinfo else last_sync.replace(tzinfo=UTC)
        if (ref - sync_dt) > timedelta(days=stale_days * 2) or reliability_score < 0.45:
            return "degraded"

    if sample_size >= 50 and reliability_score >= 0.75:
        return "established"
    return "provisional"
