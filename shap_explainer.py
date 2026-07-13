"""
SHAP Explainability — per-prediction feature attributions for ML signals.

Implements v5.1 Section 8 requirement: SHAP explainability for every ML signal
via /api/signals/{id}/explain endpoint.

Provides:
- TreeExplainer for XGBoost and TabNet (exact, fast)
- GradientExplainer / DeepExplainer for LSTM
- Aggregated SHAP values across the heterogeneous ensemble
- JSON-serializable output for the API endpoint

Usage:
    explainer = ShapExplainer()
    explainer.fit(X_background, feature_names=feature_names)
    shap_values = explainer.explain(model, X_instance)
    # Returns {feature_name: shap_value} dict
"""

import logging
import numpy as np
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger(__name__)

try:
    import shap
    _HAS_SHAP = True
except ImportError:
    shap = None
    _HAS_SHAP = False

try:
    import torch
    _HAS_TORCH = True
except ImportError:
    torch = None
    _HAS_TORCH = False


class ShapExplainer:
    """SHAP explainer for heterogeneous ensemble models.

    Selects the appropriate SHAP explainer based on model type:
    - Tree-based models (XGBoost, TabNet) → TreeExplainer
    - Deep models (LSTM) → GradientExplainer or DeepExplainer
    - Sklearn models → LinearExplainer or KernelExplainer

    When SHAP is not installed, falls back to a simple feature-ablation
    approximation so the system still produces explainability output.
    """

    def __init__(self, n_background_samples: int = 50):
        self._n_background = n_background_samples
        self._background: Optional[np.ndarray] = None
        self._feature_names: List[str] = []
        self._fitted: bool = False

    def fit(self, X_background: np.ndarray, feature_names: Optional[List[str]] = None) -> "ShapExplainer":
        """Fit the explainer with a background dataset.

        The background data is used as the reference distribution for SHAP.
        A subsample of the training data is sufficient.
        """
        X = np.asarray(X_background, dtype=np.float64)
        if X.ndim == 3:
            X = X.reshape(-1, X.shape[-1])

        n = len(X)
        if n > self._n_background:
            indices = np.random.RandomState(42).choice(n, self._n_background, replace=False)
            self._background = X[indices]
        else:
            self._background = X

        if feature_names:
            self._feature_names = list(feature_names)
        else:
            self._feature_names = [f"feature_{i}" for i in range(X.shape[-1])]

        self._fitted = True
        logger.info("ShapExplainer fitted with %d background samples, %d features",
                     len(self._background), len(self._feature_names))
        return self

    def explain(self, model: Any, X_instance: np.ndarray,
                model_type: str = "auto") -> Dict[str, float]:
        """Explain a single prediction with SHAP values.

        Args:
            model: The trained model (XGBoost, TabNet, LSTM, etc.)
            X_instance: Single instance to explain (1D or 2D array)
            model_type: "tree", "deep", "linear", or "auto" (detect from model)

        Returns:
            Dict mapping feature_name → SHAP value
        """
        if not self._fitted:
            return {name: 0.0 for name in self._feature_names}

        X = np.asarray(X_instance, dtype=np.float64)
        if X.ndim == 1:
            X = X.reshape(1, -1)

        if _HAS_SHAP:
            try:
                return self._explain_with_shap(model, X, model_type)
            except Exception as e:
                logger.warning("SHAP explanation failed (%s), falling back to ablation", e)
                return self._explain_by_ablation(model, X)
        else:
            return self._explain_by_ablation(model, X)

    def _explain_with_shap(self, model: Any, X: np.ndarray,
                           model_type: str) -> Dict[str, float]:
        """Use the SHAP library to compute feature attributions."""
        detected_type = model_type
        if detected_type == "auto":
            detected_type = self._detect_model_type(model)

        if detected_type == "tree":
            explainer = shap.TreeExplainer(model)
            shap_values = explainer.shap_values(X)
            if isinstance(shap_values, list):
                shap_values = shap_values[0]
            values = np.array(shap_values).flatten()
        elif detected_type == "deep":
            if not _HAS_TORCH:
                return self._explain_by_ablation(model, X)
            bg = torch.FloatTensor(self._background)
            x = torch.FloatTensor(X)
            try:
                explainer = shap.GradientExplainer(model, bg)
                shap_values = explainer.shap_values(x)
                if isinstance(shap_values, list):
                    shap_values = shap_values[0]
                values = np.array(shap_values).flatten()
            except Exception:
                explainer = shap.DeepExplainer(model, bg)
                shap_values = explainer.shap_values(x)
                if isinstance(shap_values, list):
                    shap_values = shap_values[0]
                values = np.array(shap_values).flatten()
        elif detected_type == "linear":
            explainer = shap.LinearExplainer(model, self._background)
            shap_values = explainer.shap_values(X)
            values = np.array(shap_values).flatten()
        else:
            explainer = shap.KernelExplainer(
                lambda x: np.array(model.predict(x)).flatten(),
                self._background,
            )
            shap_values = explainer.shap_values(X, nsamples=100)
            if isinstance(shap_values, list):
                shap_values = shap_values[0]
            values = np.array(shap_values).flatten()

        n_features = min(len(values), len(self._feature_names))
        return {
            self._feature_names[i]: float(values[i])
            for i in range(n_features)
        }

    def _explain_by_ablation(self, model: Any, X: np.ndarray) -> Dict[str, float]:
        """Fallback: feature ablation (leave-one-out) when SHAP is not available.

        This is a simple approximation: for each feature, set it to the
        background mean and measure the change in prediction.
        """
        if self._background is None:
            return {name: 0.0 for name in self._feature_names}

        try:
            base_pred = float(np.array(model.predict(X)).flatten()[0])
        except Exception:
            return {name: 0.0 for name in self._feature_names}

        bg_mean = self._background.mean(axis=0)
        n_features = min(X.shape[-1], len(self._feature_names))
        shap_values: Dict[str, float] = {}

        for i in range(n_features):
            X_perturbed = X.copy()
            X_perturbed[0, i] = bg_mean[i]
            try:
                perturbed_pred = float(np.array(model.predict(X_perturbed)).flatten()[0])
                shap_values[self._feature_names[i]] = float(base_pred - perturbed_pred)
            except Exception:
                shap_values[self._feature_names[i]] = 0.0

        return shap_values

    def _detect_model_type(self, model: Any) -> str:
        """Auto-detect the model type for SHAP explainer selection."""
        model_class_name = type(model).__name__.lower()
        module_name = type(model).__module__.lower()

        if "xgboost" in module_name or "xgb" in model_class_name:
            return "tree"
        if "tabnet" in model_class_name or "tabnet" in module_name:
            return "tree"
        if "lstm" in model_class_name or "torch" in module_name or "nn" in module_name:
            return "deep"
        if "ridge" in model_class_name or "linear" in model_class_name:
            return "linear"
        if "sklearn" in module_name:
            return "linear"

        return "kernel"

    def explain_ensemble(self, base_learner_shap: Dict[str, Dict[str, float]],
                         meta_weights: Dict[str, float]) -> Dict[str, float]:
        """Aggregate SHAP values across base learners using meta-learner weights.

        Args:
            base_learner_shap: {learner_name: {feature_name: shap_value}}
            meta_weights: {learner_name: weight}

        Returns:
            {feature_name: aggregated_shap_value}
        """
        all_features = set()
        for shap_dict in base_learner_shap.values():
            all_features.update(shap_dict.keys())

        total_weight = sum(abs(w) for w in meta_weights.values()) or 1.0
        aggregated: Dict[str, float] = {}

        for feature in all_features:
            weighted_sum = 0.0
            for learner_name, shap_dict in base_learner_shap.items():
                weight = meta_weights.get(learner_name, 0.0)
                weighted_sum += weight * shap_dict.get(feature, 0.0)
            aggregated[feature] = float(weighted_sum / total_weight)

        return aggregated

    def get_status(self) -> Dict[str, any]:
        return {
            "fitted": self._fitted,
            "shap_available": _HAS_SHAP,
            "n_background": len(self._background) if self._background is not None else 0,
            "n_features": len(self._feature_names),
            "feature_names": self._feature_names[:10],  # first 10 for brevity
        }


def format_shap_for_api(shap_values: Dict[str, float],
                        top_n: int = 10) -> Dict[str, any]:
    """Format SHAP values for the /api/signals/{id}/explain endpoint.

    Returns a JSON-serializable dict with:
    - top_positive: top N features pushing the prediction up
    - top_negative: top N features pushing the prediction down
    - all_values: full feature → SHAP value mapping
    - summary: human-readable explanation string
    """
    sorted_items = sorted(shap_values.items(), key=lambda x: abs(x[1]), reverse=True)
    positive = [(f, v) for f, v in sorted_items if v > 0][:top_n]
    negative = [(f, v) for f, v in sorted_items if v < 0][:top_n]

    top_feature = sorted_items[0][0] if sorted_items else "none"
    top_direction = "positive" if sorted_items and sorted_items[0][1] > 0 else "negative"

    return {
        "top_positive": [{"feature": f, "shap_value": round(v, 6)} for f, v in positive],
        "top_negative": [{"feature": f, "shap_value": round(v, 6)} for f, v in negative],
        "all_values": {f: round(v, 6) for f, v in shap_values.items()},
        "summary": f"Primary driver: {top_feature} ({top_direction} contribution)",
        "n_features": len(shap_values),
    }
