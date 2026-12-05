PYTHON ?= python3

.PHONY: check fetch-samples
check:
	cd samples && shasum -a 256 -c SHA256SUMS

fetch-samples:
	$(PYTHON) scripts/fetch_reference_samples.py
