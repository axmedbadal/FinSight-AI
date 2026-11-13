# FinSight AI

Production-hardened crypto trading research platform: a modular-monolith Python system
with a 15-agent Council of Experts, ML ensemble prediction, signal integrity gating,
Kelly-sized paper trading, TimescaleDB persistence, and a React dashboard.

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt -r requirements-dev.txt

# 2. Configure (single source of truth)
#    Edit config.json — universe, timeframes, thresholds, DB settings.

# 3. Run (default mode: monitor). Both forms work:
python main.py monitor --symbols SOLUSDT,XRPUSDT,SUIUSDT,DOTUSDT,ADAUSDT,XLMUSDT
python main.py --mode monitor

# 4. Dashboard (single-file SPA served by Flask — no npm build needed)
python monitoring_system/monitoring_api.py
# Open http://localhost:5000/dashboard   (landing page at /)
```

The dashboard, its charts and its fonts are served entirely from
`monitoring_system/static/` — no CDN access is required.

## Modes

| Mode | Command | Purpose |
|---|---|---|
| monitor | `python main.py monitor` | Real-time signal + paper-trade loop |
| trade | `python main.py trade --test --dry-run` | Trade mode (test/dry-run safe) |
| backtest | `python main.py backtest` | Strategy backtesting |
| analyze | `python main.py analyze` | Single-symbol analysis |
| train | `python main.py train --model-type lstm` | ML model training |

## Tests

```bash
python -m pytest tests/ -q --timeout=120       # full suite
make test-fast                                 # unit + integration (no subprocess)
```

## Documentation

- `FINSIGHT_AI_LIVING_DOC.md` — architecture & design (single living source)
- `DASHBOARD.md` — frontend structure, state flow, adding views
- `SYSTEM_REPORT.md` — system deconstruction & status report

## CI

GitHub Actions runs lint, compile, unit/integration tests, and the API smoke test
on every push to `main`. See `.github/workflows/ci.yml`.

## Conventions

- **Database:** TimescaleDB (production). SQLite is dev-only.
- **Config:** `config.json` is the single source of truth.
- **Logging:** `logs/production/` (prod) and `logs/test/` (under pytest), rotating.
- **Universe:** exactly 7 pairs — BTCUSDT, SOLUSDT, XRPUSDT, SUIUSDT, DOTUSDT, ADAUSDT, XLMUSDT.
