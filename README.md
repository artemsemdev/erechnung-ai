# erechnung-ai

**Local-first e-invoicing for German mid-sized businesses.** A reference implementation for turning incoming invoices into reviewable accounting drafts and issuing validated ZUGFeRD from ERP data.

[![Repository checks](https://github.com/artemsemdev/erechnung-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/artemsemdev/erechnung-ai/actions/workflows/ci.yml) [![MIT license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[Delivery scope](docs/scope.md) · [Roadmap](ROADMAP.md) · [Delivery board](https://github.com/users/artemsemdev/projects/4/views/3) · [Reference invoices](samples/README.md)

## Why it exists

An accounts payable team can receive XRechnung XML, a ZUGFeRD PDF with embedded invoice data, and scanned invoices in the same week. Each document needs checking before the tax adviser can import a booking batch into DATEV. This project tests whether one company-managed server can reduce manual entry while giving reviewers a clear record of every figure and decision.

Germany's domestic B2B e-invoicing transition began in 2025. Reception and issuance are subject to different rules, scope and exceptions. [Federal Ministry of Finance FAQ](https://www.bundesfinanzministerium.de/Content/DE/FAQ/e-rechnung.html)

## What the pilot will demonstrate

| Workflow | Deliverable |
| --- | --- |
| Receive a structured invoice | Read XRechnung UBL/CII and ZUGFeRD EN16931. Show validation results and trace fields to their XML source. |
| Review a PDF or scan | Extract candidates locally. Show the source page, highlight missing or inconsistent fields, and allow correction before approval. |
| Hand off to accounting | Propose accounts from a customer mapping and export an approved DATEV Buchungsstapel file. |
| Issue an e-invoice | Map a bounded ERP CSV format to ZUGFeRD PDF/A-3 with embedded CII. Release the file after validation and a business-value round trip. |

**Project stage.** Delivery scope, architecture decisions, contributor checks and reference fixtures are available. Application features and pilot measurements are scheduled on the roadmap.

The delivery plan includes supplier bank verification, an early ERP-to-ZUGFeRD proof and original-document traceability for accounting. [De-identified discovery notes](docs/discovery/field-findings.md) · [Decision brief for German executives](docs/pilot/entscheidungsvorlage.de.md)

## Design

[![Pilot target architecture. Supplier files take the structured or visual route before approval and DATEV export. ERP data goes through generation and validation before ZUGFeRD release. Both paths run on a company-managed host.](docs/architecture/pilot.svg)](docs/architecture/README.md)

- **Deterministic processing comes first.** Structured invoices bypass inference. A local Qwen vision-language model proposes fields for difficult PDFs and scans. It returns typed values and source evidence, with support for abstention.
- **Approval is bound to an invoice revision.** LangGraph and PostgreSQL are planned for resumable review. A booking batch requires explicit approval and records the reviewed revision and customer mapping.
- **Supplier bank changes require independent verification.** The planned approval and export checks hold an invoice whose IBAN conflicts with verified supplier master data. [Bank-detail decision](docs/decisions/0004-supplier-bank-details.md)
- **Validation is format-specific.** KoSIT covers the supported XRechnung rule set. Mustang checks the ZUGFeRD profile and PDF/A container. An invalid or unavailable validation step blocks release.
- **The deployment target is one offline-capable host.** Customer documents and audit records stay on the host. Hosted LangSmith is an optional development integration for approved reference and synthetic data.

[System architecture](docs/architecture/README.md) · [Architecture decisions](docs/decisions/README.md) · [Evaluation plan](docs/evaluation.md)

## Try the current repository

Clone the project and run the fixture checks with Make and `shasum`.

```sh
git clone https://github.com/artemsemdev/erechnung-ai.git
cd erechnung-ai
make check
```

The check verifies the vendored KoSIT files against pinned hashes and rejects tracked files under `data/real/`. The sample guide explains how to download the FeRD hybrid reference and repeat validation with the upstream tools. [Sample and validation guide](samples/README.md)

## Contributing

Start with the [open issues](https://github.com/artemsemdev/erechnung-ai/issues) or see [how to contribute](CONTRIBUTING.md). Use the [security policy](SECURITY.md) for private vulnerability reports. The project is MIT-licensed. Third-party fixture terms are documented alongside the [samples](samples/README.md).
