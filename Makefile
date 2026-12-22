PY ?= python3

.PHONY: qa lint format test typecheck plan sim

qa: lint
	$(PY) -m ruff format --check .
	$(PY) -m mypy
	$(PY) -m pytest -q

lint:
	$(PY) -m ruff check .

format:
	$(PY) -m ruff format .

test:
	$(PY) -m pytest -q

typecheck:
	$(PY) -m mypy

plan:
	$(PY) -m voiceagent.data.online_log_feedback_loop --dry-run

sim:
	$(PY) -m voiceagent.harness.cockpit_simulator --seed 42 --duration 60 --profile highway

# No training / serving targets execute in this repository: voiceagent/train/configs/,
# voiceagent/telemetry/ and deploy/ are plan artifacts (docs/distributed.md).