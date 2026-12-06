"""Phase 7 ML Training: separate sale/rent pipelines, conformal PICP, stat tests, geo gen, and Anomaly Set B->C."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import average_precision_score, f1_score
from xgboost import XGBRegressor

from app.ml.data_prep import AnomalyRecord, AnomalySplitBundle, SplitDataset
from app.ml.features import FEATURE_NAMES, to_numpy_matrix


@dataclass(frozen=True, slots=True)
class ValuationTrainReport:
    """Comprehensive training, calibration, ablation, and generalization report."""

    purpose: Literal["sale", "rent"]
    model_mae_pkr: float
    baseline_mae_pkr: float
    improvement_pct: float
    picp: float
    max_segment_mape_pct: float
    stat_sig_z: float
    stat_sig_p_value: float
    learning_curve: list[dict[str, float]]
    ablation_without_ppsf_mae: float
    geo_generalization_ratio: float | None


@dataclass(frozen=True, slots=True)
class SetBModelMetrics:
    """Set B validation metrics for a single anomaly candidate."""

    model_name: str
    pr_auc: float
    best_threshold: float
    f1_at_threshold: float


@dataclass(frozen=True, slots=True)
class GroupBootstrapCI:
    """95% group-bootstrap confidence interval."""

    mean: float
    lower_95: float
    upper_95: float


@dataclass(frozen=True, slots=True)
class AnomalyEvalReport:
    """Set B comparison + frozen threshold + one-time Set C evaluation with prevalence & 95% CIs."""

    set_b_comparison: list[SetBModelMetrics]
    selected_model_name: str
    frozen_threshold: float
    frozen_before_set_c: bool
    set_c_raw_pr_auc: float
    set_c_prevalence_weighted_pr_auc: float
    set_c_f1: float
    set_c_pr_auc_ci: GroupBootstrapCI
    set_c_f1_ci: GroupBootstrapCI


def _paired_z_and_p(model_err: np.ndarray, base_err: np.ndarray) -> tuple[float, float]:
    diff = base_err - model_err
    n = len(diff)
    if n < 2:
        return 0.0, 1.0
    mean_d = float(np.mean(diff))
    std_d = float(np.std(diff, ddof=1))
    if std_d <= 1e-12:
        z = 0.0 if abs(mean_d) <= 1e-12 else (10.0 if mean_d > 0 else -10.0)
    else:
        z = mean_d / (std_d / math.sqrt(n))
    # Two-sided normal approximation p-value
    p = math.erfc(abs(z) / math.sqrt(2.0))
    return round(z, 4), round(p, 6)


def train_valuation_pipeline(
    dataset: SplitDataset,
    *,
    holdout_geo_dataset: SplitDataset | None = None,
) -> tuple[XGBRegressor, ValuationTrainReport]:
    """Train separate sale or rent XGBoost model with conformal PICP, ablation, and stat tests."""
    if not dataset.train:
        raise ValueError(f"Empty training split for purpose={dataset.purpose}")

    x_train = to_numpy_matrix([r.features for r in dataset.train])
    y_train = np.asarray([r.target_price_pkr for r in dataset.train], dtype=np.float64)

    eval_rows = dataset.val if dataset.val else dataset.train
    x_eval = to_numpy_matrix([r.features for r in eval_rows])
    y_eval = np.asarray([r.target_price_pkr for r in eval_rows], dtype=np.float64)

    test_rows = dataset.test if dataset.test else eval_rows
    x_test = to_numpy_matrix([r.features for r in test_rows])
    y_test = np.asarray([r.target_price_pkr for r in test_rows], dtype=np.float64)

    model = XGBRegressor(
        n_estimators=60,
        max_depth=3,
        learning_rate=0.08,
        subsample=0.9,
        colsample_bytree=0.9,
        random_state=42,
        n_jobs=1,
    )
    model.fit(x_train, y_train)

    # Conformal symmetric relative quantile on validation split
    val_pred = np.maximum(model.predict(x_eval), 1.0)
    rel_residuals = np.abs(y_eval - val_pred) / np.maximum(val_pred, 1.0)
    q_90 = float(np.quantile(rel_residuals, 0.90)) if len(rel_residuals) > 0 else 0.15
    q_90 = max(q_90, 0.05)

    test_pred = np.maximum(model.predict(x_test), 1.0)
    low = test_pred * (1.0 - q_90)
    high = test_pred * (1.0 + q_90)
    picp = float(np.mean((y_test >= low) & (y_test <= high)))

    model_abs_err = np.abs(y_test - test_pred)
    model_mae = float(np.mean(model_abs_err))

    # Baseline predictions on test_rows using train-only area_type_medians
    base_pred = np.asarray(
        [
            dataset.area_type_medians.get(
                (r.canonical_code, r.property_type),
                dataset.area_medians.get(r.canonical_code, dataset.city_median_ppsf),
            )
            * r.features[0]
            for r in test_rows
        ],
        dtype=np.float64,
    )
    base_abs_err = np.abs(y_test - base_pred)
    base_mae = float(np.mean(base_abs_err))
    improvement_pct = ((base_mae - model_mae) / max(base_mae, 1.0)) * 100.0

    # Segment MAPE check by property_type
    seg_errors: dict[str, list[float]] = {}
    for row, yt, yp in zip(test_rows, y_test, test_pred, strict=True):
        err_pct = float(abs(yt - yp) / max(abs(yt), 1.0) * 100.0)
        seg_errors.setdefault(row.property_type, []).append(err_pct)
    max_seg_mape = max((float(np.mean(v)) for v in seg_errors.values()), default=0.0)

    z_stat, p_val = _paired_z_and_p(model_abs_err, base_abs_err)

    # Learning curve across 50% and 100% fractions
    learning_curve: list[dict[str, float]] = []
    for frac in (0.5, 1.0):
        k = max(2, int(len(x_train) * frac))
        sub_m = Ridge(alpha=1.0)
        sub_m.fit(x_train[:k], y_train[:k])
        sub_pred = sub_m.predict(x_test)
        learning_curve.append(
            {
                "train_fraction": frac,
                "mae_pkr": round(float(np.mean(np.abs(y_test - sub_pred))), 2),
            }
        )

    # Ablation: drop last feature (area_median_ppsf)
    ppsf_idx = FEATURE_NAMES.index("area_median_ppsf")
    x_tr_abl = np.delete(x_train, ppsf_idx, axis=1)
    x_te_abl = np.delete(x_test, ppsf_idx, axis=1)
    abl_model = Ridge(alpha=1.0)
    abl_model.fit(x_tr_abl, y_train)
    abl_mae = float(np.mean(np.abs(y_test - abl_model.predict(x_te_abl))))

    geo_ratio: float | None = None
    if holdout_geo_dataset is not None and holdout_geo_dataset.test:
        x_geo = to_numpy_matrix([r.features for r in holdout_geo_dataset.test])
        y_geo = np.asarray([r.target_price_pkr for r in holdout_geo_dataset.test], dtype=np.float64)
        p_geo = np.maximum(model.predict(x_geo), 1.0)
        geo_mape = float(np.mean(np.abs(y_geo - p_geo) / np.maximum(y_geo, 1.0)) * 100.0)
        in_mape = float(np.mean(model_abs_err / np.maximum(y_test, 1.0)) * 100.0)
        geo_ratio = round(geo_mape / max(in_mape, 0.1), 4)

    return model, ValuationTrainReport(
        purpose=dataset.purpose,
        model_mae_pkr=round(model_mae, 2),
        baseline_mae_pkr=round(base_mae, 2),
        improvement_pct=round(improvement_pct, 2),
        picp=round(picp, 4),
        max_segment_mape_pct=round(max_seg_mape, 2),
        stat_sig_z=z_stat,
        stat_sig_p_value=p_val,
        learning_curve=learning_curve,
        ablation_without_ppsf_mae=round(abl_mae, 2),
        geo_generalization_ratio=geo_ratio,
    )


def _best_f1_threshold(y_true: np.ndarray, scores: np.ndarray) -> tuple[float, float]:
    if len(np.unique(y_true)) < 2:
        return 0.5, 1.0 if np.all(y_true == 1) else 0.0
    best_t = 0.5
    best_f1 = -1.0
    for q in np.linspace(0.1, 0.9, 17):
        t = float(np.quantile(scores, q))
        preds = (scores >= t).astype(int)
        val = float(f1_score(y_true, preds, zero_division=0))
        if val > best_f1:
            best_f1 = val
            best_t = t
    return round(best_t, 6), round(max(best_f1, 0.0), 4)


def _safe_pr_auc(y_true: np.ndarray, scores: np.ndarray, sample_weight: np.ndarray | None = None) -> float:
    if len(np.unique(y_true)) < 2:
        return 1.0 if np.all(y_true == 1) else 0.0
    return round(float(average_precision_score(y_true, scores, sample_weight=sample_weight)), 4)


def _group_bootstrap_ci(
    records: list[AnomalyRecord],
    scores: np.ndarray,
    *,
    threshold: float,
    n_boot: int = 100,
    seed: int = 42,
) -> tuple[GroupBootstrapCI, GroupBootstrapCI]:
    rng = random.Random(seed)
    by_cluster: dict[str, list[int]] = {}
    for idx, rec in enumerate(records):
        by_cluster.setdefault(rec.cluster_id, []).append(idx)
    clusters = list(by_cluster.keys())
    if not clusters:
        z_ci = GroupBootstrapCI(mean=0.0, lower_95=0.0, upper_95=0.0)
        return z_ci, z_ci

    y_all = np.asarray([r.y_anom_price for r in records], dtype=int)
    pr_vals: list[float] = []
    f1_vals: list[float] = []
    for _ in range(n_boot):
        sampled_clusters = rng.choices(clusters, k=len(clusters))
        idxs = [i for c in sampled_clusters for i in by_cluster[c]]
        yb = y_all[idxs]
        sb = scores[idxs]
        pr_vals.append(_safe_pr_auc(yb, sb))
        f1_vals.append(float(f1_score(yb, (sb >= threshold).astype(int), zero_division=0)))

    def _summarize(vals: list[float]) -> GroupBootstrapCI:
        arr = np.asarray(vals, dtype=np.float64)
        return GroupBootstrapCI(
            mean=round(float(np.mean(arr)), 4),
            lower_95=round(float(np.quantile(arr, 0.025)), 4),
            upper_95=round(float(np.quantile(arr, 0.975)), 4),
        )

    return _summarize(pr_vals), _summarize(f1_vals)


def select_and_evaluate_anomaly_models(
    bundle: AnomalySplitBundle,
    *,
    target_prevalence: float = 0.05,
) -> AnomalyEvalReport:
    """Compare Isolation Forest vs supervised on Set B, freeze threshold, and evaluate Set C once."""
    if not bundle.set_c_locked or not bundle.binary_mapping_applied_before_lock:
        raise ValueError("Set C must have T-ANOM-PRICE binary mapping applied and be locked.")

    x_a = to_numpy_matrix([r.features for r in bundle.set_a])
    y_a = np.asarray([r.y_anom_price for r in bundle.set_a], dtype=int)
    x_b = to_numpy_matrix([r.features for r in bundle.set_b])
    y_b = np.asarray([r.y_anom_price for r in bundle.set_b], dtype=int)
    x_c = to_numpy_matrix([r.features for r in bundle.set_c])
    y_c = np.asarray([r.y_anom_price for r in bundle.set_c], dtype=int)

    # 1. Isolation Forest (unsupervised primary)
    iso = IsolationForest(n_estimators=100, contamination="auto", random_state=42)
    iso.fit(x_a)
    iso_b_scores = -iso.decision_function(x_b)
    iso_t, iso_f1 = _best_f1_threshold(y_b, iso_b_scores)
    iso_metrics = SetBModelMetrics(
        model_name="isolation_forest",
        pr_auc=_safe_pr_auc(y_b, iso_b_scores),
        best_threshold=iso_t,
        f1_at_threshold=iso_f1,
    )

    # 2. Supervised LogisticRegression (comparison candidate on Set B)
    candidates: dict[str, Any] = {"isolation_forest": iso}
    set_b_results = [iso_metrics]
    if len(np.unique(y_a)) >= 2:
        sup = LogisticRegression(max_iter=500, class_weight="balanced", random_state=42)
        sup.fit(x_a, y_a)
        sup_b_scores = sup.predict_proba(x_b)[:, 1]
        sup_t, sup_f1 = _best_f1_threshold(y_b, sup_b_scores)
        set_b_results.append(
            SetBModelMetrics(
                model_name="logistic_supervised",
                pr_auc=_safe_pr_auc(y_b, sup_b_scores),
                best_threshold=sup_t,
                f1_at_threshold=sup_f1,
            )
        )
        candidates["logistic_supervised"] = sup

    # Select winning candidate & freeze threshold on Set B BEFORE accessing Set C
    winner = max(set_b_results, key=lambda m: (m.pr_auc, m.f1_at_threshold))
    selected_name = winner.model_name
    frozen_threshold = winner.best_threshold
    frozen_before_set_c = True

    # One-time Set C evaluation
    chosen_model = candidates[selected_name]
    if selected_name == "isolation_forest":
        c_scores = -chosen_model.decision_function(x_c)
    else:
        c_scores = chosen_model.predict_proba(x_c)[:, 1]

    raw_pr_auc = _safe_pr_auc(y_c, c_scores)
    pos_rate = float(np.mean(y_c)) if len(y_c) > 0 else 0.0
    if 0.0 < pos_rate < 1.0:
        w_pos = target_prevalence / pos_rate
        w_neg = (1.0 - target_prevalence) / (1.0 - pos_rate)
        weights = np.where(y_c == 1, w_pos, w_neg)
        weighted_pr_auc = _safe_pr_auc(y_c, c_scores, sample_weight=weights)
    else:
        weighted_pr_auc = raw_pr_auc

    c_f1 = round(float(f1_score(y_c, (c_scores >= frozen_threshold).astype(int), zero_division=0)), 4)
    pr_ci, f1_ci = _group_bootstrap_ci(bundle.set_c, c_scores, threshold=frozen_threshold)

    return AnomalyEvalReport(
        set_b_comparison=set_b_results,
        selected_model_name=selected_name,
        frozen_threshold=frozen_threshold,
        frozen_before_set_c=frozen_before_set_c,
        set_c_raw_pr_auc=raw_pr_auc,
        set_c_prevalence_weighted_pr_auc=weighted_pr_auc,
        set_c_f1=c_f1,
        set_c_pr_auc_ci=pr_ci,
        set_c_f1_ci=f1_ci,
    )
