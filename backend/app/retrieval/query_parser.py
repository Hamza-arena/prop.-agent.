"""Multilingual NL query parser supporting English, Urdu script, and Roman Urdu."""

import re

from app.data_pipeline.normalizers import normalize_area_sqft, parse_pkr_amount
from app.geo.resolver import LocationResolver, default_locations_path
from app.schemas.agents import SearchFilters

_URDU_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("گھر", "house"),
    ("مکان", "house"),
    ("پلاٹ", "plot"),
    ("فلیٹ", "apartment"),
    ("اپارٹمنٹ", "apartment"),
    ("مرلہ", "marla"),
    ("مرلے", "marla"),
    ("کنال", "kanal"),
    ("کروڑ", "crore"),
    ("لاکھ", "lakh"),
    ("کرایہ", "rent"),
    ("کرائے", "rent"),
    ("لاہور", "lahore"),
    ("ڈی ایچ اے", "dha"),
    ("فیز", "phase"),
    ("بحریہ ٹاؤن", "bahria town"),
    ("گلبرگ", "gulberg"),
    ("جوہر ٹاؤن", "johar town"),
    ("ماڈل ٹاؤن", "model town"),
    ("واپڈا ٹاؤن", "wapda town"),
    ("سے کم", "under"),
    ("کے اندر", "under"),
)

_BUDGET_MAX_PATTERN = re.compile(
    r"(?:under|below|max|upto|up to|less than|ke andar|se kam|andar)\s+"
    r"(?:pkr|rs\.?)?\s*([0-9]+(?:\.[0-9]+)?)\s*(crore|crores|cr|lakh|lakhs|lac|lacs|k)\b",
    re.IGNORECASE,
)

_BUDGET_STANDALONE_PATTERN = re.compile(
    r"([0-9]+(?:\.[0-9]+)?)\s*(crore|crores|cr|lakh|lakhs|lac|lacs)\s*"
    r"(?:ke andar|se kam|under|below|budget|tak|mein)?",
    re.IGNORECASE,
)

_AREA_QUERY_PATTERN = re.compile(
    r"\b([0-9]+(?:\.[0-9]+)?)\s*(marla|marlas|kanal|kanals|sq\.?\s*ft|sqft|sq\.?\s*yd|sqyd)\b",
    re.IGNORECASE,
)

_BED_PATTERN = re.compile(r"\b([1-9])\s*(?:bed|beds|bedroom|bedrooms|kamray)\b", re.IGNORECASE)


def _preprocess_urdu_and_roman(text: str) -> str:
    out = text
    for src, dst in _URDU_REPLACEMENTS:
        out = out.replace(src, f" {dst} ")
    return re.sub(r"\s+", " ", out).strip()


def parse_nl_query_deterministic(
    query: str,
    resolver: LocationResolver | None = None,
) -> SearchFilters:
    """Parse English, Urdu, or Roman Urdu real-estate search query deterministically."""
    if resolver is not None:
        loc_resolver = resolver
    elif default_locations_path().is_file():
        loc_resolver = LocationResolver.from_json()
    else:
        loc_resolver = LocationResolver([])
    normalized = _preprocess_urdu_and_roman(query)
    lower = normalized.lower()

    # 1. Purpose
    purpose: str = "rent" if re.search(r"\b(rent|rental|kiraya|lease)\b", lower) else "sale"

    # 2. Property type
    property_type: str | None = None
    if re.search(r"\b(house|home|ghar|kothi|villa|bungalow)\b", lower):
        property_type = "house"
    elif re.search(r"\b(plot|file|zameen)\b", lower):
        property_type = "plot"
    elif re.search(r"\b(apartment|flat|penthouse|studio)\b", lower):
        property_type = "apartment"

    # 3. Budget (max_price_pkr)
    max_price_pkr: int | None = None
    m_budget = _BUDGET_MAX_PATTERN.search(normalized)
    if m_budget:
        num_str, unit = m_budget.groups()
        if unit:
            max_price_pkr = parse_pkr_amount(f"{num_str} {unit}")
    else:
        m_standalone = _BUDGET_STANDALONE_PATTERN.search(normalized)
        if m_standalone:
            num_str, unit = m_standalone.groups()
            max_price_pkr = parse_pkr_amount(f"{num_str} {unit}")

    # 4. Bedrooms
    min_bedrooms: int | None = None
    m_bed = _BED_PATTERN.search(normalized)
    if m_bed:
        min_bedrooms = int(m_bed.group(1))

    # 5. Location resolution (extract society/phase mentions)
    canonical_code: str | None = None
    location_text: str | None = None
    marla_sqft = 272.25

    # Try matching known society/phase keywords in query
    best_code: str | None = None
    best_conf = 0.0
    for spec in loc_resolver.specs:
        candidates = [f"{spec.society} {spec.phase or ''}".strip(), *spec.aliases]
        for alias in candidates:
            alias_norm = alias.lower()
            if alias_norm in lower:
                best_code = spec.canonical_code
                best_conf = 1.0
                marla_sqft = spec.marla_sqft
                location_text = alias
                break
        if best_conf == 1.0:
            break

    if best_code is None:
        # Check society-level keywords like "dha", "bahria", "gulberg", "johar town", "model town"
        for spec in loc_resolver.specs:
            if spec.society.lower() in lower:
                # Prefer Phase 6 / Main if phase wasn't specified? Actually filter by society prefix if no phase
                best_code = spec.canonical_code
                location_text = spec.society
                marla_sqft = spec.marla_sqft
                # If user didn't specify a phase for DHA, don't lock to one phase
                if spec.society.lower() == "dha" and "phase" not in lower:
                    best_code = None
                break

    canonical_code = best_code

    # 6. Area (+/- 20% tolerance band around requested size)
    min_area_sqft: float | None = None
    max_area_sqft: float | None = None
    m_area = _AREA_QUERY_PATTERN.search(normalized)
    if m_area:
        val_str, unit_str = m_area.groups()
        target_sqft, _, _ = normalize_area_sqft(float(val_str), unit_str, marla_sqft=marla_sqft)
        min_area_sqft = round(target_sqft * 0.80, 2)
        max_area_sqft = round(target_sqft * 1.20, 2)

    return SearchFilters(
        canonical_code=canonical_code,
        location_text=location_text,
        property_type=property_type,  # type: ignore[arg-type]
        purpose=purpose,  # type: ignore[arg-type]
        max_price_pkr=max_price_pkr,
        min_area_sqft=min_area_sqft,
        max_area_sqft=max_area_sqft,
        min_bedrooms=min_bedrooms,
    )
