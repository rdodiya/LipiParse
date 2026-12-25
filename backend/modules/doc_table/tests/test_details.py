"""Details: the lines outside the table, as label / value / place. All data is invented."""
from modules.doc_table import details, service
from modules.doc_table.schemas import ParseRequest
from modules.doc_table.service import Cell
from modules.doc_table.tests import samples as s


def parse(ocr: dict):
    return service.parse(ParseRequest(ocr=ocr, document_type="table").ocr)


def details_of(ocr: dict) -> list[dict]:
    return parse(ocr)[2]


def one_page(*extra: list[dict], table: bool = True) -> dict:
    blocks = [b for part in extra for b in part] + (s.statement_page()["blocks"] if table else [])
    return s.ocr(s.page(1, blocks))


def two_pages() -> dict:
    first = s.statement_page(1)["blocks"] + [s.block("Page 1 of 2", 250, 800)]
    second = s.statement_page(2, rows=[("20/04/2026", "Rent paid", "5,000.00")])["blocks"] + [s.block("Page 2 of 2", 250, 800)]
    return s.ocr(s.page(1, first), s.page(2, second))


def test_label_value_pairs_before_the_table():
    d = details_of(one_page(s.detail_block(20)))
    assert {"label": "Account Name", "value": "Mr. A B Example", "place": "before"} in d
    assert {"label": "IFSC Code", "value": "ABCD0000000", "place": "before"} in d
    assert {"label": "Account Number", "value": "00000000000", "place": "before"} in d


def test_second_address_line_continues_the_value_even_with_a_colon():
    d = details_of(one_page(s.detail_block(20)))
    assert {"label": "Address", "value": "12 Some Road Near Some Park, Town: Example", "place": "before"} in d


def test_value_slightly_below_label_pairs():  # a value block 6 pt (0.6 x H) lower than its label
    d = details_of(one_page([s.block("Branch", 40, 20), s.block("Example Branch", 190, 26)]))
    assert d == [{"label": "Branch", "value": "Example Branch", "place": "before"}]


def test_stacked_lines_do_not_pair():  # two label-only lines 12 pt apart whose x ranges overlap
    d = details_of(one_page([s.block("Customer Address", 40, 20), s.block("Some Road", 40, 32)]))
    assert [x["value"] for x in d] == ["", ""]


def test_colon_between_digits_is_not_a_separator():
    d = details_of(one_page([s.block("Generated at 10:30 on 01/04/2026", 40, 20)]))
    assert d == [{"label": "Generated at 10:30 on 01/04/2026", "value": "", "place": "before"}]


def test_text_after_the_table_is_after():
    # a footer on every page is page furniture, so the table does not take it for a row
    page2 = s.statement_page(2, rows=[("20/04/2026", "Rent paid", "5,000.00")])
    d = details_of(s.ocr(*(s.page(n, p["blocks"] + s.footer(800)) for n, p in ((1, s.statement_page()), (2, page2)))))
    assert d == [{"label": "This is a computer generated statement.", "value": "", "place": "after"}]


def test_line_repeated_on_pages_is_kept_once_even_when_numbers_differ():
    labels = [x["label"] for x in details_of(two_pages())]
    assert labels.count("Page 1 of 2") == 1 and "Page 2 of 2" not in labels


def test_same_line_twice_on_one_page_is_kept_twice():
    d = details_of(one_page([s.block("Note", 40, 20), s.block("Note", 40, 60)]))
    assert [x["label"] for x in d] == ["Note", "Note"]


def test_repeated_table_header_is_not_a_detail():
    assert not any(x["label"].startswith("Date") for x in details_of(two_pages()))


def test_file_without_a_table_gives_its_details():
    columns, rows, d = parse(one_page([s.block("Statement of Account", 40, 20)], s.footer(60), table=False))
    assert (columns, rows) == ([], [])
    assert d == [{"label": "Statement of Account", "value": "", "place": "before"},
                 {"label": "This is a computer generated statement.", "value": "", "place": "before"}]


def test_rows_are_unchanged_with_details_present():
    with_details = parse(one_page(s.detail_block(20)))
    plain = parse(s.ocr(s.statement_page()))
    assert with_details[:2] == plain[:2]


def test_split_pairs():
    def cell(text, x0, x1):
        return Cell(x0, x1, text)
    assert details.split_pairs([cell("Branch", 0, 36), cell("Example Branch", 100, 184)]) == [("Branch", "Example Branch")]
    assert details.split_pairs([cell("Name:", 0, 30), cell("Mr. A", 100, 130), cell("Code", 200, 224), cell(":", 230, 236),
                                cell("X1", 250, 262)]) == [("Name", "Mr. A"), ("Code", "X1")]
    assert details.split_pairs([cell("Opening note", 0, 72)]) == [("Opening note", "")]
    assert details.split_pairs([cell("a", 0, 6), cell("b", 50, 56), cell("c", 100, 106)]) == [("a b c", "")]
    assert details.split_pairs([cell("see https://x.example", 0, 60)]) == [("see https://x.example", "")]
