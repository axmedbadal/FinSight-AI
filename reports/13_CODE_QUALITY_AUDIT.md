# 13 — Code Quality Audit

**Date:** 2026-12-13
**Status:** **PARTIAL**

---

## 1. Gates

| Gate | Command | Result | Status |
|:--|:--|:--|:--:|
| Lint | `ruff check .` | All checks passed | PASS |
| Byte-compile | `python -m compileall -q finsight_ai monitoring_system scripts` | exit 0 | PASS |
| Entry compile | `python -m py_compile main.py` | exit 0 | PASS |
| Imports | `python scripts/import_smoke.py` | 20/20 core modules | PASS |
| Tests | `pytest` (3 smoke files excluded) | **676 passed, 59 warnings** | PASS |
| Type check | `mypy risk_manager.py order_executor.py backtester.py` | 306 errors (11 files incl. transitive) | **FAIL** |

Ruff is scoped deliberately (`E4`, `E7`, `E9`, `F`, line length 120) and pinned
in `pyproject.toml` so upstream default changes cannot break CI unexpectedly.

## 2. Type checking reality

`mypy.ini` is strict (`disallow_untyped_defs`, `warn_unreachable`, …), but the
codebase is not typed to that standard. A targeted run over three core modules
pulled in transitive modules and reported 306 errors, mostly:

- missing return annotations on large legacy methods,
- `Optional[Connection]` unions in `db_layer`,
- missing stubs for `asyncpg`.

Type checking is **not** a CI gate; no claim is made that the project is
type-clean. Options for v1.2.0: adopt mypy incrementally with a
`per-module` allowlist, or relax the config to a useful baseline.

## 3. Warnings (59)

The suite reports 59 warnings, all non-fatal:

| Source | Warning |
|:--|:--|
| `meta_labeler.py:196` | timezone-aware datetime → `datetime64` deprecation (50 warnings) |
| `pytorch_tabnet` | SciPy `spmatrix` deprecation, early-stopping notice |
| `transformers` | `torch.utils._pytree` deprecation |
| SWIG bindings | missing `__module__` |

None mask a test failure. They are tracked, with the meta-labeler warning the
highest-value cleanup.

## 4. Added regression tests (this pass)

| File | Tests | Guards |
|:--|:--:|:--|
| `tests/unit/test_council_agent_isolation.py` | 2 | agent exception vs abstention |
| `tests/unit/test_risk_manager_failclosed.py` | 15 | invalid portfolio/size/strength |
| `tests/unit/test_paper_accounting.py` | 7 | paper ledger + backtest metrics |
| `tests/unit/test_monitoring_runtime_fixes.py` | 2 | string timestamp handling |
| `tests/unit/test_backup_restore.py` | 5 | backup/restore + checksum |
| `tests/unit/test_order_executor.py` (extended) | +2 | rejection + no double slippage |
| `tests/unit/test_monitoring_schema.py` (extended) | +3 | alerts migration, tables |

Total: **36** added/extended tests (640 → 676).

All are deterministic and offline.

## 5. Structure notes

- 184 Python files, ~62 k LOC. Large legacy modules (`monitoring_api.py`,
  `backtester.py`, `ml_trainer.py`) carry most complexity.
- Entry points deliberately extend `sys.path` (documented `E402` ignore).
- `scripts/` now holds verification tooling (`audit_dependencies.py`,
  `import_smoke.py`, `benchmark.py`).

## 6. Conclusion

**PARTIAL.** Lint, compile, imports and the full test suite are green and are
enforced in CI. Static typing is configured but not clean and not enforced;
reporting it as passing would be false. This is the main code-quality debt.
