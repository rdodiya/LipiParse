"""Pure-logic tests of doc_table: parse (OCR output -> columns and rows) and the generic validation rules."""
import pytest

from modules.doc_table import rules, service
from modules.doc_table.schemas import Column, ParseRequest
from modules.doc_table.tests import samples as s


def parse(ocr: dict):
    return service.parse(ParseRequest(ocr=ocr, document_type="table").ocr)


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


def test_parse_is_deterministic():
    ocr = s.statement_with_title()
    assert parse(ocr) == parse(ocr)


def test_too_many_blocks_is_refused(monkeypatch):
    monkeypatch.setattr(service, "MAX_BLOCKS", 5)
    with pytest.raises(service.ParseError) as e:
        parse(s.ocr(s.statement_page()))
    assert e.value.code == "too_many_blocks" and e.value.status == 422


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
