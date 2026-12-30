"""Consistent database copies for `deploy/backup_client.sh`; never copy a live WAL database with `cp`.

    python -m core.backup_db core DEST_DIR            core.db (CORE_ENV, DATA_DIR) -> DEST_DIR/core.db, still encrypted
    python -m core.backup_db sqlite DEST_DIR SRC...   plain SQLite files (the policy modules') -> DEST_DIR/<name>; missing ones skipped
    python -m core.backup_db verify DB                a copy opens with FILE_KEY and passes integrity_check

Uses SQLite's online backup API, so a running core and worker are not stopped and the copy holds every committed write,
WAL included. The copy is under the same key as the original, so it is useless without `FILE_KEY`, which is never copied.
"""
import sys
from contextlib import closing
from pathlib import Path

import sqlcipher3  # also reads the policy modules' plain files: the core never imports sqlite3

from .config import file_key_problem, load_config
from .store import DatabaseKeyError, connect, db_keys, open_key


def _finish(dest: Path, db: sqlcipher3.Connection) -> None:
    db.execute("PRAGMA journal_mode = DELETE")  # a single self-contained file, no -wal or -shm beside it
    if (result := db.execute("PRAGMA integrity_check").fetchone()[0]) != "ok":
        raise ValueError(f"the copy {dest.name} failed integrity_check: {result}")


def backup_core(db_path: str, file_key: str, dest_dir: str) -> Path:
    """Copy the encrypted core.db to `dest_dir/core.db`. DatabaseKeyError when no `FILE_KEY` key opens it."""
    src_path = Path(db_path)
    if not src_path.is_file() or src_path.stat().st_size == 0:
        raise FileNotFoundError(f"no core.db at {db_path}")
    key = open_key(db_path, db_keys(file_key))  # the key that opens it (an older one after a rotation)
    dest = Path(dest_dir) / "core.db"
    dest.unlink(missing_ok=True)
    with closing(connect(db_path, key)) as src, closing(connect(str(dest), key)) as dst:
        src.backup(dst)
        _finish(dest, dst)
    return dest


def backup_sqlite(sources: list[str], dest_dir: str) -> list[Path]:
    """Copy each existing plain SQLite file into `dest_dir` under its own name."""
    done = []
    for s in sources:
        if not Path(s).is_file():
            continue
        dest = Path(dest_dir) / Path(s).name
        dest.unlink(missing_ok=True)
        with closing(sqlcipher3.connect(s, timeout=10, isolation_level=None)) as src, \
                closing(sqlcipher3.connect(str(dest), isolation_level=None)) as dst:
            src.backup(dst)
            _finish(dest, dst)
        done.append(dest)
    return done


def verify(db_path: str, file_key: str) -> int:
    """Number of tables of an encrypted copy that `FILE_KEY` opens; DatabaseKeyError or ValueError when it does not."""
    key = open_key(db_path, db_keys(file_key))
    with closing(connect(db_path, key, read_only=True)) as db:
        if (result := db.execute("PRAGMA integrity_check").fetchone()[0]) != "ok":
            raise ValueError(f"{Path(db_path).name} failed integrity_check: {result}")
        return db.execute("SELECT count(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0]


def main(argv: list[str]) -> str:
    usage = "usage: python -m core.backup_db core DEST_DIR | sqlite DEST_DIR SRC... | verify DB"
    if len(argv) < 2 or argv[0] not in ("core", "sqlite", "verify"):
        sys.exit(usage)
    mode, args = argv[0], argv[1:]
    try:
        if mode == "sqlite":
            return "\n".join(f"copied {p.name}" for p in backup_sqlite(args[1:], args[0])) or "no policy database to copy"
        config = load_config()
        if problem := file_key_problem(config):
            sys.exit(problem)
        if mode == "verify":
            return f"{Path(args[0]).name} opens with FILE_KEY, integrity ok, {verify(args[0], config.file_key)} tables"
        return f"copied {backup_core(str(Path(config.data_dir) / 'core.db'), config.file_key, args[0]).name}"
    except (DatabaseKeyError, ValueError, OSError, sqlcipher3.Error) as e:  # carries no key; one line, no traceback
        sys.exit(f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    print(main(sys.argv[1:]))
