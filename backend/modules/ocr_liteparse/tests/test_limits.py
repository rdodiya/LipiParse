"""Resource limits of the module (audit findings 4 to 7): pixels before rendering, pictures before they are decoded, text
items and characters before the heavier passes. Each limit is a setting of the module's environment; the tests lower the
constants instead of building hostile files, and the real library reads real (small) synthetic files."""
import io
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from modules.ocr_liteparse import service
from modules.ocr_liteparse.app import create_app
from modules.ocr_liteparse.tests.test_app import TINY_PDF, pdf_with_image

BACKEND = Path(__file__).resolve().parents[3]


def png(w: int, h: int, mode: str = "RGB") -> bytes:
    out = io.BytesIO()
    Image.new(mode, (w, h), "white").save(out, "PNG")
    return out.getvalue()


def blank_pdf(w: float, h: float) -> bytes:
    from pypdf import PdfWriter
    writer, out = PdfWriter(), io.BytesIO()
    writer.add_blank_page(w, h)
    writer.write(out)
    return out.getvalue()


def text_pdf(items: int, word: str = "x") -> bytes:
    """One page that draws `items` separate text runs, five to a line (at most 390)."""
    content = "".join(f"BT /F1 6 Tf {10 + 110 * (i % 5)} {800 - 10 * (i // 5)} Td ({word}{i}) Tj ET\n" for i in range(items)).encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(content) + content + b"endstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)


def post(data: bytes):
    return TestClient(create_app(service.LiteParseEngine())).post("/extract", content=data)


def refused(response, code: str):
    assert response.status_code == 422, response.text
    body = response.json()
    assert body["code"] == code and body["retryable"] is False
    assert not any(word in body["message"].lower() for word in ("ocr", "tesseract", "liteparse", "pdfium", "pillow", "pypdf"))
    return body["message"]


# ---- pixels (4) ------------------------------------------------------------------------------------------------

def test_an_image_over_the_pixel_limit_is_refused_from_its_header(monkeypatch):
    monkeypatch.setattr(service, "MAX_PAGE_PIXELS", 10_000)
    assert "megapixel" in refused(post(png(200, 200)), "page_too_large")
    assert post(png(50, 50)).status_code == 200


def test_a_large_scan_stored_as_a_small_file_is_not_decoded_at_all(monkeypatch):
    """A 20,000 x 20,000 white PNG is about 90 KB: it must be refused without the library ever decoding it."""
    monkeypatch.setattr(service.LiteParseEngine, "_parse", lambda *a, **k: pytest.fail("decoded"))
    refused(post(png(20_000, 20_000, "1")), "page_too_large")


def test_a_pdf_with_an_enormous_page_is_refused_and_a_big_one_is_read_at_a_lower_resolution(monkeypatch):
    refused(post(blank_pdf(14_400, 14_400)), "page_too_large")
    engine = service.LiteParseEngine()
    assert engine._dpi(blank_pdf(595, 842)) == service.TESSERACT_DPI  # an ordinary page keeps its resolution
    monkeypatch.setattr(service, "MAX_PAGE_PIXELS", 1_000_000)  # an A4 page at 150 dpi is 2.2 million pixels
    assert 95 < engine._dpi(blank_pdf(595, 842)) < 105


def test_ordinary_files_are_inside_the_default_limits():
    for data in (TINY_PDF, png(4000, 3000), png(5000, 3300)):  # a 12 and a 16.5 megapixel photo
        assert post(data).status_code == 200


# ---- text (6, 7) -----------------------------------------------------------------------------------------------

def test_too_many_text_items_are_refused_before_the_heavy_passes(monkeypatch):
    monkeypatch.setattr(service, "MAX_TEXT_ITEMS", 50)
    calls = []
    real = service.LiteParseEngine._parse
    monkeypatch.setattr(service.LiteParseEngine, "_parse", lambda self, data, **o: calls.append(o) or real(self, data, **o))
    assert "text" in refused(post(text_pdf(200)), "too_much_text")
    assert not any(o.get("emit_word_boxes") or o.get("extract_images") for o in calls), "refused before the word-box and picture passes"
    assert post(text_pdf(10)).status_code == 200


def test_too_many_characters_are_refused(monkeypatch):
    monkeypatch.setattr(service, "MAX_TEXT_CHARS", 300)
    refused(post(text_pdf(40, word="a" * 20)), "too_much_text")


def test_an_ordinary_statement_page_is_inside_the_text_limits():
    assert service.MAX_TEXT_ITEMS >= 20_000 and service.MAX_TEXT_CHARS >= 500_000
    assert post(text_pdf(400)).status_code == 200


# ---- embedded pictures (5) -------------------------------------------------------------------------------------

def test_embedded_pictures_are_counted_from_their_headers():
    assert service.embedded_pixels(pdf_with_image(3)) == 3 * 2 * 2  # a 2x2 picture on each of 3 pages
    assert service.embedded_pixels(TINY_PDF) == 0
    assert service.embedded_pixels(b"%PDF-1.4 not a pdf") is None


def test_pictures_are_not_extracted_when_they_are_over_the_pixel_budget(monkeypatch):
    seen = []
    real = service.LiteParseEngine._parse
    monkeypatch.setattr(service.LiteParseEngine, "_parse", lambda self, data, **o: seen.append(dict(o)) or real(self, data, **o))
    pdf = pdf_with_image(2)
    assert len(post(pdf).json()["images"]) == 1
    seen.clear()
    monkeypatch.setattr(service, "MAX_IMAGE_PIXELS", 3)
    body = post(pdf).json()
    assert "images" not in body and body["pages"][0]["blocks"], "the text is still read"
    assert not any(o.get("extract_images") for o in seen)


# ---- settings --------------------------------------------------------------------------------------------------

def test_limits_are_settings_of_the_environment():
    env = {**os.environ, "OCR_MAX_FILE_MB": "30", "OCR_MAX_PAGE_PIXELS": "1000", "OCR_MAX_IMAGE_PIXELS": "2000",
           "OCR_MAX_TEXT_ITEMS": "3000", "OCR_MAX_TEXT_CHARS": "4000"}
    code = "from modules.ocr_liteparse import service as s; print(s.MAX_BYTES, s.MAX_PAGE_PIXELS, s.MAX_IMAGE_PIXELS, s.MAX_TEXT_ITEMS, s.MAX_TEXT_CHARS)"
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert out.stdout.split() == [str(30 * 1024 * 1024), "1000", "2000", "3000", "4000"], out.stderr
