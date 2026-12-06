"""One-file processing protocol for the restricted Linux worker."""

import base64
import os
import re
import selectors
import shutil
import stat
import struct
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from hashlib import file_digest, sha256
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from time import monotonic, time
from typing import Literal, Self
from uuid import uuid4
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring
from pydantic import Field, ValidationError, model_validator

from ..classify import MAX_DOCUMENT_BYTES, classify
from ..models import (
    Contract,
    DocumentFormat,
    Invoice,
    Severity,
    ValidationResult,
    ValidationStatus,
)
from ..normalize import NormalizationError, normalize
from ..validators import JavaValidator, Validator
from .admission import AdmissionGate, Receipt, SecurityStatus

MAX_RESULT_BYTES = 16 * 1024 * 1024
MAX_VISUAL_PAGE_PIXELS = 1280 * 1280
MAX_RASTER_BYTES = 9 * 1024 * 1024
_VISUAL = {DocumentFormat.PLAIN_PDF, DocumentFormat.SCAN}
_STRUCTURED = {
    DocumentFormat.XRECHNUNG_UBL,
    DocumentFormat.XRECHNUNG_CII,
    DocumentFormat.ZUGFERD,
}


class ScanStatus(StrEnum):
    CLEAN = "clean"
    HIT = "hit"
    STALE = "stale"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class ScanOutcome:
    status: ScanStatus
    revision: str | None = None


class TextRegion(Contract):
    text: str = Field(min_length=1, max_length=320)
    bounds: tuple[float, float, float, float]

    @model_validator(mode="after")
    def bounded(self) -> Self:
        left, top, right, bottom = self.bounds
        if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
            raise ValueError("Text evidence must be inside the page.")
        return self


class VisualPage(Contract):
    number: int = Field(ge=1, le=8)
    width: int = Field(ge=1, le=1280)
    height: int = Field(ge=1, le=1280)
    text: str = Field(max_length=24_000)
    text_origin: Literal["pdf", "ocr"]
    raster_base64: str = Field(min_length=1, max_length=4 * 1024 * 1024)
    regions: tuple[TextRegion, ...] = Field(default=(), max_length=500)


def screened_png(page: VisualPage) -> bytes:
    payload = base64.b64decode(page.raster_base64, validate=True)
    if (
        len(payload) < 33
        or not payload.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
        or struct.unpack_from(">II", payload, 16) != (page.width, page.height)
        or not payload.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82")
    ):
        raise ValueError("Invalid screened PNG.")
    return payload


class WorkerReport(Contract):
    schema_version: Literal[1] = 1
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: SecurityStatus
    reason: str = Field(pattern=r"^[A-Z0-9_]{1,64}$")
    scanner_revision: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9._-]{1,96}$"
    )
    document_format: DocumentFormat | None = None
    validation: ValidationResult | None = None
    invoice: Invoice | None = None
    pages: tuple[VisualPage, ...] = Field(default=(), max_length=8)

    @model_validator(mode="after")
    def valid_lane(self) -> Self:
        if self.status == SecurityStatus.ADMITTED:
            if self.scanner_revision is None:
                raise ValueError(
                    "An admitted result must identify its scanner snapshot."
                )
            if self.document_format in _STRUCTURED:
                if (
                    self.invoice is None
                    or self.validation is None
                    or self.validation.status != ValidationStatus.VALID
                    or self.pages
                ):
                    raise ValueError(
                        "An admitted structured invoice must retain valid XML evidence."
                    )
            elif (
                self.document_format not in _VISUAL
                or not self.pages
                or self.invoice is not None
                or self.validation is not None
            ):
                raise ValueError(
                    "An admitted visual invoice must retain visual evidence."
                )
        elif self.pages or self.invoice is not None:
            raise ValueError("A held input cannot publish derivatives.")
        if [page.number for page in self.pages] != list(range(1, len(self.pages) + 1)):
            raise ValueError("Worker pages must be sequential.")
        return self


class WorkerFailure(RuntimeError):
    """The worker did not produce a trusted protocol response."""


class _SignatureSnapshot(Contract):
    revision: str = Field(pattern=r"^[0-9A-Za-z._-]{1,96}$")
    updated_at: int = Field(gt=0)
    synthetic: bool = False
    files: dict[str, str] = Field(min_length=1, max_length=8)


def scan_with_clamav(
    path: Path, database: Path, *, allow_synthetic: bool = False
) -> ScanOutcome:
    try:
        snapshot = _SignatureSnapshot.model_validate_json(
            (database / "snapshot.json").read_bytes()
        )
        if snapshot.synthetic and not allow_synthetic:
            return ScanOutcome(ScanStatus.UNAVAILABLE)
        actual = {
            file.name for file in database.iterdir() if file.name != "snapshot.json"
        }
        if actual != snapshot.files.keys():
            return ScanOutcome(ScanStatus.UNAVAILABLE)
        for filename, digest in snapshot.files.items():
            if not re.fullmatch(r"[a-zA-Z0-9_-]+\.(?:cvd|cld|ndb)", filename):
                return ScanOutcome(ScanStatus.UNAVAILABLE)
            with (database / filename).open("rb") as stream:
                if file_digest(stream, "sha256").hexdigest() != digest:
                    return ScanOutcome(ScanStatus.UNAVAILABLE)
        age_seconds = int(time()) - snapshot.updated_at
        if not -3600 <= age_seconds <= 7 * 86400:
            return ScanOutcome(ScanStatus.STALE, snapshot.revision)
        result = subprocess.run(
            [
                "clamscan",
                "--no-summary",
                "--alert-exceeds-max=yes",
                f"--database={database}",
                str(path),
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
            check=False,
        )
    except (OSError, ValidationError, subprocess.TimeoutExpired):
        return ScanOutcome(ScanStatus.UNAVAILABLE)
    outcomes = {0: ScanStatus.CLEAN, 1: ScanStatus.HIT}
    return ScanOutcome(
        outcomes.get(result.returncode, ScanStatus.UNAVAILABLE), snapshot.revision
    )


def render_visual(path: Path, texts: tuple[str, ...]) -> tuple[VisualPage, ...]:
    prefix = path.parent / "page"
    try:
        subprocess.run(
            ["pdftoppm", "-png", "-scale-to", "1280", str(path), str(prefix)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=20,
            check=True,
        )
        files = sorted(path.parent.glob("page-*.png"))
        if (
            len(files) != len(texts)
            or sum(file.stat().st_size for file in files) > MAX_RASTER_BYTES
        ):
            raise WorkerFailure("VISUAL_RASTER_LIMIT")
        positional = _text_regions(path) if any(text.strip() for text in texts) else ()
        pages = []
        for index, (file, text) in enumerate(zip(files, texts, strict=True), start=1):
            raster = file.read_bytes()
            if len(raster) < 24 or not raster.startswith(
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            ):
                raise WorkerFailure("VISUAL_RASTER_INVALID")
            width, height = struct.unpack_from(">II", raster, 16)
            if width * height > MAX_VISUAL_PAGE_PIXELS:
                raise WorkerFailure("VISUAL_RASTER_LIMIT")
            origin: Literal["pdf", "ocr"] = "pdf" if text.strip() else "ocr"
            if origin == "ocr":
                text_path = path.parent / f"ocr-{index}"
                subprocess.run(
                    [
                        "tesseract",
                        str(file),
                        str(text_path),
                        "-l",
                        "deu+eng",
                        "--psm",
                        "11",
                    ],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=12,
                    check=True,
                )
                with text_path.with_suffix(".txt").open("rb") as stream:
                    raw = stream.read(24_001)
                if len(raw) > 24_000:
                    raise WorkerFailure("VISUAL_TEXT_LIMIT")
                text = raw.decode("utf-8", errors="replace")
            pages.append(
                VisualPage(
                    number=index,
                    width=width,
                    height=height,
                    text=text,
                    text_origin=origin,
                    raster_base64=base64.b64encode(raster).decode("ascii"),
                    regions=positional[index - 1] if index <= len(positional) else (),
                )
            )
        return tuple(pages)
    except (OSError, subprocess.SubprocessError, ValidationError) as error:
        raise WorkerFailure("VISUAL_PREPROCESS_FAILED") from error


def _text_regions(path: Path) -> tuple[tuple[TextRegion, ...], ...]:
    destination = path.parent / "layout.xhtml"
    try:
        subprocess.run(
            ["pdftotext", "-bbox-layout", "-enc", "UTF-8", str(path), str(destination)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=True,
        )
        with destination.open("rb") as stream:
            content = stream.read(2_000_001)
        if len(content) > 2_000_000:
            return ()
        document = fromstring(content, forbid_entities=True, forbid_external=True)
        pages = []
        for page in document.findall(".//{*}page"):
            width, height = float(page.attrib["width"]), float(page.attrib["height"])
            if not width > 0 or not height > 0:
                return ()
            regions: list[TextRegion] = []
            for line in page.findall(".//{*}line"):
                text = " ".join((word.text or "") for word in line.findall("{*}word"))
                bounds = (
                    float(line.attrib["xMin"]) / width,
                    float(line.attrib["yMin"]) / height,
                    float(line.attrib["xMax"]) / width,
                    float(line.attrib["yMax"]) / height,
                )
                if 1 <= len(text) <= 320 and len(regions) < 500:
                    try:
                        regions.append(TextRegion(text=text, bounds=bounds))
                    except ValidationError:
                        continue
            pages.append(tuple(regions))
        return tuple(pages)
    except (
        OSError,
        ValueError,
        KeyError,
        ParseError,
        DefusedXmlException,
        subprocess.SubprocessError,
    ):
        return ()


def process_file(
    path: Path,
    scanner: Callable[[Path], ScanOutcome],
    validator: Validator,
    render: Callable[[Path, tuple[str, ...]], tuple[VisualPage, ...]],
) -> WorkerReport:
    with path.open("rb") as stream:
        payload = stream.read(MAX_DOCUMENT_BYTES + 1)
    if len(payload) > MAX_DOCUMENT_BYTES:
        raise WorkerFailure("DOCUMENT_TOO_LARGE")
    digest = sha256(payload).hexdigest()
    scan = scanner(path)
    if scan.status != ScanStatus.CLEAN or not scan.revision:
        reason = {
            ScanStatus.HIT: "SCREENING_HIT",
            ScanStatus.STALE: "SCANNER_STALE",
        }.get(scan.status, "SCANNER_UNAVAILABLE")
        status = (
            SecurityStatus.QUARANTINED
            if scan.status == ScanStatus.HIT
            else SecurityStatus.DEFERRED
        )
        return WorkerReport(
            sha256=digest, status=status, reason=reason, scanner_revision=scan.revision
        )

    document = classify(payload, pilot=True)
    if document.finding is not None:
        status = (
            SecurityStatus.QUARANTINED
            if document.finding.severity == Severity.ERROR
            else SecurityStatus.UNSUPPORTED
        )
        return WorkerReport(
            sha256=digest,
            status=status,
            reason=document.finding.code,
            scanner_revision=scan.revision,
            document_format=document.format,
        )
    if document.format in _STRUCTURED and document.xml is not None:
        validation = validator.validate(document.format, payload)
        if validation.status == ValidationStatus.VALID:
            try:
                invoice = normalize(document.format, document.xml)
            except NormalizationError as error:
                return WorkerReport(
                    sha256=digest,
                    status=SecurityStatus.REVIEW_REQUIRED,
                    reason=error.code,
                    scanner_revision=scan.revision,
                    document_format=document.format,
                    validation=validation,
                )
            return WorkerReport(
                sha256=digest,
                status=SecurityStatus.ADMITTED,
                reason="STRUCTURED_VALIDATED",
                scanner_revision=scan.revision,
                document_format=document.format,
                validation=validation,
                invoice=invoice,
            )
        status = (
            SecurityStatus.QUARANTINED
            if validation.status == ValidationStatus.INVALID
            else SecurityStatus.DEFERRED
        )
        return WorkerReport(
            sha256=digest,
            status=status,
            reason=f"VALIDATION_{validation.status.value.upper()}",
            scanner_revision=scan.revision,
            document_format=document.format,
            validation=validation,
        )
    if document.format in _VISUAL and document.visual_text:
        try:
            pages = render(path, document.visual_text)
        except WorkerFailure as error:
            return WorkerReport(
                sha256=digest,
                status=SecurityStatus.DEFERRED,
                reason=str(error),
                scanner_revision=scan.revision,
                document_format=document.format,
            )
        return WorkerReport(
            sha256=digest,
            status=SecurityStatus.ADMITTED,
            reason="VISUAL_READY",
            scanner_revision=scan.revision,
            document_format=document.format,
            pages=pages,
        )
    return WorkerReport(
        sha256=digest,
        status=SecurityStatus.QUARANTINED,
        reason="UNAVAILABLE_DOCUMENT_PATH",
        scanner_revision=scan.revision,
        document_format=document.format,
    )


def process_receipt(
    gate: AdmissionGate,
    receipt_id: str,
    run: Callable[[bytes], WorkerReport],
) -> Receipt | None:
    job = gate.claim(receipt_id)
    if job is None:
        return None
    try:
        report = run(job.original)
    except WorkerFailure as error:
        return gate.finish(job, SecurityStatus.DEFERRED, str(error))
    if report.sha256 != job.receipt.sha256:
        return gate.finish(job, SecurityStatus.DEFERRED, "WORKER_DIGEST_MISMATCH")
    output = (
        report.model_dump_json().encode()
        if report.status == SecurityStatus.ADMITTED
        else None
    )
    return gate.finish(
        job,
        report.status,
        report.reason,
        output,
        scanner_revision=report.scanner_revision,
    )


class DockerProcess:
    """Use a locally provisioned immutable image via a Unix-domain Docker socket."""

    def __init__(
        self, socket: Path, image: str, *, synthetic: bool = False, timeout: int = 150
    ) -> None:
        if not socket.is_absolute() or ":" in str(socket):
            raise ValueError("Use a local absolute Docker socket path.")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
            raise ValueError("Use the provisioned local Docker image ID.")
        if not 1 <= timeout <= 165:
            raise ValueError("The worker timeout must fit inside the claim lease.")
        self.socket = socket
        self.image = image
        self.synthetic = synthetic
        self.timeout = timeout

    def command(self, name: str) -> list[str]:
        return [
            "docker",
            "--host",
            f"unix://{self.socket}",
            "run",
            "--rm",
            "--interactive",
            "--name",
            name,
            "--pull=never",
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=10001:10001",
            "--memory=1536m",
            "--memory-swap=1536m",
            "--cpus=2",
            "--pids-limit=64",
            "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=160m,mode=1777",
            self.image,
            *(["--synthetic-fixtures"] if self.synthetic else []),
        ]

    def __call__(self, payload: bytes) -> WorkerReport:
        name = f"erechnung-worker-{uuid4().hex}"
        command = self.command(name)
        deadline = monotonic() + self.timeout
        docker = shutil.which(command[0])
        if docker is None:
            raise WorkerFailure("WORKER_UNAVAILABLE")
        command[0] = docker
        try:
            if not stat.S_ISSOCK(self.socket.stat().st_mode):
                raise WorkerFailure("WORKER_UNAVAILABLE")
            with TemporaryFile() as original:
                original.write(payload)
                original.seek(0)
                with subprocess.Popen(
                    command,
                    stdin=original,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    env={"PATH": os.defpath},
                ) as process:
                    try:
                        if process.stdout is None:
                            raise WorkerFailure("WORKER_UNAVAILABLE")
                        report = _read_worker_output(process.stdout.fileno(), deadline)
                        if process.wait(timeout=max(0.1, deadline - monotonic())):
                            raise WorkerFailure("WORKER_UNAVAILABLE")
                    finally:
                        if process.poll() is None:
                            process.kill()
                            subprocess.run(
                                [*command[:3], "rm", "--force", name],
                                timeout=5,
                                stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                                check=False,
                                env={"PATH": os.defpath},
                            )
            return WorkerReport.model_validate_json(report)
        except subprocess.TimeoutExpired as error:
            raise WorkerFailure("WORKER_TIMEOUT") from error
        except OSError as error:
            raise WorkerFailure("WORKER_UNAVAILABLE") from error
        except ValidationError as error:
            raise WorkerFailure("WORKER_RESPONSE_INVALID") from error


def _read_worker_output(fd: int, deadline: float) -> bytes:
    data = bytearray()
    with selectors.DefaultSelector() as selector:
        selector.register(fd, selectors.EVENT_READ)
        while True:
            remaining = deadline - monotonic()
            if remaining <= 0 or not selector.select(remaining):
                raise WorkerFailure("WORKER_TIMEOUT")
            block = os.read(fd, 65_536)
            if not block:
                return bytes(data)
            data.extend(block)
            if len(data) > MAX_RESULT_BYTES:
                raise WorkerFailure("WORKER_RESPONSE_LIMIT")


def main() -> int:
    """Read the claimed file from stdin and publish a single JSON result."""
    synthetic = sys.argv[1:] == ["--synthetic-fixtures"]
    if sys.argv[1:] and not synthetic:
        return 2
    with TemporaryDirectory() as directory:
        captured = sys.stdin.buffer.read(MAX_DOCUMENT_BYTES + 1)
        if len(captured) > MAX_DOCUMENT_BYTES:
            return 2
        path = Path(directory) / "input.bin"
        path.write_bytes(captured)
        result = process_file(
            path,
            lambda source: scan_with_clamav(
                source,
                Path(os.environ.get("ERECHNUNG_SCANNER_SNAPSHOT", "/opt/scanner")),
                allow_synthetic=synthetic,
            ),
            JavaValidator(Path("/opt/validators"), timeout=30),
            render_visual,
        )
        print(result.model_dump_json(), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
