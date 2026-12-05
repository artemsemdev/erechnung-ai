# M1 structured intake verification

The structured intake command processes XRechnung UBL/CII and the ZUGFeRD EN16931 hybrid baseline locally on CPU. It retains original bytes and source sightings with one receipt per SHA-256. A new supplier-master revision can refresh the decision on that receipt. The database retains masked bank evidence from the prior decision.

## Provision and reproduce

Use Python 3.13 or newer, uv, Java 21 and Make. Provisioning needs access to the pinned artifacts. The intake command uses the local copies.

```sh
uv sync --locked
make fetch-validators
make fetch-samples PYTHON='uv run --locked python'
make check test test-integration
```

Compare the two syntaxes using separate intake databases. They represent the same business invoice.

```sh
uv run --locked erechnung-ai ingest samples/kosit/01.01a-INVOICE_ubl.xml \
  --store .local/m1/ubl.sqlite3 --supplier-master samples/m1/supplier-master.json
uv run --locked erechnung-ai ingest samples/kosit/01.01a-INVOICE_uncefact.xml \
  --store .local/m1/cii.sqlite3 --supplier-master samples/m1/supplier-master.json
uv run --locked erechnung-ai ingest samples/downloaded/ferd-2.5.2.pdf \
  --store .local/m1/ferd.sqlite3
```

The first two commands return `accepted`. The FeRD command returns `needs_review` and exits with code 2 because its valid XML leaves the payment method open. Run the UBL command again with `--source second-channel` to see the same receipt and `already_received: true`.

| Exit code | Result |
| --- | --- |
| 0 | `accepted` by structured intake with any validator warnings retained |
| 2 | `needs_review`, including ambiguous business cases or duplicate candidates |
| 3 | `blocked`, including invalid validation, validator timeout or a bank-detail hold |
| 4 | `unsupported` format, profile or visual route for M1 |
| 1 | Operational error on stderr, including unreadable or oversized input |

## Acceptance evidence

A local CPU run on macOS arm64 with Python 3.13.18 and Temurin Java 21.0.11 passed 76 unit tests and four integration tests. The integration suite completed in about 81 seconds on that host. This is a test-run duration.

| Scenario | Observed outcome |
| --- | --- |
| Official KoSIT pair | KoSIT Validator 1.6.3 and XRechnung 3.0.2 rules dated 2026-08-31 accepted UBL and CII. Both retained `BR-DE-TMP-32` and normalized equivalent invoice identifiers, currency, net `314.86`, VAT `22.04` and gross `336.9`. |
| Official FeRD case | Mustang 2.26.0 accepted both PDF/A container and embedded EN16931 XML. The result preserves rates 7% and 19% and gross `529.87`. Payment-method review and `HYBRID_RENDER_UNCHECKED` make the business and visual checks visible. |
| Invalid structured invoice | A schema-invalid UBL submitted through the CLI produced an invalid validator result and a blocked disposition. Tests distinguish malformed bytes and timeout. |
| Duplicate and bank hold | Unit tests confirm one record under concurrent receipt, business-key duplicates across equivalent representations, a checksum-valid bank mismatch that hard-blocks the invoice, and a fresh decision after a verified master revision. Masked audit events retain both decisions. |
| Accounting cases | The [synthetic manifest](../samples/m1/manifest.json) records expected dispositions and checked values for each case. Those cases use a stub validator to exercise domain policy. A hybrid case verifies the embedded-data source while leaving visual comparison explicitly unverified. |

Use the [reference guide](../samples/README.md) for official pinned versions and hashes. The local database and JSON receipts can contain financial data. Use the checked-in synthetic master only with the public KoSIT fixture. A company configures its own independently verified master and operator access before a customer trial.

M1 exposes local intake and a business disposition. The roadmap tracks visual extraction, production review approval, the DATEV exporter and customer importer qualification. [M1 scope](discovery/m1-scope.md) · [Acceptance plan](acceptance.md)
