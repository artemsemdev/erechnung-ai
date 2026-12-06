# Changelog

## v0.1.0 · 2026-12-06

The first portfolio release covers local accounts payable review, approved EXTF generation and outbound ZUGFeRD issuance on Linux amd64. Follow the [walkthrough](https://github.com/artemsemdev/erechnung-ai/blob/v0.1.0/docs/pilot/v0.1.0-walkthrough.md) to replay the release fixtures.

### Features

- Receive XRechnung UBL/CII and ZUGFeRD EN 16931 with pinned validators, original-byte receipts and field evidence.
- Screen documents in a restricted worker. Keep quarantined files out of preview, OCR, inference and export. Hold transfer invoices with changed supplier bank details for independent verification.
- Correct and approve drafts in the German review queue. Preserve revision-bound approval, checkpoints and idempotent DATEV EXTF generation.
- Issue ZUGFeRD PDF/A-3 from the versioned ERP CSV profile. Validate the container and embedded XML and reconcile the result with ERP values before publishing a PDF.

### Evaluations

- Benchmark extraction and abstention by lane across twelve frozen PDF and scan fixtures.
- Rehearse a structured import, an approved scan, two issued PDFs and restore on an offline Linux stack. The AP scorecard reports scripted results with zero human timing observations.

### Operations

- Ship a sealed image archive, three CycloneDX SBOMs, Trivy reports, checksums and a release-specific terminal walkthrough.
- Document deployment, scanner provisioning, backup and restore, and rollback in the [German operator guide](https://github.com/artemsemdev/erechnung-ai/blob/v0.1.0/docs/pilot/betrieb-und-einfuehrung.de.md).
- Track the [DATEV importer qualification](https://github.com/artemsemdev/erechnung-ai/issues/26) and the [supervised company pilot](https://github.com/artemsemdev/erechnung-ai/issues/33) as M4 work.
