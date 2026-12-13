# 16 — Open-Source Readiness

**Date:** 2026-12-13
**Status:** **PASS** (with one documentation accuracy caveat)

---

## 1. Repository files

| File | Status |
|:--|:--:|
| `LICENSE` (MIT, 2026) | PASS |
| `README.md` (banner, badges, quick start, architecture diagram, disclaimer) | PASS |
| `CONTRIBUTING.md` | PASS |
| `CODE_OF_CONDUCT.md` | PASS |
| `SECURITY.md` | PASS |
| `CHANGELOG.md` | PASS |
| `ROADMAP.md` | PASS |
| `ARCHITECTURE.md`, `INSTALLATION.md`, `CONFIGURATION.md`, `DATABASE.md` | PASS |
| `BACKTESTING.md`, `RISK_MANAGEMENT.md`, `MODEL_TRAINING.md` | PASS |
| `API.md`, `TROUBLESHOOTING.md`, `DEPLOYMENT.md` (new) | PASS |
| `.github/ISSUE_TEMPLATE/{bug,feature,config}` | PASS |
| `.github/PULL_REQUEST_TEMPLATE.md` | PASS |
| `.github/dependabot.yml` | PASS |
| `.github/workflows/ci.yml` | PASS |
| `docs/banner.svg`, `docs/dashboard-preview.svg`, `docs/social-preview.png` | PASS |
| `docs/screenshots/*.png` (10 genuine captures) | PASS |

## 2. Safety and honesty

- README states the project is research/educational, places **no real orders**,
  and is **not financial advice**.
- Paper-trading engine is explicit; no exchange trading keys are required.
- No profitability claims are made. Backtests are described as a research tool.
- Secrets: `.env` is git-ignored; `.env.example` documents variables; scanning
  and push protection are enabled on GitHub.

## 3. Caveats

### OSS-C1 — “Council of 15 agents” vs live council of 6 (Medium)
The README and `council_v2.py` describe **15** specialised agents. The **live**
signal path (`signal_generator.py`) currently runs a 6-expert council (Trend,
Mean Reversion, Volatility, Prediction, Recommendation, Analysis), as seen in
real logs. The 15-agent `CouncilOrchestrator` exists but is not wired into the
live path (reports 02/05).

This is a genuine docs-vs-runtime gap. It is documented here and in report 19
rather than edited into a vague claim. The fix (wiring the 15-agent council) is
scoped for v1.2.0; README wording should be aligned at that time or now if the
maintainer prefers.

### OSS-C2 — No CONTRIBUTORS / governance file (Low)
Not required, but a `CONTRIBUTORS.md` or governance note would help a growing
project. Optional.

### OSS-C3 — Social preview upload is manual (Low)
`docs/social-preview.png` exists; GitHub requires uploading it in repository
settings (no REST API). Unchanged from v1.0.0.

## 4. Contributor experience

- One-command local run documented.
- CI runs ruff, compile, tests, API smoke, dependency audit and Docker build.
- Issue/PR templates guide reports and reviews.
- Test suite is offline and deterministic; no API keys needed.

## 5. Conclusion

**PASS.** The repository is structurally ready for public contribution:
license, community files, CI, templates, docs and honest disclaimers are all
present. The single content caveat is the 15-vs-6 agent wording, which is
disclosed rather than hidden.
