"""Duplicate detection via attribute matching + text token similarity."""

import hashlib
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class DedupCandidate:
    """Minimal normalized representation for duplicate clustering."""

    id: int
    location_id: int | None
    property_type: str
    purpose: str
    area_sqft: float
    price_pkr: int
    bedrooms: int | None
    title: str
    description: str
    completeness_score: float


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def jaccard_similarity(a: str, b: str) -> float:
    """Compute token Jaccard similarity between two text strings."""
    ta = _tokenize(a)
    tb = _tokenize(b)
    if not ta and not tb:
        return 1.0
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def make_cluster_id(parts: list[int]) -> str:
    """Create a deterministic cluster ID for a group of duplicate property IDs."""
    joined = ",".join(str(x) for x in sorted(parts))
    digest = hashlib.sha256(joined.encode("utf-8")).hexdigest()[:12]
    return f"dup-{digest}"


def are_duplicates(a: DedupCandidate, b: DedupCandidate) -> bool:
    """Determine whether two listings belong to the same duplicate cluster."""
    if a.location_id != b.location_id or a.property_type != b.property_type or a.purpose != b.purpose:
        return False
    if a.bedrooms is not None and b.bedrooms is not None and a.bedrooms != b.bedrooms:
        return False

    # Area within 2% and price within 2%
    area_diff = abs(a.area_sqft - b.area_sqft) / max(a.area_sqft, b.area_sqft, 1.0)
    price_diff = abs(a.price_pkr - b.price_pkr) / max(a.price_pkr, b.price_pkr, 1)
    if area_diff > 0.02 or price_diff > 0.02:
        return False

    text_sim = jaccard_similarity(f"{a.title} {a.description}", f"{b.title} {b.description}")
    return text_sim >= 0.70


def cluster_duplicates(candidates: list[DedupCandidate]) -> dict[int, tuple[str, bool]]:
    """Group duplicate candidates into clusters.

    Returns mapping: property_id -> (duplicate_cluster_id, is_canonical).
    Singletons are not assigned a cluster_id (omitted from result; remain is_canonical=True).
    """
    n = len(candidates)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[ry] = rx

    # Bucket by (location_id, property_type, purpose) to avoid O(N^2) across all Lahore
    buckets: dict[tuple[int | None, str, str], list[int]] = {}
    for idx, c in enumerate(candidates):
        buckets.setdefault((c.location_id, c.property_type, c.purpose), []).append(idx)

    for indices in buckets.values():
        for i_pos in range(len(indices)):
            i = indices[i_pos]
            for j_pos in range(i_pos + 1, len(indices)):
                j = indices[j_pos]
                if are_duplicates(candidates[i], candidates[j]):
                    union(i, j)

    groups: dict[int, list[DedupCandidate]] = {}
    for idx, c in enumerate(candidates):
        groups.setdefault(find(idx), []).append(c)

    assignments: dict[int, tuple[str, bool]] = {}
    for group in groups.values():
        if len(group) < 2:
            continue
        cluster_id = make_cluster_id([c.id for c in group])
        # Keep the record with highest completeness_score (tie-break lowest id) as canonical
        canonical = max(group, key=lambda c: (c.completeness_score, -c.id))
        for item in group:
            assignments[item.id] = (cluster_id, item.id == canonical.id)
    return assignments
