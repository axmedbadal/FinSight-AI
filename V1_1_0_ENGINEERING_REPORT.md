# FinSight AI v1.1.0 — Engineering Report

**Date:** 2026-12-14
**Branch:** `v1.1.0-engineering`
**Code commit:** `ac224c6` (`fix: enforce risk gate integrity and end-to-end pipeline recovery`)
**Pull request:** [#17](https://github.com/axmedbadal/FinSight-AI/pull/17)
**Release status:** **not released, not tagged, not merged.** Paper/research only.

---

## 1. Executive summary

This pass closed the remaining correctness and integrity gaps between signal
generation, the risk gate, order execution, the paper ledger, and the backtest
engine. It also added the required end-to-end pipeline test, a real-browser
dashboard test, and hand-calculated risk/backtest/database resilience tests.

| Measure | Result |
|:--|:--|
| Full test suite | **760 passed**, 59 warnings, 99.79 s |
| New tests in this pass | **84** (12 E2E, 32 risk, 10 orchestrator, 8 backtest, 11 data/feed, 7 DB, 4 browser) |
| Lint | `python -m ruff check .` — all checks passed |
| Compile | `compileall` on changed modules — exit 0 |
| Import smoke | changed modules + `monitoring_system.execution_engine` — OK |
| Benchmarks | `reports/benchmark_v1_1_0.json` (baseline `reports/benchmark_baseline_0463a8f.json`) |
| Dependency audit | exit 0; 0 actionable, 93 interpreter-blocked advisories |
| Browser | 9/9 tabs, keyboard navigation, Socket.IO "Live", zero JS/console errors |
| Deployment | Docker CLI unavailable locally; image build only verified by previous CI |

No live exchange execution was added. There is still no real-money order path,
and no profitability claim is made.

---

## 2. Defects found and fixed in this pass

These are additional to the 17 defects fixed in the earlier v1.1.0 commit
`40649bc`. Each item below has a regression test.

| # | Severity | Defect | Fix | Regression evidence |
|--:|:--|:--|:--|:--|
| 1 | Critical | `TradingOrchestrator` swallowed risk-gate exceptions and continued to execution; malformed risk responses defaulted to "allowed" | Fail closed on exceptions and unknown/False decision shapes; explicit parser | `test_trading_orchestrator.py` (10) |
| 2 | Critical | Executor checked risk with the default placeholder size, not the actual order notional | Second risk pass with final quantity/price before the fill | `test_order_executor.py`, E2E exposure/insufficient-capital cases |
| 3 | High | The duplicate-position guard blocked an opposite-side reduce/close order, so open risk could never be released through the normal path | `Position.side` tracked; opposite side is treated as a close and bypasses duplicate/exposure checks | `test_risk_gate.py` close/opposite-side tests, E2E close test |
| 4 | High | Risk book kept closed positions forever (no reconciliation after fills), eventually blocking all new trades and overstating exposure | `sync_open_positions()` rebuilds from the durable paper ledger; malformed rows skipped | `test_risk_gate.py`, E2E close test |
| 5 | High | Realized PnL never updated daily loss, weekly loss or drawdown state, so those gates could never trigger | `record_realized_pnl` + rollover + high-water mark; executor feeds equity delta after fills | `test_risk_gate.py` daily/weekly/drawdown tests |
| 6 | High | `tf_directions` was not plumbed from the trading orchestrator to the council, so multi-timeframe agreement could not influence the integrity gate | Parameter added end-to-end (`TradingOrchestrator` → `CouncilOrchestrator` → gate) | `test_trading_orchestrator.py`, E2E MTF test |
| 7 | Medium | A meta-labeler exception crashed council evaluation instead of rejecting the signal at the gate | Exception caught, logged, prediction treated as missing | E2E missing-predictions test |
| 8 | High | Backtester filled a signal at the same bar's close that generated it (look-ahead bias) | Default `execution_delay_bars = 1`: fill at next bar open; delay 0 remains opt-in | `test_backtest_integrity.py` (8) |
| 9 | Medium | Duplicate OHLCV timestamps (REST overlap / stream replay) double-counted volume and skewed indicators | `DataCollector.validate_data` keeps the latest revision per timestamp | `test_data_feed_resilience.py` |
| 10 | Medium | A clean WebSocket server close reconnected without delay, producing a hot loop | Reconnect backoff now applies to clean closes and errors; capped at 60 s | `test_data_feed_resilience.py` |
| 11 | Low | No read-only paper equity accessor; risk/dashboard could compute different equity | `PaperTradingEngine.get_equity()` shares `_calculate_equity()` with snapshots | `test_paper_accounting.py`, E2E close test |

---

## 3. Required end-to-end pipeline

`tests/integration/test_complete_trading_pipeline.py` exercises the real
production components in one path:

```
deterministic OHLCV
  -> CouncilOrchestrator (15 agents)
  -> SignalIntegrityGate
  -> HierarchicalConsensusManager
  -> TradingOrchestrator risk gate
  -> OrderExecutor (two risk passes)
  -> PaperTradingEngine
  -> SQLite paper ledger
```

The success case uses a flat 100-bar series with a final close of 101 and 3×
volume, `TRENDING_UP`, meta-label probability 0.9, and
`tf_directions={"1d": "up"}`. It produces a BUY with confidence ≈0.375 and
exactly one filled paper trade.

Covered scenarios: success; invalid signal; stale data; missing predictions;
insufficient capital; excessive portfolio exposure; duplicate signal; paper
engine rejection; database/execution failure; close/reduce releasing exposure;
restart recovery; MTF directions required and forwarded. See
`TRADING_PIPELINE_VERIFICATION.md` for the case-by-case table.

---

## 4. Verification evidence

### Commands actually run

```
python -m pytest tests/ -q --tb=short --timeout=180 \
  --ignore=tests/test_monitor_startup_smoke.py \
  --ignore=tests/test_other_modes_smoke.py \
  --ignore=tests/test_trade_mode_smoke.py
=> 760 passed, 59 warnings in 99.79 s

python -m pytest tests/integration/test_complete_trading_pipeline.py \
  tests/unit/test_risk_gate.py tests/unit/test_db_recovery.py \
  tests/unit/test_order_executor.py tests/unit/test_paper_accounting.py
=> 98 passed in 11.50 s (subset before the final malformed-row hardening)

python -m pytest tests/unit/test_risk_gate.py \
  tests/integration/test_complete_trading_pipeline.py
=> 44 passed in 7.19 s (after final hardening)

python -m pytest tests/browser/test_dashboard_browser.py
=> 4 passed in 22.55 s

python -m ruff check .
=> All checks passed!

python -m compileall -q <changed modules and new tests>
=> exit 0

python -c "import risk_manager, council_v2, order_executor, ..."
=> import smoke OK
```

### Not yet verified at report time

- **Remote CI for `ac224c6`**: the commit was created locally and the reports
  were written before the push. CI status must be checked on PR #17 after the
  push; this report must not be read as claiming a green remote run.
- **Docker runtime**: the Docker CLI is absent on this machine. The image build
  was green in an earlier CI run; `docker compose up` was not exercised.
- **Type checking**: mypy is not CI-gated and was not rerun to completion.
- **Coverage percentage**: not measured.

---

## 5. Compatibility and behavior changes

| Change | Compatibility note |
|:--|:--|
| Backtest default delay = 1 bar | Results are not directly comparable to earlier same-bar runs. Set `execution_delay_bars=0` to reproduce legacy output. |
| `can_open_position(..., side=...)` | Optional keyword. Legacy two-argument callers still work via `TypeError` fallback. |
| Opposite-side orders | Treated as closes/reductions for risk accounting. This is the intended exit path, not a new position. |
| `Position.side` | New field, default `"BUY"`; existing constructors remain valid. |
| `sync_open_positions` | New optional reconciliation API; executor uses it when present. |
| Duplicate timestamps | Data is deduplicated keeping the latest row. Consumers see fewer rows only when duplicates exist. |
| WebSocket reconnect | Slower recovery after a stable clean close (1 s, then backoff) instead of a busy loop. |

No API route was removed. No database schema was dropped. No new runtime
service or credential is required.

---

## 6. Security and dependency posture

- `git grep` scans for private-key blocks, AWS access keys and common token
  formats returned no matches in the working tree.
- Hardcoded `api_key`/`secret`/`password`/`token` assignment scan returned no
  matches in `*.py`.
- Existing monitoring-auth tests: **6 passed**.
- Dependency audit: **0 actionable**; 93 advisories blocked by Python 3.10
  (filelock 44, pillow 42, orjson 4 with no patch, soupsieve 3). Python 3.11
  installs the marked patches; only `orjson` remains unfixable upstream.
- Open security work: Socket.IO event authentication, HTTP rate limiting, and
  a real SAST/secret-scanning job (Gitleaks/Bandit/Semgrep are not installed
  locally and no such CI job exists).

See `SECURITY_REVIEW_V1_1.md`.

---

## 7. Performance

Measured with `scripts/benchmark.py` on the same Windows 10 host. Values are
indicative, not server guarantees.

| Benchmark | Baseline `0463a8f` | `v1.1.0` | Change |
|:--|--:|--:|--:|
| Feature engineering, 1 000 rows (mean) | 148.5 ms | 93.8 ms | −36.8% |
| Backtest, 1 000 rows (mean) | 320.5 ms | 205.9 ms | −35.8% |
| Risk check (mean) | 0.026 ms | 0.013 ms | −50% |
| Council evaluate, 120 rows (mean) | 114.4 ms | 86.5 ms | −24.3% |
| SQLite 200 inserts + fetch | 536.0 ms | 509.7 ms | −4.9% |
| `/api/monitoring/system-health` (mean) | 107.7 ms | 124.4 ms | **+15.5%** |
| Cold `import main` | 8 760 ms | 8 345 ms | −4.7% |
| RSS after imports | 66.7 MB | 66.9 MB | +0.2 MB |

The API sample regressed by ~16 ms mean (median +4.6 ms); it is a single-host,
20-sample measurement and is documented rather than hidden. No latency SLO is
claimed. See `PERFORMANCE_COMPARISON_V1_1.md`.

---

## 8. Changed files in `ac224c6`

Production code:

- `risk_manager.py`
- `trading_orchestrator.py`
- `order_executor.py`
- `monitoring_system/execution_engine.py`
- `backtester.py`
- `council_v2.py`
- `data_collector.py`
- `ws_streamer.py`
- `pytest.ini` (browser marker)

New tests:

- `tests/integration/test_complete_trading_pipeline.py`
- `tests/unit/test_risk_gate.py`
- `tests/unit/test_trading_orchestrator.py`
- `tests/unit/test_backtest_integrity.py`
- `tests/unit/test_data_feed_resilience.py`
- `tests/unit/test_db_recovery.py`
- `tests/browser/test_dashboard_browser.py`

Evidence:

- `reports/benchmark_baseline_0463a8f.json`
- `reports/benchmark_v1_1_0.json`
- `reports/dependency_audit_v1_1_0.txt`

---

## 9. Genuine release readiness

**Code readiness: high for a paper/research release.** The previously
fail-open execution path now fails closed, the paper ledger is the source of
truth for exposure, backtests no longer use same-bar fills by default, and the
required E2E and browser tests pass locally.

**Release readiness: not yet complete.** Before any `v1.1.0` tag or GitHub
release:

1. Push `v1.1.0-engineering` and confirm CI (lint, compile, test, smoke, security,
   docker) on the pushed commit.
2. Review PR #17 and obtain explicit maintainer authorization to merge/tag/publish.
3. Keep the known open items (Socket.IO auth, 15-agent live wiring, uncertainty
   heads, Docker runtime smoke) documented; none is hidden by this report.

No tag, merge, publish, or deployment was performed by this pass.
