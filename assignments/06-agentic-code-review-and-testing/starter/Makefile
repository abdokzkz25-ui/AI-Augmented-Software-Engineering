# Guardrails. `make check` is the build: it stops at the first failing step, with a
# non-zero exit code.
.PHONY: check lint format test

check: lint test

lint:
	ruff check .
	black --check .

format:
	ruff check --fix .
	black .

test:
	pytest
