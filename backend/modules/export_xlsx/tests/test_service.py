"""Pure tests of export_xlsx/service.py: no HTTP. xlsx output is read back with openpyxl."""
import csv
import io

import pytest
from openpyxl import load_workbook
from PIL import Image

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


def test_md_cannot_turn_text_into_html_links_or_images():
    hostile = '<img src=x onerror=alert(1)> [a](http://x) ![i](http://x/p.png) `c` &amp; x>y'
    out = render("md", [{"date": hostile, "narration": "n", "amount": "1"}], [{"field": "date", "header": "<b>H</b>"}, *COLUMNS[1:]])[0].decode()
    assert out.splitlines()[0] == "| &lt;b&gt;H&lt;/b&gt; | Narration | Amount |"
    assert out.splitlines()[2] == ("| &lt;img src=x onerror=alert(1)&gt; \\[a\\](http://x) \\!\\[i\\](http://x/p.png) \\`c\\` &amp;amp; x&gt;y | n | 1 |")
    assert "<" not in out.replace("<br>", "")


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


def test_xlsx_amounts_become_numbers_while_codes_stay_text():
    ws = sheet(render("xlsx", [{"date": "1", "narration": "n", "amount": "2,13,530.00"}, {"date": "2", "narration": "n", "amount": "007"}])[0])
    assert ws["C2"].value == 213530.0 and ws["C2"].data_type == "n" and ws["C2"].number_format == "#,##0.00"
    assert ws["C3"].value == "007" and ws["C3"].data_type == "s" and ws["C3"].number_format == "@"
    assert ws["A2"].value == "1" and ws["A2"].data_type == "s" and ws["A2"].number_format == "@"


def test_xlsx_parses_bank_amount_formats_and_keeps_non_money_columns_as_text():
    cols = [
        {"field": "value_dt", "header": "Value Dt"},
        {"field": "chq_no", "header": "Chq./Ref.No."},
        {"field": "withdrawal", "header": "Withdrawal Amt."},
        {"field": "deposit", "header": "Deposit Amt."},
        {"field": "balance", "header": "Closing Balance"},
    ]
    rows = [
        {"value_dt": "01/04/2026", "chq_no": "000123", "withdrawal": "1,200.50", "deposit": "", "balance": "₹48,750.00 Cr"},
        {"value_dt": "02/04/2026", "chq_no": "9876543210123", "withdrawal": "(980.25)", "deposit": "2,500.00", "balance": "50,269.75"},
        {"value_dt": "03/04/2026", "chq_no": "007", "withdrawal": "980.00-", "deposit": "1,000.00", "balance": "50,289.75 Dr"},
    ]
    ws = sheet(render("xlsx", rows, cols)[0])
    assert ws["A2"].data_type == "s" and ws["A2"].value == "01/04/2026"
    assert ws["B2"].data_type == "s" and ws["B2"].value == "000123"
    assert ws["B3"].data_type == "s" and ws["B3"].value == "9876543210123"
    assert ws["C2"].value == 1200.5 and ws["C2"].data_type == "n" and ws["C2"].number_format == "#,##0.00"
    assert ws["D2"].value is None
    assert ws["E2"].value == 48750.0 and ws["E2"].data_type == "n"
    assert ws["C3"].value == -980.25 and ws["C3"].data_type == "n"
    assert ws["D3"].value == 2500.0 and ws["D3"].data_type == "n"
    assert ws["C4"].value == -980.0 and ws["C4"].data_type == "n"
    assert ws["E4"].value == -50289.75 and ws["E4"].data_type == "n"
    assert sum(ws[f"D{r}"].value or 0 for r in range(2, 5)) == 3500.0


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
    # csv also guards the part after a tab, so "\t=1" becomes "'\t'=1" there
    assert got == ["'=BAD()", *("'" + (v.replace("\t=", "\t'=") if fmt == "csv" else v) for v in HOSTILE)]
    if fmt == "xlsx":  # never a formula cell, whatever the text
        assert {c.data_type for r in sheet(data).iter_rows() for c in r if c.column == 1} == {"s"}


@pytest.mark.parametrize("fmt", ["xlsx", "csv"])
def test_leading_line_feed_and_full_width_formula_signs_are_escaped(fmt):
    hostile = ["\n=1+1", "＝1+1", "＋1", "－1", "＠SUM(A1)"]  # LF, then U+FF1D, U+FF0B, U+FF0D, U+FF20
    data, _ = render(fmt, [{"date": v, "narration": "n", "amount": "1"} for v in hostile])
    got = [r[0] for r in grid_of(fmt, data)[1:]]
    assert [g.lstrip("'") for g in got] == hostile and all(g.startswith("'") for g in got)


def test_csv_guards_formulas_after_semicolon_and_tab_inside_a_value():
    hostile = ["a;=1+1", "a;@SUM(A1)", "a\t=1", "a;b;+2", "x;-cmd|' /C calc'!A0"]
    data, _ = render("csv", [{"date": v, "narration": "n", "amount": "1"} for v in hostile])
    assert [r[0] for r in grid_of("csv", data)[1:]] == ["a;'=1+1", "a;'@SUM(A1)", "a\t'=1", "a;b;'+2", "x;'-cmd|' /C calc'!A0"]
    assert [r[0] for r in grid_of("csv", render("csv", [{"date": "a;-5;b", "narration": "n", "amount": "1"}])[0])[1:]] == ["a;-5;b"]


def test_csv_quotes_every_field():
    data = render("csv")[0].decode("utf-8-sig")
    assert data.splitlines()[0] == '"Date","Narration","Amount"' and data.splitlines()[1] == '"01/04/2026","Row 1","1,000.50"'


@pytest.mark.parametrize("fmt", ["xlsx", "csv"])
def test_amounts_and_dates_are_not_mangled_by_the_injection_guard(fmt):
    data, _ = render(fmt, [{"date": v, "narration": "n", "amount": v} for v in SAFE])
    if fmt == "csv":
        assert [r[2] for r in grid_of(fmt, data)[1:]] == SAFE
    else:
        assert [r[0] for r in grid_of(fmt, data)[1:]] == SAFE  # non-money column keeps strings verbatim


def test_illegal_xml_control_characters_do_not_break_xlsx():
    assert sheet(render("xlsx", [{"date": "a\x00b\x07c", "narration": "n", "amount": "1"}])[0])["A2"].value == "abc"


def test_noncharacters_fffe_ffff_do_not_make_an_invalid_workbook():
    row = {"date": "a\ufffeb\uffffc", "narration": "n", "amount": "1"}
    data = render("xlsx", [row], details=[{"label": "L\uffff", "value": "\ufffeV", "place": "before"}])[0]
    cells = [c.value for r in sheet(data).iter_rows() for c in r]
    assert "abc" in cells and "L" in cells and "V" in cells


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


def picture(size=(400, 100), fmt="PNG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size).save(buf, fmt)
    return buf.getvalue()


PNG = picture()
BEFORE = [{"label": "Account Name", "value": "Mr. A B Example", "place": "before"},
          {"label": "Branch", "value": "", "place": "before"}]
AFTER = [{"label": "This is a computer generated statement.", "value": "", "place": "after"}]


def shown(img) -> tuple[int, int]:  # the size on the sheet in px (the anchor's extent, in EMU: 9525 per px)
    return img.anchor.ext.width // 9525, img.anchor.ext.height // 9525


def header_row_index(ws) -> int:  # 0-based row of the bold header
    return next(i for i, r in enumerate(ws.iter_rows()) if r[0].font.b and r[0].value == "Date")


def test_xlsx_without_details_or_images_is_laid_out_as_today():
    data = render("xlsx")[0]
    assert sheet(data).freeze_panes == "A2" and grid_of("xlsx", data)[0] == ["Date", "Narration", "Amount"]


def test_details_wrap_the_table_in_reading_order():
    data = render("xlsx", details=BEFORE + AFTER)[0]
    g, ws = grid_of("xlsx", data), sheet(data)
    assert g[0][:2] == ["Account Name", "Mr. A B Example"] and g[1][0] == "Branch" and g[1][1] is None
    assert g[2] == [None] * 3 and g[3] == ["Date", "Narration", "Amount"]
    assert g[3 + 8 + 1] == [None] * 3 and g[-1][0] == AFTER[0]["label"]
    assert ws.freeze_panes is None and ws["A4"].font.b and not ws["A1"].font.b


def test_only_after_details_keep_the_freeze_pane():
    assert sheet(render("xlsx", details=AFTER)[0]).freeze_panes == "A2"


def test_image_is_at_the_top_once_and_scaled():
    ws = sheet(render("xlsx", images=[PNG], details=BEFORE)[0])
    assert len(ws._images) == 1 and ws._images[0].anchor._from.row == 0
    assert shown(ws._images[0]) == (240, 60)
    assert header_row_index(ws) > 60 // 20  # the table starts below the picture
    assert ws.freeze_panes is None


def test_small_picture_is_not_enlarged_and_images_stack():
    ws = sheet(render("xlsx", images=[picture((100, 40), "JPEG"), picture((30, 30), "GIF")])[0])
    assert [shown(i) for i in ws._images] == [(100, 40), (30, 30)]
    assert [i.anchor._from.row for i in ws._images] == [0, 2]  # 40px is 2 empty rows


def test_trial_note_stays_in_row_1_above_the_image():
    ws = sheet(render("xlsx", images=[PNG], watermark="DEMO")[0])
    assert ws["A1"].value == "DEMO" and ws._images[0].anchor._from.row == 1


def test_detail_formula_is_text():
    data = render("xlsx", details=[{"label": "=1+1", "value": "+2", "place": "before"}])[0]
    ws = sheet(data)
    assert grid_of("xlsx", data)[0][:2] == ["'=1+1", "'+2"]
    assert ws["A1"].data_type == "s" and ws["A1"].number_format == "@" and ws["B1"].number_format == "@"


def test_trial_limit_cuts_table_rows_only():
    g = grid_of("xlsx", render("xlsx", max_rows=2, details=BEFORE + AFTER)[0])
    assert len([r for r in g if r[0] and r[0].endswith("/04/2026")]) == 2
    assert [r[0] for r in g if r[0] in ("Account Name", "Branch", AFTER[0]["label"])] == ["Account Name", "Branch", AFTER[0]["label"]]


def test_details_without_a_table():
    g = grid_of("xlsx", render("xlsx", columns=[], rows=[], details=BEFORE + AFTER)[0])
    assert g[0][:2] == ["Account Name", "Mr. A B Example"] and g[-1][0] == AFTER[0]["label"]
    assert not any(c == "Date" for r in g for c in r)


def test_detail_labels_and_values_widen_columns_a_and_b():
    ws = sheet(render("xlsx", rows=[], details=[{"label": "L" * 30, "value": "V" * 45, "place": "before"}])[0])
    assert ws.column_dimensions["A"].width == 32 and ws.column_dimensions["B"].width == 47


def test_unreadable_image_is_skipped():
    assert sheet(render("xlsx", images=[b"not an image"])[0])._images == []


def test_truncated_huge_and_unsupported_pictures_are_skipped_the_rest_renders():
    huge = picture((service.MAX_IMAGE_PIXELS // 100 + 1, 100))  # one pixel over the bound, a few KB on disk
    data = render("xlsx", images=[b"", PNG[:60], huge, picture((50, 50), "BMP"), PNG])[0]
    ws = sheet(data)
    assert len(ws._images) == 1 and shown(ws._images[0]) == (240, 60)
    assert grid_of("xlsx", data)[-1] == ["08/04/2026", "Row 8", 8000.5]  # the table is still there


def test_more_than_20_images_is_refused():
    with pytest.raises(RenderError) as e:
        render("xlsx", images=[PNG] * 21)
    assert e.value.code == "too_many_images"
    with pytest.raises(RenderError) as e:
        render("xlsx", images=[b"x" * (service.MAX_IMAGE_BYTES // 2 + 1)] * 2)
    assert e.value.code == "too_many_images"


def test_too_many_or_too_long_details_are_refused():
    with pytest.raises(RenderError) as e:
        render("xlsx", details=[{"label": "a", "value": "", "place": "after"}] * (service.MAX_ROWS + 1))
    assert e.value.code == "too_many_rows"
    with pytest.raises(RenderError) as e:
        render("xlsx", details=[{"label": "a", "value": "x" * 32768, "place": "after"}])
    assert e.value.code == "cell_too_long"


@pytest.mark.parametrize("fmt", ["csv", "md"])
def test_csv_and_md_ignore_details_and_images(fmt):
    assert render(fmt, details=BEFORE, images=[PNG])[0] == render(fmt)[0]
