# Security Policy

## Supported versions

Security fixes are applied to the latest commit on `main`. Older commits are
not maintained.

## Python support and security-refresh policy

**Status:** proposed for maintainer approval (recorded 2026-12-31). It does not
accept residual risk on behalf of maintainers.

**Current known residual advisory snapshot (2026-12-31, evidence in
`B4_FINAL_REMEDIATION_REPORT.md`):** the image scan reports **66 HIGH / 0
CRITICAL Debian 13.8 (trixie) OS findings across 25 binary packages and 20
unique CVEs**, all unfixed in trixie (installed versions already match the
newest trixie/trixie-security packages; no fixing package in backports or
proposed-updates). Python 3.11.18 has **1 blocked advisory** (`pillow 13.0.0`,
CVE-2026-137940, no published fixed release). Python 3.10 has **96 blocked
advisories** (94 require Python >= 3.11; 2 have no fixed release). These
findings remain visible and require maintainer risk decisions before release;
they are not accepted by this policy.

- **Recommended production interpreter:** Python 3.11.18. The production image
  (`Dockerfile`) pins `python:3.11.18-slim-trixie` by digest and CI verifies
  both Python 3.10 and Python 3.11.18.
- **Python 3.10 status:** retained as a compatibility floor for local/legacy
  development and CI tests. Python 3.10 cannot install several patched
  transitive dependency releases (for example `pillow`, `soupsieve`, `filelock`,
  `tornado`, and `transformers` fixes require Python 3.11+). Those advisories
  remain visible in pip-audit and block a production-readiness claim until
  maintainers explicitly approve either upgrading the minimum to Python 3.11+
  or accepting the documented 3.10 advisory set. Do not deploy Python 3.10 into
  production.
- **Base-image refresh cadence:** review the pinned Python/Debian digest at
  least monthly and within 7 days of a HIGH/CRITICAL Python or Debian security
  advisory affecting the image. Refresh the digest deliberately, run CI's
  Docker/Trivy/health/outage checks, and record the new digest and Trivy
  results in the release reports.
- **Dependency refresh cadence:** run `pip-audit` for supported interpreters on
  every CI run; block HIGH/CRITICAL findings with an installable fix. Track
  advisories with no released fix or a fix requiring a newer Python in
  `SECURITY_REMEDIATION_REPORT.md` and `UPDATED_REMAINING_ISSUES.md`; never
  suppress them without a recorded, explicit maintainer decision.
- **Unfixed OS findings:** Trivy reports unfixed Debian findings separately and
  the image gate fails only on fixable HIGH/CRITICAL findings. Unfixed findings
  require maintainer risk review before release; they are not silently
  accepted by automation.

## Reporting a vulnerability

Please **do not** open a public issue for a security problem.

Use GitHub's private vulnerability reporting:

**Security → Report a vulnerability** on
<https://github.com/axmedbadal/FinSight-AI/security/advisories/new>

Include:

- affected commit or version,
- steps to reproduce,
- impact (for example credential exposure or unexpected execution),
- any suggested fix.

You will get an acknowledgement as soon as possible. Please give us a
reasonable amount of time to ship a fix before publishing details.

## Scope and operating assumptions

- FinSight AI is a **paper-trading research platform**. It never places real
  orders and does not need exchange credentials with trading or withdrawal
  permissions.
- Credentials are read from the environment or a git-ignored `.env` file:
  `DATABASE_URL`, `FINSIGHT_SECRET_KEY`, `FINAPI_TOKEN`, `NEWSAPI_KEY`.
  Never commit real keys; `.env.example` documents the expected names.
- The dashboard API is intended for local use. If you expose it on a network,
  put it behind a reverse proxy with TLS, set `FINAPI_TOKEN` and
  `FINSIGHT_SECRET_KEY`, and restrict access.
- Reports about the accuracy of simulated trading results are not security
  issues. Past simulated performance does not indicate future results.
