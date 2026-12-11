# Model Training

FinSight AI uses a PyTorch price-prediction model plus a heterogeneous ensemble
and supporting calibration/explainability components. Training is optional:
the platform runs in paper mode without a trained model and falls back to
heuristic signals.

## Components

| Module | Models / role |
|:--|:--|
| `ml_trainer.py` | LSTM, GRU, BiLSTM, attention model; ensembling; calibration |
| `heterogeneous_ensemble.py` | LSTM + XGBoost + TabNet stacked with a Ridge meta-learner |
| `meta_labeler.py` | XGBoost classifier for signal-success probability |
| `conformal_prediction.py` | Distribution-free confidence intervals |
| `shap_explainer.py` | Per-prediction feature attributions |
| `probation_manager.py` | Promotion/rollback of candidate models |
| `adaptive_retraining.py` | Decay detection and retraining triggers |

## Train from the CLI

```bash
# Default LSTM, configured sequence length and horizons
python main.py train --model-type lstm

# Other architectures
python main.py train --model-type gru
python main.py train --model-type bilstm
python main.py train --model-type attention
```

Model artefacts are written to `models/` (git-ignored). Training metadata
includes the model type, feature count, sequence length and metrics so a run can
be reproduced.

## `ModelConfig`

Key defaults:

| Setting | Default |
|:--|:--:|
| Sequence length | 60 |
| Hidden dimension | 128 |
| Layers | 2 |
| Dropout | 0.2 |
| Batch size | 32 |
| Learning rate | 0.001 |
| Epochs | 100 |
| Patience (early stopping) | 10 |
| Validation split | 0.2 |
| Ensemble size | 5 |
| Prediction horizons | `[1, 4, 24]` |
| Confidence interval | 0.95 |

`attention` uses multi-head self-attention; `bilstm` is bidirectional.

## Ensemble training

`HeterogeneousEnsemble.train(X, y)` uses **walk-forward cross-validation**
(`walk_forward_rounds`, default 30) to produce out-of-fold predictions, fits a
Ridge meta-learner on them, and stores per-model weights. Base learners that
are unavailable are skipped rather than failing the whole ensemble.

The ensemble is only useful when its inputs are stationary and leak-free. See
the bias checklist below.

## Preventing leakage

- Split chronologically. Never use `train_test_split(..., shuffle=True)` on
  time series.
- Fit scalers/normalisers on the training fold only, then transform validation
  and test folds.
- Purge/embargo samples that overlap the prediction horizon when using
  walk-forward validation.
- Do not include features computed with future bars (centred windows, future
  returns, revised data).
- Evaluate on data that was never used for early stopping or hyper-parameter
  choice.

The code supports chronological walk-forward, but a custom feature pipeline can
still leak. Review `feature_engineer.py` and your own features.

## Evaluation

Report at minimum:

- Validation loss per epoch and best epoch
- Directional accuracy
- Precision/recall for actionable signals
- Calibration error (predicted probability vs. observed frequency)
- Out-of-sample walk-forward mean and standard deviation

`meta_labeler` requires a minimum success probability (default 0.75) and a
walk-forward win-rate stability check before a signal is accepted. Do not lower
these thresholds merely to increase trade count.

## Hardware and runtime

- CPU-only is supported. A 2-layer LSTM over 60-step windows trains in minutes
  on a modern laptop for small datasets.
- The full ensemble with TabNet is the heaviest configuration; it is the reason
  `torchvision`/`torchtext` were removed and why `main.py` imports the trainer
  lazily (about 10 seconds of startup saved).
- Use `config.json` `batch_size` and `num_epochs` to bound local experiments.

## Reproducibility

- Set a seed in your training script (`torch.manual_seed`, `numpy.random.seed`)
  and record it in the run metadata.
- Pin dependencies via the root `requirements.txt`.
- Keep the training config with the artefact; model version metadata is stored
  alongside the weights.

## Honest limitations

- No model in this repository has a verified, published out-of-sample edge.
- Crypto markets are non-stationary; a model that worked last quarter may not
  work this one.
- Confidence calibration is only as good as the calibration set.
- Reported accuracy, if any, is historical and dataset-specific. It is not a
  profitability claim.
