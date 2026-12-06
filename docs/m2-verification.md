# M2 reviewable AP pilot verification

The M2 pilot starts from a locally controlled spool. Use only approved public or synthetic invoices for the portfolio. Follow the [M2 delivery sequence](../ROADMAP.md#security-work-in-m2) and the [untrusted invoice decision](decisions/0006-untrusted-invoice-processing.md) for the controls required at each stage.

## Admission and quarantine

```sh
mkdir -p .local/m2-spool
cp samples/kosit/01.01a-INVOICE_ubl.xml .local/m2-spool/reference.xml
uv run --locked erechnung-ai admit reference.xml --spool .local/m2-spool \
  --store .local/pilot/admission.sqlite3 --claimed-type xml
```

The command reports a versioned receipt with `stage: admission`. Admission means the captured bytes are eligible for screening. The ordinary M1 `ingest` command remains the local structured demonstration. Acceptance of supplier documents for the M2 workflow requires its screened processing path.

The tests cover exact original bytes, an interrupted capture, unsupported and conflicting envelopes, symlink and non-regular input rejection, quotas, concurrent retries, worker lease expiry and auditable reprocessing without clearing a hold on resubmission. Use a private directory for the admission database. The batch owner sets retention and disk recovery limits for deployment.

## Restricted Linux worker

The Docker profile uses a local Unix socket and an immutable local image ID. A single invoice crosses standard input. The worker has no network interface beyond loopback, runs without Linux capabilities, and has a read-only root with private bounded scratch. The broker bounds the time and size of each response and ties it to the captured SHA-256. It stores the scanner snapshot revision with the security decision.

The worker screens before parsing. It preserves current KoSIT and FeRD validation and keeps visual documents in a separate lane. The pilot visual profile currently allows up to eight pages at 1280 pixels on the longest side and 9 MiB total compressed raster. German and English OCR run on raster-only pages. These are engineering limits for the tested profile. The release rehearsal provisions and measures the supported site configuration. [Offline bundle #20](https://github.com/artemsemdev/erechnung-ai/issues/20)

```sh
scanner_dir="$(mktemp -d)"
uv run --locked python scripts/make_test_scanner_snapshot.py "$scanner_dir"
make fetch-validators fetch-samples PYTHON='uv run --locked python'
docker build --build-context validators=.local/validators --build-context scanner="$scanner_dir" \
  -f deploy/sandbox/Dockerfile --iidfile "$scanner_dir/worker.id" .
ERECHNUNG_WORKER_IMAGE="$(cat "$scanner_dir/worker.id")" make test-worker
```

The test snapshot contains one harmless synthetic signature. Its image is for the public verification suite. `erechnung-ai process` requires a site-approved signature snapshot. The build passes a read-only `scanner` context with the ClamAV database files and a `snapshot.json` containing `revision`, `updated_at` in Unix seconds, `synthetic: false`, and `files` mapping each database filename to its SHA-256. Provision and authenticate the scanner database before the site accepts supplier files. Missing, stale or mismatched signatures defer processing.

## Durable review

`make test-reviewdb` uses a dedicated PostgreSQL test database from `ERECHNUNG_REVIEW_TEST_DSN`. It exercises a real LangGraph interrupt and checkpoint resume and PostgreSQL transactions, including restart, concurrent reviewers, stale revisions, replay and an injected event failure after the record update.

Review records and append-only application events are the authoritative state. The LangGraph thread for a specific receipt and revision contains only identifiers and the decision. Replaying a checkpoint performs no booking or approval side effect. Production backup covers both the domain tables and the checkpointer tables. Keep checkpoints through pending review and the site's recovery window. Apply the documented retention policy during deployment. [Recovery rehearsal #27](https://github.com/artemsemdev/erechnung-ai/issues/27)

## Approval and evidence boundary

The authorization guard protects the current admission generation while checking invoice policy, active supplier bank data and the booking mapping. Approval binds the exact review revision, policy generation, scanner snapshot, bank evidence and proposal digest. Export recomputes that context. A current hold, invalid bank verification or stale revision stops the operation. Ordinary review receives a bounded PNG from the current worker result. Quarantined originals remain under the admission operator's control.

## Extraction-only inference

`erechnung-ai extract-visual RECEIPT` accepts a private Unix socket, an approved local model name and its full digest. It sends at most three screened raster pages in one request. The runtime has no tools or previous conversation. The gateway rejects bad schema, ungrounded evidence, or an unexpected receipt and preserves reliable digital text when a model disagrees. A fresh admission check discards output if the receipt changed during inference.

Run the model and `scripts/m2_inference_relay.py` inside the same isolated, no-egress network namespace. The relay passes only extraction and model-list requests to loopback. Provision models before disconnecting egress. Keep all customer traces local. The performance experiment and model choice are tracked separately in [#12](https://github.com/artemsemdev/erechnung-ai/issues/12).

## Local review interface

Use a private PostgreSQL database for review and set its connection in `ERECHNUNG_REVIEW_DSN`. Provision two local accounts with independent passwords, then start the application on loopback.

```sh
uv sync --locked --extra review
uv run --locked --extra review erechnung-ai create-review-accounts \
  --output .local/pilot/accounts.json --reviewer ap --operator security
uv run --locked --extra review erechnung-ai serve-review \
  --accounts .local/pilot/accounts.json \
  --booking-mapping samples/m2/booking-skr03.json
```

Open [the local review queue](http://127.0.0.1:8765). After admission and screening, an AP reviewer can open the draft, compare the proposed figures with the raster preview, correct fields with a reason, and approve or reject the current revision. Use Tab and Enter to move between evidence and actions. A visible hold explains when the security operator must reprocess the receipt or the AP team must independently verify a supplier's bank details. Supply site-approved master data with `--supplier-master` for credit transfers. The route reads the current master data on each authorization. The standalone server uses loopback HTTP for the local demonstration. Site access and TLS belong to the deployment profile.

To load the published synthetic scan into the queue after building the fixture worker, run the snippet below from the repository root in the same shell as the worker build. It checks the bundled file against the frozen manifest before using the test scanner image.

```sh
ERECHNUNG_WORKER_IMAGE="$(cat "$scanner_dir/worker.id")" uv run --locked python - <<'PY'
import hashlib
import json
import os
from pathlib import Path
from erechnung_ai.pilot.admission import AdmissionGate, SecurityStatus
from erechnung_ai.pilot.worker import DockerProcess, process_receipt

root = Path("samples/m2")
case = next(item for item in json.loads((root / "manifest.json").read_bytes())["cases"]
            if item["id"] == "dev-scan")
assert hashlib.sha256((root / case["file"]).read_bytes()).hexdigest() == case["sha256"]
gate = AdmissionGate(Path(".local/pilot/admission.sqlite3"))
receipt = gate.submit(root, case["file"])
if gate.output(receipt.id) is None:
    worker = DockerProcess(Path("/var/run/docker.sock"),
                           os.environ["ERECHNUNG_WORKER_IMAGE"], synthetic=True)
    result = process_receipt(gate, receipt.id, worker)
    assert result and result.status == SecurityStatus.ADMITTED, result
print(receipt.id)
PY
```

In the demonstration, confirm the totals and IBAN from the page, select SEPA transfer (`58`) and use the exercise supplier identity `DE000000001` from the synthetic booking rule. Use a placeholder buyer such as `Demo GmbH`. To demonstrate bank verification, save the following independent exercise master to `.local/pilot/supplier-master.synthetic.json` and start the review server with `--supplier-master .local/pilot/supplier-master.synthetic.json`.

```json
{
  "revision": "synthetic-m2-office",
  "effective_from": "2020-01-01",
  "valid_through": "2099-12-31",
  "suppliers": {"vat:DE000000001": {"accounts": ["DE79000000001234567890"]}}
}
```

## Approval-bound DATEV handoff

Add `--datev-profile samples/m2/datev-profile.synthetic.json` to the review command to enable the download in the synthetic demonstration. A reviewer can download a batch from an approved receipt. Each batch contains one domestic EUR payable with one supported VAT rate, a calendar fiscal year and the invoice's monthly posting period. Confirm the configured consultant, client, account width and supplier booking rules with the accounting team before site use.

The pinned contract is EXTF 700, type 21, Buchungsstapel v13. The [synthetic golden file](../samples/m2/EXTF_Buchungsstapel.synthetic.csv) has three CRLF lines in Windows-1252: the 31-field batch header, 125 column names, and a 125-field booking. Decimal amounts use a comma and text fields use double quotes with embedded quotes doubled. The golden case records €119.00 to the synthetic debit account 9901 and contra account 9911, with BU 0091 and cost center OFFICE. [DATEV format header](https://developer.datev.de/de/file-format/details/datev-format/format-description/header) · [DATEV booking batch](https://developer.datev.de/de/file-formats/details/datev-format/format-description/booking-batch)

The first successful download reserves the invoice and its verified supplier identity in PostgreSQL, stores the exact file bytes with their hash, and writes an export audit event in the same transaction. Each retry rechecks the approved revision, security status, current supplier master and mapping. A retry of the same authorization returns the original bytes. A new review of an already exported invoice needs operator reconciliation outside the pilot. The receipt ID in Beleginfo resolves to the retained original and SHA-256 in the local store. The local proof reconciles one published EXTF row and its original. The receiving team can use the same protocol to check an actual importer and its original-document reference. [Test protocol](pilot/datev-qualification.de.md) · [Local proof #26](https://github.com/artemsemdev/erechnung-ai/issues/26)
