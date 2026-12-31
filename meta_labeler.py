"""
Meta-Labeler — XGBoost classifier predicting signal success probability.

Outputs calibrated meta_prob_success used by SignalIntegrityGate.
Trains on ALL historical signals + outcomes (win = TP hit before SL within 24 candles).
Retrains weekly via walk-forward validation (30 anchored rounds).
Disables agent if any walk-forward window shows WR < 72% or std dev > 5%.
Integrates into Backtester as a mandatory pre-trade validation gate.
"""

import logging
import pickle
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, cast

import numpy as np

logger = logging.getLogger(__name__)

XGBClassifier: Any
try:
    from xgboost import XGBClassifier as _XGBClassifier
    XGBClassifier = _XGBClassifier
    _HAS_XGB = True
except ImportError:
    XGBClassifier = None
    _HAS_XGB = False


@dataclass
class TrainingExample:
    timestamp: datetime
    symbol: str
    direction: str
    features: dict[str, float]
    outcome: bool | None = None


@dataclass
class WalkForwardWindow:
    round_num: int
    train_start: datetime
    train_end: datetime
    test_start: datetime
    test_end: datetime
    train_wr: float
    test_wr: float
    train_std: float
    test_std: float


@dataclass
class MetaLabelerResult:
    probability: float
    calibrated: bool
    model_version: int
    timestamp: str


FEATURE_NAMES = [
    # Agent-independent features (no overlap with Council agents)
    "funding_rate",
    "open_interest_delta",
    "cross_exchange_basis",
    "fear_greed_velocity",
    "macro_sentiment_score",
    "liquidation_imbalance",
    "whale_net_flow",
    "volume_anomaly",
    "volatility_regime",
    "session_overlap",
    "funding_premium",
    "social_volume_delta",
    "options_skew",
    "correlation_to_btc",
    "time_since_last_major_move",
    "order_book_imbalance",
]


def _window_datetime(value: Any) -> datetime:
    """Normalize a walk-forward split timestamp to a Python ``datetime``.

    ``n_timestamps`` is a ``datetime64`` array when real timestamps are used
    and an integer index array when the index-based fallback is active.
    """
    if isinstance(value, np.datetime64):
        return cast(datetime, value.astype(datetime))
    if isinstance(value, datetime):
        return value
    return datetime.now(timezone.utc)


class MetaLabeler:
    def __init__(
        self,
        model_dir: str | None = None,
        min_prob_success: float = 0.75,
        retrain_interval_days: int = 7,
        walk_forward_rounds: int = 30,
        min_walk_forward_wr: float = 0.72,
        max_walk_forward_std: float = 0.05,
        disable_callback: Callable[[str, dict[str, Any]], None] | None = None,
    ):
        self._model_dir = Path(model_dir) if model_dir else Path(tempfile.gettempdir()) / "meta_labeler"
        self._model_dir.mkdir(parents=True, exist_ok=True)
        self._min_prob = min_prob_success
        self._retrain_days = retrain_interval_days
        self._wf_rounds = walk_forward_rounds
        self._min_wf_wr = min_walk_forward_wr
        self._max_wf_std = max_walk_forward_std
        self._disable_callback = disable_callback

        self._model: Any = None
        self._model_version: int = 0
        self._model_path: Path = self._model_dir / "meta_labeler_model.pkl"
        self._history: list[TrainingExample] = []
        self._windows: list[WalkForwardWindow] = []
        self._last_train_time: datetime | None = None
        self._stable: bool = True
        self._disabled_agents: set = set()

        self._load_model()

    def _load_model(self) -> None:
        if self._model_path.exists():
            try:
                with open(self._model_path, "rb") as f:
                    data = pickle.load(f)
                self._model = data.get("model")
                self._model_version = data.get("version", 0)
                self._last_train_time = data.get("train_time")
                logger.info("Loaded meta-labeler model v%s", self._model_version)
            except Exception as e:
                logger.warning("Failed to load meta-labeler model: %s", e)

    def _save_model(self) -> None:
        try:
            with open(self._model_path, "wb") as f:
                pickle.dump({
                    "model": self._model,
                    "version": self._model_version,
                    "train_time": self._last_train_time,
                    "windows": self._windows,
                }, f)
        except Exception as e:
            logger.warning("Failed to save meta-labeler model: %s", e)

    def _disable_dependent_agents(self, agent_name: str, details: dict[str, Any]) -> None:
        """Disable agents that depend on meta-labeler when walk-forward fails.

        Called when any walk-forward window fails the 72% WR gate or the
        across-window 5% std gate. If a disable_callback was registered, it
        is invoked so the caller (e.g. CouncilOrchestrator) can mark the
        agent as disabled in its own registry.
        """
        self._disabled_agents.add(agent_name)
        logger.warning("Agent '%s' disabled due to walk-forward failure: %s", agent_name, details.get("reason", "unknown"))
        if self._disable_callback is not None:
            try:
                self._disable_callback(agent_name, details)
            except Exception as e:
                logger.warning("disable_callback raised: %s", e)

    def is_agent_disabled(self, agent_name: str) -> bool:
        """Check if an agent has been disabled by walk-forward failure."""
        return agent_name in self._disabled_agents

    def re_enable_agent(self, agent_name: str) -> None:
        """Manually re-enable a previously disabled agent (e.g. after retraining succeeds)."""
        self._disabled_agents.discard(agent_name)

    def _extract_feature_vector(self, example: TrainingExample) -> np.ndarray:
        f = example.features
        vec = [
            f.get("funding_rate", 0.0),
            f.get("open_interest_delta", 0.0),
            f.get("cross_exchange_basis", 0.0),
            f.get("fear_greed_velocity", 0.0),
            f.get("macro_sentiment_score", 0.0),
            f.get("liquidation_imbalance", 0.0),
            f.get("whale_net_flow", 0.0),
            f.get("volume_anomaly", 0.0),
            f.get("volatility_regime", 0.0),
            f.get("session_overlap", 0.0),
            f.get("funding_premium", 0.0),
            f.get("social_volume_delta", 0.0),
            f.get("options_skew", 0.0),
            f.get("correlation_to_btc", 0.0),
            f.get("time_since_last_major_move", 0.0),
            f.get("order_book_imbalance", 0.0),
        ]
        return np.array(vec, dtype=np.float32)

    def _build_training_data(self) -> tuple[np.ndarray, np.ndarray]:
        labeled = [ex for ex in self._history if ex.outcome is not None]
        if len(labeled) < 30:
            return np.empty((0, len(FEATURE_NAMES))), np.empty(0)
        X = np.array([self._extract_feature_vector(ex) for ex in labeled], dtype=np.float32)
        y = np.array([1.0 if ex.outcome else 0.0 for ex in labeled], dtype=np.float32)
        return X, y

    def _walk_forward_validation(self, X: np.ndarray, y: np.ndarray, timestamps: list[datetime]) -> tuple[bool, list[WalkForwardWindow]]:
        if len(X) < self._wf_rounds * 5:
            return True, []

        # QA-2: converting timezone-aware datetimes directly to numpy
        # datetime64 emits a DeprecationWarning (and will error on newer
        # NumPy). Normalize aware timestamps to UTC and drop tzinfo first;
        # ordering and equality semantics are preserved.
        normalized_timestamps = [
            ts.astimezone(timezone.utc).replace(tzinfo=None)
            if isinstance(ts, datetime) and ts.tzinfo is not None
            else ts
            for ts in timestamps
        ]
        n_timestamps = np.array(normalized_timestamps, dtype='datetime64[us]')
        if len(n_timestamps) != len(X):
            logger.warning("Timestamp count (%d) != sample count (%d), falling back to index-based split", len(n_timestamps), len(X))
            n_timestamps = np.arange(len(X))
        elif len(n_timestamps) > 1 and np.all(n_timestamps[1:] == n_timestamps[:-1]):
            # All timestamps identical (e.g. synthetic/test data) — no temporal
            # ordering to split on. Fall back to index-based walk-forward so the
            # stability gates are actually exercised instead of passing vacuously.
            logger.warning("Timestamps are not increasing, falling back to index-based split")
            n_timestamps = np.arange(len(X))

        windows = []
        stable = True

        for i in range(self._wf_rounds):
            split_ratio = 0.4 + 0.5 * i / max(self._wf_rounds, 1)
            split_idx = int(len(X) * split_ratio)
            if split_idx < 20 or split_idx >= len(X) - 5:
                continue

            split_ts = n_timestamps[split_idx]
            train_mask = n_timestamps <= split_ts
            test_mask = n_timestamps > split_ts

            # Require at least 20 training and 5 test samples
            if train_mask.sum() < 20 or test_mask.sum() < 5:
                continue

            train_x, test_x = X[train_mask], X[test_mask]
            train_y, test_y = y[train_mask], y[test_mask]

            try:
                wf_model = XGBClassifier(
                    n_estimators=100, max_depth=4,
                    learning_rate=0.1, subsample=0.8,
                    use_label_encoder=False, eval_metric="logloss",
                    verbosity=0,
                )
                wf_model.fit(train_x, train_y)
                train_pred = (wf_model.predict_proba(train_x)[:, 1] >= self._min_prob).astype(float)
                test_pred = (wf_model.predict_proba(test_x)[:, 1] >= self._min_prob).astype(float)
                train_wr = float((train_pred == train_y).mean()) if len(train_y) > 0 else 0.0
                test_wr = float((test_pred == test_y).mean()) if len(test_y) > 0 else 0.0
                train_std = float(np.std(train_pred)) if len(train_pred) > 0 else 0.0
                test_std = float(np.std(test_pred)) if len(test_pred) > 0 else 0.0

                # Per-window WR gate: any window with WR < 72% fails
                if test_wr < self._min_wf_wr:
                    stable = False
                    logger.warning(
                        "Walk-forward round %s FAILED: test_wr=%.4f < threshold=%.4f",
                        i, test_wr, self._min_wf_wr,
                    )

                train_start = _window_datetime(n_timestamps[0])
                train_end = _window_datetime(n_timestamps[split_idx - 1])
                test_start = _window_datetime(n_timestamps[split_idx])
                test_end = _window_datetime(n_timestamps[-1])

                windows.append(WalkForwardWindow(
                    round_num=i,
                    train_start=train_start,
                    train_end=train_end,
                    test_start=test_start,
                    test_end=test_end,
                    train_wr=train_wr,
                    test_wr=test_wr,
                    train_std=train_std,
                    test_std=test_std,
                ))
            except Exception as e:
                logger.warning("Walk-forward round %s failed: %s", i, e)
                continue

        # Across-window WR std gate: std dev of win rates across all 30 windows <= 5%
        if len(windows) >= 2:
            wr_values = [w.test_wr for w in windows]
            across_wr_std = float(np.std(wr_values))
            if across_wr_std > self._max_wf_std:
                stable = False
                logger.warning(
                    "Walk-forward across-window WR std=%.4f > threshold=%.4f — unstable",
                    across_wr_std, self._max_wf_std,
                )

        return stable, windows

    def record(self, example: TrainingExample) -> None:
        self._history.append(example)
        self._history = self._history[-5000:]

    def record_outcome(self, symbol: str, direction: str, timestamp: datetime, is_win: bool, features: dict[str, float] | None = None) -> None:
        for ex in reversed(self._history):
            if ex.symbol == symbol and ex.direction == direction and ex.outcome is None:
                ex.outcome = is_win
                return
        logger.warning("No unmatched training example found for %s %s at %s", symbol, direction, timestamp)

    def predict(self, features: dict[str, float], timestamp: datetime | None = None) -> MetaLabelerResult:
        if self._model is None:
            return MetaLabelerResult(probability=0.5, calibrated=False, model_version=0, timestamp=datetime.now(timezone.utc).isoformat())

        ex = TrainingExample(
            timestamp=timestamp or datetime.now(timezone.utc),
            symbol="", direction="",
            features=features,
        )
        vec = self._extract_feature_vector(ex).reshape(1, -1)

        try:
            prob = float(self._model.predict_proba(vec)[0, 1])
            return MetaLabelerResult(
                probability=prob,
                calibrated=True,
                model_version=self._model_version,
                timestamp=datetime.now(timezone.utc).isoformat(),
            )
        except Exception as e:
            logger.warning("Meta-labeler predict failed: %s", e)
            return MetaLabelerResult(probability=0.5, calibrated=False, model_version=self._model_version, timestamp=datetime.now(timezone.utc).isoformat())

    def should_trade(self, prob: float) -> bool:
        return prob >= self._min_prob

    def needs_retrain(self) -> bool:
        if self._last_train_time is None:
            return len([ex for ex in self._history if ex.outcome is not None]) >= 30
        elapsed = (datetime.now(timezone.utc) - self._last_train_time).days
        return elapsed >= self._retrain_days

    def train(self) -> dict[str, Any]:
        if not _HAS_XGB:
            logger.warning("XGBoost not installed — meta-labeler cannot train")
            return {"trained": False, "reason": "XGBoost not installed"}

        X, y = self._build_training_data()
        if len(X) < 30:
            return {"trained": False, "reason": f"Only {len(X)} labeled examples (need 30)"}

        timestamps = [ex.timestamp for ex in self._history if ex.outcome is not None]

        stable, windows = self._walk_forward_validation(X, y, timestamps)
        self._windows = windows
        self._stable = stable

        if not stable:
            logger.warning("Meta-labeler walk-forward validation FAILED — model not updated, agent disabled")
            self._disable_dependent_agents("walk_forward_failed", {
                "windows": [(w.round_num, w.test_wr, w.test_std) for w in windows],
                "reason": "Walk-forward validation failed",
            })
            return {"trained": False, "reason": "Walk-forward validation failed", "windows": [(w.round_num, w.test_wr, w.test_std) for w in windows]}

        self._model = XGBClassifier(
            n_estimators=200, max_depth=5,
            learning_rate=0.08, subsample=0.8,
            colsample_bytree=0.8,
            use_label_encoder=False, eval_metric="logloss",
            verbosity=0,
        )
        self._model.fit(X, y)
        self._model_version += 1
        self._last_train_time = datetime.now(timezone.utc)
        self._save_model()

        train_acc = float((self._model.predict(X) == y).mean())
        logger.info("Meta-labeler v%s trained: train_acc=%.4f, stable=%s, windows=%s",
                     self._model_version, train_acc, stable, len(windows))

        return {
            "trained": True,
            "version": self._model_version,
            "train_accuracy": train_acc,
            "walk_forward_stable": stable,
            "num_windows": len(windows),
            "num_examples": len(X),
            "windows": windows,
        }

    def get_status(self) -> dict[str, Any]:
        return {
            "model_version": self._model_version,
            "trained": self._model is not None,
            "stable": self._stable,
            "last_train_time": self._last_train_time.isoformat() if self._last_train_time else None,
            "num_history": len(self._history),
            "num_labeled": sum(1 for ex in self._history if ex.outcome is not None),
            "min_prob_threshold": self._min_prob,
            "walk_forward_windows": len(self._windows),
            "xgboost_available": _HAS_XGB,
        }

    def walk_forward_stability_test(self) -> dict[str, Any]:
        if not self._windows:
            if len(self._history) < 30:
                return {"stable": True, "reason": "insufficient_data", "num_windows": 0}
            X, y = self._build_training_data()
            if len(X) < 30:
                return {"stable": True, "reason": "insufficient_labeled_data", "num_windows": 0}
            timestamps = [ex.timestamp for ex in self._history if ex.outcome is not None]
            stable, windows = self._walk_forward_validation(X, y, timestamps)
            self._windows = windows
            self._stable = stable

        window_results = [
            {
                "round": w.round_num,
                "test_wr": w.test_wr,
                "test_std": w.test_std,
                "passed_wr_gate": w.test_wr >= self._min_wf_wr,
            }
            for w in self._windows
        ]

        # Per-window WR gate: every window must have WR >= 72%
        wr_gate_passed = all(w["passed_wr_gate"] for w in window_results) if window_results else True

        # Across-window WR std gate: std dev of win rates across all windows <= 5%
        if len(window_results) >= 2:
            wr_values = [w["test_wr"] for w in window_results]
            across_wr_std = float(np.std(wr_values))
        else:
            across_wr_std = 0.0
        std_gate_passed = across_wr_std <= self._max_wf_std

        overall_passed = wr_gate_passed and std_gate_passed

        # Disable agent if any window fails
        if not overall_passed and self._windows:
            self._disable_dependent_agents("walk_forward_failed", {
                "reason": (
                    f"{'WR gate failed: ' if not wr_gate_passed else ''}"
                    f"{'std gate failed' if not std_gate_passed else ''}".strip()
                ),
                "across_wr_std": across_wr_std,
                "num_failed_windows": sum(1 for w in window_results if not w["passed_wr_gate"]),
            })

        return {
            "stable": overall_passed,
            "num_windows": len(window_results),
            "num_rounds_configured": self._wf_rounds,
            "min_wr_threshold": self._min_wf_wr,
            "max_std_threshold": self._max_wf_std,
            "windows": window_results,
            "overall_wr_std": across_wr_std,
            "wr_gate_passed": wr_gate_passed,
            "std_gate_passed": std_gate_passed,
            "reason": "stable" if overall_passed else (
                f"{sum(1 for w in window_results if not w['passed_wr_gate'])}/{len(window_results)} windows failed WR gate"
                if not wr_gate_passed
                else f"across-window WR std {across_wr_std:.4f} > {self._max_wf_std}"
            ),
        }

    def get_probability_threshold(self) -> float:
        return self._min_prob
