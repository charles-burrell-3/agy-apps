.PHONY: update run test lint format build clean

UV ?= $(shell command -v uv 2>/dev/null || ([ -x "$(HOME)/.local/bin/uv" ] && echo "$(HOME)/.local/bin/uv") || ([ -x "/opt/homebrew/bin/uv" ] && echo "/opt/homebrew/bin/uv") || echo uv)

update:
	$(UV) sync --project ../.. --all-packages

run:
	$(UV) run --project ../.. --package local-itunes-tools local-itunes-tools

test:
	$(UV) run --project ../.. pytest --cov=src --cov-report=term-missing --cov-fail-under=80

lint:
	$(UV) run --project ../.. ruff check .
	$(UV) run --project ../.. ruff format --check .

format:
	$(UV) run --project ../.. ruff check --fix .
	$(UV) run --project ../.. ruff format .

build:
	$(UV) build --project ../.. --package local-itunes-tools

clean:
	rm -rf dist build .pytest_cache .coverage htmlcov
