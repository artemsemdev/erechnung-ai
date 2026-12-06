# Outbound ERP CSV contract v1

The default profile is a fictional local ERP export for domestic EUR invoices of type 380. The site owner approves a customer mapping and verified seller details before use. The profile supplies the seller name, German postal address, VAT ID and verified SEPA IBAN independently from the CSV. Rename source headers through the profile's `columns` map. Its `revision` follows the canonical invoice. [Synthetic profile](../../samples/m3/erp-profile.json) · [Sample batch](../../samples/m3/outbound.csv)

| Field | Contract |
| --- | --- |
| `invoice_id`, `line_id` | 1–35 ASCII characters from letters, numbers, `_`, `.`, `/` and `-`. Start with a letter or number. Line IDs are unique case-insensitively within each invoice. |
| `delivery_date`, `issue_date`, `due_date` | ISO calendar dates. Delivery is on or before issue. Due date follows or equals issue date. |
| `currency` | `EUR`. |
| `buyer_name`, `buyer_street`, `buyer_postcode`, `buyer_city` | Required German address. Postcode has five digits. Display fields are at most 100 printable Windows-1252 characters. |
| `description`, `quantity`, `unit_price` | Line label, positive quantity in `C62` units and nonnegative EUR net price. Quantities and prices use up to four decimal places. |
| `vat_rate` | Standard-category VAT at 7% or 19%. Mixed rates on different lines are supported. |
| `allowance`, `allowance_rate` | A single nonnegative document allowance for one of the invoice VAT rates. Use `0.00` and an empty rate without an allowance. |

Use UTF-8 with optional BOM, semicolon delimiters and standard double quotes. The order of known headers is flexible. Invoice groups are consecutive. Repeat header and allowance values on every row of the group. One physical line represents one row. The importer allows up to 2 MiB, 5,000 rows and 40 lines per invoice. Identifiers, controls and sizes are checked before generation. Invalid input stops the batch with the physical row number, field and reason code.

Use a decimal dot with no thousands separators. Round each quantity × unit price to cents using half-up. Sum line nets per VAT category, subtract the allowance from its named category and calculate VAT once per adjusted category using the same rounding. Gross and payable are the sum of adjusted bases and VAT. The mixed-rate example has €150.00 line net, €10.00 allowance, €20.60 VAT and €160.60 payable. The rounding example has €1.20 payable.

```sh
uv run --locked erechnung-ai map-erp samples/m3/outbound.csv \
  --erp-profile samples/m3/erp-profile.json
```

The local caller receives canonical JSON with source row numbers. The portfolio profile covers standard-tax domestic invoices and SEPA transfer. Excel, credit notes, reverse charge, foreign currencies, rounding adjustments, prepayments and cash discounts are outside this ERP contract. [Outbound decision](../decisions/0005-early-outbound-proof.md)
