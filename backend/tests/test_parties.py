"""Parties (Task B10): one workspace per client of the firm, scoped by tenant; jobs and history filter by party."""
import unicodedata

import pytest
from fastapi.testclient import TestClient

from tests.keys import FILE_KEY
from core.app import create_app
from core.config import Config

TOKENS = {"token-a": ("tenant-a", "a@local"), "token-b": ("tenant-b", "b@local"), "token-a2": ("tenant-a", "a2@local")}
A = {"Authorization": "Bearer token-a"}
A2 = {"Authorization": "Bearer token-a2"}
B = {"Authorization": "Bearer token-b"}
GUJARATI = "શાહ એન્ડ કંપની"


@pytest.fixture
def client(tmp_path):
    config = Config(file_key=FILE_KEY, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "none.yaml"), tokens=TOKENS, dev_login=True)
    with TestClient(create_app(config)) as c:
        yield c


def add(client, name, headers=A):
    return client.post("/parties", headers=headers, json={"name": name})


def upload(client, headers=A, **form):
    return client.post("/jobs", headers=headers, files={"file": ("statement.pdf", b"%PDF-1.4 test", "application/pdf")}, data=form)


def assert_invalid(response):
    assert response.status_code == 422, response.text
    assert response.json() == {"code": "invalid_request", "message": response.json()["message"], "retryable": False}


# ---- create and list -----------------------------------------------------------------------------------------------

def test_create_and_list_in_creation_order(client):
    assert client.get("/parties", headers=A).json() == []
    first, second = add(client, "Acme Traders"), add(client, "Zed Exports")
    assert first.status_code == 200 and set(first.json()) == {"id", "name"} and first.json()["name"] == "Acme Traders"
    assert client.get("/parties", headers=A).json() == [first.json(), second.json()]


def test_parties_need_a_token(client):
    assert client.get("/parties").status_code == 401
    assert client.post("/parties", json={"name": "x"}).status_code == 401


def test_party_of_other_tenant_not_visible(client):
    mine = add(client, "Acme Traders").json()
    assert client.get("/parties", headers=B).json() == []
    assert upload(client, B, party_id=mine["id"]).status_code == 404  # never accepted as a job's party
    assert upload(client, B, party_id=mine["id"]).json()["code"] == "not_found"
    assert client.get("/jobs", headers=B).json() == []
    # the other tenant may use the same name: a separate party with its own id
    theirs = add(client, "Acme Traders", B).json()
    assert theirs["id"] != mine["id"]
    assert client.get("/parties", headers=A).json() == [mine] and client.get("/parties", headers=B).json() == [theirs]
    # users of one tenant share its parties
    assert client.get("/parties", headers=A2).json() == [mine]
    assert upload(client, A2, party_id=mine["id"]).status_code == 200


def test_history_filters_by_party(client):
    p1, p2 = add(client, "Acme Traders").json(), add(client, "Zed Exports").json()
    j1 = upload(client, party_id=p1["id"]).json()
    j2 = upload(client, party_id=p2["id"]).json()
    j3 = upload(client).json()
    j4 = upload(client, party_id=p1["id"]).json()
    assert [j["party_id"] for j in (j1, j2, j3, j4)] == [p1["id"], p2["id"], None, p1["id"]]
    ids = lambda r: [j["id"] for j in r.json()]  # noqa: E731
    assert ids(client.get("/jobs", headers=A, params={"party_id": p1["id"]})) == [j4["id"], j1["id"]]  # newest first
    assert ids(client.get("/jobs", headers=A, params={"party_id": p2["id"]})) == [j2["id"]]
    assert ids(client.get("/jobs", headers=A)) == [j4["id"], j3["id"], j2["id"], j1["id"]]
    assert ids(client.get("/jobs", headers=A, params={"party_id": "no-such"})) == []
    # another tenant filtering by this tenant's party id sees nothing, and an empty filter means no filter
    assert client.get("/jobs", headers=B, params={"party_id": p1["id"]}).json() == []
    assert len(client.get("/jobs", headers=A, params={"party_id": ""}).json()) == 4


def test_job_party_id_is_validated_against_the_tenant(client):
    assert upload(client, party_id="nonsense").status_code == 404
    assert upload(client, party_id="../../etc").status_code == 404
    assert client.get("/jobs", headers=A).json() == []  # nothing was stored
    assert upload(client, party_id="").status_code == 200  # an empty field is no party (the frontend sends none)


# ---- names ---------------------------------------------------------------------------------------------------------

def test_name_is_trimmed_and_inner_whitespace_collapsed(client):
    r = add(client, "   Acme \u00a0  Traders \n")
    assert r.status_code == 422  # the newline is a control character
    r = add(client, "   Acme \u00a0  Traders  ")
    assert r.status_code == 200 and r.json()["name"] == "Acme Traders"


def test_duplicate_name_returns_the_existing_party_whatever_the_case(client):
    first = add(client, "Acme Traders").json()
    for again in ("Acme Traders", "  acme   TRADERS ", "ACME TRADERS"):
        r = add(client, again)
        assert r.status_code == 200 and r.json() == first
    assert len(client.get("/parties", headers=A).json()) == 1
    assert add(client, "Straße").json()["id"] == add(client, "STRASSE").json()["id"]  # case folding, not just ASCII lower()


@pytest.mark.parametrize("name", ["", "   ", "\u00a0\u2003", "a\x00b", "a\tb", "a\nb", "a\rb", "\x07bell", "a\u2028b", "a\u2029b", "a" * 121, "ક" * 121])
def test_bad_names_are_invalid_request(client, name):
    assert_invalid(add(client, name))
    assert client.get("/parties", headers=A).json() == []


def test_names_of_120_characters_and_other_scripts_are_fine(client):
    assert add(client, "x" * 120).status_code == 200
    assert add(client, "ક" * 120).status_code == 200
    assert add(client, "Café 🙂 & Co.").json()["name"] == "Café 🙂 & Co."
    zwj = "क्\u200dष"  # ZWJ and ZWNJ are format characters real Hindi and Gujarati text uses, not controls
    assert add(client, zwj).json()["name"] == zwj


def test_gujarati_party_name_round_trip(client):
    created = add(client, GUJARATI)
    assert created.status_code == 200 and created.json()["name"] == GUJARATI
    assert client.get("/parties", headers=A).json() == [created.json()]
    assert "application/json" in created.headers["content-type"]
    job = upload(client, party_id=created.json()["id"]).json()
    assert client.get("/jobs", headers=A, params={"party_id": created.json()["id"]}).json()[0]["id"] == job["id"]


def test_names_are_stored_normalized_so_composed_and_decomposed_are_one_party(client):
    composed, decomposed = "Caf\u00e9", unicodedata.normalize("NFD", "Caf\u00e9")
    assert composed != decomposed
    first = add(client, decomposed).json()
    assert first["name"] == composed and add(client, composed).json() == first


@pytest.mark.parametrize("body", [{}, {"name": None}, {"name": 5}, {"name": ["a"]}, {"nom": "x"}, ["x"], "x", None])
def test_wrong_body_shapes_are_invalid_request(client, body):
    assert_invalid(client.post("/parties", headers=A, json=body))


def test_unreadable_or_huge_body_is_invalid_request_not_500(client):
    json_headers = {**A, "Content-Type": "application/json"}
    assert_invalid(client.post("/parties", headers=json_headers, content=b"{not json"))
    assert_invalid(client.post("/parties", headers=json_headers, content=b"\xff\xfe"))
    assert_invalid(client.post("/parties", headers=json_headers, content=b'{"name": "' + b"x" * 100_000 + b'"}'))
    assert_invalid(client.post("/parties", headers=A))
    assert_invalid(client.post("/parties", headers=json_headers, content=b"[" * 2000 + b"]" * 2000))  # RecursionError
    assert_invalid(client.post("/parties", headers=json_headers, content=b'{"name": ' + b"[" * 1900 + b"]" * 1900 + b"}"))


def test_sql_in_a_name_is_just_text(client):
    evil = "x'); DROP TABLE parties;--"
    assert add(client, evil).json()["name"] == evil
    assert [p["name"] for p in client.get("/parties", headers=A).json()] == [evil]
