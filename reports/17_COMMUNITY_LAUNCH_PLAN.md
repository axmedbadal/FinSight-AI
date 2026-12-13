# 17 — Community Launch Plan

**Date:** 2026-12-13
**Status:** **PASS** (plan produced) / **NOT EXECUTED** (no publishing without authorization)

---

## 1. Positioning

**One line:** “FinSight AI is an open-source crypto research platform where a
council of expert agents debates every signal — with a live dashboard, paper
trading, and an integrity gate, in Python.”

What it is:
- a transparent, inspectable research/backtesting platform,
- a paper-trading simulator with realistic fees/slippage,
- a reference architecture for multi-agent signal consensus.

What it is **not**:
- not financial advice,
- not a live-trading bot,
- not a profit guarantee or “alpha” product.

## 2. Audience

| Segment | Why they care |
|:--|:--|
| Python/ML engineers | Multi-agent design, clean modules, tests |
| Quant-curious developers | Backtester, risk gate, paper ledger |
| Students / educators | End-to-end example with docs and CI |
| Dashboard/UI devs | Flask + Socket.IO + Chart.js terminal |

## 3. Assets ready

| Asset | Location |
|:--|:--|
| Banner | `docs/banner.svg` |
| Dashboard preview | `docs/dashboard-preview.svg` |
| Social card (1280×640) | `docs/social-preview.png` |
| Real screenshots (10) | `docs/screenshots/` |
| README quick start | `README.md` |
| Architecture diagram | README + `ARCHITECTURE.md` |
| Deployment guide | `DEPLOYMENT.md` |

## 4. Launch sequence (suggested)

### T-7 days
- [ ] Upload social preview in repository Settings.
- [ ] Record a 60–90 s screen capture: dashboard → signal → paper trade →
      backtest. No voiceover needed; captions are enough.
- [ ] Pin an issue: “v1.1.0 feedback thread”.
- [ ] Re-read `SECURITY.md` and `CONTRIBUTING.md` for first-time clarity.

### T-0 (launch day)
- [ ] Publish a short blog/README intro: the problem, the architecture, one
      honest limitation (e.g. live council currently 6 experts).
- [ ] Post to relevant communities **without** hype:
      - r/algotrading (follow self-promotion rules; focus on architecture),
      - r/Python (focus on multi-agent design/testing),
      - Hacker News “Show HN” (title: “Show HN: Open-source multi-agent crypto
        research platform in Python”),
      - a quant/dev Discord or two where self-promo is allowed.
- [ ] Reply to every substantive comment within 24 h.

### T+1 to T+7
- [ ] Publish a “what I learned building a council of agents” write-up.
- [ ] Label 3–5 `good first issue` items (docs, tests, UI polish).
- [ ] Share genuine dashboard screenshots (not mockups).

## 5. Content pillars

1. **Architecture deep-dives** — signal integrity gate, consensus, paper ledger.
2. **Honest engineering** — bugs found at runtime, fail-closed risk, tests.
3. **Reproducibility** — one-command run, offline test suite, CI.
4. **Education** — why backtest fills matter, why calibration matters.

## 6. Metrics (first 30 days)

| Metric | Target |
|:--|:--|
| Stars | 50–150 (quality over vanity) |
| First external issue/PR | ≥ 1 |
| CI failures on `main` | 0 |
| Median issue first response | < 24 h |
| Docs questions | tracked and answered |

## 7. Moderation and support

- Use issue templates; ask for repro + environment.
- Label taxonomy: `bug`, `docs`, `enhancement`, `good first issue`,
  `question`, `security`.
- Security reports → private advisory, not public issues.
- Never promise returns; correct any comment that implies guaranteed profit.

## 8. Risks and mitigations

| Risk | Mitigation |
|:--|:--|
| “Is this a trading bot?” confusion | README + launch copy state paper-only, no real orders |
| Hype attracting unrealistic expectations | publish limitations up front |
| Low-quality drive-by PRs | CONTRIBUTING + required CI |
| Security scrutiny of dashboard | document token auth and known Socket.IO gap |
| Maintainer burnout | batch responses, set response expectations |

## 9. What has *not* been done

No post, release, tag, or announcement has been published. Everything above is
a plan; execution requires explicit maintainer authorization (Rule 14).

## 10. Conclusion

**PASS** as a launch plan; **NOT EXECUTED** by design. The repository has the
assets and docs needed to run this plan without further engineering work.
