# FinSight AI — Deep Audit & Fix Handoff Log

**Updated:** 2026-11-28  
**Purpose:** Complete audit of IDE/linter problems, runtime bugs, and test gaps, with exact file paths, root causes, fixes applied, and remaining optional cleanup so any AI (Antigravity, OpenCode, etc.) can resume seamlessly.

---

## 1. Environment & System Health

- **Python:** `3.10.7` (`C:\Users\Admin\AppData\Local\Programs\Python\Python310\python.exe`)
- **Database:** TimescaleDB active (`postgresql://postgres:<password>@localhost:5432/finsight`, `db_layer._pg_fellback == False`)
- **Config:** `config_schema.load_and_validate_config('config.json')` passes (`FinSightConfig`)
- **Dashboard JS:** `monitoring_system/dashboard.html` & `monitoring_system/home.html` inline `<script>` pass `node --check` (exit `0`), and all 26 `/api/*` paths called by `dashboard.html` match routes in `monitoring_system/monitoring_api.py` (all 20 GET endpoints + `POST /api/backtest/run` + `/api/signals/<ref>/genealogy` return `200` with same-origin `Referer`).
- **CLI Modes Verified:**
  - `python main.py --help` -> exit `0`
  - `python main.py analyze --symbols BTCUSDT --test --dry-run` -> exit `0`
  - `python main.py trade --symbols BTCUSDT --test --dry-run` -> exit `0`
  - `python main.py backtest --symbols BTCUSDT --test --dry-run` -> exit `0` (after `backtester.py` fix)

---

## 2. Runtime & Functional Bugs Fixed

### [x] R-1: `backtester.py` — Extreme 19.1% Round-Trip Slippage & `NaT` in `equity_curve`
- **Root Cause:**
  1. Strategies allocate `capital * 0.95`, making `order_pct = 95` in `calculate_transaction_costs()`, which produced `adaptive_slippage_bps = 5 + 95 * 10 = 955 bps` (9.55% per leg, ~19.1% round-trip), guaranteeing `-86%` to `-92%` fake losses in `main.py backtest` and `POST /api/backtest/run`.
  2. Trailing `NaN` timestamp row in `data/raw/20261124_041220_BTCUSDT_1h_20261124_041220.csv` produced `NaT` in `equity_curve`.
- **Fix Applied (`backtester.py`):**
  - Added `BacktestConfig.max_slippage_bps: float = 50.0` and capped `adaptive_slippage_bps` in `calculate_transaction_costs()`.
  - Filtered `data[data.index.notna()]` in `load_data()`.

### [x] R-2: `test_endpoints.py` — Broken Endpoint Path, Missing Auth, Runs at Import Time
- **Fix Applied (`test_endpoints.py`):**
  - Fixed `/api/system/health` -> `/api/monitoring/system-health`.
  - Added `Referer: http://localhost:5000/dashboard` header.
  - Added `test_endpoints_in_process()` using Flask `test_client()` and guarded live HTTP runner under `if __name__ == '__main__':`.

### [x] R-3: Async Tests Silently Skipped by `pytest` + Hidden Test Failures
- **Root Cause:** `tests/pytest.ini` used `[tool:pytest]` instead of `[pytest]`, so pytest ignored it and skipped all 8 `async def` tests with `PytestUnhandledCoroutineWarning`. Enabling `asyncio_mode = auto` exposed 3 real failures.
- **Fix Applied:**
  - Created root `pytest.ini` with `[pytest]`, `asyncio_mode = auto`, `asyncio_default_fixture_loop_scope = function`, and registered markers (`api_external`, `integration`, `slow`).
  - **Follow-up (2026-12-10):** removed the shadowing `tests/pytest.ini`. Plain `pytest tests/` (Makefile and CI) now loads the root config, so the 5 async tests that were still silently skipped actually run.
  - Fixed `tests/mocks/mock_data_generator.py` (`generate_news_articles` crashing with `IndexError` when `symbols=[]`).
  - Fixed `tests/unit/test_data_collector.py` (`test_rate_limiting` async context manager mock and `test_full_pipeline` secondary-source mocks).

### [x] R-4: `finsight_ai/core/theme_engine.py` — Unsafe `Optional` (`None`) & `__new__` Typing
- **Fix Applied:** Typed `_theme: dict[str, Any] = {}` and `__new__(cls) -> "ThemeEngine"`. `mypy finsight_ai/core/theme_engine.py --ignore-missing-imports` now exits `0` with 0 errors.

---

## 3. Static Analysis / IDE Problems Status

### Fixed High-Signal Bugs:
- [x] `monitoring_system/component_integrations.py:1061` (`B023` loop-variable closure binding on `_ident_re`, `E741` ambiguous `l`, `E701` single-line `if`s)
- [x] `pair_report_generator.py:64-71` (`RUF034` 8 useless `if-else` conditions)
- [x] `performance_profiler.py:409-412` (`B025` duplicate `except Exception`)
- [x] `db_layer.py:404,691` (`SIM115` context manager for `open()`, `F824` unused `global _sync_conn_map`)
- [x] `dynamic_committee_weights.py:97` & `feature_engineer.py:545` (`PLC0206` `.items()`)
- [x] `monitoring_system/monitoring_api.py:147,2554-2575,2753` (`F824` unused `nonlocal`/`global`, `importlib.util.find_spec` instead of unused `F401` imports)
- [x] `monitoring_system/execution_engine.py:8` (`F401` unused `queue.Empty`)

### Remaining Non-Critical Lint / Typing Backlog (for OpenCode / follow-up):
1. **Validation script lints (3 items):** `api_integration_validation.py:891` (`SIM115`), `api_integration_validation.py:3035` (`PLC0206`), `tests/generate_validation_report.py:91` (`F841`).
2. **Async blocking calls (`ASYNC210`/`ASYNC230`/`ASYNC251`):** `main.py:890,1004,1045,1425,1502`, `migrate_to_timescaledb.py:299`, `monitoring_system/demo.py:122`, `performance_profiler.py:794`, and validation scripts (mostly `requests` / `open()` inside `async def` — wrap with `asyncio.to_thread` or `aiofiles`/`aiohttp`).
3. **Unused imports (`F401`, ~50 remaining):** Mostly in `error_handling/*/__init__.py` (check `__all__` before removing), `report_writer.py:74-80`, `signal_generator.py:59-60`, `admin.py:10`, and `tests/`.
4. **Mypy strictness (`mypy.ini`):** `disallow_untyped_defs = True` flags untyped functions in `base_agent.py`, `cache.py`, `whale_tracker.py`, `consensus_manager.py`, `feed_health.py`; `monitoring_system/execution_engine.py` also triggers duplicate-module error unless `--explicit-package-bases` is used.
5. **Resolved (2026-12-10):** `tests/pytest.ini` was removed. Root `pytest.ini` is now the only pytest config, so `pytest tests/` (Makefile and CI) applies `asyncio_mode = auto` without the `-c pytest.ini` workaround.
6. **Note on `monitoring_system/dashboard.html`:** Browser live check was blocked because Chrome remote debugging (`DevToolsActivePort`) was not running on this machine; inline JS syntax and all API endpoints were verified programmatically.

---

## 4. Verification Follow-up (2026-12-10)

- **Pytest config:** Removed the shadowing `tests/pytest.ini`. Root `pytest.ini` is now authoritative, so plain `pytest tests/` applies `asyncio_mode = auto`; the 5 async tests that were still silently skipped (`test_data_collector` ×3, `test_news_analyzer` ×2) now execute.
- **Ruff:** Pinned the ruleset in `pyproject.toml` (`E4`, `E7`, `E9`, `F`, ignoring `E402` for intentional `sys.path` bootstrapping). `ruff check .` now exits `0` (previously 1,374 findings at `HEAD`, 1,236 in the working tree).
- **Runtime artifacts:** Reverted the regenerated `signal_pipeline_results.json` and `logs/adaptive_retraining.log` so the commit contains source changes only.
- **Makefile:** `make test` now mirrors the CI test job (the three `test_*_smoke.py` files are excluded); `README.md` and `CONTRIBUTING.md` describe the same commands.
- **Validation:** `python -m compileall` exits `0`; `make test` (CI-equivalent) → **600 passed in ~82 s**. The trade-mode smoke CLI was verified manually (`main.py --mode trade --test --dry-run` → exit 0, clean shutdown) but takes ~171 s because it pulls live data, so it stays out of the timed suite just as in CI.
- **Intentionally not enabled (legacy backlog, not regressions):** broader ruff sets `BLE`, `DTZ`, `SIM`, `B`, `UP` (~1,200 findings, mostly timezone-naive `datetime.now()` and broad `except Exception`). Enable them incrementally in a dedicated cleanup pass.
