"""Templates (Task B13): a saved column mapping per party, applied by the worker after /parse and before the checks."""
import contextlib

import pytest
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from contracts.stubs import create_stub, serve_in_thread
from tests.keys import FILE_KEY
from core.app import create_app
from core.config import Config
from core.store import Store
from core.templates import apply_mapping
from core.worker import run_once

TOKENS = {"token-a": ("tenant-a", "a@local"), "token-b": ("tenant-b", "b@local")}
A = {"Authorization": "Bearer token-a"}
B = {"Authorization": "Bearer token-b"}
GUJARATI = "બેંક ઓફ બરોડા - ચાલુ ખાતું"
LAYOUT = {"c1": "Txn Date", "c2": "Particulars", "c3": "Debit", "c4": "Credit"}  # a header fix over the OCR's own headers


def table_ocr():
    """The ocr stub, except that /extract reads the uploaded text as a table: one line per row, cells split by `|`."""
    app = create_stub("ocr")

    @app.middleware("http")
    async def read_text(request, call_next):
        if request.url.path != "/extract":
            return await call_next(request)
        lines = (await request.body()).decode().splitlines()[1:]  # line 0 is the %PDF marker
        blocks = [{"text": cell, "bbox": [20 + 50 * x, 20 + 20 * y, 60 + 50 * x, 30 + 20 * y], "confidence": 0.99}
                  for y, line in enumerate(lines) for x, cell in enumerate(line.split("|"))]
        return JSONResponse({"pages": [{"page": 1, "width": 600, "height": 600, "blocks": blocks}]})

    return app


def pdf(*lines) -> bytes:
    return ("%PDF-1.4\n" + "\n".join(lines)).encode()


FILE_1 = pdf("Date|Narration|Debit|Credit", "01/04|Rent|500|0", "02/04|Salary|0|9000")
FILE_2 = pdf("Date|Narration|Debit|Credit", "03/05|Power|120|0")


@contextlib.contextmanager
def system(tmp_path):
    with serve_in_thread(table_ocr()) as ocr, serve_in_thread(create_stub("document")) as doc:
        yaml = tmp_path / "modules.yaml"
        yaml.write_text(f"modules:\n  ocr: {ocr}\n  document.table: {doc}\npipelines:\n  table: [ocr, document.table]\n", encoding="utf-8")
        config = Config(file_key=FILE_KEY, data_dir=str(tmp_path / "data"), modules_file=str(yaml), tokens=TOKENS, dev_login=True)
        with TestClient(create_app(config)) as client:
            yield client, client.app.state.store, client.app.state.registry


@pytest.fixture
def api(tmp_path):
    with system(tmp_path) as (client, store, registry):
        yield client, store, registry


def party(client, name="Acme Traders", headers=A) -> str:
    return client.post("/parties", headers=headers, json={"name": name}).json()["id"]


def save(client, name="HDFC layout", party_id=None, mapping=LAYOUT, headers=A):
    return client.post("/templates", headers=headers, json={"name": name, "party_id": party_id, "mapping": mapping})


def upload(client, data=FILE_1, headers=A, **form):
    return client.post("/jobs", headers=headers, files={"file": ("statement.pdf", data, "application/pdf")}, data=form)


def run(client, store, registry, data=FILE_1, headers=A, **form) -> dict:
    """Upload, let the worker run it, and return the result JSON."""
    r = upload(client, data, headers, **form)
    assert r.status_code == 200, r.text
    assert run_once(store, registry, sleep=lambda s: None) is True
    assert client.get(f"/jobs/{r.json()['id']}", headers=headers).json()["status"] == "done"
    return client.get(f"/jobs/{r.json()['id']}/result", headers=headers).json()


def shape(result):
    return [(c["field"], c["header"]) for c in result["columns"]]


def failed(result):
    return [c for c in result["checks"] if not c["ok"]]


# ---- the two named tests ---------------------------------------------------------------------------------------------

def test_template_applies_same_mapping_to_second_file(api):
    client, store, registry = api
    mapping = {"c3": "Debit", "c1": "Txn Date"}  # a header fix and a new order
    template = save(client, mapping=mapping).json()
    first = run(client, store, registry, FILE_1, template_id=template["id"])
    second = run(client, store, registry, FILE_2, template_id=template["id"])
    expected = [("c3", "Debit"), ("c1", "Txn Date"), ("c2", "Narration"), ("c4", "Credit")]  # mapped first, the rest after
    assert shape(first) == shape(second) == expected
    assert second["rows"] == [{"c3": "120", "c1": "03/05", "c2": "Power", "c4": "0"}]
    assert first["rows"][1] == {"c3": "0", "c1": "02/04", "c2": "Salary", "c4": "9000"}
    assert failed(second) == []  # the checks ran on the mapped table and found nothing wrong
    plain = run(client, store, registry, FILE_2)  # without a template nothing changes
    assert shape(plain) == [("c1", "Date"), ("c2", "Narration"), ("c3", "Debit"), ("c4", "Credit")]


def test_template_of_other_party_not_visible(api):
    client, store, registry = api
    p1, p2 = party(client, "Acme Traders"), party(client, "Zed Exports")
    mine = save(client, party_id=p1).json()
    assert [t["id"] for t in client.get("/templates", headers=A, params={"party_id": p1}).json()] == [mine["id"]]
    assert client.get("/templates", headers=A, params={"party_id": p2}).json() == []
    assert client.get("/templates", headers=A).json() == []  # without party_id: only templates saved with no party
    assert client.get("/templates", headers=B, params={"party_id": p1}).json() == []  # another tenant, even with the id
    # not usable for another party's file, nor by another tenant, and nothing is stored for the refused uploads
    refused = upload(client, party_id=p2, template_id=mine["id"])
    assert refused.status_code == 422 and refused.json()["code"] == "template_party_mismatch"
    assert upload(client, headers=B, template_id=mine["id"]).status_code == 404
    assert client.get("/jobs", headers=B).json() == [] and client.get("/jobs", headers=A).json() == []
    assert upload(client, party_id=p1, template_id=mine["id"]).status_code == 200


# ---- CRUD ------------------------------------------------------------------------------------------------------------

def test_crud_round_trip_with_gujarati_name(api):
    client, *_ = api
    p = party(client)
    created = save(client, name=GUJARATI, party_id=p, mapping={"c1": "તારીખ", "c2": "વિગત"})
    assert created.status_code == 200, created.text
    body = created.json()
    assert set(body) == {"id", "name", "party_id", "mapping"}
    assert body["name"] == GUJARATI and body["party_id"] == p and body["mapping"] == {"c1": "તારીખ", "c2": "વિગત"}
    assert client.get("/templates", headers=A, params={"party_id": p}).json() == [body]
    assert client.get(f"/templates/{body['id']}", headers=A).json() == body
    other = save(client, name="No party").json()
    assert other["party_id"] is None and client.get("/templates", headers=A).json() == [other]
    assert client.delete(f"/templates/{body['id']}", headers=A).status_code == 204
    assert client.get("/templates", headers=A, params={"party_id": p}).json() == []
    assert client.delete(f"/templates/{body['id']}", headers=A).status_code == 404
    assert client.get(f"/templates/{body['id']}", headers=A).status_code == 404


def test_templates_need_a_token(api):
    client, *_ = api
    assert client.get("/templates").status_code == 401
    assert client.post("/templates", json={}).status_code == 401
    assert client.delete("/templates/x").status_code == 401


def test_party_id_may_be_empty_and_must_belong_to_the_tenant(api):
    client, *_ = api
    assert save(client, party_id="").json()["party_id"] is None
    mine = party(client)
    refused = save(client, name="Other", party_id=mine, headers=B)
    assert refused.status_code == 404 and refused.json()["code"] == "not_found"
    assert save(client, name="Unknown", party_id="nope").status_code == 404
    assert client.get("/templates", headers=B).json() == []


@pytest.mark.parametrize("name", ["", "   ", "a\x00b", "a\nb", "a\tb", "a" * 121, 5, None, ["x"]])
def test_bad_names_are_422_and_nothing_is_saved(api, name):
    client, *_ = api
    r = save(client, name=name)
    assert r.status_code == 422 and r.json()["code"] == "invalid_request"
    assert client.get("/templates", headers=A).json() == []


@pytest.mark.parametrize("mapping", [
    None, [], "c1", 5, {}, {"c1": 5}, {"c1": None}, {"c1": ["x"]}, {"c1": {"a": "b"}}, {"": "x"}, {"c 1": "x"}, {"c1\n": "x"},
    {"c1": "bad\x00header"}, {"c1": "bad\nheader"}, {"c1": "x" * 201}, {"x" * 65: "x"}, {f"c{i}": "x" for i in range(201)},
    {"__proto__": "x"}, {"constructor": "x"}, {"c1": "a\u2028b"}])
def test_bad_mappings_are_422_and_nothing_is_saved(api, mapping):
    client, *_ = api
    r = save(client, mapping=mapping)
    assert r.status_code == 422 and r.json()["code"] == "invalid_request"
    assert client.get("/templates", headers=A).json() == []


@pytest.mark.parametrize("raw", [b"{not json", b"\xff\xfe", b"[]", b'"x"', b"null", b'{"name": "x", "mapping": {"c1": "a"}, "extra": 1}',
                                 b'{"name": "x", "mapping": {"c1": NaN}}', b'{"name": "x"}', b"", b"[" * 5000,
                                 b"[" * 2000 + b"]" * 2000, b'{"name": "x", "mapping": ' + b"{\"a\":" * 1500 + b"1" + b"}" * 1501])
def test_unreadable_bodies_are_422_not_500(api, raw):
    client, *_ = api
    r = client.post("/templates", headers={**A, "Content-Type": "application/json"}, content=raw)
    assert r.status_code == 422 and r.json()["code"] == "invalid_request"


def test_huge_body_is_refused_without_being_stored(api):
    client, *_ = api
    for size, status in ((100_000, 422), (300_000, 413)):  # over the route's 64 KB: 422; over the core's JSON ceiling: 413
        big = b'{"name": "x", "mapping": {"c1": "' + b"x" * size + b'"}}'
        assert client.post("/templates", headers={**A, "Content-Type": "application/json"}, content=big).status_code == status
    assert client.get("/templates", headers=A).json() == []


def test_hostile_strings_are_stored_inert(api):
    client, store, registry = api
    mapping = {"c1": "=HYPERLINK(\"http://x\")", "c2": "<script>alert(1)</script>", "c3": "x'); DROP TABLE templates;--", "c4": "@SUM(1)"}
    body = save(client, mapping=mapping).json()
    assert body["mapping"] == mapping  # text is data: stored and served as is (the export module guards formulas)
    assert client.get("/templates", headers=A).json() == [body]
    result = run(client, store, registry, template_id=body["id"])
    assert [h for _, h in shape(result)] == list(mapping.values())


def test_names_and_headers_are_normalized(api):
    client, *_ = api
    body = save(client, name="  Acme \u00a0 Layout  ", mapping={"c1": "Caf\u0065\u0301  Date "}).json()
    assert body["name"] == "Acme Layout" and body["mapping"] == {"c1": "Caf\u00e9 Date"}


def test_an_empty_header_is_allowed(api):
    client, *_ = api  # an OCR table can have a column with no header text, and "Save as template" sends it
    assert save(client, mapping={"c1": "", "c2": "Amount"}).status_code == 200


# ---- tenants and duplicates ------------------------------------------------------------------------------------------

def test_other_tenant_gets_404_on_get_delete_and_apply(api):
    client, store, registry = api
    mine = save(client).json()
    assert client.get(f"/templates/{mine['id']}", headers=B).status_code == 404
    assert client.delete(f"/templates/{mine['id']}", headers=B).status_code == 404
    assert client.get(f"/templates/{mine['id']}", headers=A).json() == mine  # the failed delete removed nothing
    refused = upload(client, headers=B, template_id=mine["id"])
    assert refused.status_code == 404 and refused.json()["code"] == "not_found"
    assert client.get("/templates", headers=B).json() == []


def test_duplicate_name_is_409_per_tenant_and_party_ignoring_case(api):
    client, *_ = api
    p1, p2 = party(client, "Acme Traders"), party(client, "Zed Exports")
    first = save(client, name="HDFC", party_id=p1).json()
    for again in ("HDFC", "  hdfc ", "Hdfc"):
        r = save(client, name=again, party_id=p1, mapping={"c1": "Other"})
        assert r.status_code == 409 and r.json()["code"] == "duplicate_name"
    assert client.get("/templates", headers=A, params={"party_id": p1}).json() == [first]  # the first one is untouched
    assert save(client, name="HDFC", party_id=p2).status_code == 200  # another party
    assert save(client, name="HDFC").status_code == 200  # no party
    assert save(client, name="hdfc").status_code == 409  # twice with no party
    assert save(client, name="HDFC", headers=B).status_code == 200  # another tenant
    assert client.delete(f"/templates/{first['id']}", headers=A).status_code == 204
    assert save(client, name="HDFC", party_id=p1).status_code == 200  # the name is free again


# ---- upload ----------------------------------------------------------------------------------------------------------

def test_party_mismatch_at_upload_is_422_and_nothing_is_stored(api):
    client, *_ = api
    p1, p2 = party(client, "Acme Traders"), party(client, "Zed Exports")
    t = save(client, party_id=p1).json()
    for form in ({"party_id": p2}, {}):  # another party's file, and a file with no party
        r = upload(client, template_id=t["id"], **form)
        assert r.status_code == 422 and r.json() == {"code": "template_party_mismatch", "message": r.json()["message"], "retryable": False}
    assert client.get("/jobs", headers=A).json() == []


def test_template_without_party_applies_to_any_job_and_unknown_id_is_404(api):
    client, *_ = api
    t = save(client).json()
    assert upload(client, party_id=party(client), template_id=t["id"]).status_code == 200
    assert upload(client, template_id=t["id"]).status_code == 200
    assert upload(client, template_id="").status_code == 200  # an empty field is no template
    for bad in ("nope", "../../etc"):
        r = upload(client, template_id=bad)
        assert r.status_code == 404 and r.json()["code"] == "not_found"
    assert len(client.get("/jobs", headers=A).json()) == 3


def test_job_records_template_id(api):
    client, store, _ = api
    t = save(client).json()
    job = upload(client, template_id=t["id"]).json()
    assert store.get_job("tenant-a", job["id"]).template_id == t["id"]
    assert store.get_job("tenant-a", upload(client).json()["id"]).template_id is None


def test_old_database_gains_the_template_column(tmp_path):
    db, files = str(tmp_path / "core.db"), str(tmp_path / "files")
    store = Store(db, files, file_key=FILE_KEY)
    with store._db() as conn:
        conn.execute("ALTER TABLE jobs DROP COLUMN template_id")  # what a B2-B12 database looks like
    store = Store(db, files, file_key=FILE_KEY)
    assert store.create_job("t", "u", "a.pdf", b"x", template_id="abc").template_id == "abc"


# ---- applying --------------------------------------------------------------------------------------------------------

def test_missing_column_is_a_failed_check_not_a_failed_job(api):
    client, store, registry = api
    t = save(client, mapping={"c1": "Txn Date", "c9": "Balance", "c8": "Cheque no"}).json()
    result = run(client, store, registry, template_id=t["id"])  # the job is done: run() asserts it
    assert shape(result) == [("c1", "Txn Date"), ("c2", "Narration"), ("c3", "Debit"), ("c4", "Credit")]
    notes = [c for c in failed(result) if c["id"].startswith("template_column_missing")]
    assert [c["id"] for c in notes] == ["template_column_missing-2", "template_column_missing-3"]
    assert "Balance" in notes[0]["message"] and "Cheque no" in notes[1]["message"]
    assert len({c["id"] for c in result["checks"]}) == len(result["checks"])  # the UI keys its list by id
    assert len(result["rows"]) == 2  # the data is all there


def test_deleted_template_before_the_worker_runs_is_a_failed_check_not_a_failed_job(api):
    client, store, registry = api
    t = save(client).json()
    job = upload(client, template_id=t["id"]).json()
    assert client.delete(f"/templates/{t['id']}", headers=A).status_code == 204
    run_once(store, registry, sleep=lambda s: None)
    assert client.get(f"/jobs/{job['id']}", headers=A).json()["status"] == "done"
    result = client.get(f"/jobs/{job['id']}/result", headers=A).json()
    assert [c["id"] for c in failed(result)] == ["template_unavailable"]
    assert shape(result)[0] == ("c1", "Date")  # not applied


def test_deleting_a_template_leaves_finished_jobs_alone(api):
    client, store, registry = api
    t = save(client).json()
    r = upload(client, template_id=t["id"]).json()
    run_once(store, registry, sleep=lambda s: None)
    before = client.get(f"/jobs/{r['id']}/result", headers=A).json()
    assert client.delete(f"/templates/{t['id']}", headers=A).status_code == 204
    assert client.get(f"/jobs/{r['id']}/result", headers=A).json() == before
    assert shape(before) == list(LAYOUT.items())


def test_template_is_applied_to_revision_1_only_edits_stay_as_saved(api):
    client, store, registry = api
    t = save(client, mapping={"c2": "Particulars"}).json()
    r = upload(client, template_id=t["id"]).json()
    run_once(store, registry, sleep=lambda s: None)
    first = client.get(f"/jobs/{r['id']}/result", headers=A).json()
    rows = [{"c2": "Edited"}, *first["rows"][1:]]
    second = client.patch(f"/jobs/{r['id']}/result", headers=A, json={"base_revision": 1, "rows": rows}).json()
    assert second["columns"] == first["columns"] and second["revision"] == 2


# ---- apply_mapping (pure) --------------------------------------------------------------------------------------------

COLUMNS = [{"field": "c1", "header": "Date"}, {"field": "c2", "header": "Narration"}, {"field": "c3", "header": "Debit"}]
ROWS = [{"c1": "01/04", "c2": "Rent", "c3": "5"}, {"c1": "02/04", "c2": "Pay"}]  # the second row is ragged


def test_unmapped_columns_are_kept_at_the_end_in_their_order():
    columns, rows, notes = apply_mapping(COLUMNS, ROWS, {"c3": "Amount"})
    assert columns == [{"field": "c3", "header": "Amount"}, {"field": "c1", "header": "Date"}, {"field": "c2", "header": "Narration"}]
    assert rows == [{"c3": "5", "c1": "01/04", "c2": "Rent"}, {"c1": "02/04", "c2": "Pay"}] and notes == []


def test_header_text_is_the_fallback_when_the_field_is_not_there():
    columns, rows, notes = apply_mapping(COLUMNS, ROWS, {"x1": "  DEBIT ", "x2": "narration"})
    assert columns == [{"field": "x1", "header": "  DEBIT "}, {"field": "x2", "header": "narration"}, {"field": "c1", "header": "Date"}]
    assert rows[0] == {"x1": "5", "x2": "Rent", "c1": "01/04"} and notes == []


def test_field_id_wins_over_header_text_and_a_column_is_used_once():
    mapping = {"c1": "Debit", "c3": "Debit"}  # c1 is taken by id; c3 by id; no column is picked twice
    columns, _, notes = apply_mapping(COLUMNS, ROWS, mapping)
    assert [c["field"] for c in columns] == ["c1", "c3", "c2"] and notes == []
    columns, _, notes = apply_mapping(COLUMNS, ROWS, {"c3": "Debit", "z": "Debit"})  # the only Debit column is used already
    assert [c["field"] for c in columns] == ["c3", "c1", "c2"] and [n["id"] for n in notes] == ["template_column_missing-2"]


def test_output_fields_are_always_unique():
    for mapping in ({"c1": "Debit"}, {"c2": "Date", "c1": "Narration"}, {"q": "Narration", "c2": "Debit"}, {"c3": "Date", "c1": "Date"}):
        columns, _, _ = apply_mapping(COLUMNS, ROWS, mapping)
        assert len({c["field"] for c in columns}) == len(columns) == 3
    # {"c1": "Debit"} takes column c1 by id (field id first), so the header only fixes the name: c1 is now called Debit
    assert apply_mapping(COLUMNS, ROWS, {"c1": "Debit"})[0][0] == {"field": "c1", "header": "Debit"}


def test_an_empty_header_never_matches_by_text():
    columns = [{"field": "c1", "header": ""}, {"field": "c2", "header": ""}]
    _, _, notes = apply_mapping(columns, [], {"x": ""})
    assert [n["id"] for n in notes] == ["template_column_missing-1"]


def test_input_is_not_modified():
    columns, rows = [dict(c) for c in COLUMNS], [dict(r) for r in ROWS]
    apply_mapping(columns, rows, {"c3": "Amount"})
    assert columns == COLUMNS and rows == ROWS
