"""Database backend selection, URL encoding and readiness regression tests.

Covers B2/B3: fail-closed PostgreSQL selection, sanitized readiness responses,
structured/encoded credentials, malformed URL handling and paper-ledger
fail-closed behaviour when persistence is unavailable.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

import db_layer
from db_layer import (
    DatabaseConfig,
    DatabaseConfigurationError,
    DatabaseManager,
    DatabaseUnavailableError,
    build_database_url,
    check_database_readiness,
    get_sync_connection,
    redact_database_url,
    validate_database_url,
)
from monitoring_system.execution_engine import PaperTradingEngine


@pytest.fixture(autouse=True)
def _reset_db_globals(monkeypatch):
    monkeypatch.setattr(db_layer, "_DB_BACKEND", "sqlite")
    monkeypatch.setattr(db_layer, "_DATABASE_URL", "")
    monkeypatch.setattr(db_layer, "_DB_REQUIRE_DATABASE", False)
    monkeypatch.setattr(db_layer, "_DB_ALLOW_SQLITE_FALLBACK", False)
    monkeypatch.setattr(db_layer, "_DATABASE_CONFIG_ERROR", "")
    monkeypatch.setattr(db_layer, "_pg_fellback", False)
    db_layer._sync_conn_map.clear()
    yield
    for conn in list(db_layer._sync_conn_map.values()):
        try:
            conn.close()
        except Exception:
            pass
    db_layer._sync_conn_map.clear()


def _force_pg(monkeypatch, *, require: bool = True, fallback: bool = False) -> None:
    monkeypatch.setattr(db_layer, "_DB_BACKEND", "timescaledb")
    monkeypatch.setattr(
        db_layer,
        "_DATABASE_URL",
        "postgresql://app:s3cr3t@db.internal:5432/finsight",
    )
    monkeypatch.setattr(db_layer, "_DB_REQUIRE_DATABASE", require)
    monkeypatch.setattr(db_layer, "_DB_ALLOW_SQLITE_FALLBACK", fallback)
    monkeypatch.setattr(db_layer, "_DATABASE_CONFIG_ERROR", "")
    monkeypatch.setattr(db_layer, "_pg_fellback", False)


class _FakePgCursor:
    description = None

    def __init__(self) -> None:
        self.closed = False

    def execute(self, sql, params=None):
        return self

    def fetchone(self):
        return (1,)


class _FakePgConn:
    def __init__(self) -> None:
        self.closed = False

    def cursor(self):
        return _FakePgCursor()

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        self.closed = True


class TestDatabaseUrlEncoding:
    @pytest.mark.parametrize(
        "password",
        [
            "p@ss:word/with#reserved%chars?and=more",
            "pässwörd-密码-🔐",
            "simple",
        ],
    )
    def test_build_database_url_encodes_credentials(self, password: str) -> None:
        url = build_database_url(
            username="app@user/name",
            password=password,
            host="db.example.test",
            database="finsight",
            port=5432,
            sslmode="require",
        )

        parsed = urlsplit(url)
        assert parsed.scheme == "postgresql"
        assert parsed.hostname == "db.example.test"
        assert parsed.port == 5432
        assert unquote(parsed.username or "") == "app@user/name"
        assert unquote(parsed.password or "") == password
        assert parsed.path == "/finsight"
        assert "sslmode=require" in parsed.query
        # Raw reserved chars must not break the userinfo separator.
        if any(ch in password for ch in "@:/#%?=&"):
            assert password not in url
        assert validate_database_url(url) == url

    def test_build_database_url_rejects_invalid_port(self) -> None:
        with pytest.raises(DatabaseConfigurationError):
            build_database_url(
                username="app",
                password="testpass",
                host="db",
                database="finsight",
                port=70000,
            )

    @pytest.mark.parametrize(
        "bad_url",
        [
            "",
            "not-a-url",
            "mysql://user:testpass@localhost:3306/db",
            "postgresql://user:pass@localhost:notaport/db",
            "postgresql://user:pass@/db",
            "postgresql://user:pass@localhost:5432/",
            "postgresql://user:p@ss@localhost:5432/db",
        ],
    )
    def test_malformed_urls_rejected_without_echoing_credentials(
        self, bad_url: str
    ) -> None:
        with pytest.raises(DatabaseConfigurationError) as excinfo:
            validate_database_url(bad_url)
        message = str(excinfo.value)
        assert "pass" not in message
        assert bad_url not in message or not bad_url

    def test_redact_database_url_hides_credentials(self) -> None:
        redacted = redact_database_url(
            "postgresql://app:s3cr3t@db.internal:5432/finsight?sslmode=require"
        )
        assert "s3cr3t" not in redacted
        assert "app" not in redacted
        assert "db.internal" in redacted
        assert redacted.startswith("postgresql://***@")

    def test_structured_env_builds_encoded_timescaledb_url(self, monkeypatch) -> None:
        env = {
            "DB_HOST": "db.internal",
            "DB_PORT": "5433",
            "DB_USER": "app",
            "DB_PASSWORD": "testpass@:/#%ü",
            "DB_NAME": "finsight",
            "DB_BACKEND": "",
            "DATABASE_URL": "",
        }
        monkeypatch.setattr(db_layer, "_env_setting", lambda key: env.get(key, ""))
        url = db_layer._structured_database_url()
        assert url.startswith("postgresql://app:")
        assert "testpass@" not in url
        assert "testpass%40%3A%2F%23%25%C3%BC" in url

        manager = DatabaseManager()
        assert manager.backend_name == "timescaledb"
        assert manager._config.database_url == url

    def test_structured_env_missing_fields_fails_loudly(self, monkeypatch) -> None:
        env = {"DB_HOST": "db.internal", "DB_USER": "app", "DB_PASSWORD": "", "DB_NAME": "finsight"}
        monkeypatch.setattr(db_layer, "_env_setting", lambda key: env.get(key, ""))
        with pytest.raises(DatabaseConfigurationError):
            db_layer._structured_database_url()


class TestExplicitBackendSelection:
    def test_default_local_manager_is_explicit_sqlite(self, monkeypatch) -> None:
        monkeypatch.setattr(db_layer, "_env_setting", lambda key: "")
        manager = DatabaseManager()
        assert manager.backend_name == "sqlite"

    def test_database_url_env_alone_selects_timescaledb(self, monkeypatch) -> None:
        env = {
            "DATABASE_URL": "postgresql://app:s3cr3t@db.internal:5432/finsight",
        }
        monkeypatch.setattr(db_layer, "_HAS_ASYNCPG", True)
        monkeypatch.setattr(db_layer, "_env_setting", lambda key: env.get(key, ""))
        manager = DatabaseManager()
        assert manager.backend_name == "timescaledb"
        assert manager._config.database_url == env["DATABASE_URL"]

    def test_timescaledb_without_url_fails_closed(self) -> None:
        with pytest.raises(DatabaseUnavailableError):
            DatabaseManager(
                DatabaseConfig(
                    backend="timescaledb",
                    database_url="",
                    require_database=True,
                    allow_sqlite_fallback=False,
                )
            )

    def test_explicit_dev_fallback_requires_opt_in(self, monkeypatch) -> None:
        monkeypatch.setattr(db_layer, "_DB_BACKEND", "timescaledb")
        monkeypatch.setattr(db_layer, "_DATABASE_URL", "")
        monkeypatch.setattr(db_layer, "_DB_REQUIRE_DATABASE", False)
        monkeypatch.setattr(db_layer, "_DB_ALLOW_SQLITE_FALLBACK", False)
        with pytest.raises(DatabaseUnavailableError):
            get_sync_connection("unused.db")
        assert db_layer._sync_conn_map == {}

        monkeypatch.setattr(db_layer, "_DB_ALLOW_SQLITE_FALLBACK", True)
        conn = get_sync_connection("dev-fallback.db")
        assert isinstance(conn, sqlite3.Connection)
        assert db_layer.get_backend_name() == "sqlite"

    def test_invalid_backend_name_fails_closed(self, monkeypatch) -> None:
        monkeypatch.setattr(db_layer, "_DB_BACKEND", "mysql")
        with pytest.raises(DatabaseUnavailableError):
            get_sync_connection()


class TestFailClosedPostgresAndRecovery:
    def test_outage_raises_sanitized_error_without_sqlite_fallback(
        self, monkeypatch
    ) -> None:
        _force_pg(monkeypatch)
        calls = []

        def boom(*_a, **_k):
            calls.append(1)
            raise RuntimeError(
                "could not connect postgresql://app:s3cr3t@db.internal:5432/finsight"
            )

        monkeypatch.setattr("psycopg2.connect", boom)

        with pytest.raises(DatabaseUnavailableError) as excinfo:
            get_sync_connection("monitoring.db")

        message = str(excinfo.value)
        assert "s3cr3t" not in message
        assert "db.internal" not in message
        assert "RuntimeError" not in message
        assert calls == [1]
        assert db_layer._pg_fellback is False
        assert db_layer.get_backend_name() == "timescaledb"
        assert db_layer._sync_conn_map == {}

    def test_readiness_reports_unavailable_then_recovers(
        self, monkeypatch
    ) -> None:
        _force_pg(monkeypatch)
        state = {"fail": True}

        def connect(*_a, **_k):
            if state["fail"]:
                raise OSError("connection refused password=s3cr3t")
            return _FakePgConn()

        monkeypatch.setattr("psycopg2.connect", connect)

        down = check_database_readiness()
        assert down["ready"] is False
        assert down["reason"] == "database_unavailable"
        assert down["backend"] == "timescaledb"
        assert "s3cr3t" not in str(down)
        assert "connection refused" not in str(down)

        state["fail"] = False
        up = check_database_readiness()
        assert up["ready"] is True
        assert up["backend"] == "timescaledb"
        assert db_layer._pg_fellback is False

    def test_failed_connection_never_provisions_sqlite_file(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        _force_pg(monkeypatch)
        monkeypatch.setattr(
            "psycopg2.connect",
            lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("down")),
        )
        db_path = tmp_path / "should_not_exist.db"
        with pytest.raises(DatabaseUnavailableError):
            get_sync_connection(str(db_path))
        assert not db_path.exists()

    def test_malformed_required_url_is_sanitized_configuration_error(
        self, monkeypatch
    ) -> None:
        _force_pg(monkeypatch)
        monkeypatch.setattr(
            db_layer, "_DATABASE_URL", "postgresql://user:secret@host:badport/db"
        )
        with pytest.raises(DatabaseConfigurationError) as excinfo:
            get_sync_connection()
        assert "secret" not in str(excinfo.value)
        readiness = check_database_readiness()
        assert readiness["ready"] is False
        assert readiness["reason"] == "database_configuration_invalid"

    def test_explicit_dev_fallback_marks_backend_sqlite(self, monkeypatch) -> None:
        _force_pg(monkeypatch, require=False, fallback=True)
        monkeypatch.setattr(
            "psycopg2.connect",
            lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("down")),
        )
        conn = get_sync_connection("dev.db")
        assert isinstance(conn, sqlite3.Connection)
        assert db_layer._pg_fellback is True
        assert db_layer.get_backend_name() == "sqlite"
        assert check_database_readiness()["ready"] is True

    def test_sqlite_readiness_succeeds(self, tmp_path: Path) -> None:
        assert check_database_readiness()["ready"] is True
        assert check_database_readiness()["backend"] == "sqlite"


class TestPaperTradingFailsClosed:
    def test_execute_signal_fails_closed_when_database_unavailable(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        db_path = str(tmp_path / "paper.db")
        engine = PaperTradingEngine(db_path=db_path, portfolio_value=100_000.0)

        # Now make the required PostgreSQL backend unreachable.
        _force_pg(monkeypatch)
        monkeypatch.setattr(
            "psycopg2.connect",
            lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("outage")),
        )

        # Persistence failure must propagate as a sanitized error so callers
        # report ERROR rather than treating it as a normal risk rejection.
        with pytest.raises(DatabaseUnavailableError):
            engine.execute_signal("BTCUSDT", "BUY", 100.0, quantity=0.01)

        # No order was persisted locally as a silent SQLite fallback.
        raw = sqlite3.connect(db_path)
        try:
            assert raw.execute("SELECT COUNT(*) FROM paper_positions").fetchone()[0] == 0
            assert raw.execute("SELECT COUNT(*) FROM paper_trades").fetchone()[0] == 0
        finally:
            raw.close()


class TestReadinessEndpoints:
    def _client(self):
        from monitoring_system.monitoring_api import app

        return app.test_client()

    def test_healthz_stays_liveness_even_when_database_down(
        self, monkeypatch
    ) -> None:
        import monitoring_system.monitoring_api as api

        monkeypatch.setattr(
            api,
            "_check_database_readiness",
            lambda: {
                "ready": False,
                "backend": "timescaledb",
                "reason": "database_unavailable",
            },
        )
        client = self._client()
        health = client.get("/healthz")
        assert health.status_code == 200
        assert health.get_json() == {"status": "ok"}

        ready = client.get("/readyz")
        assert ready.status_code == 503
        assert ready.get_json() == {
            "status": "not_ready",
            "backend": "timescaledb",
            "reason": "database_unavailable",
        }

    def test_readyz_returns_200_when_database_ready(self, monkeypatch) -> None:
        import monitoring_system.monitoring_api as api

        monkeypatch.setattr(
            api,
            "_check_database_readiness",
            lambda: {"ready": True, "backend": "timescaledb"},
        )
        ready = self._client().get("/readyz")
        assert ready.status_code == 200
        assert ready.get_json() == {"status": "ready", "backend": "timescaledb"}

    def test_readyz_never_leaks_internal_exception_details(self, monkeypatch) -> None:
        import monitoring_system.monitoring_api as api

        def explode():
            raise RuntimeError(
                "postgresql://app:s3cr3t@db.internal:5432/finsight refused"
            )

        monkeypatch.setattr(api, "_check_database_readiness", explode)
        response = self._client().get("/readyz")
        assert response.status_code == 503
        body = response.get_data(as_text=True)
        assert "s3cr3t" not in body
        assert "db.internal" not in body
        assert "refused" not in body
        assert response.get_json() == {
            "status": "not_ready",
            "backend": "unknown",
            "reason": "database_unavailable",
        }
