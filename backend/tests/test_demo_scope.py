"""Per-user scoping on demo tenants (DEMO_CLIENT_IDS): strangers sharing the public demo's tenant never see, read, edit,
delete, export or compare each other's jobs, parties or templates (always 404, never 403). Colleagues on a firm tenant
(not in DEMO_CLIENT_IDS) keep sharing the tenant's workspace."""
import pytest
from fastapi.testclient import TestClient

from tests.jobstate import finish
from tests.keys import FILE_KEY
from core.app import create_app
from core.config import Config
from core.results import JobResult

TOKENS = {"demo-1": ("demo", "google:1"), "demo-2": ("demo", "google:2"),
          "firm-1": ("firm", "google:3"), "firm-2": ("firm", "google:4")}
D1, D2 = {"Authorization": "Bearer demo-1"}, {"Authorization": "Bearer demo-2"}
F1, F2 = {"Authorization": "Bearer firm-1"}, {"Authorization": "Bearer firm-2"}
COLUMNS = [{"field": "date", "header": "Date"}, {"field": "amount", "header": "Amount"}]


@pytest.fixture
def client(tmp_path):
    config = Config(file_key=FILE_KEY, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "none.yaml"), tokens=TOKENS,
                    dev_login=True, demo_client_ids=frozenset({"demo"}))
    with TestClient(create_app(config)) as c:
        yield c


def done_job(client, headers) -> str:
    job = client.post("/jobs", headers=headers, files={"file": ("s.pdf", b"%PDF-1.4 test", "application/pdf")}).json()
    store = client.app.state.store
    tenant = "demo" if headers in (D1, D2) else "firm"
    store.save_result(tenant, job["id"], JobResult(COLUMNS, [{"date": "01/04/2026", "amount": "1"}], []))
    finish(store, job["id"], "done")
    return job["id"]


def assert_404(r):
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"


def test_demo_strangers_cannot_reach_each_others_jobs(client):
    mine, other = done_job(client, D1), done_job(client, D1)
    assert [j["id"] for j in client.get("/jobs", headers=D2).json()] == []
    assert {j["id"] for j in client.get("/jobs", headers=D1).json()} == {mine, other}
    assert_404(client.get(f"/jobs/{mine}", headers=D2))
    assert_404(client.get(f"/jobs/{mine}/file", headers=D2))
    assert_404(client.get(f"/jobs/{mine}/result", headers=D2))
    assert_404(client.patch(f"/jobs/{mine}/result", headers=D2, json={"base_revision": 1, "rows": []}))
    assert_404(client.get(f"/jobs/{mine}/export?format=csv", headers=D2))
    assert_404(client.post("/compare", headers=D2, json={"job_id_1": mine, "job_id_2": other}))
    assert client.post(f"/jobs/{mine}/drive/retry", headers=D2).status_code == 404  # owner-only anyway (test_drive)
    assert_404(client.delete(f"/jobs/{mine}", headers=D2))
    assert client.get(f"/jobs/{mine}", headers=D1).status_code == 200  # untouched for its owner
    assert client.get(f"/jobs/{mine}/result", headers=D1).status_code == 200
    assert client.delete(f"/jobs/{mine}", headers=D1).status_code == 204


def test_demo_strangers_have_their_own_parties_and_templates(client):
    party = client.post("/parties", headers=D1, json={"name": "Acme Traders"}).json()
    assert client.get("/parties", headers=D2).json() == []
    theirs = client.post("/parties", headers=D2, json={"name": "Acme Traders"}).json()
    assert theirs["id"] != party["id"]  # the same name is a separate party, never the stranger's
    up = client.post("/jobs", headers=D2, data={"party_id": party["id"]},
                     files={"file": ("s.pdf", b"%PDF-1.4 test", "application/pdf")})
    assert_404(up)
    template = client.post("/templates", headers=D1, json={"name": "HDFC", "party_id": None,
                                                           "mapping": {"date": "Txn Date"}})
    assert template.status_code == 200, template.text
    tid = template.json()["id"]
    assert client.get("/templates", headers=D2).json() == []
    assert_404(client.get(f"/templates/{tid}", headers=D2))
    assert_404(client.delete(f"/templates/{tid}", headers=D2))
    up = client.post("/jobs", headers=D2, data={"template_id": tid},
                     files={"file": ("s.pdf", b"%PDF-1.4 test", "application/pdf")})
    assert_404(up)
    assert client.get(f"/templates/{tid}", headers=D1).status_code == 200


def test_firm_colleagues_still_share_the_tenant(client):
    job = done_job(client, F1)
    assert [j["id"] for j in client.get("/jobs", headers=F2).json()] == [job]
    assert client.get(f"/jobs/{job}", headers=F2).status_code == 200
    assert client.get(f"/jobs/{job}/file", headers=F2).status_code == 200
    assert client.get(f"/jobs/{job}/result", headers=F2).status_code == 200
    party = client.post("/parties", headers=F1, json={"name": "Acme Traders"}).json()
    assert client.get("/parties", headers=F2).json() == [party]
    assert client.delete(f"/jobs/{job}", headers=F2).status_code == 204
    assert client.get("/jobs", headers=F1).json() == []
