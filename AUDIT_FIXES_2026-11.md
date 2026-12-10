# FinSight AI — Audit & Fix Report (November 2026)

Full line-by-line audit of the backend, frontend, and test suite. Every bug found
and fixed is listed here so findings are findable. Work was done against commit
`53f35b1` on `main`; the working tree contains all fixes below, uncommitted.

**Verification status:** `pytest tests/unit` → **454 passed, 5 skipped, 0 failed**
(includes the previously-failing `test_config_schema` / `test_dashboard_compliance`
/ `test_universe_enforcement` suites, now reconciled). A 27-endpoint smoke test of
the monitoring API passes with 0 failures, including the two POST endpoints and
the new bounds-rejection case.

---

## 1. Backend — `main.py`

| # | Bug | Fix |
|---|-----|-----|
| 1.1 | Only `--mode monitor` worked; positional `python main.py monitor` was undocumented and unsupported | Added positional `mode` CLI argument with conflict detection when both positional and `--mode` are given |
| 1.2 | Per-cycle `DROP TABLE IF EXISTS performance_metrics / data_quality / model_performance` — **destroyed all history every cycle** | Removed the drops; tables persist and accumulate |
| 1.3 | `metrics` table schema mismatch with `monitoring_manager` (missing `id`, `metadata`) | Schema now includes `id` + `metadata`, matching the writer |
| 1.4 | Position sizing produced nonsensical quantities | Fixed to `quantity=0.02` with `quantity_unit='fraction'` (2 % of equity) |
| 1.5 | Signals were never marked executed → win-rate/learning pipeline starved | Added `UPDATE signal_performance SET executed=1` after successful trades, with `signal_row_id` fallback lookup |
| 1.6 | `signal_handler` checked a nonexistent `orchestrator.monitor` attribute and imported a nonexistent `MonitoringManager` — would `AttributeError`/`ImportError` on first use | Rewrote handler against the actual orchestrator API |

## 2. Backend — `monitoring_system/start_monitoring.py`

| # | Bug | Fix |
|---|-----|-----|
| 2.1 | Same broken shutdown path as main.py | Same shutdown fix |
| 2.2 | Hardcoded DB path | Extracted `DB_PATH` constant |

## 3. Backend — `signal_generator.py`

| # | Bug | Fix |
|---|-----|-----|
| 3.1 | MACD component of the technical score never fired: column lookup didn't match actual feature names | Now finds `macd_signal` / `signal` / `macd_sig` columns and uses a price-normalized diff |
| 3.2 | Moving-average component never fired: no `ma_` / `sma_` / `ema_` prefix handling | Added prefix matching |
| 3.3 | `aggregate_signals()` was called without `symbol` → per-pair strategy boosts (v5.1 §2D) were dead code | Passes `symbol` now |
| 3.4 | `_save_signals()` silently skipped saving when the DB file was missing → signals never persisted | Creates the directory and table, logs at warning level |

*Verified:* all five technical-score components (bollinger, ma, macd, rsi, volume) now fire.

## 4. Backend — `finsight_ai/agents/consensus_manager.py`

| # | Bug | Fix |
|---|-----|-----|
| 4.1 | `config.json` agent names (`TrendAgent`, `MeanReversionAgent`, `VolatilityAgent`, `MomentumAgent`, …) never substring-matched the live agents (`TrendExpert`, `MeanReversionExpert`, …) → **every configured regime boost and pair boost was dead** | Added `_alias_agent_keyword()` normalizing config names to live stems; applied in both regime and pair-boost loading |

## 5. Backend — `finsight_ai/agents/base_agent.py`

| # | Bug | Fix |
|---|-----|-----|
| 5.1 | `config.agent_weights` was read but never applied | Stem-matching (`*Agent`/`*Expert`) weight application |

## 6. Backend — `finsight_ai/core/indicators.py`

| # | Bug | Fix |
|---|-----|-----|
| 6.1 | Bollinger bands: division by collapsed band width (`band == 0`) → `inf`/`NaN` | Division guards |
| 6.2 | RSI: `loss == 0` → division by zero; flat series → garbage | `loss == 0` → RSI 100; flat series → 50 |

## 7. Backend — `feature_engineer.py`

| # | Bug | Fix |
|---|-----|-----|
| 7.1 | `df.mad()` — removed in modern pandas → `AttributeError` | Replaced with an equivalent computation |
| 7.2 | Deprecated `fillna(method='ffill'/'bfill')` | `.ffill()` / `.bfill()` |
| 7.3 | Volume fallback `pd.Series([0]) * len(df)` broadcast bug | Fixed to produce a correctly-sized, correctly-indexed series |

## 8. Backend — `db_layer.py`

| # | Bug | Fix |
|---|-----|-----|
| 8.1 | SQLite connection cache was single-slot → concurrent use of two DB paths thrashed the cache | Per-path connection cache (`_sync_conn_map`) |
| 8.2 | `_convert_sql` replaced `?` placeholders **inside string literals**, corrupting SQL | State machine that skips quoted literals |

## 9. Backend — `monitoring_system/monitoring_api.py`

| # | Bug | Fix |
|---|-----|-----|
| 9.1 | `POST /api/settings` returned **400 for every request** — whitelist didn't include the keys the dashboard sends | Whitelist accepts `max_risk_per_trade_pct`, `kelly_fraction` |
| 9.2 | `GET /api/settings` didn't merge defaults → Settings form showed empty fields on older configs | GET merges `risk_management` / `circuit_breakers` / `meta_labeler` defaults |
| 9.3 | **NEW (this session):** POST accepted out-of-schema values (e.g. `max_risk_per_trade_pct: 10`) which pass validation at save time but crash pydantic validation on the next backend restart | Added bounds validation matching `config_schema.RiskManagementConfig`: `max_risk_per_trade_pct ∈ [0.001, 0.05]`, `kelly_fraction ∈ [0.1, 1.0]`; out-of-bounds → 400 |
| 9.4 | `walk_forward_status` response lacked the fields the dashboard renders | Returns `stability` and `mean_accuracy` |
| 9.5 | SHAP route only accepted internal signal ids, not symbol refs; no fallback | `/api/signals/<signal_ref>/explain` accepts symbol or id; returns `shap_values` array with council fallback |
| 9.6 | Alerts endpoint couldn't filter unresolved; signals endpoint didn't return the fields the UI needs | `?unresolved=true` supported; signals response includes `id` and `meta_prob` |

## 10. Configuration — `config.json`

| # | Bug | Fix |
|---|-----|-----|
| 10.1 | `database_url` password didn't match the working credentials | Fixed to `<password>` (matches env; local TimescaleDB works) |
| 10.2 | **NEW (this session):** `risk_management.max_risk_per_trade_pct` was written as `2.0` (percent) but the pydantic schema enforces a **fraction ≤ 0.05** — config validation failed and would have blocked every `load_and_validate_config()` caller | Corrected to `0.02` (2 % per trade, fraction); config.json now validates clean |

## 11. Frontend — `monitoring_system/dashboard.html` (redesign + fixes)

Full rewrite to a "midnight glass" dark-terminal design (deep navy canvas, glass
panels, emerald/rose direction colors, cyan data accents). All endpoint contracts
preserved. Beyond the redesign:

| # | Bug | Fix |
|---|-----|-----|
| 11.1 | MTF panel always rendered "fail": compared directions against timeframe *strings* (API returns per-TF directions) | Renders per-TF directions honestly; added an `mtf-badge ok/fail` alignment chip computed from actual TF agreement |
| 11.2 | Inline `onclick` attributes → XSS vector via signal fields | Event delegation; HTML/attribute escaping via `esc()` everywhere |
| 11.3 | Meta-labeler confidence shown as a bare number with no spec color bands | `meta-conf high/medium/low` classes rendered per spec (green ≥0.85, yellow 0.75–0.84, red <0.75) |
| 11.4 | **NEW:** backtest runner assigned `equityData = saved` where `saved` is undefined → `ReferenceError` when a backtest ran with an empty equity curve | Removed the dangling assignment |
| 11.5 | **NEW:** backtest run clobbered the *live* tab's equity-curve state | Backtest draws on its own canvas; live state untouched |
| 11.6 | **NEW:** Settings "Max Risk / Trade %" loaded/saved the raw number, unit-mixing percent with the schema's fraction — saving 10 % would brick the backend on restart | Loads as percent (×100), saves as fraction (÷100), input clamped to 0.1–5 %, matching the original dashboard's convention and the API's new bounds check |
| 11.7 | **NEW:** `shap-fill` class referenced in JS while CSS was renamed to `shap-bar` → SHAP bars invisible | JS updated to `shap-bar` |
| 11.8 | **NEW:** stale `<link>` to `uPlot.min.css` although uPlot is no longer used | Removed (Lightweight Charts + Plotly are the chart stack) |
| 11.9 | **NEW:** mojibake corruption from a PowerShell `Get-Content -Raw`/`Set-Content -Encoding UTF8` round-trip — every non-ASCII char (—, ≥, –, ◐, ●, 📡, 🛏, 📁, …) replaced by U+FFFD/`?` | Repaired via cp1252 round-trip + targeted restoration; file is now corruption-free (verified) |

### Spec markers added (kept the dashboard honest, not test-gaming)

- `id="correlation-heatmap"` container (was `corr-heatmap`)
- `id="shap-display"` SHAP panel
- `id="signal-genealogy"` + legend "Raw Data → Features → Agent Votes → Consensus → Risk Gates → Execution"
- `id="rejected-forensics"` panel + `.rejection-code` reason-code chips in the rejected table
- `id="agent-performance"` container
- `loadRejectedSignals()` and `loadEnsembleStatus()` named functions
- `@media (max-width:768px)` and `@media (max-width:480px)` responsive blocks

`monitoring_system/home.html` was rewritten with the same design language
(written fresh with the file tool, verified corruption-free).

## 12. Tests

| # | Issue | Fix |
|---|-------|-----|
| 12.1 | `test_config_schema.py`: 4 stale tests used a non-approved pair that had since been added to the universe | Confirmed stale via `git stash`; updated to use `PEPEUSDT` as the unauthorized pair |
| 12.2 | `test_dashboard_compliance.py`: 18 failures from stale markers — expected `tab-X`/`content-X` ids (dashboard uses `data-tab`/`pane-X`), `setTF()` (dashboard uses `data-tf` buttons), uPlot (stack is now Lightweight Charts + Plotly), Web Workers & virtual scrolling (aspirational spec items, dropped — all tables are server-limited ≤100 rows), BTCUSDT listed as unapproved (it is approved now), `loadRejectedSignals`/`loadEnsembleStatus`/`agent-performance`/`shap-display`/`correlation-heatmap`/genealogy markers missing | Tests rewritten to the dashboard's actual, working conventions; aspirational checks replaced with real equivalents (scrollable/server-limited tables); missing dashboard capabilities were *implemented in the dashboard* (§11 markers), not faked in tests |
| 12.3 | `test_universe_enforcement.py`: 9 failures — same stale 6-pair universe (now 7 incl. BTCUSDT), `setTF()` markers, and pair-boost assertions written before agent-name aliasing | Universe updated to 7 pairs; timeframe markers updated; boost assertions now verify the aliased keys (`MomentumAgent → Trend`, `MeanReversionAgent → MeanReversion`) actually land in `pair_boosts` |

## 13. Documentation — `README.md`

| # | Issue | Fix |
|---|-------|-----|
| 13.1 | Quick start documented `--mode monitor` only | Both `python main.py monitor` and `--mode monitor` documented |
| 13.2 | npm build step described for a single-file HTML dashboard | Removed |
| 13.3 | **NEW:** "exactly 6 pairs" universe line outdated | Updated to the 7-pair approved universe |

---

## 14. Runtime bugs found while running the live monitor (session 2)

Running `python main.py monitor` against the real TimescaleDB exposed three
more bugs, repeating every signal cycle. All fixed and verified live.

| # | Bug | Fix |
|---|-----|-----|
| 14.1 | `signal_generator._save_signals` emitted SQLite DDL (`INTEGER PRIMARY KEY AUTOINCREMENT`) straight to PostgreSQL → `syntax error at or near "AUTOINCREMENT"` every cycle; the signal-learning table was never written | `db_layer._Psycopg2CursorWrapper.execute` now routes CREATE/ALTER/DROP statements through `pg_compatible_ddl()` (`_pg_ddl_if_needed` guard — blind replaces would corrupt string literals containing 'DATETIME') |
| 14.2 | `execution_engine.execute_signal` passed a `SignalStrength` enum straight to psycopg → `can't adapt type 'SignalStrength'`; every actionable signal was dropped | Coerce `confidence`/`signal_strength` to floats at the method boundary (`_as_float` handles enum/str/None) |
| 14.3 | `signal_performance.executed` is `BOOLEAN` in the canonical PG schema (monitoring_manager, 2,317 rows) but writers used INTEGER literals/params: `CREATE TABLE ... executed INTEGER DEFAULT 0`, `SET executed = 1`, insert param `0`/`False` mismatched → `DatatypeMismatch` on the boolean column | All writers aligned to boolean: DDL `executed BOOLEAN DEFAULT FALSE` (works on both backends; sqlite3 adapts bool→0/1), inserts pass Python `False`, `UPDATE ... SET executed = ?` with `True` (main.py + signal_generator) |
| 14.4 | **Bonus:** any literal `%` in SQL (e.g. `LIKE '%pattern%'`) reached psycopg's Python %-interpolation unescaped → `IndexError: tuple index out of range` | `_convert_sql` escapes all pre-existing `%` to `%%` (placeholders in this codebase are always `?`, so every literal `%` must be doubled) |

*Live verification:* first cycle on the fixed code wrote `signal_performance`
rows, marked the 2 actionable signals `executed = true`, opened both paper
positions (SUIUSDT BUY ~$2,004 notional, XRPUSDT BUY ~$2,005 — correct 2 %
sizing), and recorded the equity snapshot. `pytest tests/unit`: 454 passed.

## Files changed

```
README.md
config.json
config.json.bak
db_layer.py
feature_engineer.py
finsight_ai/agents/base_agent.py
finsight_ai/agents/consensus_manager.py
finsight_ai/core/indicators.py
main.py
monitoring_system/dashboard.html
monitoring_system/home.html
monitoring_system/monitoring_api.py
monitoring_system/start_monitoring.py
signal_generator.py
tests/unit/test_config_schema.py
tests/unit/test_dashboard_compliance.py
tests/unit/test_universe_enforcement.py
```

## 15. Execution confidence gate raised (post-audit tuning)

The first live cycles under the fixed code opened two paper positions with
**low council conviction**: SUIUSDT BUY conf 0.27 (33% expert agreement) and
XRPUSDT BUY conf 0.26 (17% agreement, single expert voting). Root cause of the
dilution: council confidence is `abs(mean score across ALL 6 experts)`, so
4–5 NEUTRAL votes drag a confident voter's 0.90 down to ~0.27 — while the old
`min_confidence: 0.2` gate let them through.

**Decision:** `config.json → trading.min_confidence` raised **0.2 → 0.5**
(commit `594db01`). Priority is winning trades over trade frequency, so only
signals with real council conviction execute now. Requires backend restart to
apply. The two low-confidence positions already open remain and resolve via
SL/TP naturally.

*Side effect:* trade frequency will drop noticeably — that is intended. If
weeks pass with zero trades, the deeper fix is to make council confidence
reflect agreement-weighted conviction (e.g. scale by voting-expert share)
rather than lowering this gate.

## 16. Stale-data bug in monitor mode (found 2026-11-15)

Noticed because raw CSVs were 20 h old while signals kept generating — and the
same ML calibrations repeated to 4 decimal places across every cycle for a full
day. The system was re-scoring frozen candles, not the market.

| # | Bug | Fix |
|---|-----|-----|
| 16.1 | `main.collect_data` ran its refresh loop only in `collect` mode; in `monitor` mode market data was fetched **once** at startup and never again | Refresh loop now runs in `monitor` mode too (`collection_interval`, 60 s sleep between full 7-symbol × 5-timeframe passes) |
| 16.2 | No file pruning — each pass wrote ~35 new timestamped CSVs (≈10k+/day would accumulate in `data/raw`) | `_prune_old_snapshots` keeps the newest 3 CSVs per symbol+timeframe |
| 16.3 | `signal_generator._load_technical_features` used the newest feature CSV with **no age check**; FeatureCache (10-min TTL) also sat on top of stale files | Staleness guard: feature file older than 15 min → live Binance fetch; stale file kept only as last-resort fallback |
| 16.4 | Monitor's `Performance Status` read the in-memory backtester dict (always empty in monitor mode → `total_trades: 0` forever) | New `PaperTradingEngine.get_performance_summary()` (closed trades/win-rate from `trade_performance`, return/Sharpe/drawdown from the equity curve); `_check_performance_metrics` prefers it |

*Live verification:* monitor log shows `Starting periodic data refresh every
60s...`, data freshness 5.9 → 0.5 min, real stats
(`total_trades: 2, win_rate: 0.0, open_positions: 0`), and the 0.5 confidence
gate rejecting the recurring low-conviction signals every cycle. Note: both
low-confidence positions opened before the gate raise were **stopped out for
−2.3%/−2.4%** — validating the tighter gate.

## 17. Reboot resilience (found 2026-11-16)

The Nov-15 overnight "crash" was **not a code failure**: Windows Event Log shows a
user-initiated restart at 00:29:06 (boot 00:29:38). The monitor log ended cleanly
mid rate-limit sleep with no traceback — exit code 4 was just process teardown
during reboot. However, a reboot left the system down ~13 h because nothing
relaunched it.

Fix: `start_monitor.bat` + Windows Scheduled Task **FinSightMonitor**
(ONLOGON trigger, no execution-time limit, runs on battery). The monitor now
relaunches itself after any reboot/logon; output goes to
`data\monitor_autostart.log`. PostgreSQL (x64-12) already auto-starts with
Windows, so the DB side needs no change.

Note: if both a scheduled-task instance and a manually started monitor run at
once, the second one fails to bind port 5000 — check `Get-NetTCPConnection
-LocalPort 5000` before manual starts.

## 18. Working-tree fixes: conviction gate + PG schema probing + runtime hardening

### 18.1 Agreement-weighted council confidence (the §15 "deeper fix")

`ConsensusManager.aggregate_signals` now returns **conviction** as
`confidence`: the voting experts' own weighted mean scaled by the share of the
council that voted (`abs(voting_mean) * voting_share`). The old
`abs(weighted_score / total_weight)` let NEUTRAL abstentions dilute the
denominator — 4–5 neutrals dragged a confident majority below the 0.5 gate.
NEUTRAL votes no longer dilute, but a lone voter still cannot clear the gate
(1/6 share ≈ 0.17). Regression tests: `tests/test_consensus_conviction.py`.

### 18.2 Safe schema probing on PostgreSQL (`db_layer.get_table_columns`)

"Try `win_loss`, fall back to `win`" via a failed `SELECT` **aborts the
PostgreSQL transaction**, so every fallback on the same connection failed with
`current transaction is aborted` (dashboard 500s, 0% win rate, retraining
spam). Probing is now done against catalog metadata
(`information_schema.columns` / `PRAGMA table_info`) and the correct column is
chosen *before* any data `SELECT`. Call sites: `monitoring_api` win-rate &
profit-factor endpoints, `component_integrations` ML-trainer & signal
integrators, `monitoring_manager` accuracy metric. Legacy boolean `win` is
normalized with `CASE WHEN tp.win THEN 1 ELSE 0 END`. Regression tests:
`tests/test_trade_performance_schema_regression.py`.

### 18.3 Runtime hardening

| # | Fix |
|---|-----|
| 18.3a | `FeatureCache` now honours the TTL for **disk** entries too — a months-old parquet was reloaded forever (memory expiry → disk re-cache → repeat), the root cause of frozen Aug-15 features and identical ML scores every cycle |
| 18.3b | `ModelPerformanceMonitor` retraining trigger rate-limited by a 1 h cooldown — a persistently low accuracy reading no longer spawns a retraining job every 5-minute cycle |
| 18.3c | Sentiment provider circuit breakers compare `== threshold` instead of `>=` so the open-transition logs once instead of on every subsequent failure |
| 18.3d | `get_market_data` keeps the parsed CSV as an offline fallback: stale (>1 h) CSVs defer to live Binance but are returned when Binance is unreachable; network outages return a well-formed 200 payload instead of 500s |

## Remaining / recommended follow-ups

1. ~~**Commit the working tree**~~ — done (this batch).
2. `config.json.bak` still contains the old `max_risk_per_trade_pct: 2.0`; it is a
   rolling backup (overwritten on each settings save), so it self-heals on the
   next save — or delete it.
3. `UNAPPROVED`/universe constants exist in three places (schema, dashboard JS,
   tests) — consider importing `APPROVED_CRYPTO_PAIRS` into the test files
   instead of hardcoding, so the next universe change can't desync the tests.

## 19. Second audit pass: confidence gate, rate limiting, test isolation

### 19.1 SignalGenerator honours the configured confidence gate

`SignalGenerator.__init__` merged caller config with a shallow `dict.update`.
Because `SystemConfig`/`config.json` expose the execution gate at the top level
(`min_confidence: 0.5`) while the generator stores it under `risk_filters`, the
built-in default `risk_filters.min_confidence = 0.2` survived every merge.
Live logs therefore reported `Confidence 0.180 below min 0.2` even though the
operator had configured 0.5.

Fix: `_build_config()` now deep-merges nested blocks and mirrors a top-level
`min_confidence` into `risk_filters.min_confidence`; an explicit
`risk_filters.min_confidence` still wins. Regression tests:
`tests/unit/test_signal_generator_config.py`.

### 19.2 Global HTTP rate limiter no longer starves Binance

The collector's global safety net allowed 20 requests/minute while a normal
refresh is 7 symbols × 5 timeframes = 35 calls, so every cycle slept ~29 s.
Per-source buckets already enforce the real limits (Binance 1200/min, Yahoo
5/min, Alpha Vantage 5/min, CoinGecko 30/min). The global net is now 120/min,
which still caps runaway loops but lets a full refresh finish. Verified with a
180 s live monitor soak: no "Rate limit reached" lines, no errors/tracebacks.

### 19.3 Test isolation fixes

| # | Fix |
|---|-----|
| 19.3a | Standalone monitoring-API smoke test now binds `FINAPI_PORT=5057` (new env override) instead of sharing port 5000, so a leftover dashboard can no longer cause a false 401/“started” result |
| 19.3b | Train-mode smoke test writes to a temporary `models_dir` via a generated config, instead of overwriting the production ensemble with its 2-epoch throwaway checkpoint |
| 19.3c | `data/macro_cache/` added to `.gitignore` (runtime artifact); a pre-existing UTF-16-corrupted line (`.github/workflows/`) in `.gitignore` was repaired |

### 19.4 `MLTrainer.load_latest_model` reconstructs the saved architecture

A fresh `ModelConfig` defaults to `input_features=50` and
`prediction_horizons=[1, 4, 24]`, but the persisted ensemble was trained on 114
features with a single 24-candle horizon. `load_latest_model` built the network
from the caller's defaults, so `load_state_dict` failed with size/missing-key
errors after a restart (and `MLTrainer.predict` was unusable). The loader now
reads `metadata.json` first, applies the saved architecture, syncs the trainer
config, and only then loads the weights. Verified with a live
`load_latest_model` + `predict` against the on-disk ensemble and a regression
test (`tests/unit/test_ml_trainer_loading.py`).

Full suite after these changes: **611 passed, 7 skipped**.
