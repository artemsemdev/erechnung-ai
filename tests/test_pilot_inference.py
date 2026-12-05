import base64
import json
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from erechnung_ai.models import DocumentFormat
from erechnung_ai.pilot.admission import SecurityStatus
from erechnung_ai.pilot.extraction import ExtractionStatus, FieldName
from erechnung_ai.pilot.inference import (
    InferenceRequest,
    ModelReply,
    UnixOllama,
    extract_with_model,
)
from erechnung_ai.pilot.worker import VisualPage, WorkerReport


def visual(text: str = "Belegnummer: TEST-99", *, scan: bool = True) -> WorkerReport:
    raw = BytesIO()
    Image.new("L", (10, 10), 255).save(raw, format="PNG")
    page = VisualPage(
        number=1,
        width=10,
        height=10,
        text=text,
        text_origin="ocr" if scan else "pdf",
        raster_base64=base64.b64encode(raw.getvalue()).decode(),
    )
    return WorkerReport(
        sha256="1" * 64,
        document_format=DocumentFormat.SCAN if scan else DocumentFormat.PLAIN_PDF,
        status=SecurityStatus.ADMITTED,
        reason="VISUAL_READY",
        scanner_revision="fixture",
        pages=(page,),
    )


def test_model_gets_one_bounded_derivative_and_candidates_keep_evidence() -> None:
    report = visual()

    def run(request: InferenceRequest) -> ModelReply:
        assert request.sha256 == report.sha256
        assert len(request.pages) == 1 and request.pages[0].raster_base64
        return ModelReply(
            request.sha256,
            b'{"fields":[{"field":"invoice_id","value":"TEST-99","page":1,"quote":"Belegnummer: TEST-99"}]}',
        )

    result = extract_with_model(report, run)
    (candidate,) = result.candidates
    assert candidate.field == FieldName.INVOICE_ID and candidate.page == 1
    assert candidate.value == "TEST-99" and candidate.source == "model"
    assert result.status == ExtractionStatus.NEEDS_REVIEW


def test_rejects_unexpected_actions_and_unrelated_evidence() -> None:
    report = visual()
    for fields, reason in (
        ({"approve": True}, "MODEL_RESPONSE_INVALID"),
        (
            {
                "fields": [
                    {
                        "field": "invoice_id",
                        "value": "OTHER",
                        "page": 2,
                        "quote": "OTHER",
                    }
                ]
            },
            "MODEL_EVIDENCE_INVALID",
        ),
        (
            {
                "fields": [
                    {
                        "field": "gross",
                        "value": "15.00",
                        "page": 1,
                        "quote": "Kein Beleg",
                    }
                ]
            },
            "MODEL_EVIDENCE_INVALID",
        ),
    ):
        result = extract_with_model(
            report,
            lambda request: ModelReply(request.sha256, json.dumps(fields).encode()),
        )
        assert not result.candidates and result.reason == reason
    result = extract_with_model(
        report, lambda _: ModelReply("2" * 64, b'{"fields":[]}')
    )
    assert result.reason == "MODEL_DOCUMENT_MISMATCH"


def test_never_overwrites_reliable_text_or_invokes_model_on_held_report() -> None:
    report = visual("Rechnungsnummer: TEST-99", scan=False)
    override = b'{"fields":[{"field":"invoice_id","value":"NEW-99","page":1,"quote":"NEW-99","box":[0.1,0.2,0.5,0.6]}]}'
    result = extract_with_model(
        report, lambda request: ModelReply(request.sha256, override)
    )
    assert result.reason == "MODEL_CONFLICTS_WITH_TEXT"
    assert [item.value for item in result.candidates] == ["TEST-99"]

    def forbidden(_: InferenceRequest) -> ModelReply:
        raise AssertionError("A held invoice cannot reach inference.")

    held = WorkerReport(
        sha256=report.sha256, status=SecurityStatus.QUARANTINED, reason="SCREENING_HIT"
    )
    assert extract_with_model(held, forbidden).reason == "VISUAL_ADMISSION_REQUIRED"


def test_pinned_runtime_has_no_tool_or_history_channel(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = UnixOllama(tmp_path / "model.sock", "fixture:vision", "a" * 64)
    calls = []

    def answer(endpoint: str, data: bytes | None, deadline: float) -> object:
        calls.append(endpoint)
        if endpoint == "/api/tags":
            return {
                "models": [{"name": "fixture:vision", "digest": "a" * 64, "size": 1}]
            }
        assert data is not None
        body = json.loads(data)
        assert "tools" not in body and body["stream"] is False
        assert [item["role"] for item in body["messages"]] == ["system", "user"]
        return {
            "done": True,
            "message": {"role": "assistant", "content": "{}", "tool_calls": [{}]},
        }

    monkeypatch.setattr(runtime, "_call", answer)
    assert extract_with_model(visual(), runtime).reason == "LOCAL_MODEL_UNAVAILABLE"
    assert calls == ["/api/tags", "/api/chat"]
