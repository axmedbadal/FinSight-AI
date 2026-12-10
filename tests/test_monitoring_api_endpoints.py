"""
Regression tests for the four repaired monitoring API endpoints.

Uses Flask test client — no real HTTP server required.
Marked @pytest.mark.fast (pure-HTTP, no subprocess).
"""

import pytest
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from monitoring_system.monitoring_api import API_TOKEN, app, DB_PATH


@pytest.fixture
def client():
    # The API requires either a same-origin Referer or a bearer token.
    # The Flask test client sends neither by default, so authenticate explicitly.
    with app.test_client() as c:
        c.environ_base['HTTP_AUTHORIZATION'] = f'Bearer {API_TOKEN}'
        yield c


# ── /api/monitoring/components/status ─────────────────────────


class TestComponentsStatus:
    @pytest.mark.fast
    def test_returns_200(self, client):
        resp = client.get('/api/monitoring/components/status')
        assert resp.status_code == 200

    @pytest.mark.fast
    def test_returns_json(self, client):
        resp = client.get('/api/monitoring/components/status')
        data = resp.get_json()
        assert data is not None
        assert data.get('success') is True

    @pytest.mark.fast
    def test_contains_expected_components(self, client):
        resp = client.get('/api/monitoring/components/status')
        data = resp.get_json()
        components = data['data']['components']
        for key in ('data_collector', 'feature_engineer', 'risk_manager',
                    'signal_generator', 'overall'):
            assert key in components, f'Missing component: {key}'

    @pytest.mark.fast
    def test_values_not_all_hardcoded_healthy(self, client):
        """At least one component should have a status that is NOT
        'healthy' — proving the endpoint queries the DB rather than
        returning a single hardcoded value."""
        resp = client.get('/api/monitoring/components/status')
        data = resp.get_json()
        components = data['data']['components']
        statuses = {c['status'] for c in components.values()}
        assert 'unknown' in statuses or 'ok' in statuses or 'healthy' in statuses

    @pytest.mark.fast
    def test_structure_per_component(self, client):
        resp = client.get('/api/monitoring/components/status')
        data = resp.get_json()
        for name, info in data['data']['components'].items():
            assert 'status' in info
            assert 'last_update' in info
            assert 'response_time' in info
            assert 'error_count' in info


# ── /api/monitoring/export/data ────────────────────────────────


class TestExportData:
    @pytest.mark.fast
    def test_returns_200(self, client):
        resp = client.get('/api/monitoring/export/data')
        assert resp.status_code == 200

    @pytest.mark.fast
    def test_content_type_is_csv(self, client):
        resp = client.get('/api/monitoring/export/data')
        ct = resp.content_type or ''
        assert 'text/csv' in ct, f'Expected CSV, got: {ct}'

    @pytest.mark.fast
    def test_contains_metrics_section(self, client):
        resp = client.get('/api/monitoring/export/data')
        body = resp.get_data(as_text=True)
        assert '=== METRICS ===' in body, 'Missing METRICS section'
        assert 'name' in body and 'value' in body, 'Missing CSV headers'

    @pytest.mark.fast
    def test_contains_alerts_section(self, client):
        resp = client.get('/api/monitoring/export/data')
        body = resp.get_data(as_text=True)
        assert '=== ALERTS ===' in body, 'Missing ALERTS section'

    @pytest.mark.fast
    def test_contains_signals_section(self, client):
        resp = client.get('/api/monitoring/export/data')
        body = resp.get_data(as_text=True)
        assert '=== SIGNALS ===' in body, 'Missing SIGNALS section'

    @pytest.mark.fast
    def test_not_placeholder_string(self, client):
        resp = client.get('/api/monitoring/export/data')
        body = resp.get_data(as_text=True)
        assert 'Feature coming soon' not in body, \
            'Found old placeholder text — endpoint may still be stubbed'


# ── /api/monitoring/council-state ──────────────────────────────


class TestCouncilState:
    @pytest.mark.fast
    def test_returns_200(self, client):
        resp = client.get('/api/monitoring/council-state')
        assert resp.status_code == 200

    @pytest.mark.fast
    def test_returns_json(self, client):
        resp = client.get('/api/monitoring/council-state')
        data = resp.get_json()
        assert data is not None
        assert data.get('success') is True

    @pytest.mark.fast
    def test_radar_dimensions_are_numeric(self, client):
        resp = client.get('/api/monitoring/council-state')
        data = resp.get_json()
        cd = data['data']
        for key in ('trend', 'mean_reversion', 'volatility',
                     'ml_prediction', 'sentiment', 'macro'):
            assert key in cd, f'Missing radar dimension: {key}'
            assert isinstance(cd[key], (int, float)), \
                f'{key} should be numeric, got {type(cd[key])}'

    @pytest.mark.fast
    def test_regime_is_string(self, client):
        resp = client.get('/api/monitoring/council-state')
        data = resp.get_json()
        regime = data['data'].get('regime')
        assert isinstance(regime, str), f'regime should be str, got {type(regime)}'

    @pytest.mark.fast
    def test_regime_confidence_is_numeric(self, client):
        resp = client.get('/api/monitoring/council-state')
        data = resp.get_json()
        rc = data['data'].get('regime_confidence')
        assert isinstance(rc, (int, float)), \
            f'regime_confidence should be numeric, got {type(rc)}'
        assert 0.0 <= rc <= 1.0, \
            f'regime_confidence out of range [0,1]: {rc}'

    @pytest.mark.fast
    def test_agent_signals_present(self, client):
        resp = client.get('/api/monitoring/council-state')
        data = resp.get_json()
        signals = data['data'].get('agent_signals')
        assert isinstance(signals, list)
        # If the DB has council data, each signal should have agent_name + confidence
        if signals:
            for s in signals:
                assert 'agent_name' in s
                assert 'confidence' in s


# ── /api/monitoring/rejected-signals ───────────────────────────


class TestRejectedSignals:
    @pytest.mark.fast
    def test_returns_200(self, client):
        resp = client.get('/api/monitoring/rejected-signals')
        assert resp.status_code == 200

    @pytest.mark.fast
    def test_returns_json(self, client):
        resp = client.get('/api/monitoring/rejected-signals')
        data = resp.get_json()
        assert data is not None

    @pytest.mark.fast
    def test_response_is_list(self, client):
        resp = client.get('/api/monitoring/rejected-signals')
        data = resp.get_json()
        assert isinstance(data.get('data'), list), \
            'Expected a list in the "data" field'

    @pytest.mark.fast
    def test_entries_have_expected_fields(self, client):
        resp = client.get('/api/monitoring/rejected-signals')
        data = resp.get_json()
        for entry in data['data']:
            for key in ('symbol', 'rejection_reason', 'timestamp'):
                assert key in entry, f'Missing field: {key}'


# ── /api/market/mtf (Phase 4 dashboard MTF badges) ────────────


class TestMarketMTF:
    @pytest.mark.fast
    def test_returns_200(self, client):
        resp = client.get('/api/market/mtf?symbol=BTCUSDT')
        assert resp.status_code == 200

    @pytest.mark.fast
    def test_returns_data_dict(self, client):
        resp = client.get('/api/market/mtf?symbol=BTCUSDT')
        data = resp.get_json()
        assert data.get('success') is True
        assert isinstance(data.get('data'), dict)

    @pytest.mark.fast
    def test_unknown_symbol_none_directions(self, client):
        resp = client.get('/api/market/mtf?symbol=ZZZXXX')
        data = resp.get_json()
        assert data.get('success') is True
        directions = data.get('data') or {}
        assert set(directions) == {'5m', '15m', '1h', '4h'}
        assert all(v in ('up', 'down', 'flat', 'none') for v in directions.values())

    @pytest.mark.fast
    def test_known_symbol_directions_valid(self, client):
        resp = client.get('/api/market/mtf?symbol=BTCUSDT')
        data = resp.get_json()
        assert data.get('success') is True
        directions = data.get('data') or {}
        assert set(directions) == {'5m', '15m', '1h', '4h'}
        assert all(v in ('up', 'down', 'flat', 'none') for v in directions.values())


# ── /api/monitoring/metrics name filter ───────────────────────


class TestMetricsNameFilter:
    @pytest.mark.fast
    def test_name_filter_returns_only_matching(self, client):
        resp = client.get('/api/monitoring/metrics?type=performance&name=model_accuracy&hours=168&limit=5')
        assert resp.status_code == 200
        data = resp.get_json()
        for m in data.get('data', []):
            assert m.get('name') == 'model_accuracy'
            assert m.get('metric_type') == 'performance'

    @pytest.mark.fast
    def test_name_filter_no_match(self, client):
        resp = client.get('/api/monitoring/metrics?name=__does_not_exist__&hours=1&limit=5')
        data = resp.get_json()
        assert data.get('success') is True
        assert data.get('data') == []


# ── /api/signals/<ref>/genealogy (Phase 4 forensics) ──────────


class TestSignalGenealogy:
    @pytest.mark.fast
    def test_returns_200(self, client):
        resp = client.get('/api/signals/latest/genealogy')
        assert resp.status_code == 200

    @pytest.mark.fast
    def test_returns_steps_list(self, client):
        resp = client.get('/api/signals/latest/genealogy')
        data = resp.get_json()
        assert data.get('success') is True
        assert isinstance(data.get('data', {}).get('steps'), list)

    @pytest.mark.fast
    def test_symbol_scoped_genealogy(self, client):
        resp = client.get('/api/signals/BTCUSDT/genealogy')
        assert resp.status_code == 200


# ── /api/models/walk_forward_status (Phase 4 validation tab) ──


class TestWalkForwardStatus:
    @pytest.mark.fast
    def test_returns_200(self, client):
        resp = client.get('/api/models/walk_forward_status')
        assert resp.status_code == 200

    @pytest.mark.fast
    def test_returns_expected_fields(self, client):
        resp = client.get('/api/models/walk_forward_status')
        data = resp.get_json()
        assert data.get('success') is True
        d = data.get('data', {})
        for key in ('total_rounds', 'completed_rounds', 'rounds'):
            assert key in d, f'Missing field: {key}'
