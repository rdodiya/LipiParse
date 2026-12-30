"""Request rate limiting (pre-launch item 8): a per-IP ceiling on every route, a per-user ceiling on signed-in routes, a
tighter one on POST /jobs, and on wrong passwords for a locked PDF. In-process, fixed window, injectable clock."""
import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.config import Config, load_config
from core.ratelimit import RateLimiter
from tests.keys import FILE_KEY
from tests.pdfs import make_pdf

A = {"Authorization": "Bearer token-a"}
B = {"Authorization": "Bearer token-b"}
TOKENS = {"token-a": ("t", "a@local"), "token-b": ("t", "b@local")}
PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 64


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


def make(tmp_path, clock, **config) -> TestClient:
    cfg = Config(file_key=FILE_KEY, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "none.yaml"),
                 dev_login=True, tokens=TOKENS, **config)
    app = create_app(cfg)
    app.state.limiter = RateLimiter(clock=clock)
    return TestClient(app)


def limited(response, wait: int | None = None):
    assert response.status_code == 429, response.text
    body = response.json()
    assert body["code"] == "rate_limited" and body["retryable"] is True and body["message"]
    assert int(response.headers["retry-after"]) >= 1
    if wait is not None:
        assert int(response.headers["retry-after"]) == wait


# ---- the limiter itself

def test_limit_then_window_reset(clock):
    r = RateLimiter(clock=clock)
    assert [r.hit("k", 3, 60) for _ in range(3)] == [None, None, None]
    assert r.hit("k", 3, 60) == 60
    clock.now += 45
    assert r.hit("k", 3, 60) == 15  # the wait shrinks with the window
    clock.now += 15
    assert r.hit("k", 3, 60) is None  # a new window


def test_keys_are_independent(clock):
    r = RateLimiter(clock=clock)
    assert r.hit("ip:1.1.1.1", 1, 60) is None and r.hit("ip:1.1.1.1", 1, 60)
    assert r.hit("ip:2.2.2.2", 1, 60) is None


def test_check_does_not_count_and_add_does(clock):
    r = RateLimiter(clock=clock)
    assert all(r.check("k", 2, 60) is None for _ in range(5))
    r.add("k", 60), r.add("k", 60)
    assert r.check("k", 2, 60) == 60


def test_memory_is_bounded(clock):
    r = RateLimiter(clock=clock, max_keys=100)
    for i in range(1000):  # a flood of one-off addresses
        r.hit(f"ip:{i}", 5, 60)
    assert len(r.hits) <= 100
    clock.now += 61  # all expired: the next insert sweeps them
    r.hit("ip:new", 5, 60)
    assert len(r.hits) == 1


# ---- through the app

def test_ip_limit_on_any_route_and_reset(tmp_path, clock):
    with make(tmp_path, clock, rate_limit_ip_per_min=3) as c:
        assert [c.get("/public-config").status_code for _ in range(3)] == [200, 200, 200]
        limited(c.get("/public-config"), wait=60)
        limited(c.get("/jobs"))  # unauthenticated routes too: the IP is counted before sign-in
        clock.now += 60
        assert c.get("/public-config").status_code == 200


def test_429_carries_cors_headers(tmp_path, clock):
    with make(tmp_path, clock, rate_limit_ip_per_min=1) as c:
        c.get("/public-config")
        r = c.get("/public-config", headers={"Origin": "http://localhost:3000"})
        limited(r)
        assert r.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_status_has_its_own_bucket_so_the_uptime_check_is_never_blocked(tmp_path, clock):
    with make(tmp_path, clock, rate_limit_ip_per_min=2, rate_limit_status_per_min=5) as c:
        c.get("/public-config"), c.get("/public-config")
        limited(c.get("/public-config"))
        assert [c.get("/status").status_code for _ in range(5)] == [200] * 5  # not counted against the IP bucket
        limited(c.get("/status"))  # but not unlimited


def test_ip_limit_can_be_switched_off(tmp_path, clock):
    with make(tmp_path, clock, rate_limit_ip_per_min=0, rate_limit_status_per_min=0) as c:
        assert all(c.get("/public-config").status_code == 200 for _ in range(50))
        assert all(c.get("/status").status_code == 200 for _ in range(50))


def test_each_ip_has_its_own_bucket_behind_a_trusted_proxy(tmp_path, clock):
    with make(tmp_path, clock, rate_limit_ip_per_min=1, trusted_proxies=frozenset({"testclient"})) as c:
        assert c.get("/public-config", headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 200
        limited(c.get("/public-config", headers={"X-Forwarded-For": "1.1.1.1"}))
        assert c.get("/public-config", headers={"X-Forwarded-For": "2.2.2.2"}).status_code == 200


def test_forwarded_for_is_ignored_unless_the_peer_is_a_trusted_proxy(tmp_path, clock):
    """Without TRUSTED_PROXIES a client cannot dodge the limit by inventing addresses."""
    with make(tmp_path, clock, rate_limit_ip_per_min=1) as c:
        assert c.get("/public-config", headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 200
        limited(c.get("/public-config", headers={"X-Forwarded-For": "2.2.2.2"}))


def test_a_forged_left_hop_does_not_pick_the_bucket(tmp_path, clock):
    with make(tmp_path, clock, rate_limit_ip_per_min=1, trusted_proxies=frozenset({"testclient"})) as c:
        assert c.get("/public-config", headers={"X-Forwarded-For": "9.9.9.1, 1.1.1.1"}).status_code == 200
        limited(c.get("/public-config", headers={"X-Forwarded-For": "9.9.9.2, 1.1.1.1"}))  # rightmost hop is the client


def test_user_limit_is_per_user(tmp_path, clock):
    with make(tmp_path, clock, rate_limit_user_per_min=2) as c:
        assert [c.get("/jobs", headers=A).status_code for _ in range(2)] == [200, 200]
        limited(c.get("/jobs", headers=A))
        assert c.get("/jobs", headers=B).status_code == 200  # another user, same IP
        clock.now += 60
        assert c.get("/jobs", headers=A).status_code == 200


def test_uploads_per_user_per_minute(tmp_path, clock):
    with make(tmp_path, clock, rate_limit_jobs_per_min=2) as c:
        up = lambda h: c.post("/jobs", headers=h, files={"file": ("a.png", PNG, "image/png")})
        assert [up(A).status_code for _ in range(2)] == [200, 200]
        limited(up(A))
        assert up(B).status_code == 200
        assert c.get("/jobs", headers=A).status_code == 200  # reading is not an upload
        clock.now += 60
        assert up(A).status_code == 200


def test_wrong_passwords_are_limited_per_user_and_file(tmp_path, clock):
    pdf = make_pdf(password="right-one")
    with make(tmp_path, clock, rate_limit_password_attempts=3) as c:
        up = lambda h, name, pw: c.post("/jobs", headers=h, data={"password": pw}, files={"file": (name, pdf, "application/pdf")})
        assert [up(A, "stmt.pdf", "nope").json()["code"] for _ in range(3)] == ["password_wrong"] * 3
        r = up(A, "stmt.pdf", "right-one")  # even the right password waits: that is what stops guessing
        limited(r)
        assert "password" in r.json()["message"].lower()
        assert up(A, "other.pdf", "right-one").status_code == 200  # another file name, same user
        assert up(B, "stmt.pdf", "right-one").status_code == 200  # another user
        clock.now += 15 * 60
        assert up(A, "stmt.pdf", "right-one").status_code == 200


def test_missing_password_is_not_a_failed_attempt(tmp_path, clock):
    """The first upload of a locked file has no password: that is the normal prompt, not a guess."""
    pdf = make_pdf(password="right-one")
    with make(tmp_path, clock, rate_limit_password_attempts=2) as c:
        for _ in range(5):
            r = c.post("/jobs", headers=A, files={"file": ("stmt.pdf", pdf, "application/pdf")})
            assert r.status_code == 422 and r.json()["code"] == "password_required"


def test_wrong_passwords_are_limited_per_ip_across_file_names(tmp_path, clock):
    pdf = make_pdf(password="right-one")
    with make(tmp_path, clock, rate_limit_password_attempts=1) as c:  # per IP: 4 x the per-file limit
        codes = [c.post("/jobs", headers=A, data={"password": "x"}, files={"file": (f"f{i}.pdf", pdf, "application/pdf")}).status_code
                 for i in range(4)]
        assert codes == [422] * 4
        limited(c.post("/jobs", headers=B, data={"password": "x"}, files={"file": ("new.pdf", pdf, "application/pdf")}))


# ---- configuration

def test_defaults_and_env(monkeypatch, tmp_path):
    for k in ("RATE_LIMIT_IP_PER_MIN", "RATE_LIMIT_USER_PER_MIN", "RATE_LIMIT_JOBS_PER_MIN", "RATE_LIMIT_STATUS_PER_MIN",
              "RATE_LIMIT_PASSWORD_ATTEMPTS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CORE_ENV", str(tmp_path / "none.env"))
    d = load_config()
    assert (d.rate_limit_ip_per_min, d.rate_limit_user_per_min, d.rate_limit_jobs_per_min, d.rate_limit_status_per_min,
            d.rate_limit_password_attempts) == (600, 300, 10, 60, 5)
    monkeypatch.setenv("RATE_LIMIT_IP_PER_MIN", "0")
    monkeypatch.setenv("RATE_LIMIT_JOBS_PER_MIN", "7")
    c = load_config()
    assert c.rate_limit_ip_per_min == 0 and c.rate_limit_jobs_per_min == 7
    monkeypatch.setenv("RATE_LIMIT_USER_PER_MIN", "-1")
    with pytest.raises(ValueError, match="RATE_LIMIT_USER_PER_MIN"):
        load_config()
