"""Identity (Task B7): Google ID tokens into a Caller, dev login only when enabled, client IP, never a 500, never a token in logs.

Tokens are signed here with a throwaway RSA key; the certificate fetch is a fake transport, so no test touches the network.
"""
import base64
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import google.auth._helpers
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from google.auth import crypt, jwt
from starlette.requests import Request

from contracts.stubs import create_stub, serve_in_thread
from tests.keys import FILE_KEY
from core.app import create_app
from core.config import Config, load_config
from core.identity import client_ip
from core.worker import run_once

ORIGIN = "http://localhost:3000"
AUDIENCE = "test-client.apps.googleusercontent.com"
KID = "test-kid"


def pem_pair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    return private.decode(), public.decode()


PRIVATE, PUBLIC = pem_pair()
OTHER_PRIVATE, _ = pem_pair()


class FakeCerts:
    """google.auth transport: answers the certs GET with our test key; `status` lets a test make Google unreachable."""

    def __init__(self, status=200):
        self.status, self.calls = status, 0

    def __call__(self, url, method="GET", body=None, headers=None, timeout=None, **_):
        self.calls += 1
        return SimpleNamespace(status=self.status, headers={}, data=json.dumps({KID: PUBLIC}).encode())


def token(now=None, private=PRIVATE, **claims) -> str:
    now = int(now if now is not None else time.time())
    payload = {"iss": "https://accounts.google.com", "aud": AUDIENCE, "sub": "1001", "email": "asha@firm.test",
               "email_verified": True, "hd": "firm.test", "iat": now, "exp": now + 3600, **claims}
    payload = {k: v for k, v in payload.items() if v is not None}
    return jwt.encode(crypt.RSASigner.from_string(private, key_id=KID), payload).decode()


def bearer(t: str) -> dict:
    return {"Authorization": f"Bearer {t}"}


def make_client(tmp_path, transport=None, **overrides) -> TestClient:
    settings = dict(cors_origin=ORIGIN, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "none.yaml"),
                    google_client_id=AUDIENCE, allowed_email_domains=frozenset({"firm.test"}), default_client_id="firm")
    settings.update(overrides)
    app = create_app(Config(file_key=FILE_KEY, **settings))
    app.state.google_transport = transport or FakeCerts()
    return TestClient(app)


def upload(client, headers):
    return client.post("/jobs", headers=headers, files={"file": ("s.pdf", b"%PDF-1.4 test", "application/pdf")})


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    body = response.json()
    assert body["code"] == code and set(body) == {"code", "message", "retryable"}
    return body


# ---- Google sign-in ----------------------------------------------------------------------------------------------

def test_valid_google_token_maps_to_the_configured_tenant(tmp_path):
    with make_client(tmp_path) as client:
        job = upload(client, bearer(token())).json()
        assert client.get("/jobs", headers=bearer(token())).json()[0]["id"] == job["id"]
        stored = client.app.state.store.get_job("firm", job["id"])
        assert stored.user_id == "google:1001"


def test_expired_google_token_returns_401_unauthorized_not_500(tmp_path):
    with make_client(tmp_path) as client:
        expired = token(now=time.time() - 7200)  # exp an hour ago
        assert_error(client.get("/jobs", headers=bearer(expired)), 401, "unauthorized")
        assert_error(upload(client, bearer(expired)), 401, "unauthorized")


def test_garbage_tokens_are_401_never_500(tmp_path):
    list_header = base64.urlsafe_b64encode(b"[1, 2]").decode().rstrip("=")
    garbage = ["garbage", "a.b.c", "a.b", "....", f"{list_header}.{list_header}.sig", "x" * 20000,
               token(alg_ignored=1)[:-5] + "AAAAA", "Bearer"]
    with make_client(tmp_path) as client:
        for t in garbage:
            assert_error(client.get("/jobs", headers=bearer(t)), 401, "unauthorized")
        for headers in ({}, {"Authorization": "Basic abc"}, {"Authorization": "Bearer "}, {"Authorization": "Bearer"}):
            assert_error(client.get("/jobs", headers=headers), 401, "unauthorized")


def test_wrong_audience_is_401(tmp_path):
    with make_client(tmp_path) as client:
        assert_error(client.get("/jobs", headers=bearer(token(aud="someone-else.apps.googleusercontent.com"))), 401, "unauthorized")


def test_wrong_issuer_or_wrong_key_is_401(tmp_path):
    with make_client(tmp_path) as client:
        assert_error(client.get("/jobs", headers=bearer(token(iss="https://evil.example"))), 401, "unauthorized")
        assert_error(client.get("/jobs", headers=bearer(token(private=OTHER_PRIVATE))), 401, "unauthorized")


def test_google_not_configured_rejects_every_token(tmp_path):
    # An empty audience must never mean "skip the audience check".
    with make_client(tmp_path, google_client_id="") as client:
        assert_error(client.get("/jobs", headers=bearer(token())), 401, "unauthorized")


def test_unverified_email_is_403_forbidden(tmp_path):
    with make_client(tmp_path) as client:
        assert_error(client.get("/jobs", headers=bearer(token(email_verified=False))), 403, "forbidden")
        assert_error(client.get("/jobs", headers=bearer(token(email_verified=None))), 403, "forbidden")
        assert_error(client.get("/jobs", headers=bearer(token(email=None))), 403, "forbidden")


def test_disallowed_domain_is_403_and_allow_lists_work(tmp_path):
    with make_client(tmp_path) as client:
        assert_error(client.get("/jobs", headers=bearer(token(email="mallory@gmail.com"))), 403, "forbidden")
        assert_error(client.get("/jobs", headers=bearer(token(email="x@evil-firm.test"))), 403, "forbidden")
        assert client.get("/jobs", headers=bearer(token(email="Asha@FIRM.test"))).status_code == 200
    with make_client(tmp_path, allowed_email_domains=frozenset(), allowed_emails=frozenset({"ravi@gmail.com"})) as client:
        assert client.get("/jobs", headers=bearer(token(email="ravi@gmail.com"))).status_code == 200
        assert_error(client.get("/jobs", headers=bearer(token(email="asha@firm.test"))), 403, "forbidden")
    with make_client(tmp_path, allowed_email_domains=frozenset()) as client:  # nothing configured: nobody (fail closed)
        assert_error(client.get("/jobs", headers=bearer(token())), 403, "forbidden")
    with make_client(tmp_path, allowed_email_domains=frozenset({"*"})) as client:  # the public demo: any verified account
        assert client.get("/jobs", headers=bearer(token(email="anyone@gmail.com", hd=None))).status_code == 200


def test_domain_allow_list_needs_the_workspace_hd_claim(tmp_path):
    with make_client(tmp_path) as client:
        # a personal Google account registered with a firm address: verified email, but no (or another) Workspace domain
        assert_error(client.get("/jobs", headers=bearer(token(hd=None))), 403, "forbidden")
        assert_error(client.get("/jobs", headers=bearer(token(hd="gmail.com"))), 403, "forbidden")
        assert_error(client.get("/jobs", headers=bearer(token(email="x@evil-firm.test", hd="evil-firm.test"))), 403, "forbidden")
        assert client.get("/jobs", headers=bearer(token(hd="FIRM.test"))).status_code == 200
    with make_client(tmp_path, allowed_emails=frozenset({"asha@firm.test"})) as client:  # an exact entry needs no hd
        assert client.get("/jobs", headers=bearer(token(hd=None))).status_code == 200


def test_google_certs_unreachable_is_503_retryable_not_401(tmp_path):
    with make_client(tmp_path, transport=FakeCerts(status=500)) as client:
        body = assert_error(client.get("/jobs", headers=bearer(token())), 503, "auth_unavailable")
        assert body["retryable"] is True


def test_tokens_never_appear_in_logs(tmp_path, caplog):
    good, expired, other = token(), token(now=time.time() - 7200), token(email="mallory@gmail.com")
    with caplog.at_level(logging.DEBUG):
        with make_client(tmp_path) as client:
            for t in (good, expired, other, "garbage-token-xyz"):
                client.get("/jobs", headers=bearer(t))
                upload(client, bearer(t))
        with make_client(tmp_path, transport=FakeCerts(status=500)) as client:
            client.get("/jobs", headers=bearer(good))
    for t in (good, expired, other, "garbage-token-xyz"):
        assert t not in caplog.text
        assert t.rsplit(".", 1)[-1] not in caplog.text  # not even the signature


# ---- dev login ---------------------------------------------------------------------------------------------------

def test_dev_login_is_off_by_default(tmp_path, monkeypatch):
    for key in ("DEV_LOGIN", "CORE_ENV"):
        monkeypatch.delenv(key, raising=False)
    config = load_config(str(tmp_path / "missing.env"))
    assert config.dev_login is False
    config.data_dir, config.modules_file, config.file_key = str(tmp_path / "data"), str(tmp_path / "none.yaml"), FILE_KEY
    with TestClient(create_app(config)) as client:
        assert client.get("/public-config").json()["devLogin"] is False
        assert_error(client.get("/jobs", headers=bearer("dev-token")), 401, "unauthorized")


def test_dev_login_enabled_from_core_env(tmp_path, monkeypatch):
    monkeypatch.delenv("DEV_LOGIN", raising=False)
    env = tmp_path / "core.env"
    env.write_text(f"DEV_LOGIN=1\nDATA_DIR={tmp_path / 'data'}\nMODULES_FILE={tmp_path / 'none.yaml'}\n"
                   f"GOOGLE_CLIENT_ID={AUDIENCE}\nFILE_KEY={FILE_KEY}\n", encoding="utf-8")
    monkeypatch.setenv("CORE_ENV", str(env))
    config = load_config()
    assert config.dev_login is True
    with TestClient(create_app(config)) as client:
        body = client.get("/public-config").json()
        assert body["devLogin"] is True and body["googleClientId"] == AUDIENCE
        assert client.get("/jobs", headers=bearer("dev-token")).status_code == 200


# ---- token checked at request time only ----------------------------------------------------------------------------

def test_job_survives_token_expiry_mid_run(tmp_path, monkeypatch):
    with serve_in_thread(create_stub("ocr")) as ocr, serve_in_thread(create_stub("document")) as doc:
        modules = tmp_path / "modules.yaml"
        modules.write_text(f"modules:\n  ocr: {ocr}\n  document.table: {doc}\npipelines:\n  table: [ocr, document.table]\n",
                           encoding="utf-8")
        with make_client(tmp_path, modules_file=str(modules)) as client:
            t = token()
            job = upload(client, bearer(t)).json()
            assert job["status"] == "queued"

            later = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=2)  # the token has expired
            monkeypatch.setattr(google.auth._helpers, "utcnow", lambda: later)
            store, registry = client.app.state.store, client.app.state.registry
            assert run_once(store, registry, sleep=lambda s: None) is True  # the worker never looks at tokens

            assert_error(client.get(f"/jobs/{job['id']}", headers=bearer(t)), 401, "unauthorized")
            fresh = bearer(token(now=later.replace(tzinfo=timezone.utc).timestamp()))
            assert client.get(f"/jobs/{job['id']}", headers=fresh).json()["status"] == "done"
            assert client.get(f"/jobs/{job['id']}/result", headers=fresh).status_code == 200


# ---- client IP -----------------------------------------------------------------------------------------------------

def req(peer: str, forwarded: str | None = None) -> Request:
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
    return Request({"type": "http", "headers": headers, "client": (peer, 5000)})


def test_x_forwarded_for_ignored_unless_from_a_trusted_proxy():
    assert client_ip(req("198.51.100.4", "203.0.113.9"), frozenset()) == "198.51.100.4"
    assert client_ip(req("198.51.100.4", "203.0.113.9"), frozenset({"127.0.0.1"})) == "198.51.100.4"
    assert client_ip(req("127.0.0.1", "203.0.113.9"), frozenset({"127.0.0.1"})) == "203.0.113.9"
    # A client-supplied first hop is not believed: the rightmost address the trusted proxy saw wins.
    assert client_ip(req("127.0.0.1", "1.1.1.1, 203.0.113.9"), frozenset({"127.0.0.1"})) == "203.0.113.9"
    assert client_ip(req("127.0.0.1", "203.0.113.9, 10.0.0.2"), frozenset({"127.0.0.1", "10.0.0.2"})) == "203.0.113.9"
    assert client_ip(req("127.0.0.1", "not-an-ip"), frozenset({"127.0.0.1"})) == "127.0.0.1"
    assert client_ip(req("127.0.0.1"), frozenset({"127.0.0.1"})) == "127.0.0.1"
