"""Stored-upload caps (audit #8): a user's stored jobs and stored bytes, failed jobs included, are capped at upload, so a loop
of junk uploads cannot fill the disk. The cap is per user; another user's jobs never count."""
import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.config import Config, load_config
from tests.jobstate import finish
from tests.keys import FILE_KEY

A = {"Authorization": "Bearer token-a"}
B = {"Authorization": "Bearer token-b"}
TOKENS = {"token-a": ("t", "a@local"), "token-b": ("t", "b@local")}
PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 1000


def make(tmp_path, **config) -> TestClient:
    cfg = Config(file_key=FILE_KEY, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "none.yaml"),
                 dev_login=True, tokens=TOKENS, rate_limit_jobs_per_min=0, **config)
    return TestClient(create_app(cfg))


def upload(client, headers, data=PNG):
    return client.post("/jobs", files={"file": ("a.png", data, "image/png")}, headers=headers)


def test_the_job_count_cap_refuses_the_next_upload_and_keeps_the_others(tmp_path):
    client = make(tmp_path, max_stored_jobs=2)
    ids = [upload(client, A).json()["id"] for _ in range(2)]
    refused = upload(client, A)
    assert refused.status_code == 429
    body = refused.json()
    assert body["code"] == "storage_limit" and body["retryable"] is False and "History" in body["message"]
    assert [j["id"] for j in client.get("/jobs", headers=A).json()] == ids[::-1]  # nothing was stored for the refused one


def test_failed_jobs_count_toward_the_cap(tmp_path):
    client = make(tmp_path, max_stored_jobs=1)
    job_id = upload(client, A).json()["id"]
    finish(client.app.state.store, job_id, "failed", "corrupt_file", "bad")
    assert upload(client, A).status_code == 429


def test_deleting_a_job_makes_room(tmp_path):
    client = make(tmp_path, max_stored_jobs=1)
    job_id = upload(client, A).json()["id"]
    assert upload(client, A).status_code == 429
    assert client.delete(f"/jobs/{job_id}", headers=A).status_code == 204
    assert upload(client, A).status_code == 200


def test_the_byte_cap_counts_what_is_stored_and_the_file_being_uploaded(tmp_path):
    client = make(tmp_path, max_stored_mb=1)  # PNG is about 1 KB: the first fits, a 1 MB file on top does not
    assert upload(client, A).status_code == 200
    big = PNG + b"y" * (1024 * 1024)
    refused = upload(client, A, big)
    assert refused.status_code == 429 and refused.json()["code"] == "storage_limit"


def test_one_users_cap_does_not_affect_another_user(tmp_path):
    client = make(tmp_path, max_stored_jobs=1)
    assert upload(client, A).status_code == 200
    assert upload(client, A).status_code == 429
    assert upload(client, B).status_code == 200  # same tenant, other user


def test_one_tenants_cap_does_not_affect_another_tenant(tmp_path):
    client = make(tmp_path, max_stored_jobs=1)
    client.app.state.config.tokens["token-c"] = ("other", "a@local")  # same user id, other tenant
    assert upload(client, A).status_code == 200
    assert upload(client, A).status_code == 429
    assert upload(client, {"Authorization": "Bearer token-c"}).status_code == 200


def test_defaults_and_env(tmp_path, monkeypatch):
    assert (Config().max_stored_jobs, Config().max_stored_mb) == (1000, 1000)
    monkeypatch.setenv("CORE_ENV", str(tmp_path / "none.env"))
    monkeypatch.setenv("MAX_STORED_JOBS_PER_USER", "7")
    monkeypatch.setenv("MAX_STORED_MB_PER_USER", "9")
    cfg = load_config()
    assert (cfg.max_stored_jobs, cfg.max_stored_mb) == (7, 9)
    monkeypatch.setenv("MAX_STORED_JOBS_PER_USER", "0")
    with pytest.raises(ValueError, match="MAX_STORED_JOBS_PER_USER"):
        load_config()
