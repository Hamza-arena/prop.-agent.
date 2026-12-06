"""End-to-end ingestion pipeline: Ingest -> Validate -> Normalize -> Geocode -> Dedup -> Outlier."""

import csv
import hashlib
import io
import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data_pipeline.dedup import DedupCandidate, cluster_duplicates
from app.data_pipeline.normalizers import (
    normalize_area_sqft,
    normalize_property_type,
    parse_optional_int,
    parse_pkr_amount,
)
from app.data_pipeline.outliers import screen_price_outliers
from app.data_pipeline.validation import validate_raw_listing
from app.db.models.canonical import PropertyPriceHistory
from app.db.models.engagement import ReviewQueue
from app.db.models.geo import Area, AreaUnitDefinition, City, CitySetting, Location, LocationAlias
from app.db.models.inventory import Listing
from app.db.models.listings import DataSource, IngestionJob, ListingSnapshot, Property, RawListing
from app.geo.geocoder import geocode_with_spec
from app.geo.resolver import LocationResolver, normalize_location_text
from app.services.alerts import match_saved_searches_for_properties


def ensure_canonical_locations(db: Session, resolver: LocationResolver) -> dict[str, Location]:
    """Ensure all canonical Lahore locations & aliases exist in DB."""
    existing = {loc.canonical_code: loc for loc in db.scalars(select(Location)).all()}
    seen_aliases: set[str] = set(db.scalars(select(LocationAlias.normalized_alias)).all())
    for spec in resolver.specs:
        if spec.canonical_code not in existing:
            loc = Location(
                canonical_code=spec.canonical_code,
                city=spec.city,
                society=spec.society,
                phase=spec.phase,
                level="phase" if spec.phase else "society",
                latitude=spec.latitude,
                longitude=spec.longitude,
                bbox_min_lat=spec.bbox[0],
                bbox_max_lat=spec.bbox[1],
                bbox_min_lng=spec.bbox[2],
                bbox_max_lng=spec.bbox[3],
                marla_sqft=spec.marla_sqft,
                kanal_marlas=20,
            )
            db.add(loc)
            db.flush()
            existing[spec.canonical_code] = loc

            for alias in spec.aliases:
                norm_alias = normalize_location_text(alias)
                if norm_alias and norm_alias not in seen_aliases:
                    seen_aliases.add(norm_alias)
                    db.add(
                        LocationAlias(
                            location_id=loc.id,
                            alias_text=alias,
                            normalized_alias=norm_alias,
                            language="en",
                        )
                    )
    # Also ensure multi-city tables (cities, areas, area_unit_definitions, city_settings) stay in sync
    cities_by_name = {c.name: c for c in db.scalars(select(City)).all()}
    areas_by_code = {a.canonical_code: a for a in db.scalars(select(Area)).all()}
    for spec in resolver.specs:
        city_obj = cities_by_name.get(spec.city)
        if city_obj is None:
            city_obj = City(name=spec.city, province="Punjab", country="Pakistan", status="active")
            db.add(city_obj)
            db.flush()
            cities_by_name[spec.city] = city_obj
            db.add(CitySetting(city_id=city_obj.id, default_commission_pct=1.0, min_comps_for_valuation=5))
        if spec.canonical_code not in areas_by_code:
            area_obj = Area(
                city_id=city_obj.id,
                canonical_code=spec.canonical_code,
                name=spec.society,
                phase=spec.phase,
                latitude=spec.latitude,
                longitude=spec.longitude,
                bbox_min_lat=spec.bbox[0],
                bbox_max_lat=spec.bbox[1],
                bbox_min_lng=spec.bbox[2],
                bbox_max_lng=spec.bbox[3],
                is_active=True,
            )
            db.add(area_obj)
            db.flush()
            areas_by_code[spec.canonical_code] = area_obj
            db.add(AreaUnitDefinition(area_id=area_obj.id, marla_sqft=spec.marla_sqft, kanal_marlas=20))

    db.flush()
    return existing


def parse_csv_listings(csv_text: str) -> list[dict[str, Any]]:
    """Parse CSV text into raw listing dicts."""
    reader = csv.DictReader(io.StringIO(csv_text))
    return [dict(row) for row in reader]


def parse_json_listings(json_text: str) -> list[dict[str, Any]]:
    """Parse JSON array (or {'listings': [...]}) into raw listing dicts."""
    parsed = json.loads(json_text)
    if isinstance(parsed, list):
        return [dict(item) for item in parsed]
    if isinstance(parsed, dict) and isinstance(parsed.get("listings"), list):
        return [dict(item) for item in parsed["listings"]]
    raise ValueError("JSON payload must be a list of objects or contain a 'listings' array")


def ingest_listings(
    db: Session,
    records: list[dict[str, Any]],
    *,
    source: DataSource,
    resolver: LocationResolver | None = None,
    is_synthetic: bool = False,
) -> IngestionJob:
    """Run the full ingestion pipeline on a batch of raw listing payloads."""
    if not source.is_enabled or not source.terms_acknowledged:
        raise ValueError(f"Data source '{source.name}' is disabled or lacks terms acknowledgement.")

    loc_resolver = resolver or LocationResolver.from_db(db)
    loc_map = ensure_canonical_locations(db, loc_resolver)
    area_map = {a.canonical_code: a for a in db.scalars(select(Area)).all()}

    job = IngestionJob(
        source_id=source.id,
        status="running",
        total_records=len(records),
    )
    db.add(job)
    db.flush()

    accepted = 0
    flagged = 0
    rejected = 0
    ingested_props: list[Property] = []

    now = datetime.now(UTC)

    for raw in records:
        payload_bytes = json.dumps(raw, sort_keys=True, default=str).encode("utf-8")
        payload_hash = hashlib.sha256(payload_bytes).hexdigest()
        observed_raw = raw.get("observed_at")
        observed_at = (
            datetime.fromisoformat(str(observed_raw).replace("Z", "+00:00"))
            if observed_raw
            else now
        )

        raw_row = RawListing(
            ingestion_job_id=job.id,
            source_id=source.id,
            observed_at=observed_at,
            external_id=str(raw["external_id"]) if raw.get("external_id") else None,
            payload_hash=payload_hash,
            raw_payload=raw,
        )
        db.add(raw_row)
        db.flush()

        val = validate_raw_listing(raw)
        if not val.is_valid:
            rejected += 1
            continue

        loc_res = loc_resolver.resolve(str(raw["location"]))
        spec = loc_resolver.by_code.get(loc_res.canonical_code) if loc_res.canonical_code else None
        loc_obj = loc_map.get(loc_res.canonical_code) if loc_res.canonical_code else None
        area_obj = area_map.get(loc_res.canonical_code) if loc_res.canonical_code else None

        try:
            price_pkr = parse_pkr_amount(raw["price"])
            area_sqft, orig_val, orig_unit = normalize_area_sqft(
                raw["area_value"],
                str(raw["area_unit"]),
                marla_sqft=loc_res.marla_sqft,
            )
            prop_type = normalize_property_type(str(raw["property_type"]))
        except ValueError:
            rejected += 1
            continue

        lat_val = float(raw["latitude"]) if raw.get("latitude") not in (None, "") else None
        lng_val = float(raw["longitude"]) if raw.get("longitude") not in (None, "") else None
        geo = geocode_with_spec(spec, provided_lat=lat_val, provided_lng=lng_val)

        purpose = str(raw.get("purpose", "sale")).strip().lower()
        if purpose not in {"sale", "rent"}:
            purpose = "sale"

        prop = Property(
            raw_listing_id=raw_row.id,
            source_id=source.id,
            observed_at=observed_at,
            location_id=loc_obj.id if loc_obj else None,
            city_id=area_obj.city_id if area_obj else None,
            area_id=area_obj.id if area_obj else None,
            title=str(raw["title"]).strip()[:300],
            description=str(raw.get("description", "") or "").strip(),
            category="residential",
            property_type=prop_type,
            purpose=purpose,
            price_pkr=price_pkr,
            original_area_value=orig_val,
            original_area_unit=orig_unit,
            area_sqft=area_sqft,
            price_per_sqft=round(price_pkr / max(area_sqft, 1.0), 2),
            bedrooms=parse_optional_int(raw.get("bedrooms")),
            bathrooms=parse_optional_int(raw.get("bathrooms")),
            raw_location_text=str(raw["location"]).strip()[:255],
            location_confidence=loc_res.confidence,
            latitude=geo.latitude,
            longitude=geo.longitude,
            geocode_confidence=geo.confidence,
            completeness_score=val.completeness_score,
            missing_fields=val.missing_fields,
            is_synthetic=is_synthetic,
            last_updated=observed_at,
        )
        db.add(prop)
        db.flush()

        db.add(
            ListingSnapshot(
                property_id=prop.id,
                source_id=source.id,
                observed_at=observed_at,
                price_pkr=price_pkr,
                status="active",
            )
        )

        ext_id = str(raw["external_id"]) if raw.get("external_id") else f"prop-{prop.id}"
        listing_row = db.scalar(
            select(Listing).where(
                Listing.source_id == source.id,
                Listing.external_listing_id == ext_id,
            )
        )
        if listing_row is None:
            listing_row = Listing(
                property_id=prop.id,
                source_id=source.id,
                external_listing_id=ext_id,
                title=prop.title,
                asking_price=Decimal(price_pkr),
                currency="PKR",
                status="active",
                source_url=str(raw["source_url"])[:2048] if raw.get("source_url") else None,
                fetched_at=now,
                updated_at=observed_at,
            )
            db.add(listing_row)
            db.flush()
        else:
            listing_row.asking_price = Decimal(price_pkr)
            listing_row.fetched_at = now
            listing_row.updated_at = observed_at

        db.add(
            PropertyPriceHistory(
                listing_id=listing_row.id,
                observed_price=Decimal(price_pkr),
                currency="PKR",
                observed_at=observed_at,
                source_event_id=f"job:{job.id}",
            )
        )

        if loc_res.needs_review:
            flagged += 1
            db.add(
                ReviewQueue(
                    item_type="location_match",
                    reference_id=str(prop.id),
                    confidence=loc_res.confidence,
                    reason=(
                        f"Low-confidence location match for '{raw['location']}' "
                        f"(matched={loc_res.matched_alias}, conf={loc_res.confidence:.2f})"
                    ),
                    payload_json={
                        "raw_location": raw["location"],
                        "candidate_code": loc_res.canonical_code,
                    },
                    status="pending",
                )
            )

        ingested_props.append(prop)
        accepted += 1

    # Duplicate clustering across active properties
    all_props = list(db.scalars(select(Property)).all())
    dedup_inputs = [
        DedupCandidate(
            id=p.id,
            location_id=p.location_id,
            property_type=p.property_type,
            purpose=p.purpose,
            area_sqft=p.area_sqft,
            price_pkr=p.price_pkr,
            bedrooms=p.bedrooms,
            title=p.title,
            description=p.description,
            completeness_score=p.completeness_score,
        )
        for p in all_props
    ]
    dup_map = cluster_duplicates(dedup_inputs)
    for p in all_props:
        if p.id in dup_map:
            cluster_id, is_canon = dup_map[p.id]
            p.duplicate_cluster_id = cluster_id
            p.is_canonical = is_canon

    # Outlier screening
    outlier_inputs = [
        (p.id, p.location_id, p.property_type, p.purpose, p.price_per_sqft)
        for p in all_props
    ]
    outlier_map = screen_price_outliers(outlier_inputs)
    for p in ingested_props:
        flag = outlier_map.get(p.id)
        if flag and flag.is_outlier:
            p.is_outlier = True
            p.outlier_reason = flag.reason
            flagged += 1
            db.add(
                ReviewQueue(
                    item_type="price_outlier",
                    reference_id=str(p.id),
                    confidence=0.90,
                    reason=flag.reason or "Price/sqft outlier",
                    payload_json={"price_pkr": p.price_pkr, "area_sqft": p.area_sqft},
                    status="pending",
                )
            )

    # Trigger saved-search alerts for newly ingested listings
    match_saved_searches_for_properties(db, ingested_props)

    job.accepted_records = accepted
    job.flagged_records = flagged
    job.rejected_records = rejected
    job.status = "completed"
    job.completed_at = datetime.now(UTC)
    source.last_sync = datetime.now(UTC)
    db.flush()
    return job
