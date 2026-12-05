from pathlib import Path

import pytest

from erechnung_ai.cli import main

pytestmark = pytest.mark.component


def test_cli_admits_without_normalizing_or_disclosing_raw_data(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    spool = tmp_path / "spool"
    spool.mkdir()
    (spool / "sensitive-name.xml").write_bytes(b"<intentionally-incomplete>")
    result = main(
        [
            "admit",
            "sensitive-name.xml",
            "--spool",
            str(spool),
            "--store",
            str(tmp_path / "private" / "receipts.db"),
        ]
    )
    output = capsys.readouterr().out
    assert result == 0 and '"stage":"admission"' in output
    assert "intentionally-incomplete" not in output
    assert "sensitive-name" not in output
