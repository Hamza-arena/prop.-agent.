"""Valuation Agent returning the standard AgentResult envelope."""

import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.models.geo import Area, CitySetting
from app.db.models.listings import Property
from app.ml.inference import estimate_property_value
from app.ml.training import ValuationModelBundle
from app.schemas.agents import AgentResult
from app.schemas.valuation import ValuationAgentOutput, ValuationRequest


class ValuationAgent:
    """Deterministic ML valuation agent with conformal prediction intervals."""

    def run(
        self,
        db: Session,
        *,
        request: ValuationRequest,
        bundle: ValuationModelBundle | None = None,
        trace_id: str = "",
    ) -> AgentResult[ValuationAgentOutput]:
        start = time.perf_counter()
        if request.property_id is not None and db.get(Property, request.property_id) is None:
            raise AppError(code="not_found", message="Property not found", status_code=404)

        # Per-city / per-area coverage gating (MIN_COMPS_FOR_VALUATION)
        target_city_id: int | None = None
        if request.property_id is not None:
            prop_obj = db.get(Property, request.property_id)
            if prop_obj is not None:
                target_city_id = prop_obj.city_id
        elif request.canonical_code:
            area_obj = db.scalar(select(Area).where(Area.canonical_code == request.canonical_code))
            if area_obj is not None:
                target_city_id = area_obj.city_id

        if target_city_id is not None:
            city_setting = db.scalar(
                select(CitySetting).where(CitySetting.city_id == target_city_id)
            )
            min_comps = city_setting.min_comps_for_valuation if city_setting else 5
            city_sale_count = int(
                db.scalar(
                    select(func.count(Property.id)).where(
                        Property.city_id == target_city_id,
                        Property.purpose == "sale",
                        Property.is_canonical.is_(True),
                    )
                )
                or 0
            )
            if city_sale_count < min_comps:
                return AgentResult[ValuationAgentOutput](
                    status="insufficient_evidence",
                    result=None,
                    evidence_ids=[],
                    assumptions=[],
                    confidence="low",
                    confidence_score=0.1,
                    warnings=[
                        f"Insufficient data for this city/area ({city_sale_count} < {min_comps} required comparables)."
                    ],
                    model_version="gated",
                    latency_ms=int((time.perf_counter() - start) * 1000),
                    trace_id=trace_id,
                )

        try:
            output, evidence_ids, conf_label, conf_score, warnings = estimate_property_value(
                db,
                property_id=request.property_id,
                canonical_code=request.canonical_code,
                property_type=request.property_type,
                area_sqft=request.area_sqft,
                bedrooms=request.bedrooms,
                bathrooms=request.bathrooms,
                asking_price_pkr=request.asking_price_pkr,
                bundle=bundle,
            )
            latency_ms = int((time.perf_counter() - start) * 1000)
            return AgentResult[ValuationAgentOutput](
                status="ok" if output.comparables_count > 0 else "partial",
                result=output,
                evidence_ids=evidence_ids,
                assumptions=[
                    "Estimate based on comparable asking prices and society price-per-sqft patterns.",
                    "80% split-conformal prediction interval.",
                ],
                confidence=conf_label,  # type: ignore[arg-type]
                confidence_score=conf_score,
                warnings=warnings,
                model_version=output.model_version,
                latency_ms=latency_ms,
                trace_id=trace_id,
            )
        except Exception as exc:
            latency_ms = int((time.perf_counter() - start) * 1000)
            return AgentResult[ValuationAgentOutput](
                status="insufficient_evidence",
                result=None,
                evidence_ids=[],
                assumptions=[],
                confidence="low",
                confidence_score=0.1,
                warnings=[f"Valuation unavailable: {exc}"],
                model_version="unavailable",
                latency_ms=latency_ms,
                trace_id=trace_id,
            )
