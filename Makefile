# dfn–GEOS Workbench — local entry points. No CI, everything runs here.
#
#   make setup        check + write config.json for this machine
#   make catalog      regenerate catalog.json + compat_matrix.json (static)
#   make samples      regenerate docs/SAMPLE_READINESS.md (per-deck readiness)
#   make models       regenerate docs/models/*.md (per-model compatibility)
#   make learn        learn runtime rules from the matrix + refresh the docs
#   make test-fast    unit + contract tests (seconds)
#   make test-smoke   one tiny deck per family through GEOS (minutes)
#   make test-matrix  FULL sample x model matrix (slow, resumable)
#   make test-ui      panel/API tests
#   make coverage     fast+smoke coverage, gate >=90% on workbench/
#   make report       build report/REPORT.{md,csv,html}
#
# Filter the matrix:  make test-matrix SAMPLE=poromechanics FAMILY=marmot
#   FAMILY = builtin | marmot | mfront (or a comma list)
#   SAMPLE = substring of the deck path;  MODEL = a model/behaviour name
#   FAILED_ONLY=1 re-runs only the non-passes in the cache
SHELL := /bin/bash
PY ?= python3
JOBS ?= 6
TIMEOUT ?= 180
INPUTS ?= ../GEOS/inputFiles
BASELINE := docs/refactor/baseline
MATRIX := $(BASELINE)/matrix.jsonl

FAMILY ?= builtin,marmot,mfront
SAMPLE ?=
MODEL ?=
EXTRA :=
ifneq ($(SAMPLE),)
EXTRA += --sample $(SAMPLE)
endif
ifneq ($(MODEL),)
EXTRA += --model $(MODEL)
endif
ifeq ($(FAILED_ONLY),1)
EXTRA += --failed-only
endif

.PHONY: help setup catalog samples models learn test test-fast test-smoke test-matrix test-ui coverage report clean

help:
	@grep -E '^#   ' $(MAKEFILE_LIST) | sed 's/^#   //'

setup:
	bash scripts/setup.sh

catalog:
	$(PY) scripts/generate_catalogs.py --inputs $(INPUTS) \
		--out $(BASELINE)/catalog.json
	$(PY) scripts/generate_compat.py --inputs $(INPUTS) \
		--out $(BASELINE)/compat_matrix.json

samples:
	$(PY) scripts/sample_report.py --inputs $(INPUTS) \
		--out docs/SAMPLE_READINESS.md

models:
	$(PY) scripts/model_report.py --inputs $(INPUTS) \
		--out docs/models

# learn runtime rules from the matrix, then refresh every derived document
learn:
	$(PY) scripts/learn_compat.py
	$(PY) scripts/generate_compat.py --inputs $(INPUTS) \
		--out $(BASELINE)/compat_matrix.json
	$(PY) scripts/baseline_taxonomy.py --matrix $(MATRIX) \
		--out $(BASELINE)/taxonomy.json
	$(PY) scripts/sample_report.py --inputs $(INPUTS) \
		--out docs/SAMPLE_READINESS.md

# --------------------------------------------------------------- fast tier --
test-fast:
	$(PY) tests/run_all.py

test-ui:
	$(PY) tests/run_all.py webapp

test: test-fast

# --------------------------------------------------------------- integration --
test-smoke:
	$(PY) scripts/baseline_matrix.py --inputs $(INPUTS) \
		--results $(MATRIX) --one-per-family \
		--families $(FAMILY) --jobs $(JOBS) --timeout 120 \
		--prep-timeout 300 $(EXTRA)

test-matrix:
	$(PY) scripts/baseline_matrix.py --inputs $(INPUTS) \
		--results $(MATRIX) \
		--families $(FAMILY) --jobs $(JOBS) --timeout $(TIMEOUT) \
		--prep-timeout 600 $(EXTRA)

coverage:
	$(PY) scripts/run_coverage.py --min-line 90 --html docs/coverage.html

report:
	$(PY) scripts/baseline_taxonomy.py --matrix $(MATRIX) \
		--out $(BASELINE)/taxonomy.json
	$(PY) scripts/make_report.py --matrix $(MATRIX) \
		--baseline $(BASELINE)/matrix_baseline.jsonl 2>/dev/null || \
	$(PY) scripts/make_report.py --matrix $(MATRIX)

clean:
	rm -rf $(BASELINE)/work
