UV ?= uv
RUN = $(UV) run --locked
PYTHON_VERSIONS ?= 3.11 3.12 3.13 3.14 3.15
DIST_PYTHONS ?= 3.11 3.15

.PHONY: help install install-dev test test-all lint format type check build verify-dist pre-commit-install pre-commit clean

help: ## Show available commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-z-]+:.*## / {printf "  %-20s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## Install the package in an editable environment
	$(UV) sync --locked --no-dev

install-dev: ## Sync the locked development environment
	$(UV) sync --locked

test: ## Run pytest with coverage
	$(RUN) pytest

test-all: ## Run pytest on all supported Python versions
	@set -e; for version in $(PYTHON_VERSIONS); do \
		$(RUN) --python "$$version" pytest; \
	done

lint: ## Check lint, imports, and formatting
	$(RUN) ruff check .
	$(RUN) ruff format --check .

format: ## Fix lint issues and format Python files
	$(RUN) ruff check --fix .
	$(RUN) ruff format .

type: ## Type-check the package with mypy
	$(RUN) mypy

check: lint type test ## Run all development checks

build: ## Build the wheel and source distribution
	$(UV) build --no-sources

verify-dist: ## Verify and smoke-test the built distributions
	$(RUN) twine check --strict dist/*.whl dist/*.tar.gz
	@set -eu; smoke_dir=$$(mktemp -d); \
	trap 'rm -rf "$$smoke_dir"' EXIT; \
	for version in $(DIST_PYTHONS); do \
		for distribution in dist/*.whl dist/*.tar.gz; do \
			$(UV) venv --clear --python "$$version" "$$smoke_dir/venv"; \
			$(UV) pip install --python "$$smoke_dir/venv/bin/python" "$$distribution"; \
			"$$smoke_dir/venv/bin/python" -I tests/smoke_distribution.py "$${HASATTRS_RELEASE_TAG:-}"; \
		done; \
	done

pre-commit-install: ## Install the Git pre-commit hooks
	$(RUN) pre-commit install

pre-commit: ## Run pre-commit checks on tracked files
	$(RUN) pre-commit run --all-files

clean: ## Remove generated build and coverage files
	rm -rf build dist *.egg-info .coverage htmlcov coverage.xml
