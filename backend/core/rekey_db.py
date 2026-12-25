"""Re-key core.db to the first FILE_KEY key: `python -m core.rekey_db`. Run it with the services stopped.

After a key rotation (`new,old`) core.db may still be under the old key. SQLite's write lock covers a concurrent
writer, but a running core keeps the old key, so the installer runs this while core, worker and retention are stopped.
"""
import sys
from contextlib import closing
from pathlib import Path

import sqlcipher3

from .config import file_key_problem, load_config
from .store import DatabaseKeyError, connect, db_keys, open_key


def rekey(db_path: str, file_key: str) -> bool:
    """Move core.db to the first key. False when there is no database yet or it already uses that key."""
    path = Path(db_path)
    if not path.is_file() or path.stat().st_size == 0:
        return False
    keys = db_keys(file_key)
    current = open_key(db_path, keys)
    if current == keys[0]:
        return False
    with closing(connect(db_path, current)) as db:
        db.execute(f"PRAGMA rekey = \"x'{keys[0]}'\"")  # PRAGMA cannot bind parameters; keys come from db_keys
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    return True


def main() -> None:
    try:
        config = load_config()
    except ValueError as e:
        sys.exit(str(e))
    if problem := file_key_problem(config):
        sys.exit(problem)
    db_path = str(Path(config.data_dir) / "core.db")
    try:
        done = rekey(db_path, config.file_key)
    except (DatabaseKeyError, sqlcipher3.OperationalError) as e:  # a wrong key, or a database still locked by a writer
        sys.exit(str(e))
    if not Path(db_path).is_file() or Path(db_path).stat().st_size == 0:
        print("no core.db yet")
    elif done:
        print("core.db re-keyed to the first FILE_KEY key")
    else:
        print("core.db already uses the first FILE_KEY key")


if __name__ == "__main__":
    main()
