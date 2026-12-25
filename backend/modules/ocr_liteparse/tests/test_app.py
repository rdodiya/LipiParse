"""Route tests of the ocr module, with a fake engine (no OCR needed), plus the contract suite against the real app."""
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from contracts.stubs import serve_in_thread
from contracts.tests.conftest import tiny_pdf as _tiny_pdf
from modules.ocr_liteparse import service
from modules.ocr_liteparse.app import create_app

BACKEND = Path(__file__).resolve().parents[3]
TINY_PDF = _tiny_pdf.__wrapped__()


class FakeEngine:
    def __init__(self, pages=1):
        self.pages, self.calls = pages, []

    def page_count(self, data: bytes) -> int:
        return self.pages

    def extract(self, data: bytes, langs: list[str]) -> list[dict]:
        self.calls.append(langs)
        return [{"page": 1, "width": 200, "height": 200, "blocks": [{"text": "Hello", "bbox": [20, 88, 60, 100], "confidence": 0.9}]}]


def client(engine=None) -> TestClient:
    return TestClient(create_app(engine or FakeEngine()))


def test_extract_with_fake_engine_and_language_hint():
    engine = FakeEngine()
    response = client(engine).post("/extract?lang=gu", content=TINY_PDF)
    assert response.status_code == 200
    assert response.json()["pages"][0]["blocks"][0]["text"] == "Hello"
    assert engine.calls == [["en", "gu"]], "English is always read too, as the primary language (dates and amounts)"


def test_no_language_hint_reads_all_supported_languages():
    engine = FakeEngine()
    client(engine).post("/extract", content=TINY_PDF)
    assert engine.calls == [list(service.LANGUAGES)]


def test_unknown_language_is_invalid_request():
    body = client().post("/extract?lang=fr", content=TINY_PDF).json()
    assert body["code"] == "invalid_request" and body["retryable"] is False


def test_empty_body_is_empty_file():
    response = client().post("/extract", content=b"")
    assert response.status_code == 400 and response.json()["code"] == "empty_file"


def test_corrupt_pdf_returns_corrupt_file():
    """Review focus 3: specific code, 4xx, never a 500. Both a non-document and a broken PDF, against the real engine."""
    real = client(service.LiteParseEngine())
    for body in (b"this is not a document", b"%PDF-1.4\nthis is not really a pdf"):
        response = real.post("/extract", content=body)
        assert response.status_code == 400, response.text
        assert response.json() == {"code": "corrupt_file", "message": response.json()["message"], "retryable": False}
        assert "really" not in response.json()["message"], "no document content in error messages"


@pytest.mark.parametrize("body", [b"PK\x03\x04docx-or-zip", b"GIF89a....", b"BM......"])
def test_known_but_unsupported_format_is_unsupported_type(body):
    response = client().post("/extract", content=body)
    assert response.status_code == 415
    assert response.json()["code"] == "unsupported_type" and response.json()["retryable"] is False


def test_too_many_pages_is_page_limit_before_extraction():
    engine = FakeEngine(pages=service.MAX_PAGES + 1)
    response = client(engine).post("/extract", content=TINY_PDF)
    assert response.status_code == 422
    assert response.json()["code"] == "page_limit" and response.json()["retryable"] is False
    assert engine.calls == [], "an over-limit file must not be extracted"


def test_file_over_size_ceiling_is_file_too_large(monkeypatch):
    monkeypatch.setattr(service, "MAX_BYTES", 100)
    response = client().post("/extract", content=TINY_PDF)
    assert response.status_code == 413
    assert response.json()["code"] == "file_too_large" and response.json()["retryable"] is False


def test_real_engine_reads_text_layer_with_top_left_boxes():
    pages = service.LiteParseEngine().extract(TINY_PDF, ["en"])
    assert [p["page"] for p in pages] == [1]
    assert (pages[0]["width"], pages[0]["height"]) == (200, 200)
    (block,) = pages[0]["blocks"]
    assert block["text"] == "Hello"
    x0, y0, x1, y1 = block["bbox"]
    assert x0 == pytest.approx(20) and 80 < y0 < y1 < 110 and x1 > x0


def item(text: str, words: list[tuple[str, float, float]], height: float = 19.4):
    """A LiteParse text item as the engine returns it: one run of text, with word boxes (text, x0, x1)."""
    w = [SimpleNamespace(text=t, x=x0, width=x1 - x0) for t, x0, x1 in words]
    return SimpleNamespace(text=text, x=w[0].x, y=447.2, width=words[-1][2] - w[0].x, height=height, confidence=None, words=w)


def test_a_text_item_spanning_two_columns_is_split_at_the_wide_gap_with_verbatim_text():
    """PDFium joins 'Amount (Rs.)' and 'Balance (Rs.)' of two header cells into one run (10.7 pt gap, 3.5 pt spaces)."""
    run = item("Amount (Rs.) Balance (Rs.)", [("Amount", 393.3, 442.3), ("(Rs.)", 445.8, 474.2), ("Balance", 484.9, 532.4), ("(Rs.)", 535.9, 564.2)])
    out = service.blocks(run)
    assert [b["text"] for b in out] == ["Amount (Rs.)", "Balance (Rs.)"]
    assert out[0]["bbox"] == pytest.approx([393.3, 447.2, 474.2, 466.6])
    assert out[1]["bbox"] == pytest.approx([484.9, 447.2, 564.2, 466.6])


def test_ordinary_word_spaces_keep_one_block_and_its_exact_text():
    run = item("MH  IN - BNAK", [("MH", 10, 30), ("IN", 34, 44), ("-", 47, 50), ("BNAK", 53, 80)], height=12)
    assert [b["text"] for b in service.blocks(run)] == ["MH  IN - BNAK"]
    no_words = SimpleNamespace(text="Hello", x=20, y=88, width=40, height=12, confidence=0.5, words=None)
    assert service.blocks(no_words) == [{"text": "Hello", "bbox": [20, 88, 60, 100], "confidence": 0.5}]


def coded(text, codes, y=447.2):
    """A text run as the metadata pass returns it: its font codes beside LiteParse's text."""
    return SimpleNamespace(text=text, y=y, char_codes=[ord(c) for c in codes] + [0])


def test_a_word_liteparse_rewrote_as_a_ligature_is_found_from_the_font_codes():
    """LiteParse reads the '9' of 'paytmqr9ym' as a broken 'ti' ligature; the PDF really says 9."""
    assert service.misreads(coded("Kri paytmqrtiym/Pay", "Kri paytmqr9ym/Pay")) == {(447, "paytmqrtiym/Pay"): "paytmqr9ym/Pay"}


def test_font_codes_that_do_not_spell_the_text_change_nothing():
    """Glyph-number codes belong to fonts that need the repair; LiteParse also truncates codes on merged runs."""
    for text, codes in [("action", "\x05\x06\x07"), ("action", "aXion"), ("Balance", "Balance"), ("SHIVAM GOND", "SHIVAM")]:
        assert service.misreads(coded(text, codes)) == {}


def test_the_engine_restores_misread_words_without_taking_runs_from_the_metadata_pass():
    """The metadata pass cuts lines into different runs, so only its word corrections are used."""
    run = item("qrtiym 20.00", [("qrtiym", 10, 50), ("20.00", 100, 130)], height=10)

    class Engine(service.LiteParseEngine):
        def _parse(self, data, **options):
            runs = [coded("qrtiym", "qr9ym")] if options.get("extract_text_metadata") else [run]
            return SimpleNamespace(pages=[SimpleNamespace(width=595, height=842, text_items=runs)])

    assert [b["text"] for b in Engine().extract(TINY_PDF, ["en"])[0]["blocks"]] == ["qr9ym", "20.00"]


def test_real_engine_counts_pages():
    assert service.LiteParseEngine().page_count(TINY_PDF) == 1


def test_contract_suite_passes_against_the_real_module():
    with serve_in_thread(create_app()) as url:
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "contracts/tests", "--base-url", url, "--kind", "ocr", "-q", "-p", "no:cacheprovider"],
            cwd=BACKEND, capture_output=True, text=True, timeout=180,
        )
    assert result.returncode == 0, result.stdout[-2000:]


def test_manifest():
    body = client().get("/manifest").json()
    assert body["name"] == "ocr_liteparse" and body["kind"] == "ocr" and set(body["capabilities"]) == {"en", "hi", "gu"}
