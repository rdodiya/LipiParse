"""File storage behind one small protocol (PRD 10.1): `put`, `get`, `delete`, `list`. Every file access goes through it.

Keys are `/`-separated, `<client_id>/<job_id>[/...]`. `LocalStorage` keeps each file gzip-compressed (lossless, read
back byte-identical) at `<root>/<key>.gz`. A Google Drive or S3 adapter implements the same protocol later; nothing
outside this file knows where bytes live.
"""
import gzip
import re
from pathlib import Path
from typing import Protocol

SEGMENT = re.compile(r"^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)*$")  # no '..', no leading/trailing dot, no separators
WINDOWS_DEVICES = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", re.IGNORECASE)


class Storage(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...  # FileNotFoundError when absent
    def delete(self, key: str) -> None: ...  # absent is fine
    def list(self, prefix: str) -> list[str]: ...


def check_key(key) -> list[str]:
    """The key's segments; ValueError for anything that could leave the tenant's folder (or the root)."""
    if not isinstance(key, str) or not key or len(key) > 512:
        raise ValueError("unsafe storage key")
    parts = key.split("/")
    if any(len(p) > 128 or not SEGMENT.match(p) or WINDOWS_DEVICES.match(p) for p in parts):
        raise ValueError("unsafe storage key")
    return parts


class LocalStorage:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key) -> Path:
        path = self.root.joinpath(*check_key(key))
        if not path.resolve().is_relative_to(self.root):  # a symlink planted under the root
            raise ValueError("unsafe storage key")
        return path

    def file(self, key: str) -> Path:
        """Where the key lives on disk (tests and operators only)."""
        path = self._path(key)
        return path.with_name(path.name + ".gz")

    def put(self, key: str, data: bytes) -> None:
        gz = self.file(key)
        gz.parent.mkdir(parents=True, exist_ok=True)
        gz.write_bytes(gzip.compress(data, mtime=0))

    def get(self, key: str) -> bytes:
        try:
            return gzip.decompress(self.file(key).read_bytes())
        except FileNotFoundError:
            return self._path(key).read_bytes()  # a raw file written before B8; FileNotFoundError when absent

    def delete(self, key: str) -> None:
        self.file(key).unlink(missing_ok=True)
        self._path(key).unlink(missing_ok=True)  # the pre-B8 raw file, if any

    def list(self, prefix: str) -> list[str]:
        base = self._path(prefix) if prefix else self.root
        if not base.is_dir():
            return []
        keys = (f.relative_to(self.root).as_posix() for f in base.rglob("*") if f.is_file())
        return sorted(k.removesuffix(".gz") for k in keys)
