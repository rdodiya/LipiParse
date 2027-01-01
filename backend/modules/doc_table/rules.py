"""The table and bank-statement validation rules: pure functions, rows in, checks out.

Every rule is reported every time (except `running_balance`, which runs only when a balance layout is unambiguously present),
so the UI can show passes:
  - all rows fine: one entry, id `<rule>`, ok true, no `row`;
  - failing: one entry per offending row, id `<rule>-<row number from 1>` (the UI keys its list by id), ok false,
    `row` (0-based) and `field` (the cell to ring).
Messages hold counts and row numbers only, never cell content.
"""
import re
from decimal import Decimal, InvalidOperation

from .schemas import Column, Row

GROUPED_AMOUNT_RE = re.compile(r"^(\d+|\d{1,3}(,\d{3})+|\d{1,2}(,\d{2})*,\d{3})(\.\d{1,2})?$")
COMMA_DECIMAL_RE = re.compile(r",\d{1,2}$|\.\d{3},")
CURRENCY_RE = re.compile(r"(?:[₹$£€¥]|\bRs\.?|\bINR\b)", re.IGNORECASE)
DR_CR_SUFFIX_RE = re.compile(r"\s*\(?(cr|dr)\.?\)?$", re.IGNORECASE)
EMPTY_FLOW_RE = re.compile(r"^(?:[-\u2013\u2014]|nil)?$", re.IGNORECASE)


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


def _read_decimal(cell) -> Decimal | str | None:
    """Parse a printed money value into an exact Decimal. Returns 'comma' on comma-decimal formats, None when uncertain."""
    if isinstance(cell, bool) or cell is None:
        return None
    if isinstance(cell, (int, float)):
        try:
            dec = Decimal(str(cell))
        except InvalidOperation:
            return None
        return dec if dec.is_finite() else None
    if not isinstance(cell, str):
        return None
    s = CURRENCY_RE.sub("", cell).replace("\u2212", "-").strip()
    if not s:
        return None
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
    if COMMA_DECIMAL_RE.search(s):
        return "comma"
    if not GROUPED_AMOUNT_RE.fullmatch(s) or marks > 1 or (marks and suffix_kind == "cr"):
        return None
    try:
        dec = Decimal(s.replace(",", ""))
    except InvalidOperation:
        return None
    return -dec if marks else dec


def _read_flow(cell, other: str) -> Decimal | str | None:
    """Read a debit or credit cell (blank / dash / nil is 0; opposite DR/CR suffix is unreadable)."""
    if cell is None or (isinstance(cell, str) and EMPTY_FLOW_RE.fullmatch(cell.strip())):
        return Decimal(0)
    if isinstance(cell, str) and re.search(rf"{other}\.?\)?$", cell.strip(), re.IGNORECASE):
        return None
    val = _read_decimal(cell)
    return abs(val) if isinstance(val, Decimal) else val


def _bank_layout(columns: list[Column]) -> dict | None:
    """Detect either (debit|withdrawal, credit|deposit, balance) or (amount, type, balance) column layouts."""
    found: dict[str, list[str]] = {"debit": [], "credit": [], "balance": [], "amount": [], "type": []}
    for col in columns:
        label = f"{col.field} {col.header}".lower().replace("_", " ")
        is_debit = bool(re.search(r"\b(debit|withdrawal|withdrawals)\b", label))
        is_credit = bool(re.search(r"\b(credit|deposit|deposits)\b", label))
        is_balance = "balance" in label
        is_amount = bool(re.search(r"\b(amount|amt)\b", label))
        is_type = bool(re.search(r"\btype\b", label))
        # A column mixing debit/credit or debit/balance is ambiguous.
        if sum((is_debit, is_credit, is_balance)) > 1:
            return None
        if is_debit:
            found["debit"].append(col.field)
        elif is_credit:
            found["credit"].append(col.field)
        elif is_balance:
            found["balance"].append(col.field)
        elif is_amount and not re.search(r"\b(date|dt|ref|chq|no|id)\b", label):
            found["amount"].append(col.field)
        elif is_type:
            found["type"].append(col.field)

    if len(found["balance"]) != 1:
        return None
    if len(found["debit"]) == 1 and len(found["credit"]) == 1:
        return {"kind": "dcb", "debit": found["debit"][0], "credit": found["credit"][0], "balance": found["balance"][0]}
    if len(found["amount"]) == 1 and len(found["type"]) == 1:
        return {"kind": "atb", "amount": found["amount"][0], "type": found["type"][0], "balance": found["balance"][0]}
    return None


def _row_flows(row: Row, layout: dict) -> tuple[Decimal | str | None, Decimal | str | None, Decimal | str | None]:
    bal = _read_decimal(row.get(layout["balance"]))
    if layout["kind"] == "dcb":
        return bal, _read_flow(row.get(layout["debit"]), "cr"), _read_flow(layout.get("credit") and row.get(layout["credit"]), "dr")
    amt = _read_decimal(row.get(layout["amount"]))
    kind = str(row.get(layout["type"]) or "").strip().lower().rstrip(".")
    if not isinstance(amt, Decimal):
        return bal, amt, amt
    if kind in ("dr", "debit", "d", "withdrawal"):
        return bal, abs(amt), Decimal(0)
    if kind in ("cr", "credit", "c", "deposit"):
        return bal, Decimal(0), abs(amt)
    return bal, None, None


def _cents(dec: Decimal) -> Decimal:
    return dec.quantize(Decimal("0.01"))


def running_balance(columns: list[Column], rows: list[Row]) -> list[dict]:
    """Verify running balance in time order (auto-detecting oldest-first vs newest-first) using exact Decimal arithmetic.

    Silent (returns []) when columns are not a bank balance layout, on comma-decimal statements, or when row direction is unclear.
    Messages hold row numbers and counts only, never cell content.
    """
    layout = _bank_layout(columns)
    if not layout or len(rows) < 2:
        return []
    parsed = [_row_flows(row, layout) for row in rows]
    if any(v == "comma" for triplet in parsed for v in triplet):
        return []
    lines = [
        (b, d, c) if isinstance(b, Decimal) and isinstance(d, Decimal) and isinstance(c, Decimal) else None
        for b, d, c in parsed
    ]

    def walk(seq: list[tuple[Decimal, Decimal, Decimal] | None]):
        bad: list[int] = []
        eligible = 0
        prev: Decimal | None = None
        alt: Decimal | None = None
        for k, item in enumerate(seq):
            if item is not None and prev is not None:
                b, d, c = item
                eligible += 1
                expected_prev = _cents(prev - d + c)
                expected_alt = _cents(alt - d + c) if alt is not None else None
                bal_cents = _cents(b)
                hit = bal_cents == expected_prev or (expected_alt is not None and bal_cents == expected_alt)
                if not hit:
                    bad.append(k)
                alt = None if hit else expected_prev
            else:
                alt = None
            prev = item[0] if item is not None else None
        return eligible, bad, eligible - len(bad)

    fwd_eligible, fwd_bad, fwd_ok = walk(lines)
    rev_eligible, rev_bad, rev_ok = walk(list(reversed(lines)))
    oldest_first = fwd_ok >= rev_ok
    eligible, bad, ok_count = (fwd_eligible, fwd_bad, fwd_ok) if oldest_first else (rev_eligible, rev_bad, rev_ok)
    if fwd_ok == rev_ok or eligible == 0 or ok_count * 2 < eligible:
        return []

    bad_rows = sorted(k if oldest_first else len(rows) - 1 - k for k in bad)
    checks = [
        {
            "id": f"balance-{row_idx + 1}",
            "ok": False,
            "row": row_idx,
            "field": layout["balance"],
            "message": f"Row {row_idx + 1}: running balance does not match the earlier balance, debit and credit.",
        }
        for row_idx in bad_rows
    ]
    checks.append({
        "id": "running_balance",
        "ok": not bad_rows,
        "message": f"Running balance: {ok_count} of {eligible} readable rows agree with the earlier balance.",
    })
    return checks


RULES = (empty_table, ragged_row, blank_row, running_balance)


def validate(columns: list[Column], rows: list[Row]) -> list[dict]:
    """All rules, in a fixed order. Pure and deterministic."""
    out = [c for rule in RULES for c in rule(columns, rows)]
    return [{k: v for k, v in c.items() if v is not None} for c in out]  # `field` is omitted when there is none
