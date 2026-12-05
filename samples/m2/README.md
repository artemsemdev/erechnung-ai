# Synthetic PDF and scan benchmark

The 12 generated invoices represent two fictional suppliers and two layout families. The development and held-out splits have disjoint supplier and template families. Build rules and prompts on development cases. Reserve held-out cases for the recorded comparisons. The values are synthetic, including the IBAN for a dummy bank code. The generator and files are covered by the repository license.

| Split | Text PDF | Raster-only PDF | Special cases |
| --- | ---: | ---: | --- |
| Development | 3 | 3 | Multipage table, rotated scan, low contrast, missing gross |
| Held-out | 3 | 3 | Multipage table, rotated low-contrast scan, simulated handwritten mark, conflicting gross |

The [manifest](manifest.json) stores byte hashes and the generator seed. The `fields` entries identify the expected normalized value, page and printed text. Missing or conflicting values are `null` and need review. A complete extraction does not establish approval or booking eligibility. All amounts use EUR and one VAT rate so the corpus tests extraction rather than replacing the structured accounting fixtures.

```sh
uv run --locked python samples/m2/generate_corpus.py --output .local/m2-corpus
uv run --locked pytest tests/test_m2_corpus.py
```

The generator fixes the source layout, values, page rotation and raster variation. The vendored manifest pins the exact bytes used for comparison. Regenerating under a different PDF or raster library version can change encoding even when the displayed input is equivalent. Publish the exact manifest used for any reported experiment.

Poppler spot checks confirmed the total of EUR 157.08 on page 2 of `dev-multipage`, the invoice ID and total of EUR 214.20 in `hold-rotated`, and the separate simulated mark below the invoice totals in `hold-annotation`.
