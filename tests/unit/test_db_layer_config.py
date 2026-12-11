"""Database backend selection tests.

Regression for the shipped ``config.json``: it selects
``backend="timescaledb"`` so operators can enable it by setting
``DATABASE_URL`` later. With no URL the manager must fall back to SQLite
instead of constructing an unusable TimescaleDB pool.
"""

from __future__ import annotations

from db_layer import DatabaseConfig, DatabaseManager


def test_empty_database_url_falls_back_to_sqlite(monkeypatch):
    # `_env_setting` also reads the developer's git-ignored .env file, which a
    # CI runner will not have but a local checkout may. Stub it so the test is
    # deterministic and actually exercises config.json + the fallback branch.
    monkeypatch.setattr("db_layer._env_setting", lambda key: "")
    manager = DatabaseManager()
    assert manager.backend_name == "sqlite"


def test_explicit_config_is_authoritative():
    manager = DatabaseManager(DatabaseConfig(backend="sqlite", db_path="data/test.db"))
    assert manager.backend_name == "sqlite"


def test_explicit_timescaledb_with_url(monkeypatch):
    manager = DatabaseManager(
        DatabaseConfig(
            backend="timescaledb",
            database_url="postgresql://user:pass@localhost:5432/finsight",
        )
    )
    # asyncpg is a declared dependency, but keep the test honest if it is absent.
    import importlib.util

    if importlib.util.find_spec("asyncpg") is not None:
        assert manager.backend_name == "timescaledb"
    else:
        assert manager.backend_name == "sqlite"
