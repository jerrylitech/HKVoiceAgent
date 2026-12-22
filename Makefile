PY ?= python3

.PHONY: qa lint format test typecheck plan sim funnel qc flywheel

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

funnel:
	$(PY) -m voiceagent.data.audio_funnel --manifest artifacts/raw/manifest.jsonl --out artifacts/voice --sources artifacts/raw/sources.json

qc:
	$(PY) -m voiceagent.data.synthetic_audio_quality_checks --batch artifacts/synth/batch.jsonl --eval-pool artifacts/eval/pool.jsonl --reference artifacts/voice/manifest-latest.jsonl

flywheel:
	$(PY) -m voiceagent.data.online_log_feedback_loop --logs artifacts/logs/sessions.jsonl --out artifacts/flywheel

sim:
	$(PY) -m voiceagent.harness.cockpit_simulator --seed 42 --duration 60 --profile highway

# No training / serving targets execute in this repository: voiceagent/train/configs/,
# voiceagent/telemetry/ and deploy/ are plan artifacts (docs/distributed.md).