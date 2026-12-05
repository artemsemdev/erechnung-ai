# Synthetic M1 accounting cases

The [versioned manifest](manifest.json) records each case ID, document digest, expected normalized values, findings, disposition and required source evidence. All documents here are generated from scratch. They use fictional suppliers, dates and values.

The application test runs the normal structured intake entry point with a stub validator. Its findings describe the implemented intake policy. Run the separate KoSIT and FeRD integration cases to test the external validators. An accepted fixture has passed the synthetic application checks. Booking treatment and applicability of tax rules require process-owner confirmation.

| Case family | Test boundary |
| --- | --- |
| Skonto | Explicit CII date and period, a recognized UBL marker without a verified start date, and ambiguous free text |
| VAT | Two valid VAT buckets, an inconsistent VAT total, reverse charge below EUR 250, and a distinct zero-rate case |
| Corrections | Self-billing, corrected invoice with a source-invoice reference, and credit note with a missing reference |
| Small invoices | EUR 250.00, EUR 250.01 and reverse charge at EUR 249.00. The size flag marks a review candidate for the simplified rules. See [§ 33 UStDV](https://www.gesetze-im-internet.de/ustdv_1980/__33.html). |
| Hybrid data | A synthetic PDF displays EUR 999.00 and embeds EUR 357.00. The parser reads the embedded total and records that visual comparison did not run. The fixture establishes source precedence, and the FeRD reference exercises actual hybrid validation. |

From the repository root, run `uv run python samples/m1/generate.py --check` to verify reproducibility and `uv run pytest -q tests/test_domain_fixtures.py` to replay the application decisions. Run the generator without `--check` after updating a case or intentionally refreshing the locked PDF writer.
