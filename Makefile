SHELL := /bin/bash
.PHONY: dev backend frontend test

PYTHON := .venv/bin/python
UVICORN := .venv/bin/uvicorn

dev:
	trap 'kill 0' EXIT; $(UVICORN) backend.main:app --reload --port 8000 & npm --prefix frontend run dev -- --host 0.0.0.0

backend:
	$(UVICORN) backend.main:app --reload --port 8000

install:
	$(PYTHON) -m pip install -r requirements.txt

frontend:
	npm --prefix frontend run dev

test:
	python3 -m pytest -q
