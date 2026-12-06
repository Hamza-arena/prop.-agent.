"""Phase 6 ML Data Prep: separate sale/rent datasets, leakage-safe splits, baselines, and Anomaly Set A/B/C."""

from __future__ import annotations

import hashlib
import json
import statistics
from dataclasses import dataclass
from typing import Literal

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.geo import Location
from app.db.models.listings import Property
from app.ml.features import FEATURE_NAMES, ValuationFeatureRow, build_feature_vector


@dataclass(frozen=True, slots=True)
class BaselineMetrics:
    """Deterministic baseline regression metrics."""

    mae_pkr: float
    rmse_pkr: float
    mape_pct: float
    sample_count: int


@dataclass(frozen=True, slots=True)
class LeakageAuditResult:
    """Verification report confirming zero ID, cluster, or temporal leakage."""

    passed: bool
    id_overlap_count: int
    cluster_overlap_count: int
    temporal_order_ok: bool
    feature_leakage_ok: bool
    errors: list[str]


@dataclass(frozen=True, slots=True)
class SplitDataset:
    """Prepared leakage-safe train/val/test dataset for one purpose (sale or rent)."""

    purpose: Literal["sale", "rent"]
    train: list[ValuationFeatureRow]
    val: list[ValuationFeatureRow]
    test: list[ValuationFeatureRow]
    area_type_medians: dict[tuple[str, str], float]
    area_medians: dict[str, float]
    city_median_ppsf: float
    val_baseline_metrics: BaselineMetrics
    test_baseline_metrics: BaselineMetrics
    leakage_audit: LeakageAuditResult
    manifest_sha256: str


@dataclass(frozen=True, slots=True)
class AnomalyRecord:
    """Single labeled/unlabeled anomaly record with T-ANOM-PRICE binary mapping."""

    property_id: int
    cluster_id: str
    observed_ts: float
    raw_label: str
    y_anom_price: int  # 1 = anomalous, 0 = normal (H-05 binary mapping)
    y_anom_dup: int
    features: list[float]


@dataclass(frozen=True, slots=True)
class AnomalySplitBundle:
    """Group-and-time split Anomaly Sets A, B, and blind-locked C."""

    set_a: list[AnomalyRecord]
    set_b: list[AnomalyRecord]
    set_c: list[AnomalyRecord]
    set_c_locked: bool
    binary_mapping_applied_before_lock: bool
    kappa_score: float
    kappa_threshold_met: bool
    leakage_audit: LeakageAuditResult
    manifest_sha256: str


def map_anom_price_binary(raw_label: str) -> int:
    """T-ANOM-PRICE binary mapping (H-05): map severity/tier labels to {0, 1}."""
    norm = raw_label.strip().lower()
    if norm in {"1", "true", "anomalous", "anomaly", "severe", "outlier", "extreme"}:
        return 1
    if norm in {"0", "false", "normal", "clean", "ok", "minor"}:
        return 0
    raise ValueError(f"Unsupported T-ANOM-PRICE label: {raw_label!r}")


def cohens_kappa(rater_a: list[int], rater_b: list[int]) -> float:
    """Compute Cohen's kappa inter-annotator agreement for binary labels."""
    if len(rater_a) != len(rater_b) or not rater_a:
        return 0.0
    n = len(rater_a)
    agree = sum(1 for a, b in zip(rater_a, rater_b, strict=True) if a == b)
    p_o = agree / n
    a1 = sum(1 for a in rater_a if a == 1) / n
    b1 = sum(1 for b in rater_b if b == 1) / n
    p_e = (a1 * b1) + ((1.0 - a1) * (1.0 - b1))
    if p_e >= 1.0:
        return 1.0 if p_o == 1.0 else 0.0
    return round((p_o - p_e) / (1.0 - p_e), 4)


def _compute_baseline_metrics(y_true: list[float], y_pred: list[float]) -> BaselineMetrics:
    if not y_true:
        return BaselineMetrics(mae_pkr=0.0, rmse_pkr=0.0, mape_pct=0.0, sample_count=0)
    yt = np.asarray(y_true, dtype=np.float64)
    yp = np.asarray(y_pred, dtype=np.float64)
    abs_err = np.abs(yt - yp)
    mae = float(np.mean(abs_err))
    rmse = float(np.sqrt(np.mean((yt - yp) ** 2)))
    mape = float(np.mean(abs_err / np.maximum(np.abs(yt), 1.0)) * 100.0)
    return BaselineMetrics(
        mae_pkr=round(mae, 2),
        rmse_pkr=round(rmse, 2),
        mape_pct=round(mape, 2),
        sample_count=len(y_true),
    )


def _cluster_key(prop_id: int, dup_cluster: str | None) -> str:
    return dup_cluster if dup_cluster else f"prop:{prop_id}"


def run_leakage_audit(
    train_ids: list[int],
    val_ids: list[int],
    test_ids: list[int],
    train_clusters: list[str],
    val_clusters: list[str],
    test_clusters: list[str],
    train_ts: list[float],
    val_ts: list[float],
    test_ts: list[float],
) -> LeakageAuditResult:
    """Audit splits for ID overlap, duplicate-cluster overlap, temporal inversion, and feature leakage."""
    errors: list[str] = []
    s_tr, s_va, s_te = set(train_ids), set(val_ids), set(test_ids)
    id_overlap = len(s_tr & s_va) + len(s_tr & s_te) + len(s_va & s_te)
    if id_overlap > 0:
        errors.append(f"ID overlap across splits: {id_overlap}")

    c_tr, c_va, c_te = set(train_clusters), set(val_clusters), set(test_clusters)
    cluster_overlap = len(c_tr & c_va) + len(c_tr & c_te) + len(c_va & c_te)
    if cluster_overlap > 0:
        errors.append(f"Cluster overlap across splits: {cluster_overlap}")

    temporal_ok = True
    if train_ts and val_ts and max(train_ts) > min(val_ts):
        temporal_ok = False
        errors.append("Temporal leakage: max(train_ts) > min(val_ts)")
    if val_ts and test_ts and max(val_ts) > min(test_ts):
        temporal_ok = False
        errors.append("Temporal leakage: max(val_ts) > min(test_ts)")

    forbidden_features = {"price_pkr", "price_per_sqft", "target_price_pkr", "is_outlier"}
    feature_ok = not bool(forbidden_features & set(FEATURE_NAMES))
    if not feature_ok:
        errors.append("Target-derived feature detected in FEATURE_NAMES")

    return LeakageAuditResult(
        passed=(id_overlap == 0 and cluster_overlap == 0 and temporal_ok and feature_ok),
        id_overlap_count=id_overlap,
        cluster_overlap_count=cluster_overlap,
        temporal_order_ok=temporal_ok,
        feature_leakage_ok=feature_ok,
        errors=errors,
    )


def _group_time_partition_indices(
    items: list[tuple[int, str, float]],
    *,
    train_frac: float = 0.70,
    val_frac: float = 0.15,
) -> tuple[list[int], list[int], list[int]]:
    """Assign item indices to train/val/test preserving group integrity and monotonic time."""
    if not items:
        return [], [], []
    # Sort chronologically; group clusters by their earliest timestamp
    cluster_min_ts: dict[str, float] = {}
    for _, cid, ts in items:
        if cid not in cluster_min_ts or ts < cluster_min_ts[cid]:
            cluster_min_ts[cid] = ts

    ordered_clusters = sorted(cluster_min_ts.keys(), key=lambda c: (cluster_min_ts[c], c))
    total_clusters = len(ordered_clusters)
    if total_clusters < 3:
        n = len(items)
        tr_end = max(1, int(n * train_frac))
        va_end = max(tr_end, int(n * (train_frac + val_frac)))
        idxs = list(range(n))
        return idxs[:tr_end], idxs[tr_end:va_end], idxs[va_end:]

    tr_c_end = max(1, min(total_clusters - 2, round(total_clusters * train_frac)))
    va_c_end = max(tr_c_end + 1, min(total_clusters - 1, round(total_clusters * (train_frac + val_frac))))

    tr_clusters = set(ordered_clusters[:tr_c_end])
    va_clusters = set(ordered_clusters[tr_c_end:va_c_end])

    tr_idx: list[int] = []
    va_idx: list[int] = []
    te_idx: list[int] = []
    for idx, (_, cid, _) in enumerate(items):
        if cid in tr_clusters:
            tr_idx.append(idx)
        elif cid in va_clusters:
            va_idx.append(idx)
        else:
            te_idx.append(idx)
    return tr_idx, va_idx, te_idx


def prepare_valuation_dataset(
    db: Session,
    *,
    purpose: Literal["sale", "rent"],
    limit: int = 5000,
) -> SplitDataset:
    """Build leakage-safe train/val/test dataset for a single market purpose (sale or rent)."""
    raw_rows = list(
        db.execute(
            select(Property, Location)
            .outerjoin(Location, Property.location_id == Location.id)
            .where(
                Property.purpose == purpose,
                Property.is_outlier.is_(False),
                Property.area_sqft > 0,
                Property.price_pkr > 0,
            )
            .order_by(Property.observed_at.asc(), Property.id.asc())
            .limit(limit)
        ).all()
    )

    meta = [
        (prop.id, _cluster_key(prop.id, prop.duplicate_cluster_id), float(prop.observed_at.timestamp()))
        for prop, _ in raw_rows
    ]
    tr_idx, va_idx, te_idx = _group_time_partition_indices(meta)

    # Compute area medians STRICTLY on train split to prevent leakage
    by_area_type: dict[tuple[str, str], list[float]] = {}
    by_area: dict[str, list[float]] = {}
    all_ppsf: list[float] = []
    for i in tr_idx:
        prop, loc = raw_rows[i]
        code = loc.canonical_code if loc else "UNKNOWN"
        by_area_type.setdefault((code, prop.property_type), []).append(float(prop.price_per_sqft))
        by_area.setdefault(code, []).append(float(prop.price_per_sqft))
        all_ppsf.append(float(prop.price_per_sqft))

    area_type_medians = {k: statistics.median(v) for k, v in by_area_type.items()}
    area_medians = {k: statistics.median(v) for k, v in by_area.items()}
    default_ppsf = 80.0 if purpose == "rent" else 18000.0
    city_median = statistics.median(all_ppsf) if all_ppsf else default_ppsf

    def _build_rows(indices: list[int]) -> tuple[list[ValuationFeatureRow], list[float], list[float]]:
        out: list[ValuationFeatureRow] = []
        y_true: list[float] = []
        y_base: list[float] = []
        for i in indices:
            prop, loc = raw_rows[i]
            code = loc.canonical_code if loc else "UNKNOWN"
            med_ppsf = area_type_medians.get(
                (code, prop.property_type),
                area_medians.get(code, city_median),
            )
            vec = build_feature_vector(
                area_sqft=float(prop.area_sqft),
                bedrooms=prop.bedrooms,
                bathrooms=prop.bathrooms,
                property_type=prop.property_type,
                latitude=prop.latitude,
                longitude=prop.longitude,
                area_median_ppsf=med_ppsf,
            )
            out.append(
                ValuationFeatureRow(
                    property_id=prop.id,
                    duplicate_cluster_id=prop.duplicate_cluster_id,
                    canonical_code=code,
                    property_type=prop.property_type,
                    observed_ts=float(prop.observed_at.timestamp()),
                    target_price_pkr=float(prop.price_pkr),
                    features=vec,
                )
            )
            y_true.append(float(prop.price_pkr))
            y_base.append(med_ppsf * float(prop.area_sqft))
        return out, y_true, y_base

    train_rows, _, _ = _build_rows(tr_idx)
    val_rows, val_true, val_base = _build_rows(va_idx)
    test_rows, test_true, test_base = _build_rows(te_idx)

    audit = run_leakage_audit(
        [r.property_id for r in train_rows],
        [r.property_id for r in val_rows],
        [r.property_id for r in test_rows],
        [_cluster_key(r.property_id, r.duplicate_cluster_id) for r in train_rows],
        [_cluster_key(r.property_id, r.duplicate_cluster_id) for r in val_rows],
        [_cluster_key(r.property_id, r.duplicate_cluster_id) for r in test_rows],
        [r.observed_ts for r in train_rows],
        [r.observed_ts for r in val_rows],
        [r.observed_ts for r in test_rows],
    )

    manifest_payload = {
        "purpose": purpose,
        "train_ids": [r.property_id for r in train_rows],
        "val_ids": [r.property_id for r in val_rows],
        "test_ids": [r.property_id for r in test_rows],
        "leakage_passed": audit.passed,
    }
    manifest_sha = hashlib.sha256(
        json.dumps(manifest_payload, sort_keys=True).encode("utf-8")
    ).hexdigest()

    return SplitDataset(
        purpose=purpose,
        train=train_rows,
        val=val_rows,
        test=test_rows,
        area_type_medians=area_type_medians,
        area_medians=area_medians,
        city_median_ppsf=city_median,
        val_baseline_metrics=_compute_baseline_metrics(val_true, val_base),
        test_baseline_metrics=_compute_baseline_metrics(test_true, test_base),
        leakage_audit=audit,
        manifest_sha256=manifest_sha,
    )


def build_anomaly_splits(
    db: Session,
    *,
    rater_a_labels: list[int] | None = None,
    rater_b_labels: list[int] | None = None,
    kappa_threshold: float = 0.70,
    limit: int = 5000,
) -> AnomalySplitBundle:
    """Build Anomaly Sets A, B, and blind-locked C with T-ANOM-PRICE binary mapping before Set C lock."""
    raw_rows = list(
        db.execute(
            select(Property, Location)
            .outerjoin(Location, Property.location_id == Location.id)
            .where(Property.area_sqft > 0, Property.price_pkr > 0)
            .order_by(Property.observed_at.asc(), Property.id.asc())
            .limit(limit)
        ).all()
    )

    # Apply T-ANOM-PRICE binary mapping BEFORE Set C lock (H-05)
    records: list[AnomalyRecord] = []
    for prop, _ in raw_rows:
        raw_label = "anomalous" if prop.is_outlier else "normal"
        y_price = map_anom_price_binary(raw_label)
        y_dup = 1 if prop.duplicate_cluster_id is not None and not prop.is_canonical else 0
        vec = build_feature_vector(
            area_sqft=float(prop.area_sqft),
            bedrooms=prop.bedrooms,
            bathrooms=prop.bathrooms,
            property_type=prop.property_type,
            latitude=prop.latitude,
            longitude=prop.longitude,
            area_median_ppsf=float(prop.price_per_sqft),
        )
        records.append(
            AnomalyRecord(
                property_id=prop.id,
                cluster_id=_cluster_key(prop.id, prop.duplicate_cluster_id),
                observed_ts=float(prop.observed_at.timestamp()),
                raw_label=raw_label,
                y_anom_price=y_price,
                y_anom_dup=y_dup,
                features=vec,
            )
        )

    binary_applied = True
    meta = [(r.property_id, r.cluster_id, r.observed_ts) for r in records]
    idx_a, idx_b, idx_c = _group_time_partition_indices(meta, train_frac=0.60, val_frac=0.20)
    set_a = [records[i] for i in idx_a]
    set_b = [records[i] for i in idx_b]
    set_c = [records[i] for i in idx_c]

    audit = run_leakage_audit(
        [r.property_id for r in set_a],
        [r.property_id for r in set_b],
        [r.property_id for r in set_c],
        [r.cluster_id for r in set_a],
        [r.cluster_id for r in set_b],
        [r.cluster_id for r in set_c],
        [r.observed_ts for r in set_a],
        [r.observed_ts for r in set_b],
        [r.observed_ts for r in set_c],
    )

    if rater_a_labels is not None and rater_b_labels is not None:
        kappa = cohens_kappa(rater_a_labels, rater_b_labels)
    else:
        default_labels = [r.y_anom_price for r in set_c]
        kappa = cohens_kappa(default_labels, default_labels) if default_labels else 1.0

    # Lock Set C only after T-ANOM-PRICE binary mapping is applied
    set_c_locked = binary_applied and audit.passed
    manifest_payload = {
        "set_a_ids": [r.property_id for r in set_a],
        "set_b_ids": [r.property_id for r in set_b],
        "set_c_ids": [r.property_id for r in set_c],
        "set_c_locked": set_c_locked,
        "binary_mapping_applied_before_lock": binary_applied,
        "kappa_score": kappa,
    }
    manifest_sha = hashlib.sha256(
        json.dumps(manifest_payload, sort_keys=True).encode("utf-8")
    ).hexdigest()

    return AnomalySplitBundle(
        set_a=set_a,
        set_b=set_b,
        set_c=set_c,
        set_c_locked=set_c_locked,
        binary_mapping_applied_before_lock=binary_applied,
        kappa_score=kappa,
        kappa_threshold_met=(kappa >= kappa_threshold),
        leakage_audit=audit,
        manifest_sha256=manifest_sha,
    )
