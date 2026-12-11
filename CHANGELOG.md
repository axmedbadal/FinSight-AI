# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project aims to
follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased] — 2026-12-11

### Security

- Raised runtime security floors: `torch>=2.13.0`, `transformers>=5.10.0`,
  `Flask>=3.1.3`, `Flask-CORS>=6.0.0`, `requests>=2.33.0`,
  `python-dotenv>=1.2.2`, `scikit-learn>=1.5.0`, `lightgbm>=4.6.0`,
  `pydantic>=2.4.0`.
- Removed the API authentication bypass caused by substring-matching
  `localhost` in `Origin`/`Referer`. The origin host is now compared exactly
  and only for loopback.
- Stopped logging a prefix of the generated API token.
- Added a dependency audit gate (`scripts/audit_dependencies.py`) that fails
  only on installable fixes and reports Python-version-blocked advisories.
- Documented unfixable-on-3.10 transitive advisories (Pillow, soupsieve,
  filelock, tornado) and the torch/orjson advisories with no patch.
- Enabled private vulnerability reporting (repository settings).

### Changed

- Consolidated dependencies into the root `requirements.txt` and
  `requirements-dev.txt`. Nested requirement files are now `-r` shims to stop
  Dependabot drift.
- Moved `jupyter`, `ipywidgets` and `pytest-asyncio` to development
  requirements.
- Added `psycopg2-binary` so the synchronous dashboard path and migration
  scripts can actually use PostgreSQL/TimescaleDB.
- `DatabaseManager` now falls back to SQLite when `DATABASE_URL` is empty
  instead of constructing an unusable TimescaleDB backend.
- Fixed `/api/monitoring/summary` returning 500 on PostgreSQL: the `metrics`
  schema now declares `timestamp` as `DATETIME` (translated to `TIMESTAMP`), and
  the summary query casts legacy TEXT columns and uses the correct boolean
  literal for `resolved`.
- Fixed measured-accuracy query using `SUM(boolean)` on PostgreSQL; it now sums
  `CASE WHEN ... THEN 1 ELSE 0 END`.
- Added Python-version markers for transitive security floors that require
  Python ≥3.11.

### Performance

- `backtester` imports Matplotlib lazily, only when generating chart files.
- `main.py` imports `ml_trainer` lazily inside the orchestrator.
- `signal_generator` imports `ModelCalibrator` lazily.
- Measured `import main` improvement: **26.5 s → ~10 s** on the reference
  Windows machine.

### Added

- `scripts/audit_dependencies.py` — CI-safe dependency audit.
- `scripts/import_smoke.py` — core import verification.
- `scripts/benchmark.py` — reproducible micro-benchmarks.
- Tests: `test_requirements_parse.py`, `test_repository_hygiene.py`,
  `test_monitoring_auth.py`, `test_db_layer_config.py`,
  `test_monitoring_schema.py`.
- Docs: `ARCHITECTURE.md`, `INSTALLATION.md`, `CONFIGURATION.md`,
  `DATABASE.md`, `BACKTESTING.md`, `RISK_MANAGEMENT.md`, `MODEL_TRAINING.md`,
  `TROUBLESHOOTING.md`, `API.md`, `ROADMAP.md`.
- Reports: `OPEN_SOURCE_READINESS_REPORT.md`, `SYSTEM_VERIFICATION_REPORT.md`,
  `SECURITY_AUDIT_REPORT.md`, `PERFORMANCE_BENCHMARK_REPORT.md`,
  `ARCHITECTURE_AUDIT_REPORT.md`, `REMAINING_ISSUES.md`.

### CI

- Added top-level `permissions: contents: read` and concurrency cancellation.
- Added `compileall` for packages, `pip check`, and an import smoke test.
- Added a `security` job using the dependency audit gate, run on both Python
  3.10 (floor) and 3.11 (recommended) with per-version artifacts.
- Kept required check names (`lint`, `compile`, `test`, `smoke-api`) intact.

### Tests

- Full suite: **640 passed in 45.48 s** locally (Python 3.10.7, Windows 10)
  after the changes; see `SYSTEM_VERIFICATION_REPORT.md`.
- Reduced the heterogeneous-ensemble walk-forward test runtime by bounding
  epochs/hidden size while keeping the stacking path covered.

### Verification

- `ruff check .` → all checks passed.
- `scripts/import_smoke.py` → 20/20 core modules imported.
- `scripts/audit_dependencies.py` (Python 3.10) → exit 0; 97 non-actionable
  advisories (blocked by `Requires-Python` or no patch), 0 actionable.
- `scripts/audit_dependencies.py` (Python 3.11, CI) → exit 0; 4 non-actionable
  `orjson` advisories (no published fix), 0 actionable.
- `docker compose build` → passed in CI.
- Added a 1280×640 social preview card (`docs/social-preview.png`) and its
  generator (`scripts/make_social_preview.py`).

## [0.1.0] — prior history

Earlier development established the council, signal pipeline, paper trading,
dashboard, SQLite/TimescaleDB support and Docker configuration. See the git
history and `AUDIT_HANDOFF.md` for details.
