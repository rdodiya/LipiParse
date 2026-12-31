"""Word (.docx) through POST /jobs and the worker, over the real ocr and document modules (no stub): the upload is accepted
by its content (not its extension), stored as uploaded, read natively, and a wrong or hostile type is still refused before
the policy counts a scan."""
import contextlib
import io
import zipfile

import pytest
from docx import Document
from fastapi.testclient import TestClient

from contracts.stubs import create_stub, serve_in_thread
from core.app import create_app
from core.config import Config
from core.policy_client import Decision
from core.worker import run_once
from modules.doc_table.app import create_app as create_document
from modules.ocr_liteparse.app import create_app as create_ocr
from tests.keys import FILE_KEY

ORIGIN = "http://localhost:3000"
A = {"Authorization": "Bearer token-a"}
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
ROWS = [["02/04/2026", "UPI payment to Ramesh Stores", "1,250.00", "", "8,750.00"], ["03/04/2026", "Salary credit", "", "25,000.00", "33,750.00"]]


def statement() -> bytes:
    doc = Document()
    doc.add_paragraph("Account Name: Mr. A B Example")
    t = doc.add_table(rows=3, cols=5)
    for row, values in zip(t.rows, [["Date", "Narration", "Debit", "Credit", "Balance"]] + ROWS):
        for cell, text in zip(row.cells, values):
            cell.text = text
    doc.add_paragraph("Closing Balance: 33,750.00")
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


@contextlib.contextmanager
def system(tmp_path):
    with serve_in_thread(create_ocr(object())) as ocr, serve_in_thread(create_document()) as doc, serve_in_thread(create_stub("export")) as export:
        modules = tmp_path / "modules.yaml"
        modules.write_text(f"modules:\n  ocr: {ocr}\n  document.table: {doc}\n  export: {export}\n"
                           "pipelines:\n  table: [ocr, document.table, export]\n", encoding="utf-8")
        config = Config(file_key=FILE_KEY, cors_origin=ORIGIN, data_dir=str(tmp_path / "data"), modules_file=str(modules),
                        tokens={"token-a": ("tenant-a", "a@local")}, dev_login=True)
        with TestClient(create_app(config)) as client:
            yield client


def post(client, name, data, content_type=DOCX_TYPE):
    return client.post("/jobs", headers=A, files={"file": (name, data, content_type)})


def test_a_docx_upload_becomes_a_done_job_with_the_table_rows(tmp_path):
    with system(tmp_path) as client:
        data = statement()
        r = post(client, "statement.docx", data)
        assert r.status_code == 200, r.text
        job = r.json()
        assert run_once(client.app.state.store, client.app.state.registry) is True
        assert client.get(f"/jobs/{job['id']}", headers=A).json()["status"] == "done"
        result = client.get(f"/jobs/{job['id']}/result", headers=A).json()
        assert [c["header"] for c in result["columns"]] == ["Date", "Narration", "Debit", "Credit", "Balance"]
        assert [[row[c["field"]] for c in result["columns"]] for row in result["rows"]] == ROWS
        assert [(d["label"], d["value"], d["place"]) for d in result["details"]] == [
            ("Account Name", "Mr. A B Example", "before"), ("Closing Balance", "33,750.00", "after")]
        file = client.get(f"/jobs/{job['id']}/file", headers=A)  # the original, as uploaded, for download only
        assert file.content == data and file.headers["content-type"] == DOCX_TYPE
        assert "attachment" in file.headers["content-disposition"]


def test_the_type_is_decided_by_the_content_not_the_name(tmp_path):
    with system(tmp_path) as client:
        assert post(client, "statement.bin", statement(), "application/octet-stream").status_code == 200
        r = post(client, "statement.docx", b"just some text")
        assert r.status_code == 415 and r.json()["code"] == "unsupported_type"
        assert ".docx" in r.json()["message"]


def zipped(files: dict[str, bytes | str]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, content in files.items():
            z.writestr(name, content)
    return out.getvalue()


@pytest.mark.parametrize("what", ["xlsx", "docm", "plain zip", "legacy doc", "truncated"])
def test_other_office_files_are_415_with_a_clear_message(tmp_path, what):
    base = zipfile.ZipFile(io.BytesIO(statement()))
    parts = {n: base.read(n) for n in base.namelist()}
    body = {"xlsx": zipped({"[Content_Types].xml": "<Types/>", "xl/workbook.xml": "<x/>"}),
            "docm": zipped(dict(parts, **{"word/vbaProject.bin": b"macros"})),
            "plain zip": zipped({"a.txt": "hello"}),
            "legacy doc": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 600,
            "truncated": statement()[:300]}[what]
    with system(tmp_path) as client:
        r = post(client, "x.docx", body)
        assert r.status_code == 415, r.text
        assert r.json()["code"] == "unsupported_type" and r.json()["retryable"] is False
        assert client.get("/jobs", headers=A).json() == []
    if what == "docm":
        assert "Macro" in r.json()["message"]
    if what == "legacy doc":
        assert "Old Word" in r.json()["message"]


@pytest.mark.parametrize("what", ["one huge xml part", "all parts together", "too many parts"])
def test_a_docx_that_unpacks_past_the_ocr_limits_is_refused_before_it_is_stored_or_counted(tmp_path, what):
    base = zipfile.ZipFile(io.BytesIO(statement()))
    parts = {n: base.read(n) for n in base.namelist()}
    extra = {"one huge xml part": {"word/big.xml": b" " * (9 * 1024 * 1024)},
             "all parts together": {f"word/media/p{i}.bin": b" " * (9 * 1024 * 1024) for i in range(8)},
             "too many parts": {f"word/media/p{i}.bin": b"x" for i in range(501)}}[what]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in {**parts, **extra}.items():
            z.writestr(name, content)
    assert len(out.getvalue()) < 1024 * 1024  # the upload limit sees a small file
    with system(tmp_path) as client:
        asked = []
        client.app.state.policy.authorize = lambda *a, **k: asked.append(a) or Decision(True)
        r = post(client, "bomb.docx", out.getvalue())
        assert r.status_code == 422 and r.json()["code"] == "too_much_text" and r.json()["retryable"] is False, r.text
        assert asked == [] and client.get("/jobs", headers=A).json() == []
        assert post(client, "ok.docx", statement()).status_code == 200


def test_a_docx_the_module_cannot_read_fails_the_job_with_corrupt_file(tmp_path):
    base = zipfile.ZipFile(io.BytesIO(statement()))
    parts = {n: base.read(n) for n in base.namelist()}
    parts["word/document.xml"] = b"<w:document><not closed"
    with system(tmp_path) as client:
        job = post(client, "broken.docx", zipped(parts)).json()
        run_once(client.app.state.store, client.app.state.registry)
        got = client.get(f"/jobs/{job['id']}", headers=A).json()
        assert got["status"] == "failed" and got["error"]["code"] == "corrupt_file"
