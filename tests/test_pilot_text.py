import json
from pathlib import Path

import pytest
from pypdf import PdfReader

from erechnung_ai.models import DocumentFormat
from erechnung_ai.pilot.admission import SecurityStatus
from erechnung_ai.pilot.extraction import ExtractionStatus, FieldName, extract_text
from erechnung_ai.pilot.worker import VisualPage, WorkerReport

ROOT = Path(__file__).resolve().parents[1] / "samples/m2"


def result(*text: str, scan: bool = False) -> WorkerReport:
    return WorkerReport(
        sha256="1" * 64,
        status=SecurityStatus.ADMITTED,
        reason="VISUAL_READY",
        document_format=DocumentFormat.SCAN if scan else DocumentFormat.PLAIN_PDF,
        scanner_revision="fixture",
        pages=tuple(
            VisualPage(
                number=index,
                width=100,
                height=100,
                text=page,
                text_origin="ocr" if scan else "pdf",
                raster_base64="YWJj",
            )
            for index, page in enumerate(text, start=1)
        ),
    )


def test_text_fixture_candidates_match_normalized_ground_truth() -> None:
    data = json.loads((ROOT / "manifest.json").read_text())
    case = next(case for case in data["cases"] if case["id"] == "dev-multipage")
    reader = PdfReader(ROOT / case["file"])
    draft = extract_text(result(*(page.extract_text() for page in reader.pages)))
    assert draft.status == ExtractionStatus.READY_FOR_REVIEW
    extracted = {item.field.value: item for item in draft.candidates}
    for field, expectation in case["fields"].items():
        assert extracted[field].value == expectation["value"]
        assert extracted[field].page == expectation["page"]
    assert extracted["gross"].quote == case["fields"]["gross"]["printed"]


def test_conflicting_or_missing_values_do_not_become_guesses() -> None:
    draft = extract_text(
        result(
            "Rechnungsnummer: TEST-99\nGesamtbetrag: 25,00 EUR\nZahlbetrag: 50,00 EUR"
        )
    )
    assert draft.status == ExtractionStatus.NEEDS_REVIEW
    assert FieldName.GROSS in draft.conflicts and FieldName.ISSUE_DATE in draft.missing
    assert [candidate.value for candidate in draft.candidates] == ["TEST-99"]


def test_blank_or_scan_text_routes_without_trusting_ocr_as_digital_text() -> None:
    short = extract_text(result("Rechnungsnummer: TEST-99"))
    assert short.status == ExtractionStatus.NEEDS_FALLBACK
    scan = extract_text(result("Rechnungsnummer: OCR-99", scan=True))
    assert scan.status == ExtractionStatus.NEEDS_FALLBACK and not scan.candidates


def test_non_admitted_report_cannot_enter_the_extractor() -> None:
    report = WorkerReport(
        sha256="1" * 64, status=SecurityStatus.DEFERRED, reason="SCANNER_STALE"
    )
    with pytest.raises(ValueError, match="admitted visual"):
        extract_text(report)


def test_held_out_adjacent_totals_remain_a_conflict() -> None:
    reader = PdfReader(ROOT / "hold-ambiguous.pdf")
    draft = extract_text(result(reader.pages[0].extract_text()))
    assert draft.status == ExtractionStatus.NEEDS_REVIEW
    assert FieldName.GROSS in draft.conflicts
