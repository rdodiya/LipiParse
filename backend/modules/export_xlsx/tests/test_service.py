"""Pure tests of export_xlsx/service.py: no HTTP. xlsx output is read back with openpyxl."""
import csv
import io

import pytest
from openpyxl import load_workbook

from modules.export_xlsx import service
from modules.export_xlsx.service import RenderError

COLUMNS = [{"field": "date", "header": "Date"}, {"field": "narration", "header": "Narration"}, {"field": "amount", "header": "Amount"}]
ROWS = [{"date": f"{d:02d}/04/2026", "narration": f"Row {d}", "amount": f"{d},000.50"} for d in range(1, 9)]
HOSTILE = ["=1+1", "+cmd|' /C calc'!A0", "@SUM(A1)", "\t=1", "\r=1", "-cmd|' /C calc'!A0", "=HYPERLINK(\"http://x\")"]
SAFE = ["-980.50", "(980.50)", "2,13,530.00", "-2,13,530.00", "980.50-", "12/04/2026", "Cr 5", "a=b", "x@y.in",
        "-", "-$4,465.35", "-£7.55", "-€12.00", "-₹1,200.00",
        "-R200.00", "-R2 000.00"]  # an empty-cell dash; negative amounts with a currency sign


def sheet(data: bytes):
    return load_workbook(io.BytesIO(data)).active


def grid_of(fmt: str, data: bytes) -> list[list]:
    if fmt == "xlsx":
        return [[c.value for c in r] for r in sheet(data).iter_rows()]
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")))


def render(fmt, rows=ROWS, columns=COLUMNS, **options):
    return service.render(columns, rows, fmt, **options)


def test_max_rows_5_gives_five_data_rows():
    assert len(grid_of("csv", render("csv", max_rows=5)[0])) == 1 + 5
    assert len(render("md", max_rows=5)[0].decode().splitlines()) == 2 + 5
    assert len(grid_of("xlsx", render("xlsx", max_rows=5)[0])) == 1 + 5
    assert len(grid_of("csv", render("csv", max_rows=0)[0])) == 1  # the header alone


def test_md_output_has_header_row_and_separator():
    lines = render("md")[0].decode().splitlines()
    assert lines[0] == "| Date | Narration | Amount |"
    assert lines[1] == "| --- | --- | --- |"
    assert lines[2] == "| 01/04/2026 | Row 1 | 1,000.50 |"


def test_md_escapes_pipes_backslashes_and_newlines():
    out = render("md", [{"date": "a|b", "narration": "x\\", "amount": "l1\nl2"}])[0].decode()
    assert out.splitlines()[2] == "| a\\|b | x\\\\ | l1<br>l2 |"


def test_csv_is_utf8_with_bom_crlf_and_round_trips_gujarati_and_hindi():
    row = {"date": "૦૭/૦૪/૨૦૨૬", "narration": "वेतन जमा, \"ABC\"\nનોંધ", "amount": "2,13,530.00"}
    data, media = render("csv", [row])
    assert data.startswith(b"\xef\xbb\xbf") and media == "text/csv"
    assert data.endswith(b"\r\n") and data.count(b"\r\n") == 2  # one terminator per record; the cell's own newline is quoted
    assert grid_of("csv", data)[1] == list(row.values())


def test_xlsx_gujarati_hindi_round_trip_and_media_type():
    columns = [{"field": "a", "header": "તારીખ"}, {"field": "b", "header": "विवरण"}]
    data, media = render("xlsx", [{"a": "૦૭/૦૪/૨૦૨૬", "b": "वेतन जमा"}], columns)
    assert media == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" and data[:2] == b"PK"
    assert grid_of("xlsx", data) == [["તારીખ", "विवरण"], ["૦૭/૦૪/૨૦૨૬", "वेतन जमा"]]


def test_xlsx_amounts_stay_text_exactly_as_given():
    ws = sheet(render("xlsx", [{"date": "1", "narration": "n", "amount": "2,13,530.00"}, {"date": "2", "narration": "n", "amount": "007"}])[0])
    for coordinate, value in (("C2", "2,13,530.00"), ("C3", "007"), ("A2", "1")):
        assert ws[coordinate].value == value and ws[coordinate].data_type == "s" and ws[coordinate].number_format == "@"


def test_real_json_numbers_stay_numbers_and_null_is_empty():
    row = [{"date": "d", "narration": None, "amount": 12.5}]
    assert sheet(render("xlsx", row)[0])["C2"].value == 12.5
    assert sheet(render("xlsx", row)[0])["B2"].value is None
    assert grid_of("csv", render("csv", row)[0])[1] == ["d", "", "12.5"]


def test_xlsx_header_is_plain_bold_frozen_and_columns_fit_the_content():
    rows = [{"date": "01/04/2026", "narration": "A very long narration that needs a wide column " * 2, "amount": "1"}]
    ws = sheet(render("xlsx", rows)[0])
    assert ws.freeze_panes == "A2" and all(c.font.b for c in ws[1])
    widths = {k: v.width for k, v in ws.column_dimensions.items()}
    assert widths["B"] > widths["A"] > widths["C"] and widths["B"] <= service.MAX_WIDTH


@pytest.mark.parametrize("fmt", ["xlsx", "csv"])
def test_formula_injection_is_escaped_with_a_leading_quote(fmt):
    rows = [{"date": v, "narration": "n", "amount": "1"} for v in HOSTILE]
    columns = [{"field": "date", "header": "=BAD()"}, *COLUMNS[1:]]
    data, _ = render(fmt, rows, columns)
    got = [r[0] for r in grid_of(fmt, data)]
    if fmt == "xlsx":  # XML parsing turns a stored CR into LF; the quote in front is what matters
        got = [v.replace("\n", "\r") for v in got]
    assert got == ["'=BAD()", *("'" + v for v in HOSTILE)]
    if fmt == "xlsx":  # never a formula cell, whatever the text
        assert {c.data_type for r in sheet(data).iter_rows() for c in r} == {"s"}


@pytest.mark.parametrize("fmt", ["xlsx", "csv"])
def test_amounts_and_dates_are_not_mangled_by_the_injection_guard(fmt):
    data, _ = render(fmt, [{"date": v, "narration": "n", "amount": v} for v in SAFE])
    assert [r[2] for r in grid_of(fmt, data)[1:]] == SAFE


def test_illegal_xml_control_characters_do_not_break_xlsx():
    assert sheet(render("xlsx", [{"date": "a\x00b\x07c", "narration": "n", "amount": "1"}])[0])["A2"].value == "abc"


def test_watermark_xlsx_note_row_csv_last_row_md_footer():
    mark = "Trial: first rows only"
    ws = sheet(render("xlsx", watermark=mark)[0])
    assert ws["A1"].value == mark and ws["A2"].value == "Date" and ws.freeze_panes == "A3"
    rows = grid_of("csv", render("csv", watermark=mark)[0])
    assert rows[-1] == [mark, "", ""] and len(rows) == 1 + 8 + 1
    assert render("md", watermark=mark)[0].decode().endswith(f"\n\n{mark}\n")
    assert "Trial" not in render("md")[0].decode() + render("csv")[0].decode()


def test_unsupported_format_and_ceilings_are_non_retryable_errors():
    with pytest.raises(RenderError) as e:
        render("pdf")
    assert (e.value.code, e.value.status) == ("unsupported_format", 422)
    with pytest.raises(RenderError) as e:
        render("csv", [{}] * (service.MAX_ROWS + 1))
    assert e.value.code == "too_many_rows"
    with pytest.raises(RenderError) as e:
        render("csv", [], [{"field": str(i), "header": "h"} for i in range(service.MAX_COLUMNS + 1)])
    assert e.value.code == "too_many_columns"
    with pytest.raises(RenderError) as e:
        render("xlsx", [{"date": "x" * 32768}])
    assert e.value.code == "cell_too_long"


def test_max_rows_applies_before_the_row_ceiling():
    assert len(grid_of("csv", render("csv", [{}] * (service.MAX_ROWS + 5), max_rows=2)[0])) == 3


def test_no_columns_gives_an_empty_but_valid_file():
    assert render("md", [], [])[0] == b""
    assert sheet(render("xlsx", [], [])[0]).max_row == 1
    assert render("csv", [{"a": "1"}], [])[0] == b"\xef\xbb\xbf\r\n\r\n"
