"""Core settings: from `core.env` (KEY=VALUE lines) overridden by the process environment."""
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from .store import SAFE_ID  # client ids name tenant folders

# Dev login: token -> (client_id, user). Accepted only when DEV_LOGIN is on (never in production).
DEV_TOKENS = {"dev-token": ("dev", "dev@local")}

# `googleClientId` and `devLogin` are added by GET /public-config from GOOGLE_CLIENT_ID and DEV_LOGIN (one source).
DEFAULT_PUBLIC_CONFIG = {
    "brand": {"name": "LipiParse"},
    "documentTypes": ["bank_statement"],
    "limits": {"maxPages": 3, "maxFileMb": 10},
    "screens": ["upload", "history", "settings"],
}



@dataclass
class Config:
    cors_origin: str = "http://localhost:3000"
    data_dir: str = "data"
    modules_file: str = "modules.yaml"
    dev_login: bool = False
    tokens: dict[str, tuple[str, str]] = field(default_factory=lambda: dict(DEV_TOKENS))
    public_config: dict = field(default_factory=lambda: json.loads(json.dumps(DEFAULT_PUBLIC_CONFIG)))
    google_client_id: str = ""
    allowed_email_domains: frozenset[str] = frozenset()  # "*" = any verified Google account (the public demo)
    allowed_emails: frozenset[str] = frozenset()
    default_client_id: str = "default"  # every Google user of this deployment belongs to this tenant
    trusted_proxies: frozenset[str] = frozenset()  # peers whose X-Forwarded-For is believed
    demo_client_ids: frozenset[str] = frozenset()  # tenants whose jobs are deleted after demo_retention_hours
    retention_days: int = 30
    demo_retention_hours: int = 24


def read_env_file(path: str) -> dict[str, str]:
    p = Path(path)
    if not p.is_file():
        return {}
    pairs = (line.split("=", 1) for line in p.read_text(encoding="utf-8").splitlines()
             if "=" in line and not line.lstrip().startswith("#"))
    return {k.strip(): v.strip() for k, v in pairs}


def csv_set(value: str | None, lower: bool = False) -> frozenset[str]:
    items = (x.strip() for x in (value or "").split(","))
    return frozenset(x.lower() if lower else x for x in items if x)


def load_config(env_file: str = "core.env") -> Config:
    env = {**read_env_file(os.environ.get("CORE_ENV", env_file)), **os.environ}
    config = Config()
    config.cors_origin = env.get("CORS_ORIGIN", config.cors_origin)
    config.data_dir = env.get("DATA_DIR", config.data_dir)
    config.modules_file = env.get("MODULES_FILE", config.modules_file)
    if env.get("PUBLIC_CONFIG_FILE"):
        config.public_config = json.loads(Path(env["PUBLIC_CONFIG_FILE"]).read_text(encoding="utf-8"))
    config.dev_login = env.get("DEV_LOGIN", "").strip().lower() in ("1", "true", "yes", "on")
    config.google_client_id = env.get("GOOGLE_CLIENT_ID", "").strip()
    config.allowed_email_domains = csv_set(env.get("ALLOWED_EMAIL_DOMAINS"), lower=True)
    config.allowed_emails = csv_set(env.get("ALLOWED_EMAILS"), lower=True)
    config.default_client_id = env.get("DEFAULT_CLIENT_ID", config.default_client_id).strip()
    config.trusted_proxies = csv_set(env.get("TRUSTED_PROXIES"))
    config.demo_client_ids = csv_set(env.get("DEMO_CLIENT_IDS"))
    config.retention_days = int(env.get("RETENTION_DAYS", config.retention_days))
    config.demo_retention_hours = int(env.get("DEMO_RETENTION_HOURS", config.demo_retention_hours))
    if not SAFE_ID.match(config.default_client_id):
        raise ValueError("DEFAULT_CLIENT_ID may hold only letters, digits, '-' and '_' (1 to 64)")
    if config.retention_days < 1 or config.demo_retention_hours < 1:
        raise ValueError("RETENTION_DAYS and DEMO_RETENTION_HOURS must be at least 1")
    return config
