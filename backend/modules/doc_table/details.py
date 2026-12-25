"""Customer details: every line the table did not use, as {label, value, place}. Pure logic, geometry and punctuation only.

 1. Candidates are the lines of all pages except those the table consumed (its header lines, repeated headers, kept lines).
 2. Once per document: a candidate whose shape (cell texts, casefolded, digit runs -> '#') appeared on an earlier page
    is dropped ("Page 2 of 7" after "Page 1 of 7"). The same shape twice on one page is kept twice.
 3. Slack: on a page a candidate is merged into the previous one when their centres are within PAIR_TOL x the page's text
    height and their x ranges do not overlap, so a value printed a few points off its label's line still pairs, while
    two stacked lines (address line 1 and 2) stay apart.
 4. A colon is a separator when it ends or starts a cell, or when the nearest non-space character to its left is not a
    digit and whitespace or the cell end follows (10:30 and https:// are not). Separators are dropped.
 5. Pairing: a piece of text followed by a separator is a label; the pieces after it up to the next label are its value
    (joined by one space). Pieces before the first label form one label-only detail. Without a separator, a line of
    exactly two cells is one (label, value) pair; any other line is one label-only detail (cells joined by one space).
 6. Continuation, checked first: a line that starts at or right of the previous detail's value (less CELL_GAP x height),
    right of its label, on the same page and side of the table, up to WRAP x height below it, and follows a detail that
    has a value, is appended to that value with one space, colons and all (a second address line).
 7. place is "before" for lines above the table's first header line, else "after"; all "before" when there is no table.
Values are exactly as read; nothing is converted.
"""
import re

from .service import CELL_GAP, WRAP, Cell, Line, key

PAIR_TOL = 0.8  # of the page's text height: how far two lines' centres may sit and still be one printed line


def _is_separator(text: str, i: int) -> bool:
    before, after = text[:i].rstrip(), text[i + 1:]
    return not before or not after.strip() or (not before[-1].isdigit() and after[0].isspace())


def _tokens(cell: Cell) -> list[tuple[str, float, float] | None]:
    """The cell split at its separators: (text, x0, x1) pieces (x estimated by character position), None per separator."""
    text, out, start = cell.text, [], 0
    width = (cell.x1 - cell.x0) / max(len(text), 1)

    def piece(a: int, b: int) -> None:
        if text[a:b].strip():
            out.append((text[a:b].strip(), cell.x0 + width * a, cell.x0 + width * b))
    for i, ch in enumerate(text):
        if ch == ":" and _is_separator(text, i):
            piece(start, i)
            out.append(None)
            start = i + 1
    piece(start, len(text))
    return out


def _pairs(cells: list[Cell]) -> list[tuple[str, str, float | None, float | None]]:
    """(label, value, value x0, label x1) per pair of one merged line; the x are None for a label-only detail."""
    cells = sorted(cells, key=lambda c: (c.x0, c.x1))
    whole = " ".join(c.text for c in cells)
    tokens = [t for c in cells for t in _tokens(c)]
    if None not in tokens:
        return [(cells[0].text, cells[1].text, cells[1].x0, cells[0].x1)] if len(cells) == 2 else [(whole, "", None, None)]
    before: list[str] = []
    labels: list[list] = []  # [label, label x1, value pieces, value x0]
    for n, t in enumerate(tokens):
        if t is None:
            continue
        if n + 1 < len(tokens) and tokens[n + 1] is None:
            labels.append([t[0], t[2], [], None])
        elif labels:
            labels[-1][3] = t[1] if not labels[-1][2] else labels[-1][3]
            labels[-1][2].append(t[0])
        else:
            before.append(t[0])
    out = [(" ".join(before), "", None, None)] if before else []
    out += [(label, " ".join(value), vx0, lx1) for label, lx1, value, vx0 in labels]
    return out or [(whole, "", None, None)]


def split_pairs(cells: list[Cell]) -> list[tuple[str, str]]:
    """One merged printed line as (label, value) pairs; a line with no pair is [(whole text, "")]."""
    return [(label, value) for label, value, _, _ in _pairs(cells)]


def _shape(line: Line) -> str:
    return re.sub(r"\d+", "#", "|".join(key(line)))


def _overlap(a: list[Cell], b: list[Cell]) -> bool:
    return any(c.x0 < d.x1 and d.x0 < c.x1 for c in a for d in b)


def find_details(pages: list[tuple[list[Line], float]], used: set[tuple[int, int]],
                 header_at: tuple[int, int] | None) -> list[dict]:
    """[{label, value, place}] in page order, top to bottom. `used` is the (page, line) pairs the table consumed."""
    out: list[dict] = []
    seen: set[str] = set()  # shapes printed on earlier pages
    last = None  # (page, place, y, value x0, label x1, detail) of the previous detail's line
    for p, (lines, height) in enumerate(pages):
        merged: list[tuple[int, list[Cell], list[float]]] = []  # (first line index, cells, centres)
        shapes, prev_y = set(), None
        for i, line in enumerate(lines):
            if (p, i) in used or _shape(line) in seen:
                continue
            shapes.add(_shape(line))
            if merged and abs(line[0].y - prev_y) <= PAIR_TOL * height and not _overlap(merged[-1][1], line):
                merged[-1][1].extend(line)
                merged[-1][2].append(line[0].y)
            else:
                merged.append((i, list(line), [line[0].y]))
            prev_y = line[0].y
        seen |= shapes
        for i, cells, ys in merged:
            cells.sort(key=lambda c: (c.x0, c.x1))
            y = sum(ys) / len(ys)
            place = "before" if header_at is None or (p, i) < header_at else "after"
            if (last and last[:2] == (p, place) and last[5]["value"] and 0 < y - last[2] <= WRAP * height
                    and cells[0].x0 >= last[3] - CELL_GAP * height and cells[0].x0 > last[4]):
                last[5]["value"] += " " + " ".join(c.text for c in cells)
                last = (p, place, y, last[3], last[4], last[5])
                continue
            for label, value, vx0, lx1 in _pairs(cells):
                detail = {"label": label, "value": value, "place": place}
                out.append(detail)
                last = (p, place, y, vx0, lx1, detail)
    return out
