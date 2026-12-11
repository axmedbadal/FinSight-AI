# Security Audit Report

**Date:** 2026-12-11
**Repository:** `axmedbadal/FinSight-AI` (MIT)
**Branch audited:** `engineering/completion-pass`
**Tools:** `pip-audit` via `scripts/audit_dependencies.py`, `ruff`,
manual review of authentication, filesystem and secret handling, and GitHub
repository settings.

---

## 1. Executive summary

The repository had three classes of security problem at the start of this pass:

1. **An authentication bypass** in the dashboard API.
2. **Stale/patchable dependencies** with known advisories.
3. **Repository hygiene drift** (runtime artefacts, secret-shaped defaults).

All three were addressed. On the audited Python 3.10 environment there is **no
installable dependency fix outstanding**; the remaining advisories either have
no upstream patch or require Python ≥3.11 (documented in
[REMAINING_ISSUES.md](REMAINING_ISSUES.md)).

| Area | Before | After |
|:--|:--|:--|
| API origin check | Substring match on `localhost` → bypass | Exact host match + loopback only |
| Token logging | Logged first 8 chars | No token material logged |
| Dependency floors | Loose/unpinned | Explicit patched minimums |
| Unused heavy deps | `torchvision`, `torchtext` | Removed |
| Dependabot manifests | 6 drifting files | 1 canonical + `-r` shims |
| Audit gating | None | CI `security` job, fails only on installable fixes |
| Private vuln reporting | Disabled | Enabled |
| Secret scanning / push protection | Disabled | Enabled |

---

## 2. Authentication bypass (fixed)

### Finding

`monitoring_system/monitoring_api.py` skipped bearer-token authentication when
the `Origin`/`Referer` header *contained* the substring `localhost` or
`127.0.0.1`:

```python
if 'localhost' in origin or '127.0.0.1' in origin:
    return None
```

Any request with `Origin: http://localhost.evil.example` bypassed auth. An
attacker who could get a browser to send that header could read monitoring data
and drive paper-trade endpoints.

### Fix

- Parse the origin with `urllib.parse.urlparse`.
- Require the request host itself to be loopback (exact `localhost`/`::1`, or a
  valid `127.0.0.0/8` address).
- Require the origin **hostname to equal the request host exactly**.
- All other `/api/*` requests must present a valid bearer token, compared with
  `secrets.compare_digest`.
- Removed the token-prefix log line.

Covered by `tests/unit/test_monitoring_auth.py`:
`test_api_rejects_lookalike_origin`, `test_api_rejects_lookalike_referer`,
`test_api_requires_auth_without_credentials`, `test_api_allows_same_origin_loopback`,
`test_api_accepts_valid_token`, `test_api_rejects_invalid_token`.

### Residual risk

- Same-origin browser requests from loopback are still tokenless **by design**,
  to keep the local dashboard usable. If the dashboard is exposed beyond
  localhost, set `FINAPI_TOKEN` *and* keep it behind a reverse proxy. The app
  is not intended for public exposure.
- Socket.IO event authentication is not independently enforced; treat the
  dashboard as a local tool.

---

## 3. Dependency vulnerabilities

`scripts/audit_dependencies.py` runs `pip-audit` against both canonical
requirement files and distinguishes:

- **Actionable** — a patched release exists *and* supports the running Python.
  These fail CI.
- **Blocked/no-fix** — the only patch requires a newer Python, or no patch has
  been published. These are reported but do not fail CI.

This distinction is deliberate and honest: failing on a version that cannot be
installed on the supported interpreter would train maintainers to ignore the
gate.

### Security floors applied

| Package | Floor | Why |
|:--|:--|:--|
| `torch` | `>=2.13.0` | `torch.load` deserialization RCE family |
| `transformers` | `>=5.10.0` | Multiple deserialization advisories |
| `Flask` | `>=3.1.3` | Patched 3.x release |
| `Flask-CORS` | `>=6.0.0` | Patched release |
| `requests` | `>=2.33.0` | Patched release |
| `python-dotenv` | `>=1.2.2` | Patched release |
| `scikit-learn` | `>=1.5.0` | Patched release |
| `lightgbm` | `>=4.6.0` | Patched release |
| `pydantic` | `>=2.4.0` | Patched release |

Transitive hardening (marked `python_version >= "3.11"`):

- `pillow>=13.0.0`
- `soupsieve>=4.1.4`
- `filelock>=4.3.0`
- `tornado>=6.6.2` (dev, via Jupyter)

### Remaining advisories

The CI `security` job audits **both** Python 3.10 (floor) and 3.11
(recommended) on every run. Verified results:

- **Python 3.11.18 — 0 actionable, 4 blocked.** The only blocked advisories are
  four `orjson` CVEs with **no patched release published**. The
  Pillow/soupsieve/filelock/tornado advisories are resolved by the markers above.
- **Python 3.10.7 — 0 actionable, 97 blocked.** The patched transitive releases
  require ≥3.11, so they are reported as blocked rather than silently ignored.
- **`torch`** — the `>=2.13.0` floor clears the audited advisories; no blocked
  torch entry remains on either interpreter.

No advisories are hidden or waived in code; the CI job and the report are the
source of truth.

---

## 4. Secrets and repository hygiene

Verified with `git ls-files`:

- No `.env`, `.pem`, `.key`, private key, database, model binary or runtime log
  is tracked.
- `.env.example` contains placeholders only (`change_me…`, `your_…_here`).
- `DB_PASSWORD` is required by `docker-compose.yml` via `${DB_PASSWORD:?}`; no
  password is hard-coded.
- `.gitignore` covers `.env`, `data/`, `logs/`, `models/`, `tests/test_results/`.

Regression tests: `tests/test_repository_hygiene.py`.

### Repository settings (GitHub)

- Secret scanning **enabled**.
- Push protection **enabled**.
- Dependabot alerts and security updates **enabled**.
- Private vulnerability reporting **enabled**.
- `main` protected: force-push and deletion blocked, required checks
  (`lint`, `compile`, `test`, `smoke-api`), strict up-to-date,
  `enforce_admins=true`.
- Only the owner is a collaborator; no deploy keys or invitations.

---

## 5. Code-level review notes

- **SQL** — queries use parameter binding. The dashboard's table/identifier
  interpolation is limited to internal constants; no user-supplied identifiers
  are concatenated. Report file serving is path-confined.
- **Subprocess** — `scripts/` invoke `pip-audit`/`python` with explicit args, no
  `shell=True` on user input.
- **Deserialisation** — model artefacts are loaded with `torch.load`; only load
  artefacts you produced or trust. This is inherent to the ML stack and noted in
  the docs.
- **Webhook** — `/api/webhook/tradingview` executes **paper** fills only. It does
  not place real orders.
- **CORS** — restricted to loopback origins.
- **Request size** — 1 MB body limit.

---

## 6. What was intentionally *not* changed

- No dependency was pinned to an exact version; floors + upper bounds preserve
  patch flexibility while enforcing the security minimum.
- Python 3.10 support was kept. The alternative — dropping 3.10 — would resolve
  the blocked advisories but break the current local/user environment. The
  trade-off is documented rather than hidden.
- No live-trading capability was added.

---

## 7. Recommendations

1. **Prefer Python 3.11+ for production.** CI now audits both 3.10 and 3.11;
   the 3.11 job is clean apart from the four no-fix `orjson` advisories.
2. **Rotate credentials** if any previous log or artifact containing
   `FINAPI_TOKEN`/`NEWSAPI_KEY` was ever shared.
3. **Add a Socket.IO auth check** if the dashboard will ever be multi-user.
4. **Review `torch.load`** and prefer `weights_only=True` where the artefact
   format allows, or load from a signed model registry.
5. **Keep the audit gate non-strict on no-fix advisories**, but review the list
   each release.

---

## 8. Disclosure

Report vulnerabilities privately via `SECURITY.md`; do not open a public issue
for an unfixed vulnerability.
