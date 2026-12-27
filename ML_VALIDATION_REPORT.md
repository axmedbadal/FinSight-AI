# ML Validation Report â€” v1.2.0

> **Status updated (2026-12-27):** This is the 2026-12-19 snapshot. Hardening commits `40df9f2`, `19e7570`, `b20d209` were pushed to `origin/v1.2.0-deps-ci-hardening`; draft PR #21 is open against `main` (`main` remains `3858115`); remote CI run `52031925650` completed **success** across all 11 jobs including Docker compose smoke. Release verdict remains **NOT READY FOR RELEASE**; see `V1_2_0_RELEASE_BLOCKER_REPORT.md` and `UPDATED_REMAINING_ISSUES.md`.

**Date:** 2026-12-19
**Branch:** `v1.2.0-engineering` (code commits `ec6c4a1..87a7829`; committed
locally, not pushed/released)
**Scope:** ML-1 (uncertainty training and validation), chronological OOS /
calibration checks, QA-2, and meta-labeler gating.

> **Trust warning:** untrained or uncalibrated predictions must not be treated
> as trustworthy. The live signal path enforces this by failing closed unless
> the meta-labeler reports a calibrated model with a positive version. No
> empirical profitability or forecast-accuracy claim is made. No retraining
> study on real market history was executed in this pass.

---

## 1. ML-1 implementation

### Uncertainty heads are now trained

- Added `gaussian_nll_loss(pred, target, log_var)` with log-variance clamped
  to `[-10, 10]` (`LOG_VAR_MIN`/`LOG_VAR_MAX`) for numerical stability.
- Training loss is now `point MSE + Gaussian NLL + alignment loss` (alignment
  encourages the uncertainty head's mean to track the point prediction).
  Previously uncertainty heads were never driven by the loss.
- `PricePredictionModel.forward` clamps exported log-variance.
- Validation collects predicted standard deviations and reports coverage /
  uncertainty diagnostics; `DataPreprocessor.inverse_transform_target_std`
  converts scaled standard deviations back to target scale.
- `_normal_z_score` computes the two-sided quantile from the configured
  confidence level (removed hard-coded 1.96 and stray expression).
- `EnsemblePredictor` aleatoric standard-deviation averaging fixed to preserve
  prediction shape.

### Chronological OOS and calibration checks

- Training retains chronological splits; validation loader is marked as
  chronological OOS and `evaluate_ensemble` rejects a non-chronological loader
  by default (opt-in override exists for explicitly labelled tests).
- Ensemble evaluation includes Gaussian NLL, multi-level coverage, coverage
  error, interval Brier score, calibration error, mean std and sample count.
- `ModelCalibrator.evaluate` reports Brier score and expected calibration error
  (ECE) via `brier_score` / `expected_calibration_error`.
- `should_retrain` flattening issue fixed so decay detection sees scalar/array
  values correctly.
- `heterogeneous_ensemble.py`: meta-learner Ridge is trained on the earlier
  chronological OOS slice; the later slice (`calibration_fraction=0.2` default)
  is held out for conformal residuals. Saved/loaded metadata records split
  sizes, fraction and chronological flag.
- QA-2: aware datetimes are normalized to UTC-naive before `datetime64[us]`
  conversion in `meta_labeler.py`; numpy deprecation warning path removed.
- QA-1 typing fixes in `meta_labeler.py` normalize walk-forward window
  timestamps to Python `datetime`.

---

## 2. Meta-labeler gate contract

`SignalGenerator._predict_meta_probability` returns `None` unless:

- a meta-labeler is available and prediction succeeds,
- `calibrated` is `True`,
- `model_version > 0`,
- probability is finite (clamped to `[0, 1]`).

`None` is passed explicitly to `CouncilOrchestrator.evaluate` so the mandatory
`SignalIntegrityGate` rejects the signal. This means a fresh repository with no
trained model will produce `HOLD`, not an unvalidated trade.

---

## 3. Verification evidence

- `tests/unit/test_ml_uncertainty.py`: **17 passed** (from targeted run) â€”
  covers Gaussian NLL gradients/uncertainty head updates, non-chronological
  loader rejection, ensemble metrics, calibration metrics, chronological
  heterogeneous split.
- ML regressions (`test_ml_trainer_loading.py`,
  `test_phase2_infrastructure.py`, `test_meta_labeler_features.py`,
  `tests/test_ml_trainer.py`) passed in earlier targeted verification.
- `tests/test_meta_labeler_features.py` passed after QA-2.
- Combined signal-gate/meta/security run: 53 passed.
- Full suite: **870 passed, 8 warnings in 382.43 s (0:06:22)**.

---

## 4. Limits and open work

- Tests use synthetic fixtures and small deterministic samples; they verify
  mechanics (loss, guards, shapes, metrics), not real-world predictive skill.
- Existing shipped/uncalibrated models are not validated by this pass and
  remain untrustworthy.
- No retraining study, walk-forward accuracy benchmark, or calibration curve
  on real history was performed.
- `heterogeneous_ensemble` still depends on optional libraries; training was
  not run end-to-end on production-scale data.
- Treat all ML outputs as research artifacts until independently trained,
  calibrated and evaluated out-of-sample.
