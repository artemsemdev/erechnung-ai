# Outbound ZUGFeRD issuance

```sh
make fetch-validators
uv run --locked erechnung-ai issue-erp samples/m3/outbound.csv \
  --erp-profile samples/m3/erp-profile.json --output .local/outbound/issued
```

The command maps the full ERP batch before invoking Java. Each eligible invoice is encoded as UTF-8 UN/CEFACT CII with the EN16931 guideline. Mustang renders that XML as a German PDF and combines it with the same bytes using the ZUGFeRD 2 EN16931 profile. The release step checks the embedded bytes and profile, runs Mustang PDF/A-3 and XML validation, and independently normalizes the embedded invoice. Identifiers, parties, dates, currency, lines, totals, tax breakdown and payment instructions must match the canonical invoice. The embedded XML byte check also covers postal addresses and delivery date. [ERP CSV contract](erp-csv-contract.md) · [Mustang command line](https://github.com/ZUGFeRD/mustangproject/blob/core-2.26.0/Mustang-CLI/src/main/java/org/mustangproject/commandline/Main.java)

| Tested boundary | Value |
| --- | --- |
| Container and invoice | PDF/A-3 with ZUGFeRD 2.5.2 / Factur-X 1.09.2 EN16931 CII |
| Validator | Mustang 2.26.0, checksum-pinned. EN16931, XML and PDF/A reports are required. |
| Golden cases | Domestic EUR with SEPA, mixed 7% and 19% VAT with an allowance, and fractional-price cent rounding. |
| Release evidence | Installed-CLI tests assert validation, normalization, safe withholding and same-byte replay. |

A stable identifier is derived from seller VAT ID and invoice number. SQLite retains the verified PDF, sales receipt and hash before copying it into the private issue directory. An interrupted write can be retried from the receipt. An identical request returns the same byte stream, and a conflicting invoice under an issued identity is held for reconciliation. Failed candidate bytes are retained only in the private store when a bounded candidate exists. A caller never receives a candidate that failed verification. The issue folder is a local handoff for an approved operator. Transport and recipient confirmation are separate operations.
