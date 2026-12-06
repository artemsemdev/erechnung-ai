import json
import subprocess
import sys
from pathlib import Path

import pytest
from pypdf import PdfReader

from erechnung_ai.classify import classify
from erechnung_ai.models import DocumentFormat
from erechnung_ai.normalize import normalize

pytestmark = [pytest.mark.integration, pytest.mark.e2e]
ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "samples/m3"


def issue(
    source: Path, work: Path, validators: Path
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "erechnung_ai",
            "issue-erp",
            str(source),
            "--erp-profile",
            str(SAMPLES / "erp-profile.json"),
            "--validators",
            str(validators),
            "--outbound-store",
            str(work / "private" / "state.db"),
            "--output",
            str(work / "issued"),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=420,
        check=False,
    )


def test_outbound_cli_validates_and_replays_both_supported_golden_invoices(
    tmp_path: Path,
) -> None:
    source = SAMPLES / "outbound.csv"
    first = issue(source, tmp_path, ROOT / ".local/validators")
    assert first.returncode == 0, (first.stdout, first.stderr)
    result = json.loads(first.stdout)["invoices"]
    assert len(result) == 2
    for entry, reference, total in zip(
        result, ("SYN-OUT-001", "SYN-OUT-002"), ("160.60", "1.20"), strict=True
    ):
        pdf = tmp_path / "issued" / entry["filename"]
        classified = classify(pdf.read_bytes())
        assert classified.format == DocumentFormat.ZUGFERD and classified.xml
        normalized = normalize(classified.format, classified.xml)
        assert (
            normalized.invoice_id == reference and str(normalized.totals.gross) == total
        )
        assert (
            entry["validation"]["container_valid"] and entry["validation"]["xml_valid"]
        )
        assert "Rechnung" in "".join(
            page.extract_text() for page in PdfReader(pdf).pages
        )
    retry = issue(source, tmp_path, tmp_path / "no-tool")
    assert retry.returncode == 0 and json.loads(retry.stdout)["invoices"] == result
    changed = tmp_path / "changed.csv"
    changed.write_bytes(source.read_bytes().replace(b"Fachbuch", b"Fachbuch neu"))
    conflict = issue(changed, tmp_path, ROOT / ".local/validators")
    assert conflict.returncode and "OUTBOUND_ID_CONFLICT" in conflict.stdout
    assert len(list((tmp_path / "issued").glob("*.pdf"))) == 2


def test_invalid_or_unavailable_output_remains_withheld(tmp_path: Path) -> None:
    invalid = tmp_path / "bad.csv"
    invalid.write_bytes(
        (SAMPLES / "outbound.csv").read_bytes().replace(b";20095;", b";2009;")
    )
    result = issue(invalid, tmp_path, tmp_path / "missing")
    assert result.returncode and "buyer_postcode" in result.stderr
    unavailable = issue(SAMPLES / "outbound.csv", tmp_path, tmp_path / "missing")
    assert unavailable.returncode and "OUTBOUND_TOOL_UNAVAILABLE" in unavailable.stdout
    assert not list((tmp_path / "issued").glob("*.pdf"))
