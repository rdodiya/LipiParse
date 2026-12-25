"""Hand-built OCR output (the `ocr` contract's ExtractResult) for the doc_table tests. All data is invented.

Geometry: PDF points, origin top left, 10 pt tall text, 6 pt per Latin character. Dates are left aligned at x=40,
narrations at x=120, amounts right aligned at x=520 (so their left edges differ), as on a printed statement.
"""
H = 10  # text height


def block(text: str, x0: float, y: float, x1: float | None = None, confidence: float = 0.95) -> dict:
    x1 = x1 if x1 is not None else x0 + 6 * len(text)
    return {"text": text, "bbox": [x0, y, x1, y + H], "confidence": confidence}


def right(text: str, x1: float, y: float) -> dict:
    return block(text, x1 - 6 * len(text), y, x1)


def words(text: str, x0: float, y: float) -> list[dict]:
    """One block per word with a 4 pt gap, like an OCR engine that reports words."""
    out = []
    for word in text.split(" "):
        out.append(block(word, x0, y))
        x0 += 6 * len(word) + 4
    return out


def statement_row(y: float, date: str, narration: str, amount: str) -> list[dict]:
    return [block(date, 40, y), *words(narration, 120, y), right(amount, 520, y)]


def statement_header(y: float = 100) -> list[dict]:
    return [block("Date", 40, y), block("Narration", 120, y), right("Amount", 520, y)]


STATEMENT_ROWS = [
    ("01/04/2026", "Opening balance forward", "2,00,000.00"),
    ("03/04/2026", "UPI payment to Ramesh Traders", "13,530.00"),
    ("07/04/2026", "Salary credit", "2,13,530.00"),
    ("12/04/2026", "Electricity bill", "980.50"),
]


def page(number: int, blocks: list[dict], width: float = 595, height: float = 842) -> dict:
    return {"page": number, "width": width, "height": height, "blocks": blocks}


def statement_page(number: int = 1, rows=STATEMENT_ROWS, header: bool = True, y0: float = 100) -> dict:
    blocks = statement_header(y0) if header else []
    y = y0 + 25 if header else y0
    for row in rows:
        blocks += statement_row(y, *row)
        y += 25
    return page(number, blocks)


def detail_block(y: float) -> list[dict]:
    """Customer details printed above a table (made up): a label, a colon block and a value; a label with its colon and a
    value with a second line under it (holding a colon too); two pairs on one line, the first in one block."""
    return [
        block("Account Name", 40, y), block(":", 170, y), block("Mr. A B Example", 190, y),
        block("Address :", 40, y + 25), block("12 Some Road", 190, y + 25),
        block("Near Some Park, Town: Example", 190, y + 37),
        block("Account Number : 00000000000", 40, y + 62), block("IFSC Code :", 330, y + 62), block("ABCD0000000", 430, y + 62),
    ]


def footer(y: float) -> list[dict]:
    return [block("This is a computer generated statement.", 40, y)]


def ocr(*pages: dict) -> dict:
    return {"pages": list(pages)}


# A statement with a title above the table (as printed), shuffled block order to prove the module sorts by position.
TITLE = [block("Statement of Account", 40, 40), block("Account 000123", 400, 40)]


def statement_with_title() -> dict:
    p = statement_page()
    return ocr(page(1, [*reversed(p["blocks"]), *TITLE]))


# Gujarati header (Date / Narration / Amount) over Gujarati and Hindi and English cells.
GU_HEADER = ["તારીખ", "વિગત", "રકમ"]
MIXED_ROWS = [
    ("01/04/2026", "પગાર જમા", "2,13,530.00"),
    ("05/04/2026", "वेतन जमा", "13,530.00"),
    ("09/04/2026", "Rent paid ભાડું", "(980.50)"),
]


def gujarati_page() -> dict:
    blocks = [block(GU_HEADER[0], 40, 100), block(GU_HEADER[1], 120, 100), right(GU_HEADER[2], 520, 100)]
    y = 125
    for row in MIXED_ROWS:
        blocks += statement_row(y, *row)
        y += 25
    return page(1, blocks)
