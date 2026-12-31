"""B5 deterministic fault-injection metrics tests.

These tests validate the measurable resilience harness. The deterministic
scenarios use simulated transport and a virtual clock; the loopback probe uses
the real websockets library over 127.0.0.1 with simulated exchange payloads.
Neither is production exchange evidence.
"""

from __future__ import annotations

import asyncio
import json

import pytest

from market_data_resilience import (
    LOOPBACK_EVIDENCE_MODE,
    PRODUCTION_EVIDENCE,
    SIMULATED_EVIDENCE_MODE,
    run_all_scenarios,
    run_loopback_ws_recovery_probe,
    run_prolonged_outage_scenario,
)


@pytest.mark.unit
def test_all_mock_scenarios_pass_with_measurable_metrics() -> None:
    report = run_all_scenarios()
    assert report["evidence_mode"] == SIMULATED_EVIDENCE_MODE
    assert report["production_evidence"] is PRODUCTION_EVIDENCE
    assert report["real_network_evidence"] is False
    assert report["summary"]["all_passed"] is True
    assert report["summary"]["scenario_count"] == 5
    # JSON serialisable and explicitly labelled.
    encoded = json.dumps(report)
    assert "simulated_mock_transport" in encoded

    outage = report["scenarios"]["prolonged_ws_outage"]
    assert outage["passed"] is True
    assert outage["outage_duration_configured_s"] == 900.0
    assert outage["max_reconnect_delay_s"] == 60.0
    assert outage["max_observed_backoff_s"] == 60.0
    assert outage["failed_connect_attempts_during_outage"] >= 10
    assert 0.0 <= outage["restore_to_recovery_latency_s"] <= 60.0
    assert outage["outage_to_recovery_s"] >= 900.0
    assert outage["checks"]["no_live_during_outage"] is True

    malformed = report["scenarios"]["malformed_frame_burst"]
    assert malformed["passed"] is True
    assert malformed["malformed_frames_sent"] == 3
    assert malformed["accepted_candles"] == 1
    assert malformed["time_to_degraded_after_first_bad_frame_s"] == 2.0

    stale = report["scenarios"]["stale_and_future_frames"]
    assert stale["passed"] is True
    assert stale["invalid_frames_accepted"] == 0

    rest = report["scenarios"]["rest_fallback_and_rate_limit"]
    assert rest["passed"] is True
    assert rest["rest_fallback_status"] == "DEGRADED"
    assert rest["rest_fallback_latency_ms"] == 150
    assert rest["rest_failure_status"] == "STALE"
    assert rest["rate_limit_requests"] == 3
    assert rest["rate_limit_waits_s"] == [1.0, 2.0]
    assert rest["rate_limit_total_wait_s"] == 3.0
    assert rest["persistent_429_result"] == "exhausted_returns_none"

    gate = report["scenarios"]["signal_gate_fail_closed"]
    assert gate["passed"] is True
    assert gate["signal_gate_passed"] is False
    assert gate["rejected_by"] == "freshness"
    assert gate["order_placed"] is False


@pytest.mark.unit
def test_outage_recovery_metrics_are_deterministic() -> None:
    first = asyncio.run(run_prolonged_outage_scenario())
    second = asyncio.run(run_prolonged_outage_scenario())
    assert first == second
    assert first["sleep_backoff_sequence_s"][:7] == [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 60.0]
    assert all(s <= 60.0 for s in first["sleep_backoff_sequence_s"])


@pytest.mark.unit
@pytest.mark.asyncio
async def test_loopback_ws_recovery_probe_reports_transport_evidence() -> None:
    result = await run_loopback_ws_recovery_probe(timeout_s=5.0)
    assert result["evidence_mode"] == LOOPBACK_EVIDENCE_MODE
    assert result["production_evidence"] is PRODUCTION_EVIDENCE
    assert result["passed"] is True
    assert result["attachment_attempts"] >= 3
    assert result["live_events"] >= 1
    assert result["time_to_first_live_s"] is not None
    assert result["time_to_first_live_s"] < 5.0
    assert result["checks"]["handshake_not_reported_live"] is True
