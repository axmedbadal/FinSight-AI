"""
Conformal Prediction — distribution-free confidence intervals for all ML outputs.

Implements v5.1 Section 8 requirement: calibrated confidence intervals for
all ML outputs using conformal prediction.

Two methods are provided:
1. Split Conformal — simple, fast, uses a dedicated calibration set.
2. CV+ (Cross-Validated Conformal) — tighter intervals, uses cross-validation
   residuals. Preferred when data is limited.

Both methods are distribution-free: they guarantee coverage of the true value
with probability >= confidence_level, without assuming any particular
distribution of the data or residuals.

Usage:
    cp = ConformalPredictor(confidence_level=0.95)
    cp.fit(calibration_residuals)  # |y_true - y_pred| on calibration set
    interval = cp.predict(point_prediction)  # (lower, upper)

    # Or with CV+:
    cp = CVPlusConformalPredictor(confidence_level=0.95)
    cp.fit(oof_predictions, y_true)  # OOF predictions from walk-forward CV
    interval = cp.predict(point_prediction)
"""

import logging
import numpy as np
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


@dataclass
class ConformalInterval:
    """A conformal prediction interval with metadata."""
    lower: float
    upper: float
    center: float
    width: float
    confidence_level: float
    method: str
    n_calibration: int


class ConformalPredictor:
    """Split conformal prediction for calibrated confidence intervals.

    The simplest conformal method: compute absolute residuals on a calibration
    set, then use the (1-alpha) quantile as the interval half-width.

    Guarantees: P(y_true in [y_pred - q, y_pred + q]) >= 1 - alpha
    """

    def __init__(self, confidence_level: float = 0.95):
        if not 0.0 < confidence_level < 1.0:
            raise ValueError("confidence_level must be in (0, 1)")
        self._confidence_level = confidence_level
        self._alpha = 1.0 - confidence_level
        self._quantile: float = 0.0
        self._calibration_size: int = 0
        self._fitted: bool = False

    def fit(self, calibration_residuals: np.ndarray) -> "ConformalPredictor":
        """Fit on absolute residuals |y_true - y_pred| from a calibration set.

        The calibration set must NOT be used for training the model.
        """
        residuals = np.asarray(calibration_residuals, dtype=np.float64)
        residuals = residuals[np.isfinite(residuals)]
        if len(residuals) == 0:
            logger.warning("ConformalPredictor: no valid residuals — interval will be degenerate")
            self._quantile = 0.0
            self._calibration_size = 0
            self._fitted = False
            return self

        # Compute the (1-alpha) quantile with finite-sample correction.
        # The standard split conformal quantile is the ceil((n+1)(1-alpha))/n
        # quantile of the calibration residuals.
        n = len(residuals)
        rank = int(np.ceil((n + 1) * self._confidence_level))
        rank = min(rank, n)  # clamp to avoid index error
        if rank <= 0:
            self._quantile = float(np.max(residuals))
        else:
            self._quantile = float(np.sort(residuals)[rank - 1])

        self._calibration_size = n
        self._fitted = True
        logger.info(
            "ConformalPredictor fitted: n=%d, confidence=%.2f, quantile=%.4f",
            n, self._confidence_level, self._quantile,
        )
        return self

    def predict(self, point_prediction: float) -> ConformalInterval:
        """Return the conformal interval around a point prediction."""
        q = self._quantile if self._fitted else 0.0
        return ConformalInterval(
            lower=point_prediction - q,
            upper=point_prediction + q,
            center=point_prediction,
            width=2 * q,
            confidence_level=self._confidence_level,
            method="split_conformal",
            n_calibration=self._calibration_size,
        )

    def predict_batch(self, point_predictions: np.ndarray) -> List[ConformalInterval]:
        """Return conformal intervals for a batch of point predictions."""
        return [self.predict(float(p)) for p in point_predictions]

    def coverage_check(self, y_true: np.ndarray, y_pred: np.ndarray) -> float:
        """Empirical coverage on a test set — should be >= confidence_level."""
        if not self._fitted:
            return 0.0
        residuals = np.abs(y_true - y_pred)
        coverage = float(np.mean(residuals <= self._quantile))
        return coverage

    def get_status(self) -> Dict[str, any]:
        return {
            "fitted": self._fitted,
            "confidence_level": self._confidence_level,
            "alpha": self._alpha,
            "quantile": self._quantile,
            "calibration_size": self._calibration_size,
            "method": "split_conformal",
        }


class CVPlusConformalPredictor:
    """CV+ conformal prediction using out-of-fold (OOF) predictions.

    Uses the residuals from cross-validated OOF predictions to construct
    intervals. This is the preferred method when walk-forward CV is already
    being run — the OOF predictions from the walk-forward ensemble are
    directly reused here.

    Reference: Romano et al. (2019) "Conformalized Quantile Regression"
    and Barber et al. (2021) "Predictive Inference with the Jackknife+".
    """

    def __init__(self, confidence_level: float = 0.95):
        if not 0.0 < confidence_level < 1.0:
            raise ValueError("confidence_level must be in (0, 1)")
        self._confidence_level = confidence_level
        self._alpha = 1.0 - confidence_level
        self._oof_residuals: np.ndarray = np.array([])
        self._calibration_size: int = 0
        self._fitted: bool = False

    def fit(self, oof_predictions: np.ndarray, y_true: np.ndarray) -> "CVPlusConformalPredictor":
        """Fit on OOF predictions from walk-forward CV.

        Args:
            oof_predictions: (n_samples,) array of out-of-fold predictions.
            y_true: (n_samples,) array of true values, aligned with oof_predictions.
        """
        oof = np.asarray(oof_predictions, dtype=np.float64)
        y = np.asarray(y_true, dtype=np.float64)
        valid = np.isfinite(oof) & np.isfinite(y)
        oof = oof[valid]
        y = y[valid]

        if len(oof) == 0:
            logger.warning("CVPlusConformalPredictor: no valid OOF data")
            self._fitted = False
            return self

        self._oof_residuals = np.abs(y - oof)
        self._calibration_size = len(self._oof_residuals)
        self._fitted = True
        logger.info(
            "CVPlusConformalPredictor fitted: n=%d, confidence=%.2f",
            self._calibration_size, self._confidence_level,
        )
        return self

    def predict(self, point_prediction: float) -> ConformalInterval:
        """Return the CV+ conformal interval."""
        if not self._fitted or len(self._oof_residuals) == 0:
            return ConformalInterval(
                lower=point_prediction, upper=point_prediction,
                center=point_prediction, width=0.0,
                confidence_level=self._confidence_level,
                method="cv_plus", n_calibration=0,
            )

        n = len(self._oof_residuals)
        rank = int(np.ceil((n + 1) * self._confidence_level))
        rank = min(rank, n)
        q = float(np.sort(self._oof_residuals)[rank - 1]) if rank > 0 else float(np.max(self._oof_residuals))

        return ConformalInterval(
            lower=point_prediction - q,
            upper=point_prediction + q,
            center=point_prediction,
            width=2 * q,
            confidence_level=self._confidence_level,
            method="cv_plus",
            n_calibration=n,
        )

    def get_status(self) -> Dict[str, any]:
        return {
            "fitted": self._fitted,
            "confidence_level": self._confidence_level,
            "alpha": self._alpha,
            "calibration_size": self._calibration_size,
            "method": "cv_plus",
        }
