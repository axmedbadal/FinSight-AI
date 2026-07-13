"""Tests for Deliverable 4: Meta-Labeler Feature Refactor."""

import os
import sys
import tempfile
from datetime import datetime, timezone

import pytest
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from meta_labeler import MetaLabeler, FEATURE_NAMES, TrainingExample


class TestMetaLabelerFeatures:
    def test_feature_names_count(self):
        """Should have exactly 16 agent-independent features."""
        assert len(FEATURE_NAMES) == 16

    def test_no_technical_overlap(self):
        """Features must NOT contain any technical indicator names used by agents."""
        agent_features = {"rsi_14", "macd_histogram", "bb_width", "close_above_sma20",
                         "close_above_sma50", "technical_score", "sentiment_score", "ml_confidence"}
        overlap = set(FEATURE_NAMES) & agent_features
        assert len(overlap) == 0, f"Circular features found: {overlap}"

    def test_expected_new_features(self):
        """Should include the new agent-independent features."""
        expected = [
            "funding_rate", "open_interest_delta", "cross_exchange_basis",
            "fear_greed_velocity", "macro_sentiment_score", "liquidation_imbalance",
            "whale_net_flow", "volume_anomaly", "volatility_regime", "session_overlap",
            "funding_premium", "social_volume_delta", "options_skew",
            "correlation_to_btc", "time_since_last_major_move", "order_book_imbalance",
        ]
        for feat in expected:
            assert feat in FEATURE_NAMES, f"Missing feature: {feat}"

    def test_feature_vector_length(self):
        """Feature vector should be 16-dimensional."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ml = MetaLabeler(model_dir=tmpdir)
            example = TrainingExample(
                timestamp=datetime.now(timezone.utc),
                symbol="SOLUSDT",
                direction="BUY",
                features={f: 0.0 for f in FEATURE_NAMES},
            )
            vec = ml._extract_feature_vector(example)
            assert vec.shape == (16,)

    def test_feature_vector_with_values(self):
        """Feature vector should correctly map input features."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ml = MetaLabeler(model_dir=tmpdir)
            features = {f: 0.1 for f in FEATURE_NAMES}
            features["funding_rate"] = 0.001
            features["volume_anomaly"] = 2.5
            example = TrainingExample(
                timestamp=datetime(2026, 6, 15, tzinfo=timezone.utc),
                symbol="SOLUSDT",
                direction="BUY",
                features=features,
            )
            vec = ml._extract_feature_vector(example)
            assert vec[0] == pytest.approx(0.001)
            assert vec[7] == pytest.approx(2.5)

    def test_predict_with_new_features(self):
        """Predict should work with 16-feature vector."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ml = MetaLabeler(model_dir=tmpdir)
            features = {f: 0.0 for f in FEATURE_NAMES}
            result = ml.predict(features)
            assert result.probability == 0.5  # No model trained
            assert result.calibrated is False

    def test_train_with_new_features(self):
        """Training should work with new 16-feature examples."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ml = MetaLabeler(model_dir=tmpdir, walk_forward_rounds=3)
            # Add 50 labeled examples
            for i in range(50):
                features = {f: float(np.random.randn()) for f in FEATURE_NAMES}
                day = 1 + (i % 28)
                month = 1 + (i // 28)
                ex = TrainingExample(
                    timestamp=datetime(2026, month, day, tzinfo=timezone.utc),
                    symbol="SOLUSDT",
                    direction="BUY" if i % 2 == 0 else "SELL",
                    features=features,
                    outcome=i % 3 != 0,
                )
                ml.record(ex)
            result = ml.train()
            # May or may not train depending on data, but should not crash
            assert "trained" in result
