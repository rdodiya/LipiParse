"""Word (.docx): read natively, no OCR. A .docx holds real text and tables, so its paragraphs and table cells become the same
positioned blocks the PDF path returns (`{pages: [{page, width, height, blocks}], images}`), laid out on A4 pages, and the
doc_table module finds the transaction table from them as it does in a PDF.

The file is untrusted. It is a zip, opened from memory only (nothing is extracted or written to disk, an entry's name is never
used as a path), and checked from its central directory before anything is parsed: entry count, declared size of every
part and of all of them together (Python reads no more than an entry's declared size, so these are real limits).
python-docx parses with entities off and never fetches a link or a linked picture. Macros are never run; .docm is refused.
"""
import io
import math
import os
import zipfile

from .service import ExtractError

ZIP = b"PK\x03\x04"
MAX_UNZIPPED = int(os.environ.get("OCR_MAX_DOCX_MB", 64)) * 1024 * 1024  # all parts together, as declared
MAX_XML = int(os.environ.get("OCR_MAX_DOCX_XML_MB", 8)) * 1024 * 1024  # one XML part: lxml holds it as a tree, several times its size
MAX_ENTRIES = 500  # a real document has a few dozen parts; pictures are the rest

# The estimated page layout, the one place a .docx gets its page count (a Word file has no pages until it is printed). A4 in
# points, 50 pt margins, 16 pt per line, 90 characters per line; a page break starts a new page. Over-counting a little is
# fine (the demo policy counts pages), under-counting is not: text can never lower the count, only fill it.
PAGE_W, PAGE_H, MARGIN = 595.0, 842.0, 50.0
LINE, TEXT_H, CHAR_W, GAP = 16.0, 10.0, 5.5, 8.0  # line pitch, text height, character width, minimum gap between cells
LINE_CHARS = int((PAGE_W - 2 * MARGIN) / CHAR_W)
IMAGE_FORMATS = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif"}  # what the xlsx export can embed
MAX_RAW_IMAGES = 100  # candidates; pick_images keeps at most MAX_IMAGES of them
WORD_MAIN = b"wordprocessingml.document.main+xml"


def corrupt() -> ExtractError:
    return ExtractError("corrupt_file", "the file is not a readable Word document", 422)


def too_big() -> ExtractError:
    return ExtractError("too_much_text", "This Word file holds more than can be read. Split the document into smaller parts.", 422)


def check_package(data: bytes) -> None:
    """Raise unless `data` is a plain Word 2007+ package within the limits: corrupt_file (not a readable zip), unsupported_type
    (a zip that is not a Word document, or one with macros), too_much_text (a bomb)."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        infos = z.infolist()
    except (zipfile.BadZipFile, EOFError, OSError, ValueError):
        raise corrupt() from None
    names = {i.filename for i in infos}
    if len(infos) > MAX_ENTRIES or sum(i.file_size for i in infos) > MAX_UNZIPPED or any(
            i.file_size > MAX_XML for i in infos if i.filename.endswith((".xml", ".rels"))):
        raise too_big()
    if "[Content_Types].xml" not in names or "word/document.xml" not in names:
        raise ExtractError("unsupported_type", "only PDF, PNG, JPEG, TIFF and Word (.docx) files are supported", 415)
    try:
        types = z.read("[Content_Types].xml")
    except Exception:
        raise corrupt() from None
    if b"macroEnabled" in types or any(n.lower().startswith("word/vbaproject") for n in names):
        raise ExtractError("unsupported_type", "macro-enabled Word files (.docm) are not supported; save the document as .docx", 415)
    if WORD_MAIN not in types:
        raise ExtractError("unsupported_type", "only PDF, PNG, JPEG, TIFF and Word (.docx) files are supported", 415)


class Layout:
    """Blocks placed down the page, a new page when one is full. Counts what it holds against the module's caps."""

    def __init__(self, max_pages: int, max_items: int, max_chars: int):
        self.pages, self.y, self.items, self.chars, self.blocks = [[]], MARGIN, 0, 0, 0
        self.max_pages, self.max_items, self.max_chars = max_pages, max_items, max_chars

    def count(self, items: int = 1, chars: int = 0) -> None:
        self.items, self.chars = self.items + items, self.chars + chars
        if self.items > 5 * self.max_items or self.chars > self.max_chars:  # 5x: empty cells and paragraphs hold no block
            raise too_big()

    def new_page(self) -> None:
        if len(self.pages) >= self.max_pages:
            raise ExtractError("page_limit", f"the file has more than {self.max_pages} pages", 422)
        self.pages.append([])
        self.y = MARGIN

    def room(self, lines: int) -> None:
        if self.y + lines * LINE > PAGE_H - MARGIN and self.y > MARGIN:
            self.new_page()

    def block(self, text: str, x0: float, width: float) -> None:
        self.blocks += 1
        if self.blocks > self.max_items:
            raise too_big()
        x0 = min(x0, PAGE_W - MARGIN - CHAR_W)
        self.pages[-1].append({"text": text, "bbox": [x0, self.y, x0 + max(CHAR_W, min(width, PAGE_W - MARGIN - x0)), self.y + TEXT_H]})


def lines_of(text: str, chars: int) -> int:
    return max(1, math.ceil(len(text) / chars))


def paragraph(layout: Layout, p, doc, raw: list) -> None:
    """One paragraph: a block per line (a soft break starts one) and per tab-separated piece (a gap, so doc_table sees cells)."""
    layout.count(1, len(p.text))
    if p.paragraph_format.page_break_before and layout.y > MARGIN:
        layout.new_page()
    for line in p.text.split("\n"):
        if not line.strip():
            continue
        layout.room(lines_of(line, LINE_CHARS))
        x = MARGIN
        for piece in line.split("\t"):
            if piece.strip():
                width = len(piece) * CHAR_W
                layout.block(piece.strip(), x, width)
                x += width + 3 * GAP
            else:
                x += 4 * CHAR_W
        layout.y += LINE * lines_of(line, LINE_CHARS)
    pictures(layout, p, doc, raw)
    if p._p.xpath('.//w:br[@w:type="page"]'):
        layout.new_page()


def pictures(layout: Layout, p, doc, raw: list) -> None:
    """The pictures embedded in a paragraph (`r:embed` only: a linked picture is a URL and is never fetched), as the PDF path
    returns them. Their text is not read."""
    from docx.oxml.ns import qn

    for blip in p._p.xpath(".//a:blip"):
        part = doc.part.related_parts.get(blip.get(qn("r:embed")))
        fmt = IMAGE_FORMATS.get(getattr(part, "content_type", None))
        if not fmt or len(raw) >= MAX_RAW_IMAGES:
            continue
        extent = blip.xpath("ancestor::w:drawing[1]//wp:extent")
        w, h = (int(extent[0].get("cx", 0)) / 12700, int(extent[0].get("cy", 0)) / 12700) if extent else (100.0, 50.0)
        raw.append({"page": len(layout.pages), "bbox": [MARGIN, layout.y, MARGIN + w, layout.y + h], "format": fmt,
                    "bytes": part.blob, "duplicate_of": None})


def cell_text(tc) -> str:
    from docx.text.paragraph import Paragraph

    return " ".join(Paragraph(p, None).text for p in tc.p_lst).replace("\t", " ").replace("\n", " ").strip()


def table(layout: Layout, t) -> None:
    """A Word table as rows of cells at equal column positions, one block per non-empty cell at the row's height (a cell that
    wraps makes the row taller, as in a PDF). Rows are read from the XML, not through python-docx's `row.cells`: a cell
    claiming a million grid columns would make that a loop of a million."""
    rows = []
    for tr in t._tbl.tr_lst:
        cells = []
        for tc in tr.tc_lst:
            text = cell_text(tc)
            layout.count(1, len(text))
            cells.append(text)
        rows.append(cells)
    columns = max((len(r) for r in rows), default=0)
    if not columns:
        return
    width = (PAGE_W - 2 * MARGIN) / columns
    chars = max(1, int((width - GAP) / CHAR_W))
    for cells in rows:
        lines = max((lines_of(c, chars) for c in cells), default=1)
        layout.room(lines)
        for i, text in enumerate(cells):
            if text:
                layout.block(text, MARGIN + i * width, min(len(text) * CHAR_W, width - GAP))
        layout.y += LINE * lines


def read_docx(data: bytes, max_pages: int, max_items: int, max_chars: int) -> dict:
    """The contract's `{"pages", "images"}` for a Word file (see the module docstring); raises ExtractError."""
    check_package(data)
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    layout, raw = Layout(max_pages, max_items, max_chars), []
    try:
        doc = Document(io.BytesIO(data))
        for child in doc.element.body.iterchildren():
            if child.tag.endswith("}p"):
                paragraph(layout, Paragraph(child, doc), doc, raw)
            elif child.tag.endswith("}tbl"):
                table(layout, Table(child, doc))
    except ExtractError:
        raise
    except Exception:  # lxml, KeyError for a missing part, python-docx's own errors: a file this cannot read, never a 500
        raise corrupt() from None
    return {"pages": [{"page": i, "width": PAGE_W, "height": PAGE_H, "blocks": blocks} for i, blocks in enumerate(layout.pages, 1)],
            "images": raw}
