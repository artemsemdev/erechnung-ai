# Structured intake contract

The Python contracts in [models.py](../../src/erechnung_ai/models.py) use Pydantic with schema version `1`. The invoice and result contracts reject unknown fields when validated. Update fixtures and derive the JSON schema when changing a contract. Additive fields use explicit defaults. Incompatible changes get a new schema version.

- The receipt is deterministic from the original SHA-256. A repeated submission can refresh the decision after a supplier-master revision changes.
- Original bytes, validation status, supported profile and business disposition are distinct. A valid document can need review or be blocked on a business rule.
- Field evidence identifies an XML path for structured content. The contract can also hold a page number and bounding box for a later visual source.
- JSON emits Decimal values as strings. A missing value is `null`. Stage arithmetic reconciles to cents and never writes an assumed amount back to the source.
- A local SQLite database represents one company. Each byte hash has one original and the latest receipt. Source sightings and masked bank events are committed atomically. A changed master revision can update the decision on the same receipt and does not erase the previous bank event.

Generate the schemas from a provisioned Python environment.

```sh
uv run --locked python -c 'from erechnung_ai.models import IntakeResult; import json; print(json.dumps(IntakeResult.model_json_schema(), indent=2))'
```

This excerpt illustrates a failed document validation. The hash is synthetic.

```json
{
  "schema_version": 1,
  "receipt_id": "sha256:0000000000000000000000000000000000000000000000000000000000000000",
  "original_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "already_received": false,
  "format": "xrechnung_ubl",
  "disposition": "blocked",
  "findings": [{"code": "VALIDATION_INVALID", "severity": "error"}]
}
```
