# Review and export tour

These four frames were captured from a running `make demo` session. The queue includes the official KoSIT reference sample. Both visual cases use synthetic documents and supplier records. [Run the interactive demo](interactive-demo.md)

![The live queue, a scan beside review fields, a supplier-bank hold, and the EXTF download after approval.](media/review-flow.gif)

1. Open a validated structured invoice to see its XML field paths. For a scan, check the fields against the screened page and choose **Beleg freigeben**.
2. In the second scan, a mismatch with the verified supplier master produces `BANK_ACCOUNT_MISMATCH`. The approval action is withheld.
3. Return to the approved invoice. **DATEV-Stapel herunterladen** generates EXTF for that approved revision. The automated check compares two downloads and verifies that a later master-data change denies export.

[Full-size scan and review](media/invoice-review.png) · [Supplier-bank hold](media/bank-hold.png) · [Approved export action](media/export-panel.png) · [Invoice lifecycle](../architecture/invoice-lifecycle.md)

The demo also creates two ZUGFeRD PDFs from synthetic ERP rows. Its `validated-issuance.json` records `container_valid` and `xml_valid` for each output. The release evidence includes the round-trip comparison of embedded values with the ERP inputs. [Outbound proof](erp-fixture-fit.md)
