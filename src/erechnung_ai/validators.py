"""Isolated adapters for the pinned structured invoice validators."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from hashlib import file_digest, sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol
from xml.etree.ElementTree import Element, ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from .models import (
    DocumentFormat,
    Finding,
    Severity,
    ValidationResult,
    ValidationStatus,
)

KOSIT_VERSION = "1.6.3"
KOSIT_RULES = "XRechnung 3.0.2 (2026-08-31)"
MUSTANG_VERSION = "2.26.0"
MUSTANG_RULES = "ZUGFeRD 2.5.2 / Factur-X 1.09.2 EN16931"
EN16931_PROFILE = "urn:cen.eu:en16931:2017"

# Bound the parseable report even when an invoice provokes many diagnostics.
MAX_REPORT_BYTES = 16 * 1024 * 1024
MAX_VALIDATION_BYTES = 32 * 1024 * 1024
VARL = "{http://www.xoev.de/de/validator/varl/1}"
SCENARIOS = "{http://www.xoev.de/de/validator/framework/1/scenarios}"
KOSIT_CONFIG_SHA256 = "6df03f80b531d2ea3ed6fdceaa2d2e5a69b004990e48047721942563dd287250"
KOSIT_SCENARIOS = {
    DocumentFormat.XRECHNUNG_UBL: {
        "EN16931 XRechnung (UBL Invoice)",
        "EN16931 XRechnung (UBL CreditNote)",
    },
    DocumentFormat.XRECHNUNG_CII: {"EN16931 XRechnung (CII)"},
}

RULE_CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}")
STRUCTURAL_PATH = re.compile(r"[A-Za-z0-9_{}:/@.\[\]$*%+,-]{1,512}")
MUSTANG_RULE_ID = re.compile(
    r"\[ID ([A-Za-z0-9][A-Za-z0-9_.:-]{0,95})\] from /xslt/[A-Za-z0-9/._-]+\.xslt\)\s*$"
)
PDF_A3 = re.compile(r"\bflavour=3[abu]\b")


@dataclass(frozen=True)
class ValidatorArtifact:
    repository: str
    release: str
    filename: str
    size: int
    digest: str

    @property
    def url(self) -> str:
        return f"https://github.com/{self.repository}/releases/download/{self.release}/{self.filename}"

    def matches(self, path: Path) -> bool:
        if not path.is_file() or path.stat().st_size != self.size:
            return False
        with path.open("rb") as stream:
            return file_digest(stream, "sha256").hexdigest() == self.digest


KOSIT_JAR = ValidatorArtifact(
    "itplr-kosit/validator",
    f"v{KOSIT_VERSION}",
    f"validator-{KOSIT_VERSION}-standalone.jar",
    10_648_594,
    "799e64befca97d4080e03608c80b85dd5a5ecc5f4ae4f35d1116ec2855b9a7c9",
)
KOSIT_CONFIG = ValidatorArtifact(
    "itplr-kosit/validator-configuration-xrechnung",
    "v2026-08-31",
    "xrechnung-3.0.2-validator-configuration-2026-08-31.zip",
    499_607,
    "2530cd107c414511c5d0462ec10f886910395abfca820db82e83d70bf01221a8",
)
MUSTANG_JAR = ValidatorArtifact(
    "ZUGFeRD/mustangproject",
    f"core-{MUSTANG_VERSION}",
    f"Mustang-CLI-{MUSTANG_VERSION}.jar",
    59_163_641,
    "42d7868cb68264874a7b8cab4c3587b03b23ccc7cd72373da917f66758bb9736",
)


def kosit_config_matches(directory: Path) -> bool:
    """Compare the complete expanded rule tree against the official archive."""
    if not (directory / "scenarios.xml").is_file():
        return False

    fingerprint = sha256()
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            return False
        if not path.is_file():
            continue
        fingerprint.update(path.relative_to(directory).as_posix().encode())
        fingerprint.update(b"\0")
        with path.open("rb") as stream:
            fingerprint.update(file_digest(stream, "sha256").digest())
    return fingerprint.hexdigest() == KOSIT_CONFIG_SHA256


class Validator(Protocol):
    def validate(self, format: DocumentFormat, payload: bytes) -> ValidationResult: ...


@dataclass(frozen=True)
class _Tool:
    name: str
    version: str
    rules: str
    artifact: ValidatorArtifact

    def result(
        self,
        status: ValidationStatus,
        findings: tuple[Finding, ...],
        *,
        container_valid: bool | None = None,
        xml_valid: bool | None = None,
    ) -> ValidationResult:
        return ValidationResult(
            validator=self.name,
            version=self.version,
            rules=self.rules,
            status=status,
            findings=findings,
            container_valid=container_valid,
            xml_valid=xml_valid,
        )

    def failure(
        self,
        code: str,
        status: ValidationStatus = ValidationStatus.UNAVAILABLE,
    ) -> ValidationResult:
        return self.result(status, (Finding(code=code, severity=Severity.ERROR),))


_KOSIT = _Tool("KoSIT", KOSIT_VERSION, KOSIT_RULES, KOSIT_JAR)
_MUSTANG = _Tool("Mustang", MUSTANG_VERSION, MUSTANG_RULES, MUSTANG_JAR)


def _report_from_file(path: Path) -> Element:
    with path.open("rb") as stream:
        raw = stream.read(MAX_REPORT_BYTES + 1)
    if len(raw) > MAX_REPORT_BYTES:
        raise ValueError("Validator report exceeds the accepted size.")
    return fromstring(raw, forbid_dtd=True)


def _rule_code(candidate: str | None, fallback: str) -> str:
    return (
        candidate
        if candidate is not None and RULE_CODE.fullmatch(candidate)
        else fallback
    )


def _source_field(candidate: str | None) -> str | None:
    if candidate is not None and STRUCTURAL_PATH.fullmatch(candidate):
        return candidate
    return None


def _rejected_findings(findings: tuple[Finding, ...]) -> tuple[Finding, ...]:
    if any(item.severity == Severity.ERROR for item in findings):
        return findings
    return (*findings, Finding(code="VALIDATION_REJECTED", severity=Severity.ERROR))


def _kosit_findings(report: Element) -> tuple[Finding, ...]:
    findings = []
    for node in report.iter(f"{VARL}message"):
        native_level = node.get("level")
        nonblocking = native_level in {"warning", "information", "notice"}
        source = _source_field(node.get("xpathLocation"))
        if source is None:
            line, column = node.get("lineNumber"), node.get("columnNumber")
            if (
                line
                and column
                and line.isascii()
                and line.isdecimal()
                and column.isascii()
                and column.isdecimal()
            ):
                source = f"line {line}, column {column}"
        # Text can contain document values. Keep only the rule metadata.
        findings.append(
            Finding(
                code=_rule_code(node.get("code"), "KOSIT_MESSAGE"),
                severity=Severity.WARNING if nonblocking else Severity.ERROR,
                field=source,
                detail=f"KoSIT level: {native_level}"
                if nonblocking
                else "KoSIT blocking diagnostic",
            )
        )
    return tuple(findings)


def _parse_kosit(
    report: Element, format: DocumentFormat, returncode: int
) -> ValidationResult:
    if report.tag != f"{VARL}report" or report.findtext(f"{VARL}engine/{VARL}name") != (
        f"KoSIT Validator {KOSIT_VERSION}"
    ):
        return _KOSIT.failure("VALIDATOR_REPORT_INVALID")

    findings = _kosit_findings(report)
    scenario = report.findtext(
        f"{VARL}scenarioMatched/{SCENARIOS}scenario/{SCENARIOS}name"
    )
    if scenario is not None and scenario not in KOSIT_SCENARIOS[format]:
        mismatch = Finding(code="VALIDATOR_PROFILE_MISMATCH", severity=Severity.ERROR)
        return _KOSIT.result(
            ValidationStatus.INVALID, (*findings, mismatch), xml_valid=False
        )

    accept = report.find(f"{VARL}assessment/{VARL}accept") is not None
    reject = report.find(f"{VARL}assessment/{VARL}reject") is not None
    valid = report.get("valid")
    if valid not in {"true", "false"} or accept == reject:
        return _KOSIT.failure("VALIDATOR_REPORT_INVALID")
    if (
        reject
        or valid == "false"
        or any(item.severity == Severity.ERROR for item in findings)
    ):
        return _KOSIT.result(
            ValidationStatus.INVALID, _rejected_findings(findings), xml_valid=False
        )
    if scenario is None or returncode != 0:
        return _KOSIT.failure("VALIDATOR_REPORT_INVALID")

    return _KOSIT.result(ValidationStatus.VALID, findings, xml_valid=True)


def _native_status(element: Element | None) -> bool | None:
    value = element.get("status") if element is not None else None
    if value == "valid":
        return True
    if value == "invalid":
        return False
    return None


def _mustang_findings(report: Element) -> tuple[Finding, ...]:
    findings = []
    for node in report.findall("./messages/*") + report.findall("./*/messages/*"):
        tag = node.tag
        match = MUSTANG_RULE_ID.search(node.text or "")
        fallback = {
            "error": "MUSTANG_ERROR",
            "warning": "MUSTANG_WARNING",
            "notice": "MUSTANG_NOTICE",
        }
        nonblocking = tag in {"warning", "notice"}
        findings.append(
            Finding(
                code=match.group(1) if match else fallback.get(tag, "MUSTANG_MESSAGE"),
                severity=Severity.WARNING if nonblocking else Severity.ERROR,
                field=_source_field(node.get("location")),
                detail=f"Mustang level: {tag}"
                if tag in fallback
                else "Mustang blocking diagnostic",
            )
        )
    return tuple(findings)


def _parse_mustang(report: Element, returncode: int) -> ValidationResult:
    if report.tag != "validation":
        return _MUSTANG.failure("VALIDATOR_REPORT_INVALID")

    findings = _mustang_findings(report)
    outcome = _native_status(report.find("summary"))
    container_valid = _native_status(report.find("pdf/summary"))
    xml_valid = _native_status(report.find("xml/summary"))
    if outcome is None:
        return _MUSTANG.failure("VALIDATOR_REPORT_INVALID")

    if outcome is False or container_valid is False or xml_valid is False:
        return _MUSTANG.result(
            ValidationStatus.INVALID,
            _rejected_findings(findings),
            container_valid=container_valid,
            xml_valid=xml_valid,
        )

    validator = report.find("xml/info/validator")
    if (
        returncode != 0
        or validator is None
        or validator.get("version") != MUSTANG_VERSION
    ):
        return _MUSTANG.failure("VALIDATOR_REPORT_INVALID")

    if (
        report.findtext("xml/info/profile") != EN16931_PROFILE
        or report.findtext("xml/info/version") != "2"
    ):
        mismatch = Finding(code="VALIDATOR_PROFILE_MISMATCH", severity=Severity.ERROR)
        return _MUSTANG.result(
            ValidationStatus.INVALID,
            (*findings, mismatch),
            container_valid=container_valid,
            xml_valid=False,
        )

    pdf = report.find("pdf")
    if pdf is None or container_valid is not True or xml_valid is not True:
        return _MUSTANG.failure("VALIDATOR_REPORT_INVALID")
    if not PDF_A3.search(pdf.text or ""):
        not_pdfa = Finding(code="ZUGFERD_PDFA3_REQUIRED", severity=Severity.ERROR)
        return _MUSTANG.result(
            ValidationStatus.INVALID,
            (*findings, not_pdfa),
            container_valid=False,
            xml_valid=True,
        )
    if any(item.severity == Severity.ERROR for item in findings):
        return _MUSTANG.result(
            ValidationStatus.INVALID, findings, container_valid=True, xml_valid=True
        )

    return _MUSTANG.result(
        ValidationStatus.VALID, findings, container_valid=True, xml_valid=True
    )


class JavaValidator:
    """Validate discovered formats locally without returning raw validator output."""

    def __init__(
        self,
        artifact_dir: Path,
        *,
        timeout: float = 30.0,
        java: str = "java",
    ) -> None:
        self.artifact_dir = artifact_dir.resolve()
        self.timeout = timeout
        self.java = java

    def validate(self, format: DocumentFormat, payload: bytes) -> ValidationResult:
        if format not in KOSIT_SCENARIOS and format != DocumentFormat.ZUGFERD:
            return ValidationResult(
                validator="none",
                version="",
                rules="",
                status=ValidationStatus.INVALID,
                findings=(
                    Finding(
                        code="UNSUPPORTED_VALIDATION_FORMAT", severity=Severity.ERROR
                    ),
                ),
            )

        tool = _MUSTANG if format == DocumentFormat.ZUGFERD else _KOSIT
        if len(payload) > MAX_VALIDATION_BYTES:
            return tool.failure("DOCUMENT_TOO_LARGE", ValidationStatus.INVALID)
        if tool is _MUSTANG and not payload.startswith(b"%PDF-"):
            return tool.failure("MALFORMED_PDF", ValidationStatus.INVALID)

        jar = self.artifact_dir / tool.artifact.filename
        configs = self.artifact_dir / "kosit"
        try:
            if not tool.artifact.matches(jar):
                return tool.failure("VALIDATOR_ARTIFACT_UNVERIFIED")
            if tool is _KOSIT:
                if not kosit_config_matches(configs):
                    return tool.failure("VALIDATOR_ARTIFACT_UNVERIFIED")
                try:
                    fromstring(payload, forbid_dtd=True)
                except (DefusedXmlException, LookupError, ParseError, ValueError):
                    return tool.failure("MALFORMED_XML", ValidationStatus.INVALID)

            with TemporaryDirectory(prefix="erechnung-validation-") as directory:
                private = Path(directory)
                source = private / (
                    "invoice.pdf" if tool is _MUSTANG else "invoice.xml"
                )
                source.write_bytes(payload)
                command = [
                    self.java,
                    "-Xmx512m",
                    "-Djava.awt.headless=true",
                    f"-Djava.io.tmpdir={private}",
                    "-Djavax.xml.accessExternalDTD=",
                    "-Djavax.xml.accessExternalSchema=file,jar:file",
                    "-Djavax.xml.accessExternalStylesheet=file,jar:file",
                    "-jar",
                    str(jar),
                ]
                if tool is _KOSIT:
                    result = self._run(
                        [
                            *command,
                            "-s",
                            str(configs / "scenarios.xml"),
                            "-r",
                            str(configs),
                            "-o",
                            str(private),
                            str(source),
                        ],
                        private,
                        subprocess.DEVNULL,
                    )
                    report = _report_from_file(private / "invoice-report.xml")
                    return _parse_kosit(report, format, result.returncode)

                report_path = private / "mustang-report.xml"
                with report_path.open("wb") as stream:
                    result = self._run(
                        [
                            *command,
                            "--action",
                            "validate",
                            "--source",
                            str(source),
                            "--disable-file-logging",
                        ],
                        private,
                        stream.fileno(),
                    )
                return _parse_mustang(_report_from_file(report_path), result.returncode)
        except subprocess.TimeoutExpired:
            return tool.failure("VALIDATOR_TIMEOUT", ValidationStatus.TIMEOUT)
        except (DefusedXmlException, LookupError, ParseError, ValueError):
            return tool.failure("VALIDATOR_REPORT_INVALID")
        except OSError:
            return tool.failure("VALIDATOR_UNAVAILABLE")

    def _run(
        self, command: list[str], directory: Path, stdout: int
    ) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            command,
            cwd=directory,
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=subprocess.DEVNULL,
            timeout=self.timeout,
            check=False,
        )
