"""Validator failure and profile guards without spawning Java."""

import os
import subprocess
from pathlib import Path

import pytest

from erechnung_ai import validators
from erechnung_ai.models import DocumentFormat, Severity, ValidationStatus
from erechnung_ai.validators import JavaValidator

VALID_KOSIT = b"""<report xmlns="http://www.xoev.de/de/validator/varl/1" valid="true">
  <engine><name>KoSIT Validator 1.6.3</name></engine>
  <scenarioMatched>
    <scenario xmlns="http://www.xoev.de/de/validator/framework/1/scenarios">
      <name>EN16931 XRechnung (UBL Invoice)</name>
    </scenario>
    <validationStepResult>
      <message level="information" code="BR-DE-TMP-32" xpathLocation="/Invoice[1]">example</message>
    </validationStepResult>
  </scenarioMatched>
  <assessment><accept/></assessment>
</report>"""

VALID_MUSTANG = b"""<validation>
  <pdf>ValidationResult [flavour=3u, isCompliant=true]<summary status="valid"/></pdf>
  <xml>
    <info>
      <version>2</version>
      <profile>urn:cen.eu:en16931:2017</profile>
      <validator version="2.26.0"/>
    </info>
    <messages>
      <notice location="/rsm:CrossIndustryInvoice[1]">
        example [ID BR-DE-15] from /xslt/XR_30/XRechnung-CII-validation.xslt)
      </notice>
    </messages>
    <summary status="valid"/>
  </xml>
  <summary status="valid"/>
</validation>"""


@pytest.fixture
def validator(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> JavaValidator:
    monkeypatch.setattr(
        validators.ValidatorArtifact, "matches", lambda _self, _path: True
    )
    monkeypatch.setattr(validators, "kosit_config_matches", lambda _path: True)
    return JavaValidator(tmp_path)


def respond(
    monkeypatch: pytest.MonkeyPatch,
    client: JavaValidator,
    report: bytes,
    *,
    returncode: int = 0,
) -> None:
    def run(
        command: list[str],
        directory: Path,
        stdout: int,
    ) -> subprocess.CompletedProcess[bytes]:
        if stdout == subprocess.DEVNULL:
            (directory / "invoice-report.xml").write_bytes(report)
        else:
            os.write(stdout, report)
        return subprocess.CompletedProcess(command, returncode)

    monkeypatch.setattr(client, "_run", run)


def test_kosit_preserves_rule_code_level_and_location(
    validator: JavaValidator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    respond(monkeypatch, validator, VALID_KOSIT)

    result = validator.validate(DocumentFormat.XRECHNUNG_UBL, b"<Invoice/>")

    assert result.status == ValidationStatus.VALID
    assert result.xml_valid is True
    assert result.container_valid is None
    (finding,) = result.findings
    assert finding.code == "BR-DE-TMP-32"
    assert finding.field == "/Invoice[1]"
    assert finding.severity == Severity.WARNING
    assert finding.detail == "KoSIT level: information"
    assert "example" not in result.model_dump_json()


def test_kosit_does_not_accept_generic_en16931_as_xrechnung(
    validator: JavaValidator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    generic = VALID_KOSIT.replace(
        b"EN16931 XRechnung (UBL Invoice)", b"EN16931 (UBL Invoice)"
    )
    respond(monkeypatch, validator, generic)

    result = validator.validate(DocumentFormat.XRECHNUNG_UBL, b"<Invoice/>")

    assert result.status == ValidationStatus.INVALID
    assert result.xml_valid is False
    assert result.findings[-1].code == "VALIDATOR_PROFILE_MISMATCH"


def test_rejected_invoice_uses_returned_validation_report(
    validator: JavaValidator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rejected = (
        VALID_KOSIT.replace(b'valid="true"', b'valid="false"')
        .replace(b'level="information"', b'level="error"')
        .replace(b"<accept/>", b"<reject/>")
    )
    respond(monkeypatch, validator, rejected, returncode=1)

    result = validator.validate(DocumentFormat.XRECHNUNG_UBL, b"<Invoice/>")

    assert result.status == ValidationStatus.INVALID
    assert result.findings[0].severity == Severity.ERROR


def test_mustang_report_keeps_container_and_xml_results(
    validator: JavaValidator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    respond(monkeypatch, validator, VALID_MUSTANG)
    accepted = validator.validate(DocumentFormat.ZUGFERD, b"%PDF-1.7")
    assert accepted.status == ValidationStatus.VALID
    assert accepted.container_valid is True
    assert accepted.xml_valid is True
    assert accepted.findings[0].code == "BR-DE-15"

    bad_container = VALID_MUSTANG.replace(b"flavour=3u", b"flavour=1b")
    respond(monkeypatch, validator, bad_container)
    rejected = validator.validate(DocumentFormat.ZUGFERD, b"%PDF-1.7")
    assert rejected.status == ValidationStatus.INVALID
    assert rejected.container_valid is False
    assert rejected.xml_valid is True
    assert rejected.findings[-1].code == "ZUGFERD_PDFA3_REQUIRED"


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (
            subprocess.TimeoutExpired("java", 0.1),
            ValidationStatus.TIMEOUT,
            "VALIDATOR_TIMEOUT",
        ),
        (FileNotFoundError(), ValidationStatus.UNAVAILABLE, "VALIDATOR_UNAVAILABLE"),
    ],
)
def test_tool_failure_blocks_validation(
    validator: JavaValidator,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    status: ValidationStatus,
    code: str,
) -> None:
    def fail(
        _command: list[str], _directory: Path, _stdout: int
    ) -> subprocess.CompletedProcess[bytes]:
        raise error

    monkeypatch.setattr(validator, "_run", fail)

    result = validator.validate(DocumentFormat.XRECHNUNG_UBL, b"<Invoice/>")

    assert result.status == status
    assert result.findings[0].code == code


@pytest.mark.parametrize(
    "xml",
    [b"<Invoice>", b'<?xml version="1.0" encoding="UnknownEncoding"?><Invoice/>'],
)
def test_malformed_xml_does_not_reach_java(
    validator: JavaValidator,
    monkeypatch: pytest.MonkeyPatch,
    xml: bytes,
) -> None:
    def never_called(*_args: object) -> None:
        pytest.fail("Malformed XML reached Java.")

    monkeypatch.setattr(validator, "_run", never_called)

    result = validator.validate(DocumentFormat.XRECHNUNG_UBL, xml)

    assert result.status == ValidationStatus.INVALID
    assert result.findings[0].code == "MALFORMED_XML"


def test_incomplete_validator_report_is_unavailable(
    validator: JavaValidator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    report = VALID_MUSTANG.replace(b'<summary status="valid"/>', b"", 1)
    respond(monkeypatch, validator, report)

    result = validator.validate(DocumentFormat.ZUGFERD, b"%PDF-1.7")

    assert result.status == ValidationStatus.UNAVAILABLE
    assert result.findings[0].code == "VALIDATOR_REPORT_INVALID"


def test_missing_artifact_fails_before_validation(tmp_path: Path) -> None:
    result = JavaValidator(tmp_path).validate(
        DocumentFormat.XRECHNUNG_UBL, b"<Invoice/>"
    )
    assert result.status == ValidationStatus.UNAVAILABLE
    assert result.findings[0].code == "VALIDATOR_ARTIFACT_UNVERIFIED"
