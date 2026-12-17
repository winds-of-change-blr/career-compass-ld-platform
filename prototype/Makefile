PY ?= python3
export PYTHONPATH := src

.PHONY: install data run test lint typecheck figures report demo bundle clean

install:            ## editable install with dev + report extras
	$(PY) -m pip install -e ".[dev,report]"

data:               ## regenerate the deterministic synthetic dataset
	$(PY) tools/make_synthetic_data.py

run:                ## full DAG on a fresh lakehouse
	$(PY) -m ldp run

test:
	$(PY) -m pytest

lint:
	ruff check src tests tools && ruff format --check src tests

typecheck:
	mypy

figures: run        ## report figures depend on a completed run
	$(PY) tools/make_report_figures.py

report: figures
	$(PY) tools/build_report.py

demo: run           ## the walkthrough sequence from DEMO_SCRIPT.md
	$(PY) -m ldp gates
	$(PY) -m ldp plan EMP1003
	$(PY) -m ldp event EMP1001 approved_leave 2027-01-18 2027-01-22 --hours 0

clean:
	rm -rf lakehouse outputs/plans outputs/diffs outputs/figures outputs/logs .pytest_cache .ruff_cache
