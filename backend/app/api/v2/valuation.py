"""FastAPI v2.4.3 ML Serving router: /valuation, /rent-estimate, /models/public-versions, /admin/models/versions."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v2.deps import SessionPrincipal, get_db, require_csrf, require_v2_permission
from app.contracts.requests import PropertyValuationRequest, ValuationCompareRequest
from app.contracts.responses import (
    ModelVersionListResponse,
    ModelVersionResponse,
    PublicModelVersionListResponse,
    PublicModelVersionResponse,
    RentEstimateResponse,
    ValuationCompareResponse,
    ValuationResponse,
)
from app.data_pipeline.normalizers import normalize_area_sqft
from app.db.models.engagement import ModelRegistry
from app.db.models.listings import Property
from app.ml.serving import predict_valuation, seed_default_model_versions

router = APIRouter(prefix="/api/v1", tags=["ML Serving"])

_ALL_HUMAN_ROLES: tuple[str, ...] = ("user", "data_curator", "model_operator", "admin")
_INTERNAL_MODEL_ROLES: tuple[str, ...] = ("model_operator", "admin")


def _ml_uuid(kind: str, raw_id: int) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"propagent:{kind}:{raw_id}")


def _resolve_property_by_uuid(db: Session, prop_uuid: uuid.UUID) -> Property:
    for row in db.scalars(select(Property)).all():
        if _ml_uuid("property", row.id) == prop_uuid:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")


def _extract_features_for_request(
    db: Session,
    payload: PropertyValuationRequest,
    *,
    purpose: str,
) -> tuple[uuid.UUID, float, int | None, int | None, str, float | None, float | None, float]:
    if payload.property_id is not None:
        prop = _resolve_property_by_uuid(db, payload.property_id)
        default_ppsf = 75.0 if purpose == "rent" else max(float(prop.price_per_sqft), 1000.0)
        return (
            payload.property_id,
            float(prop.area_sqft),
            prop.bedrooms,
            prop.bathrooms,
            prop.property_type,
            prop.latitude,
            prop.longitude,
            default_ppsf,
        )

    assert payload.area_value is not None and payload.area_unit is not None
    unit_map = {"marla": "marla", "kanal": "kanal", "sq_ft": "sqft", "sq_yd": "sqyd"}
    area_sqft, _, _ = normalize_area_sqft(float(payload.area_value), unit_map[payload.area_unit])
    default_ppsf = 75.0 if purpose == "rent" else 16000.0
    synthetic_prop_id = uuid.uuid4()
    return (
        synthetic_prop_id,
        area_sqft,
        payload.bedrooms,
        int(payload.bathrooms) if payload.bathrooms is not None else None,
        payload.property_type or "house",
        None,
        None,
        default_ppsf,
    )


@router.post("/valuation", response_model=ValuationResponse)
def estimate_sale_valuation(
    payload: PropertyValuationRequest,
    principal: SessionPrincipal = Depends(require_v2_permission("valuations:read", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ValuationResponse:
    """Estimate asking-price sale valuation with calibrated conformal bounds."""
    assert principal.user.id > 0
    prop_uuid, area_sqft, beds, baths, ptype, lat, lng, ppsf = _extract_features_for_request(
        db, payload, purpose="sale"
    )
    pred = predict_valuation(
        db,
        purpose="sale",
        area_sqft=area_sqft,
        bedrooms=beds,
        bathrooms=baths,
        property_type=ptype,
        latitude=lat,
        longitude=lng,
        area_median_ppsf=ppsf,
    )
    db.commit()
    return ValuationResponse(
        id=uuid.uuid4(),
        property_id=prop_uuid,
        listing_id=payload.listing_id,
        model_version_id=_ml_uuid("model_version", pred.model_version.id),
        estimated_asking_price_pkr=pred.estimate_pkr,
        lower_bound_pkr=pred.lower_bound_pkr,
        upper_bound_pkr=pred.upper_bound_pkr,
        confidence=pred.confidence,
        observed_at=pred.observed_at,
        limitations=pred.limitations,
    )


@router.post("/valuation/compare", response_model=ValuationCompareResponse)
def compare_valuations(
    payload: ValuationCompareRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("valuations:read", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ValuationCompareResponse:
    """Compare asking-price valuations across 2 to 5 properties."""
    assert principal.user.id > 0
    items: list[ValuationResponse] = []
    for prop_uuid in payload.property_ids:
        prop = _resolve_property_by_uuid(db, prop_uuid)
        pred = predict_valuation(
            db,
            purpose="sale",
            area_sqft=float(prop.area_sqft),
            bedrooms=prop.bedrooms,
            bathrooms=prop.bathrooms,
            property_type=prop.property_type,
            latitude=prop.latitude,
            longitude=prop.longitude,
            area_median_ppsf=max(float(prop.price_per_sqft), 1000.0),
        )
        items.append(
            ValuationResponse(
                id=uuid.uuid4(),
                property_id=prop_uuid,
                model_version_id=_ml_uuid("model_version", pred.model_version.id),
                estimated_asking_price_pkr=pred.estimate_pkr,
                lower_bound_pkr=pred.lower_bound_pkr,
                upper_bound_pkr=pred.upper_bound_pkr,
                confidence=pred.confidence,
                observed_at=pred.observed_at,
                limitations=pred.limitations,
            )
        )
    db.commit()
    return ValuationCompareResponse(items=items, trace_id=request.state.trace_id)


@router.post("/rent-estimate", response_model=RentEstimateResponse)
def estimate_monthly_rent(
    payload: PropertyValuationRequest,
    principal: SessionPrincipal = Depends(require_v2_permission("valuations:read", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> RentEstimateResponse:
    """Estimate monthly rental asking price using the separate rent model registry."""
    assert principal.user.id > 0
    prop_uuid, area_sqft, beds, baths, ptype, lat, lng, ppsf = _extract_features_for_request(
        db, payload, purpose="rent"
    )
    pred = predict_valuation(
        db,
        purpose="rent",
        area_sqft=area_sqft,
        bedrooms=beds,
        bathrooms=baths,
        property_type=ptype,
        latitude=lat,
        longitude=lng,
        area_median_ppsf=ppsf,
    )
    db.commit()
    return RentEstimateResponse(
        property_id=prop_uuid if payload.property_id is not None else None,
        estimated_monthly_rent_pkr=pred.estimate_pkr,
        lower_bound_pkr=pred.lower_bound_pkr,
        upper_bound_pkr=pred.upper_bound_pkr,
        confidence=pred.confidence,
        model_version_id=_ml_uuid("model_version", pred.model_version.id),
        limitations=pred.limitations,
    )


@router.get("/models/public-versions", response_model=PublicModelVersionListResponse)
def list_public_model_versions(db: Session = Depends(get_db)) -> PublicModelVersionListResponse:
    """Public-safe model version metadata (no internal params, paths, or private metrics)."""
    rows = list(
        db.scalars(
            select(ModelRegistry)
            .where(ModelRegistry.status.in_(("approved", "active", "retired")))
            .order_by(ModelRegistry.id.asc())
        ).all()
    )
    if not rows:
        rows = seed_default_model_versions(db)
        db.commit()

    items: list[PublicModelVersionResponse] = []
    for row in rows:
        meta = row.public_safe_metadata or {}
        summary = str(meta.get("evaluation_summary", f"{row.model_name} {row.version} active."))
        raw_lims = meta.get("limitations", [])
        lims = [str(x) for x in raw_lims] if isinstance(raw_lims, list) else []
        status_val = row.status if row.status in {"approved", "active", "retired"} else "active"
        items.append(
            PublicModelVersionResponse(
                model_name=row.model_name,
                version=row.version,
                status=status_val,  # type: ignore[arg-type]
                evaluation_summary=summary,
                limitations=lims,
            )
        )
    return PublicModelVersionListResponse(items=items, total=len(items))


@router.get("/admin/models/versions", response_model=ModelVersionListResponse)
def list_internal_model_versions(
    principal: SessionPrincipal = Depends(
        require_v2_permission("models:read", _INTERNAL_MODEL_ROLES)
    ),
    db: Session = Depends(get_db),
) -> ModelVersionListResponse:
    """Internal model version registry restricted to model_operator and admin."""
    assert principal.user.id > 0
    rows = list(db.scalars(select(ModelRegistry).order_by(ModelRegistry.id.asc())).all())
    if not rows:
        rows = seed_default_model_versions(db)
        db.commit()

    items = [
        ModelVersionResponse(
            id=_ml_uuid("model_version", r.id),
            model_name=r.model_name,
            version=r.version,
            status=r.status,
            approved_at=r.approved_at,
            public_safe_metadata=r.public_safe_metadata or {},
        )
        for r in rows
    ]
    return ModelVersionListResponse(items=items, total=len(items))
