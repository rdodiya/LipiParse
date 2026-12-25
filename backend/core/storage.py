"""File storage behind one small protocol (PRD 10.1): `put`, `get`, `delete`, `list`. Every file access goes through it.

Keys are `/`-separated, `<client_id>/<job_id>[/...]`. `LocalStorage` compresses each file with gzip, then encrypts it
with AES-256-GCM (`FILE_KEY`) and keeps it at `<root>/<key>.enc` as `b"LPE1" + 12-byte nonce + ciphertext and tag`. The
storage key is the associated data, so a file moved to another key does not decrypt. A Google Drive or S3 adapter
implements the same protocol later; nothing outside this file knows where bytes live.
"""
import base64
import gzip
import os
import re
from pathlib import Path
from typing import Protocol

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC, NONCE_LEN = b"LPE1", 12

SEGMENT = re.compile(r"^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)*$")  # no '..', no leading/trailing dot, no separators
WINDOWS_DEVICES = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", re.IGNORECASE)


class StorageError(Exception):
    """A stored file cannot be decrypted, or no key was given. Never quotes the key."""


def raw_keys(file_key: str) -> list[bytes]:
    """`FILE_KEY`: urlsafe base64 of 32 bytes, comma separated; the first encrypts, any decrypts."""
    try:
        raw = [base64.urlsafe_b64decode(k.strip()) for k in file_key.split(",")]
    except (ValueError, TypeError):  # binascii.Error is a ValueError
        raw = []
    if not raw or any(len(r) != 32 for r in raw):
        raise ValueError("FILE_KEY must be one or more comma separated urlsafe base64 keys of 32 bytes")
    return raw


def parse_keys(file_key: str) -> list[AESGCM]:
    return [AESGCM(r) for r in raw_keys(file_key)]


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
    def __init__(self, root, file_key: str = ""):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        # An empty key builds, but put and get then raise StorageError. The app and the worker refuse to start without FILE_KEY.
        self.keys = parse_keys(file_key) if file_key.strip() else []

    def _path(self, key) -> Path:
        path = self.root.joinpath(*check_key(key))
        if not path.resolve().is_relative_to(self.root):  # a symlink planted under the root
            raise ValueError("unsafe storage key")
        return path

    def file(self, key: str) -> Path:
        """Where the key lives on disk (tests and operators only)."""
        path = self._path(key)
        return path.with_name(path.name + ".enc")

    def put(self, key: str, data: bytes) -> None:
        if not self.keys:
            raise StorageError("no FILE_KEY was given")
        path = self.file(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        nonce = os.urandom(NONCE_LEN)
        blob = MAGIC + nonce + self.keys[0].encrypt(nonce, gzip.compress(data, mtime=0), key.encode())
        tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
        try:
            with open(tmp, "wb") as f:
                f.write(blob)
                f.flush()
                os.fsync(f.fileno())  # on disk before the converter deletes its source
            os.replace(tmp, path)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise

    def get(self, key: str) -> bytes:
        if not self.keys:
            raise StorageError("no FILE_KEY was given")
        blob = self.file(key).read_bytes()  # FileNotFoundError when absent: an old .gz file is never served
        nonce, body = blob[4:4 + NONCE_LEN], blob[4 + NONCE_LEN:]
        if blob[:4] == MAGIC and len(body) >= 16:
            for k in self.keys:
                try:
                    return gzip.decompress(k.decrypt(nonce, body, key.encode()))
                except (InvalidTag, OSError, EOFError):
                    continue
        raise StorageError(f"stored file {key} cannot be decrypted")

    def delete(self, key: str) -> None:
        path = self._path(key)
        for name in (path.name + ".enc", path.name + ".gz", path.name):  # .gz and the raw name: files from before encryption
            path.with_name(name).unlink(missing_ok=True)

    def list(self, prefix: str) -> list[str]:
        base = self._path(prefix) if prefix else self.root
        if not base.is_dir():
            return []
        keys = (f.relative_to(self.root).as_posix() for f in base.rglob("*") if f.is_file())
        return sorted(k.removesuffix(".enc").removesuffix(".gz") for k in keys)
