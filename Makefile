.PHONY: update run run-local-itunes-tools run-music-video-gen run-gemini-usage-dashboard stop-gemini-usage-dashboard test lint format build clean

UV ?= $(shell command -v uv 2>/dev/null || ([ -x "$(HOME)/.local/bin/uv" ] && echo "$(HOME)/.local/bin/uv") || ([ -x "/opt/homebrew/bin/uv" ] && echo "/opt/homebrew/bin/uv") || echo uv)
APP ?= local-itunes-tools

update:
	$(UV) sync --all-packages
	@if git rev-parse --git-dir >/dev/null 2>&1; then git config core.hooksPath .githooks; fi

run:
	$(UV) run --package $(APP) $(APP)

run-local-itunes-tools:
	$(UV) run --package local-itunes-tools local-itunes-tools

run-music-video-gen:
	$(UV) run --package music-video-gen music-video-gen

run-gemini-usage-dashboard:
	$(UV) run --package gemini-usage-dashboard gemini-usage-dashboard

stop-gemini-usage-dashboard:
	$(UV) run --package gemini-usage-dashboard gemini-usage-dashboard --stop

test:
	@for dir in common apps/*; do \
		if [ -d "$$dir/tests" ]; then \
			echo "==> Testing $$dir"; \
			(cd "$$dir" && $(UV) run --project "$(CURDIR)" pytest --cov=src --cov-report=term-missing --cov-fail-under=80) || exit 1; \
		fi; \
	done

lint:
	$(UV) run ruff check .
	$(UV) run ruff format --check .

format:
	$(UV) run ruff check --fix .
	$(UV) run ruff format .

build:
	$(UV) build --all-packages

clean:
	rm -rf dist build .pytest_cache .ruff_cache .coverage htmlcov common/.pytest_cache common/.coverage common/dist common/build apps/*/.pytest_cache apps/*/.coverage apps/*/dist apps/*/build
