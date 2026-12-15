# 10 — Security Audit

**Date:** 2026-12-13
**Status:** **PARTIAL** (application controls PASS; two known gaps)

This updates `SECURITY_AUDIT_REPORT.md` (2026-12-11) with the v1.1.0 pass.

---

## 1. Controls verified

| Control | Implementation | Status |
|:--|:--|:--:|
| Bearer token on `/api/*` and `/admin/*` | `@app.before_request` | PASS |
| Constant-time token compare | `secrets.compare_digest` | PASS |
| Exact-origin/loopback allowance | Parsed host equality, not substring | PASS |
| Loopback bypass disabled when `FINAPI_TOKEN` set | `_TOKEN_FROM_ENV` guard | PASS |
| CORS restricted | `CORS(app, origins=_ALLOWED_ORIGINS)` | PASS |
| Socket.IO origin restriction | `cors_allowed_origins=_ALLOWED_ORIGINS` | PASS |
| Secret key handling | env first, random per-process fallback | PASS |
| No token material logging | review | PASS |
| Dependency audit in CI | `scripts/audit_dependencies.py`, Python 3.10 + 3.11 | PASS |
| Secret scanning / push protection | GitHub repository settings | PASS (remote) |
| **Socket.IO event authentication** | none — no token check on connect | **FAIL** |
| **HTTP rate limiting** | none | **FAIL** |
| Admin guard includes `/admin/` | `before_request` covers both prefixes | PASS |

## 2. Fix verified in this pass

### SEC-F1 — `/admin/*` guard coverage
The authentication check previously covered `/api/` only. It now covers both
`/api/` and `/admin/`, so administrative routes (e.g. dashboard swap) cannot be
reached unauthenticated when a token is configured.

### SEC-F2 — Lookalike-origin bypass (regression-guarded)
`http://localhost.evil` would pass a substring check. The guard parses the
origin/referer and compares hostnames exactly, and only when the actual request
host is loopback. Tests:

- `test_api_rejects_lookalike_origin` — PASS
- `test_api_rejects_lookalike_referer` — PASS
- `test_api_accepts_valid_token` — PASS
- `test_api_rejects_invalid_token` — PASS
- `test_api_allows_same_origin_loopback` — PASS
- `test_api_requires_auth_without_credentials` — PASS

## 3. Known gaps

### SEC-G1 — Socket.IO connections are not authenticated (High, open)
`SocketIO` restricts origins but does not validate `FINAPI_TOKEN` on connect.
A same-origin client (or a spoofed allowed origin in some deployments) can
receive global broadcasts.

**Why not fixed now:** the local dashboard deliberately runs tokenless on
loopback; adding a mandatory handshake token would break that workflow unless a
token is generated and injected into the page. This needs a coordinated change
(page-side token bootstrap + opt-in enforcement), tracked for v1.2.0.

### SEC-G2 — No rate limiting (Medium, open)
There is no per-IP or per-token rate limit on the REST API. For loopback/local
use this is low risk; for a network deployment it should sit behind a reverse
proxy or gain `Flask-Limiter`. Documented in `DEPLOYMENT.md`.

## 4. Remote repository posture (unchanged, previously configured)

- Dependabot alerts and security updates enabled.
- Secret scanning and push protection enabled.
- Private vulnerability reporting enabled.
- Least-privilege CI (`permissions: contents: read`).

## 5. Conclusion

**PARTIAL.** Token auth, origin handling and dependency hygiene are solid and
regression-tested. Socket.IO event auth and rate limiting remain open by design
decision and are documented, not silently ignored. No real-money keys or
exchange credentials exist in the repository.
