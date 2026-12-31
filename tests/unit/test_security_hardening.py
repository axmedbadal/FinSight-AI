"""v1.2.0 SEC-1 (Socket.IO auth) and SEC-2 (HTTP rate limiting) tests."""

from __future__ import annotations

import pytest

from monitoring_system import monitoring_api
from monitoring_system.rate_limiter import InMemoryRateLimiter


class _FakeClock:
    def __init__(self, start: float = 1000.0):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.mark.unit
class TestInMemoryRateLimiter:
    def test_allows_up_to_limit_then_rejects_with_retry_after(self):
        clock = _FakeClock()
        limiter = InMemoryRateLimiter(max_requests=3, window_seconds=10, clock=clock)

        for _ in range(3):
            assert limiter.check("1.2.3.4")[0] is True

        allowed, retry_after = limiter.check("1.2.3.4")
        assert allowed is False
        assert retry_after == pytest.approx(10.0)

        # Another client is unaffected.
        assert limiter.check("5.6.7.8")[0] is True

    def test_window_slides_after_expiry(self):
        clock = _FakeClock()
        limiter = InMemoryRateLimiter(max_requests=2, window_seconds=10, clock=clock)
        assert limiter.check("ip")[0] is True
        clock.advance(5)
        assert limiter.check("ip")[0] is True
        assert limiter.check("ip")[0] is False
        clock.advance(5.1)  # first hit expired, second still inside window
        assert limiter.check("ip")[0] is True
        assert limiter.check("ip")[0] is False

    def test_reset_clears_buckets(self):
        clock = _FakeClock()
        limiter = InMemoryRateLimiter(max_requests=1, window_seconds=10, clock=clock)
        assert limiter.check("ip")[0] is True
        assert limiter.check("ip")[0] is False
        limiter.reset()
        assert limiter.check("ip")[0] is True


@pytest.mark.unit
class TestHttpRateLimit:
    def test_api_returns_429_when_limit_exceeded(self, monkeypatch):
        monkeypatch.setattr(
            monitoring_api, "rate_limiter",
            InMemoryRateLimiter(max_requests=2, window_seconds=60),
        )
        headers = {"Authorization": f"Bearer {monitoring_api.API_TOKEN}"}
        with monitoring_api.app.test_client() as client:
            assert client.get("/api/monitoring/summary", headers=headers).status_code == 200
            assert client.get("/api/monitoring/summary", headers=headers).status_code == 200
            limited = client.get("/api/monitoring/summary", headers=headers)
        assert limited.status_code == 429
        assert "Retry-After" in limited.headers
        assert "Rate limit" in limited.get_json()["error"]

    def test_rate_limit_applies_before_auth(self, monkeypatch):
        monkeypatch.setattr(
            monitoring_api, "rate_limiter",
            InMemoryRateLimiter(max_requests=1, window_seconds=60),
        )
        with monitoring_api.app.test_client() as client:
            assert client.get("/api/monitoring/summary").status_code == 401
            limited = client.get("/api/monitoring/summary")
        assert limited.status_code == 429


@pytest.mark.unit
class TestSocketIOAuth:
    def test_local_same_origin_tokenless_connect_allowed(self):
        client = monitoring_api.socketio.test_client(
            monitoring_api.app,
            headers={"Origin": "http://localhost"},
        )
        try:
            assert client.is_connected() is True
            received = client.get_received()
            assert any(event["name"] == "connected" for event in received)
        finally:
            client.disconnect()

    def test_local_cross_origin_connect_rejected(self):
        _assert_socket_connect_rejected(
            headers={"Origin": "http://evil.example"},
        )

    def test_network_mode_requires_valid_token(self, monkeypatch):
        monkeypatch.setattr(monitoring_api, "_TOKEN_FROM_ENV", True)

        _assert_socket_connect_rejected(
            headers={"Origin": "http://localhost"},
        )
        _assert_socket_connect_rejected(
            auth={"token": "wrong-token"},
        )

        good = monitoring_api.socketio.test_client(
            monitoring_api.app,
            auth={"token": monitoring_api.API_TOKEN},
        )
        try:
            assert good.is_connected() is True
        finally:
            good.disconnect()

    def test_query_token_authenticates_connection(self):
        client = monitoring_api.socketio.test_client(
            monitoring_api.app,
            query_string=f"token={monitoring_api.API_TOKEN}",
        )
        try:
            assert client.is_connected() is True
        finally:
            client.disconnect()


def _assert_socket_connect_rejected(**client_kwargs) -> None:
    """A rejected Socket.IO handshake must leave the client disconnected.

    Older python-socketio releases raised ``ConnectionRefusedError`` from
    ``test_client()``; newer releases return a disconnected test client.
    Both outcomes represent a rejected connection.
    """
    try:
        client = monitoring_api.socketio.test_client(
            monitoring_api.app, **client_kwargs
        )
    except ConnectionRefusedError:
        return
    assert client.is_connected() is False
    with pytest.raises(RuntimeError, match="not connected"):
        client.get_received()


def _local_socket_client():
    return monitoring_api.socketio.test_client(
        monitoring_api.app,
        headers={"Origin": "http://localhost"},
    )


def _event_names(client):
    return [event["name"] for event in client.get_received()]


@pytest.mark.unit
class TestSocketIOBroadcast:
    """UI-2: real-time broadcast payloads, not just connection auth."""

    def test_metric_broadcast_reaches_all_connected_clients(self):
        from datetime import datetime

        from monitoring_system.monitoring_manager import MonitoringMetric

        first, second = _local_socket_client(), _local_socket_client()
        try:
            assert first.is_connected() and second.is_connected()
            first.get_received()
            second.get_received()

            push = monitoring_api._make_metric_push_callback()
            push(
                MonitoringMetric(
                    name="cpu_usage",
                    value=42.5,
                    timestamp=datetime(2026, 1, 1, 12, 0, 0),
                    metric_type="system",
                    severity="normal",
                )
            )

            for client in (first, second):
                events = [e for e in client.get_received() if e["name"] == "metric"]
                assert len(events) == 1
                payload = events[0]["args"][0]
                assert payload["type"] == "metric"
                assert payload["data"]["name"] == "cpu_usage"
                assert payload["data"]["value"] == 42.5
                assert payload["data"]["metric_type"] == "system"
                assert payload["data"]["timestamp"].startswith("2026-01-01T12:00:00")
        finally:
            first.disconnect()
            second.disconnect()

    def test_market_data_metric_is_throttled_per_symbol(self):
        from datetime import datetime

        from monitoring_system.monitoring_manager import MonitoringMetric

        client = _local_socket_client()
        try:
            client.get_received()
            push = monitoring_api._make_metric_push_callback()
            metric = MonitoringMetric(
                name="BTCUSDT_price",
                value=100.0,
                timestamp=datetime(2026, 1, 1, 12, 0, 0),
                metric_type="market_data",
            )
            push(metric)
            push(metric)  # same second/name -> throttled
            events = [e for e in client.get_received() if e["name"] == "metric"]
            assert len(events) == 1
            assert events[0]["args"][0]["data"]["name"] == "BTCUSDT_price"
        finally:
            client.disconnect()

    def test_alert_broadcast_payload(self):
        from datetime import datetime

        from monitoring_system.monitoring_manager import Alert

        client = _local_socket_client()
        try:
            client.get_received()
            push = monitoring_api._make_alert_push_callback()
            push(
                Alert(
                    id="alert-1",
                    title="High CPU",
                    description="CPU above threshold",
                    severity="warning",
                    category="system",
                    timestamp=datetime(2026, 1, 1, 12, 0, 0),
                )
            )
            events = [e for e in client.get_received() if e["name"] == "alert"]
            assert len(events) == 1
            payload = events[0]["args"][0]
            assert payload["id"] == "alert-1"
            assert payload["title"] == "High CPU"
            assert payload["severity"] == "warning"
            assert payload["timestamp"].startswith("2026-01-01T12:00:00")
        finally:
            client.disconnect()

    def test_request_data_rejects_unauthenticated_sid(self):
        client = _local_socket_client()
        try:
            client.get_received()
            # Simulate a sid that is no longer in the authenticated set.
            with monitoring_api._WS_AUTH_LOCK:
                monitoring_api._AUTHENTICATED_SOCKET_SIDS.clear()
            client.emit("request_data", {"what": "signals"})
            events = [e for e in client.get_received() if e["name"] == "error"]
            assert len(events) == 1
            assert events[0]["args"][0]["error"] == "unauthorized"
        finally:
            client.disconnect()

