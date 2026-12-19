"""Pure logic: no FastAPI, no HTTP. OCR output (text blocks with boxes) in, a table (columns and rows) out.

How a table is rebuilt (geometry only, so it is script-neutral: Gujarati, Hindi and English cells are never touched):
 1. Per page, blocks whose vertical centres lie within LINE_TOL x the median text height form one line.
 2. In a line, blocks closer than CELL_GAP x text height are one cell ("UPI payment to X" arrives as words).
 3. The header is the first line with at least as many cells as the most common multi-cell line (a title line has fewer).
    Lines above it, and a page's lines above a repeated header, are dropped; a repeated header is dropped.
 4. Columns are the horizontal bands left after laying every cell of the table over the x axis, so left aligned text
    and right aligned numbers (whose left edges differ) land in the same band. Each cell goes to the band it overlaps most.
Cell text is returned exactly as read; nothing is converted (2,13,530.00 stays a string). The rules live in rules.py.
"""
import re
import statistics
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import yaml

from .schemas import Manifest, Ocr

MANIFEST_PATH = Path(__file__).with_name("manifest.yaml")

# Resource ceiling for a 1 GB VM: 50 OCR pages of a dense statement are about 5,000 blocks.
MAX_BLOCKS = 20_000
LINE_TOL = 0.5  # of the median text height: how far a block's centre may sit from its line's
CELL_GAP = 0.8  # of the median text height: a narrower horizontal gap stays inside one cell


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


def load_manifest(path: Path = MANIFEST_PATH) -> Manifest:
    return Manifest(**yaml.safe_load(path.read_text(encoding="utf-8")))


def page_lines(blocks) -> tuple[list[list[Cell]], float]:
    """One page's blocks as lines (top to bottom) of cells (left to right), and the page's median text height."""
    items = []  # (x0, x1, centre y, text)
    heights = []
    for b in blocks:
        text = b.text.strip()
        if text:
            x0, y0, x1, y1 = b.bbox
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
        cells: list[Cell] = []
        for x0, x1, _, text in sorted(group, key=lambda i: (i[0], i[1])):
            if cells and x0 - cells[-1].x1 < CELL_GAP * height:
                cells[-1].x1, cells[-1].text = max(cells[-1].x1, x1), f"{cells[-1].text} {text}"
            else:
                cells.append(Cell(x0, x1, text))
        lines.append(cells)
    return lines, height


def key(line: list[Cell]) -> list[str]:
    """What a repeated header is compared by: its cell texts, ignoring case and spacing."""
    return [" ".join(c.text.casefold().split()) for c in line]


def bands(lines: list[list[Cell]], gap: float) -> list[tuple[float, float]]:
    """The x ranges that hold text, with every empty stretch of at least `gap` as a separator (a column boundary)."""
    out: list[list[float]] = []
    for c in sorted((c for line in lines for c in line), key=lambda c: (c.x0, c.x1)):
        if out and c.x0 - out[-1][1] < gap:
            out[-1][1] = max(out[-1][1], c.x1)
        else:
            out.append([c.x0, c.x1])
    return [(a, b) for a, b in out]


def band_of(cell: Cell, bs: list[tuple[float, float]]) -> int:
    """The band the cell overlaps most (when none does, the closest one); the first on a tie, so output is stable."""
    def score(i: int) -> tuple[float, float]:
        b0, b1 = bs[i]
        return min(cell.x1, b1) - max(cell.x0, b0), -abs((cell.x0 + cell.x1 - b0 - b1) / 2)
    return max(range(len(bs)), key=score)


def field_ids(headers: list[str]) -> list[str]:
    """snake_case ids from the Latin letters and digits of each header; `column_<n>` when it has none (Gujarati, Hindi,
    blank); `_2`, `_3` on repeats. Ids are stable for the same headers and never contain document text beyond that."""
    seen: set[str] = set()
    out = []
    for n, header in enumerate(headers, 1):
        base = re.sub(r"[^a-z0-9]+", "_", header.casefold()).strip("_") or f"column_{n}"
        field, k = base, 2
        while field in seen:
            field, k = f"{base}_{k}", k + 1
        seen.add(field)
        out.append(field)
    return out


def parse(ocr: Ocr) -> tuple[list[dict], list[dict]]:
    """OCR pages -> (columns [{field, header}], rows [{field: str}]). No table found -> ([], [])."""
    if sum(len(p.blocks) for p in ocr.pages) > MAX_BLOCKS:
        raise ParseError("too_many_blocks", f"the OCR output has more than {MAX_BLOCKS} text blocks", 422)
    pages = [page_lines(p.blocks) for p in sorted(ocr.pages, key=lambda p: p.page)]
    pages = [(lines, h) for lines, h in pages if lines]
    multi = [(p, i) for p, (lines, _) in enumerate(pages) for i, line in enumerate(lines) if len(line) >= 2]
    if not multi:
        return [], []

    counts = Counter(len(pages[p][0][i]) for p, i in multi)
    typical = max(counts, key=lambda n: (counts[n], n))  # most common cell count; the larger on a tie
    hp, hi = next((p, i) for p, i in multi if len(pages[p][0][i]) >= typical)
    header = pages[hp][0][hi]
    header_key = key(header)

    kept = [header]
    for p in range(hp, len(pages)):
        lines = pages[p][0]
        start = hi + 1 if p == hp else 0
        repeat = next((i for i, line in enumerate(lines) if key(line) == header_key), None) if p > hp else None
        if repeat is not None:
            start = repeat + 1  # a repeated header: the page title above it goes too
        kept += [line for line in lines[start:] if key(line) != header_key]

    gap = CELL_GAP * statistics.median(h for _, h in pages)
    bs = bands([line for line in kept if len(line) >= 2], gap)  # one-cell lines (titles, footers) must not bridge columns

    def cells_of(line: list[Cell]) -> list[str]:
        out = [""] * len(bs)
        for c in line:
            i = band_of(c, bs)
            out[i] = f"{out[i]} {c.text}" if out[i] else c.text
        return out

    headers = cells_of(header)
    fields = field_ids(headers)
    columns = [{"field": f, "header": h} for f, h in zip(fields, headers)]
    rows = [dict(zip(fields, cells_of(line))) for line in kept[1:]]
    return columns, rows
