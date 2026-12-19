"""Pure logic: no FastAPI, no HTTP, no I/O beyond reading its own manifest. Test it without a server."""
from pathlib import Path

import yaml

from .schemas import Manifest

MANIFEST_PATH = Path(__file__).with_name("manifest.yaml")


def load_manifest(path: Path = MANIFEST_PATH) -> Manifest:
    return Manifest(**yaml.safe_load(path.read_text(encoding="utf-8")))
