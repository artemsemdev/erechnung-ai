import json
from hashlib import sha256
from pathlib import Path

from pypdf import PdfReader

CORPUS = Path(__file__).resolve().parents[1] / "samples/m2"


def test_corpus_hashes_splits_and_evidence() -> None:
    manifest = json.loads((CORPUS / "manifest.json").read_text())
    assert manifest["schema_version"] == 1 and manifest["origin"] == "synthetic"
    cases = manifest["cases"]
    assert len(cases) >= 10
    assert len({case["id"] for case in cases}) == len(cases)
    assert len({case["sha256"] for case in cases}) == len(cases)
    split = {
        value: [case for case in cases if case["split"] == value]
        for value in ("development", "held-out")
    }
    assert {case["split"] for case in cases} == set(split)
    for field in ("template_family", "vendor_family"):
        assert {case[field] for case in split["development"]}.isdisjoint(
            case[field] for case in split["held-out"]
        )
    for cohort in split.values():
        assert {case["lane"] for case in cohort} == {"text_pdf", "scan"}
        assert any(case["pages"] > 1 for case in cohort)
        assert any(case["expected_disposition"] == "needs_review" for case in cohort)

    variants = {variant for case in cases for variant in case["degradations"]}
    assert {
        "rotation",
        "low_contrast",
        "handwritten_annotation",
        "missing_field",
    } <= variants
    for case in cases:
        path = CORPUS / case["file"]
        assert sha256(path.read_bytes()).hexdigest() == case["sha256"]
        reader = PdfReader(path)
        assert len(reader.pages) == case["pages"]
        text = [page.extract_text() for page in reader.pages]
        if case["lane"] == "scan":
            assert not any(page.strip() for page in text)
            assert all(page.images for page in reader.pages)
        for key, value in case["fields"].items():
            assert value["field"] == key
            if value["value"] is None:
                assert value["page"] is None and value["printed"] is None
                continue
            assert 1 <= value["page"] <= case["pages"]
            if case["lane"] == "text_pdf":
                assert value["printed"] in text[value["page"] - 1]
