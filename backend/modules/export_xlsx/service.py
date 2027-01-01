"""Pure logic: no FastAPI, no HTTP. Rows and columns in, file bytes out (xlsx, csv, md).

Rules shared by all formats:
 - Cells are written exactly as given. A string such as "2,13,530.00" or "007" stays a string: xlsx cells get the text
   number format "@", so Excel never turns them into numbers, dates or scientific notation. Only real JSON numbers
   (int, float) become numbers. `null` is an empty cell.
 - Formula-injection guard (xlsx and csv, headers and cells): a string starting with `=`, `+`, `@`, a tab, a CR or LF, their
   full-width forms (U+FF1D, FF0B, FF20, FF0D), or with `-` unless the whole string is a plain negative amount (`-980.50`, `-2,13,530.00`, `-$4,465.35`) or a lone `-`, gets
   a single quote in front.
   `(980.50)`, `980.50-`, dates and ordinary text are never touched. The quote is part of the cell text; it is the
   escape the OWASP CSV-injection guidance prescribes. xlsx cells are also always stored as strings, never as formulas.
   csv also guards each part after a `;` or tab inside a value (a spreadsheet may split there) and quotes every field.
 - `max_rows` limits data rows (the header is extra). More than MAX_ROWS rows or MAX_COLUMNS columns is refused.
 - `watermark` (the policy module's text): xlsx gets a bold-italic note row above the header (the header is then row 2 and
   the freeze pane follows it); csv has no comments, so the text is a last record (first cell, the rest empty);
   md gets a blank line and the text as a closing paragraph.
 - `details` ({label, value, place}) and `images` are xlsx only (csv and md ignore them); the trial limits cut table rows only.
   xlsx rows from the top: trial note, pictures (each at column A, scaled into IMAGE_BOX, then enough empty rows to clear it),
   "before" details as `label | value`, the table, "after" details; one empty row between two groups that have content. With
   pictures or "before" details nothing is frozen. Detail text goes through the same guard and "@" format as table cells.
   More than MAX_IMAGES pictures or MAX_IMAGE_BYTES in total is refused (too_many_images); a picture Pillow cannot read, a
   format other than PNG/JPEG/GIF, or one over MAX_IMAGE_PIXELS is skipped.
"""
import csv
import io
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.drawing.image import Image as XlImage
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from PIL import Image as PILImage

from .schemas import Manifest

MANIFEST_PATH = Path(__file__).with_name("manifest.yaml")

# Resource ceilings for a 1 GB VM (50 dense pages are about 5,000 rows; xlsx is streamed, so memory stays flat).
MAX_ROWS = 50_000
MAX_COLUMNS = 100
NONCHARS_RE = re.compile("[\ufffe\uffff]")  # openpyxl's ILLEGAL_CHARACTERS_RE misses these two, which XML forbids
MAX_CELL = 32_767  # Excel's limit for one cell
MAX_WIDTH = 60  # widest xlsx column, in characters
MAX_IMAGES = 20  # pictures per workbook, and in total at most MAX_IMAGE_BYTES (the core's own caps)
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 4_000_000  # width x height of one picture; 2,000 x 2,000. Larger is skipped (see fit_picture)
IMAGE_BOX = (240, 80)  # px: a picture is scaled down to fit, aspect kept

MEDIA = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv",
    "md": "text/markdown",
}
# A lone dash (an empty cell) holds no formula either. Rand amounts need both decimals: "-R200" alone is a cell reference.
PLAIN_NEGATIVE = re.compile(r"-|-[$€£₹¥]?\d[\d,]*(\.\d+)?|-R\d{1,3}([ ,]?\d{3})*\.\d{2}")

MONEY_HEADER_RE = re.compile(
    r"\b(amount|amt|debit|credit|withdrawal|withdrawals|deposit|deposits|balance|closing|opening|total|subtotal|tax|gst|price|fee|fees|charge|charges|dr|cr)\b",
    re.IGNORECASE,
)
NON_MONEY_HEADER_RE = re.compile(
    r"\b(date|dt|ref|chq|cheque|check|instrument|id|code|account|acct|ifsc|micr|pan|gstin|phone|mobile|pin|zip|narration|description|particulars|remarks|mode|type|sr|sno|sl)\b",
    re.IGNORECASE,
)
GROUPED_AMOUNT_RE = re.compile(r"^(\d+|\d{1,3}(,\d{3})+|\d{1,2}(,\d{2})*,\d{3})(\.\d{1,2})?$")
CURRENCY_PREFIX_RE = re.compile(r"(?:[₹$£€¥]|\bRs\.?|\bINR\b)", re.IGNORECASE)
DR_CR_SUFFIX_RE = re.compile(r"\s*\(?(cr|dr)\.?\)?$", re.IGNORECASE)
COMMA_DECIMAL_RE = re.compile(r",\d{1,2}$|\.\d{3},")


def is_money_column(header: str, field: str = "") -> bool:
    """True when the column header/field unambiguously names a monetary amount (excluding dates, IDs, and text columns)."""
    label = f"{header} {field}".replace("_", " ")
    if NON_MONEY_HEADER_RE.search(label):
        return False
    return bool(MONEY_HEADER_RE.search(label))


def parse_excel_amount(value) -> float | None:
    """Parse a printed money string into a float for Excel numeric cells, or return None to keep it as text.

    Rejects formulas, leading-zero codes (e.g. "007"), comma-decimal European strings, ambiguous signs, and >12 integer digits.
    """
    if not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw or raw[0] in "=+@\t\r\n＝＋＠－":
        return None
    s = CURRENCY_PREFIX_RE.sub("", raw).replace("\u2212", "-").strip()
    sfx = DR_CR_SUFFIX_RE.search(s)
    suffix_kind = sfx.group(1).lower() if sfx else None
    if sfx:
        s = s[: sfx.start()].strip()
    marks = 1 if suffix_kind == "dr" else 0
    if s.startswith("(") and s.endswith(")"):
        s = s[1:-1].strip()
        marks += 1
    if s.startswith("-"):
        s = s[1:].strip()
        marks += 1
    elif s.endswith("-"):
        s = s[:-1].strip()
        marks += 1
    if COMMA_DECIMAL_RE.search(s) or not GROUPED_AMOUNT_RE.fullmatch(s):
        return None
    if marks > 1 or (marks and suffix_kind == "cr"):
        return None
    digits = s.replace(",", "")
    int_part = digits.split(".", 1)[0]
    if (len(int_part) > 1 and int_part.startswith("0")) or len(int_part) > 12:
        return None
    try:
        dec = Decimal(digits)
    except InvalidOperation:
        return None
    if marks:
        dec = -dec
    return float(dec)


class RenderError(Exception):
    """A specific, non-retryable failure. `message` never contains document content."""

    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def load_manifest(path: Path = MANIFEST_PATH) -> Manifest:
    return Manifest(**yaml.safe_load(path.read_text(encoding="utf-8")))


def guard(value):
    """Escape a string that a spreadsheet could read as a formula (see the module docstring)."""
    if isinstance(value, str) and value and (value[0] in "=+@\t\r\n＝＋＠－" or (value[0] == "-" and not PLAIN_NEGATIVE.fullmatch(value))):
        return "'" + value
    return value


def guard_csv(value):
    """guard() for the start and for every part after a ';' or tab: a spreadsheet may split the cell there."""
    if not isinstance(value, str):
        return value
    out = "".join(p if i % 2 else guard(p) for i, p in enumerate(re.split(r"([;\t])", value)))
    return "'" + out if value[:1] == "\t" else out  # a leading tab is a delimiter, so the split left no first part to guard


def render(columns: list[dict], rows: list[dict], fmt: str, max_rows: int | None = None, watermark: str | None = None,
           details: list[dict] | None = None, images: list[bytes] | None = None) -> tuple[bytes, str]:
    """`columns` are {field, header}, `rows` are {field: str | number | None}. Returns (file bytes, media type).

    `details` ({label, value, place: before | after}) and `images` (raw picture bytes) reach the xlsx writer only."""
    if fmt not in MEDIA:
        raise RenderError("unsupported_format", f"supported formats: {', '.join(MEDIA)}")
    if len(columns) > MAX_COLUMNS:
        raise RenderError("too_many_columns", f"more than {MAX_COLUMNS} columns")
    if max_rows is not None:
        rows = rows[:max_rows]
    if len(rows) > MAX_ROWS:
        raise RenderError("too_many_rows", f"more than {MAX_ROWS} rows")
    headers = [c["header"] for c in columns]
    money_cols = [is_money_column(c["header"], c["field"]) for c in columns]
    table = [["" if row.get(c["field"]) is None else row[c["field"]] for c in columns] for row in rows]
    if fmt == "xlsx":
        return to_xlsx(headers, table, watermark or None, details or [], images or [], money_cols), MEDIA[fmt]
    return {"csv": to_csv, "md": to_md}[fmt](headers, table, watermark or None), MEDIA[fmt]


def to_csv(headers, table, watermark) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n", quoting=csv.QUOTE_ALL)
    writer.writerow(guard_csv(h) for h in headers)
    writer.writerows([guard_csv(c) for c in row] for row in table)
    if watermark:
        writer.writerow([guard_csv(watermark)] + [""] * (len(headers) - 1))
    return out.getvalue().encode("utf-8-sig")  # the BOM makes Excel read Gujarati and Hindi as UTF-8


def md_cell(value) -> str:
    text = str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # no raw HTML
    text = re.sub(r"[\\|\[\]!`]", lambda m: "\\" + m.group(), text)  # no links, images or code spans
    return re.sub(r"\r\n|\r|\n", "<br>", text)


def to_md(headers, table, watermark) -> bytes:
    if not headers:
        return b""
    line = lambda cells: "| " + " | ".join(cells) + " |"  # noqa: E731
    lines = [line(map(md_cell, headers)), line("---" for _ in headers), *(line(map(md_cell, row)) for row in table)]
    if watermark:
        lines += ["", " ".join(watermark.split())]
    return ("\n".join(lines) + "\n").encode("utf-8")


def fit_picture(data: bytes) -> XlImage | None:
    """The picture sized to IMAGE_BOX (never enlarged), or None when it is not a usable PNG, JPEG or GIF.

    Only those three are accepted: openpyxl embeds their bytes as they are, so nothing is ever decoded to pixels here and
    memory stays flat. Other formats (BMP, TIFF, WebP) would be decoded and re-encoded at save time: skipped instead.
    The size is read from the header; a picture over MAX_IMAGE_PIXELS (a decompression bomb, or too big to be a logo) is skipped.
    """
    try:
        with PILImage.open(io.BytesIO(data)) as im:
            (w, h), fmt = im.size, im.format
            if fmt not in ("PNG", "JPEG", "GIF") or not 0 < w * h <= MAX_IMAGE_PIXELS:
                return None
            im.verify()  # PNG: chunk checksums, without inflating the pixels
        img = XlImage(io.BytesIO(data))
    except Exception:  # noqa: BLE001  # whatever is wrong with the bytes (Pillow raises several types): skip it, never fail the export
        return None
    scale = min(1, IMAGE_BOX[0] / w, IMAGE_BOX[1] / h)
    img.width, img.height = max(1, round(w * scale)), max(1, round(h * scale))
    return img


def to_xlsx(headers, table, watermark, details=(), images=(), money_cols=()) -> bytes:
    clean = lambda v: NONCHARS_RE.sub("", ILLEGAL_CHARACTERS_RE.sub("", v)) if isinstance(v, str) else v  # noqa: E731
    if len(images) > MAX_IMAGES or sum(len(b) for b in images) > MAX_IMAGE_BYTES:
        raise RenderError("too_many_images", f"more than {MAX_IMAGES} pictures or {MAX_IMAGE_BYTES // 1024 // 1024} MB of them")
    if len(details) > MAX_ROWS:
        raise RenderError("too_many_rows", f"more than {MAX_ROWS} details")
    headers, table = [clean(h) for h in headers], [[clean(c) for c in row] for row in table]
    details = [{**d, "label": clean(d["label"]), "value": clean(d["value"])} for d in details]
    if any(isinstance(c, str) and len(c) > MAX_CELL for row in [headers, *table, *([d["label"], d["value"]] for d in details)] for c in row):
        raise RenderError("cell_too_long", f"a cell is longer than {MAX_CELL} characters, the most Excel can hold")
    before, after = ([d for d in details if (d["place"] == "before") == side] for side in (True, False))
    pictures = [p for p in map(fit_picture, images) if p]
    wb = Workbook(write_only=True)  # streams rows out: no cell objects are kept, so a 50,000-row sheet stays cheap
    ws = wb.create_sheet("Data")
    ws.freeze_panes = None if pictures or before else "A3" if watermark else "A2"
    ncols = max(len(headers), 2 if any(d["value"] for d in details) else 1 if details else 0)
    for i in range(ncols):  # width from the longest line of the header or any cell; detail labels count in A, values in B
        texts = [r[i] for r in [headers, *table] if i < len(r)] + [d["label" if i == 0 else "value"] for d in details if i < 2]
        longest = max((len(line) for t in texts for line in str(t).split("\n")), default=0)
        ws.column_dimensions[get_column_letter(i + 1)].width = min(MAX_WIDTH, max(8, longest + 2))

    def cell(value, font=None, numeric=False):
        if value == "":
            c = WriteOnlyCell(ws, value=None)
        elif numeric:
            parsed = value if isinstance(value, (int, float)) and not isinstance(value, bool) else parse_excel_amount(value)
            if parsed is not None:
                c = WriteOnlyCell(ws, value=parsed)
                c.number_format = "#,##0.00"
            else:
                c = WriteOnlyCell(ws, value=guard(value))
                if isinstance(c.value, str):
                    c.data_type, c.number_format = "s", "@"
        else:
            c = WriteOnlyCell(ws, value=guard(value))
            if isinstance(c.value, str):
                c.data_type, c.number_format = "s", "@"  # text, exactly as given
        if font:
            c.font = font
        return c

    rows_written = 0
    def put(cells):
        nonlocal rows_written
        ws.append(cells)
        rows_written += 1

    def put_details(group):
        for d in group:
            put([cell(d["label"])] + ([cell(d["value"])] if d["value"] else []))

    if watermark:
        put([cell(clean(watermark), Font(bold=True, italic=True))])
    for img in pictures:  # each at column A of the next row, then enough empty rows to clear it (a row is 20 px)
        img.anchor = f"A{rows_written + 1}"
        ws.add_image(img)
        for _ in range(-(-img.height // 20)):
            put([])
    gap = bool(pictures)  # one empty row between two groups that both have content
    if before:
        if gap:
            put([])
        put_details(before)
        gap = True
    if headers:
        if gap:
            put([])
        put([cell(h, Font(bold=True)) for h in headers])
        for row in table:
            put([cell(v, numeric=money_cols[i] if i < len(money_cols) else False) for i, v in enumerate(row)])
        gap = True
    if after:
        if gap:
            put([])
        put_details(after)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
