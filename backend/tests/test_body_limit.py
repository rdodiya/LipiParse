"""Request bodies are capped by counting the bytes that arrive, before FastAPI parses them and before sign-in is checked
(audit findings 1, 2, 13, 17): a small ceiling for JSON routes, the upload ceiling (limits.maxFileMb) for POST /jobs."""
import json

import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.config import Config, load_config
from tests.keys import FILE_KEY

A = {"Authorization": "Bearer dev-token"}
BOMB = b"[" + b"{}," * 60_000 + b"{}]"  # ~180 KB of small objects: the shape of the memory attack, over the 128 KB default


def make(tmp_path, **config) -> TestClient:
    base = Config(file_key=FILE_KEY, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "none.yaml"), dev_login=True, **config)
    return TestClient(create_app(base))


def chunks(body: bytes, size: int = 16_384):
    for i in range(0, len(body), size):
        yield body[i:i + size]


@pytest.fixture
def client(tmp_path):
    with make(tmp_path) as c:
        yield c


def refused(response, code: str):
    assert response.status_code == 413, response.text
    assert response.json() == {"code": code, "message": response.json()["message"], "retryable": False}


@pytest.mark.parametrize("method, path", [("POST", "/compare"), ("PUT", "/me/settings"), ("POST", "/me/drive/callback"),
                                          ("POST", "/me/drive/disconnect"), ("POST", "/parties"), ("POST", "/templates")])
def test_an_oversized_json_body_is_refused(client, method, path):
    refused(client.request(method, path, content=BOMB, headers={**A, "Content-Type": "application/json"}), "payload_too_large")


@pytest.mark.parametrize("path", ["/compare", "/me/drive/callback", "/me/drive/disconnect"])
def test_pydantic_bodies_are_refused_before_sign_in(client, path):
    """FastAPI decodes these bodies before it solves the token: no token at all, and the answer is 413, not 401."""
    refused(client.post(path, content=BOMB, headers={"Content-Type": "application/json"}), "payload_too_large")


def test_streamed_bytes_are_counted_without_a_content_length(client):
    """A chunked body has no Content-Length to trust: the counted bytes stop it."""
    response = client.post("/compare", content=chunks(BOMB), headers={"Content-Type": "application/json"})
    refused(response, "payload_too_large")


def test_a_body_under_the_ceiling_still_reaches_the_route(client):
    response = client.post("/compare", headers={**A, "Content-Type": "application/json"}, json={"job_id_1": "a", "job_id_2": "a"})
    assert response.status_code == 422 and response.json()["code"] == "invalid_request"  # the route's own answer
    assert client.put("/me/settings", headers=A, json={"keep_history": True}).status_code == 200


def test_the_json_ceiling_is_a_setting(tmp_path):
    with make(tmp_path, max_body_kb=1) as small:
        refused(small.put("/me/settings", headers=A, content=b" " * 2000), "payload_too_large")
        assert small.put("/me/settings", headers=A, json={"keep_history": True}).status_code == 200


def test_the_upload_ceiling_follows_max_file_mb(tmp_path):
    """Over limits.maxFileMb plus the envelope: 413 file_too_large from the byte count; a little over the file limit but
    inside the envelope still gets the route's own message."""
    with make(tmp_path, public_config={"limits": {"maxPages": 3, "maxFileMb": 1}}) as c:
        pdf = b"%PDF-1.4 " + b"0" * (1024 * 1024)  # 1 MB + a few bytes: over maxFileMb, inside the envelope
        inside = c.post("/jobs", headers=A, files={"file": ("a.pdf", pdf, "application/pdf")})
        assert inside.status_code == 413 and inside.json()["code"] == "file_too_large" and "1 MB" in inside.json()["message"]
        huge = b"%PDF-1.4 " + b"0" * (3 * 1024 * 1024)
        no_token = c.post("/jobs", files={"file": ("a.pdf", huge, "application/pdf")})
        refused(no_token, "file_too_large")
        assert "1 MB" in no_token.json()["message"]
        streamed = c.post("/jobs", headers={**A, "Content-Type": "multipart/form-data; boundary=x"}, content=chunks(huge))
        refused(streamed, "file_too_large")  # no Content-Length: the counted bytes stop it


def body_counter(app):
    """`app` wrapped so the test sees how many body bytes the app took from the connection."""
    seen = {"bytes": 0}

    async def counted(scope, receive, send):
        async def receive_counted():
            message = await receive()
            seen["bytes"] += len(message.get("body", b""))
            return message
        await app(scope, receive_counted, send)

    return counted, seen


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer forged"}])
def test_an_upload_without_a_valid_token_is_refused_before_its_body_is_read(tmp_path, headers):
    """FastAPI reads a multipart form before it solves `caller`: the middleware signs the upload in first."""
    with make(tmp_path) as c:
        app, seen = body_counter(c.app)
        response = TestClient(app).post("/jobs", headers=headers, files={"file": ("a.pdf", b"%PDF-1.4 " + b"0" * 100_000, "application/pdf")})
        assert response.status_code == 401 and response.json() == {"code": "unauthorized", "message": "Sign in to continue.", "retryable": False}
        assert seen["bytes"] == 0


def test_uploads_read_at_the_same_time_are_bounded_with_a_retryable_answer(tmp_path, monkeypatch):
    import threading
    entered, release = threading.Event(), threading.Event()

    def slow_read(data, password):  # holds the first upload inside the route
        entered.set()
        release.wait(10)
        return None, None

    monkeypatch.setattr("core.jobs.read_pdf", slow_read)
    pdf = {"file": ("a.pdf", b"%PDF-1.4 x", "application/pdf")}
    with make(tmp_path, max_uploads=1) as c:
        first = threading.Thread(target=lambda: c.post("/jobs", headers=A, files=pdf))
        first.start()
        try:
            assert entered.wait(10)
            busy = c.post("/jobs", headers=A, files=pdf)
            assert busy.status_code == 503 and busy.json() == {"code": "uploads_busy", "message": busy.json()["message"], "retryable": True}
            assert c.get("/jobs", headers=A).status_code == 200  # other routes are not held
        finally:
            release.set()
            first.join(10)
        assert c.post("/jobs", headers=A, files=pdf).status_code != 503  # the slot is given back


def test_a_result_edit_keeps_its_own_larger_ceiling(client):
    """PATCH /jobs/{id}/result is capped by results.MAX_BODY (10 MB), not by the small JSON ceiling."""
    body = json.dumps({"base_revision": 1, "rows": [{"a": "x" * 100}] * 2000}).encode()  # ~220 KB, over 128 KB
    assert len(body) > 128 * 1024
    response = client.patch("/jobs/nojob/result", headers=A, content=body)
    assert response.status_code == 404  # reached the route (no such job), not stopped by the middleware


def test_settings_are_read_from_core_env(tmp_path, monkeypatch):
    env = tmp_path / "core.env"
    env.write_text("MAX_REQUEST_BODY_KB=32\nMAX_CONCURRENT_UPLOADS=5\nMAX_MODULE_RESPONSE_MB=24\n", encoding="utf-8")
    monkeypatch.setenv("CORE_ENV", str(env))
    config = load_config()
    assert (config.max_body_kb, config.max_uploads, config.max_module_response_mb) == (32, 5, 24)
    for name in ("MAX_REQUEST_BODY_KB", "MAX_CONCURRENT_UPLOADS", "MAX_MODULE_RESPONSE_MB"):
        monkeypatch.setenv(name, "0")
        with pytest.raises(ValueError, match=name):
            load_config()
        monkeypatch.delenv(name)


def test_max_file_mb_must_be_a_whole_number(tmp_path, monkeypatch):
    public = tmp_path / "public-config.json"
    monkeypatch.setenv("CORE_ENV", str(tmp_path / "none.env"))
    monkeypatch.setenv("PUBLIC_CONFIG_FILE", str(public))
    for bad in ('"ten"', "0", "-5", "2.5"):
        public.write_text('{"limits": {"maxPages": 3, "maxFileMb": %s}}' % bad, encoding="utf-8")
        with pytest.raises(ValueError, match="maxFileMb"):
            load_config()
    public.write_text('{"limits": {"maxPages": 3, "maxFileMb": 25}}', encoding="utf-8")
    assert load_config().public_config["limits"]["maxFileMb"] == 25
