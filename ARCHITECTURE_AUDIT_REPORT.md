# Architecture Audit Report

**Date:** 2026-12-11
**Scope:** the tracked Python codebase on branch `engineering/completion-pass`
**Method:** static reading of the repository, import-graph inspection
(`python -X importtime`), lint/compile checks, and the measured benchmarks in
`PERFORMANCE_BENCHMARK_REPORT.md`. No architectural claims below are inferred
from filenames alone; each is tied to code that was read.

---

## 1. Summary

FinSight AI is a **modular monolith**. One process runs ingestion, feature
engineering, the 15-agent council, the integrity gate, risk, paper execution,
persistence and a Flask dashboard. The layering is real and mostly respected:
modules exchange data through dataclasses and dictionaries rather than reaching
into each other's internals.

The architecture is sound for a research/paper-trading platform. Its main risks
are **size and coupling in a few hub modules**, not correctness. There is no
live-trading path, no distributed component, and no hidden network side effect
during council evaluation.

| Dimension | Assessment |
|:--|:--|
| Layering | Good — clear ingestion → features → council → gate → risk → execution → persistence → presentation |
| Coupling | Mixed — good at the edges, high in `main.py`/`signal_generator.py` |
| Cohesion | Good within modules; several "hub" modules do too much |
| Fail-closed safety | Good — gate and risk reject on exception |
| Test coverage shape | Broad; thin on end-to-end and on the dashboard JS |
| Startup cost | Improved from ~26.5 s to ~10 s by lazy imports |
| Deployment | Single process + optional TimescaleDB; Docker Compose provided |

---

## 2. Verified component map

| Layer | Files | Notes |
|:--|:--|:--|
| Entry | `main.py` (1838 lines), `admin.py`, `demo_main.py` | `main.py` is the largest entry point and orchestrates every mode |
| Ingestion | `data_collector.py` (1921), `ws_streamer.py`, `feed_health.py`, `slippage_model.py` | `data_collector` is the second-largest module |
| Features | `feature_engineer.py`, `signal_preprocessor.py`, `regime_detector.py` | Pure-ish transforms; no I/O during calculation |
| Council | `council_v2.py`, `hierarchical_consensus_manager.py`, `dynamic_committee_weights.py`, `ensemble_diversity_tracker.py` | Agents return `(signal, confidence)`; failing agents degrade to neutral |
| Gate | `signal_integrity_gate.py`, `meta_labeler.py`, `alpha_filters.py`, `conformal_prediction.py` | Fail-closed |
| ML | `ml_trainer.py` (1481), `heterogeneous_ensemble.py`, `shap_explainer.py`, `probation_manager.py` | Heavy torch import isolated behind lazy imports |
| Risk | `risk_manager.py` (1311), `circuit_breakers.py`, `correlation_manager.py`, `portfolio_optimizer.py` | Fail-closed; limits are explicit |
| Execution | `order_executor.py`, `monitoring_system/execution_engine.py` | Simulated fills only |
| Persistence | `db_layer.py` (704), `migrate_to_*.py` | Backend abstraction + sync/async bridges |
| Presentation | `monitoring_system/` | Flask + Socket.IO + static dashboard |
| Ops | `logging_config.py`, `adaptive_retraining.py` (1665), `scripts/` | Retraining and audits |

---

## 3. Findings

### 3.1 Strengths

1. **Mandatory integrity gate.** A signal cannot reach the risk engine without
   passing freshness, regime, meta-label, stability and expiry checks. Exceptions
   reject rather than approve. This is the right default for a trading system.
2. **Single database abstraction.** `db_layer.DatabaseManager` centralises
   backend selection. The empty-`DATABASE_URL` fallback (fixed in this pass)
   removes a startup cliff.
3. **Explicit configuration schema.** `config_schema.FinSightConfig` (Pydantic)
   validates the universe, timeframes and risk fields at load time, so invalid
   config fails before any work starts.
4. **Lazy heavy imports.** `backtester`, `main` and `signal_generator` no longer
   import torch/Matplotlib at module load. Measured `import main` fell from
   26.5 s to ~10 s.
5. **Paper-only execution.** There is no exchange order-placement code path,
   which is the correct scope for an open research release.

### 3.2 Risks and technical debt

| Severity | Finding | Evidence | Recommendation |
|:--|:--|:--|:--|
| Medium | **Hub modules are too large.** `main.py` (1838), `data_collector.py` (1921), `signal_generator.py` (1832), `adaptive_retraining.py` (1665) each mix several responsibilities. | line counts | Extract CLI dispatch, per-mode runners and provider adapters into packages with explicit interfaces. |
| Medium | **`api_integration_validation.py` is 3236 lines** and appears to be a standalone validation suite, not production code. | line count, module docstring | Move under `tests/` or `scripts/` so the production surface is obvious. |
| Medium | **Duplicate validation entry points.** `focused_validation.py` (1029), `validation_test_suite.py` (806) and `api_integration_validation.py` overlap. | module docs | Consolidate into one harness; keep one canonical path. |
| Low–Medium | **`signal_generator.py` still imports sklearn/ccxt eagerly**, which dominates the remaining ~10 s startup. | `-X importtime` | Move provider/ML imports behind the call sites; cache the feature scaler. |
| Low | **Two execution paths** (`order_executor.py` and `monitoring_system/execution_engine.py`). | code | Document which is authoritative; converge or wrap both behind one interface. |
| Low | **Dictionary-based signal payloads** between gate/risk/execution. | code | Introduce typed dataclasses at the boundaries to catch key drift. |
| Low | **Dashboard is static HTML/JS without a frontend test harness.** | `monitoring_system/static/` | Add at least an API-contract test per view; the Python API is already covered. |
| Low | **Thread-based background work** (dashboard thread, listeners) is hard to observe. | `main._start_dashboard`, `monitoring_api` listeners | Emit structured lifecycle logs and expose readiness in `/api/monitoring/system-health` (already partially done). |

### 3.3 Coupling observed

- `main.py` imports nearly every subsystem at module scope (with try/except
  guards). This is acceptable for a CLI entry point but makes it hard to test a
  single mode in isolation.
- `signal_generator.py` imports the council, feature engineering, news, whale
  tracking and calibration. It is the de-facto integration layer.
- `monitoring_system/monitoring_api.py` reaches into `db_layer` and the paper
  execution engine directly. A thin service layer would make the API testable
  without the database.

None of these coupling points leak secrets or bypass safety checks.

---

## 4. Runtime and process model

- One process, one asyncio loop for the orchestrator, one daemon thread for the
  Flask/Socket.IO server.
- Background monitoring is disabled by default in `config.json`
  (`monitoring.background_monitoring_enabled: false`), so a fresh clone does not
  silently start network polling.
- No Celery, Redis, or external queue. This keeps local setup trivial and limits
  horizontal scalability, which is acceptable for the stated scope.

---

## 5. Security-relevant architecture observations

- API authentication is centralised in a single `before_request` hook; this is
  the correct place. The previous substring origin check was a real bypass and
  is now fixed and regression-tested.
- Static assets are served from a fixed directory; report file serving is
  path-confined (verified in code).
- The paper webhook accepts JSON and executes **simulated** fills only.
- Secrets are read from environment variables and never written to
  `config.json`.

---

## 6. Recommendations, prioritised

1. **Split the four hub modules** (`main`, `data_collector`, `signal_generator`,
   `adaptive_retraining`) into packages. Highest long-term maintainability win.
2. **Relocate validation scripts** out of the production root and delete
   duplicates so contributors know which harness is canonical.
3. **Finish the startup optimisation**: lazy-import ccxt/sklearn in
   `signal_generator` and measure again.
4. **Add one end-to-end test** for council → gate → risk → paper ledger with a
   mocked feed.
5. **Type the signal boundary** with dataclasses to prevent silent key drift.

None of these block a release candidate. They are the architecture backlog, not
defects.
