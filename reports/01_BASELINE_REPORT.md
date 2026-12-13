# 01 — Baseline Audit

**Date:** 2026-12-13
**Branch:** `v1.1.0-engineering` (from `origin/main` @ `856b07b`)
**Scope:** pre-change baseline for the v1.1.0 engineering pass

---

## Status: **PASS**

The repository was in a releasable state before this pass. The baseline was
measured, not assumed; every number below comes from this machine.

---

## 1. Environment

| Property | Value |
|:--|:--|
| OS | Windows 10 (10.0.19045) |
| Python | 3.10.7 |
| Flask | 3.0.1 |
| pandas | 2.0.3 |
| NumPy | 1.26.4 |
| scikit-learn | 1.7.2 |
| Torch | 2.2.2+cpu |
| Browser tooling | Playwright + Chromium (installed) |
| Docker CLI | **not installed locally** |

## 2. Baseline checks

| Check | Command | Result | Status |
|:--|:--|:--|:--:|
| Test suite | `pytest tests/ -q` (3 smoke files excluded) | **640 passed, 59 warnings in 224.22s** | PASS |
| Lint | `ruff check .` | All checks passed | PASS |
| Import smoke | `python scripts/import_smoke.py` | 20/20 core modules | PASS |
| Git state | `git status` | clean tree at tag `v1.0.0` | PASS |

The 3 excluded smoke files are `test_monitor_startup_smoke.py`,
`test_other_modes_smoke.py`, and `test_trade_mode_smoke.py`. They are
long-running process-level tests and are covered by the dedicated CI
`smoke-api` job.

## 3. Repository scale (baseline)

| Metric | Value |
|:--|--:|
| Python files (excl. caches/venv) | 184 |
| Lines of Python | ~62,037 |
| Test files | 48 |
| HTTP routes in `monitoring_api.py` | 58 |

## 4. What the baseline did *not* cover

The suite was green but several defects only appeared at runtime. A live
dashboard boot (isolated SQLite, port 5077) exposed:

1. `SignalMonitor` compared ISO **strings** to `datetime` → repeated
   `'>' not supported between str and datetime` errors.
2. `component_integrations` queried `COALESCE(realized_pnl, pnl, 0)` against a
   schema that has only one of those columns → `no such column: pnl`.
3. `signal_replay_validator` shared a SQLite connection across threads →
   `SQLite objects created in a thread can only be used in that same thread`.
4. `DatabaseWriterQueue` closed a shared cached connection → `database is locked`.

These are the reason the v1.1.0 pass extended verification beyond "tests pass".

## 5. Conclusion

Baseline is **PASS**. The suite, lint, and import smoke were all green, and no
uncommitted user work was overwritten. Runtime verification was the gap, and
that gap is addressed in reports 07, 09, 11 and 20.
