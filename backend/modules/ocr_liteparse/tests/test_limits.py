"""Resource limits of the module (audit findings 4 to 7): pixels before rendering, pictures before they are decoded, text
items and characters before the heavier passes. Each limit is a setting of the module's environment; the tests lower the
constants instead of building hostile files, and the real library reads real (small) synthetic files."""
import io
import os
import subprocess
import sys
import time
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
    assert service.page_pictures(pdf_with_image(3)) == [(2 * 2, 0)] * 3  # a 2x2 picture on each of 3 pages
    assert service.page_pictures(TINY_PDF) == [(0, 0)]
    assert service.page_pictures(b"%PDF-1.4 not a pdf") is None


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


def pdf(content: bytes, resources: bytes = b"<< >>", *objects: bytes) -> bytes:
    """One A4 page drawing `content`; `objects` are numbered from 5 on."""
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources " + resources + b" >>",
            b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream", *objects]
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)


def inline(w: int, h: int, cs: bytes = b"/RGB", before: bytes = b"") -> bytes:
    """An inline picture that declares w x h pixels; its data is a few bytes (nothing here ever decodes it)."""
    return b"q 595 0 0 842 0 0 cm BI " + before + b"/W %d /H %d /CS %s /BPC 8 /F /Fl ID xx EI Q" % (w, h, cs)


def picture(w: int, h: int, extra: bytes = b"") -> bytes:
    return b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceGray /BitsPerComponent 8%s /Length 1 >>\nstream\nx\nendstream" % (w, h, extra)


A4_500DPI = (4134, 5846)


def test_inline_pictures_are_counted_from_their_dictionaries():
    w, h = A4_500DPI
    assert service.page_pictures(pdf(inline(w, h))) == [(w * h, w * h * 3)]
    assert service.page_pictures(pdf(inline(100, 10, b"/G") + b" " + inline(10, 10, b"/CMYK"))) == [(1100, 1000 + 400)]
    # the library's own reading: a string before the size, and a key given twice (the larger counts)
    assert service.page_pictures(pdf(inline(10, 10, b"/G", before=b"/X ( ID (x) ) /W 9000 ")))[0][1] == 9000 * 10
    assert service.page_pictures(pdf(b"Q]BI /W 100 /H 10 /CS /G ID xx EI"))[0][1] == 1000  # an operator right after a delimiter


def test_a_page_whose_whole_decoded_pictures_pass_the_budget_is_refused_before_the_library_opens_it(monkeypatch):
    """An inline picture is decoded as soon as the page is opened (even to count the pages), a soft mask when it is drawn:
    a 12,000 x 12,000 inline picture is a 140 KB file that needs about 350 MB to open."""
    monkeypatch.setattr(service.LiteParseEngine, "_parse", lambda *a, **k: pytest.fail("opened"))
    assert "picture" in refused(post(pdf(inline(12_000, 12_000, b"/G"))), "page_too_large")
    mask = pdf(b"q 595 0 0 842 0 0 cm /Im0 Do Q", b"<< /XObject << /Im0 5 0 R >> >>", picture(100, 100, b" /SMask 6 0 R"), picture(20_000, 20_000))
    refused(post(mask), "page_too_large")
    body = inline(4000, 4000)
    form = pdf(b"/Fm0 Do /Fm0 Do", b"<< /XObject << /Fm0 5 0 R >> >>",  # a form opened twice holds its inline picture twice
               b"<< /Type /XObject /Subtype /Form /BBox [0 0 595 842] /Length %d >>\nstream\n" % len(body) + body + b"\nendstream")
    assert service.page_pictures(form)[0][1] == 2 * 4000 * 4000 * 3
    refused(post(form), "page_too_large")


def test_ordinary_scans_are_inside_the_picture_budget():
    w, h = A4_500DPI  # a 500 dpi A4 page in RGB, inline or as a picture with a soft mask of the same size
    assert service.check_pdf_pictures(pdf(inline(w, h))) is not None
    assert service.check_pdf_pictures(pdf(b"/Im0 Do", b"<< /XObject << /Im0 5 0 R >> >>", picture(w, h, b" /SMask 6 0 R"), picture(w, h)))
    plain = service.page_pictures(pdf(b"/Im0 Do", b"<< /XObject << /Im0 5 0 R >> >>", picture(30_000, 30_000)))
    assert plain == [(900_000_000, 0)], "a picture without a mask is decoded line by line and costs nothing whole"


def form(content: bytes = b"", resources: bytes = b"") -> bytes:
    res = b" /Resources " + resources if resources else b""
    return b"<< /Type /XObject /Subtype /Form /BBox [0 0 595 842]%s /Length %d >>\nstream\n" % (res, len(content)) + content + b"\nendstream"


def test_deep_form_nesting_of_a_small_page_is_not_too_large():
    """Depth alone is not size: a chain of 60 forms (each draws the next, sharing the page's resources) is counted, not
    refused. Only what lies within the first 40 levels is counted."""
    n = 60
    names = b" ".join(b"/Fm%d %d 0 R" % (i, 5 + i) for i in range(n))
    objs = [form(b"/Fm%d Do" % (i + 1) if i < n - 1 else inline(4000, 4000)) for i in range(n)]
    page = pdf(b"/Fm0 Do", b"<< /XObject << " + names + b" >> >>", *objs)
    assert service.check_pdf_pictures(page) == [(0, 0)]  # the picture at level 60 is past the cap: not followed, not counted
    objs[10] = form(b"/Fm11 Do " + inline(100, 100))
    assert service.check_pdf_pictures(pdf(b"/Fm0 Do", b"<< /XObject << " + names + b" >> >>", *objs)) == [(10_000, 30_000)]


def test_type3_glyphs_sharing_the_page_resources_are_counted_once_each():
    """Every glyph of a Type 3 font reads the page's resources, the font among them: 40 glyphs are 40 pictures, not 2**40."""
    n = 40
    procs = b" ".join(b"/g%d %d 0 R" % (i, 6 + i) for i in range(n))
    font = b"<< /Type /Font /Subtype /Type3 /FontBBox [0 0 1 1] /FontMatrix [1 0 0 1 0 0] /CharProcs << " + procs + b" >> >>"
    page = pdf(b"BT /F1 9 Tf (a) Tj ET", b"<< /Font << /F1 5 0 R >> >>", font, *[form(inline(10, 10)) for _ in range(n)])
    assert service.check_pdf_pictures(page) == [(100 * n, 300 * n)]


def test_hostile_form_graphs_are_refused_fast_not_walked_forever():
    """A form that draws itself stops at once; 40 forms that each draw the next twice (2**40 drawings if followed) are walked
    once each and their inline picture, counted per drawing, passes the budget."""
    me = pdf(b"/Fm0 Do", b"<< /XObject << /Fm0 5 0 R >> >>", form(b"/Fm0 Do", b"<< /XObject << /Fm0 5 0 R >> >>"))
    assert service.check_pdf_pictures(me) == [(0, 0)]
    n = 40
    objs = [form(b"/A Do /B Do", b"<< /XObject << /A %d 0 R /B %d 0 R >> >>" % (6 + i, 6 + i)) for i in range(n - 1)]
    bomb = pdf(b"/A Do", b"<< /XObject << /A 5 0 R >> >>", *objs, form(inline(1000, 1000)))
    start = time.monotonic()
    refused(post(bomb), "page_too_large")
    assert time.monotonic() - start < 5


def test_more_blocks_than_the_text_limit_are_refused(monkeypatch):
    """OCRed words and runs split at column gaps are counted after extraction too, so the response stays bounded."""
    from modules.ocr_liteparse.tests.test_app import FakeEngine
    monkeypatch.setattr(service, "MAX_TEXT_ITEMS", 0)
    with pytest.raises(service.ExtractError) as e:
        service.extract(TINY_PDF, None, FakeEngine())
    assert e.value.code == "too_much_text"


# ---- settings --------------------------------------------------------------------------------------------------

def test_limits_are_settings_of_the_environment():
    env = {**os.environ, "OCR_MAX_FILE_MB": "30", "OCR_MAX_PAGE_PIXELS": "1000", "OCR_MAX_IMAGE_PIXELS": "2000",
           "OCR_MAX_TEXT_ITEMS": "3000", "OCR_MAX_TEXT_CHARS": "4000", "OCR_MAX_PAGE_PICTURE_MB": "5"}
    code = ("from modules.ocr_liteparse import service as s; "
            "print(s.MAX_BYTES, s.MAX_PAGE_PIXELS, s.MAX_IMAGE_PIXELS, s.MAX_TEXT_ITEMS, s.MAX_TEXT_CHARS, s.MAX_PAGE_PICTURE_BYTES)")
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert out.stdout.split() == [str(30 * 1024 * 1024), "1000", "2000", "3000", "4000", str(5 * 1024 * 1024)], out.stderr
