import csv

import pytest

KIND = "export"

COLUMNS = [{"field": "date", "header": "Date"}, {"field": "amount", "header": "Amount"}]
ROWS = [{"date": f"2026-04-{d:02d}", "amount": d * 10} for d in range(1, 9)]
CONTENT_TYPES = {"xlsx": "spreadsheetml", "csv": "text/csv", "md": "markdown"}


def render(client, fmt, **options):
    return client.post("/render", json={"rows": ROWS, "columns": COLUMNS, "format": fmt, "options": options})


def test_xlsx_csv_and_md_are_supported(http):
    assert {"xlsx", "csv", "md"} <= set(http.get("/manifest").json()["capabilities"])


@pytest.mark.parametrize("fmt", ["xlsx", "csv", "md"])
def test_render_returns_file_bytes(http, fmt):
    response = render(http, fmt)
    assert response.status_code == 200, response.text[:200]
    assert CONTENT_TYPES[fmt] in response.headers["content-type"]
    assert response.content


def test_xlsx_is_a_zip_container(http):
    assert render(http, "xlsx").content[:2] == b"PK"


def test_csv_max_rows_limits_data_rows(http):
    lines = render(http, "csv", max_rows=5).text.strip().splitlines()
    assert len(lines) == 1 + 5, "header plus five data rows"
    # a UTF-8 BOM in front is allowed (Excel needs it for Gujarati and Hindi); fields may be quoted (csv.QUOTE_ALL)
    assert next(csv.reader([lines[0].lstrip("\ufeff")])) == ["Date", "Amount"]


def test_md_has_header_row_and_separator(http):
    lines = render(http, "md", max_rows=5).text.strip().splitlines()
    assert lines[0].startswith("|") and "Date" in lines[0] and "Amount" in lines[0]
    assert set(lines[1].replace("|", "").replace(" ", "")) <= {"-", ":"}
    assert len(lines) == 2 + 5


def test_watermark_option_is_accepted(http):
    assert render(http, "csv", watermark="DEMO").status_code == 200


def test_unsupported_format_is_unsupported_format_error(http, assert_error):
    body = assert_error(render(http, "no-such-format"))
    assert body["code"] == "unsupported_format"


def test_render_accepts_details_and_images(http):
    body = {"rows": ROWS, "columns": COLUMNS, "format": "xlsx",
            "details": [{"label": "Account Name", "value": "Mr. A B Example", "place": "before"}],
            "images": [{"data": "iVBORw0KGgo="}]}
    assert http.post("/render", json=body).status_code == 200
