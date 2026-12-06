# erechnung-ai

**Local-first e-invoicing for German mid-sized businesses.** A reference implementation for turning incoming invoices into reviewable accounting drafts and issuing validated ZUGFeRD from ERP data.

[![Repository checks](https://github.com/artemsemdev/erechnung-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/artemsemdev/erechnung-ai/actions/workflows/ci.yml) [![MIT license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[Delivery scope](docs/scope.md) · [Roadmap](ROADMAP.md) · [Delivery board](https://github.com/users/artemsemdev/projects/4/views/3) · [Reference invoices](samples/README.md)

## Why it exists

An accounts payable team can receive XRechnung XML, a ZUGFeRD PDF with embedded invoice data, and scanned invoices in the same week. Each document needs checking before the tax adviser can import a booking batch into DATEV. This project tests whether one company-managed server can reduce manual entry while giving reviewers a clear record of every figure and decision.

Germany's domestic B2B e-invoicing transition began in 2025. Reception and issuance are subject to different rules, scope and exceptions. [Federal Ministry of Finance FAQ](https://www.bundesfinanzministerium.de/Content/DE/FAQ/e-rechnung.html)

## What the pilot delivers

| Workflow | Deliverable |
| --- | --- |
| Receive a structured invoice | Read XRechnung UBL/CII and ZUGFeRD EN16931. Show validation results and trace fields to their XML source. |
| Review a PDF or scan | Extract candidates locally. Show the source page, highlight missing or inconsistent fields, and allow correction before approval. |
| Hand off to accounting | Propose accounts from a customer mapping and export an approved DATEV Buchungsstapel file. |
| Issue an e-invoice | Map versioned ERP CSV to ZUGFeRD PDF/A-3 with embedded CII. Verify the container, profile and business values before release. |
| Deploy and recover offline | Load the checksum-sealed release on Linux amd64. Replay the review workflow, restore originals and pending reviews, and verify export replay. |

**Project stage.** The v0.1.0 portfolio release demonstrates screened intake, German-language review, approved EXTF generation and outbound ZUGFeRD on public and synthetic invoices. The scorecard records automated results. M4 provides the reconciliation and operating protocols for a named DATEV importer and a supervised company pilot. Both qualifications depend on external evidence. [Release v0.1.0](https://github.com/artemsemdev/erechnung-ai/releases/tag/v0.1.0) · [Measured scorecard](docs/pilot/scorecard.md) · [DATEV test protocol](docs/pilot/datev-qualification.de.md) · [Customer pilot](docs/pilot/kundenpilot.de.md)

Follow the issue branches through implementation and integration. [M1 delivery history](docs/m1-delivery-history.md) · [M2 delivery history](docs/m2-delivery-history.md) · [M3 delivery history](docs/m3-delivery-history.md)

The delivery plan includes supplier bank verification, an early ERP-to-ZUGFeRD proof and original-document traceability for accounting. [De-identified discovery notes](docs/discovery/field-findings.md) · [Decision brief for German executives](docs/pilot/entscheidungsvorlage.de.md)

## Design

[![Pilot target architecture. Screened intake routes supplier files to structured or visual processing, or places them on hold. Human approval gates the DATEV handoff. The separate outbound path validates ZUGFeRD before release.](docs/architecture/pilot.svg)](docs/architecture/README.md)

- **Deterministic processing comes first.** Structured invoices bypass inference. Scans go to manual review by default. In the measured CPU experiment, Qwen recovered invoice IDs on four of six scans and abstained on all six gross amounts and IBANs. [Results and model decision](docs/decisions/0007-local-vision-profile.md) · [Failure analysis](docs/failure-analysis.md)
- **Approval is bound to an invoice revision.** LangGraph and PostgreSQL resume pending reviews after a restart. An EXTF batch records the approved revision and mapping. Retrying a permitted download returns identical bytes.
- **Supplier bank changes require independent verification.** Structured intake holds a transfer invoice whose IBAN conflicts with independently verified supplier master data. [Bank-detail decision](docs/decisions/0004-supplier-bank-details.md)
- **Validation is format-specific.** KoSIT covers the supported XRechnung rule set. Mustang checks the ZUGFeRD profile and PDF/A container. An invalid or unavailable validation step blocks release.
- **Supplier input is untrusted.** An isolated, no-egress worker screens files before decoding and rendering. The optional model can propose fields only. The server enforces current holds at preview, approval and export. [M2 trust boundaries](docs/architecture/README.md#incoming-document-security-m2) · [Security test evidence](docs/m2-security-evidence.md)
- **The deployment target is one offline-capable host.** Customer documents and audit records stay on the host. Hosted LangSmith is an optional development integration for approved reference and synthetic data.

[System architecture](docs/architecture/README.md) · [Architecture decisions](docs/decisions/README.md) · [Evaluation plan](docs/evaluation.md)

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

## Contributing

Start with the [open issues](https://github.com/artemsemdev/erechnung-ai/issues) or see [how to contribute](CONTRIBUTING.md). Use the [security policy](SECURITY.md) for private vulnerability reports. The project is MIT-licensed. Third-party fixture terms are documented alongside the [samples](samples/README.md).
