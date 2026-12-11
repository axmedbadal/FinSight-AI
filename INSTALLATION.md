# Installation

## Requirements

| Component | Minimum | Notes |
|:--|:--|:--|
| Python | 3.10 | CI runs 3.10. Python 3.11+ is recommended because several patched transitive dependencies (Pillow, soupsieve, filelock, tornado) require it. |
| RAM | 2 GB | 4 GB+ if you train deep models or load the full ensemble. |
| Disk | ~2 GB | PyTorch is the largest dependency. |
| OS | Windows, macOS, Linux | Tested on Windows 10 locally; CI runs Ubuntu. |

A GPU is **not** required. Training and inference work on CPU, just slower.

## 1. Clone and create a virtual environment

```bash
git clone https://github.com/axmedbadal/FinSight-AI.git
cd FinSight-AI

python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate
```

## 2. Install dependencies

The root manifests are the single source of truth. Nested `requirements.txt`
files are backward-compatible shims.

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt -r requirements-dev.txt
```

If you only want to run the app (not tests or linting):

```bash
pip install -r requirements.txt
```

### Dependency notes

- `torch`, `transformers`, `xgboost`, `lightgbm`, `pytorch-tabnet`, `shap` and
  `mapie` power the ML stack.
- `torchvision` and `torchtext` are intentionally **not** dependencies; they
  were unused and added a large download surface.
- On Python 3.10, the patched releases of Pillow/soupsieve/filelock/tornado are
  not installable because they require Python ≥3.11. See
  [REMAINING_ISSUES.md](REMAINING_ISSUES.md); the app still runs.

## 3. Configure

Copy the example environment file and fill in only what you need:

```bash
cp .env.example .env
```

Demo mode needs **no** credentials. `config.json` already contains the
approved universe, timeframes and risk limits. Details in
[CONFIGURATION.md](CONFIGURATION.md).

## 4. Run the demo

The demo uses two pairs, short timeframes and paper trading:

```bash
python main.py analyze --symbols BTCUSDT ETHUSDT --config demo_config.json
```

Start the dashboard:

```bash
python monitoring_system/monitoring_api.py
# http://localhost:5000/dashboard
```

Or run monitor mode, which also starts the dashboard thread:

```bash
python main.py monitor
```

## 5. Verify the installation

```bash
python scripts/import_smoke.py          # core imports
ruff check .                             # lint
python scripts/audit_dependencies.py     # dependency audit
pytest tests/ -q --timeout=180 \
  --ignore=tests/test_monitor_startup_smoke.py \
  --ignore=tests/test_other_modes_smoke.py \
  --ignore=tests/test_trade_mode_smoke.py
```

`make test`, `make test-fast` and `make test-smoke` wrap the same commands.

## Docker

Docker requires the Compose plugin and a `DB_PASSWORD`:

```bash
# Windows PowerShell
$env:DB_PASSWORD="choose-a-strong-password"
docker compose up -d --build

# macOS / Linux
DB_PASSWORD=choose-a-strong-password docker compose up -d --build
```

The stack starts TimescaleDB (`finsight-db`) and the app (`finsight`). The app
exposes port 5000 (dashboard) and 5050 (optional monitor API). Persistent
volumes: `pgdata` for PostgreSQL, plus bind mounts `./data`, `./models` and
`./logs`.

> **Verification status:** Docker configuration is included and CI has a
> `docker` job, but the Docker build was **not executed on the maintainer's
> Windows machine** (Docker Desktop was unavailable). Treat local Docker
> verification as pending until that CI job has run.

## Troubleshooting

See [TROUBLESHOOTING.md](TROUBLESHOOTING.md).
