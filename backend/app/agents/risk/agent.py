"""Risk Agent: Isolation Forest anomaly scoring, duplicate/consistency/staleness checks."""

import statistics
import time

import numpy as np
from sklearn.ensemble import IsolationForest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.disclaimers import ANOMALY_DISCLAIMER
from app.core.errors import AppError
from app.core.security import sanitize_untrusted_text
from app.data_pipeline.freshness import is_stale
from app.db.models.analytics import RiskFlag
from app.db.models.engagement import ReviewQueue
from app.db.models.listings import Property
from app.schemas.agents import AgentResult
from app.schemas.risk import RiskAgentOutput, RiskSignal


class RiskAgent:
    """Investigates potential listing anomalies, duplicates, staleness, and consistency."""

    model_version = "iforest-risk-v1"

    def run(
        self,
        db: Session,
        *,
        property_id: int,
        trace_id: str = "",
        persist_flags: bool = True,
    ) -> AgentResult[RiskAgentOutput]:
        start = time.perf_counter()
        prop = db.get(Property, property_id)
        if prop is None:
            raise AppError(code="not_found", message="Property not found", status_code=404)

        signals: list[RiskSignal] = []
        evidence_ids = [f"prop:{prop.id}"]
        warnings: list[str] = []

        # 1. Prompt-injection check on untrusted listing text
        _cleaned_desc, desc_inj = sanitize_untrusted_text(f"{prop.title} {prop.description}")
        if desc_inj:
            signals.append(
                RiskSignal(
                    flag_type="untrusted_instruction_text",
                    severity="medium",
                    score=0.70,
                    reason="Potential issue — needs review: listing text contains instruction-like content.",
                    evidence_ids=[f"prop:{prop.id}"],
                )
            )

        # 2. Duplicate candidate check
        if prop.duplicate_cluster_id is not None:
            signals.append(
                RiskSignal(
                    flag_type="duplicate_candidate",
                    severity="medium",
                    score=0.65,
                    reason=(
                        f"Potential issue — needs review: belongs to duplicate cluster "
                        f"{prop.duplicate_cluster_id} (is_canonical={prop.is_canonical})."
                    ),
                    evidence_ids=[f"prop:{prop.id}", f"cluster:{prop.duplicate_cluster_id}"],
                )
            )
            evidence_ids.append(f"cluster:{prop.duplicate_cluster_id}")

        # 3. Staleness check
        stale_days = get_settings().stale_listing_days
        if is_stale(prop.last_updated, threshold_days=stale_days):
            signals.append(
                RiskSignal(
                    flag_type="stale_listing",
                    severity="low",
                    score=0.45,
                    reason=f"Potential issue — needs review: listing older than {stale_days} days.",
                    evidence_ids=[f"prop:{prop.id}"],
                )
            )

        # 4. Consistency checks
        if prop.property_type == "plot" and (prop.bedrooms or 0) > 0:
            signals.append(
                RiskSignal(
                    flag_type="attribute_inconsistency",
                    severity="medium",
                    score=0.75,
                    reason="Potential issue — needs review: plot listing specifies bedrooms > 0.",
                    evidence_ids=[f"prop:{prop.id}"],
                )
            )
        if prop.property_type == "house" and prop.bedrooms is not None and prop.bedrooms == 0:
            signals.append(
                RiskSignal(
                    flag_type="attribute_inconsistency",
                    severity="medium",
                    score=0.65,
                    reason="Potential issue — needs review: house listing specifies 0 bedrooms.",
                    evidence_ids=[f"prop:{prop.id}"],
                )
            )

        # 5. Isolation Forest anomaly detection across peers of same (property_type, purpose)
        peer_stmt = select(Property).where(
            Property.property_type == prop.property_type,
            Property.purpose == prop.purpose,
        )
        if prop.city_id is not None:
            peer_stmt = peer_stmt.where(Property.city_id == prop.city_id)
        peers = list(db.scalars(peer_stmt.limit(500)).all())
        if len(peers) >= 15:
            same_loc_ppsf = [
                p.price_per_sqft for p in peers if p.location_id == prop.location_id
            ]
            med_ppsf = statistics.median(same_loc_ppsf or [p.price_per_sqft for p in peers])
            med_ppsf = max(med_ppsf, 1.0)

            feat_matrix = np.asarray(
                [
                    [
                        p.price_per_sqft,
                        p.area_sqft,
                        float(p.bedrooms or 0),
                        float(len(p.description or "")),
                        p.price_per_sqft / med_ppsf,
                    ]
                    for p in peers
                ],
                dtype=np.float64,
            )
            iso = IsolationForest(contamination=0.05, random_state=42, n_estimators=100)
            iso.fit(feat_matrix)

            target_vec = np.asarray(
                [
                    [
                        prop.price_per_sqft,
                        prop.area_sqft,
                        float(prop.bedrooms or 0),
                        float(len(prop.description or "")),
                        prop.price_per_sqft / med_ppsf,
                    ]
                ],
                dtype=np.float64,
            )
            pred = int(iso.predict(target_vec)[0])
            ratio = round(prop.price_per_sqft / med_ppsf, 2)
            if pred == -1 or prop.is_outlier or ratio >= 2.2 or ratio <= 0.4:
                score = round(min(0.95, 0.55 + abs(ratio - 1.0) * 0.15), 3)
                signals.append(
                    RiskSignal(
                        flag_type="price_anomaly",
                        severity="high" if ratio >= 2.2 or ratio <= 0.4 else "medium",
                        score=score,
                        reason=(
                            f"Potential issue — needs review: price/sqft is {ratio}x area median "
                            f"(Isolation Forest anomaly)."
                        ),
                        evidence_ids=[f"prop:{prop.id}", f"model:{self.model_version}"],
                    )
                )
                evidence_ids.append(f"model:{self.model_version}")
        elif prop.is_outlier:
            signals.append(
                RiskSignal(
                    flag_type="price_anomaly",
                    severity="high",
                    score=0.80,
                    reason=f"Potential issue — needs review: {prop.outlier_reason or 'flagged outlier'}.",
                    evidence_ids=[f"prop:{prop.id}"],
                )
            )

        overall_score = round(max((s.score for s in signals), default=0.10), 3)
        risk_level = (
            "high" if overall_score >= 0.75 else ("medium" if overall_score >= 0.45 else "low")
        )
        needs_review = overall_score >= 0.55

        if persist_flags and signals:
            for sig in signals:
                db.add(
                    RiskFlag(
                        property_id=prop.id,
                        source_id=prop.source_id,
                        observed_at=prop.observed_at,
                        flag_type=sig.flag_type,
                        score=sig.score,
                        reason=sig.reason,
                        evidence_ids=sig.evidence_ids,
                        status="needs_review",
                    )
                )
            if needs_review:
                db.add(
                    ReviewQueue(
                        item_type="risk_flag",
                        reference_id=str(prop.id),
                        confidence=overall_score,
                        reason=signals[0].reason,
                        payload_json={"property_id": prop.id, "risk_level": risk_level},
                        status="pending",
                    )
                )
            db.flush()

        latency_ms = int((time.perf_counter() - start) * 1000)
        return AgentResult[RiskAgentOutput](
            status="ok",
            result=RiskAgentOutput(
                property_id=prop.id,
                overall_risk_score=overall_score,
                risk_level=risk_level,  # type: ignore[arg-type]
                needs_human_review=needs_review,
                signals=signals,
                limitation_note=ANOMALY_DISCLAIMER,
            ),
            evidence_ids=list(dict.fromkeys(evidence_ids)),
            assumptions=["Anomaly detection uses Isolation Forest + rule-based consistency checks."],
            confidence="medium",
            confidence_score=0.72,
            warnings=warnings,
            model_version=self.model_version,
            latency_ms=latency_ms,
            trace_id=trace_id,
        )
