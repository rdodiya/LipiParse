"""Convert files written before encryption (`.gz` or raw) to `.enc` storage. Run once: `python -m core.encrypt_files`.

A source is removed only after its encrypted copy reads back. Re-running is safe: finished files are skipped.
"""
import gzip
import sys
from pathlib import Path

from .config import file_key_problem, load_config
from .storage import LocalStorage, StorageError


def encrypt_files(root: Path, file_key: str) -> int:
    """Convert every plain file under `root`; return how many sources were handled."""
    storage = LocalStorage(root, file_key)
    sources = [p for p in Path(storage.root).rglob("*")
               if p.is_file() and not p.name.endswith((".enc", ".tmp"))]
    sources.sort(key=lambda p: not p.name.endswith(".gz"))  # .gz first: a raw file beside its .gz is then just removed
    for src in sources:
        rel = src.relative_to(storage.root).as_posix()
        if src.name.endswith(".gz"):
            key, data = rel.removesuffix(".gz"), None
        else:
            key, data = rel, src.read_bytes()
        if storage.file(key).exists():
            storage.get(key)  # must read back before the source goes
        else:
            if data is None:
                data = gzip.decompress(src.read_bytes())
            storage.put(key, data)
            if storage.get(key) != data:
                raise StorageError(f"read-back of {key} differs; {src.name} kept")
        src.unlink()
    return len(sources)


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
    count = encrypt_files(root, config.file_key)
    print(f"{root.resolve()}: {count} file(s) converted")


if __name__ == "__main__":
    main()
