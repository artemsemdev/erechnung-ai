# ADR 0006 · Process supplier invoices as untrusted input

**Status.** Proposed for M2. The security controls below are planned. The M1 baseline is listed separately.

## Context and scope

An external supplier, compromised mailbox or mistaken operator can submit a document through a pilot intake channel. The document can harm the host during decoding, mislead extraction, or supply plausible financial data that changes a payment or booking decision. The assets are original invoice bytes, other invoices, supplier master data, approval and export authority, and availability on a single company-managed host. Treat names, extensions, sender claims, embedded content and all derived values as untrusted. A valid format or a matching SHA-256 provides format or integrity evidence. Supplier identity, invoice truth and permission to book require separate evidence. [OWASP file upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) · [Supplier bank details](0004-supplier-bank-details.md)

M1 already limits input size, page trees, PDF streams and attachments, rejects unsafe XML constructs and encrypted PDFs, invokes pinned KoSIT and Mustang with timeouts, retains original bytes and enforces supplier bank policy. Its normal CLI still classifies and parses inside the application process. It has no enforced worker sandbox, local malware scan, OCR or inference boundary. M2 adds the security boundary before exposing visual processing or customer intake. [M1 verification](../m1-verification.md)

## Decision

```mermaid
flowchart LR
    Input[Supplier document] --> Admission[Bounded admission]
    Admission --> Screening[Isolated malware screening]
    Screening --> Parsing[Isolated parsing and format routing]
    Parsing --> Structured[Structured validation and fields]
    Parsing --> Visual[Bounded rendering and OCR]
    Visual -->|Evidence sufficient| Policy[Domain checks and approval policy]
    Visual -->|Fallback needed| Extraction[Local visual model]
    Structured --> Policy
    Extraction --> Policy
    Policy --> Export[Approved revision eligible for export]
    Screening --> Hold[Quarantine or defer with reason]
    Parsing --> Hold
    Policy --> Hold
```

### Before full parsing, rendering or OCR

1. **Admit bytes into restricted storage.** A bounded copy accepts supported PDF and XML envelopes by content, with an explicit allowlist. It uses a server-generated identifier, disallows path and symlink indirection from spool entries, and computes SHA-256 only on complete captured bytes. Extensions and MIME claims inform triage. The broker performs only shallow checks before dispatch. Store originals in a restricted local area with separate operator access, quotas and a retention policy. The public demo uses reference and synthetic files. An over-limit or incomplete submission produces a bounded event without retaining the oversized body.
2. **Scan and parse under containment.** The broker gives a worker one file through a bounded local interface. The scanner, PDF/XML parser, Java validators, renderer and OCR run as unprivileged workers with enforced filesystem, process, memory, CPU, time, output and network restrictions. Each job gets read-only input, a bounded private scratch space and no credentials, shared invoice store, host mounts or network egress. Deny external XML resolution and PDF actions at the parser and renderer. A local malware scanner for externally supplied pilot files runs under equivalent containment before the first full parser. A hit quarantines the file. An unavailable or stale scanner defers processing and alerts the operator. Track the engine and signature-set versions. M3 tests offline artifact provisioning and the site's freshness policy. [OWASP file content validation](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html#file-content-validation)
3. **Carry provenance across transformations.** Bind the admitted hash to the security-policy version, rule outcomes and exact derivative passed onward. Preserve authoritative embedded CII for supported ZUGFeRD, subject to the same worker limits. Create bounded raster previews as needed. Keep active content and attachments out of previews and model input. A recognized hybrid with missing, malformed or ambiguous invoice XML stays on the structured exception path. An observed mismatch in critical values between visual evidence and XML becomes a hold. Mark a comparison that was skipped as unverified, independently of format conformance. [Deterministic routing](0001-deterministic-document-routing.md)

Reuse the M1 starting ceilings of 20 MiB per file, 100 PDF pages and 4 MiB per embedded XML for initial tests. Set and test additional budgets before enabling the visual pilot on a named Linux profile. These include expanded bytes, raster dimensions and total pixels, scratch, process count, worker time and concurrency. Measure the effect on valid multipage invoices. Reject or defer over-budget jobs without treating partially parsed or truncated content as complete.

### Before and after inference

Keep structured invoices on the deterministic path. The extraction service hands the local model one invoice at a time as bounded raster pages or text with field provenance. It uses a fixed, versioned schema and keeps prompts separate from document content at the API boundary. The runtime has no tools, shell, URL resolution, external egress, access to other invoices, payment or export credentials, supplier-master writes, or shared conversation memory. The application opens only the private inference transport. Disable external inference fallback and hosted tracing for customer data.

Treat model output as untrusted. Accept only the bounded field-candidate schema, reject unknown keys and invalid types, and verify that evidence refers to the current document and valid page or region. Use deterministic amount, duplicate and bank checks. Missing or conflicting evidence requires abstention or review. Suspicion signals in text or images can send a case to manual review. A signal-free result still crosses the same restricted boundary. A syntactically valid response cannot approve an invoice, select a bank account or counterparty, write a booking, or trigger export. [OWASP prompt injection](https://genai.owasp.org/llm2026/llm012026-prompt-injection/) · [OWASP excessive agency](https://genai.owasp.org/llm2026/llm032026-excessive-agency/) · [OWASP improper output handling](https://genai.owasp.org/llm2026/llm102026-improper-output-handling/)

### Decisions, review and operations

| Security outcome | Application behavior |
| --- | --- |
| Admitted | Permit the next bounded stage on the same bytes and security-policy version. Continue format and business checks independently. |
| Unsupported | Record the reason and route to an explicit exception path without parsing in another lane automatically. |
| Quarantined | Isolate the original and disable render, inference, approval and export. Show a reason code and an authorized operator recovery path. Ordinary AP approval cannot clear quarantine. Reprocess only through the checks under the current policy with an auditable action. |
| Deferred | Stop on a missing dependency, worker failure or capacity limit. Record a bounded retry decision. Exhausted retries stay held with an operator action. |
| Review required | Require a human decision for ambiguous extraction, suspected manipulation or visual and structured disagreement. Show safe derivatives when available. Run business checks again on the reviewed revision. |

The review UI renders local inert derivatives and encodes text. Disable remote resources and automatic links or previews. Reject malformed or unauthorized state transitions on the server. Re-check the active hold and approved revision before export, including retries, restart and supplier-master changes. A visually extracted invoice needs explicit revision-bound approval during the pilot. Changing verified bank data has its own independently authorized workflow. [Review and export](0002-review-and-export.md) · [Bank-detail decision](0004-supplier-bank-details.md)

Record an internal receipt or submission ID, stage, disposition, rule code, worker and policy versions, timing, outcome and operator actions. Make metrics aggregate and keep raw text, images, full IBAN, prompts and model responses out of routine logs and traces. Secure originals, quarantine, derivatives and backups under the site's access and retention rules. The site assigns a quarantine operator and approves the offline scanner update and recovery path before customer data is accepted. [Local telemetry](0003-evaluation-and-telemetry.md)

## Threats and verification

| ID | Threat surface | Planned control and acceptance evidence |
| --- | --- | --- |
| T1 | Misidentified input, untrusted names, duplicate and partial submissions | Envelope, bounded copy, storage isolation and version-bound receipts. Unit and component checks cover ambiguous or unsupported formats, oversized and interrupted input, and concurrent replay under the declared policy. |
| T2 | Malicious or malformed PDF/XML, encrypted input, active objects, unsafe embedding or external references | Local screening, parser policies and isolated workers. Synthetic cases and harmless scanner test signals exercise block and defer paths. Assert that held files never reach render, OCR or inference. Official KoSIT and FeRD examples still take their expected paths. |
| T3 | Resource exhaustion and parser, renderer or validator failure | Stage and cumulative quotas, clean worker cancellation and queue backpressure. Inject safe timeout and limit conditions. Prove a blocked job releases its resources and service can process the next good file. |
| T4 | Indirect prompt injection in PDF text, scanned pixels, annotations or encoded links | Treat all document content as data and constrain the local model and downstream authority. Use paired benign and policy-labeled synthetic fixtures across text and image inputs. Measure suspicious routing, abstention and clean-case review load. Assert zero unauthorized transitions, external calls or cross-document disclosure on the suite. |
| T5 | Untrusted extractor output, unsafe preview, hidden or conflicting field evidence | Reject extra output fields and invalid provenance, render inert previews and hold critical mismatches. Contract and review tests check invalid output, stale revision, disabled automatic navigation and edit or export authorization. |
| T6 | Supplier or bank fraud, duplicate booking and stale sign-off | Independently verified master data, active holds and revision-bound export. Check valid-but-mismatching bank details, a changed master after approval and export retries. Assert zero export rows for quarantined or held revisions in the suite. |
| T7 | Invoice exposure through worker access, telemetry, offline recovery or operator error | Least privilege and storage boundaries, no egress, local audit with redaction, scoped operator actions and backup verification. Rehearse unavailable scanning, disallowed outbound connectivity and quarantine retained across restore. |

## Alternatives and residual risk

- A signature scan and keyword filter provide useful signals. Versioned rules and a clean scan leave unknown parser defects and novel injection patterns in scope. Mandatory containment and application-level authorization limit their effect.
- A cloud scanning or inference service adds a data transfer for supplier invoices. M2 uses local execution and the handover tests offline operation.
- A reconstructed copy is useful for review. Keep the original as accounting evidence and apply reconstruction only to derivatives because changing the source can change visible evidence or hybrid invoice semantics.

Parser and runtime defects, visual deception and schema-valid inaccurate extraction remain possible. Release evidence records the tested profiles, policy and fixture versions, actual outcomes and residual risks. Zero forbidden effects on a frozen suite is a regression criterion for that suite. Measure false quarantines, review load and model abstention by stratum with counts and denominators. [NIST AI 600-1](https://doi.org/10.6028/NIST.AI.600-1)

## Delivery order

M2 starts with [admission and quarantine #54](https://github.com/artemsemdev/erechnung-ai/issues/54), then [isolated scanning and parsing #55](https://github.com/artemsemdev/erechnung-ai/issues/55). This gates text and OCR work. [Bounded inference #56](https://github.com/artemsemdev/erechnung-ai/issues/56) gates Qwen evaluation. [Review and export guards #57](https://github.com/artemsemdev/erechnung-ai/issues/57) depend on the security decision and durable review state. [Security regression evidence #58](https://github.com/artemsemdev/erechnung-ai/issues/58) joins the required M2 evaluation before readiness is reported.

M3 packages the controls, authenticated offline updates and operator procedures in [#20](https://github.com/artemsemdev/erechnung-ai/issues/20), then rehearses containment and recovery in [#27](https://github.com/artemsemdev/erechnung-ai/issues/27). M4 uses this evidence before accepting customer documents. [Roadmap](../../ROADMAP.md) · [Acceptance plan](../acceptance.md)
