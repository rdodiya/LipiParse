"""Who is calling (PRD 8.3 step 1): a Google ID token (the Google Identity Services `credential` the frontend sends as
`Authorization: Bearer <id_token>`) verified into a `Caller`, plus the caller's IP address.

Mapping rule (one deployment = one client's VM bundle): every accepted Google user belongs to the tenant
`DEFAULT_CLIENT_ID`; `user_id` is `google:<sub>` (Google's stable account id; an email can change). An account is
accepted when its email is verified and is in `ALLOWED_EMAILS` or its domain is in `ALLOWED_EMAIL_DOMAINS` and equals
the token's `hd` claim (`*` = any domain, for the public demo). Nothing configured = nobody (fail closed).
On tenants in `DEMO_CLIENT_IDS` the caller is scoped to their own data (`Caller.owner`).

Bad, expired or forged token: 401 `unauthorized`. Valid token, account not accepted: 403 `forbidden`. Google's
certificates unreachable: 503 `auth_unavailable` (retryable), so a network blip does not sign everyone out.
The token is checked per request only; nothing here touches jobs. Tokens are never logged.
"""
import ipaddress
import logging
import re
import time
from dataclasses import dataclass
from types import SimpleNamespace

import httpx
from google.auth import exceptions as google_exceptions
from google.oauth2 import id_token as google_id_token
from starlette.requests import Request

from .config import Config

log = logging.getLogger("core.identity")
MAX_TOKEN_CHARS = 8192  # Google ID tokens are about 1 to 1.5 KB


@dataclass
class Caller:
    client_id: str
    user_id: str
    email: str | None = None
    # Demo tenants (DEMO_CLIENT_IDS) are shared by strangers, so there the caller sees only their own jobs, parties and
    # templates: `owner` is their user_id and every Store read or delete filters on it. None: the whole tenant (a firm).
    owner: str | None = None


class AuthError(Exception):
    def __init__(self, status: int, code: str, message: str, retryable: bool = False):
        self.status, self.code, self.message, self.retryable = status, code, message, retryable


def unauthorized() -> AuthError:
    return AuthError(401, "unauthorized", "Sign in to continue.")


def forbidden() -> AuthError:
    return AuthError(403, "forbidden", "This account is not allowed to use this service.")


class CertsTransport:
    """The google-auth transport for the one GET it makes (Google's signing certificates), over httpx, cached for the
    response's `max-age` so sign-in does not fetch the certificates on every request. Tests pass a fake instead."""

    def __init__(self, timeout: float = 5.0):
        self.timeout, self.cache = timeout, {}  # url -> (expires_at_monotonic, body)

    def __call__(self, url, method="GET", body=None, headers=None, timeout=None, **_):
        hit = self.cache.get(url)
        if hit and hit[0] > time.monotonic():
            return SimpleNamespace(status=200, headers={}, data=hit[1])
        try:
            r = httpx.get(url, timeout=timeout or self.timeout)
        except httpx.HTTPError as e:
            raise google_exceptions.TransportError("Google certificates unreachable") from e
        if r.status_code == 200:
            max_age = re.search(r"max-age=(\d+)", r.headers.get("cache-control", ""))
            self.cache[url] = (time.monotonic() + min(int(max_age[1]) if max_age else 0, 86400), r.content)
        return SimpleNamespace(status=r.status_code, headers=dict(r.headers), data=r.content)


def accepted(email: str, config: Config, hd: str | None = None) -> bool:
    """An exact ALLOWED_EMAILS entry, `*`, or a listed domain that is also the token's `hd` (Google Workspace domain):
    the email domain alone is not enough, as a personal Google account can be registered with a firm address."""
    domains = config.allowed_email_domains
    domain = email.rsplit("@", 1)[-1]
    return email in config.allowed_emails or "*" in domains or (domain in domains and hd == domain)


def verify_google_token(id_token: str, config: Config, transport) -> Caller:
    """Verify signature, audience (`GOOGLE_CLIENT_ID`), issuer and expiry, then map to this deployment's tenant."""
    if not config.google_client_id:  # never call google-auth with audience None: it would skip the audience check
        raise unauthorized()
    if not id_token or len(id_token) > MAX_TOKEN_CHARS:
        raise unauthorized()
    try:
        info = google_id_token.verify_oauth2_token(id_token, transport, audience=config.google_client_id)
    except google_exceptions.TransportError:
        log.warning("google certificates unreachable")
        raise AuthError(503, "auth_unavailable", "Sign-in cannot be checked right now. Try again shortly.", retryable=True)
    except Exception as e:  # any malformed, forged, expired or foreign token; never log the token or the message
        log.info("google id token rejected: %s", type(e).__name__)
        raise unauthorized()
    sub, email = info.get("sub"), info.get("email")
    if not isinstance(sub, str) or not sub:
        raise unauthorized()
    if not isinstance(email, str) or info.get("email_verified") not in (True, "true"):
        raise AuthError(403, "forbidden", "This Google account has no verified email address.")
    email = email.strip().lower()
    hd = info.get("hd")
    if not accepted(email, config, hd.strip().lower() if isinstance(hd, str) else None):
        raise forbidden()
    return Caller(config.default_client_id, f"google:{sub}", email)


def caller_from_header(authorization: str | None, config: Config, transport) -> Caller:
    """Dev tokens only when DEV_LOGIN is on; everything else must be a Google ID token."""
    scheme, _, token = (authorization or "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        raise unauthorized()
    if config.dev_login and token in config.tokens:
        who = Caller(*config.tokens[token])
    else:
        who = verify_google_token(token, config, transport)
    if who.client_id in config.demo_client_ids:  # the one place the per-user scope is decided
        who.owner = who.user_id
    return who


def client_ip(request: Request, trusted_proxies: frozenset[str]) -> str | None:
    """The peer address; when the peer is a trusted proxy, the rightmost X-Forwarded-For hop that is not one of our
    proxies (hops to its left were written by the client and can be forged)."""
    peer = request.client.host if request.client else None
    if peer not in trusted_proxies:
        return peer
    hops = [h.strip() for h in ",".join(request.headers.getlist("x-forwarded-for")).split(",") if h.strip()]
    for hop in reversed(hops):
        if hop not in trusted_proxies:
            try:
                return str(ipaddress.ip_address(hop))
            except ValueError:
                return peer
    return peer
