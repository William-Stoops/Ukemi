# Task runner (spec 13.1). Every target runs the locked toolchain through uv.
UV := uv run --locked
FAST := not slow and not docker

.PHONY: setup check format lint types imports unit test-all coverage schemas security bench

setup:  ## Install the locked environment and the git hooks
	uv sync --locked
	$(UV) pre-commit install

check: lint types imports unit  ## Format, lint, types, architecture, fast tests: run before every commit

format:
	$(UV) ruff format src tests scripts bench
	$(UV) ruff check --fix src tests scripts bench

lint:
	$(UV) ruff format --check src tests scripts bench
	$(UV) ruff check src tests scripts bench

types:
	$(UV) mypy
	$(UV) mypy bench

imports:
	$(UV) lint-imports

unit:  ## Unit, contract, architecture and fast integration tests (no Docker, no network)
	$(UV) pytest -m "$(FAST)"

test-all:  ## Everything, including slow tests (network for pip) and Docker sandbox tests
	$(UV) pytest --cov --cov-report=term-missing --cov-fail-under=85

schemas:  ## Regenerate JSON Schemas of the data contracts into schemas/
	$(UV) python scripts/generate_schemas.py

security:  ## Workflow audit and dependency audit
	$(UV) zizmor --offline --min-severity low .github
	$(UV) pip-audit --skip-editable --progress-spinner off

bench:
	@echo "ukemi bench arrives with milestone M1 (spec 16.1)"; exit 1
