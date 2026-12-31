"""Authentication checks for the dashboard API.

Regression tests for the origin-parsing logic: a substring match on
``localhost`` previously allowed ``http://localhost.evil.example`` to skip the
bearer-token requirement.
"""

from __future__ import annotations

import pytest

from monitoring_system.monitoring_api import API_TOKEN, app


@pytest.fixture()
def client():
    with app.test_client() as test_client:
        yield test_client


def test_api_requires_auth_without_credentials(client):
    resp = client.get("/api/monitoring/summary")
    assert resp.status_code == 401


def test_api_rejects_lookalike_origin(client):
    resp = client.get(
        "/api/monitoring/summary",
        headers={"Origin": "http://localhost.evil.example"},
    )
    assert resp.status_code == 401


def test_api_rejects_lookalike_referer(client):
    resp = client.get(
        "/api/monitoring/summary",
        headers={"Referer": "http://127.0.0.1.evil.example/"},
    )
    assert resp.status_code == 401


def test_api_accepts_valid_token(client):
    resp = client.get(
        "/api/monitoring/summary",
        headers={"Authorization": f"Bearer {API_TOKEN}"},
    )
    assert resp.status_code == 200


def test_api_rejects_invalid_token(client):
    resp = client.get(
        "/api/monitoring/summary",
        headers={"Authorization": "Bearer definitely-not-the-token"},
    )
    assert resp.status_code == 401


def test_healthz_is_unauthenticated_and_minimal(client):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok"}


def test_api_allows_same_origin_loopback(client):
    resp = client.get(
        "/api/monitoring/summary",
        headers={"Origin": "http://localhost"},
    )
    assert resp.status_code == 200
