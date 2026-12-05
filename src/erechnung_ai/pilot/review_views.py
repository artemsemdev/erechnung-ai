"""German, keyboard-accessible rendering for the local AP review screen."""

from html import escape

from .admission import Receipt, SecurityStage, SecurityStatus
from .booking import BookingProposal
from .review import ReviewRecord, ReviewStatus

CSS = """
:root{font:16px/1.5 system-ui,sans-serif;color:#142532;background:#f2f5f4;--ink:#143e37;--line:#c9d6d1}
*{box-sizing:border-box}body{margin:0}a{color:#14574c}a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid #006cce;outline-offset:3px}
header{background:#163c34;color:white}header>div{max-width:1180px;margin:auto;padding:17px 24px;display:flex;justify-content:space-between;align-items:center;gap:12px}header a{color:white;font-weight:650}main{max-width:1180px;margin:auto;padding:30px 24px}
h1{font-size:clamp(1.7rem,4vw,2.4rem);line-height:1.13;margin:0 0 16px}h2{font-size:1.23rem;margin:0 0 12px}.muted{color:#495e56}.skip{position:absolute;top:-100px;left:8px}.skip:focus{top:8px;z-index:2;background:white;padding:10px}
.pane{border:1px solid var(--line);border-radius:8px;padding:20px;background:white}.grid{display:grid;grid-template-columns:1fr .85fr;gap:18px;align-items:start}.stack{display:grid;gap:16px}.actions{display:flex;align-items:center;flex-wrap:wrap;gap:10px;margin-top:12px}
table{width:100%;border-collapse:collapse;text-align:left}th,td{padding:10px 8px;border-bottom:1px solid var(--line)}.table{overflow:auto}td:first-child{font-family:ui-monospace,monospace;font-size:.81rem}.pill{display:inline-block;border-radius:4px;padding:3px 8px;background:#dcece6;color:#184d41}.hold{background:#fff0dd;color:#763910}
.fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 13px}label{display:flex;flex-direction:column;gap:3px;font-weight:630}input,select{width:100%;padding:8px 9px;border:1px solid #778f83;border-radius:5px;font:inherit;color:inherit;background:white}.wide{grid-column:1/-1}.check{flex-direction:row;align-items:center}.check input{width:auto}
button{border:1px solid #1e594d;border-radius:5px;padding:8px 12px;background:#1e594d;color:white;font:inherit;font-weight:650;cursor:pointer}button.secondary{color:#163c34;background:white}button.reject{color:#842a20;background:white;border-color:#842a20}
.preview{margin:0}.preview img{max-width:100%;display:block;border:1px solid var(--line);background:white}.facts{font-size:.92em;word-break:break-word}dt{font-weight:650}dd{margin:0 0 8px}.hint{border-left:4px solid #a55108;padding:8px 10px;background:#fff0dd}.break{overflow-wrap:anywhere}
@media(max-width:780px){.grid{grid-template-columns:1fr}}@media(max-width:460px){.fields{grid-template-columns:1fr}main{padding:20px 14px}}
"""

_DANGER = {
    "ACTIVE_SECURITY_HOLD": "Der Beleg ist gesperrt oder wartet auf die Sicherheitsprüfung.",
    "SCREENING_HIT": "Die Dateiprüfung hat einen Treffer gemeldet. Die IT bearbeitet die Quarantäne.",
    "SCANNER_STALE": "Die Signaturen der Dateiprüfung sind veraltet.",
    "SCANNER_UNAVAILABLE": "Die Dateiprüfung ist nicht verfügbar.",
    "STALE_REVISION": "Der Beleg wurde inzwischen geändert. Laden Sie ihn erneut.",
    "SECURITY_REVISION_CHANGED": "Die Sicherheitsprüfung wurde neu gestartet. Prüfen Sie den aktuellen Stand.",
    "BANK_ACCOUNT_MISMATCH": "Die IBAN weicht von den freigegebenen Lieferantenstammdaten ab.",
    "PAYMENT_METHOD_REVIEW": "Zahlungsart und Bankdaten müssen geprüft werden.",
    "MISSING_INVOICE_TOTALS": "Beträge fehlen. Vergleichen Sie die Summen mit dem Beleg.",
    "MAPPING_NOT_FOUND": "Für Lieferant und Steuersatz ist keine Buchungsregel hinterlegt.",
    "BUSINESS_DUPLICATE_CANDIDATE": "Ein gleichartiger Beleg liegt bereits zur Prüfung vor.",
    "MODEL_FIELDS_INCOMPLETE": "Der Modellvorschlag ist unvollständig. Prüfen Sie den Bildbeleg.",
    "LOCAL_MODEL_UNAVAILABLE": "Die lokale Texterkennung benötigt eine manuelle Prüfung.",
}
_STATUS = {
    ReviewStatus.PENDING: "In Prüfung",
    ReviewStatus.APPROVED: "Freigegeben",
    ReviewStatus.REJECTED: "Abgelehnt",
    SecurityStatus.ADMITTED: "Berechtigt zur Verarbeitung",
    SecurityStatus.DEFERRED: "Zurückgestellt",
    SecurityStatus.QUARANTINED: "Quarantäne",
    SecurityStatus.UNSUPPORTED: "Format außerhalb des Piloten",
    SecurityStatus.REVIEW_REQUIRED: "Dateiprüfung erforderlich",
}


def reason_text(code: str) -> str:
    return _DANGER.get(code, "Prüfen Sie den Beleg anhand des angezeigten Status.")


def shell(
    title: str, content: str, *, user: str = "", status: int = 200
) -> tuple[str, int]:
    html = f"""<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} · Belegprüfung</title><link rel="stylesheet" href="/review.css">
<body><a class="skip" href="#main">Zum Inhalt</a><header><div><a href="/" accesskey="u">Belegprüfung</a><span>{escape(user)}</span></div></header>
<main id="main">{content}</main></body></html>"""
    return html, status


def form(
    action: str, token: str, epoch: int, inputs: str, *, epoch_name: str = "revision"
) -> str:
    return (
        f'<form method="post" action="{escape(action)}"><input type="hidden" name="csrf" value="{escape(token)}">'
        f'<input type="hidden" name="{epoch_name}" value="{epoch}">{inputs}</form>'
    )


def queue_row(receipt: Receipt, start: str | None) -> str:
    status = _STATUS[receipt.status]
    if (
        receipt.status == SecurityStatus.ADMITTED
        and receipt.stage == SecurityStage.PROCESSING
    ):
        status = "Berechtigt zur Prüfung"
    action = start or f'<a href="/belege/{receipt.id}">Beleg ansehen</a>'
    return (
        f'<tr><td class="break">{receipt.id}</td><td><span class="pill">{status}</span></td>'
        f"<td><code>{escape(receipt.reason)}</code></td><td>{action}</td></tr>"
    )


def _input(
    key: str, label: str, value: object, *, kind: str = "text", wide: bool = False
) -> str:
    val = "" if value is None else str(value)
    css = ' class="wide"' if wide else ""
    return f'<label{css}>{label}<input type="{kind}" name="{key}" maxlength="200" value="{escape(val)}"></label>'


def invoice_fields(record: ReviewRecord, *, visual: bool) -> str:
    invoice = record.invoice
    payment = invoice.payments[0] if invoice.payments else None
    assignment = record.booking_override
    fields = [
        _input("invoice_id", "Rechnungsnummer", invoice.invoice_id),
        _input("issue_date", "Rechnungsdatum", invoice.issue_date, kind="date"),
        _input("seller_name", "Lieferant", invoice.seller.name),
        _input("seller_vat", "USt-IdNr. Lieferant", invoice.seller.vat_id),
        _input("buyer_name", "Empfänger", invoice.buyer.name),
        _input(
            "payment",
            "Zahlungsart (10 Bar, 58 Überweisung)",
            payment.means_code if payment else None,
        ),
        _input("iban", "IBAN", payment.account_id if payment else None, wide=True),
    ]
    if visual:
        fields.extend(
            (
                _input("net", "Netto EUR", invoice.totals.net),
                _input("tax", "Umsatzsteuer EUR", invoice.totals.tax),
                _input("gross", "Gesamtbetrag EUR", invoice.totals.gross),
                _input(
                    "rate",
                    "Steuersatz (%)",
                    invoice.taxes[0].rate if len(invoice.taxes) == 1 else None,
                ),
                '<label class="wide check"><input type="checkbox" name="single_line" value="yes">Eine Buchungszeile im Beleg bestätigt</label>',
            )
        )
    fields.extend(
        (
            _input(
                "booking_option",
                "Alternative Buchungsregel (optional)",
                assignment.option_id if assignment else None,
                wide=True,
            ),
            _input(
                "reason",
                "Begründung zur Änderung",
                assignment.reason if assignment else None,
                wide=True,
            ),
        )
    )
    return (
        '<div class="fields">'
        + "".join(fields)
        + '</div><div class="actions"><button accesskey="s">Änderung speichern</button></div>'
    )


def booking_summary(proposal: BookingProposal) -> str:
    rule = escape(proposal.rule_id or "Prüfung erforderlich")
    if proposal.assignment is None:
        return f"<p>{rule} <code>{escape(proposal.reason)}</code></p>"
    booking = proposal.assignment
    return (
        f"<p><strong>{escape(proposal.chart)}</strong> · {rule}</p><p>Konto {booking.account} · Gegenkonto {booking.contra_account} "
        f'· Steuerschlüssel {booking.tax_key} <span class="muted">{escape(booking.cost_center or "")}</span></p>'
    )


def describe(record: ReviewRecord) -> str:
    return f'<span class="pill">{_STATUS[record.status]}</span> · Revision {record.revision}'
