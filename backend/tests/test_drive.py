"""Google Drive (Task B12): encrypted refresh tokens, OAuth state, background upload with retries, disconnect.
Google is never called: `app.state.drive_client` is a fake."""
import contextlib
import io
import logging
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from PIL import Image

from contracts.stubs import serve_in_thread
from tests.dbdump import db_text
from tests.jobstate import finish
from tests.keys import FILE_KEY
from core import drive, drive_worker
from core.app import create_app
from core.config import Config, load_config
from core.drive import DriveError
from core.results import JobResult
from modules.export_xlsx.app import create_app as create_export

ORIGIN = "http://localhost:3000"
TOKENS = {"token-a": ("tenant-a", "a@local"), "token-a2": ("tenant-a", "a2@local"), "token-b": ("tenant-b", "b@local")}
A, A2, B = ({"Authorization": f"Bearer {t}"} for t in ("token-a", "token-a2", "token-b"))
COLUMNS = [{"field": "date", "header": "Date"}, {"field": "amount", "header": "Amount"}]
ROWS = [{"date": "01/04/2026", "amount": "1,13,530.00"}]
REFRESH = "1//refresh-SECRET-abc123"
ACCESS = "ya29.access-SECRET-xyz789"
CODE = "4/auth-code-SECRET-qqq"
CLIENT_SECRET = "GOCSPX-client-secret-SECRET"
KEY = Fernet.generate_key().decode()


class FakeDrive:
    def __init__(self):
        self.uploads, self.revoked, self.exchanged = [], [], []
        self.fail = 0  # this many upload calls fail (transient)
        self.dead = False  # refresh answers invalid_grant
        self.revoke_fails = False

    def exchange(self, code, verifier):
        self.exchanged.append((code, verifier))
        return REFRESH

    def refresh(self, refresh_token):
        assert refresh_token == REFRESH
        if self.dead:
            raise DriveError("invalid_grant", dead=True)
        return ACCESS

    def upload(self, access_token, folder, filename, data, mime):
        assert access_token == ACCESS and folder == "LipiParse"
        if self.fail:
            self.fail -= 1
            raise DriveError("google_500")
        self.uploads.append((filename, data, mime))
        return f"file-{len(self.uploads)}"

    def revoke(self, token):
        self.revoked.append(token)
        if self.revoke_fails:
            raise DriveError("google_503")


def drive_config(tmp_path, **overrides) -> Config:
    values = dict(cors_origin=ORIGIN, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "modules.yaml"),
                  tokens=TOKENS, dev_login=True, drive_enabled=True, drive_client_id="cid.apps.googleusercontent.com",
                  drive_client_secret=CLIENT_SECRET, drive_redirect_uri="https://app.test/workspace/settings/",
                  drive_token_key=KEY)
    return Config(file_key=FILE_KEY, **{**values, **overrides})


@contextlib.contextmanager
def system(tmp_path, **overrides):
    with serve_in_thread(create_export()) as export:
        (tmp_path / "modules.yaml").write_text(f"modules:\n  export: {export}\n", encoding="utf-8")
        with TestClient(create_app(drive_config(tmp_path, **overrides))) as client:
            client.app.state.drive_client = fake = FakeDrive()
            yield client, client.app.state.store, fake


def done_job(store, tenant="tenant-a", user="a@local", name="statement.pdf", details=(), images=None):
    job = store.create_job(tenant, user, name, b"%PDF-1.4 original")
    store.save_result(tenant, job.id, JobResult(COLUMNS, ROWS, [], details=list(details), images=images))
    finish(store, job.id, "done")
    return job


def start(client, headers=A) -> dict:
    r = client.post("/me/drive/connect", headers=headers)
    assert r.status_code == 200, r.text
    return {k: v[0] for k, v in parse_qs(urlparse(r.json()["authorize_url"]).query).items()}


def connect(client, headers=A):
    q = start(client, headers)
    r = client.post("/me/drive/callback", headers=headers, json={"code": CODE, "state": q["state"]})
    assert r.status_code == 200 and r.json()["drive_connected"] is True, r.text
    return q


def run_drive(client, **options):
    s = client.app.state
    return drive_worker.run_once(s.store, s.registry, s.drive_client, s.drive_keys, **{"sleep": lambda _: None, **options})


def drive_status(client, job, headers=A):
    return client.get(f"/jobs/{job.id}", headers=headers).json()["drive_status"]


# ---- the three named tests ----

def test_failed_drive_upload_does_not_fail_export(tmp_path):
    with system(tmp_path) as (client, store, fake):
        connect(client)
        job = done_job(store)
        fake.fail = 99
        r = client.get(f"/jobs/{job.id}/export?format=xlsx", headers=A)
        assert r.status_code == 200 and r.content[:2] == b"PK"
        assert drive_status(client, job) == "pending"
        assert run_drive(client) is True
        assert store.get_job("tenant-a", job.id).status == "done"
        assert drive_status(client, job) == "failed"
        assert client.get(f"/jobs/{job.id}/export?format=xlsx", headers=A).status_code == 200  # still exports
        assert client.get(f"/jobs/{job.id}/result", headers=A).status_code == 200


def test_disconnect_deletes_token(tmp_path):
    with system(tmp_path) as (client, store, fake):
        connect(client)
        cipher = store.get_drive_token("tenant-a", "a@local").ciphertext
        with store._db() as db:  # core.db is encrypted now, so the stored token is read through the key
            assert [r[0] for r in db.execute("SELECT ciphertext FROM drive_tokens")] == [cipher]
        fake.revoke_fails = True  # best effort: Google refusing does not stop the disconnect
        r = client.delete("/me/drive", headers=A)
        assert r.status_code == 200 and r.json()["drive_connected"] is False
        assert fake.revoked == [REFRESH]
        assert store.get_drive_token("tenant-a", "a@local") is None
        with store._db() as db:  # the file bytes are ciphertext, so the wipe is: row gone, and deleted pages are zeroed
            assert db.execute("SELECT COUNT(*) FROM drive_tokens").fetchone()[0] == 0
            assert db.execute("PRAGMA secure_delete").fetchone()[0] == 1
        assert cipher not in db_text(store).encode()
        assert client.get("/me/settings", headers=A).json()["drive_connected"] is False


def test_token_not_in_logs(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    secrets = (REFRESH, ACCESS, CODE, CLIENT_SECRET, KEY)
    seen = []
    with system(tmp_path) as (client, store, fake):
        q = connect(client)
        job = done_job(store)
        seen.append(client.get(f"/jobs/{job.id}/export?format=xlsx", headers=A).headers)
        fake.fail = 99
        run_drive(client)
        fake.fail = 0
        seen.append(client.post(f"/jobs/{job.id}/drive/retry", headers=A).text)
        run_drive(client)
        assert drive_status(client, job) == "done"
        fake.dead = True
        second = done_job(store)
        seen.append(client.post(f"/jobs/{second.id}/drive/retry", headers=A).text)
        run_drive(client)
        assert drive_status(client, second) == "failed"
        connect(client)
        fake.revoke_fails = True
        seen.append(client.delete("/me/drive", headers=A).text)
        seen += [client.get("/me/settings", headers=A).text, client.get("/jobs", headers=A).text]
        with store._db() as db:
            seen.append(repr([tuple(r) for r in db.execute("SELECT * FROM audit")]))
    text = caplog.text + repr(seen)
    for secret in (*secrets, q["code_challenge"]):
        assert secret not in text
    assert "drive" in caplog.text  # the failures were logged, just without secrets


# ---- encryption and keys ----

def test_token_encrypted_at_rest(tmp_path):
    with system(tmp_path) as (client, store, fake):
        connect(client)
        rows = db_text(store)  # core.db bytes are ciphertext, so read the rows through the key
        assert "tenant-a" in rows and REFRESH not in rows
        cipher = store.get_drive_token("tenant-a", "a@local").ciphertext
        assert Fernet(KEY).decrypt(cipher).decode() == REFRESH


def test_wrong_key_cannot_decrypt_and_needs_reconnect(tmp_path, caplog):
    with system(tmp_path) as (client, store, fake):
        connect(client)
    other = Fernet.generate_key().decode()
    with system(tmp_path, drive_token_key=other) as (client, store, fake):
        job = done_job(store)
        assert client.get(f"/jobs/{job.id}/export?format=csv", headers=A).status_code == 200
        assert run_drive(client) is True  # no crash
        assert drive_status(client, job) == "failed" and not fake.uploads
        s = client.get("/me/settings", headers=A).json()
        assert s["drive_connected"] is False and s["drive_reconnect_needed"] is True
        assert "DRIVE_TOKEN_KEY" in caplog.text
    # Rotation: the new key first, the old one after it: old tokens still decrypt.
    with system(tmp_path, drive_token_key=f"{other},{KEY}") as (client, store, fake):
        store.set_drive_reconnect("tenant-a", "a@local", False)
        job = done_job(store)
        store.queue_drive_upload("tenant-a", job.id)
        run_drive(client)
        assert drive_status(client, job) == "done"


@pytest.mark.parametrize("env, named", [
    ({"DRIVE_TOKEN_KEY": ""}, "DRIVE_TOKEN_KEY"),
    ({"DRIVE_TOKEN_KEY": "not-a-fernet-key"}, "DRIVE_TOKEN_KEY"),
    ({"DRIVE_CLIENT_SECRET": ""}, "DRIVE_CLIENT_SECRET"),
    ({"DRIVE_CLIENT_ID": ""}, "DRIVE_CLIENT_ID"),
    ({"DRIVE_REDIRECT_URI": ""}, "DRIVE_REDIRECT_URI"),
])
def test_drive_enabled_needs_full_config(tmp_path, monkeypatch, env, named):
    full = {"DRIVE_ENABLED": "1", "DRIVE_CLIENT_ID": "cid", "DRIVE_CLIENT_SECRET": CLIENT_SECRET,
            "DRIVE_REDIRECT_URI": "https://app.test/x", "DRIVE_TOKEN_KEY": KEY, "CORE_ENV": str(tmp_path / "none.env")}
    for k, v in {**full, **env}.items():
        monkeypatch.setenv(k, v)
    with pytest.raises(ValueError) as e:
        load_config()
    assert named in str(e.value) and "not-a-fernet-key" not in str(e.value) and CLIENT_SECRET not in str(e.value)
    with pytest.raises(ValueError):  # a Config built in code is checked too
        create_app(drive_config(tmp_path, drive_token_key="bad"))


def test_drive_full_config_loads(tmp_path, monkeypatch):
    for k, v in {"DRIVE_ENABLED": "1", "DRIVE_CLIENT_ID": "cid", "DRIVE_CLIENT_SECRET": CLIENT_SECRET,
                 "DRIVE_REDIRECT_URI": "https://app.test/x", "DRIVE_TOKEN_KEY": KEY, "CORE_ENV": str(tmp_path / "none.env")}.items():
        monkeypatch.setenv(k, v)
    config = load_config()
    assert config.drive_enabled and config.drive_token_key == KEY


# ---- OAuth state ----

def test_authorize_url_asks_for_drive_file_only_with_pkce(tmp_path):
    assert drive.SCOPE == "https://www.googleapis.com/auth/drive.file"
    with system(tmp_path) as (client, store, fake):
        q = start(client)
        assert q["scope"] == "https://www.googleapis.com/auth/drive.file"
        assert q["client_id"] == "cid.apps.googleusercontent.com" and q["redirect_uri"] == "https://app.test/workspace/settings/"
        assert q["response_type"] == "code" and q["access_type"] == "offline" and q["code_challenge_method"] == "S256"
        assert len(q["state"]) >= 32 and CLIENT_SECRET not in repr(q)
        client.post("/me/drive/callback", headers=A, json={"code": CODE, "state": q["state"]})
        verifier = fake.exchanged[0][1]
        assert drive.challenge(verifier) == q["code_challenge"]


def test_state_tampered_expired_replayed_or_foreign_is_rejected(tmp_path):
    with system(tmp_path) as (client, store, fake):
        def callback(state, headers=A):
            return client.post("/me/drive/callback", headers=headers, json={"code": CODE, "state": state})

        q = start(client)
        for bad in (q["state"][:-1] + ("A" if q["state"][-1] != "A" else "B"), "", "x" * 300):
            r = callback(bad)
            assert r.status_code == 400 and r.json()["code"] == "invalid_state", bad
        assert callback(q["state"], A2).json()["code"] == "invalid_state"  # same tenant, other user
        assert callback(q["state"], B).json()["code"] == "invalid_state"  # other tenant
        assert callback(q["state"]).status_code == 200  # the right user still can, once
        assert callback(q["state"]).json()["code"] == "invalid_state"  # replay
        q = start(client)
        clock = client.app.state.clock
        client.app.state.clock = lambda: clock() + timedelta(minutes=11)
        assert callback(q["state"]).json()["code"] == "invalid_state"  # expired
        client.app.state.clock = clock
        assert fake.exchanged == [(CODE, fake.exchanged[0][1])]  # Google was asked once only
        for body in ({}, {"code": CODE}, {"state": q["state"]}, {"code": 1, "state": q["state"]}):
            assert client.post("/me/drive/callback", headers=A, json=body).status_code in (400, 422)
        assert client.post("/me/drive/callback", json={"code": CODE, "state": q["state"]}).status_code == 401


def test_users_tokens_are_separate(tmp_path):
    with system(tmp_path) as (client, store, fake):
        connect(client)
        assert client.get("/me/settings", headers=A).json()["drive_connected"] is True
        assert client.get("/me/settings", headers=A2).json()["drive_connected"] is False
        assert client.get("/me/settings", headers=B).json()["drive_connected"] is False
        other = done_job(store, user="a2@local")  # a2's job: a's token is never used for it
        assert client.get(f"/jobs/{other.id}/export?format=csv", headers=A2).status_code == 200
        assert client.get(f"/jobs/{other.id}/export?format=csv", headers=A).status_code == 200
        assert drive_status(client, other) is None and run_drive(client) is False


# ---- the upload ----

def test_upload_sends_original_and_xlsx_then_only_new_revisions(tmp_path):
    with system(tmp_path) as (client, store, fake):
        connect(client)
        job = done_job(store, name="Statement 2026.pdf")
        assert store.queue_drive_upload("tenant-a", job.id) is True  # what the worker does when a job reaches done
        assert run_drive(client) is True and run_drive(client) is False
        assert [(n, m) for n, _, m in fake.uploads] == [("Statement 2026.pdf", "application/pdf"),
                                                        ("Statement 2026.xlsx", drive_worker.XLSX)]
        assert fake.uploads[0][1] == b"%PDF-1.4 original" and fake.uploads[1][1][:2] == b"PK"
        assert drive_status(client, job) == "done"
        client.get(f"/jobs/{job.id}/export?format=xlsx", headers=A)  # nothing changed: not queued again
        assert drive_status(client, job) == "done"
        store.save_result("tenant-a", job.id, JobResult(COLUMNS, [{"date": "edited", "amount": "1"}], [], revision=2))
        client.get(f"/jobs/{job.id}/export?format=xlsx", headers=A)  # an edit exported: the new xlsx goes up
        assert drive_status(client, job) == "pending"
        run_drive(client)
        assert [n for n, _, _ in fake.uploads] == ["Statement 2026.pdf", "Statement 2026.xlsx", "Statement 2026.xlsx"]


def test_upload_retried_three_times_with_backoff_then_failed(tmp_path):
    with system(tmp_path) as (client, store, fake):
        connect(client)
        job = done_job(store)
        store.queue_drive_upload("tenant-a", job.id)
        fake.fail, pauses = 99, []
        run_drive(client, sleep=pauses.append, backoff=2.0)
        assert pauses == [2.0, 4.0] and fake.fail == 99 - 3
        assert drive_status(client, job) == "failed"
        fake.fail = 2  # two transient failures, the third attempt works
        store.queue_drive_upload("tenant-a", job.id)
        run_drive(client)
        assert drive_status(client, job) == "done" and len(fake.uploads) == 2


def test_retry_endpoint_queues_again_and_is_scoped(tmp_path):
    with system(tmp_path) as (client, store, fake):
        job = done_job(store)
        r = client.post(f"/jobs/{job.id}/drive/retry", headers=A)
        assert r.status_code == 409 and r.json()["code"] == "drive_not_connected"
        connect(client)
        store.queue_drive_upload("tenant-a", job.id)
        fake.fail = 99
        run_drive(client)
        assert drive_status(client, job) == "failed"
        assert client.post(f"/jobs/{job.id}/drive/retry", headers=B).status_code == 404  # other tenant
        assert client.post(f"/jobs/{job.id}/drive/retry", headers=A2).status_code == 404  # not the owner
        assert client.post("/jobs/nope/drive/retry", headers=A).status_code == 404
        fake.fail = 0
        r = client.post(f"/jobs/{job.id}/drive/retry", headers=A)
        assert r.status_code == 200 and r.json()["drive_status"] == "pending"
        run_drive(client)
        assert drive_status(client, job) == "done"


def test_invalid_grant_marks_reconnect_needed(tmp_path):
    with system(tmp_path) as (client, store, fake):
        connect(client)
        job = done_job(store)
        store.queue_drive_upload("tenant-a", job.id)
        fake.dead, pauses = True, []
        run_drive(client, sleep=pauses.append)
        assert pauses == []  # a dead connection is not retried
        assert drive_status(client, job) == "failed"
        s = client.get("/me/settings", headers=A).json()
        assert s["drive_connected"] is False and s["drive_reconnect_needed"] is True
        r = client.post(f"/jobs/{job.id}/drive/retry", headers=A)
        assert r.status_code == 409 and r.json()["code"] == "drive_not_connected"
        fake.dead = False
        connect(client)  # reconnecting clears it
        assert client.get("/me/settings", headers=A).json() == {"keep_history": True, "drive_connected": True}
        assert client.post(f"/jobs/{job.id}/drive/retry", headers=A).status_code == 200


def test_stale_uploading_job_is_requeued_on_worker_start(tmp_path):
    with system(tmp_path) as (client, store, fake):
        connect(client)
        job = done_job(store)
        store.queue_drive_upload("tenant-a", job.id)
        assert store.claim_drive_upload().id == job.id
        assert store.claim_drive_upload() is None  # at most one upload of a job at a time
        assert drive_status(client, job) == "pending"  # 'uploading' shows as pending
        store.reset_drive_uploads()
        run_drive(client)
        assert drive_status(client, job) == "done"


# ---- disconnect ----

def test_disconnect_can_delete_the_users_server_copies(tmp_path):
    with system(tmp_path) as (client, store, fake):
        connect(client)
        mine = [done_job(store), done_job(store)]
        colleague, other_tenant = done_job(store, user="a2@local"), done_job(store, "tenant-b", "b@local")
        r = client.post("/me/drive/disconnect", headers=A, json={"delete_server_copies": True})
        assert r.status_code == 200 and r.json() == {"drive_connected": False, "deleted_jobs": 2}
        assert all(store.get_job("tenant-a", j.id) is None for j in mine)
        assert store.get_job("tenant-a", colleague.id) and store.get_job("tenant-b", other_tenant.id)
        with store._db() as db:
            rows = [tuple(r) for r in db.execute("SELECT client_id, job_id, event, reason FROM audit ORDER BY seq")]
        assert sorted(rows) == sorted(("tenant-a", j.id, "user_delete", "drive_disconnect") for j in mine)


def test_disconnect_keeps_server_copies_by_default_and_checks_the_body(tmp_path):
    with system(tmp_path) as (client, store, fake):
        connect(client)
        job = done_job(store)
        assert client.post("/me/drive/disconnect", headers=A, json={"delete_server_copies": "yes"}).status_code == 422
        assert client.post("/me/drive/disconnect", headers=A, json={"other": True}).status_code == 422
        r = client.post("/me/drive/disconnect", headers=A)
        assert r.json() == {"drive_connected": False, "deleted_jobs": 0} and store.get_job("tenant-a", job.id)
        assert client.delete("/me/drive", headers=A).status_code == 200  # not connected: still fine
        assert client.delete("/me/drive").status_code == 401


# ---- off ----

def test_drive_disabled_is_not_available(tmp_path):
    with system(tmp_path, drive_enabled=False, drive_token_key="") as (client, store, fake):
        assert client.get("/public-config").json()["drive"] is False
        job = done_job(store)
        for method, path in (("post", "/me/drive/connect"), ("post", "/me/drive/callback"), ("delete", "/me/drive"),
                             ("post", "/me/drive/disconnect"), ("post", f"/jobs/{job.id}/drive/retry")):
            r = getattr(client, method)(path, headers=A)
            assert r.status_code == 404 and r.json()["code"] == "not_available", path
        assert client.get("/me/settings", headers=A).json() == {"keep_history": True}  # `drive_connected` absent
        assert client.get(f"/jobs/{job.id}/export?format=csv", headers=A).status_code == 200
        assert drive_status(client, job) is None


def test_public_config_reports_drive_when_enabled(tmp_path):
    with system(tmp_path) as (client, store, fake):
        assert client.get("/public-config").json()["drive"] is True


def test_unreadable_original_fails_the_drive_save(tmp_path, caplog):
    with system(tmp_path) as (client, store, fake):
        connect(client)
        job = done_job(store)
        store.queue_drive_upload("tenant-a", job.id)
        (enc,) = (tmp_path / "data").rglob("*.enc")
        enc.write_bytes(b"LPE1junk")
        with caplog.at_level(logging.WARNING):
            assert run_drive(client) is True  # returns without raising (claimed one job)
        assert drive_status(client, job) == "failed" and fake.uploads == []
        assert "original unreadable" in caplog.text and "crashed" not in caplog.text


def test_drive_xlsx_has_details_and_the_image(tmp_path):
    buf = io.BytesIO()
    Image.new("RGB", (40, 20), "red").save(buf, "PNG")
    with system(tmp_path) as (client, store, fake):
        connect(client)
        job = done_job(store, details=[{"label": "Account Name", "value": "Mr. A B Example", "place": "before"}],
                       images=[{"page": 1, "format": "png", "data": buf.getvalue()}])
        store.queue_drive_upload("tenant-a", job.id)
        assert run_drive(client) is True and drive_status(client, job) == "done"
        xlsx = next(data for name, data, _ in fake.uploads if name.endswith(".xlsx"))
        ws = load_workbook(io.BytesIO(xlsx)).active
        cells = [c.value for r in ws.iter_rows() for c in r]
        assert "Mr. A B Example" in cells and len(ws._images) == 1
