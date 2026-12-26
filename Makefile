PY ?= $(shell if [ -x .venv/bin/python ]; then echo .venv/bin/python; else echo python3; fi)

.PHONY: qa lint format test typecheck plan sim duplex trilingual funnel qc flywheel smoke smoke-deterministic site-dashboard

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
	$(PY) -m hkvoiceagent.data.online_log_feedback_loop --dry-run

funnel:
	$(PY) -m hkvoiceagent.data.audio_funnel --manifest artifacts/raw/manifest.jsonl --out artifacts/voice --sources artifacts/raw/sources.json

qc:
	$(PY) -m hkvoiceagent.data.synthetic_audio_quality_checks --batch artifacts/synth/batch.jsonl --eval-pool artifacts/eval/pool.jsonl --reference artifacts/voice/manifest-latest.jsonl

flywheel:
	$(PY) -m hkvoiceagent.data.online_log_feedback_loop --logs artifacts/logs/sessions.jsonl --out artifacts/flywheel

sim:
	$(PY) -m hkvoiceagent.harness.scenario_simulator --seed 42 --duration 60 --profile highway --family cockpit

duplex:
	$(PY) -m hkvoiceagent.harness.scenario_simulator --duplex --trajectory --seed 42 --duration 30 --interruptions 2

trilingual:
	$(PY) -m hkvoiceagent.harness.scenario_simulator --trilingual --trajectory --seed 42 --turns 3 --family cockpit

# Local smoke chain (docs/smoke-test.md). `smoke` runs the small-model tier
# (silero VAD + small ASR + Qwen3-TTS, weights download on first run);
# `smoke-deterministic` is the no-download tier, CPU-only and CI-safe.
smoke:
	$(PY) data/smoke/generate_smoke_audio.py
	$(PY) -m hkvoiceagent.harness.smoke_voice_pipeline --profile data/smoke/smoke_profile.yaml --with-model

smoke-deterministic:
	$(PY) data/smoke/generate_smoke_audio.py
	$(PY) -m hkvoiceagent.harness.smoke_voice_pipeline --profile data/smoke/smoke_profile.yaml

site-dashboard: smoke-deterministic
	$(PY) -c "from hkvoiceagent.harness.smoke_dashboard import write_site_dashboard; write_site_dashboard()"

# No training / serving targets execute in this repository: hkvoiceagent/train/configs/,
# hkvoiceagent/telemetry/ and deploy/ are plan artifacts (docs/distributed.md).