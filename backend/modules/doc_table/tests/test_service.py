"""Pure-logic tests of doc_table: parse (OCR output -> columns and rows) and the generic validation rules."""
import pytest

from modules.doc_table import rules, service
from modules.doc_table.schemas import Column, ParseRequest
from modules.doc_table.tests import samples as s


def parse(ocr: dict):
    return service.parse(ParseRequest(ocr=ocr, document_type="table").ocr)[:2]


# ---- parse -----------------------------------------------------------------------------------------------------

def test_table_with_three_columns_parses_three_columns():
    columns, rows = parse(s.ocr(s.statement_page()))
    assert columns == [
        {"field": "date", "header": "Date"},
        {"field": "narration", "header": "Narration"},
        {"field": "amount", "header": "Amount"},
    ]
    assert len(rows) == len(s.STATEMENT_ROWS)
    assert rows[1] == {"date": "03/04/2026", "narration": "UPI payment to Ramesh Traders", "amount": "13,530.00"}


def test_words_in_a_cell_are_joined_and_right_aligned_amounts_stay_exact_strings():
    _, rows = parse(s.ocr(s.statement_page()))
    assert [r["amount"] for r in rows] == ["2,00,000.00", "13,530.00", "2,13,530.00", "980.50"]
    assert all(isinstance(r["amount"], str) for r in rows)


def test_title_above_the_table_is_dropped_and_block_order_does_not_matter():
    columns, rows = parse(s.statement_with_title())
    assert [c["header"] for c in columns] == ["Date", "Narration", "Amount"]
    assert len(rows) == len(s.STATEMENT_ROWS)
    assert "Statement of Account" not in str(rows)


def test_multi_page_table_drops_repeated_header_and_page_title():
    first = s.statement_page(1, s.STATEMENT_ROWS[:2])
    second_rows = s.STATEMENT_ROWS[2:]
    second = s.statement_page(2, second_rows, y0=100)  # repeats the header line
    second["blocks"] += [s.block("Statement of Account", 40, 40)]  # and the page title above it
    columns, rows = parse(s.ocr(first, second))
    assert [r["date"] for r in rows] == [r[0] for r in s.STATEMENT_ROWS]
    assert len(columns) == 3


def test_multi_page_table_without_repeated_header_continues():
    first = s.statement_page(1, s.STATEMENT_ROWS[:2])
    second = s.statement_page(2, s.STATEMENT_ROWS[2:], header=False)
    _, rows = parse(s.ocr(first, second))
    assert [r["date"] for r in rows] == [r[0] for r in s.STATEMENT_ROWS]


def test_repeated_header_is_matched_case_and_spacing_insensitively():
    second = s.statement_page(2, s.STATEMENT_ROWS[2:])
    second["blocks"][0]["text"] = "DATE"
    _, rows = parse(s.ocr(s.statement_page(1, s.STATEMENT_ROWS[:2]), second))
    assert len(rows) == len(s.STATEMENT_ROWS)


def test_empty_pages_are_ignored():
    columns, rows = parse(s.ocr(s.page(1, []), s.statement_page(2), s.page(3, [])))
    assert len(columns) == 3 and len(rows) == len(s.STATEMENT_ROWS)


@pytest.mark.parametrize("pages", [[], [s.page(1, [])], [s.page(1, [s.block("Just a title", 40, 40)])]])
def test_no_table_gives_empty_columns_and_rows(pages):
    assert parse(s.ocr(*pages)) == ([], [])


def test_mixed_script_text_is_preserved_verbatim():
    columns, rows = parse(s.ocr(s.gujarati_page()))
    assert [c["header"] for c in columns] == s.GU_HEADER
    assert [r["column_2"] for r in rows] == [r[1] for r in s.MIXED_ROWS]  # Gujarati, Hindi, English + Gujarati
    assert [r["column_3"] for r in rows] == [r[2] for r in s.MIXED_ROWS]  # "(980.50)" is not turned into -980.5
    assert [r["column_1"] for r in rows] == [r[0] for r in s.MIXED_ROWS]


def test_field_ids_are_snake_case_and_unique_and_fall_back_for_non_latin_headers():
    columns, _ = parse(s.ocr(s.gujarati_page()))
    assert [c["field"] for c in columns] == ["column_1", "column_2", "column_3"]
    page = s.page(1, [s.block("Value Date", 40, 10), s.block("Value Date", 200, 10), s.block("Amount (INR)", 360, 10),
                      s.block("01/04", 40, 30), s.block("02/04", 200, 30), s.block("5.00", 360, 30)])
    columns, _ = parse(s.ocr(page))
    assert [c["field"] for c in columns] == ["value_date", "value_date_2", "amount_inr"]


def test_missing_cell_becomes_empty_string_in_the_right_column():
    page = s.statement_page()
    page["blocks"] = [b for b in page["blocks"] if b["text"] != "980.50"]  # OCR dropped the last amount
    _, rows = parse(s.ocr(page))
    assert rows[-1] == {"date": "12/04/2026", "narration": "Electricity bill", "amount": ""}


def test_five_columns_with_empty_debit_or_credit_cells_and_a_two_part_title_line():
    def row(y, date, narration, debit, credit, balance):
        cells = [s.block(date, 40, y), *s.words(narration, 120, y)]
        cells += [s.right(debit, 380, y)] if debit else []
        cells += [s.right(credit, 470, y)] if credit else []
        return cells + [s.right(balance, 560, y)]

    blocks = [s.block("Account", 40, 40), s.block("000123", 400, 40)]  # title with two parts: not the header
    blocks += [s.block("Date", 40, 100), s.block("Narration", 120, 100), s.right("Debit", 380, 100), s.right("Credit", 470, 100),
               s.right("Balance", 560, 100)]
    blocks += row(125, "01/04/2026", "ATM cash withdrawal", "5,000.00", "", "2,95,000.00")
    blocks += row(150, "02/04/2026", "Salary credit", "", "2,13,530.00", "5,08,530.00")
    columns, rows = parse(s.ocr(s.page(1, blocks)))
    assert [c["field"] for c in columns] == ["date", "narration", "debit", "credit", "balance"]
    assert rows[0] == {"date": "01/04/2026", "narration": "ATM cash withdrawal", "debit": "5,000.00", "credit": "", "balance": "2,95,000.00"}
    assert rows[1] == {"date": "02/04/2026", "narration": "Salary credit", "debit": "", "credit": "2,13,530.00", "balance": "5,08,530.00"}


# Real statement layouts (bank-statement samples, reproduced here with invented data): date at 40, narration at 120,
# amount right aligned at 400, balance right aligned at 520.
HEAD4 = ["Date", "Narration", "Amount", "Balance"]


def head4(y: float) -> list[dict]:
    return [s.block("Date", 40, y), s.block("Narration", 120, y), s.right("Amount", 400, y), s.right("Balance", 520, y)]


def row4(y: float, date: str, narration: str, amount: str, balance: str = "") -> list[dict]:
    out = ([s.block(date, 40, y)] if date else []) + s.words(narration, 120, y) + ([s.right(amount, 400, y)] if amount else [])
    return out + ([s.right(balance, 520, y)] if balance else [])


def rows4(n: int, y0: float = 125, page: int = 1) -> list[dict]:
    return [b for i in range(n) for b in row4(y0 + 20 * i, f"{i + 1:02d}/0{page}/2026", f"Payment {page}-{i + 1}", f"{i + 1}.00", f"{100 + i}.00")]


def test_a_line_bridging_the_column_gaps_does_not_merge_the_columns():
    """A summary line below the table ('Requesting Branch Code: NET' over the amount and balance columns) used to join
    every column into one, because columns were the gaps left by every cell after the header."""
    blocks = head4(100) + rows4(12) + [s.block("Generated On: 22-Jan-2019", 40, 400), s.block("Branch Code: NET", 250, 400, x1=500)]
    columns, rows = parse(s.ocr(s.page(1, blocks)))
    assert [c["header"] for c in columns] == HEAD4
    assert rows[0] == {"date": "01/01/2026", "narration": "Payment 1-1", "amount": "1.00", "balance": "100.00"}


def test_a_fee_summary_after_the_table_does_not_shape_its_columns():
    """A second small table under its own text header (label, amount) crosses the date and narration columns."""
    blocks = head4(100) + rows4(10) + [s.block("Fee summary", 40, 340), s.block("This period", 300, 340)]
    for i, label in enumerate(["Total Account Service Fees", "Total Overdraft Fees", "Total Returned Item Fees"]):
        blocks += [s.block(label, 40, 360 + 15 * i), s.right("$0.00", 400, 360 + 15 * i)]
    columns, rows = parse(s.ocr(s.page(1, blocks)))
    assert [c["header"] for c in columns] == HEAD4
    assert rows[9] == {"date": "10/01/2026", "narration": "Payment 1-10", "amount": "10.00", "balance": "109.00"}
    assert len(rows) == 10, "the summary under its own header, after the table's last row, is not part of the table"


def test_header_is_the_text_line_above_the_rows_even_with_fewer_cells_and_an_address_block_above():
    """'Amount' and 'Balance' printed close together read as one cell, so the header has fewer cells than the rows; and
    the address block above has as many cells as the rows."""
    blocks = [s.block("Name", 40, 40), s.block(": A K", 120, 40), s.block("City", 300, 40), s.block(": KASARAGOD", 430, 40)]
    blocks += [s.block("Date", 40, 100), s.block("Narration", 120, 100), s.right("Amount (Rs.)", 400, 100),
               s.block("Balance (Rs.)", 405, 100, x1=500)]
    blocks += rows4(6)
    columns, rows = parse(s.ocr(s.page(1, blocks)))
    assert [c["header"] for c in columns] == ["Date", "Narration", "Amount (Rs.)", "Balance (Rs.)"]
    assert len(rows) == 6 and rows[5]["balance_rs"] == "105.00"


def test_wrapped_narration_joins_its_row_but_a_dateless_row_with_an_amount_stays_a_row():
    blocks = head4(100) + row4(125, "01/04/2026", "NEFT DR-UBIN0539686-RAJU", "5,000.00", "22,778.97")
    blocks += row4(145, "", "MUM-N155180555427618-PERSONAL", "")  # the narration's second line
    blocks += row4(165, "", "Card payment same day", "28.27", "22,750.70")  # same date as above, printed once
    blocks += row4(185, "02/04/2026", "Interest", "7.00", "22,757.70")
    _, rows = parse(s.ocr(s.page(1, blocks)))
    assert [r["narration"] for r in rows] == ["NEFT DR-UBIN0539686-RAJU MUM-N155180555427618-PERSONAL", "Card payment same day", "Interest"]
    assert rows[0]["amount"] == "5,000.00" and rows[1] == {"date": "", "narration": "Card payment same day", "amount": "28.27", "balance": "22,750.70"}


def test_a_row_centred_on_its_date_line_collects_the_lines_above_and_below_it():
    """Cells centred vertically: the narration's first line (and the amount) print above the date line, the rest below;
    an empty cell is printed '-'; a wrapped amount '150000.00 / DR' straddles the date line."""
    blocks = head4(100)
    blocks += s.words("NEFT*ICIC0000393*CMS346176", 120, 125) + [s.right("164211.00 CR", 400, 125)]
    blocks += [s.block("01-08-23", 40, 131), s.block("-", 395, 131), s.right("171191.04 CR", 520, 131)]
    blocks += s.words("8763*PHYSICSWALLAH", 120, 137)
    blocks += s.words("COMM - OTHER MISC.", 120, 155)
    blocks += [s.block("01-08-23", 40, 161), s.right("118.00 DR", 400, 161), s.right("171073.04 CR", 520, 161)]
    blocks += s.words("SERVICES", 120, 167)
    blocks += [s.right("150000.00", 400, 185)]
    blocks += [s.block("04-08-23", 40, 191), *s.words("CHEQUE TRANSFER TO", 120, 191), s.right("32746.04 CR", 520, 191)]
    blocks += [s.block("DR", 380, 197)]
    _, rows = parse(s.ocr(s.page(1, blocks)))
    assert rows == [
        {"date": "01-08-23", "narration": "NEFT*ICIC0000393*CMS346176 8763*PHYSICSWALLAH", "amount": "164211.00 CR", "balance": "171191.04 CR"},
        {"date": "01-08-23", "narration": "COMM - OTHER MISC. SERVICES", "amount": "118.00 DR", "balance": "171073.04 CR"},
        {"date": "04-08-23", "narration": "CHEQUE TRANSFER TO", "amount": "150000.00 DR", "balance": "32746.04 CR"},
    ]


def test_a_wrapped_line_repeating_its_rows_balance_joins_the_row_once():
    """Some text layers repeat the (hidden) balance on the narration's second line."""
    blocks = head4(100) + row4(125, "02 Sep", "Card Payment to Apple.Com/Bill", "9.32", "894,665.90")
    blocks += row4(139, "", "Ireland On 01 Sep", "", "894,665.90") + row4(153, "05 Sep", "Card Payment to Uber", "36.92", "894,628.98")
    _, rows = parse(s.ocr(s.page(1, blocks)))
    assert rows[0] == {"date": "02 Sep", "narration": "Card Payment to Apple.Com/Bill Ireland On 01 Sep", "amount": "9.32", "balance": "894,665.90"}
    assert len(rows) == 2


def test_total_lines_with_equal_amounts_stay_separate_rows():
    """Invoice totals: 'Subtotal' and 'Balance due' (or two equal tax lines) print the same amount; neither is a wrapped
    repeat of the other, so no line is lost."""
    blocks = head4(100) + [b for i in range(3) for b in row4(125 + 20 * i, f"{i + 1}", f"Item {i}", f"{i + 1}.00", f"{i + 1}.00")]
    for i, (label, amount) in enumerate([("Subtotal", "6,610.00"), ("Balance due", "6,610.00"), ("CGST 2.5%", "1,346.74"),
                                         ("SGST 2.5%", "1,346.74")]):
        blocks += [s.right(label, 400, 185 + 15 * i), s.right(amount, 520, 185 + 15 * i)]  # label over the amount column
    _, rows = parse(s.ocr(s.page(1, blocks)))
    assert [r["amount"] for r in rows[3:]] == ["Subtotal", "Balance due", "CGST 2.5%", "SGST 2.5%"]
    assert [r["balance"] for r in rows[3:]] == ["6,610.00", "6,610.00", "1,346.74", "1,346.74"]


def test_a_closing_line_repeating_the_balance_in_an_empty_column_stays_a_row():
    blocks = head4(100) + rows4(2) + row4(165, "09/01", "", "10.00", "-9.95")  # this row's narration cell is empty
    blocks += row4(179, "", "Ending balance on 1/9", "", "-9.95")
    _, rows = parse(s.ocr(s.page(1, blocks)))
    assert rows[-2:] == [{"date": "09/01", "narration": "", "amount": "10.00", "balance": "-9.95"},
                         {"date": "", "narration": "Ending balance on 1/9", "amount": "", "balance": "-9.95"}]


def test_vertical_margin_text_is_not_a_cell():
    margin = [{"text": "1 of 2", "bbox": [10, 140, 19, 158]}, {"text": "009213 38385 F5VI506A", "bbox": [10, 170, 19, 290]}]
    columns, rows = parse(s.ocr(s.page(1, head4(100) + rows4(8) + margin)))
    assert [c["header"] for c in columns] == HEAD4
    assert [r["date"] for r in rows] == [f"{i:02d}/01/2026" for i in range(1, 9)]


def test_an_amount_line_under_a_dated_line_without_figures_is_the_same_row():
    """'19 Jan | WOOLWORTHS' and, a little lower, 'Card xx7937 | 50.95 | 1,473.70': one transaction, not two."""
    blocks = head4(100) + row4(125, "19/01/2026", "WOOLWORTHS ST KILDA", "") + row4(136, "", "Card xx7937", "50.95", "1,473.70")
    blocks += row4(170, "20/01/2026", "VIC ROADS", "") + row4(181, "", "Card xx7937", "57.70", "1,415.99")
    _, rows = parse(s.ocr(s.page(1, blocks)))
    assert rows == [{"date": "19/01/2026", "narration": "WOOLWORTHS ST KILDA Card xx7937", "amount": "50.95", "balance": "1,473.70"},
                    {"date": "20/01/2026", "narration": "VIC ROADS Card xx7937", "amount": "57.70", "balance": "1,415.99"}]


def test_a_second_amount_line_under_a_row_with_figures_is_still_its_own_row():
    blocks = head4(100) + row4(125, "19/01/2026", "WOOLWORTHS", "50.95", "1,473.70") + row4(136, "", "Refund", "5.00", "1,478.70")
    _, rows = parse(s.ocr(s.page(1, blocks)))
    assert [r["narration"] for r in rows] == ["WOOLWORTHS", "Refund"]


def test_a_text_line_well_below_the_last_row_is_not_glued_to_it():
    blocks = head4(100) + rows4(3) + s.words("Reverted from 1 April to 30 April", 120, 220)  # 55 pt under the last row
    _, rows = parse(s.ocr(s.page(1, blocks)))
    assert rows[2]["narration"] == "Payment 1-3"


def test_a_margin_note_just_above_the_header_is_not_a_header_line():
    """A noticeboard in the right margin whose last line sits a few points above the table header: no column of its own."""
    blocks = [s.block("Protected by the scheme", 545, 88)] + head4(100) + rows4(3)
    columns, _ = parse(s.ocr(s.page(1, blocks)))
    assert [c["header"] for c in columns] == HEAD4


def test_lines_after_the_last_dated_row_that_repeat_the_balance_are_not_rows():
    """Some text layers print the running balance down the whole page, so a closing line and the next section's text
    all look like rows; the table ends at the last dated line."""
    blocks = head4(100) + rows4(3) + row4(185, "30/01/2026", "End balance", "", "102.00")
    blocks += row4(199, "Help", "", "", "102.00") + row4(213, "Rates", "", "", "102.00")
    blocks += [s.block("Bank", 40, 227), s.right("102.00", 520, 227)]
    _, rows, details = service.parse(ParseRequest(ocr=s.ocr(s.page(1, blocks)), document_type="table").ocr)
    assert [r["date"] for r in rows] == ["01/01/2026", "02/01/2026", "03/01/2026", "30/01/2026"]
    assert {"Help", "Rates", "Bank"} <= {d["label"] for d in details if d["place"] == "after"}


def test_a_row_with_a_new_amount_after_the_last_recognised_date_is_still_a_row():
    """A date the reader cannot recognise (a garbled digit) must not turn the rest of the page into a footer."""
    blocks = head4(100) + rows4(2) + row4(165, "0l/03/2026", "Garbled date", "5.00", "97.00") + row4(179, "Apr", "Next", "6.00", "91.00")
    _, rows = parse(s.ocr(s.page(1, blocks)))
    assert [r["narration"] for r in rows][-2:] == ["Garbled date", "Next"]


def sectioned(variant: str = "Description", co: bool = False) -> list[dict]:
    """A statement with sub-tables under one header (as printed): rows, a 'Total' line, a section title, the header again
    (its middle word may differ), more rows. `co`: a short token at a drifting x between the narration and the amount."""
    def section(y0: float, n: int, sign: str) -> list[dict]:
        out = []
        for i in range(n):
            y = y0 + 20 * i
            out += s.statement_row(y, f"0{i + 1}/07/24", f"CARD PURCHASE {i + 1}", f"{sign}{i + 1}0.00")
            if co and i == 1:
                out.append(s.block("CO", 330 + 4 * len(out), y))
        return out
    blocks = [s.block("Date", 40, 100), s.block("Description", 120, 100), s.right("Amount", 520, 100)] + section(125, 4, "")
    blocks += [s.block("Total deposits", 120, 205), s.right("$100.00", 520, 205), s.block("Other subtractions", 40, 245)]
    blocks += [s.block("Date", 40, 270), s.block(variant, 120, 270), s.right("Amount", 520, 270)] + section(295, 4, "-")
    blocks += [s.block("Total other subtractions", 120, 375), s.right("-$100.00", 520, 375)]
    return blocks


def test_a_repeated_header_whose_middle_word_differs_is_a_header_not_a_row():
    columns, rows, _ = service.parse(ParseRequest(ocr=s.ocr(s.page(1, sectioned("Transaction description"))), document_type="table").ocr)
    assert [c["header"] for c in columns] == ["Date", "Description", "Amount"]
    assert [r["date"] for r in rows if r["date"]] == [f"0{i}/07/24" for i in (1, 2, 3, 4)] * 2
    assert not [r for r in rows if "Transaction description" in str(r)]


def test_section_titles_and_total_lines_inside_a_dated_table_are_details_not_rows():
    _, rows, details = service.parse(ParseRequest(ocr=s.ocr(s.page(1, sectioned())), document_type="table").ocr)
    assert len(rows) == 8 and all(r["date"] for r in rows)
    assert {"Other subtractions", "Total deposits", "Total other subtractions"} <= {d["label"] for d in details}


def test_a_few_stray_tokens_between_the_narration_and_the_amount_make_no_column():
    columns, rows, _ = service.parse(ParseRequest(ocr=s.ocr(s.page(1, sectioned(co=True))), document_type="table").ocr)
    assert [c["header"] for c in columns] == ["Date", "Description", "Amount"]
    assert sum("CO" in r["description"].split() for r in rows) == 2


def test_page_furniture_repeated_on_every_page_is_not_a_row():
    """No repeated header on page 2; the bank's address block and the 'Page n of 2' footer repeat on both pages."""
    def furniture(n: int) -> list[dict]:
        return [s.block("City", 300, 30), s.block(": THANE 401105", 400, 30),
                s.block("Page", 250, 800), s.block(str(n), 280, 800), s.block("of 2", 300, 800)]  # the number apart
    first = s.page(1, furniture(1) + head4(100) + rows4(5))
    second = s.page(2, furniture(2) + rows4(5, y0=100, page=2))
    _, rows = parse(s.ocr(first, second))
    assert len(rows) == 10
    assert not [r for r in rows if "THANE" in str(r) or "Page" in str(r)]


def test_a_page_footer_whose_number_grows_a_digit_is_still_furniture():
    pages = [s.page(1, head4(100) + rows4(5) + [s.block("Page 1 of 10", 500, 800)])]
    pages += [s.page(n, rows4(5, y0=100, page=n) + [s.block(f"Page {n} of 10", 500, 800)]) for n in range(2, 11)]
    _, rows = parse(s.ocr(*pages))
    assert len(rows) == 50 and not any("Page" in r["balance"] + r["narration"] for r in rows)


def test_a_two_line_header_is_read_as_one():
    blocks = [s.right("Check", 160, 88), s.right("Ending daily", 520, 88)]
    blocks += [s.block("Date", 40, 100), s.right("Number", 160, 100), s.block("Description", 180, 100), s.right("balance", 520, 100)]
    for i in range(4):
        y = 125 + 20 * i
        blocks += [s.block(f"12/{i + 8}", 40, y), *s.words(f"Purchase {i}", 180, y), s.right(f"{i}.07", 520, y)]
    columns, rows = parse(s.ocr(s.page(1, blocks)))
    assert [c["header"] for c in columns] == ["Date", "Check Number", "Description", "Ending daily balance"]
    assert rows[0] == {"date": "12/8", "check_number": "", "description": "Purchase 0", "ending_daily_balance": "0.07"}


def test_the_header_over_the_most_rows_wins_over_a_summary_box_above_the_table():
    blocks = [s.block("Activity summary", 40, 40), s.block("Account options", 300, 40)]
    blocks += [s.block("Beginning balance", 40, 55), s.right("$179.24", 250, 55), s.block("Account number:", 300, 55), s.right("7463655352", 520, 55)]
    blocks += [s.block("Ending balance", 40, 70), s.right("-$9.95", 250, 70), s.block("Routing number:", 300, 70), s.right("111900659", 520, 70)]
    blocks += head4(100) + rows4(5)
    columns, rows = parse(s.ocr(s.page(1, blocks)))
    assert [c["header"] for c in columns] == HEAD4 and len(rows) == 5


def test_a_narration_printed_above_its_date_line_joins_the_row_below():
    """Rows aligned to the bottom: the narration's first line sits above the line with the date and amounts."""
    blocks = head4(100)
    for i, (first, second, amount) in enumerate([("UPI/P2A/3608724/MAMTA", "Pay/Payment", "800.00"),
                                                  ("UPI/P2M/3609948/ARUN", "/Payment", "70.00"),
                                                  ("NEFT/HSBCN232408/INNOV", "BANK//ACC/NEF", "1396.00")]):
        y = 120 + 23 * i
        blocks += s.words(first, 120, y) + row4(y + 9, f"3{i}-08-2023", second, amount, f"{690 - i}.11")
    _, rows = parse(s.ocr(s.page(1, blocks)))
    assert [r["narration"] for r in rows] == ["UPI/P2A/3608724/MAMTA Pay/Payment", "UPI/P2M/3609948/ARUN /Payment",
                                              "NEFT/HSBCN232408/INNOV BANK//ACC/NEF"]
    assert [r["date"] for r in rows] == ["30-08-2023", "31-08-2023", "32-08-2023"]


def test_rows_above_a_header_repeated_mid_page_are_kept():
    """A statement with sections (deposits, then withdrawals) repeats the header in the middle of a page."""
    first = s.page(1, head4(100) + rows4(3))
    second = s.page(2, rows4(2, y0=100, page=2) + head4(160) + rows4(2, y0=185, page=3))
    _, rows = parse(s.ocr(first, second))
    assert [r["narration"] for r in rows] == ["Payment 1-1", "Payment 1-2", "Payment 1-3", "Payment 2-1", "Payment 2-2", "Payment 3-1", "Payment 3-2"]


def interest_table(y: float) -> list[dict]:
    """A small rates table under the transactions: its own text header over two rows with figures."""
    blocks = [s.block("Rate", 40, y), s.block("Balance", 200, y), s.right("AER", 520, y)]
    for i, (kind, balance, rate) in enumerate([("Credit", "250.00", "0.50"), ("Debit", "250.00", "9.90")], 1):
        blocks += [s.block(kind, 40, y + 15 * i), s.right(balance, 300, y + 15 * i), s.right(rate, 520, y + 15 * i)]
    return blocks


def test_a_date_line_without_an_amount_does_not_hand_the_header_to_a_later_table():
    """After the opening line, each transaction's date line has no amount (its amount and balance print just below it).
    The date lines used to end the header's run of rows, so a small rates table under the transactions was taken for
    the table."""
    blocks = head4(100) + row4(125, "31/03/2026", "Balance forward", "", "99.00")
    for i in range(4):
        y = 150 + 25 * i
        blocks += row4(y, f"0{i + 1}/04/2026", f"Transfer {i}", "") + row4(y + 9, "", "", f"{i + 1}.00", f"{100 + i}.00")
    columns, rows = parse(s.ocr(s.page(1, blocks + interest_table(280))))
    assert [c["header"] for c in columns] == HEAD4
    assert rows[1:] == [{"date": f"0{i + 1}/04/2026", "narration": f"Transfer {i}", "amount": f"{i + 1}.00", "balance": f"{100 + i}.00"}
                        for i in range(4)]
    assert len(rows) == 5


def test_a_balance_printed_with_a_trailing_plus_is_an_amount_so_the_line_under_the_header_is_a_row():
    """'£2.61+' (a credit balance) was not an amount, so the brought-forward line right under the header ended its run
    of rows before the first one, and an account details line above was taken for the header."""
    blocks = [s.block("Account title:", 40, 40), s.block("MRS A EXAMPLE", 140, 40), s.block("Date printed:", 300, 40),
              s.block("17/12/2015", 420, 40)]
    blocks += head4(100) + row4(125, "25/11/2015", "Brought forward", "", "£2.61+") + rows4(3, y0=145)
    columns, rows = parse(s.ocr(s.page(1, blocks)))
    assert [c["header"] for c in columns] == HEAD4
    assert rows[0] == {"date": "25/11/2015", "narration": "Brought forward", "amount": "", "balance": "£2.61+"}
    assert len(rows) == 4


def test_dated_rows_with_empty_cells_count_for_their_header():
    """Transactions leave the debit or credit cell empty, so they have fewer cells than the rows of the account summary
    above them; they used to not count for their header, and the summary was taken for the table."""
    blocks = [s.block("Account", 40, 40), s.right("Opening", 250, 40), s.right("Debit", 330, 40), s.right("Credit", 420, 40),
              s.right("Closing", 520, 40)]
    for i, name in enumerate(["Current", "Savings"], 1):
        blocks += [s.block(name, 40, 40 + 15 * i)] + [s.right(f"{i}.0{k}", x, 40 + 15 * i) for k, x in enumerate([250, 330, 420, 520])]
    blocks += [s.block("Date", 40, 100), s.block("Description", 120, 100), s.right("Debit", 330, 100),
               s.right("Credit", 420, 100), s.right("Balance", 520, 100)]
    blocks += [s.block("01/03/2026", 40, 125), s.block("Opening", 120, 125), s.right("0.13", 520, 125)]
    blocks += [s.block("03/03/2026", 40, 145), s.block("Interest", 120, 145), s.right("0.10", 420, 145), s.right("0.23", 520, 145)]
    blocks += [s.block("04/03/2026", 40, 165), s.block("Transfer", 120, 165), s.right("0.20", 330, 165), s.right("0.03", 520, 165)]
    columns, rows = parse(s.ocr(s.page(1, blocks)))
    assert [c["header"] for c in columns] == ["Date", "Description", "Debit", "Credit", "Balance"]
    assert [r["date"] for r in rows] == ["01/03/2026", "03/03/2026", "04/03/2026"]


def test_a_wrapped_narration_line_without_digits_is_not_a_header():
    """A transaction's second line ('DR', then the payee) has two cells and no digit, like a header; it used to take
    the rows under it for itself, and to end the table."""
    blocks = head4(100) + row4(125, "01/04/2026", "Payment one", "1.00", "100.00")
    blocks += [s.block("DR", 120, 137), s.block("PLAYGROUND", 140, 137)]
    blocks += [b for i in range(4) for b in row4(150 + 20 * i, f"0{i + 2}/04/2026", f"Payment {i}", f"{i + 2}.00", f"{101 + i}.00")]
    columns, rows = parse(s.ocr(s.page(1, blocks)))
    assert [c["header"] for c in columns] == HEAD4
    assert len(rows) == 5 and rows[0]["narration"] == "Payment one DR PLAYGROUND"


@pytest.mark.parametrize("text", ["2,13,530.00", "-1,200.00", "(980.50)", "$310.45", "-$9.95", "300.00 (Dr)", "118.00 DR",
                                  "164211.00 CR", "-R617.50", "R27 333.78", "£894,675.22", "1,400.00", "2023", ".11",
                                  "£13.53+"])
def test_amounts_as_printed_are_recognised(text):
    assert service.is_amount(text)


@pytest.mark.parametrize("text", ["01/04/2026", "12/8", "2024-05-15", "Payment", "85 0", "Page 1", "S58764812"])
def test_dates_and_words_are_not_amounts(text):
    assert not service.is_amount(text)


def test_parse_is_deterministic():
    ocr = s.statement_with_title()
    assert parse(ocr) == parse(ocr)


def test_too_many_blocks_is_refused(monkeypatch):
    monkeypatch.setattr(service, "MAX_BLOCKS", 5)
    with pytest.raises(service.ParseError) as e:
        parse(s.ocr(s.statement_page()))
    assert e.value.code == "too_many_blocks" and e.value.status == 422


def wide_table(columns: int, rows: int) -> dict:
    """A header line of `columns` widely spaced words over `rows` two-cell lines: every header word becomes a column."""
    header = [s.block(f"H{i}", 10 + 30 * i, 100, 30 + 30 * i) for i in range(columns)]
    lines = [b for r in range(rows) for b in (s.block("01/04/2026", 10, 130 + 20 * r, 60), s.block("5,000.00", 100, 130 + 20 * r, 150))]
    return s.ocr(s.page(1, header + lines))


def test_a_table_with_too_many_columns_is_refused_before_it_is_built(monkeypatch):
    monkeypatch.setattr(service, "MAX_COLUMNS", 20)
    with pytest.raises(service.ParseError) as e:
        parse(wide_table(columns=40, rows=3))
    assert e.value.code == "table_too_wide" and e.value.status == 422
    assert "OCR" not in e.value.message and "20" in e.value.message


def test_rows_times_columns_over_the_cell_limit_is_refused(monkeypatch):
    monkeypatch.setattr(service, "MAX_CELLS", 200)
    with pytest.raises(service.ParseError) as e:
        parse(wide_table(columns=10, rows=30))
    assert e.value.code == "table_too_large" and e.value.status == 422


def test_an_ordinary_statement_is_inside_the_default_limits():
    assert service.MAX_COLUMNS >= 30 and service.MAX_CELLS >= 100_000
    assert len(parse(s.ocr(s.statement_page()))[1]) == len(s.STATEMENT_ROWS)


def test_table_limits_are_settings_of_the_environment():
    import os, subprocess, sys
    from pathlib import Path
    env = {**os.environ, "DOC_TABLE_MAX_COLUMNS": "7", "DOC_TABLE_MAX_CELLS": "70", "DOC_TABLE_MAX_BLOCKS": "700"}
    code = "from modules.doc_table import service as s; print(s.MAX_COLUMNS, s.MAX_CELLS, s.MAX_BLOCKS)"
    out = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[3], env=env, capture_output=True, text=True)
    assert out.stdout.split() == ["7", "70", "700"], out.stderr


# ---- validate --------------------------------------------------------------------------------------------------

COLUMNS = [Column(field="date", header="Date"), Column(field="narration", header="Narration"), Column(field="amount", header="Amount")]
GOOD = {"date": "01/04/2026", "narration": "Salary credit", "amount": "2,13,530.00"}


def by_rule(checks: list[dict], rule: str) -> list[dict]:
    return [c for c in checks if c["id"] == rule or c["id"].startswith(rule + "-")]


def test_clean_table_passes_every_rule_with_one_entry_each():
    checks = rules.validate(COLUMNS, [GOOD, GOOD])
    assert {c["id"] for c in checks} == {"empty_table", "ragged_row", "blank_row"}
    assert all(c["ok"] for c in checks) and all("row" not in c for c in checks)


def test_ragged_row_is_failed_check():
    short = {"date": "02/04/2026", "narration": "Salary credit"}  # no amount
    checks = rules.validate(COLUMNS, [GOOD, short, GOOD])
    (failed,) = [c for c in by_rule(checks, "ragged_row") if not c["ok"]]
    assert failed["row"] == 1, "0-based row index, as the frontend uses it"
    assert failed["field"] == "amount", "the missing cell is the one to ring"
    assert failed["message"] == "Row 2 has 2 cells, the header has 3."
    assert failed["id"] != "ragged_row" and failed["id"].startswith("ragged_row")
    assert not any(c["ok"] for c in by_rule(checks, "ragged_row")), "no passing entry beside failures of the same rule"


def test_one_failed_entry_per_ragged_row_with_unique_ids():
    checks = rules.validate(COLUMNS, [{"date": "x"}, GOOD, {"date": "y", "narration": "z", "amount": "1", "extra": "?"}])
    failed = [c for c in by_rule(checks, "ragged_row")]
    assert [c["row"] for c in failed] == [0, 2]
    assert len({c["id"] for c in checks}) == len(checks), "the UI keys its list by id"


def test_row_with_wrong_field_names_but_right_count_is_ragged():
    (failed,) = [c for c in rules.validate(COLUMNS, [{"date": "a", "narration": "b", "other": "c"}]) if c["id"].startswith("ragged_row")]
    assert failed["ok"] is False and failed["row"] == 0


def test_blank_row_is_failed_check():
    blank = {"date": "", "narration": "  ", "amount": None}
    checks = rules.validate(COLUMNS, [GOOD, blank])
    (failed,) = [c for c in by_rule(checks, "blank_row") if not c["ok"]]
    assert failed["row"] == 1 and failed["field"] == "date"
    assert by_rule(checks, "ragged_row")[0]["ok"] is True, "a blank row with all cells is not ragged"


def test_empty_input_gives_empty_table_failed_check():
    checks = rules.validate([], [])
    (empty,) = by_rule(checks, "empty_table")
    assert empty["ok"] is False and empty["id"] == "empty_table"
    assert all(c["ok"] for c in checks if c["id"] != "empty_table"), "no rows: nothing ragged or blank"


def test_columns_but_no_rows_is_empty_table():
    assert rules.validate(COLUMNS, [])[0] == {"id": "empty_table", "ok": False, "message": "The table has no rows."}


def test_numbers_and_zero_are_not_blank():
    assert all(c["ok"] for c in rules.validate(COLUMNS, [{"date": None, "narration": None, "amount": 0}]) if c["id"].startswith("blank_row"))


def test_checks_never_contain_cell_content():
    secret = "SECRET-NARRATION"
    checks = rules.validate(COLUMNS, [{"date": "SECRET-DATE", "narration": secret}, {"date": "", "narration": "", "amount": ""}])
    assert secret not in str(checks) and "SECRET-DATE" not in str(checks)


def test_validate_is_deterministic():
    rows = [GOOD, {"date": "x"}, {"date": "", "narration": "", "amount": ""}]
    assert rules.validate(COLUMNS, rows) == rules.validate(COLUMNS, rows)


def test_parse_then_validate_of_a_good_statement_is_all_green():
    columns, rows = parse(s.ocr(s.statement_page()))
    checks = rules.validate([Column(**c) for c in columns], rows)
    assert all(c["ok"] for c in checks)


def test_running_balance_passes_on_hdfc_and_bob_style_headers():
    cols = [
        Column(field="date", header="Date"),
        Column(field="narration", header="Narration"),
        Column(field="withdrawal", header="Withdrawal Amt."),
        Column(field="deposit", header="Deposit Amt."),
        Column(field="balance", header="Closing Balance"),
    ]
    rows = [
        {"date": "01/04/2026", "narration": "Opening", "withdrawal": "", "deposit": "", "balance": "₹2,00,000.00 Cr"},
        {"date": "02/04/2026", "narration": "Rent", "withdrawal": "25,000.00", "deposit": "", "balance": "1,75,000.00"},
        {"date": "03/04/2026", "narration": "Salary", "withdrawal": "", "deposit": "50,500.50", "balance": "2,25,500.50"},
    ]
    checks = by_rule(rules.validate(cols, rows), "running_balance")
    assert len(checks) == 1 and checks[0]["ok"] is True
    assert "2 of 2" in checks[0]["message"]


def test_running_balance_flags_single_mismatch_without_cascading_or_leaking_content():
    cols = [
        Column(field="date", header="Date"),
        Column(field="debit", header="Debit"),
        Column(field="credit", header="Credit"),
        Column(field="balance", header="Balance"),
    ]
    rows = [
        {"date": "01/04/2026", "debit": "", "credit": "", "balance": "100.00"},
        {"date": "02/04/2026", "debit": "10.00", "credit": "", "balance": "90.00"},
        {"date": "03/04/2026", "debit": "10.00", "credit": "", "balance": "99999.00"},  # misread
        {"date": "04/04/2026", "debit": "10.00", "credit": "", "balance": "70.00"},     # agrees with expected 80 - 10
    ]
    all_checks = rules.validate(cols, rows)
    bad = [c for c in all_checks if c["id"].startswith("balance-")]
    assert len(bad) == 1 and bad[0]["row"] == 2 and bad[0]["field"] == "balance"
    assert "99999" not in bad[0]["message"]
    summary = [c for c in all_checks if c["id"] == "running_balance"][0]
    assert summary["ok"] is False and "2 of 3" in summary["message"]


def test_running_balance_handles_newest_first_order():
    cols = [
        Column(field="date", header="Date"),
        Column(field="debit", header="Debit"),
        Column(field="credit", header="Credit"),
        Column(field="balance", header="Balance"),
    ]
    rows = [
        {"date": "03/04/2026", "debit": "", "credit": "50.00", "balance": "140.00"},
        {"date": "02/04/2026", "debit": "10.00", "credit": "", "balance": "90.00"},
        {"date": "01/04/2026", "debit": "", "credit": "", "balance": "100.00"},
    ]
    checks = by_rule(rules.validate(cols, rows), "running_balance")
    assert len(checks) == 1 and checks[0]["ok"] is True


def test_running_balance_supports_pnb_amount_type_layout():
    cols = [
        Column(field="date", header="Date"),
        Column(field="amount", header="Amount"),
        Column(field="type", header="Type"),
        Column(field="balance", header="Balance"),
    ]
    rows = [
        {"date": "01/04/2026", "amount": "500.00", "type": "CR", "balance": "1,500.00"},
        {"date": "02/04/2026", "amount": "200.00", "type": "DR", "balance": "1,300.00"},
        {"date": "03/04/2026", "amount": "300.00", "type": "CR", "balance": "1,600.00"},
    ]
    checks = by_rule(rules.validate(cols, rows), "running_balance")
    assert len(checks) == 1 and checks[0]["ok"] is True


def test_running_balance_stays_silent_for_comma_decimal_and_ambiguous_headers():
    comma_cols = [Column(field="debit", header="Debit"), Column(field="credit", header="Credit"), Column(field="balance", header="Balance")]
    comma_rows = [{"debit": "10,00", "credit": "", "balance": "90,00"}, {"debit": "5,00", "credit": "", "balance": "85,00"}]
    assert by_rule(rules.validate(comma_cols, comma_rows), "running_balance") == []

    amb_cols = [
        Column(field="debit", header="Debit"),
        Column(field="credit", header="Credit"),
        Column(field="opening", header="Opening Balance"),
        Column(field="closing", header="Closing Balance"),
    ]
    amb_rows = [{"debit": "10", "credit": "", "opening": "100", "closing": "90"}, {"debit": "10", "credit": "", "opening": "90", "closing": "80"}]
    assert by_rule(rules.validate(amb_cols, amb_rows), "running_balance") == []

