"""Core settings: from `core.env` (KEY=VALUE lines) overridden by the process environment."""
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

# Dev auth until B7 (Google sign-in, access keys): token -> (client_id, user).
DEV_TOKENS = {"dev-token": ("dev", "dev@local")}

DEFAULT_PUBLIC_CONFIG = {
    "brand": {"name": "LipiParse"},
    "googleClientId": "",
    "devLogin": True,  # the frontend shows "Continue as dev user"; goes with DEV_TOKENS in B7
    "documentTypes": ["bank_statement"],
    "limits": {"maxPages": 3, "maxFileMb": 10},
    "screens": ["upload", "history", "settings"],
}


@dataclass
class Config:
    cors_origin: str = "http://localhost:3000"
    data_dir: str = "data"
    modules_file: str = "modules.yaml"
    tokens: dict[str, tuple[str, str]] = field(default_factory=lambda: dict(DEV_TOKENS))
    public_config: dict = field(default_factory=lambda: json.loads(json.dumps(DEFAULT_PUBLIC_CONFIG)))


def read_env_file(path: str) -> dict[str, str]:
    p = Path(path)
    if not p.is_file():
        return {}
    pairs = (line.split("=", 1) for line in p.read_text(encoding="utf-8").splitlines()
             if "=" in line and not line.lstrip().startswith("#"))
    return {k.strip(): v.strip() for k, v in pairs}


def load_config(env_file: str = "core.env") -> Config:
    env = {**read_env_file(os.environ.get("CORE_ENV", env_file)), **os.environ}
    config = Config()
    config.cors_origin = env.get("CORS_ORIGIN", config.cors_origin)
    config.data_dir = env.get("DATA_DIR", config.data_dir)
    config.modules_file = env.get("MODULES_FILE", config.modules_file)
    if env.get("PUBLIC_CONFIG_FILE"):
        config.public_config = json.loads(Path(env["PUBLIC_CONFIG_FILE"]).read_text(encoding="utf-8"))
    return config
