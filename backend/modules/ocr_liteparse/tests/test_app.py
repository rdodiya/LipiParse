"""Route tests of the ocr module, with a fake engine (no OCR needed), plus the contract suite against the real app."""
import base64
import io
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
    def __init__(self, pages=1, images=None):
        self.pages, self.images, self.calls = pages, images, []

    def page_count(self, data: bytes) -> int:
        return self.pages

    def extract(self, data: bytes, langs: list[str]) -> dict:
        self.calls.append(langs)
        out = {"pages": [{"page": 1, "width": 200, "height": 200, "blocks": [{"text": "Hello", "bbox": [20, 88, 60, 100], "confidence": 0.9}]}]}
        if self.images is not None:
            out["images"] = self.images
        return out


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


@pytest.mark.parametrize("body", [b"GIF89a....", b"BM......", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"])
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
    pages = service.LiteParseEngine().extract(TINY_PDF, ["en"])["pages"]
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
            return SimpleNamespace(pages=[SimpleNamespace(width=595, height=842, text_items=runs)], images=[])

    assert [b["text"] for b in Engine().extract(TINY_PDF, ["en"])["pages"][0]["blocks"]] == ["qr9ym", "20.00"]


def test_a_latin_page_with_a_few_stray_indic_characters_is_read_again_in_english_only():
    """Tesseract with eng+hin+guj reads some R's of 'R5 642.73' as the Gujarati digit 2; Gujarati and mixed pages stay."""
    def ocr(text):
        return SimpleNamespace(text=text, x=10, y=10, width=100, height=10, confidence=0.6, words=None)

    first = {1: "-\u0ae860.00 R5 642.73 TRANSACTION CHARGE", 2: "\u0aaa\u0a97\u0abe\u0ab0 \u0a9c\u0aae\u0abe NEFT 2000.00", 3: "Hello"}

    class Engine(service.LiteParseEngine):
        calls = []

        def _parse(self, data, **options):
            self.calls.append((options.get("ocr_language"), options.get("target_pages")))
            if options.get("extract_text_metadata"):
                items = [[], [], []]
            elif options.get("ocr_language") == "eng":
                items = [[ocr("-R60.00 R5 642.73 TRANSACTION CHARGE")]]
            else:
                items = [[ocr(t)] for t in first.values()]
            return SimpleNamespace(pages=[SimpleNamespace(width=595, height=842, text_items=i) for i in items], images=[])

    engine = Engine()
    pages = engine.extract(TINY_PDF, ["en", "hi", "gu"])["pages"]
    assert [p["blocks"][0]["text"] for p in pages] == ["-R60.00 R5 642.73 TRANSACTION CHARGE", first[2], "Hello"]
    assert ("eng", "1") in engine.calls and len([c for c in engine.calls if c[0] == "eng"]) == 1


def test_real_engine_reads_a_small_latin_screenshot_without_indic_characters():
    """A screenshot's text is about 9 px tall: read at its own size, eng+hin+guj gave the Gujarati digit 2 for R."""
    pytest.importorskip("PIL")  # not a dependency of this module: the backend venv has it for export_xlsx
    from PIL import Image, ImageDraw, ImageFont

    rows = ["-R200.00 R7 822.73", "-R120.00 R7 702.73", "-R2 000.00 R5 702.73", "-R60.00 R5 642.73", "-R150.00 R5 492.73",
            "-R15.00 R5 477.73", "R0.00 R5 477.73", "-R20.00 R5 457.73", "-R1 000.00 R4 457.73", "Current Balance R13.40"]
    img = Image.new("L", (168, 205), 255)
    draw, font = ImageDraw.Draw(img), ImageFont.load_default(12)
    for i, row in enumerate(rows):
        draw.text((5, 5 + i * 19.2), row, font=font, fill=0)
    png = io.BytesIO()
    img.save(png, "PNG", dpi=(144, 144))
    text = " ".join(b["text"] for p in service.LiteParseEngine().extract(png.getvalue(), list(service.LANGUAGES))["pages"] for b in p["blocks"])
    assert not [c for c in text if "\u0900" <= c <= "\u0aff"], text
    assert sum(r.split()[0] in text.split() for r in rows) >= 7, text


PAGE = {"page": 1, "width": 600, "height": 800, "blocks": []}


def raw(page=1, bbox=(40, 20, 140, 60), data=b"logo", dup=None):
    return {"page": page, "bbox": list(bbox), "format": "png", "bytes": data, "duplicate_of": dup}


def test_full_page_picture_is_left_out():
    assert service.pick_images([raw(bbox=(0, 0, 600, 800))], [PAGE]) == ([], 0)


def test_identical_pictures_are_returned_once():
    imgs, _ = service.pick_images([raw(), raw(page=2), raw(page=3, dup="p1_1")], [PAGE, {**PAGE, "page": 2}, {**PAGE, "page": 3}])
    assert len(imgs) == 1 and imgs[0]["page"] == 1 and base64.b64decode(imgs[0]["data"]) == b"logo"


def test_pictures_come_in_reading_order():
    low, high, right = raw(bbox=(40, 400, 140, 440), data=b"a"), raw(bbox=(40, 20, 140, 60), data=b"b"), raw(bbox=(300, 20, 400, 60), data=b"c")
    imgs, _ = service.pick_images([low, right, high], [PAGE])
    assert [base64.b64decode(i["data"]) for i in imgs] == [b"b", b"c", b"a"]


def test_caps_skip_with_a_count():
    imgs, skipped = service.pick_images([raw(data=bytes([i])) for i in range(25)], [PAGE])
    assert (len(imgs), skipped) == (20, 5)
    imgs, skipped = service.pick_images([raw(data=bytes([i]) * 3_000_000) for i in range(3)], [PAGE])
    assert (len(imgs), skipped) == (1, 2)


def test_route_returns_images_and_omits_empty_fields():
    image = {"page": 1, "bbox": [40, 20, 140, 60], "format": "png", "bytes": b"logo", "duplicate_of": None}
    body = client(FakeEngine(images=[image])).post("/extract", content=TINY_PDF).json()
    assert body["images"] == [{"page": 1, "bbox": [40, 20, 140, 60], "format": "png", "data": base64.b64encode(b"logo").decode()}]
    assert "images_skipped" not in body
    for engine in (FakeEngine(), FakeEngine(images=[])):
        body = client(engine).post("/extract", content=TINY_PDF).json()
        assert "images" not in body and "images_skipped" not in body
    many = [{**image, "bytes": bytes([i])} for i in range(25)]
    body = client(FakeEngine(images=many)).post("/extract", content=TINY_PDF).json()
    assert (len(body["images"]), body["images_skipped"]) == (20, 5)


def test_a_picture_failure_never_fails_the_text():
    class Broken(FakeEngine):
        def extract(self, data, langs):
            return {**super().extract(data, langs), "images": [{"page": 1}]}  # malformed raw picture

    body = client(Broken()).post("/extract", content=TINY_PDF).json()
    assert body["pages"][0]["blocks"][0]["text"] == "Hello" and "images" not in body


def pdf_with_image(pages: int, full_page: bool = False) -> bytes:
    """A PDF whose every page draws one shared 2x2 RGB image XObject, 60x30 pt (LiteParse ignores pictures smaller than about 25 pt; or the whole 200x200 page)."""
    w, h = (200, 200) if full_page else (60, 30)
    kids = " ".join(f"{6 + 2 * i} 0 R" for i in range(pages))
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [%s] /Count %d >>" % (kids.encode(), pages),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceRGB /BitsPerComponent 8 /Length 12 >>\nstream\n"
        + bytes([255, 0, 0, 0, 255, 0, 0, 0, 255, 200, 200, 0]) + b"\nendstream",
        b"<< >>",  # 5: spare so page objects start at 6
    ]
    content = b"BT /F1 12 Tf 20 150 Td (Hello) Tj ET q %d 0 0 %d 20 20 cm /Im1 Do Q" % (w, h)
    for i in range(pages):
        objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Contents %d 0 R /Resources << /Font << /F1 3 0 R >> /XObject << /Im1 4 0 R >> >> >>" % (7 + 2 * i))
        objs.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream")
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return out


def test_real_engine_returns_an_embedded_picture_once():
    body = client(service.LiteParseEngine()).post("/extract", content=pdf_with_image(2)).json()
    assert len(body["images"]) == 1 and body["images"][0]["page"] == 1
    x0, y0, x1, y1 = body["images"][0]["bbox"]
    assert (x1 - x0, y1 - y0) == (pytest.approx(60), pytest.approx(30)) and 130 < y0 < 180
    assert base64.b64decode(body["images"][0]["data"]) and "images_skipped" not in body


def test_real_engine_leaves_out_a_full_page_picture():
    body = client(service.LiteParseEngine()).post("/extract", content=pdf_with_image(1, full_page=True)).json()
    assert "images" not in body


def test_real_engine_blocks_are_unchanged_by_picture_extraction():
    class NoImages(service.LiteParseEngine):
        def _parse(self, data, **options):
            options.pop("extract_images", None)
            return super()._parse(data, **options)

    pdf = pdf_with_image(2)
    assert service.LiteParseEngine().extract(pdf, ["en"])["pages"] == NoImages().extract(pdf, ["en"])["pages"]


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
