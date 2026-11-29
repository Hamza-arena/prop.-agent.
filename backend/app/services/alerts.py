"""Saved-search alert matching service."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data_pipeline.normalizers import format_pkr
from app.db.models.engagement import Alert, SavedSearch
from app.db.models.geo import Location
from app.db.models.listings import Property


def _property_matches_filters(
    prop: Property,
    loc: Location | None,
    filters: dict[str, object],
) -> bool:
    if filters.get("purpose") and prop.purpose != filters["purpose"]:
        return False
    if filters.get("property_type") and prop.property_type != filters["property_type"]:
        return False
    if filters.get("canonical_code") and (not loc or loc.canonical_code != filters["canonical_code"]):
        return False
    max_p = filters.get("max_price_pkr")
    if isinstance(max_p, (int, float)) and prop.price_pkr > int(max_p):
        return False
    min_p = filters.get("min_price_pkr")
    return not (isinstance(min_p, (int, float)) and prop.price_pkr < int(min_p))


def match_saved_searches_for_properties(
    db: Session,
    properties: list[Property],
) -> int:
    """Match newly ingested properties against active saved searches and create in-app Alerts."""
    if not properties:
        return 0

    searches = list(db.scalars(select(SavedSearch).where(SavedSearch.is_active.is_(True))).all())
    if not searches:
        return 0

    loc_cache: dict[int, Location | None] = {}
    created_count = 0

    for prop in properties:
        if not prop.is_canonical:
            continue
        loc: Location | None = None
        if prop.location_id is not None:
            if prop.location_id not in loc_cache:
                loc_cache[prop.location_id] = db.get(Location, prop.location_id)
            loc = loc_cache[prop.location_id]

        for ss in searches:
            if _property_matches_filters(prop, loc, ss.filters_json):
                db.add(
                    Alert(
                        user_id=ss.user_id,
                        saved_search_id=ss.id,
                        property_id=prop.id,
                        message=(
                            f"New match for '{ss.name}': {prop.title} "
                            f"(Asking: {format_pkr(prop.price_pkr)})"
                        ),
                        is_read=False,
                    )
                )
                created_count += 1
    db.flush()
    return created_count
