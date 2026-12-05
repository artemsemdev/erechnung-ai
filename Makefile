PYTHON ?= python3
UV ?= uv
UV_RUN = $(UV) run --locked

.PHONY: check check-invoice-data test test-integration fetch-samples fetch-validators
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

test:
	$(UV_RUN) ruff format --check src tests scripts samples/m1/generate.py
	$(UV_RUN) ruff check src tests scripts samples/m1/generate.py
	$(UV_RUN) mypy src tests scripts samples/m1/generate.py
	$(UV_RUN) python samples/m1/generate.py --check
	$(UV_RUN) pytest -m 'not integration'

test-integration:
	$(UV_RUN) pytest -m integration
