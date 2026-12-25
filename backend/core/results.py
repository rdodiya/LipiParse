"""The result of a job: what `GET /jobs/{id}/result` returns (frontend/lib/results.ts `JobResult`).

Revision 1 is the pipeline's output and is never overwritten; an edit is a later revision (`PATCH /jobs/{id}/result`,
routes_results.py). `parse_edit` is the strict reader of that request's body.
"""
import json
import math
from dataclasses import asdict, dataclass, field

# Ceilings of one edit: the body, the rows, all cells together, one text cell.
MAX_BODY, MAX_ROWS, MAX_CELLS, MAX_CELL_CHARS = 10 * 1024 * 1024, 10_000, 200_000, 10_000


@dataclass
class JobResult:
    columns: list[dict]  # [{field, header}]
    rows: list[dict]  # {field: str | number | null}
    checks: list[dict]  # [{id, ok, message, row?, field?}]
    revision: int = 1
    edited_by_user: bool = False  # true from revision 2 (an edit)
    pages: int | None = field(default=None, compare=False)  # OCR page count, for policy usage; not stored or served
    details: list[dict] = field(default_factory=list)  # [{label, value, place}]: lines outside the table; stored in the body
    # [{page, format, data: bytes}] kept per document (the `images` table), never in the body or served here;
    # None means "leave the stored images alone".
    images: list[dict] | None = field(default=None, compare=False)

    def to_dict(self) -> dict:
        out = asdict(self)
        out.pop("pages")
        out.pop("images")
        return out


def _no_constant(name: str):
    raise ValueError(name)  # NaN, Infinity: not JSON


def parse_edit(raw: bytes | None, columns: list[dict]) -> tuple[int, list[dict]]:
    """`(base_revision, rows)` of a PATCH body `{"base_revision": int >= 1, "rows": [{field: str | number | null}]}`.

    Exactly those two keys (`columns` cannot be edited, so it is refused like any unknown key); a row has only fields
    that are columns of the revision (it may omit some: an OCR table can be ragged and restoring it must work); a cell is
    a string, a finite number (a whole number up to 2**53) or null. Raises ValueError with a message that never repeats what the client sent."""
    if raw is None or len(raw) > MAX_BODY:
        raise ValueError(f"The request is larger than {MAX_BODY // (1024 * 1024)} MB.")
    try:
        body = json.loads(raw, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        raise ValueError("The request is not valid JSON.")
    if not isinstance(body, dict) or set(body) != {"base_revision", "rows"}:
        raise ValueError("The request must be exactly {base_revision, rows}; columns cannot be edited.")
    base, rows = body["base_revision"], body["rows"]
    if type(base) is not int or base < 1:
        raise ValueError("base_revision must be a whole number from 1.")
    if not isinstance(rows, list):
        raise ValueError("rows must be a list.")
    if len(rows) > MAX_ROWS:
        raise ValueError(f"At most {MAX_ROWS} rows can be saved.")
    fields = {c["field"] for c in columns}
    cells = 0
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"Row {i} must be an object.")
        if not row.keys() <= fields:
            raise ValueError(f"Row {i} has a cell that is not one of the columns.")
        cells += len(row)
        if cells > MAX_CELLS:
            raise ValueError(f"At most {MAX_CELLS} cells can be saved.")
        for value in row.values():
            if value is None or (isinstance(value, str) and len(value) <= MAX_CELL_CHARS):
                continue
            if (type(value) is int and abs(value) <= 2**53) or (type(value) is float and math.isfinite(value)):  # 2**53: the browser's exact limit
                continue
            raise ValueError(f"Row {i} has a cell that is not text, a number or empty (or is longer than {MAX_CELL_CHARS} characters).")
    return base, rows
