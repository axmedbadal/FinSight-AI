# 03 — Machine Learning Audit

**Date:** 2026-12-13
**Status:** **PARTIAL**

---

## 1. What was verified

| Area | Evidence | Status |
|:--|:--|:--:|
| Time-series split (no shuffled leakage) | `X[:split_idx] / X[split_idx:]`, `shuffle=False` for validation | PASS |
| Scaler leakage | `DataPreprocessor` fits scalers on `data[:split_idx]` only | PASS |
| Walk-forward validation | `TimeSeriesSplit` in `cross_validate`; backtester walk-forward support | PASS |
| Calibration persistence | `ModelCalibrator` saved alongside models and at `data/models/calibration.pkl` | PASS |
| Calibration correctness | Platt scaling fitted; unfitted fallback maps score linearly | PASS |
| Uncertainty heads | Defined and exported, **but never trained** | **FAIL** |
| Meta-labeler | Works; emits timezone deprecation warnings | PARTIAL |
| Test coverage | `test_ml_trainer.py`, `test_meta_labeler_features.py`, `test_phase2_infrastructure.py` | PASS |

## 2. Findings

### ML-F1 — Uncertainty heads are untrained (High)
`PricePredictionModel` defines `uncertainty_heads` producing `mean` and
`log_var`, and `forward()` exports them. However the training loop
(`train_single_model`) computes loss **only** on `horizon_heads`:

```python
criterion = nn.MSELoss()
...
loss = criterion(pred, y_batch)   # pred is from horizon_heads only
```

No Gaussian NLL term ever touches `uncertainty_heads`. Consequences:

- `std = exp(0.5 * log_var)` is derived from randomly initialised weights.
- `EnsemblePredictor` averages that `std` as "aleatoric uncertainty", so any
  confidence interval shown to a user is **not calibrated**.
- The exported `mean` is also unused for point prediction, which comes from
  `horizon_heads`.

**Action taken:** documented as a known defect; no silent "fix" was applied
because adding a proper NLL objective changes training dynamics and requires
retraining + calibration study. Scoped for v1.2.0. No dashboard or signal path
currently claims calibrated intervals in this pass.

### ML-F2 — Calibration fallback can mislead (Low)
When the calibration target has a single class, `ModelCalibrator.fit` appends
synthetic `[-1.0, 1.0] → [0, 1]` points. This prevents a crash but produces a
calibrator fitted on two synthetic points, not on real outcomes. It is logged as
a warning. Acceptable as a fail-safe; not a substitute for enough labelled data.

### ML-F3 — Meta-labeler timezone warning (Low)
`meta_labeler.py:196` passes timezone-aware datetimes to
`np.array(..., dtype='datetime64')`, producing a `DeprecationWarning` that will
become an error in a future NumPy. 50 warnings in the suite come from this file.
**Action:** tracked; not fixed in this pass because it requires normalising the
project's timestamp convention end-to-end.

### ML-F4 — No reliability diagram / ECE check
Calibration is fitted but there is no expected-calibration-error gate in CI.
A model can be "calibrated" and still be badly calibrated. Scoped for v1.2.0.

## 3. Positive findings

- Scaler leakage was already correctly handled with an explicit `split_idx`.
- `TimeSeriesSplit` is used for cross-validation rather than random K-fold.
- Model artifacts and calibrators are versioned under `data/models/`.
- The suite exercises training on synthetic data without network access.

## 4. Conclusion

**PARTIAL.** Core training hygiene (leakage, temporal splits, calibration
persistence) is good. The uncertainty pathway is not trained and must not be
trusted; it is documented rather than advertised.
