"""Word (.docx) is read natively (no OCR): body paragraphs and tables become positioned blocks, so the doc_table module finds
the table. Files are built here with python-docx; hostile ones (zip bomb, macros, legacy .doc, broken zip) are small
synthetic zips, with the limits lowered instead of building huge files."""
import io
import zipfile

import pytest
from docx import Document
from fastapi.testclient import TestClient
from PIL import Image

from modules.doc_table import service as table
from modules.doc_table.schemas import Ocr
from modules.ocr_liteparse import service, word
from modules.ocr_liteparse.app import create_app

HEADER = ["Date", "Narration", "Debit", "Credit", "Balance"]
ROWS = [
    ["01/04/2026", "Opening balance", "", "", "10,000.00"],
    ["02/04/2026", "UPI payment to Ramesh Stores", "1,250.00", "", "8,750.00"],
    ["03/04/2026", "Salary credit", "", "25,000.00", "33,750.00"],
]


def save(doc) -> bytes:
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def statement(rows=ROWS, header=HEADER, before=("Account Name: Mr. A B Example", "Account Number: 0006950122"),
              after=("Closing Balance: 33,750.00", "This is a computer generated statement.")) -> bytes:
    doc = Document()
    for text in before:
        doc.add_paragraph(text)
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    for cell, text in zip(t.rows[0].cells, header):
        cell.text = text
    for row, values in zip(t.rows[1:], rows):
        for cell, text in zip(row.cells, values):
            cell.text = text
    for text in after:
        doc.add_paragraph(text)
    return save(doc)


def client() -> TestClient:
    return TestClient(create_app(object()))  # a .docx never reaches the OCR engine


def read(data: bytes) -> dict:
    response = client().post("/extract", content=data)
    assert response.status_code == 200, response.text
    return response.json()


def zipped(files: dict[str, bytes | str], compression=zipfile.ZIP_DEFLATED) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression) as z:
        for name, content in files.items():
            z.writestr(name, content)
    return out.getvalue()


def test_a_word_table_becomes_the_same_table_doc_table_reads_from_a_pdf():
    ocr = read(statement())
    columns, rows, _ = table.parse(Ocr(**ocr))
    assert [c["header"] for c in columns] == HEADER
    assert [[r[c["field"]] for c in columns] for r in rows] == ROWS


def test_paragraphs_before_and_after_the_table_are_document_details():
    details = table.parse(Ocr(**read(statement())))[2]
    assert [(d["label"], d["value"], d["place"]) for d in details] == [
        ("Account Name", "Mr. A B Example", "before"), ("Account Number", "0006950122", "before"),
        ("Closing Balance", "33,750.00", "after"), ("This is a computer generated statement.", "", "after"),
    ]


def test_gujarati_and_hindi_come_out_verbatim():
    rows = [["૦૧/૦૪/૨૦૨૬", "ભાડું ચૂકવ્યું", "1,250.00", "", "8,750.00"], ["02/04/2026", "किराया जमा", "", "2,000.00", "10,750.00"]]
    ocr = read(statement(rows, ["તારીખ", "વિગત", "Debit", "Credit", "Balance"], before=("ખાતાધારક: શ્રી રમેશ પટેલ",), after=("नोट: यह एक नमूना है",)))
    texts = [b["text"] for p in ocr["pages"] for b in p["blocks"]]
    for want in ("તારીખ", "ભાડું ચૂકવ્યું", "किराया जमा", "૦૧/૦૪/૨૦૨૬", "ખાતાધારક: શ્રી રમેશ પટેલ", "नोट: यह एक नमूना है"):
        assert want in texts
    columns, parsed, _ = table.parse(Ocr(**ocr))
    assert [r[columns[1]["field"]] for r in parsed] == ["ભાડું ચૂકવ્યું", "किराया जमा"]


def test_merged_cells_and_a_wrapped_cell_stay_one_row():
    doc = Document()
    t = doc.add_table(rows=3, cols=5)
    for cell, text in zip(t.rows[0].cells, HEADER):
        cell.text = text
    values = ["02/04/2026", "NEFT payment to a vendor with a very long reference number that wraps in its cell " * 3, "1,250.00", "", "8,750.00"]
    for cell, text in zip(t.rows[1].cells, values):
        cell.text = text
    t.rows[2].cells[0].merge(t.rows[2].cells[1]).text = "Closing"
    t.rows[2].cells[4].text = "8,750.00"
    columns, rows, details = table.parse(Ocr(**read(save(doc))))
    # the undated closing-balance line leaves the table for the details; the wrapped cell stays one row
    assert len(rows) == 1 and rows[0][columns[1]["field"]] == values[1].strip()
    assert any("Closing" in d["label"] + d["value"] for d in details)


def test_pages_are_estimated_from_the_layout_and_page_breaks():
    short = read(statement())
    assert [p["page"] for p in short["pages"]] == [1]
    doc = Document()
    doc.add_paragraph("first")
    doc.add_page_break()
    doc.add_paragraph("second")
    assert len(read(save(doc))["pages"]) == 2
    doc = Document()
    for _ in range(300):
        doc.add_paragraph("A line of text that fills part of a line. " * 3)
    assert len(read(save(doc))["pages"]) > 3
    assert len(read(save(Document()))["pages"]) == 1  # nothing in it is still one page


def test_more_than_fifty_estimated_pages_is_page_limit():
    doc = Document()
    for _ in range(60):
        doc.add_paragraph("x")
        doc.add_page_break()
    response = client().post("/extract", content=save(doc))
    assert response.status_code == 422 and response.json()["code"] == "page_limit"


def png(w=60, h=30) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (w, h), "red").save(out, "PNG")
    return out.getvalue()


def test_an_embedded_picture_is_returned_like_a_pdf_picture_and_never_ocred(tmp_path):
    doc = Document()
    path = tmp_path / "logo.png"
    path.write_bytes(png())
    doc.add_picture(str(path))
    doc.add_paragraph("Account Name: Mr. A")
    body = read(save(doc))
    assert len(body["images"]) == 1
    image = body["images"][0]
    assert image["format"] == "png" and image["page"] == 1
    assert [b["text"] for b in body["pages"][0]["blocks"]] == ["Account Name: Mr. A"], "the text in a picture is not read"


def test_a_picture_that_is_the_whole_page_is_left_out_like_a_scan(tmp_path):
    doc = Document()
    path = tmp_path / "scan.png"
    path.write_bytes(png(600, 800))
    doc.add_picture(str(path), width=int(7 * 914400), height=int(10 * 914400))
    assert "images" not in read(save(doc))


def test_a_hyperlink_is_read_as_its_text_and_never_followed():
    doc = Document()
    p = doc.add_paragraph("see ")
    part = doc.part
    rid = part.relate_to("http://127.0.0.1:9/should-not-be-fetched", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), rid)
    run = OxmlElement("w:r")
    text = OxmlElement("w:t")
    text.text = "the statement"
    run.append(text)
    link.append(run)
    p._p.append(link)
    assert [b["text"] for b in read(save(doc))["pages"][0]["blocks"]] == ["see the statement"]


# ---- hostile and unsupported files -------------------------------------------------------------------------------

def test_a_zip_bomb_is_refused_before_it_is_parsed(monkeypatch):
    monkeypatch.setattr(word, "MAX_UNZIPPED", 1_000_000)
    good = zipfile.ZipFile(io.BytesIO(statement())).read("[Content_Types].xml")
    bomb = zipped({"[Content_Types].xml": good, "word/document.xml": b" " * 2_000_000})
    assert len(bomb) < 20_000
    response = client().post("/extract", content=bomb)
    assert response.status_code == 422 and response.json()["code"] == "too_much_text", response.text


def test_one_oversized_xml_part_and_too_many_entries_are_refused(monkeypatch):
    base = zipfile.ZipFile(io.BytesIO(statement()))
    parts = {n: base.read(n) for n in base.namelist()}
    monkeypatch.setattr(word, "MAX_XML", 1000)
    assert client().post("/extract", content=zipped(parts)).json()["code"] == "too_much_text"
    monkeypatch.setattr(word, "MAX_XML", 8 * 1024 * 1024)
    monkeypatch.setattr(word, "MAX_ENTRIES", 5)
    assert client().post("/extract", content=zipped(parts)).json()["code"] == "too_much_text"


def test_more_text_than_the_caps_is_too_much_text(monkeypatch):
    monkeypatch.setattr(service, "MAX_TEXT_ITEMS", 5)
    response = client().post("/extract", content=statement())
    assert response.status_code == 422 and response.json()["code"] == "too_much_text"
    monkeypatch.setattr(service, "MAX_TEXT_ITEMS", 20_000)
    monkeypatch.setattr(service, "MAX_TEXT_CHARS", 50)
    assert client().post("/extract", content=statement()).json()["code"] == "too_much_text"


def test_a_broken_zip_is_corrupt_file_not_a_500():
    data = statement()
    for body in (data[: len(data) // 2], b"PK\x03\x04not really a zip", data[:200] + b"\x00" * 50 + data[250:]):
        response = client().post("/extract", content=body)
        assert response.status_code == 422, response.text
        assert response.json() == {"code": "corrupt_file", "message": response.json()["message"], "retryable": False}


def test_a_zip_that_holds_a_broken_document_is_corrupt_file():
    base = zipfile.ZipFile(io.BytesIO(statement()))
    parts = {n: base.read(n) for n in base.namelist()}
    parts["word/document.xml"] = b"<w:document><not closed"
    response = client().post("/extract", content=zipped(parts))
    assert response.status_code == 422 and response.json()["code"] == "corrupt_file"


def test_a_docx_with_a_missing_part_the_package_needs_is_corrupt_file():
    base = zipfile.ZipFile(io.BytesIO(statement()))
    parts = {n: base.read(n) for n in base.namelist() if n != "_rels/.rels"}
    response = client().post("/extract", content=zipped(parts))
    assert response.status_code == 422 and response.json()["code"] == "corrupt_file"


def test_a_macro_enabled_document_is_refused_and_a_zip_that_is_not_word_is_unsupported():
    base = zipfile.ZipFile(io.BytesIO(statement()))
    parts = {n: base.read(n) for n in base.namelist()}
    macro = dict(parts, **{"word/vbaProject.bin": b"\xd0\xcf\x11\xe0 macros"})
    response = client().post("/extract", content=zipped(macro))
    assert response.status_code == 415 and response.json()["code"] == "unsupported_type" and "macro" in response.json()["message"]
    macro_type = dict(parts, **{"[Content_Types].xml": parts["[Content_Types].xml"].replace(b"document.main+xml", b"document.macroEnabled.main+xml")})
    assert client().post("/extract", content=zipped(macro_type)).status_code == 415
    for other in ({"a.txt": "hello"}, {"xl/workbook.xml": "<x/>", "[Content_Types].xml": "<Types/>"}):
        response = client().post("/extract", content=zipped(other))
        assert response.status_code == 415 and response.json()["code"] == "unsupported_type"


def test_a_legacy_doc_or_a_locked_word_file_is_unsupported_with_a_clear_message():
    for ole in (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 600,):
        response = client().post("/extract", content=ole)
        assert response.status_code == 415, response.text
        body = response.json()
        assert body["code"] == "unsupported_type" and ".docx" in body["message"] and body["retryable"] is False


def test_nothing_is_written_to_disk_by_a_hostile_entry_name(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    base = zipfile.ZipFile(io.BytesIO(statement()))
    parts = {n: base.read(n) for n in base.namelist()}
    parts["../../evil.txt"] = b"x"
    parts["/abs/evil.txt"] = b"x"
    client().post("/extract", content=zipped(parts))
    assert list(tmp_path.iterdir()) == [] and not (tmp_path.parent / "evil.txt").exists()
