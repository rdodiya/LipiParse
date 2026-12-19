"""The generic validation rules: pure functions, rows in, checks out. A bank or GST module adds its own rules the same way.

Every rule is reported every time, so the UI can show passes:
  - all rows fine: one entry, id `<rule>`, ok true, no `row`;
  - failing: one entry per offending row, id `<rule>-<row number from 1>` (the UI keys its list by id), ok false,
    `row` (0-based) and `field` (the cell to ring).
Messages hold counts and row numbers only, never cell content.
"""
from .schemas import Column, Row

def plural(n: int) -> str:
    return f"{n} cell{'s' * (n != 1)}"


def empty_table(columns: list[Column], rows: list[Row]) -> list[dict]:
    if rows:
        return [{"id": "empty_table", "ok": True, "message": f"The table has {len(rows)} row{'s' * (len(rows) != 1)}."}]
    return [{"id": "empty_table", "ok": False, "message": "The table has no rows."}]


def ragged_row(columns: list[Column], rows: list[Row]) -> list[dict]:
    """A row whose cells are not exactly the header's columns: a cell missing, or one that belongs to no column."""
    fields = [c.field for c in columns]
    failed = []
    for i, row in enumerate(rows):
        missing = [f for f in fields if f not in row]
        if missing or len(row) != len(fields):
            message = (f"Row {i + 1} has {plural(len(row))}, the header has {len(fields)}." if len(row) != len(fields)
                       else f"Row {i + 1} has cells that do not match the header.")
            failed.append({"id": f"ragged_row-{i + 1}", "ok": False, "message": message, "row": i,
                           "field": (missing or fields or [None])[0]})
    return failed or [{"id": "ragged_row", "ok": True, "message": "Every row has the same cells as the header."}]


def blank_row(columns: list[Column], rows: list[Row]) -> list[dict]:
    first = columns[0].field if columns else None
    failed = [{"id": f"blank_row-{i + 1}", "ok": False, "message": f"Row {i + 1} is blank.", "row": i, "field": first}
              for i, row in enumerate(rows) if all(v is None or (isinstance(v, str) and not v.strip()) for v in row.values())]
    return failed or [{"id": "blank_row", "ok": True, "message": "No row is blank."}]


RULES = (empty_table, ragged_row, blank_row)


def validate(columns: list[Column], rows: list[Row]) -> list[dict]:
    """All rules, in a fixed order. Pure and deterministic."""
    out = [c for rule in RULES for c in rule(columns, rows)]
    return [{k: v for k, v in c.items() if v is not None} for c in out]  # `field` is omitted when there is none
