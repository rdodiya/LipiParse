"""Core settings: from `core.env` (KEY=VALUE lines) overridden by the process environment."""
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from cryptography.fernet import Fernet

from .storage import parse_keys
from .store import SAFE_ID  # client ids name tenant folders

# Dev login: token -> (client_id, user). Accepted only when DEV_LOGIN is on (never in production).
DEV_TOKENS = {"dev-token": ("dev", "dev@local")}

# `googleClientId` and `devLogin` are added by GET /public-config from GOOGLE_CLIENT_ID and DEV_LOGIN (one source).
DEFAULT_PUBLIC_CONFIG = {
    "brand": {"name": "LipiParse"},
    "documentTypes": ["bank_statement"],
    "limits": {"maxPages": 5, "maxFileMb": 10},
    "screens": ["upload", "history", "templates", "compare", "settings"],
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
    max_body_kb: int = 128  # largest JSON request body, in KB (uploads and result edits have their own ceilings)
    max_uploads: int = 2  # uploads (POST /jobs) read at the same time; one more is answered 503 busy, retryable
    max_module_response_mb: int = 12  # largest module answer the worker reads, MB (the OCR JSON of a job)
    max_stored_jobs: int = 1000  # stored jobs per user, failed ones included (retention is 30 days: 33 a day); more is 429 storage_limit
    max_stored_mb: int = 1000  # stored upload bytes per user, MB (original plus any decrypted copy); at 10 MB a file that is 100 files
    retention_days: int = 30
    demo_retention_hours: int = 720  # 30 days, matching the site's "kept for 30 days"
    # Rate limits (core/ratelimit.py), per minute unless noted; 0 switches one off.
    rate_limit_ip_per_min: int = 600  # any route, per client IP (a firm's office shares one address)
    rate_limit_status_per_min: int = 60  # GET /status, per client IP, in a bucket of its own (the uptime check)
    rate_limit_user_per_min: int = 300  # any signed-in route, per user
    rate_limit_jobs_per_min: int = 10  # POST /jobs, per user
    rate_limit_password_attempts: int = 5  # wrong PDF passwords per user and file name per 15 minutes (per IP: 4 times that)
    # Google Drive (core/drive.py). Off by default; on needs all four below. The secret and the key: environment only.
    drive_enabled: bool = False
    drive_client_id: str = ""
    drive_client_secret: str = field(default="", repr=False)
    drive_redirect_uri: str = ""
    drive_token_key: str = field(default="", repr=False)  # Fernet key(s), comma separated: the first encrypts
    file_key: str = field(default="", repr=False)  # AES-256 key(s) for stored files, comma separated: the first encrypts


RATE_LIMITS = ("rate_limit_ip_per_min", "rate_limit_status_per_min", "rate_limit_user_per_min", "rate_limit_jobs_per_min",
               "rate_limit_password_attempts")  # their env names are the upper-case field names


def drive_problem(config: Config) -> str | None:
    """Why Drive cannot run as configured, or None. Never quotes a secret or the key."""
    if not config.drive_enabled:
        return None
    for name in ("drive_client_id", "drive_client_secret", "drive_redirect_uri", "drive_token_key"):
        if not getattr(config, name).strip():
            return f"DRIVE_ENABLED is on but {name.upper()} is not set"
    try:
        [Fernet(k.strip()) for k in config.drive_token_key.split(",")]
    except (ValueError, TypeError):
        return "DRIVE_TOKEN_KEY is not a valid Fernet key (see core/README.md, Google Drive, to generate one)"
    return None


def file_key_problem(config: Config) -> str | None:
    """Why stored files cannot be encrypted as configured, or None. Never quotes the key."""
    try:
        parse_keys(config.file_key)
    except ValueError as e:
        return str(e) if config.file_key.strip() else "FILE_KEY is not set"
    return None


def max_file_mb(config: Config) -> int:
    """The upload limit in MB: `limits.maxFileMb` of the public config, the one value that the core, the site and the
    docs (Caddy's `max_size`, the ocr module's ceiling) are all kept above."""
    return int(config.public_config.get("limits", {}).get("maxFileMb", 10))


def on(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")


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
    config.dev_login = on(env.get("DEV_LOGIN"))
    config.google_client_id = env.get("GOOGLE_CLIENT_ID", "").strip()
    config.allowed_email_domains = csv_set(env.get("ALLOWED_EMAIL_DOMAINS"), lower=True)
    config.allowed_emails = csv_set(env.get("ALLOWED_EMAILS"), lower=True)
    config.default_client_id = env.get("DEFAULT_CLIENT_ID", config.default_client_id).strip()
    config.trusted_proxies = csv_set(env.get("TRUSTED_PROXIES"))
    config.demo_client_ids = csv_set(env.get("DEMO_CLIENT_IDS"))
    config.max_body_kb = int(env.get("MAX_REQUEST_BODY_KB", config.max_body_kb))
    config.max_uploads = int(env.get("MAX_CONCURRENT_UPLOADS", config.max_uploads))
    config.max_module_response_mb = int(env.get("MAX_MODULE_RESPONSE_MB", config.max_module_response_mb))
    config.max_stored_jobs = int(env.get("MAX_STORED_JOBS_PER_USER", config.max_stored_jobs))
    config.max_stored_mb = int(env.get("MAX_STORED_MB_PER_USER", config.max_stored_mb))
    config.retention_days = int(env.get("RETENTION_DAYS", config.retention_days))
    config.demo_retention_hours = int(env.get("DEMO_RETENTION_HOURS", config.demo_retention_hours))
    for name in RATE_LIMITS:
        setattr(config, name, int(env.get(name.upper(), getattr(config, name))))
        if getattr(config, name) < 0:
            raise ValueError(f"{name.upper()} must be 0 (off) or more")
    config.drive_enabled = on(env.get("DRIVE_ENABLED"))
    config.drive_client_id = env.get("DRIVE_CLIENT_ID", "").strip()
    config.drive_client_secret = env.get("DRIVE_CLIENT_SECRET", "").strip()
    config.drive_redirect_uri = env.get("DRIVE_REDIRECT_URI", "").strip()
    config.drive_token_key = env.get("DRIVE_TOKEN_KEY", "").strip()
    config.file_key = env.get("FILE_KEY", "").strip()
    if problem := drive_problem(config):
        raise ValueError(problem)
    if not SAFE_ID.match(config.default_client_id):
        raise ValueError("DEFAULT_CLIENT_ID may hold only letters, digits, '-' and '_' (1 to 64)")
    if config.retention_days < 1 or config.demo_retention_hours < 1:
        raise ValueError("RETENTION_DAYS and DEMO_RETENTION_HOURS must be at least 1")
    for name, value in (("MAX_REQUEST_BODY_KB", config.max_body_kb), ("MAX_CONCURRENT_UPLOADS", config.max_uploads),
                        ("MAX_MODULE_RESPONSE_MB", config.max_module_response_mb),
                        ("MAX_STORED_JOBS_PER_USER", config.max_stored_jobs), ("MAX_STORED_MB_PER_USER", config.max_stored_mb)):
        if value < 1:
            raise ValueError(f"{name} must be at least 1")
    limit = config.public_config.get("limits", {}).get("maxFileMb", 10)
    if type(limit) is not int or limit < 1:
        raise ValueError("limits.maxFileMb in the public config must be a whole number of MB, at least 1")
    return config
