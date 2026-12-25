"""Pure logic: no FastAPI, no HTTP. File bytes in, contract pages out.

The engine sits behind the small `Engine` protocol (PRD 9: OCRia-nano must be swappable for Tesseract, or anything else).
`LiteParseEngine` wraps LiteParse (Apache-2.0): text layer from PDFium, OCR for scanned pages/images with its bundled
Tesseract by default, or OCRia-nano-1.5 when OCR_BACKEND=ocria-nano and the model package was pulled (licence gate, PRD 9).
"""
import base64
import hashlib
import os
import re
from pathlib import Path
from typing import Protocol

import yaml

from .schemas import Manifest

MANIFEST_PATH = Path(__file__).with_name("manifest.yaml")

# Resource ceilings for a 1 GB VM. Over them the request is refused with a clear, non-retryable error.
MAX_BYTES = 20 * 1024 * 1024  # module-side guard; the core enforces limits.maxFileMb first
MAX_PAGES = 50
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
KNOWN_UNSUPPORTED = (b"PK\x03\x04", b"GIF8", b"BM", b"RIFF", b"\xd0\xcf\x11\xe0", b"{\\rtf")  # zip/office, gif, bmp, webp, old office, rtf


class ExtractError(Exception):
    """A specific, non-retryable failure. `message` never contains document content."""

    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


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
    if data.startswith(ACCEPTED) or b"%PDF" in data[:1024]:
        return
    if data.startswith(KNOWN_UNSUPPORTED):
        raise ExtractError("unsupported_type", "only PDF, PNG, JPEG and TIFF files are supported", 415)
    raise ExtractError("corrupt_file", "the file is not a readable PDF or image", 400)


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
    if engine.page_count(data) > MAX_PAGES:
        raise ExtractError("page_limit", f"the file has more than {MAX_PAGES} pages", 422)
    result = engine.extract(data, langs)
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
            if "password" in str(e).lower():
                raise ExtractError("password_required", "the PDF is password-protected", 422) from None
            raise ExtractError("corrupt_file", "the file is not a readable PDF or image", 400) from None

    def page_count(self, data: bytes) -> int:
        return self._parse(data, ocr_enabled=False, target_pages="1").total_pages

    def _dpi(self, data: bytes) -> float:
        if self.backend == "ocria-nano":
            return OCRIA_DPI
        if b"%PDF" in data[:1024]:
            return TESSERACT_DPI
        page = self._parse(data, ocr_enabled=False, target_pages="1").pages[0]
        return max(TESSERACT_DPI, min(IMAGE_DPI, 72 * MAX_RENDER_PX / max(page.width, page.height)))

    def extract(self, data: bytes, langs: list[str]) -> dict:
        ocr = dict(ocr_enabled=True, ocr_backend=self.backend, tessdata_path=self.tessdata, dpi=self._dpi(data), emit_word_boxes=True)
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
        # ponytail: all embedded pictures (scanned pages too) are held in memory before pick_images filters them; stream
        # per page if memory on the 1 GB VM becomes a problem.
        try:
            coded = self._parse(data, ocr_enabled=False, extract_text_metadata=True, extract_images=True)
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
