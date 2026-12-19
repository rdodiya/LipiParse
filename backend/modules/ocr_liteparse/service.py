"""Pure logic: no FastAPI, no HTTP. File bytes in, contract pages out.

The engine sits behind the small `Engine` protocol (PRD 9: OCRia-nano must be swappable for Tesseract, or anything else).
`LiteParseEngine` wraps LiteParse (Apache-2.0): text layer from PDFium, OCR for scanned pages/images with its bundled
Tesseract by default, or OCRia-nano-1.5 when OCR_BACKEND=ocria-nano and the model package was pulled (licence gate, PRD 9).
"""
import os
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
OCR_WORKERS = 1  # LiteParse defaults to 4 concurrent OCR workers; one keeps memory flat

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

    def extract(self, data: bytes, langs: list[str]) -> list[dict]:
        """Pages as contract dicts: {page, width, height, blocks:[{text, bbox:[x0,y0,x1,y1] top-left origin, confidence?}]}."""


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


def extract(data: bytes, lang: str | None, engine: Engine) -> list[dict]:
    langs = parse_langs(lang)
    check_file(data)
    if engine.page_count(data) > MAX_PAGES:
        raise ExtractError("page_limit", f"the file has more than {MAX_PAGES} pages", 422)
    return engine.extract(data, langs)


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

    def extract(self, data: bytes, langs: list[str]) -> list[dict]:
        ocria = self.backend == "ocria-nano"
        result = self._parse(
            data, ocr_enabled=True, ocr_backend=self.backend, tessdata_path=self.tessdata,
            ocr_language="+".join(LANGUAGES[l] for l in langs), dpi=OCRIA_DPI if ocria else TESSERACT_DPI,
        )
        return [
            {"page": i, "width": p.width, "height": p.height, "blocks": [block(t) for t in p.text_items if t.text.strip()]}
            for i, p in enumerate(result.pages, 1)
        ]


def block(t) -> dict:
    out = {"text": t.text, "bbox": [t.x, t.y, t.x + t.width, t.y + t.height]}
    if t.confidence is not None:
        out["confidence"] = min(1.0, max(0.0, float(t.confidence)))
    return out
