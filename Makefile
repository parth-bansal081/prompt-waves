.PHONY: setup ingest test seed precompute run

ifeq ($(OS),Windows_NT)
VENV_PYTHON = .venv/Scripts/python.exe
else
VENV_PYTHON = .venv/bin/python
endif

setup:
	python -m venv .venv
	$(VENV_PYTHON) -m pip install --upgrade pip
	$(VENV_PYTHON) -m pip install -r backend/requirements.txt

ingest:
	cd backend && python -m app.ingest.pipeline --all

test:
	cd backend && python -m pytest tests/ -v

seed:
	cd backend && python -m app.bootstrap --seed

precompute:
	cd backend && python -m app.bootstrap --precompute

run:
	cd backend && python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000