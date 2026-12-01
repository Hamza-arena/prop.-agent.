"""Hybrid retrieval combining structured filters, BM25, embeddings, and RRF fusion."""

from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.data_pipeline.freshness import is_stale
from app.data_pipeline.normalizers import format_pkr
from app.db.models.geo import Area, City, Location
from app.db.models.listings import Property, PropertyEmbedding
from app.retrieval.bm25 import BM25Scorer
from app.retrieval.embeddings import cosine_similarity, embed_text
from app.schemas.agents import RelaxedFilterSuggestion, SearchFilters, SearchResultItem


def _apply_structured_filters(
    rows: list[tuple[Property, Location | None]],
    filters: SearchFilters,
) -> list[tuple[Property, Location | None]]:
    out: list[tuple[Property, Location | None]] = []
    for prop, loc in rows:
        if not filters.include_non_canonical and not prop.is_canonical:
            continue
        if prop.status not in {"available", "active"}:
            continue
        if filters.purpose and prop.purpose != filters.purpose:
            continue
        if filters.property_type and prop.property_type != filters.property_type:
            continue
        if filters.canonical_code:
            if not loc or loc.canonical_code != filters.canonical_code:
                continue
        elif filters.location_text:
            lt = filters.location_text.lower()
            loc_str = (
                f"{loc.society} {loc.phase or ''} {loc.city} {prop.raw_location_text}".lower()
                if loc
                else prop.raw_location_text.lower()
            )
            if lt not in loc_str:
                continue
        if filters.min_price_pkr is not None and prop.price_pkr < filters.min_price_pkr:
            continue
        if filters.max_price_pkr is not None and prop.price_pkr > filters.max_price_pkr:
            continue
        if filters.min_area_sqft is not None and prop.area_sqft < filters.min_area_sqft:
            continue
        if filters.max_area_sqft is not None and prop.area_sqft > filters.max_area_sqft:
            continue
        if filters.min_bedrooms is not None and (prop.bedrooms or 0) < filters.min_bedrooms:
            continue
        out.append((prop, loc))
    return out


def _build_relaxed_suggestions(filters: SearchFilters) -> list[RelaxedFilterSuggestion]:
    suggestions: list[RelaxedFilterSuggestion] = []
    if filters.max_price_pkr is not None:
        bumped = int(round(filters.max_price_pkr * 1.25))
        suggestions.append(
            RelaxedFilterSuggestion(
                description=f"Increase max budget by 25% to {format_pkr(bumped)}",
                filters=filters.model_copy(update={"max_price_pkr": bumped}),
            )
        )
    if filters.canonical_code is not None:
        suggestions.append(
            RelaxedFilterSuggestion(
                description="Broaden location filter across all Lahore areas",
                filters=filters.model_copy(update={"canonical_code": None, "location_text": None}),
            )
        )
    if filters.min_area_sqft is not None or filters.max_area_sqft is not None:
        suggestions.append(
            RelaxedFilterSuggestion(
                description="Remove strict area size range",
                filters=filters.model_copy(update={"min_area_sqft": None, "max_area_sqft": None}),
            )
        )
    return suggestions


def hybrid_search(
    db: Session,
    *,
    query: str,
    filters: SearchFilters,
    limit: int = 20,
    offset: int = 0,
    sort_by: str = "relevance",
    rrf_k: int = 60,
) -> tuple[int, list[SearchResultItem], list[RelaxedFilterSuggestion]]:
    """Execute structured filter + BM25 + embedding retrieval with RRF fusion."""
    inactive_city_ids = set(
        db.scalars(select(City.id).where(City.status != "active")).all()
    )
    areas_by_id = {a.id: a for a in db.scalars(select(Area)).all()}
    cities_by_id = {c.id: c for c in db.scalars(select(City)).all()}

    stmt = select(Property, Location).outerjoin(Location, Property.location_id == Location.id)
    stmt = stmt.where(Property.status.in_(("available", "active")))
    if not filters.include_non_canonical:
        stmt = stmt.where(Property.is_canonical.is_(True))
    if filters.purpose:
        stmt = stmt.where(Property.purpose == filters.purpose)
    if filters.property_type:
        stmt = stmt.where(Property.property_type == filters.property_type)
    if filters.min_price_pkr is not None:
        stmt = stmt.where(Property.price_pkr >= filters.min_price_pkr)
    if filters.max_price_pkr is not None:
        stmt = stmt.where(Property.price_pkr <= filters.max_price_pkr)
    if filters.min_area_sqft is not None:
        stmt = stmt.where(Property.area_sqft >= filters.min_area_sqft)
    if filters.max_area_sqft is not None:
        stmt = stmt.where(Property.area_sqft <= filters.max_area_sqft)
    if filters.min_bedrooms is not None:
        stmt = stmt.where(Property.bedrooms >= filters.min_bedrooms)
    if filters.location_text and not filters.canonical_code:
        pat = f"%{filters.location_text.strip()}%"
        stmt = stmt.where(
            or_(
                Property.raw_location_text.ilike(pat),
                Location.society.ilike(pat),
                Location.city.ilike(pat),
            )
        )
    if inactive_city_ids:
        stmt = stmt.where((Property.city_id.is_(None)) | (Property.city_id.notin_(inactive_city_ids)))

    raw_rows = db.execute(stmt.limit(1000)).all()
    rows: list[tuple[Property, Location | None]] = []
    for p, raw_loc in raw_rows:
        prop_loc: Location | None = raw_loc
        if p.city_id is not None and p.city_id in inactive_city_ids:
            continue
        if prop_loc is None and p.area_id is not None and p.area_id in areas_by_id:
            a = areas_by_id[p.area_id]
            c = cities_by_id.get(a.city_id)
            prop_loc = Location(
                id=a.id,
                canonical_code=a.canonical_code,
                city=c.name if c else "Unknown",
                society=a.name,
                phase=a.phase,
                level="phase",
            )
        rows.append((p, prop_loc))
    filtered = _apply_structured_filters(rows, filters)
    if not filtered:
        return 0, [], _build_relaxed_suggestions(filters)

    docs = [
        f"{p.title} {p.description} {p.raw_location_text} "
        f"{(loc.society + ' ' + (loc.phase or '')) if loc else ''}"
        for p, loc in filtered
    ]

    bm25_scores = BM25Scorer(docs).score_all(query) if query.strip() else [0.0] * len(filtered)
    q_vec = embed_text(query) if query.strip() else []
    emb_scores = (
        [cosine_similarity(q_vec, embed_text(doc)) for doc in docs]
        if q_vec
        else [0.0] * len(filtered)
    )

    bm25_order = sorted(range(len(filtered)), key=lambda i: bm25_scores[i], reverse=True)
    emb_order = sorted(range(len(filtered)), key=lambda i: emb_scores[i], reverse=True)

    bm25_rank = {idx: rank + 1 for rank, idx in enumerate(bm25_order)}
    emb_rank = {idx: rank + 1 for rank, idx in enumerate(emb_order)}

    rrf_scores = [
        (1.0 / (rrf_k + bm25_rank[i])) + (1.0 / (rrf_k + emb_rank[i]))
        for i in range(len(filtered))
    ]

    indices = list(range(len(filtered)))
    if sort_by == "price_asc":
        indices.sort(key=lambda i: filtered[i][0].price_pkr)
    elif sort_by == "price_desc":
        indices.sort(key=lambda i: filtered[i][0].price_pkr, reverse=True)
    elif sort_by == "newest":
        indices.sort(key=lambda i: filtered[i][0].last_updated, reverse=True)
    else:
        indices.sort(key=lambda i: rrf_scores[i], reverse=True)

    total = len(indices)
    paged = indices[offset : offset + limit]
    stale_days = get_settings().stale_listing_days
    now = datetime.now(UTC)

    matched_filter_names: list[str] = []
    if filters.canonical_code or filters.location_text:
        matched_filter_names.append("location")
    if filters.property_type:
        matched_filter_names.append("property_type")
    if filters.max_price_pkr or filters.min_price_pkr:
        matched_filter_names.append("budget")
    if filters.min_area_sqft or filters.max_area_sqft:
        matched_filter_names.append("area")
    if filters.min_bedrooms:
        matched_filter_names.append("bedrooms")

    items: list[SearchResultItem] = []
    for idx in paged:
        prop, loc = filtered[idx]
        loc_name = (
            f"{loc.society} {loc.phase or ''}, {loc.city}".strip(", ")
            if loc
            else prop.raw_location_text
        )
        score = round(rrf_scores[idx], 5)
        explanation = (
            f"Matched {', '.join(matched_filter_names)}"
            if matched_filter_names
            else "Ranked by hybrid BM25 + semantic relevance"
        )
        items.append(
            SearchResultItem(
                property_id=prop.id,
                evidence_id=f"prop:{prop.id}",
                title=prop.title,
                property_type=prop.property_type,
                purpose=prop.purpose,
                price_pkr=prop.price_pkr,
                price_formatted=format_pkr(prop.price_pkr),
                area_sqft=prop.area_sqft,
                original_area_value=prop.original_area_value,
                original_area_unit=prop.original_area_unit,
                bedrooms=prop.bedrooms,
                bathrooms=prop.bathrooms,
                location_name=loc_name,
                canonical_code=loc.canonical_code if loc else None,
                latitude=prop.latitude,
                longitude=prop.longitude,
                relevance_score=score,
                matched_filters=matched_filter_names,
                unmatched_filters=[],
                match_explanation=explanation,
                is_synthetic=prop.is_synthetic,
                is_stale=is_stale(prop.last_updated, threshold_days=stale_days, now=now),
                is_outlier=prop.is_outlier,
                last_updated=prop.last_updated.isoformat(),
            )
        )

    return total, items, []


def backfill_property_embeddings(db: Session, *, limit: int = 500) -> int:
    """Populate PropertyEmbedding rows for properties missing embeddings."""
    existing_ids = set(db.scalars(select(PropertyEmbedding.property_id)).all())
    props = list(db.scalars(select(Property).order_by(Property.id.asc()).limit(limit)).all())
    created = 0
    for prop in props:
        if prop.id in existing_ids:
            continue
        text_repr = f"{prop.title} {prop.description} {prop.raw_location_text} {prop.property_type} {prop.purpose}"
        vec = embed_text(text_repr)
        db.add(PropertyEmbedding(property_id=prop.id, embedding=vec, model_name="local-hash-384"))
        created += 1
    db.flush()
    return created
