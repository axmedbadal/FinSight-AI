# Security Policy

## Supported versions

Security fixes are applied to the latest commit on `main`. Older commits are
not maintained.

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
