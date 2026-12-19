"""Module registry: `modules.yaml` names each module's URL; `check()` asks every module for /health and /manifest.

The core talks to modules over HTTP only. A module whose `contract_version` the core does not support is refused:
`url()` raises for it and `/status` reports why.
"""
from dataclasses import dataclass

import httpx
import yaml

SUPPORTED_CONTRACTS = {"ca-extract/1"}


@dataclass
class ModuleStatus:
    name: str
    url: str
    status: str  # ok | down | refused
    kind: str | None = None
    version: str | None = None
    contract_version: str | None = None
    error: str | None = None


class Registry:
    def __init__(self, modules: dict[str, str], pipelines: dict[str, list[str]] | None = None):
        self.modules = modules
        self.pipelines = pipelines or {}
        self.statuses: dict[str, ModuleStatus] = {}

    def url(self, name: str) -> str | None:
        """The module's base URL; None when not configured; LookupError when the last check refused it."""
        if name not in self.modules:
            return None
        status = self.statuses.get(name)
        if status and status.status == "refused":
            raise LookupError(f"module {name} is refused: {status.error}")
        return self.modules[name]

    def check(self, timeout: float = 2.0) -> dict[str, ModuleStatus]:
        self.statuses = {name: check_module(name, url, timeout) for name, url in self.modules.items()}
        return self.statuses


def check_module(name: str, url: str, timeout: float) -> ModuleStatus:
    try:
        with httpx.Client(base_url=url, timeout=timeout) as http:
            http.get("/health").raise_for_status()
            r = http.get("/manifest")
            r.raise_for_status()
            manifest = r.json()
    except (httpx.HTTPError, ValueError) as e:
        return ModuleStatus(name, url, "down", error=f"{type(e).__name__}: {str(e)[:200]}")
    status = ModuleStatus(name, url, "ok", manifest.get("kind"), manifest.get("version"), manifest.get("contract_version"))
    if status.contract_version not in SUPPORTED_CONTRACTS:
        status.status = "refused"
        status.error = (f"unsupported contract_version {status.contract_version!r}; "
                        f"supported: {', '.join(sorted(SUPPORTED_CONTRACTS))}")
    return status


def load_registry(path: str) -> Registry:
    """modules.yaml: `modules: {name: url}` and, used from B3, `pipelines: {document_type: [module names]}`.
    A missing file means no modules (and so no policy: everything is allowed)."""
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except FileNotFoundError:
        data = {}
    return Registry({str(k): str(v).rstrip("/") for k, v in (data.get("modules") or {}).items()}, data.get("pipelines"))
