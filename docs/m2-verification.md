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
