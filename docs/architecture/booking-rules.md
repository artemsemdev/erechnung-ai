# Booking proposal mapping

Each company supplies a versioned mapping. The [SKR03](../../samples/m2/booking-skr03.json) and [SKR04](../../samples/m2/booking-skr04.json) fixtures use fictional account and tax key values to exercise the application contract.

The pilot proposes a booking only for a supported EUR invoice with one configured VAT breakdown. It selects a unique rule using the canonical supplier tax identity and rate. If the invoice supplies no tax identity, a configured exact supplier name can provide evidence for a draft. That name match leaves supplier bank checks and approval authority with their existing controls.

Each proposal carries the chart, mapping revision and digest, rule, chosen accounts, tax key, cost center and reason code. An authorized review can choose a configured alternative and must state a reason. Unknown suppliers, unsupported tax cases and disallowed alternatives produce review without a booking suggestion. Export authorization is a separate step. [Review and export decision](../decisions/0002-review-and-export.md)
