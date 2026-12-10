# FinSight AI — task runner
# Targets: test, test-fast, test-smoke, lint, typecheck, dashboard, clean
# Usage: make test  (or: python -m pytest ... on Windows)

.PHONY: test test-fast test-smoke lint typecheck dashboard build clean smoke

PYTHON ?= python
PYTEST ?= $(PYTHON) -m pytest

# Mirrors the CI test job: the three smoke files spawn full CLI subprocesses and
# depend on live data feeds, so they exceed the per-test timeout. Run them with
# `make test-smoke` instead.
test:
	$(PYTEST) tests/ -q --timeout=120 \
		--ignore=tests/test_monitor_startup_smoke.py \
		--ignore=tests/test_other_modes_smoke.py \
		--ignore=tests/test_trade_mode_smoke.py

test-fast:
	$(PYTEST) tests/ -q --timeout=30 -m "not integration and not slow" --ignore=tests/test_monitor_startup_smoke.py --ignore=tests/test_other_modes_smoke.py --ignore=tests/test_trade_mode_smoke.py

test-smoke:
	$(PYTEST) tests/test_monitor_startup_smoke.py tests/test_monitoring_api_endpoints.py -q --timeout=120

lint:
	ruff check .

typecheck:
	$(PYTHON) -m py_compile main.py

build:
	cd monitoring_system/dashboard && npm run build

dashboard: build

smoke:
	$(PYTHON) run_smoke_test.py

clean:
	rm -rf .pytest_cache .ruff_cache
	find . -name "__pycache__" -type d -prune -exec rm -rf {} +
