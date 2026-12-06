PYTHON ?= python3
UV ?= uv
UV_RUN = $(UV) run --locked --extra review
QUALITY_PATHS = src tests scripts samples/m1/generate.py samples/m2/generate_corpus.py

.PHONY: check check-invoice-data check-code test test-unit test-component test-reference demo test-demo \
	test-e2e test-integration test-worker test-reviewdb fetch-samples fetch-validators
check: check-invoice-data
	cd samples && shasum -a 256 -c SHA256SUMS

check-invoice-data:
	@tracked_real="$$(git ls-files -- data/real/)" || exit $$?; \
	if [ -n "$$tracked_real" ]; then \
		printf '%s\n' 'Git tracks files under data/real/. Remove them from the index and keep them local.' >&2; \
		exit 1; \
	fi

fetch-samples:
	$(PYTHON) scripts/fetch_reference_samples.py

fetch-validators:
	$(UV_RUN) python scripts/fetch_validators.py

demo: check fetch-validators
	$(UV_RUN) python scripts/run_demo.py

test-demo: check fetch-validators
	$(UV_RUN) python scripts/run_demo.py --check

test: check-code test-unit test-component

check-code:
	$(UV_RUN) ruff format --check $(QUALITY_PATHS)
	$(UV_RUN) ruff check $(QUALITY_PATHS)
	$(UV_RUN) mypy $(QUALITY_PATHS)
	$(UV_RUN) python samples/m1/generate.py --check

test-unit:
	$(UV_RUN) pytest -m 'not component and not integration'

test-component:
	$(UV_RUN) pytest -m component

test-reference:
	$(UV_RUN) pytest -m 'integration and not e2e and not worker and not reviewdb'

test-e2e:
	$(UV_RUN) pytest -m e2e

test-integration: test-reference test-e2e

test-worker:
	$(UV_RUN) pytest -m worker

test-reviewdb:
	$(UV_RUN) pytest -m reviewdb
