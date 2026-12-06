"""FastAPI v2.4.3 Properties, Hard-Filter Search, Map Search, and Listings router."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v2.deps import get_db
from app.contracts.responses import (
    ListingResponse,
    MapSearchResponse,
    PropertyDetailResponse,
    PropertySearchResponse,
    PropertySummaryResponse,
)
from app.db.models.geo import City
from app.db.models.inventory import Listing
from app.db.models.listings import Property, PropertyFeature
from app.retrieval.bm25 import BM25Scorer

router = APIRouter(prefix="/api/v1/properties", tags=["Properties"])


def _entity_uuid(kind: str, raw_id: int) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"propagent:{kind}:{raw_id}")


def _freshness_status(
    ts: datetime | None, *, now: datetime | None = None
) -> Literal["fresh", "current", "stale", "old", "unknown"]:
    if ts is None:
        return "unknown"
    ref = now or datetime.now(UTC)
    dt = ts if ts.tzinfo else ts.replace(tzinfo=UTC)
    age = ref - dt
    if age <= timedelta(days=3):
        return "fresh"
    if age <= timedelta(days=14):
        return "current"
    if age <= timedelta(days=30):
        return "stale"
    return "old"


def _to_property_summary(prop: Property) -> PropertySummaryResponse:
    unit = prop.original_area_unit.strip().lower()
    norm_unit: Literal["marla", "kanal", "sq_ft", "sq_yd"]
    if unit in {"kanal"}:
        norm_unit = "kanal"
    elif unit in {"sqft", "sq_ft", "sq ft"}:
        norm_unit = "sq_ft"
    elif unit in {"sqyd", "sq_yd", "sq yd"}:
        norm_unit = "sq_yd"
    else:
        norm_unit = "marla"

    return PropertySummaryResponse(
        id=_entity_uuid("property", prop.id),
        title=prop.title,
        city_id=_entity_uuid("city", prop.city_id or 0),
        area_id=_entity_uuid("area", prop.area_id) if prop.area_id else None,
        sub_area_id=_entity_uuid("sub_area", prop.sub_area_id) if prop.sub_area_id else None,
        property_type=prop.property_type,
        purpose="rent" if prop.purpose == "rent" else "sale",
        asking_price_pkr=Decimal(prop.price_pkr),
        currency="PKR",
        area_value=Decimal(str(max(prop.original_area_value, 0.01))),
        area_unit=norm_unit,
        bedrooms=prop.bedrooms,
        bathrooms=Decimal(str(prop.bathrooms)) if prop.bathrooms is not None else None,
        latitude=Decimal(str(prop.latitude)) if prop.latitude is not None else None,
        longitude=Decimal(str(prop.longitude)) if prop.longitude is not None else None,
        freshness_status=_freshness_status(prop.last_updated),
    )


def _resolve_property_by_uuid(db: Session, prop_uuid: uuid.UUID) -> Property | None:
    for prop in db.scalars(select(Property)).all():
        if _entity_uuid("property", prop.id) == prop_uuid:
            return prop
    return None


@router.get("", response_model=PropertySearchResponse)
def list_and_search_properties(
    request: Request,
    q: str | None = Query(default=None, max_length=300),
    city_name: str | None = Query(default=None, max_length=64),
    purpose: Literal["sale", "rent"] | None = Query(default=None),
    property_type: Literal["house", "plot", "apartment"] | None = Query(default=None),
    price_min_pkr: Decimal | None = Query(default=None, ge=0),
    price_max_pkr: Decimal | None = Query(default=None, gt=0),
    bedrooms_min: int | None = Query(default=None, ge=0, le=30),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PropertySearchResponse:
    """Search canonical properties with hard SQL filters enforced strictly BEFORE ranking."""
    stmt = select(Property).where(
        Property.status.in_(("available", "active")),
        Property.is_canonical.is_(True),
    )
    if city_name:
        city = db.scalar(select(City).where(func.lower(City.name) == city_name.strip().lower()))
        if city is None:
            return PropertySearchResponse(
                items=[],
                total=0,
                filters_applied={"city_name": city_name, "unresolved": True},
                trace_id=request.state.trace_id,
            )
        stmt = stmt.where(Property.city_id == city.id)
    if purpose:
        stmt = stmt.where(Property.purpose == purpose)
    if property_type:
        stmt = stmt.where(Property.property_type == property_type)
    if price_min_pkr is not None:
        stmt = stmt.where(Property.price_pkr >= int(price_min_pkr))
    if price_max_pkr is not None:
        stmt = stmt.where(Property.price_pkr <= int(price_max_pkr))
    if bedrooms_min is not None:
        stmt = stmt.where(Property.bedrooms >= bedrooms_min)

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    candidates = list(db.scalars(stmt.order_by(Property.id.desc()).limit(500)).all())

    if q and q.strip() and candidates:
        docs = [f"{p.title} {p.description} {p.raw_location_text}" for p in candidates]
        scores = BM25Scorer(docs).score_all(q.strip())
        ranked = [
            p
            for _, p in sorted(
                zip(scores, candidates, strict=False),
                key=lambda item: item[0],
                reverse=True,
            )
        ]
    else:
        ranked = candidates

    paged = ranked[offset : offset + limit]
    return PropertySearchResponse(
        items=[_to_property_summary(p) for p in paged],
        total=total,
        filters_applied={
            "q": q,
            "city_name": city_name,
            "purpose": purpose,
            "property_type": property_type,
            "price_min_pkr": str(price_min_pkr) if price_min_pkr is not None else None,
            "price_max_pkr": str(price_max_pkr) if price_max_pkr is not None else None,
            "bedrooms_min": bedrooms_min,
        },
        trace_id=request.state.trace_id,
    )


@router.get("/search/map", response_model=MapSearchResponse)
def map_search_properties(
    request: Request,
    min_lat: Decimal = Query(default=Decimal("31.0")),
    min_lng: Decimal = Query(default=Decimal("74.0")),
    max_lat: Decimal = Query(default=Decimal("32.0")),
    max_lng: Decimal = Query(default=Decimal("75.0")),
    purpose: Literal["sale", "rent"] | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
) -> MapSearchResponse:
    """Return geo-bounded canonical properties within the requested map viewport."""
    stmt = select(Property).where(
        Property.status.in_(("available", "active")),
        Property.is_canonical.is_(True),
        Property.latitude.is_not(None),
        Property.longitude.is_not(None),
        Property.latitude >= float(min_lat),
        Property.latitude <= float(max_lat),
        Property.longitude >= float(min_lng),
        Property.longitude <= float(max_lng),
    )
    if purpose:
        stmt = stmt.where(Property.purpose == purpose)
    rows = list(db.scalars(stmt.order_by(Property.id.desc()).limit(limit)).all())
    return MapSearchResponse(
        items=[_to_property_summary(p) for p in rows],
        total=len(rows),
        bounds=[min_lat, min_lng, max_lat, max_lng],
        trace_id=request.state.trace_id,
    )


@router.get("/{property_id}", response_model=PropertyDetailResponse)
def get_property_detail(
    property_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> PropertyDetailResponse:
    """Return detailed canonical property record with listing count and features."""
    prop = _resolve_property_by_uuid(db, property_id)
    if prop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")
    summary = _to_property_summary(prop)
    listing_count = int(
        db.scalar(select(func.count(Listing.id)).where(Listing.property_id == prop.id)) or 0
    )
    feat_row = db.scalar(select(PropertyFeature).where(PropertyFeature.property_id == prop.id))
    features = list((feat_row.features_json or {}).keys()) if feat_row else []
    return PropertyDetailResponse(
        **summary.model_dump(),
        description=prop.description,
        normalized_address=prop.raw_location_text,
        features=features,
        listing_count=listing_count,
    )


@router.get("/{property_id}/listings", response_model=list[ListingResponse])
def get_property_listings(
    property_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> list[ListingResponse]:
    """Return all source-specific listings attached to a canonical property."""
    prop = _resolve_property_by_uuid(db, property_id)
    if prop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")
    rows = list(db.scalars(select(Listing).where(Listing.property_id == prop.id)).all())
    return [
        ListingResponse(
            id=_entity_uuid("listing", row.id),
            property_id=_entity_uuid("property", prop.id),
            source_id=_entity_uuid("source", row.source_id),
            title=row.title,
            asking_price_pkr=row.asking_price,
            currency="PKR",
            status=row.status,
            source_url=row.source_url,
            fetched_at=row.fetched_at,
            updated_at=row.updated_at,
            freshness_status=_freshness_status(row.updated_at),
        )
        for row in rows
    ]
