"""Train the heterogeneous ensemble on real feature data and verify end-to-end."""
import sys
import os
import numpy as np
import pandas as pd
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from heterogeneous_ensemble import HeterogeneousEnsemble

def load_feature_data(symbol="SOLUSDT"):
    """Load the latest feature file for a symbol."""
    feat_dir = Path("data/processed/features")
    if not feat_dir.exists():
        return None
    files = sorted(feat_dir.glob(f"features_{symbol}_*.csv"), reverse=True)
    if not files:
        return None
    df = pd.read_csv(files[0])
    return df

def prepare_training_data(df, sequence_length=10, horizon=1):
    """Convert feature DataFrame into sequences and targets.

    X: (n_samples, sequence_length, n_features)
    y: next-period return (shifted close price pct change)
    """
    feature_cols = [c for c in df.columns if c not in ('timestamp', 'symbol', 'date', 'datetime')]
    # Only keep numeric columns
    feature_cols = [c for c in feature_cols if df[c].dtype in ('float64', 'float32', 'int64', 'int32')]
    # Drop columns that are all NaN
    feature_cols = [c for c in feature_cols if not df[c].isna().all()]

    data = df[feature_cols].fillna(0).values.astype(np.float32)

    # Target: next-period return
    close = df['close'].fillna(method='ffill').values
    y = np.diff(close, prepend=close[0]) / close
    y = y.astype(np.float32)

    # Create sequences
    X = []
    y_seq = []
    for i in range(sequence_length, len(data)):
        X.append(data[i-sequence_length:i])
        y_seq.append(y[i])

    return np.array(X, dtype=np.float32), np.array(y_seq, dtype=np.float32), feature_cols

def main():
    print("=" * 60)
    print("TRAINING HETEROGENEOUS ENSEMBLE ON REAL DATA")
    print("=" * 60)

    # Load data
    df = load_feature_data("SOLUSDT")
    if df is None:
        print("ERROR: No feature data found for SOLUSDT")
        return False

    print(f"Loaded SOLUSDT features: {df.shape[0]} rows, {df.shape[1]} columns")

    # Prepare training data
    X, y, feature_names = prepare_training_data(df)
    print(f"Training data: X={X.shape}, y={y.shape}")
    print(f"Features ({len(feature_names)}): {feature_names[:5]}...")

    # Create and train ensemble
    print("\nCreating heterogeneous ensemble (LSTM + XGBoost + TabNet + Ridge)...")
    ensemble = HeterogeneousEnsemble(
        model_dir="models",
        walk_forward_rounds=10,  # reduced for speed with real data
        confidence_level=0.95,
        lstm_config={"input_dim": X.shape[-1], "hidden_dim": 32, "num_layers": 1, "epochs": 20},
        xgb_config={"n_estimators": 50, "max_depth": 4, "learning_rate": 0.1},
        tabnet_config={"n_d": 8, "n_a": 8, "n_steps": 3, "max_epochs": 20},
    )

    print(f"Base learners available: {list(ensemble._base_learners.keys())}")
    print(f"Expected: LSTM, XGBoost, TabNet")

    print("\nTraining ensemble (this may take a minute)...")
    result = ensemble.train(X, y)

    print(f"\nTraining result:")
    print(f"  trained: {result['trained']}")
    if result['trained']:
        print(f"  version: {result['version']}")
        print(f"  base_learners: {result['base_learners']}")
        print(f"  meta_learner: {result['meta_learner']}")
        print(f"  meta_weights: {result['meta_weights']}")
        print(f"  walk_forward_rounds: {result['walk_forward_rounds']}")
        print(f"  avg_test_mae: {result['avg_test_mae']:.6f}")
        print(f"  avg_test_r2: {result['avg_test_r2']:.6f}")
        print(f"  calibration_size: {result['calibration_size']}")
    else:
        print(f"  reason: {result.get('reason', 'unknown')}")
        return False

    # Save the trained ensemble
    saved_path = ensemble.save()
    print(f"\nSaved ensemble to: {saved_path}")

    # Verify prediction works
    print("\nVerifying prediction on a sample...")
    sample = X[-1:]
    pred = ensemble.predict(sample)
    print(f"  point_prediction: {pred.point_prediction:.6f}")
    print(f"  confidence_interval: ({pred.confidence_interval[0]:.6f}, {pred.confidence_interval[1]:.6f})")
    print(f"  confidence_level: {pred.confidence_level}")
    print(f"  base_learner_predictions: {pred.base_learner_predictions}")
    print(f"  base_learner_intervals: {pred.base_learner_intervals}")
    print(f"  meta_learner_weights: {pred.meta_learner_weights}")
    print(f"  model_version: {pred.model_version}")

    # Verify signal_generator can load and use it
    print("\nVerifying signal_generator integration...")
    from signal_generator import SignalGenerator
    sg = SignalGenerator()

    # Get the last 20 rows of features for a signal generation test
    test_df = df.tail(20).copy()
    ml_score = sg._calculate_ml_score(test_df)
    print(f"  ML score from signal_generator: {ml_score:.6f}")
    print(f"  Score range: [-1, 1] — within range: {-1 <= ml_score <= 1}")

    print("\n" + "=" * 60)
    print("ENSEMBLE TRAINING + END-TO-END VERIFICATION: SUCCESS")
    print("=" * 60)
    return True

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
