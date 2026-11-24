"""Regression test: loading a checkpoint must use its saved architecture.

A fresh ``ModelTrainer`` starts from ``ModelConfig`` defaults
(input_features=50, prediction_horizons=[1, 4, 24]). Previously
``load_latest_model`` built the network from those defaults, so any checkpoint
trained on a different feature count or horizon set failed with a
``state_dict`` size/missing-key error after a restart. The loader now reads the
architecture stored in ``metadata.json``.
"""

import json

import pytest

torch = pytest.importorskip("torch")

from ml_trainer import ModelConfig, ModelTrainer


def _saved_config():
    return {
        'model_type': 'lstm',
        'input_features': 3,
        'sequence_length': 5,
        'hidden_dim': 8,
        'num_layers': 1,
        'dropout': 0.0,
        'output_dim': 1,
        'bidirectional': False,
        'attention_dim': 8,
        'num_heads': 2,
        'prediction_horizons': [2],
    }


def test_load_latest_model_uses_saved_architecture(tmp_path):
    saved = _saved_config()
    train_cfg = ModelConfig(**saved)
    trainer = ModelTrainer(train_cfg, model_dir=str(tmp_path))

    version_dir = tmp_path / 'version_1'
    (version_dir / 'models').mkdir(parents=True)
    (version_dir / 'scalers').mkdir()

    model = trainer.create_model()
    torch.save(model.state_dict(), version_dir / 'models' / 'model_0.pth')
    trainer.preprocessor.save_scalers(str(version_dir / 'scalers' / 'preprocessor.pkl'))

    (version_dir / 'metadata.json').write_text(
        json.dumps({'version': 1, 'config': saved, 'performance': {}})
    )
    (tmp_path / 'model_registry.json').write_text(
        json.dumps({'models': [{'version': 1, 'total_models': 1}]})
    )

    # Fresh trainer deliberately has the mismatched defaults.
    fresh = ModelTrainer(ModelConfig(), model_dir=str(tmp_path))
    assert fresh.config.input_features == 50

    predictor, metadata = fresh.load_latest_model()

    assert predictor is not None
    assert metadata['version'] == 1
    assert fresh.config.input_features == 3
    assert fresh.config.prediction_horizons == [2]
