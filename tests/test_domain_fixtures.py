"""Reproduce the tracked M1 accounting cases through normal structured intake."""

import json
from hashlib import sha256
from pathlib import Path
from typing import TypedDict, cast

import pytest
from pypdf import PdfReader

from erechnung_ai.intake import StructuredIntake
from erechnung_ai.models import DocumentFormat, ValidationResult, ValidationStatus
from erechnung_ai.store import IntakeStore

pytestmark = pytest.mark.component

FIXTURES = Path(__file__).resolve().parents[1] / "samples/m1"


class Fixture(TypedDict):
    id: str
    file: str
    sha256: str
    format: str
    disposition: str
    expected_findings: dict[str, str]
    expected: dict[str, object]
    expected_evidence: list[str]


MANIFEST = json.loads((FIXTURES / "manifest.json").read_text())
CASES = cast(list[Fixture], MANIFEST["cases"])


class FixtureValidator:
    """Pass the synthetic fixture to application policy without claiming conformance."""

    def __init__(self) -> None:
        self.calls: list[tuple[DocumentFormat, bytes]] = []

    def validate(self, format: DocumentFormat, payload: bytes) -> ValidationResult:
        self.calls.append((format, payload))
        return ValidationResult(
            validator="fixture-stub",
            version="1",
            rules="application-level tests",
            status=ValidationStatus.VALID,
        )


def assert_expected(actual: object, expected: object) -> None:
    if isinstance(expected, dict):
        assert isinstance(actual, dict)
        for key, value in expected.items():
            assert key in actual
            assert_expected(actual[key], value)
    elif isinstance(expected, list):
        assert isinstance(actual, list)
        for item, value in zip(actual, expected, strict=True):
            assert_expected(item, value)
    else:
        assert actual == expected


def test_manifest_has_unique_cases_and_files() -> None:
    assert MANIFEST["schema_version"] == 1
    assert MANIFEST["origin"] == "synthetic"
    assert len({case["id"] for case in CASES}) == len(CASES)
    assert len({case["file"] for case in CASES}) == len(CASES)


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_synthetic_application_policy(case: Fixture, tmp_path: Path) -> None:
    payload = (FIXTURES / case["file"]).read_bytes()
    assert sha256(payload).hexdigest() == case["sha256"]
    validator = FixtureValidator()
    result = StructuredIntake(
        IntakeStore(tmp_path / "intake.sqlite3"), validator
    ).ingest(
        payload,
        "synthetic-fixture",
    )

    assert result.format.value == case["format"]
    assert result.disposition.value == case["disposition"]
    assert {
        finding.code: finding.severity.value for finding in result.findings
    } == case["expected_findings"]
    assert validator.calls == [(result.format, payload)]
    assert result.invoice is not None
    assert_expected(result.invoice.model_dump(mode="json"), case["expected"])
    for field in case["expected_evidence"]:
        assert result.invoice.evidence[field].path


def test_hybrid_contains_different_visible_amount(tmp_path: Path) -> None:
    path = FIXTURES / "hybrid-xml-authority.pdf"
    with path.open("rb") as stream:
        assert "TOTAL EUR 999.00" in PdfReader(stream).pages[0].extract_text()

    result = StructuredIntake(
        IntakeStore(tmp_path / "intake.sqlite3"), FixtureValidator()
    ).ingest(path.read_bytes(), "synthetic-fixture")

    assert result.invoice is not None
    assert result.invoice.model_dump(mode="json")["totals"]["gross"] == "357.00"
    assert any(finding.code == "HYBRID_RENDER_UNCHECKED" for finding in result.findings)
