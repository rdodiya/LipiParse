"""Convert files written before encryption (`.gz` or raw) to `.enc` storage. Run once: `python -m core.encrypt_files`.

A source is removed only when its encrypted copy reads back equal to the source. Files that differ or fail are kept,
reported by path and error type, and the run goes on. Re-running is safe: finished files are skipped.
"""
import gzip
import sys
import zlib
from pathlib import Path

from .config import file_key_problem, load_config
from .storage import LocalStorage, StorageError

FAILURES = (ValueError, OSError, EOFError, zlib.error, StorageError)


class ConversionError(Exception):
    """Some sources were kept. `failures` holds (path, error type name); never contents or the key."""

    def __init__(self, failures: list[tuple[str, str]]):
        super().__init__(f"{len(failures)} file(s) not converted")
        self.failures = failures


def _readable(storage: LocalStorage, key: str) -> bool:
    try:
        storage.get(key)
        return True
    except FAILURES:
        return False


def encrypt_files(root: Path, file_key: str) -> int:
    """Convert every plain file under `root`; return how many were converted and removed."""
    storage = LocalStorage(root, file_key)
    encrypted = [p.relative_to(storage.root).as_posix().removesuffix(".enc")
                 for p in Path(storage.root).rglob("*.enc") if p.is_file()]
    if encrypted and not any(_readable(storage, k) for k in encrypted):
        raise StorageError("FILE_KEY decrypts none of the existing .enc files: wrong or replaced key")
    sources = [p for p in Path(storage.root).rglob("*")
               if p.is_file() and not p.name.endswith((".enc", ".tmp"))]
    sources.sort(key=lambda p: not p.name.endswith(".gz"))  # .gz first: a raw file beside its .gz is then compared to it
    converted, failures = 0, []
    for src in sources:
        rel = src.relative_to(storage.root).as_posix()
        try:
            data = src.read_bytes()
            key = rel
            if src.name.endswith(".gz"):
                key, data = rel.removesuffix(".gz"), gzip.decompress(data)
            if storage.file(key).exists():
                if storage.get(key) != data:
                    raise StorageError("differs from the encrypted copy")
            else:
                storage.put(key, data)
                if storage.get(key) != data:
                    raise StorageError("read-back differs")
            src.unlink()
            converted += 1
        except FAILURES as e:
            failures.append((rel, type(e).__name__))
    if failures:
        raise ConversionError(failures)
    return converted


def main() -> None:
    try:
        config = load_config()
    except ValueError as e:
        sys.exit(str(e))
    if problem := file_key_problem(config):
        sys.exit(problem)
    root = Path(config.data_dir) / "files"
    if not root.is_dir():
        sys.exit(f"{root} does not exist")
    try:
        count = encrypt_files(root, config.file_key)
    except StorageError as e:  # the key matches no existing .enc: nothing was converted
        sys.exit(str(e))
    except ConversionError as e:
        for rel, kind in e.failures:
            print(f"FAILED {rel}: {kind}", file=sys.stderr)
        print(f"{len(e.failures)} file(s) kept; fix and re-run", file=sys.stderr)
        sys.exit(1)
    print(f"{root.resolve()}: {count} file(s) converted")


if __name__ == "__main__":
    main()
