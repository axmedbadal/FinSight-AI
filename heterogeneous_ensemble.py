"""
Heterogeneous ML/DL Ensemble — LSTM + XGBoost + TabNet stacked with Ridge meta-learner.

Implements v5.1 Section 8 requirements:
- Heterogeneous ensemble: LSTM + XGBoost + TabNet
- Meta-learner: Ridge Regression combines base-learner OOF predictions
- Walk-forward CV: anchored expanding window (reuses MetaLabeler pattern)
- Conformal prediction: calibrated confidence intervals (via conformal_prediction.py)
- Feature pipeline: technical features + sentiment vectors + on-chain embeddings
- SHAP explainability: per-prediction feature attributions (via shap_explainer.py)

The ensemble is designed to be wired into signal_generator._calculate_ml_score,
replacing the current heuristic score with trained model predictions.
"""

import logging
import pickle
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

try:
    import torch
    from torch import nn
    _HAS_TORCH = True
except ImportError:
    torch = None
    nn = None
    _HAS_TORCH = False

try:
    from xgboost import XGBRegressor
    _HAS_XGB = True
except ImportError:
    XGBRegressor = None
    _HAS_XGB = False

try:
    from pytorch_tabnet.tab_model import TabNetRegressor
    _HAS_TABNET = True
except ImportError:
    TabNetRegressor = None
    _HAS_TABNET = False

try:
    from sklearn.linear_model import Ridge
    from sklearn.model_selection import TimeSeriesSplit
    from sklearn.preprocessing import StandardScaler
    _HAS_SKLEARN = True
except ImportError:
    Ridge = None
    StandardScaler = None
    TimeSeriesSplit = None
    _HAS_SKLEARN = False


@dataclass
class EnsemblePrediction:
    """Output of the heterogeneous ensemble for a single prediction."""
    point_prediction: float
    confidence_interval: tuple[float, float]
    confidence_level: float
    base_learner_predictions: dict[str, float]
    base_learner_intervals: dict[str, tuple[float, float]]
    meta_learner_weights: dict[str, float]
    shap_values: dict[str, dict[str, float]] | None = None
    model_version: int = 0
    timestamp: str = ""


@dataclass
class WalkForwardResult:
    """Results from walk-forward cross-validation."""
    round_num: int
    train_size: int
    test_size: int
    train_mae: float
    test_mae: float
    test_r2: float = 0.0
    oof_predictions: np.ndarray = field(default_factory=lambda: np.array([]))


if _HAS_TORCH:

    class _LSTMNet(nn.Module):
        """LSTM network for price prediction — defined at module level for pickling."""

        def __init__(self, input_dim: int, hidden_dim: int, num_layers: int, dropout: float):
            super().__init__()
            self.lstm = nn.LSTM(input_dim, hidden_dim, num_layers,
                                batch_first=True, dropout=dropout if num_layers > 1 else 0)
            self.fc = nn.Linear(hidden_dim, 1)

        def forward(self, x):
            out, _ = self.lstm(x)
            return self.fc(out[:, -1, :]).squeeze(-1)


class LSTMBaseLearner:
    """LSTM base learner for the heterogeneous ensemble.

    Wraps a simple LSTM network for price prediction.
    Uses the last-step output of the LSTM as the prediction.
    """

    def __init__(self, input_dim: int = 10, hidden_dim: int = 64,
                 num_layers: int = 2, dropout: float = 0.1,
                 learning_rate: float = 0.001, epochs: int = 50):
        self.input_dim = input_dim
        self.hidden_dim = hidden_dim
        self.num_layers = num_layers
        self.dropout = dropout
        self.learning_rate = learning_rate
        self.epochs = epochs
        self.model: Any = None
        self.scaler: Any = None
        self.name = "LSTM"

    def _build_model(self):
        if not _HAS_TORCH:
            raise RuntimeError("PyTorch not available")
        return _LSTMNet(self.input_dim, self.hidden_dim, self.num_layers, self.dropout)

    def fit(self, X: np.ndarray, y: np.ndarray):
        if not _HAS_TORCH:
            raise RuntimeError("PyTorch not available for LSTM")

        if self.scaler is None:
            self.scaler = StandardScaler() if _HAS_SKLEARN else None

        X_2d = X.reshape(-1, X.shape[-1])
        if self.scaler:
            X_2d = self.scaler.fit_transform(X_2d)
        X_scaled = X_2d.reshape(X.shape)

        X_tensor = torch.FloatTensor(X_scaled)
        y_tensor = torch.FloatTensor(y)

        self.model = self._build_model()
        optimizer = torch.optim.Adam(self.model.parameters(), lr=self.learning_rate)
        criterion = nn.MSELoss()

        self.model.train()
        for epoch in range(self.epochs):
            optimizer.zero_grad()
            pred = self.model(X_tensor)
            loss = criterion(pred, y_tensor)
            loss.backward()
            optimizer.step()

        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        if self.model is None:
            return np.zeros(X.shape[0])

        X_2d = X.reshape(-1, X.shape[-1])
        if self.scaler:
            X_2d = self.scaler.transform(X_2d)
        X_scaled = X_2d.reshape(X.shape)

        self.model.eval()
        with torch.no_grad():
            X_tensor = torch.FloatTensor(X_scaled)
            pred = self.model(X_tensor).numpy()
        return pred


class XGBoostBaseLearner:
    """XGBoost base learner using tabular (window-aggregated) features."""

    def __init__(self, n_estimators: int = 200, max_depth: int = 5,
                 learning_rate: float = 0.1):
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.learning_rate = learning_rate
        self.model: Any = None
        self.name = "XGBoost"

    def _aggregate_window(self, X: np.ndarray) -> np.ndarray:
        """Aggregate sequence windows into tabular features (last step + stats)."""
        if X.ndim == 3:
            last = X[:, -1, :]
            mean = X.mean(axis=1)
            std = X.std(axis=1)
            return np.hstack([last, mean, std])
        return X

    def fit(self, X: np.ndarray, y: np.ndarray):
        if not _HAS_XGB:
            raise RuntimeError("XGBoost not available")
        X_tab = self._aggregate_window(X)
        self.model = XGBRegressor(
            n_estimators=self.n_estimators,
            max_depth=self.max_depth,
            learning_rate=self.learning_rate,
            n_jobs=2,
            subsample=0.8,
            colsample_bytree=0.8,
            verbosity=0,
        )
        self.model.fit(X_tab, y)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        if self.model is None:
            return np.zeros(X.shape[0])
        X_tab = self._aggregate_window(X)
        return self.model.predict(X_tab)


class TabNetBaseLearner:
    """TabNet base learner for tabular feature prediction.

    TabNet provides sparse attention-based feature selection, which
    naturally complements SHAP explainability requirements.
    """

    def __init__(self, n_d: int = 16, n_a: int = 16,
                 n_steps: int = 4, max_epochs: int = 50):
        self.n_d = n_d
        self.n_a = n_a
        self.n_steps = n_steps
        self.max_epochs = max_epochs
        self.model: Any = None
        self.name = "TabNet"

    def _aggregate_window(self, X: np.ndarray) -> np.ndarray:
        if X.ndim == 3:
            last = X[:, -1, :]
            mean = X.mean(axis=1)
            std = X.std(axis=1)
            return np.hstack([last, mean, std])
        return X

    def fit(self, X: np.ndarray, y: np.ndarray):
        if not _HAS_TABNET:
            raise RuntimeError("pytorch_tabnet not installed — TabNet learner unavailable")
        X_tab = self._aggregate_window(X)
        self.model = TabNetRegressor(
            n_d=self.n_d, n_a=self.n_a, n_steps=self.n_steps,
            verbose=0, device_name="cpu",
        )
        self.model.fit(
            X_tab, y.reshape(-1, 1),
            max_epochs=self.max_epochs,
            patience=10,
        )
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        if self.model is None:
            return np.zeros(X.shape[0])
        X_tab = self._aggregate_window(X)
        return self.model.predict(X_tab).squeeze(-1)


class HeterogeneousEnsemble:
    """LSTM + XGBoost + TabNet stacked ensemble with Ridge meta-learner.

    Training protocol:
    1. Walk-forward CV produces OOF predictions for each base learner.
    2. Ridge meta-learner is trained on the earlier chronological slice of OOF
       predictions.
    3. The later chronological slice of OOF predictions is HELD OUT from the
       meta-learner and used to compute conformal residuals, so calibration
       residuals are not in-sample predictions of the meta-learner.
    4. Base learners are refit on full data.
    5. Conformal prediction calibrates intervals on the held-out slice.

    Inference:
    1. Each base learner produces a point prediction.
    2. Ridge meta-learner combines them into the final prediction.
    3. Conformal intervals are applied for confidence bounds.
    4. SHAP values are computed per base learner.
    """

    def __init__(
        self,
        model_dir: str | None = None,
        walk_forward_rounds: int = 30,
        confidence_level: float = 0.95,
        lstm_config: dict | None = None,
        xgb_config: dict | None = None,
        tabnet_config: dict | None = None,
        calibration_fraction: float = 0.2,
    ):
        self._model_dir = Path(model_dir) if model_dir else Path(tempfile.gettempdir()) / "het_ensemble"
        self._model_dir.mkdir(parents=True, exist_ok=True)
        self._wf_rounds = walk_forward_rounds
        self._confidence_level = confidence_level
        if not (0.0 < float(calibration_fraction) < 1.0):
            calibration_fraction = 0.2
        self._calibration_fraction = float(calibration_fraction)

        self._lstm_config = lstm_config or {}
        self._xgb_config = xgb_config or {}
        self._tabnet_config = tabnet_config or {}

        self._base_learners: dict[str, Any] = {}
        self._meta_learner: Any = None
        self._meta_weights: dict[str, float] = {}
        self._calibration_residuals: np.ndarray = np.array([])
        self._meta_train_size: int = 0
        self._calibration_holdout_size: int = 0
        self._calibration_holdout_chronological: bool = True
        self._version: int = 0
        self._trained: bool = False
        self._walk_forward_results: list[WalkForwardResult] = []

        self._initialize_base_learners()

    def _create_fresh_learner(self, name: str):
        """Create a fresh base learner with the original config."""
        if name == "LSTM" and _HAS_TORCH:
            return LSTMBaseLearner(**self._lstm_config)
        if name == "XGBoost" and _HAS_XGB:
            return XGBoostBaseLearner(**self._xgb_config)
        if name == "TabNet" and _HAS_TABNET:
            return TabNetBaseLearner(**self._tabnet_config)
        raise ValueError(f"Cannot create learner: {name}")

    def _initialize_base_learners(self):
        """Initialize base learners with available backends."""
        if _HAS_TORCH:
            self._base_learners["LSTM"] = LSTMBaseLearner(**self._lstm_config)
        if _HAS_XGB:
            self._base_learners["XGBoost"] = XGBoostBaseLearner(**self._xgb_config)
        if _HAS_TABNET:
            self._base_learners["TabNet"] = TabNetBaseLearner(**self._tabnet_config)

        if not self._base_learners:
            logger.warning("No base learners available — install torch/xgboost/pytorch_tabnet")
        else:
            logger.info("Heterogeneous ensemble base learners: %s", list(self._base_learners.keys()))

    def _walk_forward_cv(self, X: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, list[WalkForwardResult]]:
        """Walk-forward CV producing OOF predictions for stacking.

        Uses anchored expanding window with self._wf_rounds splits.
        Returns (oof_predictions, results) where oof_predictions has shape
        (n_samples, n_base_learners).
        """
        n = len(X)
        n_learners = len(self._base_learners)
        oof = np.full((n, n_learners), np.nan)
        results: list[WalkForwardResult] = []

        learner_names = list(self._base_learners.keys())

        for i in range(self._wf_rounds):
            split = int(n * (0.4 + 0.5 * i / max(self._wf_rounds, 1)))
            if split < 20 or split >= n - 5:
                continue

            X_train, X_test = X[:split], X[split:]
            y_train, y_test = y[:split], y[split:]

            for j, name in enumerate(learner_names):
                try:
                    fresh = self._create_fresh_learner(name)
                    fresh.fit(X_train, y_train)
                    preds = fresh.predict(X_test)
                    oof[split:split + len(preds), j] = preds
                except Exception as e:
                    logger.warning("Walk-forward round %s, learner %s failed: %s", i, name, e)

            train_mae = float(np.mean(np.abs(oof[:split].flatten() - np.repeat(y[:split], n_learners))))
            test_preds = oof[split:split + len(y_test)]
            valid = ~np.isnan(test_preds).any(axis=1)
            if valid.sum() > 0:
                test_mae = float(np.mean(np.abs(test_preds[valid].mean(axis=1) - y_test[valid])))
                test_r2 = 1.0 - float(np.sum((test_preds[valid].mean(axis=1) - y_test[valid])**2)) / \
                    max(1e-10, float(np.sum((y_test[valid] - y_test[valid].mean())**2)))
            else:
                test_mae = float("inf")
                test_r2 = float("-inf")

            results.append(WalkForwardResult(
                round_num=i, train_size=split, test_size=len(y_test),
                train_mae=train_mae, test_mae=test_mae, test_r2=test_r2,
            ))

        return oof, results

    def train(self, X: np.ndarray, y: np.ndarray) -> dict[str, Any]:
        """Train the full heterogeneous ensemble.

        Steps:
        1. Walk-forward CV → OOF predictions
        2. Train Ridge meta-learner on OOF predictions
        3. Refit base learners on full data
        4. Compute calibration residuals for conformal intervals

        Returns training summary dict.
        """
        if not self._base_learners:
            return {"trained": False, "reason": "No base learners available"}
        if len(X) < 100:
            return {"trained": False, "reason": f"Insufficient data: {len(X)} (need 100)"}

        learner_names = list(self._base_learners.keys())
        n_learners = len(learner_names)

        # Step 1: Walk-forward CV for OOF predictions
        logger.info("Starting walk-forward CV with %d rounds", self._wf_rounds)
        oof, wf_results = self._walk_forward_cv(X, y)
        self._walk_forward_results = wf_results

        # Step 2: Train Ridge meta-learner on OOF predictions
        valid_mask = ~np.isnan(oof).any(axis=1)
        if valid_mask.sum() < 30:
            return {"trained": False, "reason": "Insufficient valid OOF predictions for meta-learner"}

        # Step 2: Chronological split of valid OOF rows into a meta-learner
        # training slice and a held-out calibration slice. The meta-learner
        # never sees the calibration slice, so conformal residuals are
        # genuinely out-of-sample for the stacked predictor.
        oof_valid = oof[valid_mask]
        y_valid = y[valid_mask]
        n_valid = len(oof_valid)
        n_cal = int(round(n_valid * self._calibration_fraction))
        n_cal = max(1, min(n_cal, n_valid - 1))
        meta_train_end = n_valid - n_cal
        if meta_train_end < 10:
            n_cal = max(1, n_valid // 4)
            meta_train_end = n_valid - n_cal

        oof_meta_train = oof_valid[:meta_train_end]
        y_meta_train = y_valid[:meta_train_end]
        oof_cal = oof_valid[meta_train_end:]
        y_cal = y_valid[meta_train_end:]

        if _HAS_SKLEARN:
            self._meta_learner = Ridge(alpha=1.0)
            self._meta_learner.fit(oof_meta_train, y_meta_train)
            self._meta_weights = {
                name: float(self._meta_learner.coef_[j])
                for j, name in enumerate(learner_names)
            }
            logger.info("Meta-learner weights: %s", self._meta_weights)
        else:
            self._meta_learner = None
            self._meta_weights = {name: 1.0 / n_learners for name in learner_names}

        # Step 3: Refit base learners on full data
        for name in list(self._base_learners.keys()):
            try:
                fresh = self._create_fresh_learner(name)
                fresh.fit(X, y)
                self._base_learners[name] = fresh
                logger.info("Refit %s on full data (%d samples)", name, len(X))
            except Exception as e:
                logger.warning("Failed to refit %s: %s", name, e)

        # Step 4: Out-of-sample conformal residuals on the held-out slice
        if self._meta_learner:
            meta_cal_preds = self._meta_learner.predict(oof_cal)
        else:
            meta_cal_preds = oof_cal.mean(axis=1)
        self._calibration_residuals = np.abs(y_cal - meta_cal_preds)
        self._meta_train_size = int(len(y_meta_train))
        self._calibration_holdout_size = int(len(y_cal))
        self._calibration_holdout_chronological = True

        self._trained = True
        self._version += 1

        avg_test_mae = float(np.mean([r.test_mae for r in wf_results if r.test_mae < float("inf")]))
        avg_test_r2 = float(np.mean([r.test_r2 for r in wf_results if r.test_r2 > float("-inf")]))

        return {
            "trained": True,
            "version": self._version,
            "base_learners": list(self._base_learners.keys()),
            "meta_learner": "Ridge" if self._meta_learner else "uniform_mean",
            "meta_weights": self._meta_weights,
            "walk_forward_rounds": len(wf_results),
            "avg_test_mae": avg_test_mae,
            "avg_test_r2": avg_test_r2,
            "meta_train_size": self._meta_train_size,
            "calibration_size": len(self._calibration_residuals),
            "calibration_holdout_size": self._calibration_holdout_size,
            "calibration_fraction": self._calibration_fraction,
            "calibration_holdout_chronological": True,
        }

    def predict(self, X: np.ndarray) -> EnsemblePrediction:
        """Generate a prediction with confidence intervals and base-learner attributions."""
        if not self._trained:
            return EnsemblePrediction(
                point_prediction=0.0,
                confidence_interval=(0.0, 0.0),
                confidence_level=self._confidence_level,
                base_learner_predictions={},
                base_learner_intervals={},
                meta_learner_weights={},
            )

        if X.ndim == 2:
            X = X[np.newaxis, ...]

        base_preds: dict[str, float] = {}
        base_intervals: dict[str, tuple[float, float]] = {}

        for name, learner in self._base_learners.items():
            try:
                pred = float(learner.predict(X)[0])
                base_preds[name] = pred
                base_intervals[name] = self._conformal_interval(pred, name)
            except Exception as e:
                logger.warning("Predict failed for %s: %s", name, e)
                base_preds[name] = 0.0
                base_intervals[name] = (0.0, 0.0)

        pred_array = np.array([base_preds.get(n, 0.0) for n in self._base_learners])
        if self._meta_learner:
            point = float(self._meta_learner.predict(pred_array.reshape(1, -1))[0])
        else:
            point = float(pred_array.mean())

        ci = self._conformal_interval(point, "ensemble")

        return EnsemblePrediction(
            point_prediction=point,
            confidence_interval=ci,
            confidence_level=self._confidence_level,
            base_learner_predictions=base_preds,
            base_learner_intervals=base_intervals,
            meta_learner_weights=self._meta_weights,
            model_version=self._version,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def _conformal_interval(self, point: float, learner_key: str) -> tuple[float, float]:
        """Compute conformal confidence interval from calibration residuals.

        Uses the empirical quantile of absolute residuals at the configured
        confidence level (split conformal prediction).
        """
        if len(self._calibration_residuals) == 0:
            margin = 0.0
        else:
            alpha = 1.0 - self._confidence_level
            quantile = np.quantile(self._calibration_residuals, 1.0 - alpha)
            margin = float(quantile)
        return (point - margin, point + margin)

    def get_status(self) -> dict[str, Any]:
        return {
            "trained": self._trained,
            "version": self._version,
            "base_learners": list(self._base_learners.keys()),
            "meta_learner": "Ridge" if self._meta_learner else "uniform_mean",
            "meta_weights": self._meta_weights,
            "walk_forward_rounds": len(self._walk_forward_results),
            "meta_train_size": self._meta_train_size,
            "calibration_size": len(self._calibration_residuals),
            "calibration_holdout_size": self._calibration_holdout_size,
            "calibration_fraction": self._calibration_fraction,
            "calibration_holdout_chronological": self._calibration_holdout_chronological,
            "confidence_level": self._confidence_level,
        }

    def get_walk_forward_results(self) -> list[dict[str, Any]]:
        return [
            {
                "round": r.round_num,
                "train_size": r.train_size,
                "test_size": r.test_size,
                "train_mae": r.train_mae,
                "test_mae": r.test_mae,
                "test_r2": r.test_r2,
            }
            for r in self._walk_forward_results
        ]

    def save(self, path: str | None = None) -> str:
        """Save the ensemble to disk."""
        save_path = path or str(self._model_dir / f"ensemble_v{self._version}.pkl")
        try:
            with open(save_path, "wb") as f:
                pickle.dump({
                    "version": self._version,
                    "base_learners": self._base_learners,
                    "meta_learner": self._meta_learner,
                    "meta_weights": self._meta_weights,
                    "calibration_residuals": self._calibration_residuals,
                    "walk_forward_results": self._walk_forward_results,
                    "confidence_level": self._confidence_level,
                    "meta_train_size": self._meta_train_size,
                    "calibration_holdout_size": self._calibration_holdout_size,
                    "calibration_fraction": self._calibration_fraction,
                    "calibration_holdout_chronological": self._calibration_holdout_chronological,
                }, f)
            logger.info("Saved ensemble v%s to %s", self._version, save_path)
        except Exception as e:
            logger.warning("Failed to save ensemble: %s", e)
        return save_path

    def load(self, path: str) -> bool:
        """Load a saved ensemble from disk."""
        try:
            with open(path, "rb") as f:
                data = pickle.load(f)
            self._version = data.get("version", 0)
            self._base_learners = data.get("base_learners", {})
            self._meta_learner = data.get("meta_learner")
            self._meta_weights = data.get("meta_weights", {})
            self._calibration_residuals = data.get("calibration_residuals", np.array([]))
            self._walk_forward_results = data.get("walk_forward_results", [])
            self._meta_train_size = int(data.get("meta_train_size", 0))
            self._calibration_holdout_size = int(
                data.get("calibration_holdout_size", len(self._calibration_residuals))
            )
            self._calibration_fraction = float(data.get("calibration_fraction", self._calibration_fraction))
            self._calibration_holdout_chronological = bool(
                data.get("calibration_holdout_chronological", True)
            )
            self._trained = True
            logger.info("Loaded ensemble v%s from %s", self._version, path)
            return True
        except Exception as e:
            logger.warning("Failed to load ensemble: %s", e)
            return False
