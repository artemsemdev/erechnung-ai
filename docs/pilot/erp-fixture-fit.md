# ERP export fit on a synthetic layout

**Result.** The versioned CSV mapping covers this alternate export layout. Two domestic EUR invoices issued with valid PDF/A-3 containers and EN 16931 CII. An unsupported currency stopped the batch before publication. [Work item #88](https://github.com/artemsemdev/erechnung-ai/issues/88) · [Issuance contract](../architecture/outbound-issuance.md)

The three rows are derived from the [M3 synthetic batch](../../samples/m3/outbound.csv). The alternate source uses `Belegnr` and `Nettopreis` for the invoice ID and unit price. The `synthetic-erp-alternate-v1` profile aliases both headers. The seller, invoice and bank identifiers are fixture values.

| Input | SHA-256 |
| --- | --- |
| [Alternate source CSV](../../samples/m4/erp-layout.csv) | `1cd38d51cb5acdb918c9a782420ccf3df42660120561ddd2063d54878ce97f77` |
| [Versioned profile](../../samples/m4/erp-layout-profile.json) | `0defdb29687c5a39c9a1dd4c548b70f4755a63b6febe5a639c498a2acf66bbf8` |

| Invoice | Observed round trip | Mustang 2.26.0 |
| --- | --- | --- |
| `SYN-OUT-001`, rows 2–3 | EUR 160.60 gross, 7% and 19% VAT, EUR 10.00 allowance | PDF/A-3 and profile XML valid |
| `SYN-OUT-002`, row 4 | EUR 1.20 gross after cent rounding, 19% VAT | PDF/A-3 and profile XML valid |

The installed command validates and compares the embedded invoice with its canonical inputs before it returns `issued`. The generated PDFs were also read back to confirm both identifiers and gross totals. [Installed CLI tests](../../tests/e2e/test_outbound_release.py)

## Repeat the proof

Use the repository root with uv, Make and Java 21. The fresh output directory keeps the test independent of previously issued invoices.

```sh
make check fetch-validators
mkdir -p .local
work=$(mktemp -d .local/erp-fit.XXXXXX)
uv run --locked erechnung-ai issue-erp samples/m4/erp-layout.csv \
  --erp-profile samples/m4/erp-layout-profile.json \
  --outbound-store "$work/state.db" --output "$work/issued"
sed '2s/;EUR;/;USD;/' samples/m4/erp-layout.csv > "$work/bad-currency.csv"
if uv run --locked erechnung-ai issue-erp "$work/bad-currency.csv" \
  --erp-profile samples/m4/erp-layout-profile.json \
  --outbound-store "$work/negative.db" --output "$work/withheld"; then
  exit 1
fi
test ! -d "$work/withheld"
```

The negative control reports the `currency` field on row 2 and exits before creating the issue directory. An approved site export and its accounting expectations would determine whether the same mapping approach applies there. A confirmed XLSX-only source can justify a bounded adapter. A supported vendor interface and measured operating need can justify a connector. [Integration decision](../architecture/integration-assessment.md)
