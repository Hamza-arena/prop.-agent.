"""Valuation inference, comparable selection, and local feature attribution."""

import hashlib
import math
import pickle
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.disclaimers import VALUATION_DISCLAIMER
from app.data_pipeline.freshness import is_stale
from app.data_pipeline.normalizers import format_pkr
from app.db.models.engagement import ModelRegistry
from app.db.models.geo import Location
from app.db.models.listings import Property
from app.ml.features import FEATURE_NAMES, build_feature_vector, to_numpy_matrix
from app.ml.training import ValuationModelBundle, train_valuation_models
from app.schemas.valuation import ComparableItem, FeatureContribution, ValuationAgentOutput


def load_or_train_bundle(db: Session) -> ValuationModelBundle:
    """Load latest promoted valuation bundle from disk with SHA-256 verification, or train on current DB."""
    if get_settings().ml_lite_mode:
        return train_valuation_models(db, save_artifact=False)

    promoted = db.scalar(
        select(ModelRegistry)
        .where(ModelRegistry.model_name == "valuation_xgb", ModelRegistry.is_promoted.is_(True))
        .order_by(ModelRegistry.id.desc())
    )
    if promoted and promoted.artifact_path and Path(promoted.artifact_path).exists():
        artifact_file = Path(promoted.artifact_path)
        expected_sha = (promoted.metrics_json or {}).get("artifact_sha256")
        if expected_sha:
            actual_sha = hashlib.sha256(artifact_file.read_bytes()).hexdigest()
            if actual_sha != expected_sha:
                raise ValueError(
                    f"Model artifact SHA-256 mismatch for {artifact_file.name}; refusing to load"
                )
        with artifact_file.open("rb") as f:
            bundle: ValuationModelBundle = pickle.load(f)
            return bundle
    return train_valuation_models(db, save_artifact=True)


def find_comparables(
    db: Session,
    *,
    canonical_code: str | None,
    property_type: str,
    area_sqft: float,
    exclude_property_id: int | None = None,
    limit: int = 5,
) -> list[ComparableItem]:
    """Select closest comparable sale listings by location, type, and area similarity."""
    rows = db.execute(
        select(Property, Location)
        .outerjoin(Location, Property.location_id == Location.id)
        .where(
            Property.purpose == "sale",
            Property.property_type == property_type,
            Property.is_canonical.is_(True),
            Property.is_outlier.is_(False),
        )
        .order_by(func.abs(Property.area_sqft - area_sqft).asc())
        .limit(300)
    ).all()

    scored: list[tuple[float, Property, Location | None]] = []
    for prop, prop_loc in rows:
        if exclude_property_id is not None and prop.id == exclude_property_id:
            continue
        loc_match = (
            1.0
            if (canonical_code and prop_loc and prop_loc.canonical_code == canonical_code)
            else 0.35
        )
        area_diff = abs(prop.area_sqft - area_sqft) / max(area_sqft, prop.area_sqft, 1.0)
        area_sim = max(0.0, 1.0 - area_diff)
        sim = round(0.60 * loc_match + 0.40 * area_sim, 3)
        scored.append((sim, prop, prop_loc))

    scored.sort(key=lambda t: t[0], reverse=True)
    out: list[ComparableItem] = []
    for sim, prop, comp_loc in scored[:limit]:
        loc_name = (
            f"{comp_loc.society} {comp_loc.phase or ''}, {comp_loc.city}".strip(", ")
            if comp_loc
            else prop.raw_location_text
        )
        out.append(
            ComparableItem(
                property_id=prop.id,
                evidence_id=f"prop:{prop.id}",
                title=prop.title,
                location_name=loc_name,
                property_type=prop.property_type,
                area_sqft=prop.area_sqft,
                asking_price_pkr=prop.price_pkr,
                asking_price_formatted=format_pkr(prop.price_pkr),
                price_per_sqft=prop.price_per_sqft,
                similarity_score=sim,
                last_updated=prop.last_updated.isoformat(),
            )
        )
    return out


def estimate_property_value(
    db: Session,
    *,
    property_id: int | None = None,
    canonical_code: str | None = None,
    property_type: str = "house",
    area_sqft: float = 2722.5,
    bedrooms: int | None = None,
    bathrooms: int | None = None,
    asking_price_pkr: int | None = None,
    bundle: ValuationModelBundle | None = None,
) -> tuple[ValuationAgentOutput, list[str], str, float, list[str]]:
    """Run deterministic ML valuation, conformal range, comparables, and attribution."""
    prop: Property | None = None
    loc: Location | None = None
    if property_id is not None:
        prop = db.get(Property, property_id)
        if prop is not None:
            loc = db.get(Location, prop.location_id) if prop.location_id else None
            canonical_code = loc.canonical_code if loc else canonical_code
            property_type = prop.property_type
            area_sqft = prop.area_sqft
            bedrooms = prop.bedrooms
            bathrooms = prop.bathrooms
            asking_price_pkr = prop.price_pkr

    model_bundle = bundle or load_or_train_bundle(db)
    code_key = canonical_code or "UNKNOWN"
    med_ppsf = model_bundle.area_type_medians.get(
        (code_key, property_type),
        model_bundle.area_medians.get(code_key, model_bundle.city_median_ppsf),
    )

    lat = prop.latitude if prop else (loc.latitude if loc else None)
    lng = prop.longitude if prop else (loc.longitude if loc else None)

    vec = build_feature_vector(
        area_sqft=area_sqft,
        bedrooms=bedrooms,
        bathrooms=bathrooms,
        property_type=property_type,
        latitude=lat,
        longitude=lng,
        area_median_ppsf=med_ppsf,
    )
    x = to_numpy_matrix([vec])
    raw_pred = float(model_bundle.xgb_model.predict(x)[0])
    # Model is trained on log1p(price_pkr)
    est = float(max(math.expm1(raw_pred) if raw_pred < 30.0 else raw_pred, 100_000.0))
    q = model_bundle.conformal_ratio_q
    low = est * max(0.05, 1.0 - q)
    high = est * (1.0 + q)

    est_pkr = int(round(est / 10_000) * 10_000)
    low_pkr = int(round(low / 10_000) * 10_000)
    high_pkr = int(round(high / 10_000) * 10_000)

    # Asking vs estimate % = ((Asking - Estimate) / Estimate) * 100
    asking_diff_pct: float | None = None
    badge: str = "no_asking_price"
    if asking_price_pkr is not None and est_pkr > 0:
        asking_diff_pct = round(((asking_price_pkr - est_pkr) / est_pkr) * 100.0, 2)
        if asking_price_pkr > high_pkr:
            badge = "above_range"
        elif asking_price_pkr < low_pkr:
            badge = "below_range"
        else:
            badge = "within_range"

    comparables = find_comparables(
        db,
        canonical_code=canonical_code,
        property_type=property_type,
        area_sqft=area_sqft,
        exclude_property_id=property_id,
    )
    same_area_comps = [
        c
        for c in comparables
        if canonical_code and c.location_name
    ]

    # Top feature contributions via global tree importances * normalized value sign
    importances = getattr(model_bundle.xgb_model, "feature_importances_", None)
    top_features: list[FeatureContribution] = []
    if importances is not None:
        ranked = sorted(
            zip(FEATURE_NAMES, vec, importances, strict=False),
            key=lambda item: float(item[2]),
            reverse=True,
        )[:4]
        for fname, fval, imp in ranked:
            impact = int(round(est_pkr * float(imp) * 0.25))
            top_features.append(
                FeatureContribution(
                    feature=fname,
                    value=f"{fval:,.2f}",
                    impact_pkr=impact,
                    direction="positive" if impact > 0 else "neutral",
                )
            )

    warnings: list[str] = []
    stale_days = get_settings().stale_listing_days
    now = datetime.now(UTC)
    if prop and is_stale(prop.last_updated, threshold_days=stale_days, now=now):
        warnings.append("Target listing is older than the freshness threshold.")
    if prop and prop.is_synthetic:
        warnings.append("Model trained on synthetic illustrative data (not real market data).")

    # Coverage & confidence downgrade on sparse areas
    area_match_count = len([c for c in same_area_comps if c.similarity_score >= 0.70])
    if area_match_count >= 4:
        coverage_level = "high"
        conf_label = "high"
        conf_score = 0.82
    elif area_match_count >= 2:
        coverage_level = "medium"
        conf_label = "medium"
        conf_score = 0.62
    else:
        coverage_level = "low"
        conf_label = "low"
        conf_score = 0.35
        warnings.append("Limited comparable coverage in this area; confidence downgraded.")

    evidence_ids = [c.evidence_id for c in comparables] + [f"model:{model_bundle.version}"]
    if property_id is not None:
        evidence_ids.insert(0, f"prop:{property_id}")

    output = ValuationAgentOutput(
        property_id=property_id,
        estimate_pkr=est_pkr,
        low_pkr=low_pkr,
        high_pkr=high_pkr,
        estimate_formatted=format_pkr(est_pkr),
        low_formatted=format_pkr(low_pkr),
        high_formatted=format_pkr(high_pkr),
        asking_price_pkr=asking_price_pkr,
        asking_vs_estimate_pct=asking_diff_pct,
        range_badge=badge,  # type: ignore[arg-type]
        comparables_count=len(comparables),
        comparables=comparables,
        top_features=top_features,
        data_freshness=prop.last_updated.isoformat() if prop else now.isoformat(),
        coverage_level=coverage_level,  # type: ignore[arg-type]
        model_version=model_bundle.version,
        limitation_note=VALUATION_DISCLAIMER,
    )
    return output, evidence_ids, conf_label, conf_score, warnings
