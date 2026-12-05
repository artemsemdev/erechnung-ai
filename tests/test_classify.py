from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    ContentStream,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
)

from erechnung_ai import classify as classifier
from erechnung_ai.classify import EN16931_PROFILE, XRECHNUNG_PROFILE, classify
from erechnung_ai.models import DocumentFormat, Severity

SAMPLES = Path(__file__).resolve().parents[1] / "samples" / "kosit"
CII_XML = f"""<rsm:CrossIndustryInvoice
  xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
  xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100">
  <rsm:ExchangedDocumentContext>
    <ram:GuidelineSpecifiedDocumentContextParameter>
      <ram:ID>{EN16931_PROFILE}</ram:ID>
    </ram:GuidelineSpecifiedDocumentContextParameter>
  </rsm:ExchangedDocumentContext>
</rsm:CrossIndustryInvoice>""".encode()


def pdf_bytes(
    attachments: tuple[tuple[str, bytes], ...] = (),
    *,
    text_layer: bool = True,
    af_only: bool = False,
) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=100, height=100)
    content = DecodedStreamObject()
    if text_layer:
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
            }
        )
        content.set_data(b"BT /F1 10 Tf 10 10 Td (Test invoice) Tj ET")
    else:
        content.set_data(
            b"q 10 0 0 10 10 10 cm BI /W 1 /H 1 /BPC 8 /CS /G ID \xff EI Q"
        )
    page.replace_contents(ContentStream(content, writer))

    associated = ArrayObject()
    for name, payload in attachments:
        attachment = writer.add_attachment(name, payload)
        reference = attachment.pdf_object.indirect_reference
        assert reference is not None
        associated.append(reference)
    if af_only:
        writer.root_object[NameObject("/AF")] = associated
        del writer.root_object["/Names"]

    with BytesIO() as buffer:
        writer.write(buffer)
        return buffer.getvalue()


@pytest.mark.parametrize(
    ("filename", "format"),
    [
        ("01.01a-INVOICE_ubl.xml", DocumentFormat.XRECHNUNG_UBL),
        ("01.01a-INVOICE_uncefact.xml", DocumentFormat.XRECHNUNG_CII),
    ],
)
def test_classifies_vendor_xml_by_content(
    filename: str, format: DocumentFormat
) -> None:
    payload = (SAMPLES / filename).read_bytes()
    result = classify(payload)
    assert result.format is format
    assert result.profile == XRECHNUNG_PROFILE
    assert result.xml == payload
    assert result.finding is None


def test_xml_with_utf16_bom() -> None:
    payload = CII_XML.replace(EN16931_PROFILE.encode(), XRECHNUNG_PROFILE.encode())
    encoded = payload.decode().encode("utf-16")
    assert classify(encoded).format is DocumentFormat.XRECHNUNG_CII
    assert classify(encoded).xml == encoded


def test_xml_with_leading_whitespace() -> None:
    payload = CII_XML.replace(EN16931_PROFILE.encode(), XRECHNUNG_PROFILE.encode())
    encoded = b"\n" * 512 + payload
    result = classify(encoded)
    assert result.format is DocumentFormat.XRECHNUNG_CII
    assert result.xml == encoded


def test_unknown_standalone_profile_is_not_a_supported_invoice() -> None:
    result = classify(CII_XML)
    assert result.profile == EN16931_PROFILE
    assert result.xml is None
    assert result.finding and result.finding.code == "UNSUPPORTED_PROFILE"


@pytest.mark.parametrize("af_only", [False, True])
def test_picks_authoritative_cii_from_pdf(af_only: bool) -> None:
    payload = pdf_bytes((("factur-x.xml", CII_XML),), af_only=af_only)
    result = classify(payload)
    assert result.format is DocumentFormat.ZUGFERD
    assert result.profile == EN16931_PROFILE
    assert result.xml == CII_XML
    assert result.finding is None


def test_non_invoice_ancillary_xml_does_not_make_hybrid_ambiguous() -> None:
    payload = pdf_bytes(
        (
            ("ancillary.xml", b"<label>Supporting data</label>"),
            ("factur-x.xml", CII_XML),
        )
    )
    result = classify(payload)
    assert result.format is DocumentFormat.ZUGFERD
    assert result.xml == CII_XML


def test_malformed_and_ambiguous_hybrids_do_not_fall_back_to_pdf() -> None:
    malformed = classify(pdf_bytes((("factur-x.xml", b"<Invoice>"),)))
    assert malformed.format is DocumentFormat.ZUGFERD
    assert malformed.finding and malformed.finding.code == "MALFORMED_INVOICE_XML"
    assert malformed.finding.severity is Severity.ERROR

    ambiguous = classify(
        pdf_bytes((("invoice-a.xml", CII_XML), ("invoice-b.xml", CII_XML)))
    )
    assert ambiguous.format is DocumentFormat.ZUGFERD
    assert ambiguous.finding and ambiguous.finding.code == "AMBIGUOUS_INVOICE_XML"
    assert ambiguous.xml is None


def test_classifies_text_pdf_and_scan_without_extraction_model() -> None:
    assert classify(pdf_bytes()).format is DocumentFormat.PLAIN_PDF
    assert classify(pdf_bytes(text_layer=False)).format is DocumentFormat.SCAN


def test_invalid_xml_or_truncated_pdf_are_blocking() -> None:
    xml = classify(b"<Invoice>")
    broken = classify(pdf_bytes()[:50])
    assert xml.finding and xml.finding.code == "MALFORMED_XML"
    assert broken.finding and broken.finding.code == "MALFORMED_PDF"
    assert xml.finding.severity is broken.finding.severity is Severity.ERROR


def test_sizes_and_page_count_are_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    hybrid = pdf_bytes((("factur-x.xml", CII_XML),))
    report = pdf_bytes()

    monkeypatch.setattr(classifier, "MAX_EMBEDDED_XML_BYTES", len(CII_XML) - 1)
    oversized_xml = classify(hybrid)
    assert (
        oversized_xml.finding and oversized_xml.finding.code == "INVOICE_XML_TOO_LARGE"
    )

    monkeypatch.setattr(classifier, "MAX_PDF_PAGES", 0)
    too_many_pages = classify(report)
    assert too_many_pages.finding and too_many_pages.finding.code == "PDF_PAGE_LIMIT"

    monkeypatch.setattr(classifier, "MAX_DOCUMENT_BYTES", len(report) - 1)
    oversized = classify(report)
    assert oversized.finding and oversized.finding.code == "DOCUMENT_TOO_LARGE"
