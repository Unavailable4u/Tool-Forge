.PHONY: lint fmt test

lint:
	ruff check . && ruff format --check .

fmt:
	ruff check --fix . && ruff format .

test:
	pytest -m "not docker and not llm and not attacks"
