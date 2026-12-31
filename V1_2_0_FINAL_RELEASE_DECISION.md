# FinSight AI v1.2.0 - Final Release Decision

**Decision date:** 2026-12-31
**Final verdict:** **NOT READY FOR RELEASE**

> Passing CI verifies the implemented software, regression tests, container
> configuration, and scanned build artifacts. It does **not** prove trading
> profitability, production market-feed reliability, calibrated production ML
> performance, remediation of unfixed OS/dependency advisories, or readiness
> for real-money trading. Real-money trading and live order execution remain
> disabled by project scope; paper-only fail-closed controls are preserved.
> No vulnerability was suppressed, no security gate was weakened, and no
> maintainer risk acceptance is claimed by this report.

---

## 1. Branch, commits, and PR status

| Item | Value |
|:--|:--|
| Working branch | `v1.2.0-deps-ci-hardening` (pushed to `origin/v1.2.0-deps-ci-hardening`) |
| B4/B5/B6 final investigation code/data commit | `975a5e611cd9d5d01c2afe313983cf6559032dc5` - adds B5 fault-injection/metrics harness tests and B6 extended ML validation matrix + 3 verified public datasets; no production trading logic changed |
| Prior implementation commit (B1-B7) | `3678c21c1469b8f8addb4d90f303501e55417d4e` |
| Packaging-tools / secret-scan fix commit | `cb5c3ffda14de3179a5f3e08dcf3bc48c1e28dc4` |
| Runtime-image packaging cleanup commit | `cca88804e6fbc2d6854dc0f7a7a0b352f8dc8fa3` |
| Runtime pip removal / builder dependency check commit | `8bbe2b0de91831d1e02e5f97b1b312c324dc4f79` |
| B4/B5/B6 hardening and real-history validation commit | `09dd56afbd3e4fad86741fe41d5f9a1d5b4eb7a3` |
| Prior documentation/report commit | `cb311d9bd5d03923799bc1e84c3d64212250a336` |
| Final release documents | B4/B5/B6 final reports + this decision on the same branch (report/docs-only commit after `975a5e611cd9d5d01c2afe313983cf6559032dc5`) |
| `main` / `origin/main` | `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c` (unchanged; not modified) |
| Draft PR | #21 - open, `draft: true`, `merged: false`, base `main`; not marked ready and not merged |
| Tags / releases / deployments | No `v1.2.0` tag, GitHub release, production deployment, or real-money trading enabled |

Only `origin/v1.2.0-deps-ci-hardening` was pushed. No force-push was used.
Trading strategies, signals, position sizing, risk calculations, and production
model logic were not modified. The B5/B6 modules are research/diagnostic code
and are not wired into the live trading path.

---

## 2. Latest CI and verification evidence

### 2.1 Final code/CI verification run

**GitHub Actions run `53027675720`** ([run URL](https://github.com/axmedbadal/FinSight-AI/actions/runs/53027675720)) on commit
`975a5e611cd9d5d01c2afe313983cf6559032dc5`:

- Event: `pull_request`; status: **success (12/12 jobs; run completed 2026-12-31T20:01:20Z)**
- Job matrix: **12/12 jobs succeeded**: `lint`, `typecheck`, `compile`, `sast`,
  `security (3.10)`, `security (3.11.18)`, `smoke-api (3.10)`,
  `smoke-api (3.11.18)`, `test (3.10)`, `test (3.11.18)`,
  `migration-integration`, `docker`.
- Test jobs: `1041 passed, 6 skipped` on Python 3.10 and `1041 passed, 6 skipped` on
  Python 3.11.18 (expected 10 new tests over the prior 1031: 3 B5 + 7 B6).
- `smoke-api`: `33 passed, 2 skipped` on both interpreters.
- `security`: both dependency audit gates passed; **0 actionable** advisories
  on 3.10 and 3.11.18; blocked advisories reported, not suppressed. Artifacts:
  `pip-audit-report-3.10`, `pip-audit-report-3.11.18`.
- `sast`: Bandit high/high clean; detect-secrets **0 files with findings**
  (new files targeted local scan also 0 findings).
- `migration-integration`: 53 migration unit + 1 encoded `DATABASE_URL` +
  17 plain PostgreSQL + 5 genuine TimescaleDB integration tests passed.
- `docker`: rebuilt with pinned
  `python:3.11.18-slim-trixie@sha256:460ebf...`; health/readiness, non-root uid
  `10001`, DB outage fail-closed, recovery, Trivy full audit + fixable gate,
  built-image package assertions passed; Trivy artifact
  ``trivy-image-audit` (artifact ID `18356961584`)` reports Python package findings 0 and Debian 13.8 OS
  **66 HIGH, 0 CRITICAL, all unfixed** (same 25 packages / 20 CVEs investigated
  in `B4_FINAL_REMEDIATION_REPORT.md`).

Local verification for the new code (Python 3.10.7, 2026-12-31): full local
suite **1051 passed, 11 skipped in 378.26 s**; targeted B5+B6 suite **122
passed in 7.37 s** (8.72 s on an earlier run); B5 metrics command passed 5/5
simulated scenarios + loopback probe (first LIVE 0.125 s on final rerun; 0.109 s
earlier); B6 matrix command completed 4 datasets / 24 model evaluations with
metrics unchanged across reruns; `ruff check .` passed; `compileall` passed;
`git diff --check` clean. An initial full local run while other checks were
running concurrently had one timing-sensitive sentiment performance test fail
(7.17 s vs 5 s limit); it passed in 1.82 s in isolation and the clean full
rerun above passed all tests.

### 2.2 Prior CI history (retained for auditability)

| Run | Commit | Result | Notes |
|:--|:--|:--|:--|
| `52740343989` | `3678c21` | failure (2 jobs) | `sast` 5 detect-secrets false positives; `docker` fixable Trivy Python findings in packaging tools. Fixed in later commits. |
| `52745686833` | `cb5c3ff` | failure (1 job) | Remaining system setuptools 70.3.0 finding. Fixed in `cca8880`. |
| `52748828935` | `cca8880` | failure (1 job) | Remaining pip-vendored setuptools metadata finding. Fixed in `8bbe2b0`. |
| `52819847738` | `8bbe2b0` | success (12/12) | Python 3.11.15/bookworm; 1018 passed, 6 skipped; Debian OS 90 unfixed (88 HIGH, 2 CRITICAL). |
| `52970322759` | `09dd56a` | success (12/12) | Python 3.11.18/trixie; 1031 passed, 6 skipped; Python package findings 0; Debian OS 66 HIGH, 0 CRITICAL, unfixed. |
| `53014567954` | `cb311d9` | success (12/12) | Prior documentation-only commit on the same branch; 1031 passed, 6 skipped on both interpreters. |
| `53027675720` | `975a5e611cd9d5d01c2afe313983cf6559032dc5` | success (12/12) | Final B5/B6 investigation code/data on branch; reports added in subsequent docs-only commit on same branch; see section 2.1. |

Earlier database migration baseline (unchanged): CI run `52504778296` on
`b43f4a20ab74886539f38e98e17e6c007baa75fd` completed 12/12 success with
19,769/19,769 rows verified, six genuine TimescaleDB hypertables, and idempotent
rerun with 0 duplicates. See `DATABASE_MIGRATION_VERIFICATION_REPORT.md`.

---

## 3. Blocker status B1-B7

| ID | Blocker | Status | Summary evidence | Remaining limitation |
|:--|:--|:--|:--|:--|
| B1 | Dockerfile healthcheck endpoint and runtime health verification | **RESOLVED** | `HEALTHCHECK` and compose healthcheck target `/readyz`; CI verifies healthy, DB-outage unhealthy, recovery healthy plus `/healthz` 200 liveness. | Docker verification is remote CI only (no local Docker engine). |
| B2 | Readiness split and no silent SQLite fallback in PostgreSQL mode | **RESOLVED** | `/readyz` 200/503 sanitized readiness; `/healthz` liveness; explicit backend selection; PG outage raises sanitized `DatabaseUnavailableError` and never creates/falls back to SQLite; paper execution re-raises DB failure (fail-closed); 29 unit tests + full suite + CI outage check. | Local SQLite remains explicit local-development default; production/compose requires PostgreSQL. |
| B3 | Secure full `DATABASE_URL` and reserved-character credential handling | **RESOLVED** | Structured `DB_*` env builds percent-encoded DSN; reserved characters (`@`, `:`, `/`, `#`, `%`, Unicode) and malformed URLs tested; errors redact credentials; docs recommend structured production config; CI connects with encoded reserved-character credential. | Operators must supply secrets via environment/secret injection; no secret-manager integration bundled. |
| B4 | Dependency audits, base/CI refresh, advisory handling | **NOT CLOSED - RESIDUAL RISK OPEN** | Base digest-pinned `python:3.11.18-slim-trixie`; CI 3.10 + 3.11.18; lightgbm removed; packaging tools cleaned; Python image findings **0**; pip-audit **0 actionable** on both; Debian OS 66 HIGH / 0 CRITICAL all unfixed. Final investigation: 66 findings = **25 binary packages / 20 unique CVEs**; installed packages equal newest trixie/trixie-security versions (Dockerfile already apt-upgrades); no safe apt/digest refresh eliminates any; Pillow 13.0.0 CVE-2026-137940 has **no fixed release** (13.1.0 not published; required directly + via matplotlib); Python 3.10 has 96 blocked advisories (94 require Python >=3.11, 2 no-fix). Proposed policy in `SECURITY.md` is **not approved**. See `B4_FINAL_REMEDIATION_REPORT.md`. | Maintainers must explicitly decide/accept residual OS/Pillow/Python 3.10 risks or wait for fixes; proposed policy unapproved; local Docker/Trivy unavailable. |
| B5 | Public market-data connectivity, parsing, stale/invalid data, REST fallback, recovery | **PARTIALLY RESOLVED - RESIDUAL RISK OPEN** | Retained fail-closed hardening + 79 existing mocked tests; added deterministic fault-injection/metrics harness `market_data_resilience.py` + CLI + 3 tests: 5/5 simulated scenarios pass (900 s virtual outage -> 19 failed attempts, backoff capped 60 s, restore-to-recovery 3.0 s, no LIVE during outage; malformed burst -> DEGRADED in 2.0 s, LIVE in 1.0 s after valid; stale/future rejected; REST fallback DEGRADED 150 ms / STALE 480 ms; 429/503 retry waits [1,2] s, persistent 429 exhausts; signal gate rejects stale -> HOLD); loopback WS probe passed (3 attempts, first LIVE 0.109 s) with explicit `production_evidence: false` on all simulated/loopback evidence. See `B5_FINAL_RELIABILITY_REPORT.md`. | No real-network soak/fault injection, production latency percentiles, uptime/SLA, rate-limit-under-load or vendor outage drill; loopback uses simulated payloads on 127.0.0.1; earlier optional live probe (2026-12-29, 3 passed 12.60 s) is connectivity-only, not rerun; no monitoring/SLA sign-off or maintainer risk acceptance. |
| B6 | Historical data quality, leak-free splitting, calibration, regime metrics, realistic cost-aware OOS backtests, stronger baselines/multi-symbol validation | **PARTIALLY RESOLVED - RESIDUAL RISK OPEN** | Standalone `ml_validation.py` + `ml_validation_extended.py` + runners; 40 tests (33 + 7); tracked 4 verified public datasets (BTCUSDT 2024/2025, ETHUSDT 2025, SOLUSDT 2025; all manifest SHA matches; 1h spot); identical chronological folds across 6 models per dataset; **24 evaluations, 0 accepted** by predefined OOS criteria; **max BSS 0.00739** (still <0.01) and all fail baseline-cost gate; BTCUSDT 2025 logistic BSS 0.00066/VOLATILE -0.00181; SOL all models negative BSS; cost-aware SMA baseline realistic mean returns **-37.45% / -37.91% / -47.82% / -53.64%** (elevated -67.88% to -84.68%; zero-cost mixed); all outputs `profitability_claim: false`, `production_model_approved: false`, `HOLD`. See `B6_FINAL_ML_VALIDATION_REPORT.md`. | No accepted model/production model version/calibration sign-off; weak/unstable skill, especially VOLATILE; limited universe/period/timeframe/features; cost assumptions not live fills; 99%+ near-threshold probabilities on prior logistic study; no profitability claim. |
| B7 | Non-root runtime, minimal runtime deps, pinned base/database digests, secure container config | **RESOLVED** | Multi-stage image pinned by digest to `python:3.11.18-slim-trixie`; runtime non-root uid/gid `10001`, minimal runtime libs, no gcc, system packaging tools/ensurepip and runtime pip removed; TimescaleDB pinned to `2.32.3-pg16` by digest; compose uses `cap_drop: ALL`, `no-new-privileges`, `init: true`, tmpfs `/tmp`, named volumes; CI verifies uid `10001` and absence of gcc. | Root filesystem intentionally writable because `/api/settings` atomically rewrites `/app/config.json`; Docker verification remote CI only. |

---

## 4. Security and dependency audit summary

- **Bandit:** high/high clean in CI `sast`; local high-severity gate clean
  (pre-existing Low B311/B110 remain in an unfiltered local scan).
- **detect-secrets:** clean in CI `sast` (0 findings); new files/manifests
  targeted local scan 0 findings. Full-repo local scan previously hung and was
  terminated; CI is authoritative.
- **pip-audit (CI authoritative, latest run `53027675720`):**
  - Python 3.10: 294 resolved dependencies, **0 actionable**, 96 blocked
    (94 patched releases require Python >= 3.11; 2 no-fix: `pillow`
    CVE-2026-137940 and `bleach` GHSA-g75f-g53v-794x): filelock 44, pillow 43,
    tornado 4, soupsieve 3, transformers 1, bleach 1.
  - Python 3.11.18: 291 resolved dependencies, **0 actionable**, 1 blocked
    (`pillow 13.0.0`, CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9, no fixed release;
    Pillow 13.1.0 not published as of 2026-12-31).
- **Trivy built image (`v0.77.0`, HIGH/CRITICAL):**
  - Python packages: **0 findings**.
  - Debian 13.8 OS: **66 HIGH, 0 CRITICAL, all unfixed**; complete
    investigation in `B4_FINAL_REMEDIATION_REPORT.md`: 25 binary packages /
    20 unique CVEs; Debian tracker marks trixie no-dsa/postponed/unfixed;
    installed versions already match newest trixie/trixie-security; no
    backports/proposed-updates fix; fixes only in forky/sid for some CVEs and
    not even there for 3 krb5 + 2 sqlite CVEs. Findings are visible in
    `trivy-image-audit`; fixable gate still fails on any fixable HIGH/CRITICAL.
  - Prior history: Debian 12.15 on `8bbe2b0` had 90 unfixed (88 HIGH, 2
    CRITICAL); base refresh to trixie reduced count to 66 HIGH/0 CRITICAL but
    does not eliminate unfixed risk.
- **Secret handling:** no credentials, tokens, private keys, or credentialed
  connection strings printed in responses/logs/reports; errors redact
  credentials; `.env` was not read or committed.
- **Proposed security policy:** `SECURITY.md` proposes Python 3.11.18 production
  interpreter, Python 3.10 compatibility-only (not production), monthly/7-day
  base refresh cadence, pip-audit per CI run, visible unfixed advisories, and
  no automatic risk acceptance. **Not approved by maintainers.**

---

## 5. Final B5/B6 evidence summary

- **B5:** deterministic virtual-clock fault injection (5/5 pass) + local
  loopback WebSocket transport probe (pass), explicitly labelled
  `production_evidence: false`; production soak/SLA evidence remains absent.
  See `B5_FINAL_RELIABILITY_REPORT.md` for exact latency/recovery metrics.
- **B6:** four verified public datasets, six baselines/models on identical
  chronological folds, predefined acceptance criteria, **0/24 accepted**,
  VOLATILE unstable, realistic costs deeply negative; research-only HOLD.
  See `B6_FINAL_ML_VALIDATION_REPORT.md` for metrics and rejection reasons.
- **B4:** 66 Debian findings are unfixed in Debian trixie with no safe update;
  Pillow no-fix; Python 3.10 blocked; policy/risk acceptance missing. See
  `B4_FINAL_REMEDIATION_REPORT.md`.

---

## 6. Remaining release blockers and exact closure actions

Release remains **NOT READY FOR RELEASE** until all items below are resolved or
explicitly accepted by maintainers with recorded decisions:

1. **B4 - Debian OS unfixed advisories (66 HIGH, 25 packages, 20 CVEs):**
   - Preferred: wait for Debian trixie/trixie-security fixed packages, refresh
     the base digest deliberately, rebuild and run full CI/Trivy (both full
     audit and fixable gate), verify reduction and record new artifact/digest.
   - If releasing earlier: written, time-bound maintainer risk acceptance for
     the exact 66 findings (or documented subset after threat analysis and
     compensating controls), with owner and review date; no Trivy suppression
     or gate weakening.
2. **B4 - Pillow CVE-2026-137940:** monitor for Pillow 13.1.0+; on release
   update `requirements.txt`, rebuild/scan/test; until then record explicit
   time-bound maintainer risk decision for the visible no-fix advisory; never
   suppress.
3. **B4 - Python 3.10 (96 blocked advisories) and policy:** maintainers approve
   or revise `SECURITY.md`; recommended make Python 3.11.18 (or validated later
   3.11+ patch) the production interpreter and drop 3.10 or mark it
   compatibility-only; if retaining 3.10, document explicit risk acceptance for
   the exact advisory set and never deploy 3.10 to production. Assign policy
   ownership and refresh cadence.
4. **B5 - Production market-data reliability:** approve and run a read-only/
   paper/testnet production-like soak and fault-injection plan with predefined
   latency/recovery/stale-data targets covering prolonged disconnect, malformed
   frames, 429/5xx, stale/future data, REST fallback, and recovery; record
   metrics/artifacts; operationalize monitoring/alerting/runbook. If not done
   before release, documented time-bound maintainer acceptance of the residual
   gap with paper-only/monitoring compensating controls. Keep fail-closed
   behavior.
5. **B6 - ML validation:** reject all current research models; keep HOLD and no
   production ML model/version in v1.2.0 unless a separately approved research
   program produces a model passing predefined OOS acceptance criteria
   (including VOLATILE and realistic costs) across broader verified data with
   independent review and separate production approval. Otherwise maintainers
   document that v1.2.0 ships without production ML. No profitability claim is
   made.
6. **Environmental verification gap:** Docker/TimescaleDB runtime and image
   scans verified only in remote GitHub Actions (no local Docker engine);
   authoritative CI remains required.
7. **PR/release governance:** PR #21 remains draft/unmerged; marking ready,
   merging, tagging, releasing, deploying, or enabling live/real-money trading
   requires separate explicit authorization.

---

## 7. Final decision

**NOT READY FOR RELEASE.** Engineering blockers B1, B2, B3, and B7 are resolved
with local and remote CI evidence. B4, B5, and B6 have substantive implemented
controls, passing tests, and improved reproducible evidence (final Debian/
Pillow/Python 3.10 investigation; deterministic measurable feed fault-injection
harness; multi-symbol/additional-period ML validation matrix with predefined
rejection criteria and cost sensitivity), but each retains unresolved residual
risk and missing production evidence or maintainer decisions. All tested B6
models are rejected and remain on HOLD; B5 has no production soak/SLA evidence;
B4 has 66 unfixed Debian findings, an unreleased-fix Pillow CVE, and an
unapproved Python support policy with 96 blocked 3.10 advisories.

No tag, GitHub release, production deployment, PR merge, or real-money trading
is authorized by this report. CI passing does not imply production readiness.
