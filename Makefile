.PHONY: install lint typecheck test test-cov clean build bench bench-regress

install:
	pip install -e ".[dev]"

lint:
	ruff check src tests
	black --check src tests

fmt:
	ruff check --fix src tests
	black src tests

typecheck:
	mypy src

test:
	pytest

test-cov:
	pytest --cov=speclang --cov-report=term-missing --cov-report=xml

bench:
	python -m tests.fuzz.bench_runner

bench-regress:
	python -m tests.fuzz.bench_regress

clean:
	rm -rf build dist *.egg-info .coverage htmlcov .pytest_cache .mypy_cache .ruff_cache .hypothesis

build:
	python -m build || pip install build && python -m build
