"""Pure logic: no FastAPI, no HTTP. Two ledgers in, four lists and warnings out (PRD Task 15).

Matching (the key is date and signed amount; narration is shown, never part of the key):
 1. Rows whose date AND amount are equal are `matched`, counted: 3 rows of 500.00 on a day in one ledger against 2 in the
    other make 2 pairs and one `only_in_1`. Which rows pair when several share a key: greatest narration similarity
    first (difflib ratio of the normalised narrations), then the earlier row, so the result is deterministic.
 2. Rows left over with the same date and the same non-empty normalised narration but different amounts are
    `amount_differs`, paired in ledger order.
 3. Everything else is `only_in_1` / `only_in_2`. A row whose date or amount cannot be read with certainty is never
    matched and never differs; it lands here with its raw text, and a count (never the text) is in a warning.
Every list is in the order of the ledger it came from.

Amounts are `decimal.Decimal`, never float. Read: JSON numbers (through their shortest text, so 0.1 is 0.1), Indian or
Western grouping (`2,13,530.00`, `1,234,567.50`), `(980.50)`, `-980.50`, `980.50-`, `Dr`/`Cr` before or after
(`Dr` is negative, `Cr` positive, as debit and credit are in `debit`/`credit` rows: credit minus debit), a leading
`Rs.`, `INR` or the rupee sign, Gujarati and Devanagari digits. Refused (never guessed): a misplaced comma (`1,23,45`,
`1,5`), two sign marks (`(500) Dr`), exponents, 16 or more integer digits, more than 64 characters.

Dates: `dd/mm/yyyy`, `dd-mm-yyyy`, `dd.mm.yyyy` (day first, the Indian convention, also with a two-digit year = 20yy),
`dd-Mon-yyyy` / `7 April 2026`, ISO `yyyy-mm-dd`, an optional trailing time. Refused: no year (`28 Apr`), month 13 or an
impossible day (`04/13/2026` is not read as mm/dd), years before 1900, anything else.

Period warning (`period_mismatch`, at most one, reasons in its message): both ledgers declare a period and they do not
overlap or start or end more than PERIOD_TOLERANCE_DAYS apart; or a readable row date lies more than that many days
outside its own ledger's declared period. Ledgers without a declared period are not judged on it.
"""
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from difflib import SequenceMatcher
from pathlib import Path

import yaml

from .schemas import Manifest

MANIFEST_PATH = Path(__file__).with_name("manifest.yaml")

MAX_ROWS = 20_000  # per ledger: a 1 GB VM and a UI that lists every row
PERIOD_TOLERANCE_DAYS = 3
SIMILARITY_LIMIT = 2_500  # ponytail: groups of same-key rows larger than this (rows_1 * rows_2) pair in ledger order, not by similarity
AMOUNT_LIMIT = Decimal(10) ** 15


class CompareError(Exception):
    """A specific, non-retryable failure. `message` never contains document content."""

    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def load_manifest(path: Path = MANIFEST_PATH) -> Manifest:
    return Manifest(**yaml.safe_load(path.read_text(encoding="utf-8")))


# ---- reading text -------------------------------------------------------------------------------------------------------

def _plain(text: str) -> str:
    """NFKC (no-break spaces, full-width forms), every script's decimal digits as 0-9, minus-like dashes as '-'."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(str(d) if (d := unicodedata.decimal(c, None)) is not None else c for c in text)
    return text.translate({0x2212: "-", 0x2013: "-", 0x2014: "-"}).strip()


_CURRENCY = re.compile(r"(?i)^(?:\u20b9|rs\.?|inr)\s*")
_PREFIX_MARK = re.compile(r"(?i)^(dr|cr)\.?\s*(.*)$")
_SUFFIX_MARK = re.compile(r"(?i)^(.*?)\s*(dr|cr)\.?$")
_NUMBER = re.compile(r"(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3}|\d+)?(?:\.\d+)?")  # Western or Indian grouping, or none


def _amount_text(text: str) -> Decimal | None:
    t = _plain(text)
    if len(t) > 64:
        return None
    t = _CURRENCY.sub("", t, count=1).strip()
    negative, marks = False, 0
    for pattern, rest, mark in ((_PREFIX_MARK, 2, 1), (_SUFFIX_MARK, 1, 2)):
        if m := pattern.match(t):
            negative, marks, t = m.group(mark).lower() == "dr", marks + 1, m.group(rest).strip()
            break
    if t.startswith("(") and t.endswith(")"):
        negative, marks, t = True, marks + 1, t[1:-1].strip()
    elif t[:1] in ("+", "-"):
        negative, marks, t = t[0] == "-", marks + (t[0] == "-"), t[1:].strip()
    elif t.endswith("-"):
        negative, marks, t = True, marks + 1, t[:-1].strip()
    if marks > 1 or not any(c.isdigit() for c in t) or not _NUMBER.fullmatch(t):
        return None
    d = Decimal(t.replace(",", ""))
    return -d if negative else d


def parse_amount(value) -> Decimal | None:
    """The amount as an exact Decimal, or None when it cannot be read with certainty."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        if value != value or value in (float("inf"), float("-inf")):
            return None
        d = Decimal(str(value))
    elif isinstance(value, str):
        d = _amount_text(value)
    else:
        return None
    return d if d is not None and abs(d) < AMOUNT_LIMIT else None


def _blank(value) -> bool:
    return value is None or (isinstance(value, str) and value.strip().lower() in ("", "-", "\u2013", "\u2014", "nil"))


def signed_amount(row: dict) -> Decimal | None:
    """`amount` as read; else credit minus debit (each column holds a magnitude); None when nothing readable."""
    if not _blank(row.get("amount")):
        return parse_amount(row["amount"])
    if _blank(row.get("debit")) and _blank(row.get("credit")):
        return None
    total = Decimal(0)
    for key, sign in (("debit", -1), ("credit", 1)):
        if _blank(row.get(key)):
            continue
        d = parse_amount(row[key])
        if d is None:
            return None
        total += sign * abs(d)
    return total


_NAMES = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
_MONTH = {**{n[:3]: i for i, n in enumerate(_NAMES, 1)}, **{n: i for i, n in enumerate(_NAMES, 1)}, "sept": 9}
_ISO = re.compile(r"(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})")
_NUMERIC = re.compile(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4}|\d{2})")
_NAMED = re.compile(r"(\d{1,2})[ /\-.]*([a-z]{3,9})\.?[ /\-.,]*(\d{4}|\d{2})")
_TIME = re.compile(r"[ t]+\d{1,2}:\d{2}(?::\d{2})?(?:\s*[ap]m)?$")


def parse_date(text) -> date | None:
    """The date, or None when it is unreadable or ambiguous (see the module docstring)."""
    if not isinstance(text, str):
        return None
    t = _TIME.sub("", _plain(text).lower())
    if m := _ISO.fullmatch(t):
        y, mo, d = int(m[1]), int(m[2]), int(m[3])
    elif m := _NUMERIC.fullmatch(t):
        d, mo, y = int(m[1]), int(m[2]), int(m[3])
    elif (m := _NAMED.fullmatch(t)) and m[2] in _MONTH:
        d, mo, y = int(m[1]), _MONTH[m[2]], int(m[3])
    else:
        return None
    if y < 100:
        y += 2000
    if not 1900 <= y <= 2100:
        return None
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def norm_narration(text: str | None) -> str:
    """NFC, case-folded, whitespace collapsed: what 'the same narration' means."""
    nfc = unicodedata.normalize("NFC", text or "")
    return " ".join(unicodedata.normalize("NFC", nfc.casefold()).split())


# ---- matching -----------------------------------------------------------------------------------------------------------

@dataclass
class Entry:
    index: int
    row: dict
    day: date | None
    value: Decimal | None
    narr: str

    @property
    def readable(self) -> bool:
        return self.day is not None and self.value is not None

    def out(self) -> dict:
        return {**self.row, "date_iso": self.day.isoformat() if self.day else None,
                "amount_value": format(self.value, "f") if self.value is not None else None}


def entries(ledger: dict) -> list[Entry]:
    rows = ledger["rows"]
    if len(rows) > MAX_ROWS:
        raise CompareError("too_many_rows", f"A ledger can have at most {MAX_ROWS} rows.")
    return [Entry(i, r, parse_date(r.get("date")), signed_amount(r), norm_narration(r.get("narration"))) for i, r in enumerate(rows)]


def _similarity(a: Entry, b: Entry) -> float:
    return 1.0 if a.narr == b.narr else SequenceMatcher(None, a.narr, b.narr).ratio()


def pair_up(a: list[Entry], b: list[Entry]) -> list[tuple[Entry, Entry]]:
    """min(len(a), len(b)) pairs, the most alike narrations first, ties by ledger order."""
    if len(a) * len(b) > SIMILARITY_LIMIT:
        return list(zip(a, b))
    scored = sorted((-_similarity(x, y), x.index, y.index, x, y) for x in a for y in b)
    used_a, used_b, pairs = set(), set(), []
    for _, i, j, x, y in scored:
        if i not in used_a and j not in used_b:
            used_a.add(i), used_b.add(j), pairs.append((x, y))
    return pairs


def _groups(entries_1, entries_2, key):
    groups: dict = {}
    for side, es in enumerate((entries_1, entries_2)):
        for e in es:
            if (k := key(e)) is not None:
                groups.setdefault(k, ([], []))[side].append(e)
    return [g for g in groups.values() if g[0] and g[1]]


def _as_date(value) -> date:
    return value if isinstance(value, date) else date.fromisoformat(value)


def _period_reasons(ledger_1: dict, ledger_2: dict, e1: list[Entry], e2: list[Entry]) -> list[str]:
    tol = timedelta(days=PERIOD_TOLERANCE_DAYS)
    periods = [(_as_date(p["from"]), _as_date(p["to"])) if (p := ledger.get("period")) else None for ledger in (ledger_1, ledger_2)]
    reasons = []
    if periods[0] and periods[1]:
        (s1, t1), (s2, t2) = periods
        if t1 < s2 or t2 < s1:
            reasons.append("the two periods do not overlap")
        elif abs(s1 - s2) > tol or abs(t1 - t2) > tol:
            reasons.append(f"the periods start or end more than {PERIOD_TOLERANCE_DAYS} days apart")
    for n, period, es in ((1, periods[0], e1), (2, periods[1], e2)):
        if period and any(e.day and (e.day < period[0] - tol or e.day > period[1] + tol) for e in es):
            reasons.append(f"ledger {n} has dates outside its own period")
    return reasons


def compare(ledger_1: dict, ledger_2: dict) -> dict:
    """`{matched, only_in_1, only_in_2, amount_differs, warnings}`; rows come back as given plus `date_iso` and `amount_value`."""
    e1, e2 = entries(ledger_1), entries(ledger_2)
    pairs = [p for a, b in _groups(e1, e2, lambda e: (e.day, e.value) if e.readable else None) for p in pair_up(a, b)]
    used_1, used_2 = {a.index for a, _ in pairs}, {b.index for _, b in pairs}
    left_1, left_2 = [e for e in e1 if e.index not in used_1], [e for e in e2 if e.index not in used_2]
    differs = [p for a, b in _groups(left_1, left_2, lambda e: (e.day, e.narr) if e.readable and e.narr else None) for p in zip(a, b)]
    differ_1, differ_2 = {a.index for a, _ in differs}, {b.index for _, b in differs}

    def pairs_out(ps):
        return [{"ledger_1": a.out(), "ledger_2": b.out()} for a, b in sorted(ps, key=lambda p: p[0].index)]

    warnings = []
    if reasons := _period_reasons(ledger_1, ledger_2, e1, e2):
        warnings.append({"code": "period_mismatch", "message": "Check that these are the right ledgers: " + "; ".join(reasons) + "."})
    if unreadable := sum(not e.readable for e in e1 + e2):
        warnings.append({"code": "unreadable_rows", "message": f"{unreadable} row(s) have a date or amount that could not be read with certainty. "
                                                                "They are never matched and are listed under only in one ledger."})
    return {"matched": pairs_out(pairs),
            "only_in_1": [e.out() for e in left_1 if e.index not in differ_1],
            "only_in_2": [e.out() for e in left_2 if e.index not in differ_2],
            "amount_differs": pairs_out(differs), "warnings": warnings}
