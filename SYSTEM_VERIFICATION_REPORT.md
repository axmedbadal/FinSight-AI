# System Verification Report

**Date:** 2026-12-11
**Branch:** `engineering/completion-pass`
**Commit:** `6404063` (PR CI `48694325524`, main CI `48744481993`)
**Machines:** Windows 10 (10.0.19045), Python 3.10.7 — local;
Ubuntu CI runners, Python 3.10.18 / 3.11.18 + TimescaleDB — CI

Every result below was produced by running the command on the machine above.
Nothing is estimated. Where a check could not run, this report says so.

---

## 1. Result summary

| Check | Command | Result |
|:--|:--|:--|
| Full test suite | `pytest tests/ -q` (3 smoke files excluded) | **640 passed**, 59 warnings, 45.48 s |
| Lint | `ruff check .` | **All checks passed** |
| Import smoke | `python scripts/import_smoke.py` | **20/20 core modules imported** |
| Dependency audit (3.10) | `python scripts/audit_dependencies.py -r requirements.txt -r requirements-dev.txt` | **Exit 0** — 0 actionable, 97 blocked (no 3.10 fix) |
| Dependency audit (3.11) | same, CI `security (3.11)` | **Exit 0** — 0 actionable, 4 blocked (`orjson`, no fix) |
| Requirements tests | `pytest tests/test_requirements_parse.py` | Passed (in full run) |
| Hygiene tests | `pytest tests/test_repository_hygiene.py` | Passed (in full run) |
| Auth tests | `pytest tests/unit/test_monitoring_auth.py` | Passed |
| DB selection tests | `pytest tests/unit/test_db_layer_config.py` | Passed |
| Docker build | `docker compose build` | **Passed in CI** on PR and on `main` |
| CI job matrix | all six jobs | **Passed** — lint, compile, test, smoke-api, security (3.10 × 3.11), docker |

---

## 2. Test suite

### Command

```bash
python -m pytest tests/ -q --tb=short --timeout=180 \
  --ignore=tests/test_monitor_startup_smoke.py \
  --ignore=tests/test_other_modes_smoke.py \
  --ignore=tests/test_trade_mode_smoke.py
```

### Result

```text
640 passed, 59 warnings in 45.48s (0:00:45)
```

### Why three files are excluded

`test_monitor_startup_smoke.py`, `test_other_modes_smoke.py` and
`test_trade_mode_smoke.py` spawn complete CLI subprocesses and can touch live
data feeds. They are run separately (the CI `smoke-api` job runs the monitoring
API + startup smoke tests), which keeps the main suite deterministic and
network-free.

### Warnings

The 59 warnings are third-party/deprecation warnings, not failures:

- `meta_labeler.py` parsing timezone-aware datetimes (NumPy deprecation).
- `pytorch_tabnet` importing `scipy.sparse.base`.
- `transformers`/torch private pytree registration.
- SWIG deprecation notices during SHAP import.

They do not affect pass/fail. They are candidates for a future cleanup pass.

### New and changed tests in this pass

| File | Purpose |
|:--|:--|
| `tests/test_requirements_parse.py` | Manifests parse; no duplicate packages; security floors hold; nested files are `-r` shims; `torchvision`/`torchtext` absent |
| `tests/test_repository_hygiene.py` | `.env` not tracked; no runtime artefacts; no DB/model binaries; `.env.example` placeholders; license/README; compose password env; gitignore coverage |
| `tests/unit/test_monitoring_auth.py` | 401 without credentials; look-alike origin/referer rejected; valid token accepted; invalid token rejected; same-origin loopback allowed |
| `tests/unit/test_db_layer_config.py` | Empty `DATABASE_URL` falls back to SQLite; explicit config authoritative; explicit TimescaleDB with URL honored |
| `tests/unit/test_monitoring_schema.py` | `metrics.timestamp` is `DATETIME`; PostgreSQL DDL translates it to `TIMESTAMP`; SQLite DDL unchanged |
| `tests/unit/test_phase2_infrastructure.py` | Walk-forward test bounded (3 rounds, small models, 120 samples) |

---

## 3. Lint

```bash
python -m ruff check . --output-format=concise
# All checks passed!
```

Ruff is configured in `pyproject.toml` with `target-version = "py310"`,
`line-length = 120`, and an explicit rule set (`E4`, `E7`, `E9`, `F`) so a
tool upgrade cannot silently change the gate. `E402` is ignored because entry
points extend `sys.path` before importing project modules.

---

## 4. Import smoke

```bash
python scripts/import_smoke.py
# Import smoke OK: 20 core modules imported.
```

Core modules verified: `main`, `db_layer`, `config_schema`, `logging_config`,
`feature_engineer`, `signal_generator`, `signal_integrity_gate`,
`signal_preprocessor`, `council_v2`, `hierarchical_consensus_manager`,
`risk_manager`, `order_executor`, `backtester`, `meta_labeler`,
`regime_detector`, `portfolio_optimizer`, `correlation_manager`,
`slippage_model`, `circuit_breakers`, `feed_health`.

Optional heavy modules (`ml_trainer`, `heterogeneous_ensemble`, `shap_explainer`,
`conformal_prediction`) are reported but do not fail the smoke test, so a minimal
deployment can still verify its core.

> The script inserts the repo root on `sys.path` so it works when invoked from
> any directory. This was a real fix — the first run failed with
> `ModuleNotFoundError: No module named 'circuit_breakers'`.

---

## 5. Dependency audit

```bash
python scripts/audit_dependencies.py \
  -r requirements.txt -r requirements-dev.txt
# Exit code 0
```

Output on Python 3.10.7:

```text
No actionable dependency vulnerabilities: every advisory is either fixed in
the pinned versions or blocked (see below).

Non-actionable advisories on Python 3.10.7 (tracked):
  ... 97 entries ...
```

Breakdown of the 97 blocked advisories:

| Package | Advisories | Reason |
|:--|--:|:--|
| `filelock` | 44 | Patched releases require Python ≥3.11 |
| `pillow` | 42 | Patched release `13.0.0` requires Python ≥3.11 |
| `orjson` | 4 | No patched release published |
| `tornado` | 4 | Patched releases require Python ≥3.11 |
| `soupsieve` | 3 | Patched releases require Python ≥3.11 (one has no release) |

**Verdict:** on the supported 3.10 interpreter there is nothing installable left
to fix. The markers in `requirements.txt` / `requirements-dev.txt` request the
patched versions on 3.11+, where they resolve. The CI `security (3.11)` job now
confirms this: **0 actionable**, with only four no-fix `orjson` advisories
remaining.

---

## 6. Performance verification

Measured with `scripts/benchmark.py` on this machine. Full table in
`PERFORMANCE_BENCHMARK_REPORT.md`.

| Metric | Value |
|:--|--:|
| `import main` before | 26.5 s |
| `import main` after | ~9.6–10.3 s |
| Feature engineering, 1 000 rows | 125.8 ms mean |
| Backtest, 1 000 rows | 357.5 ms mean |
| Council evaluation, 120 rows | 74.4 ms mean |
| Risk check | 0.005 ms mean |
| API health endpoint | 83.1 ms mean |
| RSS after import | 66.9 MB |
| Suite runtime (this run) | 45.48 s |

The startup improvement is the largest user-visible change and is reproduced by
`python -c "import main"`; it is not a synthetic micro-benchmark.

---

## 7. Functional verification

The following behaviours were exercised by the tests and/or manual commands:

| Behaviour | Verified by |
|:--|:--|
| API rejects missing/invalid auth | `test_monitoring_auth.py` |
| API rejects look-alike origins | `test_monitoring_auth.py` |
| API allows same-origin loopback | `test_monitoring_auth.py` |
| DB falls back to SQLite with empty URL | `test_db_layer_config.py` |
| Explicit DB config is authoritative | `test_db_layer_config.py` |
| Requirements have no duplicates/weak floors | `test_requirements_parse.py` |
| No secrets/artefacts tracked | `test_repository_hygiene.py` |
| Monitoring summary returns 200 | `test_monitoring_auth.py` (auth path exercises `/api/monitoring/summary`) |
| PostgreSQL summary compatibility | schema/DDL regression test + CI `test` job against TimescaleDB |
| Council/gate/risk/backtest unit behaviour | existing unit suite |
| Core modules import | `scripts/import_smoke.py` |
| Application starts | `import main` + smoke tests (separate) |

---

## 8. Not verified (be explicit)

| Item | Reason | Tracked in |
|:--|:--|:--|
| Docker Compose runtime startup | CI builds the image but does not boot the container | `REMAINING_ISSUES.md` §3 |
| Docker build on the local Windows machine | Docker CLI not installed; verified in CI instead | CI `docker` job |
| Live data feed reliability | Network-dependent; excluded by design | `TROUBLESHOOTING.md` |
| Dashboard browser rendering | No headless-browser harness | `REMAINING_ISSUES.md` §3 |
| Coverage percentage | Not measured in this pass | `REMAINING_ISSUES.md` §4 |

The Python 3.11 audit and the TimescaleDB integration are now verified in CI
(`security (3.11)` and `test` jobs respectively). No claim in this report relies
on an unverified item.

---

## 9. Reproduce

```bash
# 1. dependencies
pip install -r requirements.txt -r requirements-dev.txt

# 2. imports
python scripts/import_smoke.py

# 3. lint
ruff check .

# 4. tests
python -m pytest tests/ -q --tb=short --timeout=180 \
  --ignore=tests/test_monitor_startup_smoke.py \
  --ignore=tests/test_other_modes_smoke.py \
  --ignore=tests/test_trade_mode_smoke.py

# 5. dependency audit
python scripts/audit_dependencies.py -r requirements.txt -r requirements-dev.txt

# 6. benchmarks
python scripts/benchmark.py
```

---

## 10. Conclusion

Every gate is green: the test suite, lint, import smoke, dependency audit on
both Python 3.10 and 3.11, the TimescaleDB test run, and the Docker build. The
remaining unverified items are runtime behaviours that need a live environment
(container boot, browser rendering, network feeds) and are documented rather
than papered over. The code is ready to merge and tag.
