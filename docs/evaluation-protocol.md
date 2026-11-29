# Evaluation Protocol (`PropAgent AI`)

## 1. Purpose & Scope
This protocol defines how `make eval` (`backend/eval/run_eval.py`) evaluates retrieval, valuation, multi-agent orchestration, ablation, robustness/failure recovery, and cost/efficiency on a reproducible seeded Lahore dataset (`seed=42`, `is_synthetic=True`).

> **Important:** Metrics produced on synthetic data validate pipeline correctness and relative baseline behavior, **not** real-world Lahore market accuracy.

## 2. Metric Definitions
- **Retrieval (`evaluate_retrieval`):**
  - `Precision@5`: fraction of top-5 returned canonical listings matching all golden query criteria.
  - `Recall@5`: fraction of relevant pool retrieved in top-5.
  - `nDCG@5`: normalized discounted cumulative gain at rank 5.
  - `No-result rate`: fraction of golden queries returning 0 results.
- **Valuation (`train_valuation_models`):**
  - Chronological 70/15/15 train/calibration/test split with duplicate-cluster leakage guard.
  - `MAE`, `RMSE`, `MAPE` (guarded near zero) comparing `XGBRegressor` vs `MedianPricePerSqft` and `LinearRegression`.
  - `Empirical Conformal Coverage`: fraction of held-out test prices falling inside `[low_pkr, high_pkr]` (target 80%).
- **Orchestrator & Ablation:**
  - `Task Completion Rate`: fraction of benchmark queries completing with `status in ("ok", "partial")`.
  - `Evidence Support Rate`: fraction of non-out-of-scope responses with `len(evidence_ids) > 0`.
  - `Verifier Pass Rate`: fraction of responses passing `verify_response` with zero forbidden claims.
  - `Ablation`: compares full orchestrator vs no-Valuation and no-Risk configurations.
- **Robustness & Failure Recovery:**
  - Mid-run agent crash produces `status == "partial"` with explicit warning (never crashes).
  - Prompt-injection fixtures in listing/document text are neutralized (`injection_detected == True`) without altering behavior.
  - Zero-result queries return `status == "insufficient_evidence"` with relaxed filter suggestions.
- **Cost & Efficiency:**
  - Wall-clock latency (ms), LLM calls, and tokens consumed (0 in deterministic no-key mode).
