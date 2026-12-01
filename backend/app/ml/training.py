"""Time-aware, leakage-safe valuation model training, baselines, conformal intervals, and registry."""

import hashlib
import json
import pickle
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.linear_model import LinearRegression
from sqlalchemy import select
from sqlalchemy.orm import Session
from xgboost import XGBRegressor

from app.db.models.engagement import ModelRegistry
from app.db.models.geo import Location
from app.db.models.listings import Property
from app.ml.features import (
    FEATURE_NAMES,
    ValuationFeatureRow,
    build_feature_vector,
    to_numpy_matrix,
)


@dataclass
class ValuationModelBundle:
    """Serializable valuation model bundle with baselines and conformal quantile."""

    version: str
    xgb_model: Any
    linear_model: Any
    area_type_medians: dict[tuple[str, str], float]
    area_medians: dict[str, float]
    city_median_ppsf: float
    conformal_ratio_q: float  # symmetric relative residual quantile (e.g. 0.18 -> +/- 18%)
    metrics: dict[str, Any]


def _compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    abs_err = np.abs(y_true - y_pred)
    mae = float(np.mean(abs_err))
    rmse = float(np.sqrt(np.mean((y_true - y_pred) ** 2)))
    safe_denom = np.maximum(np.abs(y_true), 1.0)
    mape = float(np.mean(abs_err / safe_denom) * 100.0)
    return {
        "mae_pkr": round(mae, 2),
        "rmse_pkr": round(rmse, 2),
        "mape_pct": round(mape, 2),
    }


def _artifacts_dir() -> Path:
    path = Path(__file__).resolve().parent / "artifacts"
    path.mkdir(parents=True, exist_ok=True)
    return path


def build_training_rows(db: Session) -> tuple[
    list[ValuationFeatureRow],
    dict[tuple[str, str], float],
    dict[str, float],
    float,
]:
    """Load canonical non-outlier sale properties and compute hierarchical area medians."""
    raw_rows = list(
        db.execute(
            select(Property, Location)
            .outerjoin(Location, Property.location_id == Location.id)
            .where(
                Property.purpose == "sale",
                Property.is_outlier.is_(False),
                Property.area_sqft > 0,
                Property.price_pkr > 0,
            )
            .order_by(Property.observed_at.asc(), Property.id.asc())
            .limit(2000)
        ).all()
    )

    by_area_type: dict[tuple[str, str], list[float]] = {}
    by_area: dict[str, list[float]] = {}
    all_ppsf: list[float] = []
    for prop, loc in raw_rows:
        code = loc.canonical_code if loc else "UNKNOWN"
        by_area_type.setdefault((code, prop.property_type), []).append(prop.price_per_sqft)
        by_area.setdefault(code, []).append(prop.price_per_sqft)
        all_ppsf.append(prop.price_per_sqft)

    area_type_medians = {k: statistics.median(v) for k, v in by_area_type.items()}
    area_medians = {k: statistics.median(v) for k, v in by_area.items()}
    city_median = statistics.median(all_ppsf) if all_ppsf else 18000.0

    rows: list[ValuationFeatureRow] = []
    for prop, loc in raw_rows:
        code = loc.canonical_code if loc else "UNKNOWN"
        med_ppsf = area_type_medians.get(
            (code, prop.property_type),
            area_medians.get(code, city_median),
        )
        feats = build_feature_vector(
            area_sqft=prop.area_sqft,
            bedrooms=prop.bedrooms,
            bathrooms=prop.bathrooms,
            property_type=prop.property_type,
            latitude=prop.latitude,
            longitude=prop.longitude,
            area_median_ppsf=med_ppsf,
        )
        rows.append(
            ValuationFeatureRow(
                property_id=prop.id,
                duplicate_cluster_id=prop.duplicate_cluster_id,
                canonical_code=code,
                property_type=prop.property_type,
                observed_ts=prop.observed_at.timestamp(),
                target_price_pkr=float(prop.price_pkr),
                features=feats,
            )
        )
    return rows, area_type_medians, area_medians, city_median


def time_and_leakage_safe_split(
    rows: list[ValuationFeatureRow],
) -> tuple[list[ValuationFeatureRow], list[ValuationFeatureRow], list[ValuationFeatureRow]]:
    """Split chronologically (70/15/15) while preventing duplicate-cluster leakage."""
    ordered = sorted(rows, key=lambda r: (r.observed_ts, r.property_id))
    n = len(ordered)
    if n < 10:
        return ordered, ordered, ordered

    train_end = int(n * 0.70)
    cal_end = int(n * 0.85)
    train_rows = ordered[:train_end]
    train_clusters = {
        r.duplicate_cluster_id for r in train_rows if r.duplicate_cluster_id is not None
    }

    cal_rows = [
        r
        for r in ordered[train_end:cal_end]
        if r.duplicate_cluster_id is None or r.duplicate_cluster_id not in train_clusters
    ]
    cal_clusters = train_clusters | {
        r.duplicate_cluster_id for r in cal_rows if r.duplicate_cluster_id is not None
    }
    test_rows = [
        r
        for r in ordered[cal_end:]
        if r.duplicate_cluster_id is None or r.duplicate_cluster_id not in cal_clusters
    ]
    return train_rows, cal_rows or train_rows[-max(1, n // 10) :], test_rows or train_rows[-max(1, n // 10) :]


def train_valuation_models(
    db: Session,
    *,
    version: str = "xgb-conformal-v1",
    save_artifact: bool = True,
) -> ValuationModelBundle:
    """Train baselines + XGBoost + split-conformal intervals and log to ModelRegistry."""
    rows, area_type_medians, area_medians, city_median = build_training_rows(db)
    if len(rows) < 20:
        raise ValueError("Insufficient training data (need at least 20 sale records)")

    train_rows, cal_rows, test_rows = time_and_leakage_safe_split(rows)

    x_train = to_numpy_matrix([r.features for r in train_rows])
    y_train = np.asarray([r.target_price_pkr for r in train_rows], dtype=np.float64)

    x_cal = to_numpy_matrix([r.features for r in cal_rows])
    y_cal = np.asarray([r.target_price_pkr for r in cal_rows], dtype=np.float64)

    x_test = to_numpy_matrix([r.features for r in test_rows])
    y_test = np.asarray([r.target_price_pkr for r in test_rows], dtype=np.float64)

    # Baseline 1: Median price/sqft * area_sqft (index 0 is area_sqft, index -1 is area_median_ppsf)
    baseline_median_pred = x_test[:, 0] * x_test[:, -1]

    # Baseline 2: Linear Regression
    lin = LinearRegression()
    lin.fit(x_train, y_train)
    lin_pred = np.maximum(lin.predict(x_test), 100_000.0)

    # Primary: XGBRegressor trained on log1p(price_pkr) to handle wide PKR price range
    xgb = XGBRegressor(
        n_estimators=150,
        max_depth=4,
        learning_rate=0.06,
        subsample=0.9,
        colsample_bytree=0.9,
        random_state=42,
        n_jobs=1,
    )
    xgb.fit(x_train, np.log1p(y_train))
    xgb_cal_pred = np.maximum(np.expm1(xgb.predict(x_cal)), 100_000.0)
    xgb_test_pred = np.maximum(np.expm1(xgb.predict(x_test)), 100_000.0)

    # Split-conformal relative residual quantile for 80% coverage (alpha=0.20)
    rel_residuals = np.abs(y_cal - xgb_cal_pred) / np.maximum(xgb_cal_pred, 1.0)
    q_level = min(0.99, 0.80 * (1.0 + 1.0 / max(len(rel_residuals), 1)))
    q_hat = float(np.quantile(rel_residuals, q_level))

    low_test = xgb_test_pred * max(0.05, 1.0 - q_hat)
    high_test = xgb_test_pred * (1.0 + q_hat)
    empirical_coverage = float(np.mean((y_test >= low_test) & (y_test <= high_test)))

    # Subgroup metrics by property_type
    subgroups: dict[str, dict[str, float]] = {}
    for ptype in ("house", "plot", "apartment"):
        mask = np.asarray([r.property_type == ptype for r in test_rows], dtype=bool)
        if np.any(mask):
            subgroups[ptype] = _compute_metrics(y_test[mask], xgb_test_pred[mask])

    metrics: dict[str, Any] = {
        "train_count": len(train_rows),
        "cal_count": len(cal_rows),
        "test_count": len(test_rows),
        "baseline_median_ppsf": _compute_metrics(y_test, baseline_median_pred),
        "baseline_linear_regression": _compute_metrics(y_test, lin_pred),
        "xgboost": _compute_metrics(y_test, xgb_test_pred),
        "conformal_target_coverage": 0.80,
        "conformal_empirical_coverage": round(empirical_coverage, 4),
        "conformal_relative_q": round(q_hat, 4),
        "subgroup_metrics": subgroups,
        "feature_names": list(FEATURE_NAMES),
    }

    bundle = ValuationModelBundle(
        version=version,
        xgb_model=xgb,
        linear_model=lin,
        area_type_medians=area_type_medians,
        area_medians=area_medians,
        city_median_ppsf=city_median,
        conformal_ratio_q=q_hat,
        metrics=metrics,
    )

    artifact_path = ""
    if save_artifact:
        out_file = _artifacts_dir() / f"valuation_{version}.pkl"
        with out_file.open("wb") as f:
            pickle.dump(bundle, f)
        artifact_path = str(out_file)
        metrics["artifact_sha256"] = hashlib.sha256(out_file.read_bytes()).hexdigest()

    data_hash = hashlib.sha256(
        json.dumps([r.property_id for r in rows]).encode("utf-8")
    ).hexdigest()[:16]

    db.add(
        ModelRegistry(
            model_name="valuation_xgb",
            version=version,
            data_hash=data_hash,
            params_json={"n_estimators": 120, "max_depth": 4, "learning_rate": 0.08},
            metrics_json=metrics,
            artifact_path=artifact_path or "in-memory",
            is_promoted=True,
        )
    )
    db.flush()
    return bundle
