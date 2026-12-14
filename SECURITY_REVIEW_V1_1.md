# Security Review — v1.1.0

**Date:** 2026-12-14
**Branch:** `v1.1.0-engineering`
**Code commit:** `ac224c6`
**Scope:** changed trading/risk/data modules, new tests, dependency audit, secret
patterns, monitoring authentication, and release-process exposure.
**Status:** no new secret exposure or auth bypass found in scope. Several
pre-existing design gaps remain open and are listed explicitly.

---

## 1. Commands and results

| Check | Command | Result |
|:--|:--|:--|
| Private key / cloud key / token patterns | `git grep` for private-key blocks, `AKIA…`, `xox…` | no matches |
| Hardcoded credential assignments | regex over `*.py`: `api_key/secret/password/token = '<12+ chars>'` | no matches |
| Monitoring auth regression | `python -m pytest tests/unit/test_monitoring_auth.py -q` | **6 passed** |
| Dependency audit | `python scripts/audit_dependencies.py` | **exit 0**, 0 actionable, 93 blocked (Python 3.10) |
| Ruff | `python -m ruff check .` | all checks passed |
| Import smoke | changed modules + paper engine | OK |

The working tree contains a git-ignored local `.env` with development
configuration. It was not read into or committed by this pass. If it ever held
a real credential that was shared, rotate it.

No Gitleaks, TruffleHog, Bandit or Semgrep executable is installed locally, and
there is no SAST/secret-scanning job in CI. The scans above are pattern checks,
not a substitute for a dedicated scanner. This is recorded as an open item.

---

## 2. Security-relevant changes reviewed

### 2.1 Risk and execution fail-closed

`TradingOrchestrator` previously swallowed risk-gate exceptions and could
continue to execution; malformed decisions could default to approved.
`OrderExecutor` also checked a placeholder size before applying the real one.

Now:

- exceptions deny execution and are logged;
- unknown decision shapes deny;
- a second check uses the actual quantity and price;
- engine failures produce `ERROR`/`REJECTED`, not a fill;
- no order is written when the ledger operation fails.

This is a safety property, but it is also security-relevant: a compromised or
buggy signal source cannot bypass the risk gate by causing an exception or
returning an unexpected object.

### 2.2 Data integrity

- Duplicate OHLCV timestamps are removed keeping the latest revision, preventing
  replayed bars from double-counting volume and skewing indicators.
- WebSocket clean closes back off instead of hot-looping, reducing a trivial
  denial-of-service/resource-exhaustion vector from an accepting-then-closing
  endpoint.
- Stale candles are not served beyond 2× the timeframe freshness limit.

### 2.3 Paper ledger

- Risk state is reconciled from the durable ledger after fills.
- Equity reads share one read-only calculation with snapshots.
- A failed insert rolls back the position/trade and leaves a clean ledger.

No new network listener, credential, shell invocation, deserialization of
untrusted data, or dynamic code execution was added.

---

## 3. Monitoring authentication — unchanged controls

The existing Flask API controls were re-reviewed, not redesigned:

- `/api/*` and `/admin/*` require a bearer token unless the request is a
  same-origin loopback browser request.
- The loopback bypass is disabled when `FINAPI_TOKEN` is set.
- Origin/Referer host matching is exact; substring tricks such as
  `localhost.evil` do not pass.
- Token comparison is constant-time.
- The generated token is not logged.
- CORS and Socket.IO allow-list origins are built from `FINAPI_PORT` (default
  5000); a random port is rejected by Engine.IO.
- The dashboard is a local research tool, not a multi-tenant service.

Open:

- **Socket.IO events are not token-authenticated.** Tokenless same-origin
  loopback mode is intentional, but a networked deployment needs a page-side
  token bootstrap and server-side event authorization.
- **No HTTP rate limiting.** Use a reverse proxy or Flask-Limiter before
  exposing the dashboard.

---

## 4. Dependency audit

On the supported Python 3.10.7 floor:

| Package | Blocked advisories | Situation |
|:--|--:|:--|
| `filelock` | 44 | patch requires Python ≥3.11 |
| `pillow` | 42 | patch `13.0.0` requires Python ≥3.11 |
| `orjson` | 4 | no patched release published |
| `soupsieve` | 3 | patch requires Python ≥3.11 |
| **Total** | **93** | **0 actionable** |

The CI audit runs on 3.10 and 3.11. Version markers install the patched
transitive releases on 3.11; only the four `orjson` advisories remain, with no
upstream fix. The project did not skip an installable fix.

Evidence: `reports/dependency_audit_v1_1_0.txt` (stdout summary from the same
run).

---

## 5. Test and fixture hygiene

- No test uses a real API key, exchange credential, account balance, or live
  order.
- Deterministic price/volume fixtures are generated locally.
- E2E tests force SQLite and clear `db_layer._sync_conn_map` so a developer's
  `DATABASE_URL` cannot redirect tests to a real database.
- Database failure tests inject SQLite triggers or a failing connection getter;
  they do not require network access.
- Browser tests run against a locally started Flask server on port 5000 and a
  local Chromium process. No external site is loaded.

The repository still contains analysis/validation scripts that spawn
subprocesses (`analyze_load.py`, `demo_main.py`, etc.). They are not part of the
trading path and were not changed. Review before packaging a server deployment.

---

## 6. Residual risk and open items

| ID | Item | Severity | Status |
|:--|:--|:--|:--|
| SEC-1 | Socket.IO connections/events are not token-authenticated | High for networked use | Open; local loopback only today |
| SEC-2 | No HTTP rate limiting | Medium | Open; use proxy or Flask-Limiter |
| SEC-3 | No SAST/secret-scanning CI job | Medium | Open; tools not installed locally |
| SEC-4 | Python 3.10 dependency advisories blocked by interpreter | Medium | Documented; recommend 3.11+ |
| SEC-5 | Docker runtime not exercised locally | Medium | CI image build only |
| SEC-6 | Local `.env` may contain a development secret | Low | Git-ignored; rotate if shared |
| SEC-7 | Dashboard is served with `allow_unsafe_werkzeug=True` in the dev entry point | Low | Local dev only; use a production WSGI server if exposed |

No security issue found in this pass is being hidden behind a "green" label.
The changed trading path is safer because it fails closed; the monitoring
surface still requires work before network exposure.

---

## 7. Verdict

- Secret exposure introduced by this pass: **none found**.
- Authentication regression: **none** in the existing 6-test suite.
- Fail-open execution: **fixed**.
- Dependency fixes available but not applied: **none**.
- Network hardening (Socket.IO auth, rate limiting, SAST): **still open**.

This is acceptable for a paper/research release used locally or behind a
trusted proxy. It is not a claim that the dashboard is hardened for direct
public exposure.
