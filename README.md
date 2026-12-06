# erechnung-ai

**Local-first e-invoicing for German accounts payable.** Receive XRechnung, ZUGFeRD and scans, review them beside the source document, export an approved booking batch, and issue validated ZUGFeRD from ERP data.

[![German review screen showing a synthetic scan beside editable invoice fields and source evidence.](docs/pilot/media/invoice-review.png)](docs/pilot/demo-tour.md)

**Try it.** Run `make demo` from the repository root to open the German review queue with synthetic and public invoices. Review a scan, see a supplier-bank hold, and download an approved EXTF. [Demo prerequisites and walkthrough](docs/pilot/interactive-demo.md) · [10-second tour](docs/pilot/demo-tour.md)

## What you can verify

| Result | Scope and evidence |
| --- | --- |
| **0 of 12** false-ready cases | Frozen extraction corpus with six digital PDFs and six scans. Eight were routed to manual review. [Failure analysis](docs/failure-analysis.md) |
| **Same bytes on EXTF retry** | The demo approves a synthetic invoice, compares two downloads, and checks that a subsequent supplier-bank change blocks export. [Automated demo check](docs/pilot/interactive-demo.md#verify-the-flow-automatically) |
| **2 of 2** issued invoices validated | Synthetic ERP inputs produced ZUGFeRD with valid PDF/A-3 containers and embedded XML. The installed-CLI tests also exercise withheld batches. [Outbound evidence](docs/pilot/erp-fixture-fit.md) |
| **4 originals recovered** | The v0.1.0 Linux amd64 rehearsal restored four original hashes, a pending review and a quarantine. [Recorded release replay](https://github.com/artemsemdev/erechnung-ai/releases/download/v0.1.0/offline-rehearsal.json) |

[Measured scorecard](docs/pilot/scorecard.md) · [Portfolio case](docs/pilot/portfolio-closeout.md) · [Download v0.1.0](https://github.com/artemsemdev/erechnung-ai/releases/tag/v0.1.0)

## Why it exists

An accounts payable team can receive XRechnung XML, a ZUGFeRD PDF and scanned invoices in the same week. Each document needs checking before handoff to accounting. Field interviews surfaced uncertainty around bank-detail changes, traceability to the original invoice and ERP issuance. Those findings shaped the bank-change hold, the local receipt and the early outbound proof. [Discovery decisions](docs/discovery/field-findings.md) · [German executive brief](docs/pilot/entscheidungsvorlage.de.md)

Germany's domestic B2B e-invoicing transition began in 2025. Reception and issuance are subject to different rules, scope and exceptions. [Federal Ministry of Finance FAQ](https://www.bundesfinanzministerium.de/Content/DE/FAQ/e-rechnung.html)

## Engineering decisions

[![Architecture showing screened intake, accountable review and separately validated outbound issuance.](docs/architecture/pilot.svg)](docs/architecture/README.md)

- **Structured invoices bypass inference.** KoSIT and Mustang validate the supported formats. In the pinned Qwen experiment invoice IDs were recovered on four of six scans. Gross amounts and IBANs remained unresolved on all six, so scans default to manual review. [Model decision](docs/decisions/0007-local-vision-profile.md)
- **Supplier files cross a screening boundary.** A limited, no-egress worker screens files before decoding and rendering. The optional model proposes fields through a constrained interface. [Security architecture](docs/architecture/README.md#incoming-document-security-m2) · [Security tests](docs/m2-security-evidence.md)
- **A person approves a specific invoice revision.** LangGraph and PostgreSQL resume pending work. The server rechecks current holds before export, including conflicts with independently verified supplier bank details. [Invoice lifecycle](docs/architecture/invoice-lifecycle.md) · [Bank-detail decision](docs/decisions/0004-supplier-bank-details.md)
- **Deployment targets one offline-capable host.** The offline rehearsal keeps documents and audit records local. Hosted LangSmith is an optional development integration for approved reference and synthetic data. [Deployment architecture](docs/architecture/README.md)

[Architecture decisions](docs/decisions/README.md) · [Evaluation plan](docs/evaluation.md) · [Repository checks](https://github.com/artemsemdev/erechnung-ai/actions/workflows/ci.yml)

## Replay the release offline

Download the Linux amd64 archive and `SHA256SUMS` from the release. On a native Linux amd64 host with Docker Engine and Compose v2, verify the archive, unpack it into an empty directory and run the synthetic workflow. It loads the packaged images and runs the services with network mode `none`. The archive contains the validators and fixtures, including the KoSIT reference sample. [Install and replay](docs/pilot/v0.1.0-walkthrough.md) · [German operator guide](docs/pilot/betrieb-und-einfuehrung.de.md)

## Run structured intake

Use Python 3.13 or newer, [uv](https://docs.astral.sh/uv/), Java 21 and Make. Provision the checksum-pinned tools, then submit an official KoSIT sample with the synthetic supplier master.

```sh
git clone https://github.com/artemsemdev/erechnung-ai.git
cd erechnung-ai
uv sync --locked
make fetch-validators
uv run --locked erechnung-ai ingest samples/kosit/01.01a-INVOICE_ubl.xml \
  --supplier-master samples/m1/supplier-master.json
```

The command records the original bytes and decision in a company-local SQLite file under `.local/`. The output is JSON with the SHA-256 receipt, format and profile, validator and findings, normalized invoice and field evidence. The KoSIT example is accepted with a visible validator warning. The same bytes get the same receipt when submitted again.

Run `make check test` for fast checks, including unit and component tests. After `make fetch-samples PYTHON='uv run --locked python'`, run `make test-integration` for reference mapping and end-to-end tests with the installed command, SQLite and real KoSIT and Mustang validators. [Test suites, expected outcomes and exit codes](docs/m1-verification.md#test-suites) · [Schema](docs/architecture/intake-contract.md)

## Limits and future site evidence

The published v0.1.0 deployment was rehearsed on native Linux amd64. The fixture scorecard covers the declared examples and supported profiles. A live company pilot, a run with a named DATEV importer, and timed human reviews remain future site evidence. [Deployment decision](docs/pilot/portfolio-closeout.md#evidence-required-for-a-future-site) · [German executive brief](docs/pilot/entscheidungsvorlage.de.md)

## Delivery history and handover

Review the issue branches and milestone merges. [M1](docs/m1-delivery-history.md) · [M2](docs/m2-delivery-history.md) · [M3](docs/m3-delivery-history.md) · [M4](https://github.com/artemsemdev/erechnung-ai/commits/history/m4-portfolio-closeout) · [M5](https://github.com/artemsemdev/erechnung-ai/commits/history/m5-portfolio-demonstration) · [Delivery board](https://github.com/users/artemsemdev/projects/4/views/3)

The [German operator guide](docs/pilot/betrieb-und-einfuehrung.de.md) covers installation and recovery. The [scope](docs/scope.md), [acceptance matrix](docs/acceptance.md), and [fixture catalog](samples/README.md) document supported cases and provenance. The repository is MIT-licensed. See [Contributing](CONTRIBUTING.md) and use the [security policy](SECURITY.md) for private vulnerability reports.
