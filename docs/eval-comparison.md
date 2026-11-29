# PropAgent AI — Honest Evaluation Comparison

Baseline (`docs/baseline/eval_baseline.json`) vs. Phase 7 (`python -m eval.run_eval` on 1,500 synthetic records, seed=42):

| Metric | Phase 7 Observed | Notes |
|---|---|---|
| Retrieval `precision_at_5` | `0.775` | 0.0% no-result rate |
| Retrieval `recall_at_5` | `0.4301` | — |
| Retrieval `ndcg_at_5` | `0.901` | — |
| Valuation `baseline_median_ppsf` | MAE `8,425,118 PKR`, RMSE `13,765,670 PKR`, MAPE `12.83%` | Strongest on MAE/MAPE |
| Valuation `baseline_linear_regression` | MAE `12,351,042 PKR`, RMSE `17,245,762 PKR`, MAPE `31.12%` | — |
| Valuation `xgboost` | MAE `8,462,037 PKR`, RMSE `13,388,841 PKR`, MAPE `13.85%` | Beats Linear Regression & beats median baseline on RMSE; trails median baseline slightly on MAE/MAPE |
| Conformal Coverage | `0.661` empirical vs `0.80` target | Reported honestly without tuning on test split |
| Orchestrator Completion / Evidence / Verifier | `1.0` / `1.0` / `1.0` | `prompt_injection_neutralized: true`, `avg_latency_ms: 44.2` |

> Note: Evaluation dataset is synthetic (`is_synthetic: true`, **Illustrative — not real market data**). When `ML_LITE_MODE=true`, the system runs without loading pickled ML artifacts.
