"""Canonical location dictionary and fuzzy alias resolver."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from rapidfuzz import fuzz, process

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

_ROMAN_NUMERALS = {
    "viii": "8",
    "vii": "7",
    "vi": "6",
    "iv": "4",
    "v": "5",
    "iii": "3",
    "ii": "2",
    "i": "1",
}


@dataclass(frozen=True)
class CanonicalLocationSpec:
    """In-memory representation of a canonical location entry."""

    canonical_code: str
    city: str
    society: str
    phase: str | None
    marla_sqft: float
    latitude: float
    longitude: float
    bbox: tuple[float, float, float, float]
    aliases: tuple[str, ...]


@dataclass(frozen=True)
class LocationResolution:
    """Result of resolving raw location text."""

    canonical_code: str | None
    confidence: float
    matched_alias: str | None
    needs_review: bool
    marla_sqft: float = 272.25


def normalize_location_text(text: str) -> str:
    """Normalize punctuation, Roman numerals, and common abbreviations for matching."""
    cleaned = text.lower().strip()
    cleaned = re.sub(r"[-_/.,]+", " ", cleaned)
    cleaned = re.sub(r"\bdefence\b", "dha", cleaned)
    tokens: list[str] = []
    for tok in cleaned.split():
        if tok in _ROMAN_NUMERALS:
            tokens.append(_ROMAN_NUMERALS[tok])
        else:
            tokens.append(tok)
    return " ".join(tokens)


def default_locations_path() -> Path:
    """Resolve data/aliases/lahore_locations.json relative to repo root."""
    return Path(__file__).resolve().parents[3] / "data" / "aliases" / "lahore_locations.json"


class LocationResolver:
    """Resolves raw location strings against canonical IDs, aliases, and fuzzy matching."""

    def __init__(
        self,
        specs: list[CanonicalLocationSpec],
        *,
        review_threshold: float = 0.80,
    ) -> None:
        self.specs = specs
        self.review_threshold = review_threshold
        self.by_code = {s.canonical_code: s for s in specs}
        self._alias_map: dict[str, CanonicalLocationSpec] = {}
        for spec in specs:
            self._alias_map[normalize_location_text(f"{spec.society} {spec.phase or ''} {spec.city}")] = spec
            for alias in spec.aliases:
                self._alias_map[normalize_location_text(alias)] = spec
        self._alias_keys = list(self._alias_map.keys())

    @classmethod
    def from_json(
        cls, path: Path | None = None, *, review_threshold: float = 0.80
    ) -> "LocationResolver":
        target = path or default_locations_path()
        data = json.loads(target.read_text(encoding="utf-8"))
        specs = [
            CanonicalLocationSpec(
                canonical_code=item["canonical_code"],
                city=item["city"],
                society=item["society"],
                phase=item.get("phase"),
                marla_sqft=float(item.get("marla_sqft", 272.25)),
                latitude=float(item["latitude"]),
                longitude=float(item["longitude"]),
                bbox=(
                    float(item["bbox"][0]),
                    float(item["bbox"][1]),
                    float(item["bbox"][2]),
                    float(item["bbox"][3]),
                ),
                aliases=tuple(item.get("aliases", [])),
            )
            for item in data["locations"]
        ]
        return cls(specs, review_threshold=review_threshold)

    @classmethod
    def from_db(
        cls, db: "Session", *, review_threshold: float = 0.80, active_only: bool = True
    ) -> "LocationResolver":
        """Load canonical areas and aliases from cities/areas/area_unit_definitions tables."""
        from sqlalchemy import select

        from app.db.models.geo import Area, AreaUnitDefinition, City, LocationAlias

        stmt = select(Area, City).join(City, Area.city_id == City.id)
        if active_only:
            stmt = stmt.where(City.status == "active", Area.is_active.is_(True))
        area_rows = db.execute(stmt).all()
        if not area_rows:
            fallback_path = default_locations_path()
            if fallback_path.is_file():
                return cls.from_json(fallback_path, review_threshold=review_threshold)
            # Production may start with no configured cities and the Docker image
            # intentionally has no synthetic location file. Search can still run
            # without location aliases until an administrator configures geography.
            return cls([], review_threshold=review_threshold)

        unit_defs = {
            u.area_id: u.marla_sqft
            for u in db.scalars(select(AreaUnitDefinition)).all()
        }
        aliases_by_area: dict[int, list[str]] = {}
        for al in db.scalars(select(LocationAlias)).all():
            if al.area_id is not None:
                aliases_by_area.setdefault(al.area_id, []).append(al.alias_text)

        specs: list[CanonicalLocationSpec] = []
        for area, city in area_rows:
            specs.append(
                CanonicalLocationSpec(
                    canonical_code=area.canonical_code,
                    city=city.name,
                    society=area.name,
                    phase=area.phase,
                    marla_sqft=float(unit_defs.get(area.id, 272.25)),
                    latitude=float(area.latitude or city.latitude or 31.4697),
                    longitude=float(area.longitude or city.longitude or 74.3461),
                    bbox=(
                        float(area.bbox_min_lat or city.bbox_min_lat or 31.30),
                        float(area.bbox_max_lat or city.bbox_max_lat or 31.65),
                        float(area.bbox_min_lng or city.bbox_min_lng or 74.10),
                        float(area.bbox_max_lng or city.bbox_max_lng or 74.55),
                    ),
                    aliases=tuple(aliases_by_area.get(area.id, [])),
                )
            )
        return cls(specs, review_threshold=review_threshold)

    def resolve(self, raw_text: str) -> LocationResolution:
        """Resolve raw location string to canonical code with confidence."""
        norm = normalize_location_text(raw_text)
        if not norm:
            return LocationResolution(
                canonical_code=None,
                confidence=0.0,
                matched_alias=None,
                needs_review=True,
            )

        if norm in self._alias_map:
            spec = self._alias_map[norm]
            return LocationResolution(
                canonical_code=spec.canonical_code,
                confidence=1.0,
                matched_alias=norm,
                needs_review=False,
                marla_sqft=spec.marla_sqft,
            )

        best = process.extractOne(norm, self._alias_keys, scorer=fuzz.token_sort_ratio)
        if best is None:
            return LocationResolution(
                canonical_code=None,
                confidence=0.0,
                matched_alias=None,
                needs_review=True,
            )

        matched_key, score, _idx = best
        confidence = round(float(score) / 100.0, 3)
        spec = self._alias_map[matched_key]
        return LocationResolution(
            canonical_code=spec.canonical_code if confidence >= 0.50 else None,
            confidence=confidence,
            matched_alias=matched_key,
            needs_review=confidence < self.review_threshold,
            marla_sqft=spec.marla_sqft,
        )
