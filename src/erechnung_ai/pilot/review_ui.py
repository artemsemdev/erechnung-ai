"""Authenticated local review UI for the German AP pilot."""

import hmac
import re
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import date
from hashlib import pbkdf2_hmac
from html import escape
from secrets import token_bytes, token_hex
from typing import Annotated, Literal
from urllib.parse import parse_qs

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import Field
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..bank import SupplierMaster
from ..models import Contract
from .admission import AdmissionGate, Operator, SecurityStage, SecurityStatus, StaleWork
from .booking import BookingMapping, BookingOverride, propose_booking
from .datev import DatevArtifact, DatevProfile, DatevRepository
from .inference import InferenceRequest, ModelReply
from .review import (
    ReviewConflict,
    ReviewRecord,
    ReviewRepository,
    ReviewStatus,
    ReviewWorkflow,
)
from .review_service import corrected_invoice, open_review
from .review_views import (
    CSS,
    booking_summary,
    describe,
    form,
    invoice_fields,
    queue_row,
    reason_text,
    shell,
)
from .security import GuardDenied, approval_guard, safe_preview
from .worker import WorkerReport

_AUTH = HTTPBasic(auto_error=False)
_CSP = "default-src 'none'; img-src 'self'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
_MAX_FORM = 12_000
_ITERATIONS = 310_000
_Role = Literal["reviewer", "security"]


def _password(password: str, salt: bytes) -> bytes:
    return pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)


class ReviewUser(Contract):
    role: _Role
    salt: str = Field(pattern=r"^[0-9a-f]{32}$")
    password_hash: str = Field(pattern=r"^[0-9a-f]{64}$")

    @classmethod
    def from_password(cls, password: str, role: _Role) -> "ReviewUser":
        if not 12 <= len(password) <= 128:
            raise ValueError("Use a password of 12 to 128 characters.")
        salt = token_bytes(16)
        return cls(
            role=role, salt=salt.hex(), password_hash=_password(password, salt).hex()
        )


@dataclass(frozen=True)
class ReviewConfig:
    users: Mapping[str, ReviewUser]
    request_key: bytes
    mapping: BookingMapping
    supplier_master: Callable[[], SupplierMaster | None]
    inference: Callable[[InferenceRequest], ModelReply] | None = None
    datev: DatevProfile | None = None


def _page(
    title: str, content: str, *, user: str = "", status: int = 200
) -> HTMLResponse:
    html, code = shell(title, content, user=user, status=status)
    return HTMLResponse(html, status_code=code)


def _sign(
    key: bytes, actor: str, receipt: str, epoch: int, action: str, nonce: str
) -> str:
    data = f"{actor}\n{receipt}\n{epoch}\n{action}\n{nonce}".encode()
    return hmac.digest(key, data, "sha256").hex()


def _token(key: bytes, actor: str, receipt: str, epoch: int, action: str) -> str:
    nonce = token_hex(16)
    return f"{nonce}.{_sign(key, actor, receipt, epoch, action, nonce)}"


async def _form(request: Request) -> dict[str, str]:
    if (
        request.headers.get("content-type", "").split(";", 1)[0]
        != "application/x-www-form-urlencoded"
    ):
        raise HTTPException(415, "INVALID_FORM")
    buffer = bytearray()
    async for block in request.stream():
        if len(buffer) + len(block) > _MAX_FORM:
            raise HTTPException(413, "INVALID_FORM")
        buffer.extend(block)
    try:
        fields = parse_qs(
            buffer.decode(),
            strict_parsing=True,
            errors="strict",
            max_num_fields=24,
            keep_blank_values=True,
        )
    except ValueError as error:
        raise HTTPException(400, "INVALID_FORM") from error
    if any(len(values) != 1 or len(values[0]) > 200 for values in fields.values()):
        raise HTTPException(400, "INVALID_FORM")
    return {name: values[0] for name, values in fields.items()}


def create_app(
    gate: AdmissionGate,
    repository: ReviewRepository,
    graph: ReviewWorkflow,
    config: ReviewConfig,
) -> FastAPI:
    if (
        len(config.request_key) < 32
        or not config.users
        or any(not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", user) for user in config.users)
    ):
        raise ValueError(
            "The review app requires provisioned local identities and a signing key."
        )
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    datev = DatevRepository(repository)
    if config.datev is not None:
        datev.setup()
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    def identity(
        credentials: Annotated[HTTPBasicCredentials | None, Depends(_AUTH)],
    ) -> Operator:
        username = credentials.username if credentials else ""
        password = credentials.password if credentials else ""
        owner = config.users.get(username)
        candidate = _password(
            password[:128], bytes.fromhex(owner.salt) if owner else bytes(16)
        )
        expected = bytes.fromhex(owner.password_hash) if owner else bytes(32)
        if (
            not hmac.compare_digest(candidate, expected)
            or not owner
            or len(password) > 128
        ):
            raise HTTPException(
                401,
                "AUTH_REQUIRED",
                headers={"WWW-Authenticate": 'Basic realm="Belegpruefung"'},
            )
        return Operator(identifier=username, role=owner.role)

    @app.middleware("http")
    async def harden(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        result = await call_next(request)
        result.headers["Content-Security-Policy"] = _CSP
        result.headers["X-Content-Type-Options"] = "nosniff"
        result.headers["Cache-Control"] = "no-store"
        result.headers["Referrer-Policy"] = "no-referrer"
        return result

    @app.exception_handler(HTTPException)
    async def explain_error(request: Request, error: HTTPException) -> HTMLResponse:
        code = str(error.detail)
        description = {
            "AUTH_REQUIRED": "Melden Sie sich mit Ihrem lokalen Konto an.",
            "ROLE_REQUIRED": "Diese Aktion ist für Ihre Rolle gesperrt.",
            "REQUEST_INVALID": "Öffnen Sie den Beleg erneut und wiederholen Sie die Aktion.",
            "INVALID_REVIEW_VALUES": "Prüfen Sie Datum und Beträge im Formular.",
        }.get(code, reason_text(code))
        response = _page(
            "Aktion angehalten",
            f"<h1>Aktion angehalten</h1><p>{escape(description)}</p><p><code>{escape(code)}</code></p><a href='/'>Zur Belegliste</a>",
            status=error.status_code,
        )
        for header, value in (error.headers or {}).items():
            response.headers[header] = value
        return response

    def issued(operator: Operator, receipt_id: str, epoch: int, action: str) -> str:
        return _token(
            config.request_key, operator.identifier, receipt_id, epoch, action
        )

    def read_review(receipt_id: str) -> ReviewRecord:
        try:
            return repository.get(receipt_id)
        except KeyError as error:
            raise HTTPException(404, "RECEIPT_UNKNOWN") from error

    @app.get("/review.css")
    def style() -> Response:
        return Response(CSS, media_type="text/css")

    @app.get("/", response_class=HTMLResponse)
    def queue(operator: Annotated[Operator, Depends(identity)]) -> HTMLResponse:
        items = []
        for receipt in gate.receipts():
            action = None
            if (
                operator.role == "reviewer"
                and receipt.status == SecurityStatus.ADMITTED
                and receipt.stage == SecurityStage.PROCESSING
            ):
                try:
                    needs_start = (
                        repository.get(receipt.id).security_generation
                        != receipt.generation
                    )
                except KeyError:
                    needs_start = True
                if needs_start:
                    action = form(
                        f"/belege/{receipt.id}/start",
                        issued(operator, receipt.id, receipt.generation, "start"),
                        receipt.generation,
                        "<button>Prüfung starten</button>",
                        epoch_name="generation",
                    )
            items.append(queue_row(receipt, action))
        if not items:
            items.append('<tr><td colspan="4">Keine Belege im Eingang.</td></tr>')
        html = (
            '<h1>Belegprüfung</h1><div class="pane table"><table><thead><tr><th>Beleg-ID</th><th>Status</th>'
            "<th>Prüfgrund</th><th>Aktion</th></tr></thead><tbody>"
            + "".join(items)
            + "</tbody></table></div>"
        )
        return _page("Belegprüfung", html, user=operator.identifier)

    @app.get("/belege/{receipt_id}", response_class=HTMLResponse)
    def detail(
        receipt_id: str, operator: Annotated[Operator, Depends(identity)]
    ) -> HTMLResponse:
        receipt = gate.receipt(receipt_id)
        if receipt is None:
            raise HTTPException(404, "RECEIPT_UNKNOWN")
        output = gate.output(receipt_id)
        if operator.role == "security" or output is None:
            rerun = ""
            if (
                operator.role == "security"
                and receipt.status
                in {
                    SecurityStatus.QUARANTINED,
                    SecurityStatus.DEFERRED,
                    SecurityStatus.REVIEW_REQUIRED,
                }
                and receipt.sha256
            ):
                rerun = form(
                    f"/belege/{receipt_id}/erneut",
                    issued(operator, receipt_id, receipt.generation, "erneut"),
                    receipt.generation,
                    "<button>Erneute Sicherheitsprüfung</button>",
                    epoch_name="generation",
                )
            return _page(
                "Sicherheitsstatus",
                f'<h1>Sicherheitsstatus</h1><p class="hint">{escape(reason_text(receipt.reason))}</p><p><code>{escape(receipt.reason)}</code></p>{rerun}',
                user=operator.identifier,
            )
        record = read_review(receipt_id)
        result = WorkerReport.model_validate_json(output)
        notice = ""
        approved_button = ""
        download_button = ""
        try:
            with approval_guard(
                gate, record, config.mapping, config.supplier_master(), date.today()
            ):
                if record.status == ReviewStatus.PENDING:
                    approved_button = form(
                        f"/belege/{receipt_id}/freigeben",
                        issued(operator, receipt_id, record.revision, "freigeben"),
                        record.revision,
                        '<button accesskey="f">Beleg freigeben</button>',
                    )
        except GuardDenied as error:
            notice = f'<p class="hint">{escape(reason_text(str(error)))} <code>{escape(str(error))}</code></p>'
        else:
            if record.status == ReviewStatus.APPROVED and config.datev is not None:
                download_button = form(
                    f"/belege/{receipt_id}/datev",
                    issued(operator, receipt_id, record.revision, "datev"),
                    record.revision,
                    '<button accesskey="d">DATEV-Stapel herunterladen</button>',
                )
        save = form(
            f"/belege/{receipt_id}/speichern",
            issued(operator, receipt_id, record.revision, "speichern"),
            record.revision,
            invoice_fields(record, visual=bool(result.pages)),
        )
        reject = (
            form(
                f"/belege/{receipt_id}/ablehnen",
                issued(operator, receipt_id, record.revision, "ablehnen"),
                record.revision,
                '<button class="reject">Ablehnen</button>',
            )
            if record.status == ReviewStatus.PENDING
            else ""
        )
        preview = "".join(
            f'<figure class="preview"><img loading="lazy" src="/belege/{receipt_id}/vorschau/{page.number}.png" alt="Belegseite {page.number}"><figcaption>Seite {page.number}</figcaption></figure>'
            for page in result.pages
        )
        if not preview:
            preview = (
                '<p>Strukturierte XML-Felder</p><dl class="facts">'
                + "".join(
                    f"<dt>{escape(field)}</dt><dd>{escape(value.path or '')}</dd>"
                    for field, value in record.invoice.evidence.items()
                    if value.path
                )
                + "</dl>"
            )
        pending_notes = "".join(
            f"<li>{escape(reason_text(finding.code))} <code>{escape(finding.code)}</code></li>"
            for finding in record.findings
        )
        suggestion = booking_summary(
            propose_booking(record.invoice, config.mapping, record.booking_override)
        )
        title = record.invoice.invoice_id or f"Beleg {receipt_id[:8]}"
        return _page(
            title,
            f'<h1 class="break">{escape(title)}</h1><p>{describe(record)}</p>{notice}'
            f'<div class="grid"><div class="stack"><section class="pane"><h2>Rechnungsdaten</h2>{save}</section>'
            f'<section class="pane"><h2>Buchungsvorschlag</h2>{suggestion}'
            f'{f"<ul>{pending_notes}</ul>" if pending_notes else ""}<div class="actions">{approved_button}{reject}{download_button}</div></section></div>'
            f'<section class="pane stack"><h2>Sichere Vorschau</h2>{preview}</section></div>',
            user=operator.identifier,
        )

    @app.get("/belege/{receipt_id}/vorschau/{page}.png")
    def preview(
        receipt_id: str, page: int, operator: Annotated[Operator, Depends(identity)]
    ) -> Response:
        if operator.role != "reviewer":
            raise HTTPException(403, "ROLE_REQUIRED")
        try:
            data = safe_preview(gate, read_review(receipt_id), page)
        except GuardDenied as error:
            raise HTTPException(409, str(error)) from error
        return Response(data, media_type="image/png")

    def write_action(
        receipt_id: str, operation: str, operator: Operator, fields: dict[str, str]
    ) -> DatevArtifact | None:
        epoch_name = "generation" if operation in {"start", "erneut"} else "revision"
        epoch_text = fields.get(epoch_name, "")
        supplied = fields.get("csrf", "")
        nonce, separator, signature = supplied.partition(".")
        if (
            not re.fullmatch(r"[0-9]{1,9}", epoch_text)
            or not separator
            or not re.fullmatch(r"[0-9a-f]{32}", nonce)
            or not re.fullmatch(r"[0-9a-f]{64}", signature)
        ):
            raise HTTPException(403, "REQUEST_INVALID")
        epoch = int(epoch_text)
        if not hmac.compare_digest(
            signature,
            _sign(
                config.request_key,
                operator.identifier,
                receipt_id,
                epoch,
                operation,
                nonce,
            ),
        ):
            raise HTTPException(403, "REQUEST_INVALID")
        try:
            if operation == "datev":
                if config.datev is None:
                    raise HTTPException(404, "ACTION_UNKNOWN")
                return datev.download(
                    gate,
                    receipt_id,
                    epoch,
                    operator,
                    config.datev,
                    config.mapping,
                    config.supplier_master,
                )
            if operation == "erneut":
                gate.reprocess(receipt_id, epoch, operator)
                return None
            if operation == "start":
                open_review(
                    gate, repository, graph, receipt_id, epoch, config.inference
                )
                return None
            record = read_review(receipt_id)
            if operation == "freigeben":
                if record.revision != epoch:
                    raise ReviewConflict("STALE_REVISION")
                with approval_guard(
                    gate, record, config.mapping, config.supplier_master(), date.today()
                ) as permit:
                    changed = repository.decide(
                        receipt_id,
                        epoch,
                        operator.identifier,
                        nonce,
                        ReviewStatus.APPROVED,
                        permit.context,
                    )
            elif operation == "speichern":
                with gate.protected_output(receipt_id) as active:
                    if (
                        active is None
                        or active[0].generation != record.security_generation
                    ):
                        raise GuardDenied("ACTIVE_SECURITY_HOLD")
                    source = WorkerReport.model_validate_json(active[1])
                    edited = corrected_invoice(
                        record.invoice, fields, visual=bool(source.pages)
                    )
                    reason = fields.get("reason", "")
                    choice = fields.get("booking_option", "").strip()
                    override = (
                        BookingOverride(option_id=choice, reason=reason)
                        if choice
                        else None
                    )
                    changed = repository.edit(
                        receipt_id,
                        epoch,
                        operator.identifier,
                        nonce,
                        edited,
                        reason,
                        booking_override=override,
                    )
            else:
                changed = repository.decide(
                    receipt_id, epoch, operator.identifier, nonce, ReviewStatus.REJECTED
                )
            graph.sync(changed)
        except (GuardDenied, ReviewConflict) as error:
            raise HTTPException(409, str(error)) from error
        except StaleWork as error:
            raise HTTPException(409, "SECURITY_REVISION_CHANGED") from error
        except (KeyError, ValueError) as error:
            raise HTTPException(422, "INVALID_REVIEW_VALUES") from error
        return None

    @app.post("/belege/{receipt_id}/{operation}")
    async def action(
        receipt_id: str,
        operation: str,
        request: Request,
        operator: Annotated[Operator, Depends(identity)],
    ) -> Response:
        if operation not in {
            "start",
            "speichern",
            "freigeben",
            "ablehnen",
            "erneut",
            "datev",
        }:
            raise HTTPException(404, "ACTION_UNKNOWN")
        if operator.role != ("security" if operation == "erneut" else "reviewer"):
            raise HTTPException(403, "ROLE_REQUIRED")
        fields = await _form(request)
        artifact = await run_in_threadpool(
            write_action, receipt_id, operation, operator, fields
        )
        if artifact is not None:
            return Response(
                artifact.content,
                media_type="application/octet-stream",
                headers={
                    "Content-Disposition": f'attachment; filename="{artifact.filename}"'
                },
            )
        return RedirectResponse(f"/belege/{receipt_id}", status_code=303)

    return app
