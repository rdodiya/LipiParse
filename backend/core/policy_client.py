"""Policy hook (PRD 8.3): ask the `policy` module before a job (`authorize`) and tell it what was used after (`usage`).
Not configured means allow.

Configured but refused, down or answering nonsense means deny (`policy_unavailable`): a broken policy must not
turn into free access.
"""
from dataclasses import dataclass, field

import httpx

from .registry import Registry


@dataclass
class Decision:
    allow: bool
    reason: str | None = None
    limits: dict = field(default_factory=dict)


def caller_body(client_id: str, user_id: str, email: str | None = None, ip: str | None = None) -> dict:
    body = {"client_id": client_id, "user_id": user_id}
    body.update({k: v for k, v in (("email", email), ("ip", ip)) if v})
    return body


class PolicyClient:
    def __init__(self, registry: Registry, timeout: float = 5.0):
        self.registry, self.timeout = registry, timeout

    def authorize(self, client_id: str, user_id: str, action: str, pages: int | None = None, *,
                  email: str | None = None, ip: str | None = None) -> Decision:
        try:
            url = self.registry.url("policy")
        except LookupError:
            return Decision(False, "policy_unavailable")
        if url is None:
            return Decision(True)
        body = {"caller": caller_body(client_id, user_id, email, ip), "action": action}
        if pages is not None:
            body["pages"] = pages
        try:
            r = httpx.post(f"{url}/authorize", json=body, timeout=self.timeout)
            r.raise_for_status()
            data = r.json()
        except (httpx.HTTPError, ValueError):
            return Decision(False, "policy_unavailable")
        if not isinstance(data, dict):
            return Decision(False, "policy_unavailable")
        limits = data.get("limits") if isinstance(data.get("limits"), dict) else {}
        if data.get("allow") is True:
            return Decision(True, None, limits)
        return Decision(False, str(data.get("reason") or "denied"), limits)

    def balance(self, client_id: str, user_id: str) -> dict:
        """What this user has used and left, from the policy's optional `GET /balance` (for `GET /me/plan`). Only the known
        fields (non-negative integers, and `annual_until` text) with well-formed values are passed on. `{}` when there is nothing to show: no policy, a policy without
        `/balance` (404), down, refused or answering nonsense. Informational, so never raises and never denies."""
        try:
            url = self.registry.url("policy")
        except LookupError:
            return {}
        if url is None:
            return {}
        try:
            r = httpx.get(f"{url}/balance", params={"client_id": client_id, "user_id": user_id}, timeout=self.timeout)
            r.raise_for_status()
            data = r.json()
        except (httpx.HTTPError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        out: dict = {}
        for key in ("trial_pages_left", "pages_left", "pages_used", "scans_used", "scans_left", "max_pages_per_scan"):
            value = data.get(key)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                out[key] = value
        if isinstance(data.get("annual_until"), str) and 0 < len(data["annual_until"]) <= 64:
            out["annual_until"] = data["annual_until"]
        return out

    def usage(self, client_id: str, user_id: str, action: str, pages: int, job_id: str | None = None) -> bool:
        """Record what a finished job used. True when recorded or no policy is configured; never raises."""
        try:
            url = self.registry.url("policy")
        except LookupError:
            return False
        if url is None:
            return True
        body = {"caller": caller_body(client_id, user_id), "action": action, "pages": max(int(pages), 0)}
        if job_id:
            body["job_id"] = job_id
        try:
            httpx.post(f"{url}/usage", json=body, timeout=self.timeout).raise_for_status()
        except httpx.HTTPError:
            return False
        return True
