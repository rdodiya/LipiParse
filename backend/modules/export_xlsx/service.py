"""Pure logic: no FastAPI, no HTTP. Rows and columns in, file bytes out (xlsx, csv, md).

Rules shared by all formats:
 - Cells are written exactly as given. A string such as "2,13,530.00" or "007" stays a string: xlsx cells get the text
   number format "@", so Excel never turns them into numbers, dates or scientific notation. Only real JSON numbers
   (int, float) become numbers. `null` is an empty cell.
 - Formula-injection guard (xlsx and csv, headers and cells): a string starting with `=`, `+`, `@`, a tab or a CR, or with
   `-` unless the whole string is a plain negative amount (`-980.50`, `-2,13,530.00`, `-$4,465.35`) or a lone `-`, gets
   a single quote in front.
   `(980.50)`, `980.50-`, dates and ordinary text are never touched. The quote is part of the cell text; it is the
   escape the OWASP CSV-injection guidance prescribes. xlsx cells are also always stored as strings, never as formulas.
 - `max_rows` limits data rows (the header is extra). More than MAX_ROWS rows or MAX_COLUMNS columns is refused.
 - `watermark` (the policy module's text): xlsx gets a bold-italic note row above the header (the header is then row 2 and
   the freeze pane follows it); csv has no comments, so the text is a last record (first cell, the rest empty);
   md gets a blank line and the text as a closing paragraph.
"""
import csv
import io
import re
from pathlib import Path

import yaml
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from .schemas import Manifest

MANIFEST_PATH = Path(__file__).with_name("manifest.yaml")

# Resource ceilings for a 1 GB VM (50 dense pages are about 5,000 rows; xlsx is streamed, so memory stays flat).
MAX_ROWS = 50_000
MAX_COLUMNS = 100
MAX_CELL = 32_767  # Excel's limit for one cell
MAX_WIDTH = 60  # widest xlsx column, in characters

MEDIA = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv",
    "md": "text/markdown",
}
# A lone dash (an empty cell) holds no formula either. Rand amounts need both decimals: "-R200" alone is a cell reference.
PLAIN_NEGATIVE = re.compile(r"-|-[$€£₹¥]?\d[\d,]*(\.\d+)?|-R\d{1,3}([ ,]?\d{3})*\.\d{2}")


class RenderError(Exception):
    """A specific, non-retryable failure. `message` never contains document content."""

    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def load_manifest(path: Path = MANIFEST_PATH) -> Manifest:
    return Manifest(**yaml.safe_load(path.read_text(encoding="utf-8")))


def guard(value):
    """Escape a string that a spreadsheet could read as a formula (see the module docstring)."""
    if isinstance(value, str) and value and (value[0] in "=+@\t\r" or (value[0] == "-" and not PLAIN_NEGATIVE.fullmatch(value))):
        return "'" + value
    return value


def render(columns: list[dict], rows: list[dict], fmt: str, max_rows: int | None = None, watermark: str | None = None) -> tuple[bytes, str]:
    """`columns` are {field, header}, `rows` are {field: str | number | None}. Returns (file bytes, media type)."""
    if fmt not in MEDIA:
        raise RenderError("unsupported_format", f"supported formats: {', '.join(MEDIA)}")
    if len(columns) > MAX_COLUMNS:
        raise RenderError("too_many_columns", f"more than {MAX_COLUMNS} columns")
    if max_rows is not None:
        rows = rows[:max_rows]
    if len(rows) > MAX_ROWS:
        raise RenderError("too_many_rows", f"more than {MAX_ROWS} rows")
    headers = [c["header"] for c in columns]
    table = [["" if row.get(c["field"]) is None else row[c["field"]] for c in columns] for row in rows]
    return {"xlsx": to_xlsx, "csv": to_csv, "md": to_md}[fmt](headers, table, watermark or None), MEDIA[fmt]


def to_csv(headers, table, watermark) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(guard(h) for h in headers)
    writer.writerows([guard(c) for c in row] for row in table)
    if watermark:
        writer.writerow([guard(watermark)] + [""] * (len(headers) - 1))
    return out.getvalue().encode("utf-8-sig")  # the BOM makes Excel read Gujarati and Hindi as UTF-8


def md_cell(value) -> str:
    return re.sub(r"\r\n|\r|\n", "<br>", str(value).replace("\\", "\\\\").replace("|", "\\|"))


def to_md(headers, table, watermark) -> bytes:
    if not headers:
        return b""
    line = lambda cells: "| " + " | ".join(cells) + " |"  # noqa: E731
    lines = [line(map(md_cell, headers)), line("---" for _ in headers), *(line(map(md_cell, row)) for row in table)]
    if watermark:
        lines += ["", " ".join(watermark.split())]
    return ("\n".join(lines) + "\n").encode("utf-8")


def to_xlsx(headers, table, watermark) -> bytes:
    clean = lambda v: ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v  # noqa: E731
    headers, table = [clean(h) for h in headers], [[clean(c) for c in row] for row in table]
    if any(isinstance(c, str) and len(c) > MAX_CELL for row in [headers, *table] for c in row):
        raise RenderError("cell_too_long", f"a cell is longer than {MAX_CELL} characters, the most Excel can hold")
    wb = Workbook(write_only=True)  # streams rows out: no cell objects are kept, so a 50,000-row sheet stays cheap
    ws = wb.create_sheet("Data")
    ws.freeze_panes = "A3" if watermark else "A2"
    for i in range(len(headers)):  # width from the longest line of the header or any cell
        longest = max((len(line) for r in [headers, *table] for line in str(r[i]).split("\n")), default=0)
        ws.column_dimensions[get_column_letter(i + 1)].width = min(MAX_WIDTH, max(8, longest + 2))

    def cell(value, font=None):
        c = WriteOnlyCell(ws, value=guard(value) if value != "" else None)
        if isinstance(c.value, str):
            c.data_type, c.number_format = "s", "@"  # text, exactly as given
        if font:
            c.font = font
        return c

    if watermark:
        ws.append([cell(clean(watermark), Font(bold=True, italic=True))])
    ws.append([cell(h, Font(bold=True)) for h in headers])
    for row in table:
        ws.append([cell(v) for v in row])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
