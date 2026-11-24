"""Regression tests for SignalGenerator config merging and the confidence gate.

SystemConfig/config.json expose the execution gate as a top-level
``min_confidence`` while SignalGenerator keeps its risk filters nested. A
shallow merge previously left the built-in ``risk_filters.min_confidence``
(0.2) in place, so signals logged a gate of 0.2 even when the operator had
configured 0.5. These tests pin the deep-merge / normalization behavior.
"""

import pytest


@pytest.fixture
def generator_cls():
    from signal_generator import SignalGenerator
    return SignalGenerator


def _build(generator_cls, config):
    # Avoid the heavy component/DB initialization: _build_config only needs
    # the default config and merge helpers.
    gen = generator_cls.__new__(generator_cls)
    return gen._build_config(config)


def test_top_level_min_confidence_maps_into_risk_filters(generator_cls):
    cfg = _build(generator_cls, {'min_confidence': 0.5})
    assert cfg['risk_filters']['min_confidence'] == pytest.approx(0.5)


def test_explicit_risk_filter_min_confidence_wins(generator_cls):
    cfg = _build(
        generator_cls,
        {'min_confidence': 0.5, 'risk_filters': {'min_confidence': 0.35}},
    )
    assert cfg['risk_filters']['min_confidence'] == pytest.approx(0.35)


def test_nested_blocks_are_deep_merged(generator_cls):
    cfg = _build(
        generator_cls,
        {'risk_filters': {'min_confidence': 0.4}},
    )
    # Untouched nested defaults must survive the merge.
    assert cfg['risk_filters']['min_confidence'] == pytest.approx(0.4)
    assert cfg['risk_filters']['max_volatility'] == pytest.approx(0.25)
    assert cfg['signal_weights']['technical'] == pytest.approx(0.4)


def test_default_gate_unchanged_without_config(generator_cls):
    cfg = _build(generator_cls, None)
    assert cfg['risk_filters']['min_confidence'] == pytest.approx(0.2)


def test_validate_signal_rejects_below_configured_gate(generator_cls):
    import pandas as pd

    gen = generator_cls.__new__(generator_cls)
    gen.config = gen._build_config({'min_confidence': 0.5})
    gen.logger = _NullLogger()

    features = pd.DataFrame(
        {
            'close': [100.0] * 20,
            'volume': [1000.0] * 20,
        }
    )

    class _Signal:
        confidence = 0.4

    ok, reason = gen._validate_signal(_Signal(), features)
    assert not ok
    assert '0.5' in reason


class _NullLogger:
    def error(self, *_args, **_kwargs):
        pass
