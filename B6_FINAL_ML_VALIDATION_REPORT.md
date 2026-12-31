# B6 Final ML Validation Report

**Date:** 2026-12-31
**Branch:** `v1.2.0-deps-ci-hardening` (code commit `975a5e611cd9d5d01c2afe313983cf6559032dc5`; `main` / `origin/main` unchanged at `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c`)
**Scope:** Final B6 diagnosis of marginal predictive performance: stronger baselines on identical chronological splits, VOLATILE-regime diagnostics, multi-symbol/additional-period evaluation on verified public historical data, cost/slippage/realistic-execution sensitivity, and predefined out-of-sample rejection criteria.
**B6 status:** **PARTIALLY RESOLVED - OPEN RESIDUAL RISK. All tested models rejected; HOLD maintained; Release remains NOT READY FOR RELEASE.**
**Safety constraints:** Research-only; no production trading code invoked; no order placed; no trading strategy, signal, sizing, risk calculation, or production model logic changed; no profitability or production-model approval claimed; no results fabricated.

---

## 1. Root cause and diagnosis

The prior real-history study (`09dd56a`) covered only one symbol/year (BTCUSDT
1h 2025) with one standardized logistic-regression baseline. It showed OOS
accuracy 0.51899 vs majority baseline 0.50432, **Brier skill score 0.00066**
(effectively zero), ECE 0.00423 (calibration only), 99.19% of probabilities
within 0.1 of the 0.5 threshold, **VOLATILE regime Brier skill -0.00181**, and a
cost-aware SMA OOS mean return of **-37.91%**. The root cause of the release
concern was therefore not a missing test harness but **weak/unstable predictive
signal**: it was unclear whether the marginal result was specific to logistic
regression, BTCUSDT, or 2025, and whether costs/slippage eliminated any small
gross edge.

This pass expands the research-only framework to answer that question without
touching production logic:

- new module `ml_validation_extended.py` adds simple leak-free baselines and
  stronger tree/linear models on **identical chronological walk-forward splits**;
- new runner `scripts/run_ml_validation_matrix.py` evaluates the full matrix on
  verified public Binance historical datasets;
- **predefined OOS acceptance criteria** reject models that fail any gate;
- **VOLATILE regime** OOS metrics are reported for every model/dataset;
- **cost/slippage/execution-delay sensitivity** is measured across three
  profiles;
- all outputs keep `research_only: true`, `live_order_execution: false`,
  `production_model_approved: false`, and `recommended_status: HOLD`; every
  model and cost result sets `profitability_claim: false`.

---

## 2. Implementation and tests

New files:

- `ml_validation_extended.py` (research-only, not wired to live trading):
  - baselines: `BaseRateModel`, `SignFeatureModel` (persistence on `ret_1`,
    trend-follow on `trend_24`), `logistic_regression`,
    `hist_gradient_boosting`, `random_forest`;
  - `evaluate_model_acceptance(...)` applying predefined criteria and always
    returning `production_model_approved: false`, `paper_action: "HOLD"`;
  - `ValidationSMAStrategy` (SMA 5/20, 50% sizing, research validation only) and
    `evaluate_cost_sensitivity(...)` across cost profiles;
  - `evaluate_dataset_matrix(...)` verifying manifests/hashes, running all
    models, checking identical split signatures, and running cost sensitivity.
- `scripts/run_ml_validation_matrix.py` - repeatable CLI runner.
- `tests/unit/test_ml_validation_extended.py` - **7 tests** covering marginal
  rejection, strong-candidate acceptance with mandatory HOLD, real-history and
  calibration requirements, baseline probability contracts, synthetic signal
  separation, and ordered cost sensitivity on identical folds.

Total B6 tests: existing 33 (`test_ml_validation_framework.py`) + new 7 = **40
tests**; targeted B5+B6 run passed **122 tests in 7.37 s** on the final rerun
(8.72 s earlier; Python 3.10.7).

### 2.1 Predefined acceptance criteria (declared before the matrix run)

A model is accepted as a **research candidate only** if **all** of the following
pass; acceptance is never production approval:

| Criterion | Threshold |
|:--|:--|
| Real historical provenance | `real_history: true` |
| Calibration gate (existing framework gate) | accepted (`calibrated: true`) |
| OOS sample size | >= 200 |
| ECE | <= 0.05 |
| Brier skill score vs base rate | **>= 0.01** (matches existing marginal-skill warning) |
| Accuracy uplift vs test majority baseline | **>= 0.01** (1 percentage point) |
| Chronological OOS folds with positive BSS | **>= 75%** of completed folds |
| Required regime | **VOLATILE** present, n >= 100, BSS **>= 0.0** |
| Cost-aware OOS return | positive under `baseline_realistic` costs (research-only SMA 5/20 validation proxy; no production strategy implied) |

Even a model passing every criterion would remain `HOLD` until a separate
production model approval/version exists; failing any criterion means rejection.

---

## 3. Datasets (verified public history; multi-symbol and additional period)

All datasets are Binance public spot monthly 1h klines downloaded via
`scripts/fetch_validation_history.py`, with every monthly archive verified
against the publisher `.CHECKSUM` SHA-256 and recorded in a manifest. All four
manifests were re-verified: **4/4 canonical CSV SHA-256 match** and
`real_history: true` / `synthetic: false`.

| Dataset | Rows | Coverage (UTC) | Feature rows after warm-up | Positive label rate | Regimes (VOLATILE / TREND_UP / TREND_DOWN / SIDEWAYS) | Canonical SHA-256 |
|:--|--:|:--|--:|--:|:--|:--|
| BTCUSDT 1h 2024 | 8784 | 2024-01-01T00:00Z .. 2024-12-31T23:00Z | 8712 | 0.51182 | 4423 / 2277 / 1411 / 601 | `31e4ae5ef79de2b3e8546fb21bef57300e0a43c4cabab10bfd81e53803fc9db9` |
| BTCUSDT 1h 2025 | 8760 | 2025-01-01T00:00Z .. 2025-12-31T23:00Z | 8688 | 0.50345 | 4441 / 1973 / 1601 / 673 | `1abf09c9dd74675569de7cb5bd0f20fed4d42fd6c256fc33c4cdc59071e5a487` |
| ETHUSDT 1h 2025 | 8760 | 2025-01-01T00:00Z .. 2025-12-31T23:00Z | 8688 | 0.50921 | 4415 / 1893 / 1698 / 682 | `f43bc264f6290b6bd87b9f23233ff44fec0ba9e8311916534470866cc4ebfa70` |
| SOLUSDT 1h 2025 | 8760 | 2025-01-01T00:00Z .. 2025-12-31T23:00Z | 8688 | 0.50645 | 4283 / 1688 / 1924 / 793 | `03bf0e52d0f45f178a7396978269dc9a3796b4bfa2d008e89058eb6321c497ef` |

All datasets had 0 duplicate/invalid rows and full contiguous hourly coverage
(the manifests record 12 monthly archives each; row counts vary only by
calendar month length). New datasets added in this pass: BTCUSDT 2024,
ETHUSDT 2025, SOLUSDT 2025; BTCUSDT 2025 was already tracked.

**Identical splits check:** for every dataset, all 6 models were evaluated with
the same 4 expanding chronological fit/calibration/test folds, and the recorded
`(test_start, test_end)` signatures were identical across all models
(`identical_chronological_splits_across_models: true` for all 4 datasets).
Feature/label construction remains trailing-only with the future return label
never used as a feature.

---

## 4. Results on identical chronological OOS splits

OOS `n` is 5808 rows for BTCUSDT 2024 (4 folds x 1452) and 5792 rows for each
2025 dataset (4 folds x 1448). All metrics are calibrated OOS; `maj` is the
test majority baseline accuracy.

### 4.1 BTCUSDT 1h 2024

| Model | Accuracy | Maj | BSS | ECE | Positive-BSS folds | VOLATILE n / acc / BSS | Accepted? |
|:--|--:|--:|--:|--:|:--|:--|:--|
| base_rate | 0.50792 | 0.50999 | -0.00034 | 0.00799 | 0/4 | 2989 / 0.51690 / +0.00034 | No |
| persistence_ret_1 | 0.53495 | 0.50999 | +0.00412 | 0.00901 | 4/4 | 2989 / 0.53697 / +0.00521 | No |
| trend_follow_24 | 0.52324 | 0.50999 | +0.00189 | 0.00848 | 3/4 | 2989 / 0.52459 / +0.00282 | No |
| logistic_regression | **0.54167** | 0.50999 | +0.00516 | 0.01996 | 4/4 | 2989 / 0.54065 / +0.00437 | No |
| hist_gradient_boosting | 0.53099 | 0.50999 | +0.00615 | 0.00941 | 4/4 | 2989 / 0.52927 / +0.00670 | No |
| random_forest | 0.53926 | 0.50999 | **+0.00739** | 0.00961 | 4/4 | 2989 / 0.53329 / +0.00636 | No |

BTCUSDT 2024 shows the strongest—but still sub-threshold—signal: best pooled
BSS 0.00739 (random forest) and 0.00615 (gradient boosting), all positive
fold-by-fold and positive in VOLATILE, but still below the predefined 0.01 BSS
gate. All models also fail the baseline-cost gate (see section 5).

### 4.2 BTCUSDT 1h 2025

| Model | Accuracy | Maj | BSS | ECE | Positive-BSS folds | VOLATILE n / acc / BSS | Accepted? |
|:--|--:|--:|--:|--:|:--|:--|:--|
| base_rate | 0.50155 | 0.50432 | -0.00015 | 0.00305 | 0/4 | 3011 / 0.49518 / -0.00050 | No |
| persistence_ret_1 | 0.47721 | 0.50432 | -0.00229 | 0.03286 | 0/4 | 3011 / 0.47393 / -0.00298 | No |
| trend_follow_24 | **0.52141** | 0.50432 | **+0.00137** | 0.00747 | 4/4 | 3011 / 0.51478 / +0.00042 | No |
| logistic_regression | 0.51899 | 0.50432 | +0.00066 | 0.00423 | 3/4 | 3011 / 0.51212 / **-0.00181** | No |
| hist_gradient_boosting | 0.51260 | 0.50432 | -0.00160 | 0.01229 | 2/4 | 3011 / 0.50415 / -0.00503 | No |
| random_forest | 0.51640 | 0.50432 | +0.00019 | 0.00820 | 3/4 | 3011 / 0.50548 / -0.00380 | No |

In 2025 BTCUSDT the stronger tree models do **not** improve on the simple
trend-follow baseline or logistic regression; all BSS values are <= 0.00137 and
logistic/tree VOLATILE BSS is negative. The prior marginal result is confirmed
and not explained by choice of logistic regression alone.

### 4.3 ETHUSDT 1h 2025

| Model | Accuracy | Maj | BSS | ECE | Positive-BSS folds | VOLATILE n / acc / BSS | Accepted? |
|:--|--:|--:|--:|--:|:--|:--|:--|
| base_rate | 0.51088 | 0.51088 | -0.00026 | 0.00096 | 0/4 | 2930 / 0.51502 / -0.00037 | No |
| persistence_ret_1 | 0.50656 | 0.51088 | -0.00057 | 0.00730 | 1/4 | 2930 / 0.50990 / -0.00052 | No |
| trend_follow_24 | **0.51951** | 0.51088 | **+0.00201** | 0.00842 | 4/4 | 2930 / 0.51468 / +0.00099 | No |
| logistic_regression | 0.50932 | 0.51088 | -0.00103 | 0.01256 | 2/4 | 2930 / 0.50922 / -0.00205 | No |
| hist_gradient_boosting | 0.51122 | 0.51088 | +0.00057 | 0.00907 | 3/4 | 2930 / 0.51604 / +0.00240 | No |
| random_forest | 0.51796 | 0.51088 | +0.00046 | 0.00997 | 2/4 | 2930 / 0.52389 / +0.00258 | No |

ETHUSDT 2025 is mixed: trend-follow has the best pooled BSS (0.00201) while
logistic regression is negative; model ranking is unstable across folds, and
all models remain far below the 0.01 skill threshold.

### 4.4 SOLUSDT 1h 2025

| Model | Accuracy | Maj | BSS | ECE | Positive-BSS folds | VOLATILE n / acc / BSS | Accepted? |
|:--|--:|--:|--:|--:|:--|:--|:--|
| base_rate | 0.49896 | 0.51278 | -0.00137 | 0.01959 | 0/4 | 2904 / 0.49828 / -0.00139 | No |
| persistence_ret_1 | 0.49896 | 0.51278 | -0.00200 | 0.01954 | 0/4 | 2904 / 0.49828 / -0.00203 | No |
| trend_follow_24 | 0.50483 | 0.51278 | -0.00059 | 0.01836 | 2/4 | 2904 / 0.50069 / -0.00219 | No |
| logistic_regression | 0.50777 | 0.51278 | -0.00154 | 0.01238 | 0/4 | 2904 / 0.50689 / -0.00247 | No |
| hist_gradient_boosting | 0.50276 | 0.51278 | -0.00161 | 0.01816 | 0/4 | 2904 / 0.50344 / -0.00121 | No |
| random_forest | 0.50639 | 0.51278 | -0.00138 | 0.01604 | 0/4 | 2904 / 0.49759 / -0.00180 | No |

SOLUSDT 2025 has **negative BSS for every model** (including linear, tree, and
simple baselines) and all models underperform the majority baseline accuracy.
This is direct evidence against a stable cross-symbol edge.

### 4.5 Combined acceptance result

- **24 model/dataset evaluations; 0 accepted as research candidates** (all 24
  rejected by the predefined criteria).
- **All 24 fail the BSS >= 0.01 criterion**; all fail the baseline-cost gate.
- Even the best (BTCUSDT 2024 random forest, BSS 0.00739) is below the skill
  threshold and fails the cost gate; the best 2025 BTCUSDT model
  (`trend_follow_24`, BSS 0.00137) is far below it; all SOLUSDT models have
  negative BSS.
- Stronger baselines/ensembles do not consistently beat simple baselines:
  logistic regression is best by accuracy on BTCUSDT 2024 (0.54167) but negative
  BSS on ETH/SOL; random forest is best by BSS on BTCUSDT 2024 (0.00739) but
  only +0.00019 on BTCUSDT 2025 and negative on SOL.
- **Production model approval:** none; `model_version = 0`; all research
  outputs remain `HOLD` (paper-only decision policy unchanged). No production
  model, calibration sign-off, or profitability claim exists.

---

## 5. VOLATILE-regime diagnosis

VOLATILE is the largest regime (roughly 50-55% of OOS rows, n ~2904-3011 per
dataset). It is the clearest instability:

- **BTCUSDT 2024:** all models have non-negative VOLATILE BSS (+0.00034 to
  +0.00670), best for HGB/RF; still below 0.01.
- **BTCUSDT 2025:** only `trend_follow_24` is positive (+0.00042); logistic is
  **-0.00181**, random forest **-0.00380**, HGB **-0.00503**. The earlier
  finding is confirmed and worsens for tree models.
- **ETHUSDT 2025:** mixed—trend +0.00099, HGB +0.00240, RF +0.00258, logistic
  **-0.00205**.
- **SOLUSDT 2025:** **all six models negative** (-0.00247 to -0.00121),
  including trend-follow and base rate.

Root cause interpretation: in the high-volatility regime, the trailing features
have unstable/noisy relationship to next-bar direction; model ranking changes
by symbol/year and tree models can overfit past volatility rather than
generalize. No regime-specific model or production signal change is justified
by this evidence; the correct action is rejection/HOLD and further research
only if maintainers require a production ML model.

---

## 6. Cost, slippage, and realistic-execution sensitivity

Research-only `SMA(5,20)` validation strategy (50% sizing, 100,000 initial
capital, 4 identical chronological OOS folds, 1h data) under three profiles:

- `zero_cost_next_bar`: commission 0, base/impact/max slippage 0, delay 1 bar.
- `baseline_realistic`: **commission 0.1% + base 5 bps + impact 10 bps per 1%
  order size (cap 50 bps), delay 1 bar (next-bar open fill)**.
- `elevated_stress`: commission 0.2% + base 15 bps + impact 25 bps (cap 100
  bps), delay 2 bars.

All results have `profitability_claim: false`; costs are modeled assumptions,
not measured live fills/order-book depth.

| Dataset | Profile | Mean OOS total return | Fold range (min .. max) | Trades | Total transaction cost | Positive? |
|:--|:--|--:|:--|--:|--:|:--|
| BTCUSDT 2024 | zero_cost_next_bar | +3.07% | -0.55% .. +6.74% | 540 | 0.00 | Yes (before costs) |
| BTCUSDT 2024 | baseline_realistic | **-37.45%** | -43.90% .. -29.90% | 540 | 162,073.59 | No |
| BTCUSDT 2024 | elevated_stress | **-71.33%** | -76.08% .. -65.06% | 562 | 303,710.80 | No |
| BTCUSDT 2025 | zero_cost_next_bar | -3.47% | -13.52% .. +0.47% | 460 | 0.00 | No |
| BTCUSDT 2025 | baseline_realistic | **-37.91%** | -52.28% .. -31.93% | 460 | 137,801.15 | No |
| BTCUSDT 2025 | elevated_stress | **-67.88%** | -80.87% .. -62.28% | 474 | 260,479.57 | No |
| ETHUSDT 2025 | zero_cost_next_bar | +5.02% | -12.52% .. +19.81% | 712 | 0.00 | Yes (before costs) |
| ETHUSDT 2025 | baseline_realistic | **-47.82%** | -61.87% .. -34.70% | 712 | 211,763.22 | No |
| ETHUSDT 2025 | elevated_stress | **-82.82%** | -88.72% .. -78.67% | 732 | 352,167.62 | No |
| SOLUSDT 2025 | zero_cost_next_bar | +0.21% | -20.20% .. +12.34% | 734 | 0.00 | Yes (before costs) |
| SOLUSDT 2025 | baseline_realistic | **-53.64%** | -67.46% .. -45.72% | 734 | 217,150.66 | No |
| SOLUSDT 2025 | elevated_stress | **-84.68%** | -90.97% .. -80.87% | 760 | 351,552.47 | No |

Finding: even where a gross zero-cost return is positive (BTCUSDT 2024,
ETHUSDT 2025, SOLUSDT 2025), **realistic commission + slippage + fill delay
turns every dataset's research validation strategy deeply negative** (-37% to
-54% baseline; -68% to -85% stress). Costs dominate any tiny gross directional
edge, and the strategy is not production and no profitability claim is made.

---

## 7. Residual risk and limitations

1. **No accepted model / no production edge:** all 24 evaluations rejected;
   least-squares/logistic/tree/simple baselines fail predefined OOS criteria on
   every dataset. Passing calibration on a marginal model (e.g., BTCUSDT 2025
   ECE 0.00423) is only probability calibration, not predictive skill.
2. **Limited universe/periods/timeframe:** 1h spot data only, 3 symbols,
   2024-2025 (4 symbol-years); no other timeframes, order-book/depth, funding,
   derivatives, intraday microstructure, or additional venues/market regimes;
   results may not generalize.
3. **Feature/model scope:** fixed six trailing features, 1-bar horizon, simple
   fixed-hyperparameter baselines/ensembles; no exhaustive feature engineering
   or hyperparameter search was performed. Stronger models could be explored
   research-only, but current evidence does not justify production use.
4. **Cost assumptions are models, not live fills:** commission/slippage/impact
   and next-bar fills are assumptions; no order-book depth, real measured
   slippage, latency, partial fills, or exchange fee-tier calibration. Cost
   sensitivity shows direction/magnitude of risk, not exact live P&L.
5. **No approved production model:** no production model version/calibration
   sign-off; decision policy remains `HOLD` for uncalibrated/unversioned
   outputs; no real-money or live order path touched.
6. **Stop condition:** if maintainers require a production ML model or broader
   external data, that needs further approved research scope and possibly
   external resources; this pass does not fabricate or overstate performance.

---

## 8. Exact closure actions

1. **Reject all models tested in this pass** for production use; maintain
   `HOLD` / paper-only and do not wire research ML into trading logic.
2. **Maintainer scope decision for v1.2.0:** either:
   - **Option A (recommended for release safety):** document that v1.2.0 ships
     without an approved production ML model / keeps ML on HOLD, and record
     acceptance of the residual research-only ML gap; or
   - **Option B:** approve a further research project (no production changes
     until approved) with pre-registered acceptance criteria (the criteria in
     section 2.1 or stricter), broader verified datasets (more symbols,
     multiple years/regimes/timeframes), cost/execution calibration from
     realistic fills/order-book/latency data, and independent review. A model
     must pass every criterion across datasets/folds including VOLATILE, plus a
     separate production model version/approval before any integration.
3. **Data/model governance:** preserve provenance manifests/checksums,
   chronological split/leakage guards, and clear `real_history`/`synthetic`
   labels in every report; never present synthetic fixture metrics as real
   evidence.
4. **Decision policy:** keep `decide_paper_action` fail-closed (`HOLD` unless
   calibrated with `model_version > 0`, and even then `PAPER_SIGNAL` only);
   do not change trading strategies, signals, sizing, risk, or model logic
   based on this research.
5. **Re-run evidence** after any dataset/model/cost change and record exact
   commit, manifest hashes, metrics, failed criteria, and CI run before
   revisiting release readiness.

---

## 9. Status table and verdict

| Item | Status | Evidence |
|:--|:--|:--|
| Research-only extended validation framework (baselines, acceptance criteria, VOLATILE, cost sensitivity) | **DELIVERED / TESTED** | `ml_validation_extended.py`, runner, 7 new tests; B6 total 40 tests; targeted 122 passed |
| Verified multi-symbol/additional-period datasets | **DELIVERED** | 4 datasets (BTCUSDT 2024/2025, ETHUSDT 2025, SOLUSDT 2025); 4/4 manifest SHA matches; all 12+12+12+12 archive checks verified during download |
| Identical chronological split comparison | **DELIVERED** | 4/4 datasets identical `(test_start, test_end)` signatures across 6 models; 24 model/dataset evaluations |
| Predefined OOS acceptance criteria | **DELIVERED; ALL 24 REJECTED** | 0 accepted; all fail BSS >= 0.01 and cost gate; all remain HOLD |
| VOLATILE regime diagnosis | **DELIVERED; WEAK/UNSTABLE** | BTCUSDT 2024 positive but < 0.01; BTCUSDT 2025 logistic -0.00181/HGB -0.00503; ETH mixed; SOL all negative |
| Cost/slippage/execution sensitivity | **DELIVERED; NEGATIVE** | Baseline realistic mean returns -37.45% / -37.91% / -47.82% / -53.64%; stress -67.88% to -84.68%; `profitability_claim: false` |
| Production ML model approval / profitability | **ABSENT / NOT CLAIMED** | No approved model/version; research HOLD; paper-only |
| Release readiness | **NOT READY FOR RELEASE** | All models rejected; B6 residual risk open |

**B6 final verdict:** **PARTIALLY RESOLVED - OPEN RESIDUAL RISK.** The extended
research validation is reproducible and stronger than the prior single-baseline
study, and it clearly rejects all tested models on identical chronological
splits across four verified datasets. No production ML model is approved;
predictive skill is weak/absent in 2025 data, VOLATILE is unstable, and
realistic costs erase even small gross returns. Release remains **NOT READY FOR
RELEASE** until maintainers choose the closure path in section 8. No
profitability claim is made.
