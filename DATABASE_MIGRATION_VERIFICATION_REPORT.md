# Database Migration Verification Report — SQLite to PostgreSQL / TimescaleDB

> **Status addendum (2026-12-30):** Database hardening commits `3678c21`, `cb5c3ff`, `cca8880`, and `8bbe2b0` retain the migration evidence below. Remote CI run `52819847738` on `8bbe2b0de91831d1e02e5f97b1b312c324dc4f79` passed `migration-integration` (job `163502516777`) with **53 migration unit tests**, **1 new encoded `DATABASE_URL` reserved-character credential integration test**, **17 plain PostgreSQL integration tests**, and **5 genuine TimescaleDB integration tests** against digest-pinned `timescale/timescaledb:2.32.3-pg16@sha256:753531ae62fe50d3c9c0820b495521fac46652da6b6f21de634ab081114a8f7b`. The earlier real-source rehearsal (19,769/19,769 rows, 15/15 tables, 6 genuine hypertables, idempotent rerun 0 duplicates) remains unchanged. Overall release verdict remains **NOT READY FOR RELEASE** for residual B4/B5/B6 risks documented in `V1_2_0_FINAL_RELEASE_DECISION.md`.

> **Status updated (2026-12-29):** Remote CI run `52504778296` for migration commit `b43f4a20ab74886539f38e98e17e6c007baa75fd` completed **success** across all 12 jobs, including `migration-integration` (plain PostgreSQL 16 plus genuine `timescale/timescaledb:latest-pg16`) and the full test matrix on Python 3.10 and 3.11.15. Local full pytest: **942 passed, 5 skipped**. Release verdict remains **NOT READY FOR RELEASE** overall; see `V1_2_0_FINAL_RELEASE_DECISION.md` for the reconciled blocker assessment.

**Date:** 2026-12-29
**Branch:** `v1.2.0-deps-ci-hardening` (draft PR #21 against `main`; not merged)
**Migration code commits:** `e9609fb`, `c7518af`, `cd9fc9f`, `c132df8`, `d90e8af`, `b43f4a2` (see §2)
**`main` / `origin/main`:** `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c` (unchanged)
**Release verdict:** **NOT READY FOR RELEASE** overall (see `V1_2_0_RELEASE_BLOCKER_REPORT.md`). This report covers the database migration workstream only.

---

## 1. Scope and result summary

The previous `migrate_to_postgres.py` and `migrate_to_timescaledb.py` scripts were replaced by a shared fail-closed engine (`migration_core.py`) with thin CLI wrappers. The engine inspects SQLite read-only, plans the destination schema against the application's real schema expectations, refuses incompatible existing schemas before writing data, copies rows in committed batches with an idempotency ledger, creates/verifies genuine TimescaleDB hypertables only where required and supported, and runs record-level verification after migration.

**Local verification executed (Windows, Python 3.10.7, psycopg2 2.9.10):**

- Migration unit tests: **53 passed** (`tests/unit/test_migration_core_unit.py`).
- Plain PostgreSQL integration tests against temporary PostgreSQL 12.2 databases: **17 passed** (`tests/integration/test_migration_postgres_integration.py`, 371.40 s).
- Full repository pytest (same command as CI, excluding the three smoke scripts CI excludes): **942 passed, 5 skipped, 8 warnings in 505.07 s**, exit 0 (after terminating an unrelated orphaned local `detect-secrets` scan that was starving the machine; first attempt hit the 120 s per-test timeout in an existing XGBoost test).
- `ruff check .`: **All checks passed**.
- `python -m compileall -q finsight_ai monitoring_system scripts` and `py_compile` of `migration_core.py`, `migrate_to_postgres.py`, `migrate_to_timescaledb.py`: **passed**.
- Bandit high-severity/high-confidence (`-lll -iii`): **no findings**.
- detect-secrets scan of the changed migration/test/workflow files: **0 findings**.
- Real source migration rehearsal (`data/monitoring.db` → isolated temporary PostgreSQL 12.2 database, created and dropped by the test harness): **exit 0**, **15/15 tables verified**, **19,769/19,769 rows migrated**, per-table SHA-256 digests matched, idempotent rerun inserted 0 rows and verified again (§6).

**Genuine TimescaleDB verification:** **Executed in remote CI run `52504778296` on commit `b43f4a20ab74886539f38e98e17e6c007baa75fd`** — job `migration-integration` (`162435482118`) succeeded, running all 5 genuine TimescaleDB integration tests against the `timescale/timescaledb:latest-pg16` service. The job verified extension availability/installation, genuine hypertable catalog entries and `timestamp` dimensions for all six mandatory hypertables, real chunks, excluded regular tables, dry-run no-write behavior, interrupted-migration resume, regular-table-to-hypertable conversion with `migrate_data`, application inserts after migration (serial IDs and `alerts.id` default), idempotent retry before application inserts, and fail-closed exit 7 for incompatible unique/PK constraints. The full `test` jobs on Python 3.10 and 3.11.15 also ran with `MIGRATION_REQUIRE_TIMESCALEDB=1` and passed. See §7.

**Not executed locally (honest gaps):**

- Local machine has plain PostgreSQL 12.2 only; no TimescaleDB extension, Docker or TimescaleDB daemon. Genuine TimescaleDB hypertable/extensions behavior cannot be executed locally and is covered by the remote CI `timescale/timescaledb:latest-pg16` service (§7).
- The three CI-excluded smoke scripts (`tests/test_monitor_startup_smoke.py`, `tests/test_other_modes_smoke.py`, `tests/test_trade_mode_smoke.py`) were not part of the local full-suite command; CI runs them through its separate `smoke-api` job.
- No production credentials, production database, or `data/monitoring.db` mutation were used. The repository's local `finsight` database was never targeted.

---

## 2. Git and file manifest

Migration-specific commits on top of the prior hardening head `4258ab4`:

| Commit | Summary |
|:--|:--|
| `e9609fb` | `fix: fail-closed verified SQLite migration to PostgreSQL and TimescaleDB` — shared engine, CLI wrappers, unit/integration tests, CI job |
| `c7518af` | `fix: use sha256 for derived names; surface migration CI failures as annotations` — Bandit B324 fix and CI diagnostics |
| `cd9fc9f` | `test: fix TimescaleDB fixture NULL value and avoid secret-scanner false positive` |
| `c132df8` | `test: accept pre-installed TimescaleDB extension in fresh CI databases` |
| `d90e8af` | `test: match literal backslash-n stored by TimescaleDB fixture` — fixes CI assertion mismatch between SQLite literal `\n` text and expected newline |
| `b43f4a2` | `test: retry TimescaleDB migration before inserting extra app rows` — runs idempotent retry before post-migration app writes, because verification intentionally reports destination-only rows as extra |

Files created/modified by the migration workstream (verified against `main`):

| File | Change |
|:--|:--|
| `migration_core.py` | New shared engine: introspection, schema planning, additive apply, batched transactional copy, ledger idempotency, TimescaleDB preflight/hypertables, verification, JSON report, CLI, secret redaction, UTC timestamp/digest canonicalization. |
| `migrate_to_postgres.py` | Rewritten as thin CLI wrapper calling `migration_core.cli_main("postgresql", ...)`. |
| `migrate_to_timescaledb.py` | Rewritten as thin CLI wrapper calling `migration_core.cli_main("timescaledb", ...)`. |
| `tests/unit/test_migration_core_unit.py` | 53 unit tests (CLI help/connection/config/source/data/exit codes, conversions, planning, TimescaleDB failure paths, secret redaction). |
| `tests/integration/conftest.py` | Isolated temporary PostgreSQL database fixtures and fail-closed `MIGRATION_REQUIRE_DATABASE` / `MIGRATION_REQUIRE_TIMESCALEDB` controls. |
| `tests/integration/migration_test_helpers.py` | SQLite fixture builders and PostgreSQL query/execute helpers. |
| `tests/integration/test_migration_postgres_integration.py` | 17 PostgreSQL integration tests (empty source, multiple tables, 1.5k/10k-row batches, NULL/Unicode/JSON/IDs, unexpected tables, incompatible schema, adaptations, interruption, failed batch atomicity, tampered data, duplicate IDs, changed source row, idempotency, TimescaleDB refusal on plain PostgreSQL). |
| `tests/integration/test_migration_timescale_integration.py` | 5 genuine TimescaleDB integration tests (extension/hypertable creation and verification, dry-run, resume, regular-table conversion, incompatible constraints). |
| `.github/workflows/ci.yml` | Compile check covers migration files; full `test` job requires migration DB/TimescaleDB; new `migration-integration` job runs unit tests, plain PostgreSQL 16 integration, and genuine TimescaleDB integration. |
| `DATABASE_MIGRATION_VERIFICATION_REPORT.md` | This report. |

No application source files (`finsight_ai/`, `monitoring_system/`, `db_layer.py`, etc.), dependency files, or unrelated reports were modified in this migration workstream. `ROADMAP.md` was left untouched.

---

## 3. Defects fixed

1. **Silent/skipped migration data.** The old scripts did not prove every SQLite user table and row was copied. The new engine migrates all user tables, ignores only SQLite internal tables (`sqlite_%`), auto-creates unknown tables from translated SQLite DDL, and fails closed on any unmigratable table/row.
2. **Schema drift from app expectations.** The old target definitions disagreed with what application writers/readers use. Fresh-target canonical schema now uses: `alerts.id` TEXT primary key with md5 default; `trade_performance.win_loss` INTEGER with legacy aliases `win -> win_loss`, `pnl -> pnl_percent`; `metrics.value` TEXT; metadata positions columns TEXT; JSON/JSONB, TIMESTAMP/TIMESTAMPTZ, BOOLEAN/INTEGER, SERIAL/INTEGER, INTERVAL/TEXT compatibility handled explicitly.
3. **No pre-write schema compatibility gate.** Incompatible existing destination column types are now rejected (exit 6) before any row or schema write; existing compatible type variants (e.g. `TIMESTAMP`, integer-backed booleans, `JSONB`, `INTERVAL`, wider PK) are adapted or detected without destructive DDL.
4. **Non-transactional/partial writes and duplicates.** Copy now uses committed per-batch transactions with `_finsight_migration_ledger` (`table_name,row_key,row_hash,source_db,migrated_at`). Failed batches roll back atomically; retries skip identical already-migrated rows; changed source rows conflict and refuse to overwrite; interrupted migrations leave only completed batches and resume cleanly.
5. **No post-migration verification.** Every table is now verified for source/destination counts, missing/extra/mismatched rows, duplicate IDs, NULL keys, ledger count/presence/mismatch, failed insertions, and canonical SHA-256 row digests; verification failure exits 10.
6. **Broken TimescaleDB handling.** Extension availability/installation is verified explicitly; only appropriate mandatory tables become hypertables (`metrics`, `system_health`, `risk_metrics`, `signal_performance`, `model_performance`, `paper_equity_history`); composite primary key `(id, timestamp)` keeps `SERIAL` default; pre-existing compatible non-empty regular tables convert with `migrate_data => TRUE`; mandatory hypertable creation or extension failures are fatal (exit 7), never warnings; incompatible unique/PK constraints fail closed before other writes. Plain PostgreSQL is reported as `genuine_timescaledb: false` and refuses TimescaleDB mode.
7. **CLI/secret handling.** `argparse --help` requires no database connection; `--dry-run` performs no writes; `--batch-size`, `--verify`, `--verbose`, `--json` supported; credentials come only from `DATABASE_URL` environment variable and are redacted from output/errors.
8. **Security/static-analysis issues introduced during implementation.** SHA-1 derived-name hashing was replaced by SHA-256 (Bandit B324); test fixtures avoid secret-scanner false positives.

---

## 4. Fail-closed exit codes and tested scenarios

| Exit code | Meaning | Tested scenario (test file / assertion) |
|---:|---|:--|
| 0 | Success, migration and verification passed | Positive unit/integration tests; real-source rehearsal and rerun |
| 2 | CLI/argument error | Invalid `--batch-size` rejected by argparse (`test_migration_core_unit.py::test_cli_invalid_batch_size_rejected_by_argparse`) |
| 3 | Configuration error | Missing `DATABASE_URL` (`test_cli_missing_database_url_is_config_error`) |
| 4 | Source error | Missing SQLite source (`test_cli_missing_sqlite_source_is_source_error`); duplicate source IDs without PK (`test_duplicate_ids_*`, `EXIT_DATA` variant) |
| 5 | Connection failure | Unreachable database + secret not echoed (`test_cli_connection_failure_exit_code_and_secret_redaction`) |
| 6 | Schema error | Incompatible existing destination column, no writes (`test_incompatible_existing_destination_column_fails_closed`) |
| 7 | TimescaleDB error | Missing extension dry-run/real (`test_missing_timescaledb_extension_fails_closed`, `test_missing_timescaledb_cli_exit_code`); hypertable creation failure rollback (`test_hypertable_creation_failure_is_fatal_and_rolls_back_schema`); TimescaleDB mode on plain PostgreSQL (`test_timescaledb_mode_refuses_plain_postgresql`); incompatible hypertable constraints (Timescale integration test) |
| 8 | Data conversion/conflict error | Invalid SQLite timestamp/NULL/duplicate IDs (`test_invalid_data_conversions_fail_closed`, `test_duplicate_ids_in_source_table_without_primary_key_fail_closed`); bad source timestamp batch (`test_adversarial_bad_source_value_fails_batch_closed`); changed source row after migration refuses overwrite (`test_changed_source_row_after_migration_fails_closed_without_overwrite`) |
| 9 | Batch failure | Injected trigger failure on second row of a batch rolls back entire batch; retry completes (`test_failed_batch_rolls_back_atomically_and_retry_completes`) |
| 10 | Verification failure | Tampering/missing row/mismatch/extra row (`test_downstream_tampering_and_count_mismatch_fail_verification`); duplicate destination IDs (`test_duplicate_destination_ids_fail_verification`) |
| 130 | Interrupted | `KeyboardInterrupt` mid-stream commits only completed batches; resume completes (`test_interrupted_migration_commits_only_completed_batches_and_resumes`, Timescale resume test) |

Additional verified failure behavior: incompatible existing schemas are rejected before creating other tables or the ledger; failed batches leave neither rows nor ledger rows for the failed batch; verification performs no destructive repair; source-row changes after migration never overwrite destination data.

---

## 5. Test execution details

### 5.1 Unit tests

`python -m pytest tests/unit/test_migration_core_unit.py -q --tb=short` → **53 passed** (14.94 s).

Coverage includes: `--help` with no database; connection failure exit 5 and password redaction; missing URL exit 3; missing source exit 4; invalid batch size argparse exit 2; duplicate source IDs; empty source; internal `sqlite_*` tables ignored; SQLite type translation; boolean parsing/rejection; canonical value transforms; timestamp UTC normalization; interval normalization; invalid conversions; `choose_io_kind` adaptations/rejections; schema planning canonical/source-only/unknown/aliases/composite PK/hypertable composite PK/SERIAL; missing TimescaleDB extension; mandatory hypertable creation failure and schema rollback; redaction of URL and password forms.

### 5.2 Plain PostgreSQL integration tests

`python -m pytest tests/integration/test_migration_postgres_integration.py -q --tb=short` against isolated temporary PostgreSQL 12.2 databases → **17 passed** (371.40 s).

Covered scenarios include: dry-run leaves no schema/rows then real run verifies; empty source; multiple tables with NULLs, Unicode/special characters, JSON metadata, preserved IDs, sequences and `alerts.id` default; 1,500-row and 10,050-row tables with configurable batch sizes; unknown/unexpected SQLite tables auto-created with indexes, FKs, translated types and BLOB handling; incompatible destination fails before writes; existing destination type adaptations (`TIMESTAMP`, integer booleans, `JSONB`, `INTERVAL`, `BOOLEAN win_loss`), PK addition and partial resume; interruption and resume; failed batch atomic rollback and retry; bad source value fails closed; downstream tampering/count mismatch and duplicate destination IDs fail verification; changed source row conflict without overwrite; full idempotent retry reports `already_migrated` with 0 inserted; TimescaleDB mode on plain PostgreSQL exits 7 without writes.

### 5.3 Full repository checks

- Local full pytest command (matching CI, smoke scripts excluded): **942 passed, 5 skipped, 8 warnings in 505.07 s**, exit 0.
- Remote CI run `52504778296` for `b43f4a20ab74886539f38e98e17e6c007baa75fd` completed **success** (updated `2026-12-29T11:04:45Z`) across all 12 jobs:
  - `lint` (`162435482697`), `typecheck` (`162435482518`), `compile` (`162435482617`), `sast` (`162435482656`), `security (3.10)` (`162435482517`), `security (3.11.15)` (`162435482550`), `smoke-api (3.10)` (`162435482610`), `smoke-api (3.11.15)` (`162435482700`), `docker` (`162438209437`) — all success.
  - `migration-integration` (`162435482118`) — success: migration unit tests, plain PostgreSQL 16 integration tests, and genuine TimescaleDB integration tests all passed.
  - `test (3.10)` (`162435482905`) and `test (3.11.15)` (`162435482568`) — success with `MIGRATION_REQUIRE_DATABASE=1` and `MIGRATION_REQUIRE_TIMESCALEDB=1`.
  - Earlier runs were red on test-assumption/fixture issues discovered only on the TimescaleDB CI service: run `52411527352` (`e9609fb`) failed SAST B324 (SHA-1) and the TimescaleDB fixture inserted NULL into a NOT NULL `metrics.value`; run `52412672534` (`c7518af`) hit the same fixture error; run `52417959572` (`c132df8`) hit a literal `\n` expectation mismatch in the `alerts` assertion; run `52420781721` (`d90e8af`) failed later in the TimescaleDB test because the idempotent retry ran after post-migration application inserts and verification correctly detected the extra destination rows (exit 10). Fixes: `c7518af` (SHA-256), `cd9fc9f` (fixture NULL + secret-scanner false positive), `d90e8af` (literal `\n` expectation), and `b43f4a2` (retry before application-only inserts). The verification failure after application-only inserts was expected fail-closed behavior, not a migration defect.

---

## 6. Real source (`data/monitoring.db`) migration evidence

Executed against a freshly created temporary PostgreSQL 12.2 database (unique name, dropped after the run; never the local `finsight` database). Command:

```text
python migrate_to_postgres.py --sqlite data/monitoring.db --batch-size 1000 --json
```

First run: exit **0**; mode `postgresql`; `genuine_timescaledb: false`; state `fresh -> already_migrated`; totals: **15 tables**, **19,769 source rows**, **19,769 inserted**, **0 already present**, **19,769 verified**; verification `ok: true`. Password was checked absent from stdout and stderr.

| Table | Source rows | Destination before | Destination after | Inserted | Batches | Missing | Mismatched | Extra | Duplicate IDs | Ledger rows | Digest match | Verified |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|:--:|:--:|
| `alerts` | 494 | 0 | 494 | 494 | 1 | 0 | 0 | 0 | 0 | 494 | yes | yes |
| `data_quality` | 4,696 | 0 | 4,696 | 4,696 | 5 | 0 | 0 | 0 | 0 | 4,696 | yes | yes |
| `metrics` | 376 | 0 | 376 | 376 | 1 | 0 | 0 | 0 | 0 | 376 | yes | yes |
| `model_performance` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | yes | yes |
| `paper_equity_history` | 6 | 0 | 6 | 6 | 1 | 0 | 0 | 0 | 0 | 6 | yes | yes |
| `paper_positions` | 1,682 | 0 | 1,682 | 1,682 | 2 | 0 | 0 | 0 | 0 | 1,682 | yes | yes |
| `paper_trades` | 3,363 | 0 | 3,363 | 3,363 | 4 | 0 | 0 | 0 | 0 | 3,363 | yes | yes |
| `performance_metrics` | 5,870 | 0 | 5,870 | 5,870 | 6 | 0 | 0 | 0 | 0 | 5,870 | yes | yes |
| `rejected_signals` | 558 | 0 | 558 | 558 | 1 | 0 | 0 | 0 | 0 | 558 | yes | yes |
| `risk_metrics` | 2,702 | 0 | 2,702 | 2,702 | 3 | 0 | 0 | 0 | 0 | 2,702 | yes | yes |
| `signal_performance` | 16 | 0 | 16 | 16 | 1 | 0 | 0 | 0 | 0 | 16 | yes | yes |
| `signal_validation_log` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | yes | yes |
| `slippage_log` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | yes | yes |
| `system_health` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | yes | yes |
| `trade_performance` | 6 | 0 | 6 | 6 | 1 | 0 | 0 | 0 | 0 | 6 | yes | yes |
| **Total** | **19,769** | **0** | **19,769** | **19,769** | | **0** | **0** | **0** | **0** | **19,769** | **15/15** | **15/15** |

Immediate rerun on the same temporary database: exit **0**; state `already_migrated -> already_migrated`; **0 inserted**, **19,769 already present**, all 15 tables verified with matching digests, no duplicates. Full SHA-256 source/destination digests per table were equal; selected examples: `alerts` `3a4b9ca4...930c53c`, `metrics` `c14b9424...47cee6a7`, `performance_metrics` `c558b63f...5749480a`, `trade_performance` `ae122996...34e6e1a`. Temporary database was dropped at the end of the rehearsal.

---

## 7. Genuine TimescaleDB evidence (remote CI)

**Execution:** GitHub Actions run `52504778296`, commit `b43f4a20ab74886539f38e98e17e6c007baa75fd`, job `migration-integration` (`162435482118`), step "Genuine TimescaleDB migration integration", service image `timescale/timescaledb:latest-pg16` on host port 5433. The job completed **success** with `MIGRATION_REQUIRE_DATABASE=1` and `MIGRATION_REQUIRE_TIMESCALEDB=1` (fail-closed: a missing extension or skipped tests would fail the job).

Five genuine TimescaleDB integration tests passed (`tests/integration/test_migration_timescale_integration.py`):

1. `test_timescaledb_dry_run_does_not_create_extension_or_tables` — dry-run made no extension/table writes and planned six mandatory hypertables while marking `alerts`, `rejected_signals`, `data_quality` as regular tables.
2. `test_genuine_timescaledb_migration_creates_and_verifies_hypertables` — migrated 15 rows across 9 tables (including Unicode/JSON/NULLs and literal backslash-`n` text), verified all tables with matching counts/digests/no extra rows, confirmed extension version, six genuine hypertables in `timescaledb_information.hypertables`, `timestamp` dimensions in `timescaledb_information.dimensions`, real chunks for `metrics`, excluded tables regular; confirmed serial sequence after migration (`new_id > 100`) and text `alerts.id` default; idempotent second run inserted 0 rows with `hypertables_created == []`; post-migration application inserts produced destination counts 4 (`metrics`) and 3 (`alerts`), which verification correctly detects as extra rows on any later migration run (fail-closed).
3. `test_timescaledb_interrupted_migration_resumes_cleanly` — interruption after one committed batch exited 130 with only 2 rows/ledger entries; resume inserted remaining 4 rows, verified all 6, and reported existing hypertable with none recreated.
4. `test_existing_compatible_regular_table_is_converted_to_hypertable` — pre-existing non-empty compatible regular `metrics` table converted to genuine hypertable preserving rows; source row already present was matched, missing row inserted, verification passed.
5. `test_existing_incompatible_hypertable_constraints_fail_closed_without_writes` — pre-existing table with PK lacking partition column failed with exit 7 before any other table/ledger writes; existing row untouched.

The same suite also ran inside the `test (3.10)` and `test (3.11.15)` jobs against the TimescaleDB service and passed. The `migration-integration` job separately ran the 17 plain-PostgreSQL integration tests against a plain `postgres:16` service, confirming the TimescaleDB mode refusal (exit 7) and non-TimescaleDB PostgreSQL path.

---

## 8. Remaining limitations

- Local execution used PostgreSQL 12.2 only; TimescaleDB behavior is evidenced only by the remote CI `timescale/timescaledb:latest-pg16` service (see §7). Do not read this report as local TimescaleDB proof.
- Migration is additive/fail-closed: existing destination tables with incompatible column types or unsupported constraints are rejected rather than altered or dropped; operators must resolve such schema differences manually before retrying. Legacy compatible types and extra columns with defaults are preserved.
- The engine does not delete, truncate, overwrite, or auto-repair existing destination rows. A source row changed after it was migrated is reported as a ledger conflict (exit 8) and requires explicit operator resolution.
- The `_finsight_migration_ledger` table is added to the destination database; backups/retention for it follow normal database policy.
- Batch sizes are configurable and tested up to 10,050 rows/table; very large production databases have not been load-tested for throughput or lock duration. Run during an appropriate maintenance window with backups.
- Foreign keys are applied after data copy and rolled back on failure; TimescaleDB hypertable conversion depends on extension behavior in the target image and fails closed if incompatible unique/PK constraints exist.
- The migration tooling does not start application services, does not validate application end-to-end behavior against the migrated database, and does not resolve the other v1.2.0 release blockers (readiness/liveness health semantics, residual dependency advisories, built-image audit, live feed/production calibration, release authorization).

---

## 9. Confirmations

- `main` and `origin/main` remain at `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c`; `main` was not modified.
- PR #21 remains open as a draft and was **not merged**.
- No tag, GitHub release, deployment, or production migration was created or executed.
- Work remained on `v1.2.0-deps-ci-hardening`; only migration code, migration tests, the CI migration job/check updates, and this report were committed/pushed.
- `ROADMAP.md` and unrelated files were left untouched.
- Release verdict remains **NOT READY FOR RELEASE**.
