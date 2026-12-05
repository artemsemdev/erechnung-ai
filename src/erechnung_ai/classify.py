"""Classify a bounded local document and locate its authoritative invoice XML."""

from collections.abc import Iterator
from dataclasses import dataclass
from io import BytesIO
from pathlib import PurePosixPath
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring
from pypdf import PdfReader, apply_configuration
from pypdf.errors import LimitReachedError, PdfReadError, PyPdfError
from pypdf.generic import (
    ArrayObject,
    DictionaryObject,
    EmbeddedFile,
    IndirectObject,
    NullObject,
    StreamObject,
)

from .models import DocumentFormat, Finding, Severity

MAX_DOCUMENT_BYTES = 20 * 1024 * 1024
MAX_EMBEDDED_XML_BYTES = 4 * 1024 * 1024
MAX_PDF_PAGES = 100
_MAX_PDF_ATTACHMENTS = 32
_MAX_PDF_STREAM_BYTES = 8 * 1024 * 1024

XRECHNUNG_PROFILE = (
    "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0"
)
EN16931_PROFILE = "urn:cen.eu:en16931:2017"

_UBL_INVOICE = "{urn:oasis:names:specification:ubl:schema:xsd:Invoice-2}Invoice"
_UBL_CREDIT_NOTE = (
    "{urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2}CreditNote"
)
_UBL_PROFILE_PATH = "{urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2}CustomizationID"
_CII_ROOT = (
    "{urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100}CrossIndustryInvoice"
)
_CII_CONTEXT = "{urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100}ExchangedDocumentContext"
_RAM = "{urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100}"
_CII_PROFILE_PATH = (
    f"{_CII_CONTEXT}/{_RAM}GuidelineSpecifiedDocumentContextParameter/{_RAM}ID"
)

_INVOICE_ATTACHMENT_NAMES = {"factur-x.xml", "zugferd-invoice.xml", "xrechnung.xml"}
_XML_MEDIA_TYPES = {"/application/xml", "/text/xml"}


@dataclass(frozen=True)
class ClassifiedDocument:
    format: DocumentFormat
    profile: str | None = None
    xml: bytes | None = None
    finding: Finding | None = None
    visual_text: tuple[str, ...] = ()


def classify(payload: bytes, *, pilot: bool = False) -> ClassifiedDocument:
    """Identify the intake route from bytes, independently of filename or MIME headers."""
    if len(payload) > MAX_DOCUMENT_BYTES:
        return _problem(
            "DOCUMENT_TOO_LARGE", detail=f"Limit is {MAX_DOCUMENT_BYTES} bytes."
        )
    if payload.startswith(b"%PDF-"):
        return _classify_pdf(payload, pilot=pilot)
    if _looks_like_xml(payload):
        return _classify_xml(payload)
    return _problem("UNSUPPORTED_FORMAT", severity=Severity.REVIEW)


def _problem(
    code: str,
    *,
    format: DocumentFormat = DocumentFormat.UNKNOWN,
    severity: Severity = Severity.ERROR,
    profile: str | None = None,
    detail: str | None = None,
) -> ClassifiedDocument:
    return ClassifiedDocument(
        format=format,
        profile=profile,
        finding=Finding(code=code, severity=severity, detail=detail),
    )


def _looks_like_xml(payload: bytes) -> bool:
    if payload.startswith((b"\xff\xfe", b"\xfe\xff", b"\x00\x00\xfe\xff")):
        return True
    return payload.removeprefix(b"\xef\xbb\xbf").lstrip().startswith((b"<", b"\x00<"))


def _classify_xml(payload: bytes) -> ClassifiedDocument:
    try:
        root = fromstring(
            payload, forbid_dtd=True, forbid_entities=True, forbid_external=True
        )
    except DefusedXmlException:
        return _problem("UNSAFE_XML")
    except (ParseError, LookupError, UnicodeError, ValueError):
        return _problem("MALFORMED_XML")

    if root.tag in (_UBL_INVOICE, _UBL_CREDIT_NOTE):
        format, profile_path = DocumentFormat.XRECHNUNG_UBL, _UBL_PROFILE_PATH
    elif root.tag == _CII_ROOT:
        format, profile_path = DocumentFormat.XRECHNUNG_CII, _CII_PROFILE_PATH
    else:
        return _problem("UNSUPPORTED_XML", severity=Severity.REVIEW)

    identifiers = root.findall(profile_path)
    profile = (identifiers[0].text or "").strip() if len(identifiers) == 1 else ""
    if profile != XRECHNUNG_PROFILE:
        return _problem(
            "UNSUPPORTED_PROFILE",
            format=format,
            severity=Severity.REVIEW,
            profile=profile or None,
        )
    return ClassifiedDocument(format=format, profile=profile, xml=payload)


def _classify_pdf(payload: bytes, *, pilot: bool) -> ClassifiedDocument:
    try:
        with (
            BytesIO(payload) as stream,
            apply_configuration(
                maximum_declared_stream_length=MAX_DOCUMENT_BYTES,
                page_tree_maximum_entries=2000,
                page_tree_maximum_depth=50,
                array_based_stream_maximum_output_length=_MAX_PDF_STREAM_BYTES,
                zlib_maximum_output_length=_MAX_PDF_STREAM_BYTES,
                jbig2_maximum_output_length=_MAX_PDF_STREAM_BYTES,
                lzw_maximum_output_length=_MAX_PDF_STREAM_BYTES,
                run_length_maximum_output_length=_MAX_PDF_STREAM_BYTES,
                jbig2dec_binary=None,
            ),
        ):
            reader = PdfReader(
                stream,
                strict=True,
                xref_stream_maximum_entries=100_000,
                xref_rebuild_maximum_entries=100_000,
            )
            if reader.is_encrypted:
                return _problem("ENCRYPTED_PDF")
            page_count = len(reader.pages)
            if page_count > MAX_PDF_PAGES:
                return _problem(
                    "PDF_PAGE_LIMIT", detail=f"Limit is {MAX_PDF_PAGES} pages."
                )
            if page_count == 0:
                return _problem("MALFORMED_PDF")

            if pilot and _has_active_pdf_content(reader.root_object):
                return _problem("PDF_ACTIVE_CONTENT")

            structured = _invoice_attachment(reader)
            if structured is not None:
                return structured
            if _has_hybrid_metadata(reader):
                return _problem("MISSING_INVOICE_XML", format=DocumentFormat.ZUGFERD)

            if pilot:
                if next(_attachments(reader), None) is not None:
                    return _problem("PDF_UNSUPPORTED_ATTACHMENT")
                if page_count > 8:
                    return _problem("VISUAL_PAGE_LIMIT")
                pages = tuple(page.extract_text() for page in reader.pages)
                if any(len(text) > 24_000 for text in pages):
                    return _problem("VISUAL_TEXT_LIMIT")
                format = (
                    DocumentFormat.PLAIN_PDF
                    if any(text.strip() for text in pages)
                    else DocumentFormat.SCAN
                )
                return ClassifiedDocument(format, visual_text=pages)
            if any(page.extract_text().strip() for page in reader.pages):
                return ClassifiedDocument(DocumentFormat.PLAIN_PDF)
            return ClassifiedDocument(DocumentFormat.SCAN)
    except LimitReachedError:
        return _problem("PDF_RESOURCE_LIMIT")
    except (
        PyPdfError,
        KeyError,
        TypeError,
        ValueError,
        IndexError,
        RecursionError,
        NotImplementedError,
    ):
        return _problem("MALFORMED_PDF")


def _has_active_pdf_content(root: DictionaryObject) -> bool:
    """Inspect reachable dictionaries without decoding stream data."""
    pending = [root]
    references: set[tuple[int, int]] = set()
    visited: set[int] = set()
    forbidden = {"/AA", "/JS", "/JavaScript", "/XFA", "/RichMedia", "/Launch"}
    active_actions = {
        "/JavaScript",
        "/Launch",
        "/SubmitForm",
        "/ImportData",
        "/GoToR",
        "/Rendition",
    }
    while pending:
        item = pending.pop()
        if isinstance(item, IndirectObject):
            key = item.idnum, item.generation
            if key in references:
                continue
            references.add(key)
            item = item.get_object()
        if not isinstance(item, DictionaryObject | ArrayObject) or id(item) in visited:
            continue
        visited.add(id(item))
        if len(visited) + len(pending) > 20_000:
            raise PdfReadError("PDF object traversal exceeded its budget.")
        if isinstance(item, DictionaryObject):
            if (
                forbidden.intersection(item)
                or str(item.get("/S", "")) in active_actions
            ):
                return True
            action = item.get("/OpenAction")
            if action is not None and not isinstance(action.get_object(), ArrayObject):
                return True
            pending.extend(item.values())
        else:
            pending.extend(item)
    return False


def _attachments(reader: PdfReader) -> Iterator[EmbeddedFile]:
    seen: set[int] = set()
    for attachment in reader.attachment_list:
        key = id(attachment.pdf_object)
        if key not in seen:
            seen.add(key)
            yield attachment

    associated = reader.root_object.get("/AF")
    if associated is None:
        return
    associated = associated.get_object()
    if isinstance(associated, NullObject):
        return
    if not isinstance(associated, ArrayObject):
        raise PdfReadError("Invalid associated files array.")
    for reference in associated:
        specification = reference.get_object()
        if not isinstance(specification, DictionaryObject):
            raise PdfReadError("Invalid associated file specification.")
        key = id(specification)
        if key not in seen:
            seen.add(key)
            name = specification.get("/UF", specification.get("/F", ""))
            yield EmbeddedFile(name=str(name), pdf_object=specification)


def _invoice_attachment(reader: PdfReader) -> ClassifiedDocument | None:
    invoice: ClassifiedDocument | None = None
    cumulative_xml_size = 0
    for count, attachment in enumerate(_attachments(reader), start=1):
        if count > _MAX_PDF_ATTACHMENTS:
            return _problem("PDF_ATTACHMENT_LIMIT")
        names = {
            PurePosixPath(str(name).replace("\\", "/")).name.casefold()
            for name in (attachment.name, attachment.alternative_name)
            if name is not None
        }
        known_invoice_name = bool(names & _INVOICE_ATTACHMENT_NAMES)
        named_xml = any(name.endswith(".xml") for name in names)
        if not named_xml and (
            "/EF" not in attachment.pdf_object
            or attachment.subtype not in _XML_MEDIA_TYPES
        ):
            continue

        result, size = _read_invoice_attachment(attachment, known_invoice_name)
        cumulative_xml_size += size
        if cumulative_xml_size > _MAX_PDF_STREAM_BYTES:
            return _problem("PDF_ATTACHMENT_LIMIT", format=DocumentFormat.ZUGFERD)
        if result is None:
            continue
        if invoice is not None:
            return _problem("AMBIGUOUS_INVOICE_XML", format=DocumentFormat.ZUGFERD)
        invoice = result

    return invoice


def _read_invoice_attachment(
    attachment: EmbeddedFile, known_invoice_name: bool
) -> tuple[ClassifiedDocument | None, int]:
    try:
        declared_size = attachment.size
        if declared_size is not None and declared_size > MAX_EMBEDDED_XML_BYTES:
            return _problem("INVOICE_XML_TOO_LARGE", format=DocumentFormat.ZUGFERD), 0
        xml = attachment.content
    except LimitReachedError:
        return _problem("INVOICE_XML_TOO_LARGE", format=DocumentFormat.ZUGFERD), 0
    except (PyPdfError, KeyError, TypeError, ValueError):
        return _problem("MALFORMED_INVOICE_XML", format=DocumentFormat.ZUGFERD), 0

    if len(xml) > MAX_EMBEDDED_XML_BYTES:
        return _problem("INVOICE_XML_TOO_LARGE", format=DocumentFormat.ZUGFERD), len(
            xml
        )

    parsed = _classify_xml(xml)
    if (
        parsed.format is DocumentFormat.XRECHNUNG_CII
        and parsed.profile == EN16931_PROFILE
    ):
        return ClassifiedDocument(DocumentFormat.ZUGFERD, EN16931_PROFILE, xml), len(
            xml
        )
    if parsed.format in (DocumentFormat.XRECHNUNG_CII, DocumentFormat.XRECHNUNG_UBL):
        return (
            _problem(
                "UNSUPPORTED_PROFILE",
                format=DocumentFormat.ZUGFERD,
                severity=Severity.REVIEW,
                profile=parsed.profile,
            ),
            len(xml),
        )
    if known_invoice_name or (
        parsed.finding is not None
        and parsed.finding.code in {"MALFORMED_XML", "UNSAFE_XML"}
    ):
        return _problem("MALFORMED_INVOICE_XML", format=DocumentFormat.ZUGFERD), len(
            xml
        )
    return None, len(xml)


def _has_hybrid_metadata(reader: PdfReader) -> bool:
    metadata = reader.root_object.get("/Metadata")
    if metadata is None:
        return False
    stream = metadata.get_object()
    if isinstance(stream, NullObject):
        return False
    if not isinstance(stream, StreamObject):
        raise PdfReadError("Invalid metadata stream.")
    text = stream.get_data().replace(b"\x00", b"").lower()
    return b"urn:factur-x:pdfa:" in text or b"urn:zugferd:pdfa:" in text
