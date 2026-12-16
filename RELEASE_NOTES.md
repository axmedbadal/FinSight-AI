# Release Notes

## Released: `v1.1.0` (2026-12-15)

**Branch:** `v1.1.0-engineering` (merged into `main`)
**PR:** [#17](https://github.com/axmedbadal/FinSight-AI/pull/17)
**CI:** PR run [`49609732408`](https://github.com/axmedbadal/FinSight-AI/actions/runs/49609732408)
and post-merge `main` run [`49623853743`](https://github.com/axmedbadal/FinSight-AI/actions/runs/49623853743)
— all jobs green.
**Release:** [FinSight AI v1.1.0](https://github.com/axmedbadal/FinSight-AI/releases/tag/v1.1.0)
(tag `v1.1.0` → merge commit `2c3616e`).

v1.1.0 is a correctness and integrity release for paper trading and research. It
does not add live exchange execution. The full user-facing notes are in
[`V1_1_0_RELEASE_NOTES.md`](V1_1_0_RELEASE_NOTES.md).

Key points:

- Risk gate fails closed on exceptions/malformed decisions; the executor checks
  the actual order notional.
- Closing trades release risk exposure; the risk book reconciles from the
  durable paper ledger; daily/weekly/drawdown state is updated from realized PnL.
- Backtests fill on the **next bar's open** by default. Set
  `execution_delay_bars=0` only to reproduce legacy same-bar output.
- Duplicate OHLCV timestamps are removed; WebSocket reconnect backs off after
  clean closes.
- CI-discovered fix: monitoring schema DDL is committed before the SQLite-only
  `PRAGMA` migration, so TimescaleDB/PostgreSQL monitoring tables are created.
- Required 12-case end-to-end pipeline test added; 87 new tests total.
- Full suite: **763 passed** locally; **759 passed, 1 skipped** in CI with live
  TimescaleDB.
- Dependency audit: 0 actionable, 93 interpreter-blocked advisories on 3.10.

## Released: `v1.0.0` (2026-12-11)

The codebase is feature-complete and every verification gate is green:

1. The Docker image/compose stack **builds successfully in CI** (`docker` job).
2. The dependency audit is clean on **both** Python 3.10 (floor) and 3.11
   (recommended). On 3.11 the only blocked advisories are four `orjson` CVEs
   with no published fix.

`v1.0.0` was tagged and published after the merge commit passed the full CI
matrix on `main`. Release:
<https://github.com/axmedbadal/FinSight-AI/releases/tag/v1.0.0>.

## Highlights

- A council of 15 agents across four committees with weighted hierarchical
  consensus and per-agent attribution.
- A mandatory, fail-closed signal integrity gate (meta-labeling, regime
  permission, calibrated confidence, expiry).
- Risk-first paper execution with fractional Kelly sizing, VaR/CVaR limits,
  drawdown and circuit breakers.
- A Flask + Socket.IO dashboard with live, trading, forensics, backtest,
  agents, validation and reports views, served without a CDN.
- SQLite by default; TimescaleDB/PostgreSQL optional with migration scripts.
- Docker Compose deployment with a bundled TimescaleDB service.

## What changed in this release

See [CHANGELOG.md](CHANGELOG.md). The most important items:

- Dependency consolidation and security floors; unused heavy packages removed.
- API origin-check bypass fixed.
- SQLite fallback fix for empty `DATABASE_URL`.
- PostgreSQL monitoring summary fix (timestamp type/cast and boolean handling).
- ~16 s faster CLI startup (lazy ML imports, ~26.5 s → ~10 s measured).
- New dependency audit, import smoke and benchmark scripts.
- New tests for repository hygiene, requirements, API auth and DB selection.
- Complete documentation set and audit reports.

## Verification summary

| Check | Result |
|:--|:--|
| `ruff check .` | Passed |
| Core import smoke | Passed (20/20) |
| Full pytest suite | **640 passed in 45.48 s** (Python 3.10.7, Windows 10) |
| Dependency audit (3.10) | 0 actionable; 97 blocked (patched transients need 3.11) |
| Dependency audit (3.11) | 0 actionable; 4 blocked (`orjson`, no published fix) |
| Docker build | **Passed in CI** (`docker compose build`) |
| Full CI matrix | **Passed** — lint, compile, test, smoke-api, security (3.10 + 3.11), docker |
| Live exchange trading | Not implemented by design |

## Compatibility

- Python 3.10+ supported; 3.11+ recommended for patched transitive
  dependencies.
- Existing SQLite databases are read in place; no destructive migration.
- Nested requirement files remain as shims, so old install commands still work.
- Configuration is backward compatible; new fields have defaults.

## Known limitations

- No verified out-of-sample profitability claim.
- Yahoo Finance is delayed data, not a live feed.
- Paper fills do not model order-book depth.
- The Docker image is built in CI but not runtime load-tested.
- Four `orjson` advisories have no upstream fix; `orjson` is not used directly.

## Upgrade / migration

1. `pip install -r requirements.txt -r requirements-dev.txt`
2. If you use TimescaleDB, install `psycopg2-binary` (now in requirements) and
   keep `DATABASE_URL` set; otherwise the app uses SQLite.
3. No database schema deletion is performed. Back up `data/monitoring.db`
   before any migration script.
4. Re-run `python scripts/import_smoke.py` and the test suite.

## Security notes

- Set `FINSIGHT_SECRET_KEY` and `FINAPI_TOKEN` before exposing the dashboard.
- Put a TLS reverse proxy in front of any non-local deployment.
- Rotate any credential that may have been exposed; see
  `SECURITY_AUDIT_REPORT.md`.
- Report vulnerabilities privately per `SECURITY.md`, not in public issues.
