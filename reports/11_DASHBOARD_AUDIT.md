# 11 — Dashboard Audit

**Date:** 2026-12-13
**Status:** **PASS**

Browser verification was performed against a **real running app** on an
isolated SQLite database (`DB_BACKEND=sqlite`, `FINAPI_PORT=5077`), not a mock.

---

## 1. Evidence

| Artifact | Result |
|:--|:--|
| Home page `GET /` | 200, title **“FinSight AI — Crypto Signal Platform”** |
| Dashboard `GET /dashboard` | 200, ~100 KB, title **“FinSight AI — Signal Terminal”** |
| Tabs exercised | 9 / 9 |
| Console errors | **0** |
| Page errors | **0** |
| Failed responses (≥400) | **0** |

Screenshots (genuine, full-page, Chromium 1223):

```
docs/screenshots/00-home.png
docs/screenshots/01-dashboard-live.png
docs/screenshots/03-paper-trading.png
docs/screenshots/04-forensics.png
docs/screenshots/05-backtesting.png
docs/screenshots/06-intelligence.png
docs/screenshots/07-ai-agents.png
docs/screenshots/08-validation.png
docs/screenshots/09-reports.png
docs/screenshots/10-settings.png
```

Tabs captured: `live`, `trading`, `forensics`, `backtest`, `intelligence`,
`agents`, `validation`, `reports`, `settings`.

## 2. Endpoints exercised by the UI (all 200)

`/api/monitoring/summary`, `/api/monitoring/signals`,
`/api/monitoring/alerts`, `/api/monitoring/rejected_signals`,
`/api/monitoring/council-state`, `/api/monitoring/components/status`,
`/api/trading/positions`, `/api/trading/winrate`, `/api/trading/stats`,
`/api/trading/profit_factor`, `/api/trading/journal`, `/api/trading/history`,
`/api/market/data/{symbol}`, `/api/market/mtf`,
`/api/validation/pending`, `/api/validation/divergence`,
`/api/models/ensemble/status`, `/api/models/walk_forward_status`,
`/api/models/probation`, `/api/reports/list`, `/api/settings`.

## 3. Runtime defects found and fixed

The live run caught bugs that unit tests missed (reports 07/09):

| Symptom in logs | Root cause | Fix |
|:--|:--|:--|
| `'>' not supported between str and datetime` (repeating) | `SignalMonitor.get_recent_signals` compared ISO strings to datetime | normalise timestamps |
| `no such column: pnl` | `COALESCE(realized_pnl, pnl, 0)` on a one-column schema | schema-aware fallback |
| `SQLite objects created in a thread…` | cross-thread shared connection | `check_same_thread=False` |
| `database is locked` | writer queue closed the shared connection | don't close shared conn |

After the fixes, a second live run on port 5078 produced **no `ERROR` lines**,
and `/api/monitoring/summary` + `/api/validation/divergence` returned 200.

## 4. Known limitations

- **Mock/fallback data**: for symbols Binance does not serve (e.g. stocks),
  `monitoring_api.py` generates synthetic candles so the chart renders. The UI
  should be read as a demo for those symbols.
- **Placeholder panels**: some cards display defaults when no trades/models
  exist yet (e.g. empty win-rate or model metrics). They are clearly not
  claims of performance.
- **Socket.IO**: real-time pushes work, but socket connections are not
  authenticated (report 10, SEC-G1).
- The server runs on Flask's development server (Werkzeug). Production
  deployment guidance is in `DEPLOYMENT.md`.

## 5. Conclusion

**PASS.** The dashboard loads, all nine tabs render, all key endpoints return
200, and the browser reports no errors. Screenshots are real artifacts from this
run, not mockups.
