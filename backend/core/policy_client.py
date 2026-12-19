"""Policy hook (PRD 8.3): ask the `policy` module before a job. Not configured means allow.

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


class PolicyClient:
    def __init__(self, registry: Registry, timeout: float = 5.0):
        self.registry, self.timeout = registry, timeout

    def authorize(self, client_id: str, user_id: str, action: str, pages: int | None = None) -> Decision:
        try:
            url = self.registry.url("policy")
        except LookupError:
            return Decision(False, "policy_unavailable")
        if url is None:
            return Decision(True)
        body = {"caller": {"client_id": client_id, "user_id": user_id}, "action": action}
        if pages is not None:
            body["pages"] = pages
        try:
            r = httpx.post(f"{url}/authorize", json=body, timeout=self.timeout)
            r.raise_for_status()
            data = r.json()
        except (httpx.HTTPError, ValueError):
            return Decision(False, "policy_unavailable")
        if data.get("allow") is True:
            return Decision(True, None, data.get("limits") or {})
        return Decision(False, data.get("reason") or "denied", data.get("limits") or {})
