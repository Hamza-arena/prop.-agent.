"""Canonical location dictionary and fuzzy alias resolver."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from rapidfuzz import fuzz, process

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
