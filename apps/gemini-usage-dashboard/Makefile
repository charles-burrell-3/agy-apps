.PHONY: update hooks run stop test lint format build clean

UV ?= $(shell command -v uv 2>/dev/null || ([ -x "$(HOME)/.local/bin/uv" ] && echo "$(HOME)/.local/bin/uv") || ([ -x "/opt/homebrew/bin/uv" ] && echo "/opt/homebrew/bin/uv") || echo uv)

update:
	$(UV) sync --project ../.. --all-packages
	$(MAKE) hooks

hooks:
	@if git rev-parse --git-dir >/dev/null 2>&1; then \
		git config core.hooksPath .githooks; \
		chmod +x ../../.githooks/pre-push ../../.githooks/pre-commit 2>/dev/null || true; \
	fi

run:
	$(UV) run --project ../.. --package gemini-usage-dashboard gemini-usage-dashboard

stop:
	$(UV) run --project ../.. --package gemini-usage-dashboard gemini-usage-dashboard --stop

test:
	$(UV) run --project ../.. pytest --cov=src --cov-report=term-missing --cov-fail-under=80

lint:
	$(UV) run --project ../.. ruff check .
	$(UV) run --project ../.. ruff format --check .

format:
	$(UV) run --project ../.. ruff check --fix .
	$(UV) run --project ../.. ruff format .

build:
	$(UV) build --project ../.. --package gemini-usage-dashboard

clean:
	rm -rf dist build .pytest_cache .coverage htmlcov
