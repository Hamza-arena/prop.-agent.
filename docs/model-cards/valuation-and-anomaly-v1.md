# Model Card — Valuation (`T-SALE`, `T-RENT`) & Price Anomaly (`T-ANOM-PRICE`) v1 (Phase 7)

## 1. Separate Valuation Pipelines
- **`valuation_sale` (`purpose='sale'`):** Trained with `XGBRegressor` on train-only engineered features (`area_sqft`, `log_area_sqft`, `bedrooms`, `bathrooms`, property-type one-hots, coordinates, train-only `area_median_ppsf`).
- **`valuation_rent` (`purpose='rent'`):** Trained independently on rental listings with no cross-purpose pooling.
- **Calibration & Intervals:** Conformal symmetric relative residual quantile (`q_90`) computed on the validation split produces calibrated `[low, high]` ranges evaluated via PICP.
- **Diagnostics:** Learning curves, feature ablation (`area_median_ppsf` removal), paired statistical significance against hierarchical median baseline, segment MAPE checks, and geographic generalization ratio.

## 2. Anomaly Detection (`T-ANOM-PRICE`)
- **Set B Model Comparison (H-05 / H-16):** `IsolationForest` (unsupervised primary) vs `LogisticRegression` (supervised comparison when both classes are present in Set A) are benchmarked on **Set B** (`PR-AUC`, `F1`).
- **Frozen Selection:** Winning candidate and threshold are frozen on Set B **before** touching locked Set C.
- **One-Time Set C Evaluation:** Reports raw `PR-AUC`, target-prevalence-weighted `PR-AUC` (`prevalence=0.05`), `F1`, and 95% group-bootstrap confidence intervals (`cluster_id` resampling).
