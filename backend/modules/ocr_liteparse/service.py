"""Pure logic: no FastAPI, no HTTP. File bytes in, contract pages out.

The engine sits behind the small `Engine` protocol (PRD 9: OCRia-nano must be swappable for Tesseract, or anything else).
`LiteParseEngine` wraps LiteParse (Apache-2.0): text layer from PDFium, OCR for scanned pages/images with its bundled
Tesseract by default, or OCRia-nano-1.5 when OCR_BACKEND=ocria-nano and the model package was pulled (licence gate, PRD 9).
"""
import base64
import hashlib
import io
import math
import os
import re
from pathlib import Path
from typing import Protocol

import yaml

from .schemas import Manifest

MANIFEST_PATH = Path(__file__).with_name("manifest.yaml")

# Resource ceilings for a 1 GB VM. Over them the request is refused with a clear, non-retryable error. All of them are
# settings of the module's environment (deploy/modules/ocr_liteparse.conf); the defaults are sized for MemoryMax=320M.
MAX_BYTES = int(os.environ.get("OCR_MAX_FILE_MB", 20)) * 1024 * 1024  # module-side guard; the core enforces limits.maxFileMb first: keep this above it
MAX_PAGES = 50
# Pixels of one page as it is rendered, and of an image file as it is decoded. Measured with LiteParse 2.26.0 on Windows:
# a 24 megapixel PNG peaks near 300 MB, 48 megapixels near 580 MB, so 24 million is the most 320M can hold; a 12 megapixel
# photo peaks near 190 MB. A larger page is read at a lower resolution (down to MIN_DPI), a larger image is refused.
MAX_PAGE_PIXELS = int(os.environ.get("OCR_MAX_PAGE_PIXELS", 24_000_000))
MIN_DPI = 70  # LiteParse itself raises anything lower to this
# Pixels of all the pictures a PDF draws, from their headers: over this the pictures are not extracted (the text still is).
MAX_IMAGE_PIXELS = int(os.environ.get("OCR_MAX_IMAGE_PIXELS", 40_000_000))
# Decoded bytes, on one page, of the pictures the library holds whole: pictures inline in the content (decoded as soon as the
# page is opened, even to count its pages), soft masks and JBIG2 pictures; a picture file without a mask is decoded line by
# line (a 900 megapixel one peaked near 100 MB) and is not counted. Measured with LiteParse 2.26.0 on Windows, per page:
# 80 MB inline RGB peaks near 240 MB, 80 MB inline grey near 220 MB, an 80 MB soft mask near 170 MB, 144 MB inline grey
# near 350 MB. A 500 dpi A4 scan in RGB is 73 MB.
MAX_PAGE_PICTURE_BYTES = int(os.environ.get("OCR_MAX_PAGE_PICTURE_MB", 80)) * 1024 * 1024
# Native text of one document: runs and characters. 20,000 runs is the doc_table module's block limit too.
MAX_TEXT_ITEMS = int(os.environ.get("OCR_MAX_TEXT_ITEMS", 20_000))
MAX_TEXT_CHARS = int(os.environ.get("OCR_MAX_TEXT_CHARS", 1_000_000))
TESSERACT_DPI = 150  # render DPI for OCR; OCRia-nano's own default is 250
OCRIA_DPI = 250
# An image's page is its pixels at its own dpi (150 when it says none), so 150 reads it at its own size: a screenshot's
# text is then about 9 px tall, too small for Tesseract. Images are read at 250 dpi (about 1.7x, best on the context.md
# test images), at most MAX_RENDER_PX on the long side and never below TESSERACT_DPI (a large photo stays as it was).
IMAGE_DPI = 250
MAX_RENDER_PX = 4000
STRAY_SHARE = 0.1  # under this share of Devanagari/Gujarati among an OCRed page's letters, they are misread Latin
OCR_WORKERS = 1  # LiteParse defaults to 4 concurrent OCR workers; one keeps memory flat
SPLIT_GAP = 0.5  # of a text run's height: a wider gap between two of its words is a column gap, not a space
FULL_PAGE = 0.5  # a picture over this share of its page's area is a scan or a background, not a logo
MAX_IMAGES = 20  # pictures returned per document ...
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # ... and their raw bytes in total

LANGUAGES = {"en": "eng", "hi": "hin", "gu": "guj"}  # contract hint -> Tesseract code

# Magic bytes. Accepted: PDF and the image types LiteParse OCRs without LibreOffice.
ACCEPTED = (b"%PDF", b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"II*\x00", b"MM\x00*")
ZIP = b"PK\x03\x04"  # a Word .docx (word.py reads it natively and decides whether it is one)
KNOWN_UNSUPPORTED = (b"GIF8", b"BM", b"RIFF", b"\xd0\xcf\x11\xe0", b"{\\rtf")  # gif, bmp, webp, old office (.doc, or a locked Word file), rtf


class ExtractError(Exception):
    """A specific, non-retryable failure. `message` never contains document content."""

    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def unreadable(e: Exception) -> ExtractError:
    if "password" in str(e).lower():
        return ExtractError("password_required", "the PDF is password-protected", 422)
    return ExtractError("corrupt_file", "the file is not a readable PDF or image", 400)


def too_large() -> ExtractError:
    return ExtractError("page_too_large", f"A page or image in this file is too large to read (the limit is about {MAX_PAGE_PIXELS // 1_000_000} megapixels). "
                                          "Use a smaller scan or photo, or save it at a lower resolution.", 422)


def check_image_pixels(data: bytes) -> None:
    """Refuse an image file (PNG, JPEG, TIFF) whose pixels, all frames together, pass MAX_PAGE_PIXELS, from its header:
    the library decodes all of an image at its first parse, and a 20,000 x 20,000 scan is a 90 KB file."""
    if b"%PDF" in data[:1024]:
        return
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None  # this check is the limit; Pillow's own would only warn first
    pixels = 0
    try:
        with Image.open(io.BytesIO(data)) as image:
            for frame in range(min(getattr(image, "n_frames", 1), MAX_PAGES + 1)):
                image.seek(frame)
                pixels += image.width * image.height
    except Exception:  # not an image Pillow reads: the library says what is wrong with it
        return
    if pixels > MAX_PAGE_PIXELS:
        raise too_large()


SKIP = re.compile(rb"(?:[\s\x00]+|%[^\r\n]*)*")
REGULAR = re.compile(rb"[^\s\x00()<>\[\]{}/%]+")
STRING = re.compile(rb"\\.|[()]", re.S)
BI = re.compile(rb"(?<![^\s\x00()<>\[\]{}/%])BI(?![^\s\x00()<>\[\]{}/%])")  # the operator that starts an inline picture
DRAW = re.compile(rb"/([^\s\x00()<>\[\]{}/%]+)[\s\x00]*Do(?![^\s\x00()<>\[\]{}/%])")  # `/Name Do`: draws a form or a picture
INLINE_KEYS = {b"W": "w", b"Width": "w", b"H": "h", b"Height": "h", b"BPC": "bpc", b"BitsPerComponent": "bpc",
               b"CS": "cs", b"ColorSpace": "cs", b"IM": "mask", b"ImageMask": "mask"}
COMPONENTS = {b"G": 1, b"DeviceGray": 1, b"CalGray": 1, b"RGB": 3, b"DeviceRGB": 3, b"CalRGB": 3, b"Lab": 3}  # else 4


class Unreadable(Exception):
    """Content this cannot read to its end (an inline picture's dictionary too long or deep, forms nested too deep):
    counted as over the budget."""


def token(data: bytes, i: int) -> tuple[str, bytes, int]:
    """The content-stream token at `i`: (kind: name|word|str|open|close|end, text, end)."""
    i = SKIP.match(data, i).end()
    if i >= len(data):
        return "end", b"", i
    c = data[i:i + 1]
    if c == b"/":
        m = REGULAR.match(data, i + 1)
        end = m.end() if m else i + 1
        return "name", re.sub(rb"#([0-9a-fA-F]{2})", lambda h: bytes([int(h[1], 16)]), data[i + 1:end]), end
    if c == b"(":  # balanced parentheses, backslash escapes
        depth = 0
        for m in STRING.finditer(data, i, min(len(data), i + 65_536)):
            depth += {b"(": 1, b")": -1}.get(m[0], 0)
            if depth == 0:
                return "str", b"", m.end()
        raise Unreadable
    if data.startswith((b"<<", b">>"), i) or c in b"[]":
        n = 1 if c in b"[]" else 2
        return ("open" if c in b"[<" else "close"), data[i:i + n], i + n
    if c == b"<":
        end = data.find(b">", i, i + 65_536)
        if end < 0:
            raise Unreadable
        return "str", b"", end + 1
    m = REGULAR.match(data, i)
    return ("word", m[0], m.end()) if m else ("word", c, i + 1)  # a stray ) > { }


def value(data: bytes, i: int, depth: int = 0) -> tuple[str, bytes, int]:
    """One object (an array or a dictionary as a whole); (kind, text, end), kind `array` for both containers."""
    kind, text, i = token(data, i)
    if kind != "open":
        return kind, text, i
    if depth > 16:
        raise Unreadable
    for _ in range(256):
        kind, _, end = token(data, i)
        if kind in ("close", "end"):
            return "array", b"", end
        i = value(data, i, depth + 1)[2]
    raise Unreadable


def inline_pictures(content: bytes) -> tuple[int, int]:
    """(pixels, decoded bytes) of the pictures inline in one content stream, from their dictionaries: nothing is decoded.
    Every `BI` is read from where it stands (one inside another picture's data only adds a little), keys the way the library
    reads them (until a token that is not a name), and the largest value of a repeated key counts."""
    pixels = size = 0
    for m in BI.finditer(content):
        i, keys = m.end(), {}
        for _ in range(64):
            kind, key, i = token(content, i)
            if kind != "name":
                break
            kind, text, i = value(content, i)
            if key in INLINE_KEYS:
                keys.setdefault(INLINE_KEYS[key], []).append((kind, text))
        else:
            raise Unreadable

        def number(name: str, default: int) -> int:
            found = [float(t) for k, t in keys.get(name, []) if k == "word" and re.fullmatch(rb"[+-]?(\d+\.?\d*|\.\d+)", t)]
            return max(0, int(max(found))) if found else default

        w, h, bpc = number("w", 0), number("h", 0), number("bpc", 8)
        comps = max((COMPONENTS.get(t, 4) if k == "name" else 4 for k, t in keys.get("cs", [])), default=1)
        if any(t == b"true" for _, t in keys.get("mask", [])):
            bpc, comps = 1, 1
        pixels += w * h
        size += (w * comps * bpc + 7) // 8 * h
    return pixels, size


def get(d, key: str, default=None):
    """d[key] with indirect references followed (pypdf's dict.get returns them as they are)."""
    v = d.get(key) if hasattr(d, "get") else None
    return default if v is None else v.get_object()


def decoded_bytes(x) -> int:
    """Decoded bytes of a one-component picture stream (a mask, a JBIG2 picture)."""
    w, h, bpc = int(get(x, "/Width", 0)), int(get(x, "/Height", 0)), int(get(x, "/BitsPerComponent", 8))
    return (w * bpc + 7) // 8 * h


def page_pictures(data: bytes) -> list[tuple[int, int]] | None:
    """Per page: (pixels of every picture it draws, decoded bytes of the pictures the library holds whole: inline pictures,
    soft and stencil masks, JBIG2 pictures), read from the dictionaries and content streams; no picture is decoded. Forms,
    tiling patterns and Type 3 glyphs are followed; an inline picture in a form counts once per drawing operator of the
    content that draws the form (each drawing opens the form again). None when the file cannot be opened; a page that
    cannot be read counts as over MAX_PAGE_PICTURE_BYTES."""
    from pypdf import PdfReader
    from pypdf.generic import IndirectObject, StreamObject

    def walk(content: bytes, resources, depth: int, seen: dict, inherited: bool = False) -> tuple[int, int]:
        """`inherited`: `resources` are the parent's (a form or glyph without its own). Its pictures, patterns and fonts were
        counted with the parent: only what this content draws by name is followed, or every form of a page would read as
        nested in the one before it, and the sums would grow with the factorial of their number."""
        pixels, size = inline_pictures(content)
        res = resources.get_object() if resources is not None else {}
        draws = {}  # name -> times `/Name Do` draws it here (names read as the library reads them: #xx is a byte)
        for m in DRAW.finditer(content):
            name = re.sub(rb"#([0-9A-Fa-f]{2})", lambda h: bytes([int(h[1], 16)]), m[1]).decode("latin-1")
            draws["/" + name] = draws.get("/" + name, 0) + 1
        children = []  # (reference, stream, times it is opened, its own resources)
        for name, ref in get(res, "/XObject", {}).items():
            x = ref.get_object()
            if get(x, "/Subtype") == "/Image":
                if inherited:
                    continue
                pixels += int(get(x, "/Width", 0)) * int(get(x, "/Height", 0))
                size += sum(decoded_bytes(m) for m in (get(x, "/SMask"), get(x, "/Mask")) if isinstance(m, StreamObject))
                filters = get(x, "/Filter")
                if "/JBIG2Decode" in (filters if isinstance(filters, list) else [filters]):
                    size += decoded_bytes(x)
            elif get(x, "/Subtype") == "/Form" and name in draws:  # a form this content never draws is not opened
                children.append((ref, x, draws[name], x.get("/Resources")))
        for ref in get(res, "/Pattern", {}).values() if not inherited else []:
            if get(ref.get_object(), "/PatternType") == 1:
                children.append((ref, ref.get_object(), 1, ref.get_object().get("/Resources")))
        for font in get(res, "/Font", {}).values() if not inherited else []:
            if get(font.get_object(), "/Subtype") == "/Type3":
                children += [(ref, ref.get_object(), 1, font.get_object().get("/Resources") or ref.get_object().get("/Resources"))
                             for ref in get(font.get_object(), "/CharProcs", {}).values()]
        for ref, stream, times, own in children:
            key = ref.idnum if isinstance(ref, IndirectObject) else id(stream)
            if key not in seen:
                # Past 40 levels nothing further is followed or counted (depth alone is not size); the work stays bounded by
                # `seen` (each stream is read once), the budget by the sizes counted.
                if depth >= 40:
                    continue
                seen[key] = (0, 0)  # a form that draws itself stops here, as in the library
                seen[key] = walk(stream.get_data(), own or resources, depth + 1, seen, own is None)
            pixels, size = pixels + seen[key][0], size + seen[key][1] * times
        return pixels, size

    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted and not reader.decrypt(""):
            return None
        pages = reader.pages[:MAX_PAGES]
    except Exception:
        return None
    out = []
    for page in pages:
        try:
            contents = page.get_contents()
            out.append(walk(contents.get_data() if contents is not None else b"", page.get("/Resources"), 0, {}))
        except Exception:  # Unreadable, or a structure this cannot follow: never let it pass uncounted
            out.append((0, MAX_PAGE_PICTURE_BYTES + 1))
    return out


def check_pdf_pictures(data: bytes) -> list[tuple[int, int]] | None:
    """Refuse a PDF with a page whose whole-decoded pictures pass MAX_PAGE_PICTURE_BYTES, before the library opens a page.
    Returns page_pictures for the picture pass."""
    pages = page_pictures(data) if b"%PDF" in data[:1024] else None
    if pages and max(size for _, size in pages) > MAX_PAGE_PICTURE_BYTES:
        raise ExtractError("page_too_large", "A picture in this file is too large to read. Use a smaller scan, or save it at a lower resolution.", 422)
    return pages


class Engine(Protocol):
    def page_count(self, data: bytes) -> int: ...

    def extract(self, data: bytes, langs: list[str]) -> dict:
        """{"pages": [{page, width, height, blocks:[{text, bbox:[x0,y0,x1,y1] top-left origin, confidence?}]}],
        "images": [{page, bbox, format, bytes, duplicate_of}]}; `images` may be absent (unfiltered: see pick_images)."""


def load_manifest(path: Path = MANIFEST_PATH) -> Manifest:
    return Manifest(**yaml.safe_load(path.read_text(encoding="utf-8")))


def parse_langs(lang: str | None) -> list[str]:
    """'gu', 'hi+en', 'en,gu' -> languages; None -> every supported language (the core sends no hint).
    English is always added and always first: statements mix it in (dates, amounts), and with hin as Tesseract's
    primary language the dates were dropped (context.md)."""
    if not lang:
        return list(LANGUAGES)
    langs = [p.strip() for p in lang.replace(",", "+").split("+") if p.strip()]
    unknown = [p for p in langs if p not in LANGUAGES]
    if unknown or not langs:
        raise ExtractError("invalid_request", f"unsupported language hint; use {', '.join(LANGUAGES)}", 422)
    return [code for code in LANGUAGES if code in langs or code == "en"]  # LANGUAGES order: en first


def check_file(data: bytes) -> None:
    if not data:
        raise ExtractError("empty_file", "no file bytes received", 400)
    if len(data) > MAX_BYTES:
        raise ExtractError("file_too_large", f"the file is over {MAX_BYTES // (1024 * 1024)} MB", 413)
    if data.startswith(ACCEPTED + (ZIP,)) or b"%PDF" in data[:1024]:
        return
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise ExtractError("unsupported_type", "old Word (.doc) and password-protected Word files are not supported; save the document as .docx without a password", 415)
    if data.startswith(KNOWN_UNSUPPORTED):
        raise ExtractError("unsupported_type", "only PDF, PNG, JPEG, TIFF and Word (.docx) files are supported", 415)
    raise ExtractError("corrupt_file", "the file is not a readable PDF, image or Word document", 400)


def pick_images(raw: list[dict], pages: list[dict]) -> tuple[list[dict], int]:
    """Pictures worth keeping, in reading order, as contract images; with how many the caps left out.
    Dropped without a count: pictures covering most of their page (a scan, a background), repeats (LiteParse's own
    `duplicate_of`, or the same bytes again: a logo on every page is returned once). Then the first MAX_IMAGES within
    MAX_IMAGE_BYTES raw bytes are kept; the first picture that does not fit and everything after it is skipped."""
    sizes = {p["page"]: p["width"] * p["height"] for p in pages}
    seen, wanted = set(), []
    for r in sorted(raw, key=lambda r: (r["page"], r["bbox"][1], r["bbox"][0])):
        x0, y0, x1, y1 = r["bbox"]
        area = sizes.get(r["page"])
        digest = hashlib.sha256(r["bytes"]).digest()
        if not area or (x1 - x0) * (y1 - y0) > FULL_PAGE * area or r["duplicate_of"] or digest in seen:
            continue
        seen.add(digest)
        wanted.append(r)
    kept, size = [], 0
    for r in wanted[:MAX_IMAGES]:
        size += len(r["bytes"])
        if size > MAX_IMAGE_BYTES:
            break
        kept.append({"page": r["page"], "bbox": list(r["bbox"]), "format": r["format"], "data": base64.b64encode(r["bytes"]).decode()})
    return kept, len(wanted) - len(kept)


def extract(data: bytes, lang: str | None, engine: Engine) -> dict:
    langs = parse_langs(lang)
    check_file(data)
    if data.startswith(ZIP) and b"%PDF" not in data[:1024]:  # Word: its text is real, so there is no OCR and no engine
        from .word import read_docx

        result = read_docx(data, MAX_PAGES, MAX_TEXT_ITEMS, MAX_TEXT_CHARS)
    else:
        if engine.page_count(data) > MAX_PAGES:
            raise ExtractError("page_limit", f"the file has more than {MAX_PAGES} pages", 422)
        result = engine.extract(data, langs)
    if sum(len(p["blocks"]) for p in result["pages"]) > MAX_TEXT_ITEMS:  # OCRed words and split runs, not counted before
        raise ExtractError("too_much_text", "This file holds more text than can be read. Split the document into smaller parts.", 422)
    out = {"pages": result["pages"]}
    try:
        images, skipped = pick_images(result.get("images") or [], result["pages"])
    except Exception:  # a picture is never worth failing the text
        images, skipped = [], 0
    if images:
        out["images"] = images
    if skipped:
        out["images_skipped"] = skipped
    return out


class LiteParseEngine:
    def __init__(self, backend: str | None = None, tessdata: str | None = None):
        self.backend = backend or os.environ.get("OCR_BACKEND", "tesseract")
        self.tessdata = tessdata or os.environ.get("OCR_TESSDATA") or None  # unset: Tesseract fetches traineddata on first use

    def _parse(self, data: bytes, **options):
        from liteparse import LiteParse, ParseError  # imported lazily so the fake-engine tests need no native library

        try:
            return LiteParse(quiet=True, max_pages=MAX_PAGES, num_workers=OCR_WORKERS, **options).parse(data)
        except ParseError as e:
            raise unreadable(e) from None

    def page_count(self, data: bytes) -> int:
        check_image_pixels(data)  # first: the very first parse of an image decodes all of it
        check_pdf_pictures(data)  # and opening a PDF page decodes its inline pictures
        return self._parse(data, ocr_enabled=False, target_pages="1").total_pages

    def _dpi(self, data: bytes, areas: list[float] | None = None) -> float:
        """The render resolution: the engine's own, lowered when a page would pass MAX_PAGE_PIXELS (a page that would need
        less than MIN_DPI to fit is refused)."""
        if b"%PDF" in data[:1024]:
            base, areas = OCRIA_DPI if self.backend == "ocria-nano" else TESSERACT_DPI, areas or self.text_check(data)
        else:
            page = self._parse(data, ocr_enabled=False, target_pages="1").pages[0]
            base = OCRIA_DPI if self.backend == "ocria-nano" else max(TESSERACT_DPI, min(IMAGE_DPI, 72 * MAX_RENDER_PX / max(page.width, page.height)))
            areas = [page.width * page.height]
        fit = 72 * math.sqrt(MAX_PAGE_PIXELS / max(max(areas, default=0), 1))
        if fit < MIN_DPI:
            raise too_large()
        return min(base, fit)

    def text_check(self, data: bytes) -> list[float]:
        """Count the native text of a PDF one page at a time (nothing but the page being counted is held), refusing a
        document over MAX_TEXT_ITEMS runs or MAX_TEXT_CHARS characters before the passes that multiply it (word boxes, font
        codes, pictures). Returns every page's area in points squared."""
        from liteparse import LiteParse, ParseError

        items = chars = 0
        areas = []
        try:
            for batch in LiteParse(quiet=True, max_pages=MAX_PAGES, ocr_enabled=False).parse_batches(data, 1):
                for page in batch.result.pages:
                    areas.append(page.width * page.height)
                    items += len(page.text_items)
                    chars += sum(len(t.text) for t in page.text_items)
                if items > MAX_TEXT_ITEMS or chars > MAX_TEXT_CHARS:
                    raise ExtractError("too_much_text", "This file holds more text than can be read. Split the document into smaller parts.", 422)
        except ParseError as e:
            raise unreadable(e) from None
        return areas

    def extract(self, data: bytes, langs: list[str]) -> dict:
        is_pdf = b"%PDF" in data[:1024]
        areas = self.text_check(data) if is_pdf else None  # before every pass that multiplies the text; also the page sizes
        ocr = dict(ocr_enabled=True, ocr_backend=self.backend, tessdata_path=self.tessdata, dpi=self._dpi(data, areas), emit_word_boxes=True)
        result = self._parse(data, ocr_language="+".join(LANGUAGES[l] for l in langs), **ocr)
        # With hin and guj loaded, Tesseract reads some Latin as them (R as the Gujarati digit 2): a page that is almost all
        # Latin is read again in English only. ponytail: page-level, so a few real Gujarati words on such a page become
        # Latin; Tesseract already read them as Latin in the context.md test, so nothing is lost today.
        read = [
            self._parse(data, ocr_language="eng", target_pages=str(i), **ocr).pages[0] if stray_script(p.text_items) else p
            for i, p in enumerate(result.pages, 1)
        ]
        # A second native-text pass for the font codes only: asking for them changes how lines are cut into runs.
        # It also carries the pictures (extract_images). The main OCR pass must not.
        # Pictures are decoded in memory before pick_images filters them, so they are asked for only when the pictures the PDF
        # draws (counted from their headers) are within MAX_IMAGE_PIXELS; a heavily scanned file simply returns none.
        drawn = check_pdf_pictures(data)  # None: not a PDF, or one that cannot be counted: no pictures
        pixels = sum(p for p, _ in drawn) if drawn is not None else None
        try:
            coded = self._parse(data, ocr_enabled=False, extract_text_metadata=True, extract_images=pixels is not None and pixels <= MAX_IMAGE_PIXELS)
        except Exception:  # a picture is never worth failing the text: read the codes again without pictures
            coded = self._parse(data, ocr_enabled=False, extract_text_metadata=True)
        fixes = [{k: v for t in p.text_items for k, v in misreads(t).items()} for p in coded.pages]
        pages = [
            {"page": i, "width": p.width, "height": p.height, "blocks": [b for t in p.text_items if t.text.strip() for b in blocks(t, f)]}
            for i, (p, f) in enumerate(zip(read, fixes), 1)
        ]
        images = [
            {"page": im.page, "bbox": [im.bbox.x, im.bbox.y, im.bbox.x + im.bbox.width, im.bbox.y + im.bbox.height],
             "format": im.format, "bytes": im.bytes, "duplicate_of": im.duplicate_of}
            for im in getattr(coded, "images", None) or []
        ]
        return {"pages": pages, "images": images}


def stray_script(items) -> bool:
    """Some Devanagari/Gujarati among an OCRed page's letters, but under STRAY_SHARE of them (Gujarati and mixed statement
    pages measure over 0.2, misread Latin pages under 0.03). Native text (no confidence) is not OCR and not counted."""
    text = "".join(t.text for t in items if t.confidence is not None)
    indic = sum("\u0900" <= c <= "\u0aff" for c in text)
    latin = sum(c.isascii() and c.isalpha() for c in text)
    return 0 < indic < STRAY_SHARE * (indic + latin)


LIGATURES = "ffi|ffl|ff|fi|fl|ft|ti|tt"  # what LiteParse may write in place of one character


def misreads(t) -> dict[tuple[int, str], str]:
    """LiteParse 'repairs' broken ligature fonts, and also rewrites real characters: a '9' between letters becomes 'ti'.
    For a run whose font codes spell its text except for that, map (line y, wrong word) -> the word in the PDF. Empty when
    there are no codes, or they are glyph numbers (those fonts need the repair), or they are cut short."""
    real = "".join(chr(c) for c in getattr(t, "char_codes", None) or [] if c)
    if not real or real == t.text or not (real.isascii() and real.isprintable()):
        return {}
    pattern = "".join(re.escape(c) if c.isalpha() else f"(?:{re.escape(c)}|{LIGATURES})" for c in real)
    if not re.fullmatch(pattern, t.text):
        return {}
    return {(round(t.y), w): r for w, r in zip(t.text.split(), real.split()) if w != r}


def blocks(t, fixes: dict | None = None) -> list[dict]:
    """One text run as blocks. PDFium can join two table cells into one run ('Amount (Rs.) Balance (Rs.)', or a date and
    its narration), so a run is split where the gap between two words is over SPLIT_GAP x its height. Text stays verbatim
    (see misreads)."""
    spans, cursor = [], 0  # (start, end) in t.text and (x0, x1) of each word
    for w in getattr(t, "words", None) or []:
        start = t.text.find(w.text, cursor)
        if start < 0 or not w.text:
            spans = []  # the words do not map onto the text: keep the run whole
            break
        cursor = start + len(w.text)
        spans.append((start, cursor, w.x, w.x + w.width))
    parts = [(0, len(t.text), t.x, t.x + t.width)]
    if spans:
        groups = [[spans[0]]]
        for span in spans[1:]:
            if span[2] - groups[-1][-1][3] > SPLIT_GAP * t.height:
                groups.append([span])
            else:
                groups[-1].append(span)
        if len(groups) > 1:
            parts = [(g[0][0], g[-1][1], g[0][2], g[-1][3]) for g in groups]
    out = []
    for start, end, x0, x1 in parts:
        text = t.text[start:end]
        if fixes:
            text = re.sub(r"\S+", lambda m: fixes.get((round(t.y), m[0]), m[0]), text)
        b = {"text": text, "bbox": [x0, t.y, x1, t.y + t.height]}
        if t.confidence is not None:
            b["confidence"] = min(1.0, max(0.0, float(t.confidence)))
        out.append(b)
    return out
