# Roadmap

This roadmap separates verified work from intentions. Items are not promises;
they are the maintainers' current priorities.

## Now (v1.0 released)

- [x] Single canonical dependency manifest with security floors
- [x] Remove unused heavy dependencies (`torchvision`, `torchtext`)
- [x] CI: lint, compile, imports, tests, dependency audit, Docker build
- [x] Exact-match API origin check (no substring bypass)
- [x] SQLite fallback when `DATABASE_URL` is empty
- [x] Lazy ML imports to cut CLI startup time
- [x] Repository hygiene and requirements regression tests
- [x] Architecture, install, config, database, backtest, risk, training, API and
      troubleshooting docs
- [x] Verify the Docker build in CI (`docker compose build` green)
- [x] Run the dependency audit on Python 3.11+ (0 actionable; 4 no-fix `orjson`)
- [x] Add a social preview image (`docs/social-preview.png`, 1280×640)
- [x] Merge PR #15 and publish `v1.0.0`

## Next

- Add a small, deterministic demo dataset so `analyze` works fully offline.
- Split the largest modules (`main.py`, `signal_generator.py`, `data_collector.py`)
  into packages with explicit interfaces.
- Add property-based tests for PnL and position accounting invariants.
- Add a typed public API for `risk_manager` decisions.
- Publish benchmark methodology and a reproducible hardware profile.
- Add integration tests that run the council → gate → risk → paper path with a
  mocked feed end to end.

## Later

- Optional plugin interface for data providers and agents.
- Model registry with signed artefacts and rollback.
- Retention policies and dashboards for long-running TimescaleDB deployments.
- Accessible, mobile-first dashboard refresh.
- Python 3.11+ as the minimum supported version once 3.10 usage is negligible.

## Explicit non-goals

- Real-money trading or exchange order placement.
- Guaranteed returns or performance claims.
- A hosted SaaS version in this repository.
