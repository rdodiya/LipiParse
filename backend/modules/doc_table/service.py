"""Pure logic: no FastAPI, no HTTP. OCR output (text blocks with boxes) in, a table (columns and rows) out.

How a table is rebuilt (geometry only, so it is script-neutral: Gujarati, Hindi and English cells are never touched):
 1. Per page, blocks whose vertical centres lie within LINE_TOL x the median text height form one line. Vertical
    margin text (taller than wide) is skipped.
 2. In a line, blocks closer than CELL_GAP x text height are one cell ("UPI payment to X" arrives as words).
 3. Rows are lines with two or more cells, one of them an amount. The header is the text line (no digits) that heads the
    most rows with the most common cell count (or a date), so an address block or a summary box above the table is not
    taken for it; inside the rows a date line without amounts or a wrapped narration line does not end that run; a
    digit-free line just above or below it, not wholly right of its end (a margin note), is part of it (two-line headers). When no row has an amount, the
    header is the first line with at least as many cells as the most common multi-cell line.
    Lines above the header are dropped, and so are repeated headers (also one with the same cell count and first and last
    cell, 'Date | Transaction description | Amount' over a sub-table), a page's lines above a repeated header when no
    money row precedes it, and page furniture: a line printed at the same height on most pages (address block,
    "Page 2 of 15", an account number), and pages without a money row once the table has begun. The table ends at
    another text line after its last row (a fee summary, a second table). Under a page's last transaction (a dated line or a
    row with an amount the line above does not repeat), a line that starts in the first column or is more than WRAP x
    height below the line above it, and all lines after it, are not rows (a footer): they are details. In such a table
    (first column holds dates) an undated 'Total ...' line, section title or opening/closing balance line is a detail too.
 4. Columns are the horizontal bands where text lies in more than LOW of the table's rows, so left aligned text and
    right aligned numbers (whose left edges differ) land in the same band, and a summary or address line that crosses
    the gaps does not merge the columns. A header word over no band is a column of its own (a column empty in most
    rows); a headerless band holding a few non-amount tokens is not (they join the text column on its left). Each cell goes to the band it overlaps most; each header block too.
 5. Lines are gathered into rows (join_wrapped): a line with a date (first column) starts a row, and so does a dateless
    line with an amount (a second entry on the same day) unless it sits right by a row line it completes. Between two
    row lines the boundary is the widest vertical gap, so wrapped narrations join the right row whether cells are top,
    centre or bottom aligned.
Cell text is returned exactly as read; nothing is converted (2,13,530.00 stays a string). The rules live in rules.py.
"""
import math
import os
import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .schemas import MAX_BLOCKS, MAX_CELLS, Manifest, Ocr

MANIFEST_PATH = Path(__file__).with_name("manifest.yaml")

# Resource ceilings for a 1 GB VM, settings of the module's environment (deploy/modules/doc_table.conf). 50 pages of a
# dense statement are about 5,000 blocks (MAX_BLOCKS, schemas.py), an ordinary statement has under 15 columns, and
# 200,000 cells (MAX_CELLS, the most a saved edit may hold, core/results.py) is 4,000 rows of 50 columns.
MAX_COLUMNS = int(os.environ.get("DOC_TABLE_MAX_COLUMNS", 50))
LINE_TOL = 0.5  # of the median text height: how far a block's centre may sit from its line's
CELL_GAP = 0.5  # of the median text height: a narrower horizontal gap stays inside one cell (word spaces are ~0.3)
LOW = 0.15  # share of the table's lines that may cross a column gap (summary lines, addresses, prose)
STACKED = 1.4  # of the text height: a line without digits this close above or below the header is part of it
WRAP = 2.0  # of the text height: the most a wrapped line sits from the line it continues (centre to centre)
ROW = 1.0  # of the text height: the most an amount printed off its row's line sits from it
FURNITURE = 0.6  # share of the pages a line must repeat on, at the same height, to be page furniture
# An amount as printed: 2,13,530.00 / -1,200.00 / (980.50) / $310.45 / -R617.50 / R27 333.78 / .11 / 300.00 (Dr) /
# 118.00 DR / £13.53+ / 2023. Dates are not.
AMOUNT = re.compile(r"[-+(]?\s*(?:[$€£₹¥R]|rs\.?|inr)?\s*[-+]?(?:\d[\d,]*(?:\s\d{3})*(?:\.\d+)?|\.\d+)\)?"
                    r"(?:\s*\(?(?:cr|dr)\)?\.?)?[-+]?", re.I)


# A date as a row starts with it: 01/04/2026, 2026-04-01, 1 Apr 2026, Apr 1, 01-Apr.
_MONTH = r"(?<![a-z])(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
DATE = re.compile(rf"\W*(?:\d{{1,2}}[./-]\d{{1,2}}|\d{{4}}[./-]\d|\d{{1,2}}\W{{0,2}}{_MONTH}|{_MONTH}\W{{0,2}}\d{{1,2}})", re.I)


class ParseError(Exception):
    """A specific, non-retryable failure. `message` never contains document content."""

    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


@dataclass
class Cell:
    x0: float
    x1: float
    text: str
    y: float = 0.0  # the centre of its line
    parts: list[tuple[float, float, str]] = field(default_factory=list)  # the blocks it was joined from


Line = list[Cell]


def load_manifest(path: Path = MANIFEST_PATH) -> Manifest:
    return Manifest(**yaml.safe_load(path.read_text(encoding="utf-8")))


def page_lines(blocks) -> tuple[list[Line], float]:
    """One page's blocks as lines (top to bottom) of cells (left to right), and the page's median text height."""
    items = []  # (x0, x1, centre y, text)
    heights = []
    for b in blocks:
        text = b.text.strip()
        x0, y0, x1, y1 = b.bbox
        if text and not (len(text) > 2 and abs(y1 - y0) > 1.5 * abs(x1 - x0)):  # vertical margin text is no cell
            items.append((min(x0, x1), max(x0, x1), (y0 + y1) / 2, text))
            heights.append(abs(y1 - y0))
    height = statistics.median([h for h in heights if h > 0] or [10.0])
    items.sort(key=lambda i: (i[2], i[0]))
    groups: list[list[tuple]] = []
    for item in items:
        if groups and abs(item[2] - statistics.fmean(i[2] for i in groups[-1])) <= LINE_TOL * height:
            groups[-1].append(item)
        else:
            groups.append([item])
    lines = []
    for group in groups:
        y = statistics.fmean(i[2] for i in group)
        cells: Line = []
        for x0, x1, _, text in sorted(group, key=lambda i: (i[0], i[1])):
            if cells and x0 - cells[-1].x1 < CELL_GAP * height:
                cells[-1].x1, cells[-1].text = max(cells[-1].x1, x1), f"{cells[-1].text} {text}"
                cells[-1].parts.append((x0, x1, text))
            else:
                cells.append(Cell(x0, x1, text, y, [(x0, x1, text)]))
        lines.append(cells)
    return lines, height


def key(line: Line) -> list[str]:
    """What a repeated header is compared by: its cell texts, ignoring case and spacing."""
    return [" ".join(c.text.casefold().split()) for c in line]


def is_amount(text: str) -> bool:
    return bool(AMOUNT.fullmatch(text.strip()))


def is_row(line: Line) -> bool:
    """A table row: two or more cells, one of them an amount."""
    return len(line) >= 2 and any(is_amount(c.text) for c in line)


def is_text(line: Line) -> bool:
    """A header-like line: two or more cells and no digit at all."""
    return len(line) >= 2 and not any(ch.isdigit() for c in line for ch in c.text)


def has_money(line: Line) -> bool:
    """A line with a money amount (1,250.00, not an account number or a page number)."""
    return any(is_amount(c.text) and re.search(r"[.,]\d", c.text) for c in line)


def starts_dated(line: Line) -> bool:
    """A line whose first cell starts with a date: a transaction's line, even when its amounts print on another line."""
    return bool(DATE.match(line[0].text))


BALANCE_LINE = r"(?:opening|closing|beginning|ending|previous|balance)\b"  # a line's first words: a balance, no transaction


def is_date_cell(c: Cell) -> bool:
    return bool(DATE.match(c.text)) and len(c.text) <= 24


def not_a_transaction(line: Line, end: float, below: Line | None = None) -> bool:
    """In a table whose first column (left of x = `end`) holds dates: a line with no date there that is a 'Total ...' line,
    or one that starts in the first column and is a section title (no amount, and no amount line under it that it goes
    with) or an opening/closing balance line. `below` is the next line on the page."""
    lead = line[0].x0 < end
    goes_on = (below is not None and is_row(below) and not DATE.match(below[0].text)  # 'MAY 2 narration', amounts on the next line
               and not re.match(rf"total\b|{BALANCE_LINE}", below[0].text, re.I))
    return not any(DATE.match(c.text) for c in line if c.x0 < end) and bool(  # (a date run into its narration is a date too)
        re.match(r"total\b", line[0].text, re.I)
        or (lead and (not any(is_amount(c.text) for c in line) and not goes_on or re.match(BALANCE_LINE, line[0].text, re.I))))


def wrapped(line: Line, above: Line | None, head: Line | None, height: float) -> bool:
    """A line right under a row (within WRAP x the text height) that starts past the first column (right of the
    header's first cell) is that row's narration going on, not a header or a label."""
    return (above is not None and head is not None and is_row(above) and line[0].y - above[0].y <= WRAP * height
            and line[0].x0 >= head[0].x1)


def bands(spans: list[tuple[float, float]], gap: float, low: int = 0) -> list[tuple[float, float]]:
    """The x ranges covered by more than `low` of the spans; a stretch of at least `gap` covered by `low` or fewer
    separates two of them (a column boundary)."""
    delta: Counter = Counter()
    for x0, x1 in spans:
        delta[x0] += 1
        delta[x1] -= 1
    points = sorted(delta)
    out: list[list[float]] = []
    cover = 0
    for a, b in zip(points, points[1:]):
        cover += delta[a]
        if cover > low:
            if out and a - out[-1][1] < gap:
                out[-1][1] = b
            else:
                out.append([a, b])
    return [(a, b) for a, b in out]


def band_of(x0: float, x1: float, bs: list[tuple[float, float]]) -> int:
    """The band the span overlaps most (when none does, the closest one); the first on a tie, so output is stable."""
    def score(i: int) -> tuple[float, float]:
        b0, b1 = bs[i]
        return min(x1, b1) - max(x0, b0), -abs((x0 + x1 - b0 - b1) / 2)
    return max(range(len(bs)), key=score)


def field_ids(headers: list[str]) -> list[str]:
    """snake_case ids from the Latin letters and digits of each header; `column_<n>` when it has none (Gujarati, Hindi,
    blank); `_2`, `_3` on repeats. Ids are stable for the same headers and never contain document text beyond that."""
    seen: set[str] = set()
    out = []
    for n, header in enumerate(headers, 1):
        base = re.sub(r"[^a-z0-9]+", "_", header.casefold()).strip("_") or f"column_{n}"
        field_, k = base, 2
        while field_ in seen:
            field_, k = f"{base}_{k}", k + 1
        seen.add(field_)
        out.append(field_)
    return out


def most_common(lines: list[Line]) -> int:
    counts = Counter(len(line) for line in lines)
    return max(counts, key=lambda n: (counts[n], n))  # the larger on a tie


def find_header(pages: list[tuple[list[Line], float]]) -> tuple[int, int] | None:
    """(page, line) of the header, or None when no line has two cells."""
    multi = [(p, i) for p, (lines, _) in enumerate(pages) for i, line in enumerate(lines) if len(line) >= 2]
    if not multi:
        return None
    rows = [pages[p][0][i] for p, i in multi if is_row(pages[p][0][i])]
    if rows:
        # Each full row (or dated row: a transaction leaves its debit or credit cell empty) counts for the nearest text
        # line above it, until a line that is neither text nor a row (an address line) cuts the run; once a row has come,
        # a dated line does not (a transaction whose amounts print on a later line), and a text line right under a row,
        # past the first column, is its wrapped narration. A repeated header adds up. The text line over the most rows
        # is the header.
        typical = most_common(rows)
        first: dict[tuple[str, ...], tuple[int, int]] = {}
        owned: Counter = Counter()
        current, head, begun = None, None, False  # begun: a row came under the current text line
        for p, (lines, height) in enumerate(pages):
            for i, line in enumerate(lines):
                if is_text(line):
                    if not wrapped(line, lines[i - 1] if i else None, head, height):
                        current, head, begun = tuple(key(line)), line, False
                        first.setdefault(current, (p, i))
                elif is_row(line):
                    begun = True
                    if current is not None and (len(line) >= typical or starts_dated(line)):
                        owned[current] += 1
                elif len(line) >= 2 and not (begun and starts_dated(line)):
                    current, head = None, None
        if owned:
            return first[max(owned, key=lambda k: (owned[k], [-n for n in first[k]]))]
    typical = most_common([pages[p][0][i] for p, i in multi])
    return next((p, i) for p, i in multi if len(pages[p][0][i]) >= typical)


def parse(ocr: Ocr) -> tuple[list[dict], list[dict], list[dict]]:
    """OCR pages -> (columns [{field, header}], rows [{field: str}], details [{label, value, place}]). No table found ->
    ([], [], the details of the whole file). The lines outside the table are split in details.py."""
    from . import details  # here, not on top: details.py imports this module's constants
    if sum(len(p.blocks) for p in ocr.pages) > MAX_BLOCKS:
        raise ParseError("too_many_blocks", f"the OCR output has more than {MAX_BLOCKS} text blocks", 422)
    pages = [page_lines(p.blocks) for p in sorted(ocr.pages, key=lambda p: p.page)]
    pages = [(lines, h) for lines, h in pages if lines]
    found = find_header(pages)
    if found is None:
        return [], [], details.find_details(pages, set(), None)
    hp, hi = found
    lines, height = pages[hp]
    header_key = key(lines[hi])
    heads = [lines[hi]]

    def stacked(j: int) -> bool:  # a line without digits just above or below the header is part of it
        return 0 <= j < len(lines) and abs(lines[j][0].y - lines[hi][0].y) <= STACKED * height and not any(
            ch.isdigit() for c in lines[j] for ch in c.text) and any(
            c.x0 < lines[hi][-1].x1 for c in lines[j])  # a line wholly right of the header's end is a margin note, no column
    first_head = hi
    if stacked(hi - 1):
        heads.insert(0, lines[hi - 1])  # "Deposits/" over "Additions", "Ref/Cheque" over "No."
        first_head = hi - 1
    if stacked(hi + 1):
        heads.append(lines[hi + 1])  # "Init." over "Br"
    head_keys = [key(line) for line in heads]

    def is_head(line: Line) -> bool:  # the header again, as printed over a sub-table (its middle words may differ)
        k = key(line)
        return k == header_key or (is_text(line) and len(k) == len(header_key) and k[0] == header_key[0] and k[-1] == header_key[-1])
    # (page, line) of every line the table uses, for the details: its header lines and their repeats, then the kept lines
    consumed = {(p, i) for p in range(hp, len(pages)) for i, line in enumerate(pages[p][0]) if key(line) in head_keys or is_head(line)}

    # Page furniture: a line printed at the same height on most pages, word for word ("Account Number: 0006950122"),
    # or digits aside when it has no money amount ("Page 2 of 5"; a row's 1,250.00 makes it unlike any other page's).
    def shape(line: Line) -> str:
        return re.sub(r"\d+", "#", "|".join(key(line)))
    where: defaultdict[str, list[tuple[int, float]]] = defaultdict(list)
    for p, (lines, _) in enumerate(pages):
        for line in lines:
            where["|".join(key(line))].append((p, line[0].y))
            where[shape(line)].append((p, line[0].y))
    need = max(2, math.ceil(FURNITURE * len(pages)))

    def furniture(p: int, line: Line) -> bool:
        def repeats(k: str) -> bool:
            return len({q for q, y in where[k] if abs(y - line[0].y) <= LINE_TOL * pages[p][1]}) >= need
        return repeats("|".join(key(line))) or (not has_money(line) and repeats(shape(line)))

    # Rows under the header (or a repeat of it), up to another text line (the header of another table), shape the
    # columns; whatever follows the last of them under another header is not part of the table.
    marked: list[tuple[int, int, Line, bool]] = []  # (page, line index, line, still under the header)
    under = True
    for p in range(hp, len(pages)):
        lines = pages[p][0]
        start = hi + 1 if p == hp else 0
        repeat = next((i for i, line in enumerate(lines) if is_head(line)), None) if p > hp else None
        if repeat is not None and not any(is_row(line) and has_money(line) for line in lines[:repeat]):
            start, under = repeat + 1, True  # a repeated header: the page's title lines above it go too
        page = []
        for i, line in enumerate(lines[start:], start):
            if is_head(line):
                under = True
            elif key(line) not in head_keys and not furniture(p, line):
                # a text line above a page's first row is a page heading (a logo read differently), not another table;
                # nor is one right under a row (its wrapped narration)
                under = under and not (is_text(line) and any(is_row(prior) for _, _, prior, _ in page)
                                       and not wrapped(line, page[-1][2], pages[hp][0][hi], pages[p][1]))
                page.append((p, i, line, under))
        if any(is_row(line) and has_money(line) for _, _, line, _ in page) or not any(is_row(line) for _, _, line, _ in marked):
            marked += page  # a page without a single row (terms, a fee summary) once the table has begun is not part of it
    owned = [line for _, _, line, mine in marked if mine and is_row(line)]
    last = max((k for k, (_, _, line, mine) in enumerate(marked) if mine and is_row(line)), default=len(marked))
    end = next((k for k in range(last, len(marked)) if not marked[k][3]), len(marked))
    kept = [(p, line) for p, _, line, _ in marked[:end]]
    kept_at = [(p, i) for p, i, _, _ in marked[:end]]

    median_height = statistics.median(h for _, h in pages)
    gap = CELL_GAP * median_height
    body = owned or [line for _, line in kept if is_row(line)] or [line for _, line in kept if len(line) >= 2]
    dates = [line[0] for line in body if is_date_cell(line[0])]
    if dates and 3 * len(dates) >= len(body):  # mostly dated: summary boxes and totals must not merge the columns
        body = [line for line in body if not not_a_transaction(line, max(c.x1 for c in dates))] or body
    bs = bands([(c.x0, c.x1) for line in body for c in line], gap, int(LOW * len(body)))
    head_parts = [part for line in heads for c in line for part in c.parts]
    lone = [(x0, x1) for x0, x1, _ in head_parts if not any(x0 < b1 and x1 > b0 for b0, b1 in bs)]
    bs = sorted(bs + bands(lone, gap))
    if not bs:
        return [], [], details.find_details(pages, set(), None)
    # Checked before any row is built: a page of widely spaced words makes a column of each, and every row then gets a cell for
    # each of them.
    if len(bs) > MAX_COLUMNS:
        raise ParseError("table_too_wide", f"This file's table has more than {MAX_COLUMNS} columns, which is more than can be read. "
                                           "Upload a cleaner copy, or split the document.", 422)

    # Text under a page's last transaction that is not a wrapped line of it (a footer) is not a row: a detail.
    def first_column(line: Line) -> list[Cell]:
        return [c for c in line if c.x0 < bs[0][1]]  # starts in the first column (however far it runs on)

    def dated(line: Line) -> bool:
        return any(is_date_cell(c) for c in first_column(line))
    if any(dated(line) for _, line in kept):  # a table whose first column holds dates; other tables are left as they are
        # a section title (starts in the first column, no date, no amount) or a 'Total ...' line is not a transaction
        drop = {k for k, (p, line) in enumerate(kept)
                if not_a_transaction(line, bs[0][1], kept[k + 1][1] if k + 1 < len(kept) and kept[k + 1][0] == p else None)}
        junk = set(drop)
        for p in {p for p, _ in kept}:
            all_ks = [k for k, (q, _) in enumerate(kept) if q == p]
            ks = [k for k in all_ks if k not in junk]
            if not ks:
                continue
            # A row line that only repeats the amounts of the line above it (a text layer that prints the running balance down
            # the whole page) does not hold the tail open; a dated line or a row with a new amount does.
            def fresh(j: int) -> bool:
                line, above = kept[ks[j]][1], {c.text for c in kept[ks[j - 1]][1]} if j else set()
                return dated(line) or (is_row(line) and not all(c.text in above for c in line if is_amount(c.text)))
            tail = ks[max((j for j in range(len(ks)) if fresh(j)), default=len(ks) - 1)]
            prev, stop = kept[tail][1][0].y, False
            for k in (k for k in all_ks if k > tail):
                line = kept[k][1]
                stop = stop or bool(first_column(line)) or line[0].y - prev > WRAP * median_height
                if stop:
                    drop.add(k)
                elif k not in junk:
                    prev = line[0].y
        kept, kept_at = [x for k, x in enumerate(kept) if k not in drop], [x for k, x in enumerate(kept_at) if k not in drop]
    consumed |= set(kept_at)

    headers = [""] * len(bs)
    for x0, x1, text in head_parts:
        i = band_of(x0, x1, bs)
        headers[i] = f"{headers[i]} {text}" if headers[i] else text

    if len(kept) * len(bs) > MAX_CELLS:
        raise ParseError("table_too_large", f"This file's table would have more than {MAX_CELLS:,} cells, which is more than can be read. "
                                            "Split the document into smaller parts.", 422)
    table = []
    for _, line in kept:
        cells = [""] * len(bs)
        for c in line:
            i = band_of(c.x0, c.x1, bs)
            cells[i] = f"{cells[i]} {c.text}" if cells[i] else c.text
        table.append(cells)
    # A headerless band holding a few non-amount tokens (a 'CO' drifting right of a narration) is no column: they join the
    # text column on their left.
    def mostly_amounts(i: int) -> bool:
        return 2 * sum(is_amount(r[i]) for r in table if r[i]) > sum(bool(r[i]) for r in table)
    for i in range(1, len(bs)):
        vals = [r[i] for r in table if r[i]]
        left = max((j for j in range(i) if headers[j] or any(r[j] for r in table)), default=None)
        if (vals and not headers[i] and 4 * len(vals) <= len(table) and not any(map(is_amount, vals))
                and left is not None and not mostly_amounts(left)):
            for r in table:
                r[left], r[i] = f"{r[left]} {r[i]}".strip(), ""
    used = [i for i in range(len(bs)) if headers[i] or any(r[i] for r in table)]  # a band no cell went to is no column
    headers, table = [headers[i] for i in used], [[r[i] for i in used] for r in table]
    fields = field_ids(headers)
    columns = [{"field": f, "header": h} for f, h in zip(fields, headers)]
    rows = join_wrapped(table, [(p, line[0].y) for p, line in kept], median_height)
    return columns, [dict(zip(fields, cells)) for cells in rows], details.find_details(pages, consumed, (hp, first_head))


def join_wrapped(table: list[list[str]], where: list[tuple[int, float]], height: float) -> list[list[str]]:
    """Gather the lines of each row. A line with text in the first column starts a row. A line with an amount joins a
    row line within ROW x the text height whose amount cells it does not overwrite (an amount printed a little above
    the date line), or a row line within WRAP whose amounts it repeats and whose cells it only continues (a text layer
    repeating the balance on a wrapped line, never a 'Subtotal' label over the same figure); otherwise it starts a row (a second entry on the same date). Between two
    row lines on a page the boundary is the widest gap between consecutive lines, so a wrapped narration joins its row
    whether cells are top, centre or bottom aligned; at equal widths it goes the way most lines clearly go, else up.
    Lines before a page's first row line or after its last join it while each gap is within WRAP x the text height.
    `where` is (page, y) per line; cells are joined top to bottom, a '-' gives way to a value."""
    amounts = [i for i in range(1, len(table[0]) if table else 0) if (vals := [r[i] for r in table if r[i]])
               and 2 * sum(map(is_amount, vals)) > len(vals)]

    def filled(k: int) -> set[int]:  # amount cells holding a value ('-' marks an empty cell)
        return {i for i in amounts if any(ch.isdigit() for ch in table[k][i])}

    def distance(a: int, b: int) -> float:
        return abs(where[a][1] - where[b][1]) if where[a][0] == where[b][0] else math.inf

    def nearest(k: int, starts: list[int], reach: float, lean: int) -> int | None:
        above = max((a for a in starts if a < k and distance(a, k) <= reach), default=None)
        below = min((b for b in starts if b > k and distance(b, k) <= reach), default=None)
        if above is None or below is None:
            return above if below is None else below
        gap = distance(above, k) - distance(below, k)
        return below if gap > 0.15 * height or (gap >= -0.15 * height and lean > 0) else above

    n = len(table)
    dated = [k for k, r in enumerate(table) if r[0]]
    loose = [k for k in range(n) if not table[k][0]]
    lean = 0  # > 0: wrapped lines sit with the row below them
    for k in loose:
        above = max((a for a in dated if a < k and distance(a, k) <= WRAP * height), default=None)
        below = min((b for b in dated if b > k and distance(b, k) <= WRAP * height), default=None)
        if above is not None and below is not None and not filled(k):
            gap = distance(above, k) - distance(below, k)
            lean += (gap > 0.15 * height) - (gap < -0.15 * height)
    # columns holding figures on the dated rows (the lines that start a row), so total labels under them don't hide that
    figures = [i for i in range(1, len(table[0]) if table else 0) if (vals := [table[r][i] for r in dated if table[r][i]])
               and 2 * sum(map(is_amount, vals)) > len(vals)]
    owner: dict[int, int] = {}
    starts = set(dated)
    for k in loose:
        if filled(k):
            t = nearest(k, dated, ROW * height, lean)
            # a wrapped line that repeats its row's amounts (a hidden balance in the text layer) and only continues
            # cells the row has is not a row; a label in an amount column ('Subtotal' over its amount) is a total line
            # that happens to print the same figure as the line above, so it is
            labelled = any(any(ch.isalpha() for ch in table[k][i]) and not is_amount(table[k][i]) for i in figures)
            same = [r for r in (max((a for a in starts if a < k), default=None), min((b for b in dated if b > k), default=None))
                    if r is not None and distance(r, k) <= WRAP * height and not labelled
                    and all(table[k][i] == table[r][i] for i in filled(k))
                    and all(table[r][i] for i, cell in enumerate(table[k]) if cell and i not in amounts)]
            if t is not None and not filled(k) & filled(t):
                owner[k] = t
            elif k - 1 in dated and not filled(k - 1) and distance(k - 1, k) <= WRAP * height:
                owner[k] = k - 1  # the figures of the dated line right above, which has none: one transaction
            elif same:
                owner[k] = min(same, key=lambda r: distance(r, k))
            else:
                starts.add(k)
    # Between two row lines on a page the row boundary is the widest gap between consecutive lines (at about equal
    # widths: the first if lines go with the row below, else the last); lines above it belong to the upper row.
    ordered = sorted(starts)
    for a, b in zip(ordered, ordered[1:]):
        if distance(a, b) == math.inf or b == a + 1:
            continue
        gaps = [distance(j, j + 1) for j in range(a, b)]
        wide = [j for j, g in zip(range(a, b), gaps) if g >= max(gaps) - 0.05 * height]
        cut = wide[0] if lean > 0 else wide[-1]
        for k in range(a + 1, b):
            if k not in owner:
                owner[k] = a if k <= cut else b
    # Lines before a page's first row line or after its last one join it while the gaps stay within WRAP x the height.
    for k in reversed(range(n)):
        if (k not in starts and k not in owner and k + 1 < n and (k + 1 in starts or k + 1 in owner)
                and distance(k, k + 1) <= WRAP * height):
            owner[k] = owner.get(k + 1, k + 1)
    for k in range(n):
        if k not in starts and k not in owner:
            if k and distance(k - 1, k) <= WRAP * height:
                owner[k] = owner.get(k - 1, k - 1)
            else:
                starts.add(k)

    def join(a: str, b: str) -> str:
        if not any(ch.isalnum() for ch in a):
            return b or a
        if not any(ch.isalnum() for ch in b) or b == a and is_amount(a):
            return a
        return f"{a} {b}"
    out: dict[int, list[str]] = {}
    for k in range(len(table)):
        t = owner.get(k, k)
        out[t] = [join(x, y) for x, y in zip(out[t], table[k])] if t in out else list(table[k])
    return [out[k] for k in sorted(out)]
