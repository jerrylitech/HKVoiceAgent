PY ?= python3

.PHONY: qa lint format test plan sim

qa: lint
	ruff format --check .
	$(PY) -m pytest -q

lint:
	ruff check .

format:
	ruff format .

test:
	$(PY) -m pytest -q

plan:
	$(PY) -m data.flywheel --dry-run

sim:
	$(PY) -m harness.cockpit_sim --seed 42 --duration 60 --profile highway

# No training / serving targets execute in this repository: train/configs/,
# telemetry/ and deploy/ are plan artifacts (docs/distributed.md).