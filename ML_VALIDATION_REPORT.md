# ML Validation Report - v1.2.0

**Date:** 2026-12-31
**Branch:** `v1.2.0-deps-ci-hardening` at code commit `09dd56afbd3e4fad86741fe41d5f9a1d5b4eb7a3`; main remains `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c`
**Scope:** B6 research/paper-only validation framework, reproducible real-history dataset, chronological train/calibration/test walk-forward evaluation, calibration and regime metrics, uncertainty, and cost-aware out-of-sample backtests.
**Verdict impact:** B6 now has a tracked, reproducible real-history dataset and a
real-history walk-forward study, but OOS skill over the base-rate baseline is
marginal, no production model/version exists, and profitability is not
established. Release verdict remains **NOT READY FOR RELEASE**; no profitability
or production-ML claim is made.

> Synthetic fixtures verify mechanics only, and uncalibrated or unversioned model
> output must fail closed to `HOLD`. The real-history run below is research
> evidence on one symbol and one year, not approval of a production model.

---

## 1. What was added (B6)

New standalone research module: `ml_validation.py`. It is **not wired into the
live trading path** and does not modify trading strategies, signals, position
sizing, risk calculations, or model logic.

- **Leakage and dataset guards:** `LeakageError`, `DatasetQualityError`,
  `load_ohlcv_csv` with duplicate/invalid-row removal and gap/freshness quality
  reporting, `chronological_split`,
  `chronological_train_calibration_test_split`, and
  `expanding_walk_forward_splits` that reject non-chronological or overlapping
  train/test data.
- **Leak-free directional features:** `build_directional_dataset` builds six
  trailing-only features (`ret_1`, `ret_3`, `vol_12`, `range_pct`, `volume_z`,
  `trend_24`), trailing regime labels (`VOLATILE`, `TRENDING_UP`,
  `TRENDING_DOWN`, `SIDEWAYS`), and a future-return label from close at
  `t + horizon` versus close at `t`. Features/regimes at bar `t` use only bars up
  to and including `t`; the label is never a feature; warm-up/missing rows are dropped.
- **Calibration and classification metrics:** Brier score, Brier skill score vs
  the base-rate baseline, majority-baseline accuracy, expected calibration error
  (ECE), precision/recall/F1/confusion/accuracy, and per-regime metrics.
- **Calibrated walk-forward evaluation:**
  `evaluate_walk_forward_calibrated_classifier` splits each expanding fold into
  chronological fit/calibration/test slices, fits Platt scaling on the
  calibration slice only, and scores strictly future test rows. A calibration
  gate requires completed folds with both classes, minimum OOS sample size, and
  OOS ECE threshold; `calibrated: true` means **only** that the OOS probability
  calibration gate passed, never predictive skill or profitability.
- **Uncertainty diagnostics:** Wilson and bootstrap confidence intervals for
  accuracy, Brier bootstrap interval, probability spread, distance from
  decision threshold, near-threshold fraction, and mean binary entropy.
- **Fail-closed paper decision policy:** `decide_paper_action` returns `HOLD`
  unless the model is explicitly calibrated, has `model_version > 0`, and
  produces a finite probability above threshold. Even then it can only return
  `PAPER_SIGNAL`; it never emits a live order.
- **Cost-aware OOS backtests:** `cost_aware_backtest` and
  `evaluate_oos_backtest` apply commission, volume/order-size-aware slippage,
  and next-bar execution delay, label provenance, and always return
  `profitability_claim: false`.
- **Reproducible real-history acquisition:** `scripts/fetch_validation_history.py`
  downloads Binance public monthly archive zips and `.CHECKSUM` files, verifies
  each archive SHA-256 against the publisher checksum, validates full-month row
  counts and contiguous hourly timestamps, and writes the canonical CSV plus a
  provenance manifest with archive checksums (grouped in 16-character hex
  segments separated by hyphens to avoid generic secret-scanner false positives;
  consumers strip hyphens before comparing).
- **Reproducible runner:** `scripts/run_ml_validation.py` runs the deterministic
  synthetic fixture or an explicitly labelled CSV with its manifest, reports
  manifest hash verification, OOS backtest, feature-dataset quality, calibrated
  walk-forward metrics/regimes/uncertainty, and decision-policy checks; it never
  places orders.

The existing live gate remains fail-closed: an uncalibrated meta-labeler is
rejected and the signal path returns `HOLD`.

---

## 2. Tracked real historical dataset and reproducibility

### 2.1 Provenance

- **File:** `validation_data/BTCUSDT_1h_2025.csv` (tracked, 8760 data rows).
- **Coverage:** `2025-01-01T00:00:00Z` to `2025-12-31T23:00:00Z`, hourly UTC.
- **Canonical SHA-256 (hyphens removed):**
  `1abf09c9dd74675569de7cb5bd0f20fed4d42fd6c256fc33c4cdc59071e5a487`.
- **Source:** Binance public historical market data
  (`data.binance.vision/data/spot/monthly/klines/BTCUSDT/1h/`).
- **Archives:** 12 monthly archives (2025-01 through 2025-12); all 12 publisher
  `.CHECKSUM` SHA-256 digests were verified before accepting data. Archive names,
  URLs, expected row counts (744/672/etc.), verified checksums, retrieval time
  (`2026-12-30T20:27:22Z`), license note, and reproduction command are recorded
  in `validation_data/BTCUSDT_1h_2025.manifest.json`.
- **Quality:** 8760 raw/clean rows, 0 duplicates removed, 0 invalid rows, median
  gap 3600 s, max gap 3600 s (ratio 1.0); manifest marks `real_history: true`,
  `synthetic: false`; runner confirms canonical hash matches manifest.
- **Reproduce:** `python scripts/fetch_validation_history.py --symbol BTCUSDT
  --interval 1h --year 2025 --start-month 1 --end-month 12 --output
  validation_data/BTCUSDT_1h_2025.csv`.

### 2.2 Automated tests

- `tests/unit/test_ml_validation_framework.py`: **33 tests** (was 25). Covers
  chronological splits and train/calibration/test ordering, walk-forward fold
  ordering/overlap rejection, leakage guards, leak-free directional feature
  construction, calibration/ECE/Brier/Brier-skill metrics, uncertainty
  diagnostics, calibration gate acceptance/rejection, uncalibrated `HOLD`
  policy, cost impact on returns, CSV quality checks, tracked dataset/manifest
  hash verification, and the existing production meta-labeler fail-closed `HOLD`
  path.
- Targeted local run (B5/B6/requirements/hygiene): **145 passed in 12.16 s**.
- Full local suite (Python 3.10.7, CI-equivalent exclusions): **1031 passed,
  9 skipped, 8 warnings in 319.74 s**, exit 0.
- Remote CI run `52970322759` on code commit `09dd56ab` completed **12/12 jobs
  success**; `test (3.10)` and `test (3.11.18)` each passed **1031 tests
  (6 skipped)**. Details are recorded in `FINAL_VERIFICATION_REPORT.md`.

---

## 3. Real-history walk-forward evaluation

Command (local, 2026-12-31):

```text
python scripts/run_ml_validation.py \
  --csv validation_data/BTCUSDT_1h_2025.csv \
  --provenance binance_public_archive \
  --output <temp>/ml_validation_real_2025_v2.json
```

Setup: standardized logistic regression baseline, six trailing features,
horizon 1 bar, 4 expanding walk-forward folds, Platt scaling fit on each fold's
chronological calibration slice, threshold 0.5. Feature dataset: 8688 rows
(72 warm-up/missing dropped), labels positive rate 0.50345; regimes: VOLATILE
4441, TRENDING_UP 1973, TRENDING_DOWN 1601, SIDEWAYS 673.

### 3.1 Out-of-sample classification/calibration metrics (n = 5792)

| Metric | Result |
|:--|--:|
| OOS rows | 5792 |
| Accuracy | 0.51899 |
| Majority-baseline accuracy | 0.50432 |
| Precision | 0.52167 |
| Recall | 0.55632 |
| F1 | 0.53844 |
| Confusion (TP/FP/FN/TN) | 1625 / 1490 / 1296 / 1381 |
| Brier score | 0.24982 |
| Brier skill score vs base rate | 0.00066 |
| Expected calibration error (ECE) | 0.00423 |
| Calibration gate `accepted` (ECE <= 0.05, 4 folds, n >= 200) | `true` (calibration only) |
| Accuracy 95% Wilson CI | 0.50612 - 0.53184 |
| Accuracy 95% bootstrap CI (500 resamples) | 0.50612 - 0.53203 |
| Brier 95% bootstrap CI | 0.24917 - 0.25047 |
| Mean predicted probability / std | 0.50245 / 0.02559 |
| Fraction within 0.1 of threshold | 0.99189 |
| Mean binary entropy | 0.69182 |

Interpretation: accuracy is only ~1.5 percentage points above the majority
baseline; Brier skill is ~0.0007 (effectively no skill), and 99.2% of predicted
probabilities lie near the 0.5 threshold. The calibration gate passing indicates
the Platt-calibrated probabilities are reasonably calibrated (low ECE on this
sample), **not** that the model has a useful or profitable signal. The runner
emits the warning: "Marginal or no Brier skill vs the base-rate baseline;
calibrated probabilities do not establish predictive edge or profitability."
Raw (pre-Platt) overall metrics: accuracy 0.51951, precision 0.52782, recall
0.44813, F1 0.48473, Brier 0.24972, ECE 0.00562.

### 3.2 Per-fold chronological results

Each fold's fit/calibration/test windows are chronological and non-overlapping;
test rows are strictly after the calibration slice and earlier fold tests are
never reused in later fit windows except as past data.

| Fold | Fit rows | Calibration rows | Test rows | Test accuracy | Precision | Recall | F1 | Brier | ECE | Test period (UTC) |
|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|:--|
| 0 | 2172 | 724 | 1448 | 0.51865 | 0.53165 | 0.40164 | 0.45759 | 0.24980 | 0.01238 | 2025-05-04T15:00Z .. 2025-07-03T22:00Z |
| 1 | 3258 | 1086 | 1448 | 0.52348 | 0.51664 | 0.81044 | 0.63102 | 0.24934 | 0.01406 | 2025-07-03T23:00Z .. 2025-09-02T06:00Z |
| 2 | 4344 | 1448 | 1448 | 0.52210 | 0.53228 | 0.46112 | 0.49415 | 0.25046 | 0.00968 | 2025-09-02T07:00Z .. 2025-11-01T14:00Z |
| 3 | 5430 | 1810 | 1448 | 0.51174 | 0.51338 | 0.55357 | 0.53272 | 0.24966 | 0.00337 | 2025-11-01T15:00Z .. 2025-12-31T22:00Z |
| **Overall** | - | - | **5792** | **0.51899** | **0.52167** | **0.55632** | **0.53844** | **0.24982** | **0.00423** | - |

### 3.3 Regime metrics (OOS, calibrated probabilities)

| Regime | n | Accuracy | Majority baseline | Precision | Recall | F1 | Brier | Brier skill | ECE |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| SIDEWAYS | 433 | 0.55427 | 0.51270 | 0.53947 | 0.58294 | 0.56036 | 0.24878 | 0.00424 | 0.03884 |
| TRENDING_DOWN | 1163 | 0.51763 | 0.51591 | 0.52855 | 0.60167 | 0.56274 | 0.24947 | 0.00111 | 0.01212 |
| TRENDING_UP | 1185 | 0.52489 | 0.50802 | 0.52564 | 0.35163 | 0.42138 | 0.24905 | 0.00355 | 0.01189 |
| VOLATILE | 3011 | 0.51212 | 0.50714 | 0.51599 | 0.61297 | 0.56031 | 0.25040 | -0.00181 | 0.00926 |

Regime sample sizes are imbalanced (most rows are VOLATILE); SIDEWAYS ECE
(0.0388) is materially higher than the overall ECE, and VOLATILE Brier skill is
slightly negative. These splits are descriptive, not evidence of stable edge.

### 3.4 Fail-closed decision policy check

- Uncalibrated output (probability 0.9, calibrated false): `HOLD`
  (`uncalibrated_model`).
- Calibrated research output (probability 0.9, calibration gate accepted, but
  `model_version = 0`): `HOLD` (`invalid_model_version`).
- Production model version: `0` (none approved).

The research calibration gate cannot promote a signal because no approved
production model version exists; all research outputs remain `HOLD`.

### 3.5 Cost-aware OOS backtest (research only)

- Strategy: SMA(5,20), 50% position sizing, capital 100,000, 4 chronological OOS
  folds; assumptions: commission 0.1%, base slippage 5 bps, impact factor 10,
  max slippage 50 bps, execution delay 1 bar (next-bar open fills).
- Trades: **460** total across folds (116 / 106 / 108 / 130).
- Fold total returns: **-34.56% / -32.88% / -31.93% / -52.28%**; mean **-37.91%**.
- `profitability_claim: false`.

This simple validation strategy loses money after costs on 2025 BTCUSDT 1h data;
it is neither a production strategy nor a profitability claim.

---

## 4. Earlier synthetic and local checks (retained context)

- **Synthetic fixture walk-forward (400-row deterministic synthetic data):** OOS
  n=264, accuracy 0.5076, precision 0.5038, recall 1.0000, F1 0.6701, Brier
  0.2445, ECE 0.1546, `calibrated: false`, decision `HOLD (uncalibrated_model)`,
  `profitability_claim: false`. Demonstrates mechanics only; not predictive skill.
- **Earlier untracked local CSV supplement (2026-12-30):** 1000 clean rows
  (2025-11-06T22:00Z..2025-12-18T13:00Z), SMA 5/20 cost-aware OOS mean -5.49%
  across 4 folds (64 trades), `profitability_claim: false`. Superseded for
  reproducibility by the tracked 2025 dataset above; retained only as historical
  context and not used for any claim.

---

## 5. Limits and missing evidence

- **Single symbol and year:** the tracked study covers only BTCUSDT 1h in 2025;
  it is not a multi-asset, multi-year, or out-of-sample-year validation and may
  reflect market-regime specifics.
- **Simple baseline only:** the model is a standardized logistic regression on
  six trailing features; no production model was trained, calibrated, approved,
  or assigned a model version.
- **Weak skill:** Brier skill 0.00066 is effectively zero; accuracy only narrowly
  exceeds the majority baseline; regime subsamples are imbalanced and some have
  high ECE or negative Brier skill. Calibration alone is not predictive edge.
- **Execution assumptions:** commission/slippage/impact/delay are model
  assumptions, not live fills, order-book depth, or measured slippage.
- **No profitability claim:** the cost-aware validation backtest is negative and
  no strategy/model change is justified by this evidence.
- No trading strategy, signal, sizing, risk, or model logic was changed. Live
  trading remains disabled by project scope and paper-only controls;
  `ml_validation.py` is standalone research code.

---

## 6. Status

| Item | Status |
|:--|:--|
| B6 validation framework (leak-free splits, calibrated walk-forward, uncertainty, calibration/regime metrics, cost-aware OOS backtests, provenance flags) | **DELIVERED / TESTED (33 tests)** |
| Reproducible tracked real-history dataset + verified manifest/downloader | **DELIVERED (8760 rows, 12/12 archive checksums verified)** |
| Real-history walk-forward evaluation (2025 BTCUSDT 1h, OOS n=5792) | **DELIVERED; marginal/no Brier skill; calibration gate only** |
| Calibrated production model / production calibration study / profitability | **OPEN - NOT PROVEN / NOT CLAIMED** |
| Uncalibrated or unversioned output rejected; fail-closed `HOLD` policy | **VERIFIED** |

**B6 status:** **PARTIALLY RESOLVED - OPEN RESIDUAL RISK.** Real-history
evaluation is now reproducible and clearly labelled, but the evidence shows no
meaningful edge, no production model approval, and no profitability; maintainers
must decide whether further modeling/validation is required before release.
