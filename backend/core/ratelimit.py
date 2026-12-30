"""Request rate limiting: an in-process fixed-window counter, keyed by client IP, by user, and by wrong password.

`RateLimiter` is the counter (memory bounded, injectable clock). `RateLimitMiddleware` applies the per-IP ceilings to every
request before sign-in or any body is read; the per-user ceilings sit where the user is known (`jobs.caller`, the upload
check in `body_limit`). An answer is `429 {code: "rate_limited", retryable: true}` with `Retry-After`.

Limits are per process and reset on a restart. Caddy and Cloudflare in front of the API are the coarse outer layer; this is
the one that knows users. ponytail: one process, fixed window (a burst can straddle two windows, up to twice the limit);
move to Redis or a sliding window only if the API ever runs as several processes."""
import math
import threading
import time
from collections import OrderedDict

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .config import Config
from .identity import client_ip

PASSWORD_WINDOW = 15 * 60  # seconds a wrong password is remembered
IP_PASSWORD_FACTOR = 4     # an address may fail this many times more than one user on one file name


class RateLimited(Exception):
    """Rendered by the app as 429 (see `too_many`)."""

    def __init__(self, wait: int, message: str | None = None):
        self.wait, self.message = wait, message


def too_many(wait: int, message: str | None = None) -> JSONResponse:
    return JSONResponse({"code": "rate_limited", "message": message or f"Too many requests. Try again in {wait} seconds.",
                         "retryable": True}, status_code=429, headers={"Retry-After": str(wait)})


class RateLimiter:
    """`hit(key, limit, window)` counts one use and answers None, or the seconds to wait when `key` has used `limit` in
    its current window. `check` asks without counting; `add` counts without asking (a failure seen afterwards)."""

    def __init__(self, clock=time.monotonic, max_keys: int = 50_000):
        self.clock, self.max_keys = clock, max_keys
        self.hits: OrderedDict[str, list] = OrderedDict()  # key -> [window start, count, window], oldest start first
        self.lock = threading.Lock()  # sync routes run in a thread pool

    def _entry(self, key: str, window: int, now: float) -> list:
        e = self.hits.get(key)
        if e is not None and now - e[0] >= e[2]:  # expired: a new window
            del self.hits[key]
            e = None
        if e is None:
            if len(self.hits) >= self.max_keys:
                self._make_room(now)
            e = self.hits[key] = [now, 0, window]
        return e

    def _make_room(self, now: float) -> None:
        for k in [k for k, e in self.hits.items() if now - e[0] >= e[2]]:  # ponytail: O(n) sweep, only when full
            del self.hits[k]
        while len(self.hits) >= self.max_keys:  # still full of live keys: drop the oldest (an attacker with that many
            self.hits.popitem(last=False)       # addresses forgets one another's counts, but memory stays bounded)

    def _use(self, key: str, limit: int, window: int, count: bool) -> int | None:
        with self.lock:
            now = self.clock()
            e = self._entry(key, window, now)
            if e[1] >= limit:
                return max(1, math.ceil(e[0] + e[2] - now))
            e[1] += count
            return None

    def hit(self, key: str, limit: int, window: int) -> int | None:
        return self._use(key, limit, window, True)

    def check(self, key: str, limit: int, window: int) -> int | None:
        return self._use(key, limit, window, False)

    def add(self, key: str, window: int) -> None:
        with self.lock:
            self._entry(key, window, self.clock())[1] += 1


def password_keys(config: Config, who, name: str, ip: str | None) -> list[tuple[str, int]]:
    """(key, limit) pairs for wrong passwords on a locked PDF: one user on one file name, and one address; [] when off."""
    n = config.rate_limit_password_attempts
    if n <= 0:
        return []
    return [(f"pw:{who.client_id}:{who.user_id}:{name}", n), (f"pw:ip:{ip}", n * IP_PASSWORD_FACTOR)]


class RateLimitMiddleware:
    """Per-IP ceiling on every request. `/status` (the uptime check) has a bucket of its own, so a busy API never makes the
    monitor report an outage. CORS preflights answer before this runs (CORSMiddleware is outside it)."""

    def __init__(self, app: ASGIApp, config: Config):
        self.app, self.config = app, config

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            ip = client_ip(Request(scope), self.config.trusted_proxies) or "unknown"
            status = scope["path"] == "/status"
            limit = self.config.rate_limit_status_per_min if status else self.config.rate_limit_ip_per_min
            if limit > 0 and (wait := scope["app"].state.limiter.hit(f"{'status' if status else 'ip'}:{ip}", limit, 60)):
                return await too_many(wait)(scope, receive, send)
        await self.app(scope, receive, send)
