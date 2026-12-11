# Release Notes

## Recommended version: `v1.0.0-rc.1`

The codebase is feature-complete enough for a first public release candidate,
but two verification items are still open:

1. The Docker image/compose stack has **not been built on the maintainer's
   machine** (Docker unavailable locally). CI is configured to build it.
2. The dependency audit was run on Python 3.10; several transitive patched
   releases require Python 3.11+, so a 3.11+ audit is still needed to confirm
   the remaining advisories are resolved.

Publishing `v1.0.0` is reasonable once both are green. Do not tag a release
without the owner's authorization.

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

## What changed in this release candidate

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
| Dependency audit | No installable fixes outstanding on Python 3.10; blocked advisories documented |
| Docker build | **Not verified locally** (Docker unavailable); CI job added |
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
- Docker and 3.11+ audit verification are pending.
- Some torch/orjson advisories have no upstream patch.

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
