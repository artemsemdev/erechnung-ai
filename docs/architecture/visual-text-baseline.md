# Deterministic text baseline

Run `erechnung-ai extract-text RECEIPT` after the current admission revision passes the isolated worker. The command consumes the worker's bounded digital text and page evidence. A raster-only page routes to visual fallback. Competing values route to manual review. Missing values stay missing. Fields returned to the local operator are still unapproved candidates.

The baseline replayed the pinned [synthetic PDF corpus](../../samples/m2/manifest.json) with Python 3.13 and the locked pypdf parser. Exact checks compare the normalized value and page against the manifest, including explicit abstention on missing or ambiguous fields.

| Split | Digital PDFs | Exact field and page checks | Ready for review | Needs fallback | Manual review |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 3 | 24/24 | 2 | 4 | 0 |
| Held-out | 3 | 24/24 | 2 | 3 | 1 |

Routing counts cover six documents per split, including three raster-only scans in each. The adjacent conflicting totals in `hold-ambiguous` were retained as a post-run regression case. The results describe this synthetic corpus. The Linux worker integration independently checks coordinates for the gross total on page 2 of `dev-multipage`. Operational latency and fallback comparison follow in [#12](https://github.com/artemsemdev/erechnung-ai/issues/12) and [#17](https://github.com/artemsemdev/erechnung-ai/issues/17).
