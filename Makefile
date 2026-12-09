.PHONY: setup ingest test precompute run

setup:
	python -m venv .venv
	.venv/bin/pip install --upgrade pip
	.venv/bin/pip install -r backend/requirements.txt

ingest:
	cd backend && python -m app.ingest.pipeline --all

test:
	cd backend && python -m pytest tests/phase1/ -v

precompute:
	@echo "Precompute not implemented yet"

run:
	cd backend && python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000