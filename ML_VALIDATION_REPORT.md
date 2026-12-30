# ML Validation Report - v1.2.0

**Date:** 2026-12-30
**Branch:** `v1.2.0-deps-ci-hardening` at implementation commit `3678c21c1469b8f8addb4d90f303501e55417d4e`; verified with final code/CI commit `8bbe2b0de91831d1e02e5f97b1b312c324dc4f79` and CI run `52819847738`
**Scope:** B6 research/paper-only validation framework, leak-free splits, walk-forward evaluation, calibration metrics, regime metrics, and cost-aware out-of-sample backtests.
**Verdict impact:** B6 framework is implemented and tested, but real-history production ML validation evidence is still missing. Release verdict remains **NOT READY FOR RELEASE**; no profitability or calibrated-production-ML claim is made.

> This report supersedes the 2026-12-19 snapshot's open-work notes where they describe missing validation mechanics. The underlying warning is unchanged: synthetic fixtures verify mechanics only, and uncalibrated model output must fail closed to `HOLD`.

---

## 1. What was added (B6)

New standalone research module: `ml_validation.py`. It is **not wired into the live trading path** and does not modify trading strategies, signals, position sizing, risk calculations, or model logic.

- **Leakage and dataset guards:** `LeakageError`, `DatasetQualityError`, `load_ohlcv_csv` with duplicate/invalid-row removal and gap/freshness quality reporting, `chronological_split`, and `expanding_walk_forward_splits` that reject non-chronological or overlapping train/test data.
- **Calibration and classification metrics:** Brier score, expected calibration error (ECE), precision/recall/F1/confusion/accuracy, per-regime metrics, and an explicit calibrated flag.
- **Fail-closed paper decision policy:** `decide_paper_action` returns `HOLD` unless the model is explicitly calibrated, has `model_version > 0`, and produces a finite probability above the threshold. Even then it can only return `PAPER_SIGNAL`; it never emits a live order.
- **Walk-forward evaluation:** `evaluate_walk_forward_classifier` evaluates expanding folds with no look-ahead and marks synthetic fixtures as non-real history.
- **Cost-aware OOS backtests:** `cost_aware_backtest` and `evaluate_oos_backtest` apply commission, slippage, and execution delay, label provenance (`synthetic_fixture` vs `local_raw_csv`), and always return `profitability_claim: false`.
- **Reproducible runner:** `scripts/run_ml_validation.py` runs the deterministic synthetic fixture or an explicitly labelled local CSV; it never places orders.

The existing live gate remains fail-closed: an uncalibrated meta-labeler is rejected and the signal path returns `HOLD`.

---

## 2. Verification evidence

### 2.1 Automated tests

- `tests/unit/test_ml_validation_framework.py`: **25 passed**. Coverage includes chronological split rejection, walk-forward fold ordering, leakage detection, synthetic-fixture flagging, calibration/ECE/Brier metrics, uncalibrated `HOLD` policy, cost impact on returns, CSV quality checks for bad rows/duplicates/missing columns, and the existing production meta-labeler fail-closed `HOLD` path.
- Full local suite (Python 3.10, CI exclusions): **1018 passed, 9 skipped, 8 warnings** in 332.76 s, exit 0 (latest local run after final code edits).
- Remote CI run `52819847738` on `8bbe2b0`: `test (3.10)` and `test (3.11.15)` each reported **1018 passed, 6 skipped** (warnings: 4 on 3.10, 39 on 3.11.15); see `FINAL_VERIFICATION_REPORT.md` for exact job results.

### 2.2 Synthetic fixture walk-forward run

Command: `python scripts/run_ml_validation.py --output <temp>/ml_validation_synthetic.json`
Dataset: 400-row deterministic synthetic fixture (`provenance: synthetic_fixture`, `real_history: false`).

| Metric | Result |
|:--|:--|
| Out-of-sample rows | 264 |
| Accuracy | 0.5076 |
| Precision | 0.5038 |
| Recall | 1.0000 |
| F1 | 0.6701 |
| Confusion (TP/FP/FN/TN) | 132 / 130 / 0 / 2 |
| Brier score | 0.2445 |
| Expected calibration error (ECE) | 0.1546 |
| `calibrated` flag | `false` |
| Decision-policy check | `HOLD` (`uncalibrated_model`) |
| `profitability_claim` | `false` |

Conclusion: the framework correctly reports poor/over-confident performance on this synthetic fixture and refuses to treat it as calibrated evidence. It does **not** demonstrate predictive skill.

### 2.3 Local raw CSV supplementary check

An untracked local file (`data/raw/20251218_164237_BTCUSDT_1h_20251218_164237.csv`) was processed only as supplementary local evidence; it is not committed or reproducible from the repository.

- Data quality: 1000 raw/clean rows, 0 duplicates, 0 invalid rows, 2025-11-06T22:00Z to 2025-12-18T13:00Z, median and max gap 3600 s.
- Out-of-sample cost-aware backtest (4 folds, SMA 5/20, commission 0.1%, 5 bps base slippage + 10 bps per 1% order size, 1-bar execution delay): 12/12/22/18 trades (64 total), fold returns -1.997%, -1.933%, -7.846%, -10.182%, mean **-5.49%**, `profitability_claim: false`.
- Scope caveat: one local file, one simple strategy, one year-fragment window; not a robust validation study and not evidence of profitability.

---

## 3. Limits and missing evidence

- **No curated, tracked real historical dataset** was added. Synthetic fixtures validate code mechanics only; the local CSV run is not reproducible in CI or from the repository.
- **No production model was trained, calibrated, or validated** on regime-diverse real history. No calibration curve, precision/recall stability, or walk-forward skill claim is supported.
- **No comparison to realistic live fills/order-book depth** was performed; commission/slippage assumptions are configurable model assumptions, not measured execution outcomes.
- No trading strategy, signal, sizing, risk, or model logic was changed. Live trading remains disabled by project scope and paper-only controls; `ml_validation.py` is standalone research code.
- Passing tests verify validation mechanics and fail-closed behavior, not profitability or production ML readiness.

---

## 4. Status

| Item | Status |
|:--|:--|
| B6 validation framework (leak-free splits, walk-forward, calibration/regime metrics, cost-aware OOS backtests, provenance flags) | **DELIVERED / TESTED** |
| Uncalibrated output rejected; fail-closed `HOLD` policy | **VERIFIED** |
| Production calibration study on real, curated historical data | **OPEN - missing evidence** |
| Profitability or live-trading readiness claim | **NOT MADE** |
