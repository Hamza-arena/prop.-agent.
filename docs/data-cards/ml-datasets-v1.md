# ML Datasets v1 Data Card (Phase 6)

## 1. Datasets
- **Sale Valuation (`purpose='sale'`):** Canonical non-outlier residential sale listings (`area_sqft > 0`, `price_pkr > 0`), split strictly by group-and-time (`70% train / 15% val / 15% test`).
- **Rent Valuation (`purpose='rent'`):** Canonical non-outlier residential rental listings (`area_sqft > 0`, `price_pkr > 0`), modeled separately from sale listings with no cross-purpose pooling.
- **Anomaly Sets A / B / C:**
  - **Set A:** Training/unlabeled candidate pool (`60%`).
  - **Set B:** Validation & model/threshold selection pool (`20%`).
  - **Set C:** Blind, locked evaluation pool (`20%`) hashed via SHA-256 split manifest.

## 2. Leakage Controls
- Hierarchical `area_type_medians` and `area_medians` are computed **exclusively on the training split**.
- `duplicate_cluster_id` groups never span across `train`, `val`, or `test` (nor across Set A, B, C).
- Temporal ordering is strictly enforced (`max(train_ts) <= min(val_ts) <= min(test_ts)`).

## 3. H-05 & Inter-Annotator Agreement
- **T-ANOM-PRICE Binary Mapping:** Raw tier/severity labels (`normal`, `minor`, `severe`, `anomalous`, `outlier`) are mapped to `{0, 1}` **before** Set C lock.
- **Cohen's κ:** Set C human labels require `κ >= 0.70` before lock approval.
