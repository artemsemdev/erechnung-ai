PYTHON ?= python3

.PHONY: check check-invoice-data fetch-samples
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
