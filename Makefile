.PHONY: install dev backend frontend test lint demo record-demo verify-demo build start docker

PY ?= python3

install:            ## Install backend (editable, with dev deps) and frontend deps
	cd backend && $(PY) -m pip install -e ".[dev]"
	cd frontend && npm install

backend:            ## API on :8000 with reload
	cd backend && $(PY) -m uvicorn app.main:app --reload --port 8000

frontend:           ## Vite dev server on :5173 (proxies /api to :8000)
	cd frontend && npm run dev

dev:                ## Both, in one terminal
	$(MAKE) -j2 backend frontend

test:               ## Backend tests (offline: fake LLM, no key, deterministic)
	cd backend && $(PY) -m pytest -q

lint:
	cd backend && $(PY) -m ruff check app tests ../scripts && $(PY) -m ruff format --check app tests ../scripts
	cd frontend && npm run typecheck

demo:               ## Run the demo prospects live in the console (real research, uses your API key)
	$(PY) scripts/run_demo.py

AS_OF ?= 2026-11-30
record-demo:        ## Record demo cassettes (live) into data/demo_cassettes for AS_OF
	AS_OF=$(AS_OF) $(PY) scripts/record_demo.py

verify-demo:        ## Replay every demo cassette with no API calls; fails on any cache miss
	AS_OF=$(AS_OF) GEMINI_API_KEY=offline REPLAY_DELAY_MS=0 $(PY) scripts/record_demo.py --verify

build:              ## Build frontend into frontend/dist (served by FastAPI)
	cd frontend && npm run build

start: build        ## Production-style single process on :8000
	cd backend && $(PY) -m uvicorn app.main:app --host 0.0.0.0 --port $${PORT:-8000}

docker:
	docker build -t hookline . && docker run --rm -p 8000:8000 --env-file .env hookline
