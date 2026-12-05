# Structured invoice mapping

M1 uses one versioned `Invoice` contract for XRechnung UBL, XRechnung CII and the CII payload embedded in a supported ZUGFeRD hybrid. The visual PDF and scanned-document lanes use separate routing. Classification identifies the profile and validation checks its rules before normalization. The intake disposition additionally depends on business and supplier controls.

| Business term | Contract field | UBL 2.1 source | CII source |
| --- | --- | --- | --- |
| BT-1, BT-2, BT-3 | `invoice_id`, `issue_date`, `document_type` | `ID`, `IssueDate`, `InvoiceTypeCode` or `CreditNoteTypeCode` | `ExchangedDocument/ID`, `IssueDateTime/DateTimeString`, `TypeCode` |
| BT-5, BT-6 | `currency`, `tax_currency` | `DocumentCurrencyCode`, `TaxCurrencyCode` | `ApplicableHeaderTradeSettlement/InvoiceCurrencyCode`, `TaxCurrencyCode` |
| BT-9, BT-20 | `due_date`, `payment_terms`, `discounts` | `DueDate`, `PaymentTerms/Note` | `SpecifiedTradePaymentTerms/DueDateDateTime/DateTimeString`, `Description` and explicit discount fields |
| BG-3 | `preceding_invoice_ids` | `BillingReference/InvoiceDocumentReference/ID` | `ApplicableHeaderTradeSettlement/InvoiceReferencedDocument/IssuerAssignedID` |
| BG-4, BG-7, BG-10 | `seller`, `buyer`, `payee` | `AccountingSupplierParty/Party`, `AccountingCustomerParty/Party`, `PayeeParty` | `SellerTradeParty`, `BuyerTradeParty`, `PayeeTradeParty` |
| BT-81, BT-84 | `payments[].means_code`, `payments[].account_id` | `PaymentMeans/PaymentMeansCode`, `PayeeFinancialAccount/ID` | `SpecifiedTradeSettlementPaymentMeans/TypeCode`, `PayeePartyCreditorFinancialAccount/IBANID` or `ProprietaryID` |
| BT-106–BT-115 | `totals` | `LegalMonetaryTotal` and invoice-currency `TaxTotal/TaxAmount` | `SpecifiedTradeSettlementHeaderMonetarySummation` |
| BG-23 | `taxes[]` | `TaxTotal/TaxSubtotal` and its `TaxCategory` | Header `ApplicableTradeTax` |
| BG-25 | `lines[]` | `InvoiceLine` or `CreditNoteLine` | `IncludedSupplyChainTradeLineItem` |

For each invoice line the contract preserves its identifier, item name, invoiced or credited quantity and unit, net amount, net unit price and basis quantity, VAT category and rate when present. The CII mapping reads the explicit issue, due and discount-basis dates with format 102. It preserves all explicit header VAT breakdowns, including distinct rates within one category, and selects the invoice-currency VAT total when both tax currencies occur.

## Evidence and bounds

- The XML is read by namespace and direct element paths. Evidence maps zero-based contract keys, such as `lines.1.net`, to absolute source paths with one-based sibling indexes, such as `/ubl:Invoice/cac:InvoiceLine[2]/cbc:LineExtensionAmount`. For embedded XML the path starts at the embedded document root.
- Amounts and quantities use decimals with source precision within version 1 contract bounds. Missing values are null and explicit zeros stay zero. Parsing leaves statutory rounding, amount reconciliation, eligibility and tax treatment to validation and domain policy. A malformed, out-of-bounds or conflicting scalar produces a reason code that omits its value.
- The parser retains the creditor transfer account separately from payment means. Master-data verification and readiness are separate operations. Sales document and correction type codes and preceding invoice references are preserved without inferring the booking result or sign.
- The mapper captures explicit CII discount fields and KoSIT's structured BR-DE-18 syntax for Skonto inside payment terms. Free text remains source evidence. A discount period or an ambiguous note gives no inferred exact deadline. [Pinned XRechnung rule set](https://github.com/itplr-kosit/validator-configuration-xrechnung/releases/tag/v2026-08-31)
- Embedded invoice values come from the attached CII. Comparison with the visual PDF representation is a separate check that requires evidence for both representations.

The paired KoSIT reference documents exercise equivalent UBL and CII values. The separately provisioned FeRD case exercises mixed VAT rates in an embedded CII invoice. [Reference invoices](../../samples/README.md) · [KoSIT semantic model](https://github.com/itplr-kosit/xrechnung-visualization/blob/master/src/xsd/xrechnung-semantic-model.xsd)
