"""The only place that touches SQLite and, through the `Storage` adapter, the tenant files. Every tenant query takes
`client_id`; job, party and template queries also take `owner` (`Caller.owner`: the user on a demo tenant, else None).

The one deliberate exception is `claim_next_job`: the worker serves all tenants, round-robin.
"""
import hmac
import json
import re
import uuid
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

import sqlcipher3

from .results import JobResult
from .storage import LocalStorage, Storage, raw_keys

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE,
    client_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    party_id TEXT,
    content_type TEXT,
    status TEXT NOT NULL DEFAULT 'queued',
    error_code TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    max_pages INTEGER,
    locked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS parties (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (client_id, name_key)
);
CREATE TABLE IF NOT EXISTS templates (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    party_id TEXT,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL,
    mapping TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_by_client ON jobs (client_id, seq);
CREATE INDEX IF NOT EXISTS jobs_by_status ON jobs (status, seq);
CREATE TABLE IF NOT EXISTS results (
    job_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (job_id, revision)
);
CREATE TABLE IF NOT EXISTS images (
    job_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    page INTEGER NOT NULL,
    format TEXT NOT NULL,
    data BLOB NOT NULL,
    PRIMARY KEY (job_id, seq)
);
CREATE TABLE IF NOT EXISTS queue_turns(client_id TEXT PRIMARY KEY, turn INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS audit (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id TEXT NOT NULL,
    job_id TEXT,
    event TEXT NOT NULL,
    reason TEXT,
    at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_settings (
    client_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    keep_history INTEGER NOT NULL DEFAULT 1,
    history_off_at TEXT,
    PRIMARY KEY (client_id, user_id)
);
CREATE TABLE IF NOT EXISTS drive_tokens (
    client_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    ciphertext BLOB NOT NULL,
    needs_reconnect INTEGER NOT NULL DEFAULT 0,
    connected_at TEXT NOT NULL,
    PRIMARY KEY (client_id, user_id)
);
CREATE TABLE IF NOT EXISTS drive_oauth_states (
    state TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    verifier TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS search_index USING fts5(
    text, client_id UNINDEXED, user_id UNINDEXED, job_id UNINDEXED, row UNINDEXED,
    tokenize = "unicode61 remove_diacritics 0 categories 'L* N* Co M*'"
);
"""
# search_index: M* (combining marks) are token characters, so Gujarati and Hindi vowel signs and viramas stay inside
# their word. ponytail: client_id/user_id/job_id are UNINDEXED, so the tenant filter and the per-job delete scan the
# matched (or all) FTS rows; fine to a few hundred thousand rows, then add an external-content table keyed by job.

DB_KEY = re.compile(r"^[0-9a-f]{64}$")
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
# A job and whether its latest result revision is an edit (revision 2 or later exists; revision 1 is the OCR output).
JOB_COLUMNS = "jobs.*, EXISTS (SELECT 1 FROM results r WHERE r.job_id = jobs.id AND r.revision > 1) AS edited_by_user"


def db_keys(file_key: str) -> list[str]:
    """The database key for each `FILE_KEY` key, in order: 64 hex characters derived from the raw key, so the file key
    itself never opens `core.db`. ValueError when `file_key` is empty or malformed."""
    return [hmac.new(raw, b"lipiparse core.db", "sha256").hexdigest() for raw in raw_keys(file_key)]


def connect(db_path: str, key: str, timeout: float = 10, read_only: bool = False) -> sqlcipher3.Connection:
    """An open SQLCipher connection to `db_path` under the 64-hex raw `key`. The caller closes it. `read_only` opens it
    `mode=ro`, so closing it cannot checkpoint a WAL left by a killed writer."""
    if not DB_KEY.match(key):
        raise ValueError("the database key must be 64 lowercase hex characters")
    if read_only:
        db = sqlcipher3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True, timeout=timeout, isolation_level=None)
    else:
        db = sqlcipher3.connect(db_path, timeout=timeout, isolation_level=None)
    try:
        db.execute("PRAGMA cipher_log_level = NONE")  # a wrong key would log to stderr
        db.execute(f"PRAGMA key = \"x'{key}'\"")  # PRAGMA cannot bind parameters; `key` is validated above
        db.execute("PRAGMA temp_store = MEMORY")  # sort and index temp data never reaches disk
        db.execute("PRAGMA secure_delete = ON")  # deleted or replaced rows (Drive tokens, results) are zeroed
    except BaseException:
        db.close()
        raise
    db.row_factory = sqlcipher3.Row
    return db


@dataclass
class Job:
    id: str
    client_id: str
    user_id: str
    name: str
    party_id: str | None
    content_type: str | None
    status: str  # queued | running | done | failed
    error_code: str | None
    error_message: str | None
    created_at: str
    max_pages: int | None = None  # from the policy's limits at upload; the worker fails a longer file (page_limit)
    edited_by_user: bool = False  # the latest result revision is an edit (get_job and list_jobs only)
    locked: bool = False  # the stored original is an encrypted PDF; the worker reads the derived copy (`read_input`)
    drive_status: str | None = None  # None | pending | uploading | done | failed (core/drive_worker.py)
    drive_revision: int | None = None  # the result revision last saved to Drive; None: nothing saved yet
    template_id: str | None = None  # the template the worker applies after /parse (core/templates.py)

    def __post_init__(self):
        self.edited_by_user = bool(self.edited_by_user)  # SQLite's 0 or 1
        self.locked = bool(self.locked)

    @classmethod
    def of(cls, row: sqlcipher3.Row) -> "Job":
        return cls(**{k: row[k] for k in cls.__dataclass_fields__ if k in row.keys()})


class DriveToken(NamedTuple):
    ciphertext: bytes  # the Fernet-encrypted refresh token; never decrypted here
    needs_reconnect: bool


class DatabaseKeyError(ValueError):
    """core.db is unencrypted, or no `FILE_KEY` key opens it. The message names the path and `FILE_KEY`, never a key."""


def open_key(db_path: str, keys: list[str]) -> str:
    """The first of `keys` that opens `db_path`. A missing or empty file returns `keys[0]` and creates nothing."""
    path = Path(db_path)
    if not path.is_file() or path.stat().st_size == 0:
        return keys[0]
    with path.open("rb") as f:
        if f.read(16) == b"SQLite format 3\x00":
            raise DatabaseKeyError(f"{db_path} is not encrypted. This release keeps core.db encrypted with FILE_KEY and does not "
                                   "convert an unencrypted one: on a development machine, delete the data folder and start again")
    for key in keys:
        try:
            with closing(connect(db_path, key, read_only=True)) as db:  # a refused open must not touch the files
                db.execute("SELECT count(*) FROM sqlite_master").fetchone()
            return key
        except sqlcipher3.OperationalError:  # "database is locked" and the like: not a key problem, and carries no key
            raise
        except sqlcipher3.DatabaseError:
            continue
    raise DatabaseKeyError(f"FILE_KEY does not open {db_path}: wrong or replaced key, or the file is damaged")


class Store:
    def __init__(self, db_path: str, files_dir: str, storage: Storage | None = None, file_key: str = ""):
        self.db_path, self.files_dir = db_path, Path(files_dir)
        self._db_key = open_key(db_path, db_keys(file_key))  # before anything is created: a refusal changes nothing
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.storage = storage or LocalStorage(files_dir, file_key)
        with self._db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
            columns = {r["name"] for r in db.execute("PRAGMA table_info(jobs)")}
            if "max_pages" not in columns:  # a B2-B6 database
                db.execute("ALTER TABLE jobs ADD COLUMN max_pages INTEGER")
            if "locked" not in columns:  # a B2-B9 database
                db.execute("ALTER TABLE jobs ADD COLUMN locked INTEGER NOT NULL DEFAULT 0")
            if "drive_status" not in columns:  # a B2-B11 database
                db.execute("ALTER TABLE jobs ADD COLUMN drive_status TEXT")
                db.execute("ALTER TABLE jobs ADD COLUMN drive_revision INTEGER")
            if "template_id" not in columns:  # a B2-B12 database
                db.execute("ALTER TABLE jobs ADD COLUMN template_id TEXT")
            if "size" not in columns:  # stored upload bytes, for the per-user cap; rows from before count 0
                db.execute("ALTER TABLE jobs ADD COLUMN size INTEGER NOT NULL DEFAULT 0")
            for table in ("parties", "templates"):  # the owner on demo tenants (Caller.owner); NULL: the whole tenant
                if "user_id" not in {r["name"] for r in db.execute(f"PRAGMA table_info({table})")}:  # constant names
                    db.execute(f"ALTER TABLE {table} ADD COLUMN user_id TEXT")
            try:  # FTS5 drops a deleted row's tokens at once, not at the next segment merge (stored in the table's config)
                db.execute("INSERT INTO search_index (search_index, rank) VALUES ('secure-delete', 1)")
            except sqlcipher3.OperationalError:  # an SQLite without the option: deleted words linger until FTS5 merges
                pass
            db.execute("DROP INDEX IF EXISTS templates_unique_name")  # before user_id: one name per tenant and party
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS templates_unique_name_v2 ON templates "
                       "(client_id, COALESCE(user_id, ''), COALESCE(party_id, ''), name_key)")

    @contextmanager
    def _db(self):
        # One connection per call: safe across FastAPI's threadpool and the separate worker process.
        with closing(connect(self.db_path, self._db_key)) as db:
            yield db

    @contextmanager
    def _tx(self):
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise

    @staticmethod
    def _key(client_id: str, job_id: str) -> str:
        if not (SAFE_ID.match(client_id) and SAFE_ID.match(job_id)):
            raise ValueError("unsafe id")
        return f"{client_id}/{job_id}"

    def _file(self, client_id: str, job_id: str) -> Path:
        """The job's file on disk (LocalStorage only; tests)."""
        return self.storage.file(self._key(client_id, job_id))

    def create_job(self, client_id: str, user_id: str, name: str, data: bytes,
                   party_id: str | None = None, content_type: str | None = None, max_pages: int | None = None,
                   decrypted: bytes | None = None, template_id: str | None = None) -> Job:
        """`data` is stored as uploaded (the download). `decrypted` (an encrypted PDF opened at upload) is stored beside
        it under its own key and marks the job `locked`: the worker reads that copy, never the original."""
        job_id = uuid.uuid4().hex
        self.storage.put(self._key(client_id, job_id), data)
        if decrypted is not None:
            self.storage.put(self._input_key(client_id, job_id), decrypted)
        created = datetime.now(timezone.utc).isoformat()
        try:
            with self._db() as db:
                db.execute("INSERT INTO jobs (id, client_id, user_id, name, party_id, content_type, created_at, max_pages, "
                           "locked, template_id, size) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                           (job_id, client_id, user_id, name, party_id, content_type, created, max_pages,
                            decrypted is not None, template_id, len(data) + len(decrypted or b"")))
        except BaseException:  # no row: retention would never find these files, so remove them now
            self.storage.delete(self._input_key(client_id, job_id))
            self.storage.delete(self._key(client_id, job_id))
            raise
        return self.get_job(client_id, job_id)

    def stored_usage(self, client_id: str, user_id: str) -> tuple[int, int]:
        """(jobs, upload bytes) this user still has stored, whatever their status: what the upload caps count."""
        with self._db() as db:
            row = db.execute("SELECT COUNT(*), COALESCE(SUM(size), 0) FROM jobs WHERE client_id = ? AND user_id = ?",
                             (client_id, user_id)).fetchone()
        return row[0], row[1]

    # `owner` (Caller.owner): on a demo tenant only that user's rows; None: the whole tenant. Another user's job is
    # then simply not found, so routes answer 404, never 403.

    def get_job(self, client_id: str, job_id: str, owner: str | None = None) -> Job | None:
        with self._db() as db:
            row = db.execute(f"SELECT {JOB_COLUMNS} FROM jobs WHERE client_id = ? AND id = ? AND (? IS NULL OR user_id = ?)",
                             (client_id, job_id, owner, owner)).fetchone()
        return Job.of(row) if row else None

    def list_jobs(self, client_id: str, party_id: str | None = None, owner: str | None = None) -> list[Job]:
        """Newest first; with party_id only that party's jobs."""
        with self._db() as db:
            rows = db.execute(f"SELECT {JOB_COLUMNS} FROM jobs WHERE client_id = ? AND (? IS NULL OR party_id = ?) "
                              "AND (? IS NULL OR user_id = ?) ORDER BY seq DESC",
                              (client_id, party_id, party_id, owner, owner)).fetchall()
        return [Job.of(r) for r in rows]

    @classmethod
    def _input_key(cls, client_id: str, job_id: str) -> str:
        """Where a locked job's decrypted copy lives (next to the original, same tenant folder)."""
        return f"{cls._key(client_id, job_id)}.unlocked"

    def read_file(self, client_id: str, job_id: str) -> bytes | None:
        """The original, exactly as uploaded (the download)."""
        if not self.get_job(client_id, job_id):
            return None
        try:
            return self.storage.get(self._key(client_id, job_id))
        except FileNotFoundError:
            return None

    def read_input(self, client_id: str, job_id: str) -> bytes | None:
        """What the worker processes: the decrypted copy of a locked job, otherwise the original."""
        job = self.get_job(client_id, job_id)
        if not job:
            return None
        try:
            return self.storage.get(self._input_key(client_id, job_id) if job.locked else self._key(client_id, job_id))
        except FileNotFoundError:
            return None

    def delete_job(self, client_id: str, job_id: str, owner: str | None = None) -> bool:
        """Remove the job's files (original and decrypted copy), then its row, results and search rows in one transaction.
        The one delete path (user delete and retention). The files go first: if that fails, nothing is gone and the
        delete can be retried."""
        if not self.get_job(client_id, job_id, owner):
            return False
        self.storage.delete(self._input_key(client_id, job_id))
        self.storage.delete(self._key(client_id, job_id))
        with self._tx() as db:
            deleted = db.execute("DELETE FROM jobs WHERE client_id = ? AND id = ?", (client_id, job_id)).rowcount
            if deleted:
                db.execute("DELETE FROM results WHERE job_id = ?", (job_id,))
                db.execute("DELETE FROM images WHERE job_id = ?", (job_id,))
                db.execute("DELETE FROM search_index WHERE client_id = ? AND job_id = ?", (client_id, job_id))
        if deleted:  # secure_delete zeroes the freed pages, but the WAL still holds the earlier versions of them: fold it back and truncate
            with self._db() as db:
                db.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # ponytail: a reader mid-query delays the truncate; the next write or checkpoint finishes it
        return bool(deleted)

    # ---- parties (core/parties.py holds the name rules) ----

    def add_party(self, client_id: str, name: str, owner: str | None = None) -> dict:
        """The tenant's (or owner's) party called `name` (compared case-insensitively): the existing one, or a new one."""
        # The table's UNIQUE (client_id, name_key) predates owners, so an owner's key carries the owner: two demo users
        # may each have "Acme Traders".
        key = name.casefold() if owner is None else f"{owner}\x1f{name.casefold()}"
        with self._tx() as db:
            row = db.execute("SELECT id, name FROM parties WHERE client_id = ? AND name_key = ?", (client_id, key)).fetchone()
            if row:
                return dict(row)
            party_id = uuid.uuid4().hex
            db.execute("INSERT INTO parties (id, client_id, user_id, name, name_key, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                       (party_id, client_id, owner, name, key, datetime.now(timezone.utc).isoformat()))
        return {"id": party_id, "name": name}

    def list_parties(self, client_id: str, owner: str | None = None) -> list[dict]:
        with self._db() as db:
            rows = db.execute("SELECT id, name FROM parties WHERE client_id = ? AND (? IS NULL OR user_id = ?) ORDER BY rowid",
                              (client_id, owner, owner)).fetchall()
        return [dict(r) for r in rows]

    def has_party(self, client_id: str, party_id: str, owner: str | None = None) -> bool:
        with self._db() as db:
            return db.execute("SELECT 1 FROM parties WHERE client_id = ? AND id = ? AND (? IS NULL OR user_id = ?)",
                              (client_id, party_id, owner, owner)).fetchone() is not None

    # ---- templates (core/templates.py holds the rules; `mapping` arrives already validated) ----

    @staticmethod
    def _template(row: sqlcipher3.Row) -> dict:
        return {"id": row["id"], "name": row["name"], "party_id": row["party_id"], "mapping": json.loads(row["mapping"])}

    def add_template(self, client_id: str, party_id: str | None, name: str, mapping: dict, owner: str | None = None) -> dict | None:
        """The new template, or None when this tenant (or owner) already has that name (any case) for that party."""
        template_id = uuid.uuid4().hex
        try:
            with self._db() as db:
                db.execute("INSERT INTO templates (id, client_id, user_id, party_id, name, name_key, mapping, created_at) "
                           "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                           (template_id, client_id, owner, party_id, name, name.casefold(),
                            json.dumps(mapping, ensure_ascii=False), datetime.now(timezone.utc).isoformat()))
        except sqlcipher3.IntegrityError:  # templates_unique_name_v2
            return None
        return {"id": template_id, "name": name, "party_id": party_id, "mapping": mapping}

    def list_templates(self, client_id: str, party_id: str | None, owner: str | None = None) -> list[dict]:
        """In creation order; `party_id` None means the templates saved with no party."""
        with self._db() as db:
            rows = db.execute("SELECT * FROM templates WHERE client_id = ? AND party_id IS ? AND (? IS NULL OR user_id = ?) "
                              "ORDER BY rowid", (client_id, party_id, owner, owner)).fetchall()
        return [self._template(r) for r in rows]

    def get_template(self, client_id: str, template_id: str, owner: str | None = None) -> dict | None:
        with self._db() as db:
            row = db.execute("SELECT * FROM templates WHERE client_id = ? AND id = ? AND (? IS NULL OR user_id = ?)",
                             (client_id, template_id, owner, owner)).fetchone()
        return self._template(row) if row else None

    def delete_template(self, client_id: str, template_id: str, owner: str | None = None) -> bool:
        with self._db() as db:
            return db.execute("DELETE FROM templates WHERE client_id = ? AND id = ? AND (? IS NULL OR user_id = ?)",
                              (client_id, template_id, owner, owner)).rowcount == 1

    # ---- history setting (core/history.py holds the rules) ----

    def get_history_setting(self, client_id: str, user_id: str) -> tuple[bool, str | None]:
        """(keep_history, history_off_at); a user who never chose keeps history."""
        with self._db() as db:
            row = db.execute("SELECT keep_history, history_off_at FROM user_settings WHERE client_id = ? AND user_id = ?",
                             (client_id, user_id)).fetchone()
        return (bool(row["keep_history"]), row["history_off_at"]) if row else (True, None)

    def set_history_setting(self, client_id: str, user_id: str, keep: bool, at: str) -> None:
        """Turning history off records `at`; turning it off again keeps the first time; turning it on clears it."""
        with self._db() as db:
            db.execute("INSERT INTO user_settings (client_id, user_id, keep_history, history_off_at) VALUES (?, ?, ?, ?) "
                       "ON CONFLICT (client_id, user_id) DO UPDATE SET keep_history = excluded.keep_history, "
                       "history_off_at = CASE WHEN excluded.keep_history = 1 THEN NULL "
                       "ELSE COALESCE(user_settings.history_off_at, excluded.history_off_at) END",
                       (client_id, user_id, int(keep), None if keep else at))

    def history_off_jobs(self, before: str) -> list[tuple[str, str]]:
        """Retention only (cross-tenant): finished jobs of users whose history has been off since before the ISO time,
        created before it too. Matched on (client_id, user_id), so a user id in another tenant is never touched."""
        with self._db() as db:
            rows = db.execute("SELECT j.client_id, j.id FROM jobs j JOIN user_settings s "
                              "ON s.client_id = j.client_id AND s.user_id = j.user_id "
                              "WHERE s.keep_history = 0 AND s.history_off_at < ? AND j.created_at < ? "
                              "AND j.status IN ('done', 'failed') ORDER BY j.seq", (before, before)).fetchall()
        return [(r["client_id"], r["id"]) for r in rows]

    def list_user_jobs(self, client_id: str, user_id: str) -> list[Job]:
        with self._db() as db:
            rows = db.execute(f"SELECT {JOB_COLUMNS} FROM jobs WHERE client_id = ? AND user_id = ? ORDER BY seq",
                              (client_id, user_id)).fetchall()
        return [Job.of(r) for r in rows]

    # ---- Google Drive (core/drive.py and core/drive_worker.py hold the rules; the token is stored encrypted) ----

    def put_drive_token(self, client_id: str, user_id: str, ciphertext: bytes, at: str) -> None:
        with self._db() as db:
            db.execute("INSERT INTO drive_tokens (client_id, user_id, ciphertext, needs_reconnect, connected_at) "
                       "VALUES (?, ?, ?, 0, ?) ON CONFLICT (client_id, user_id) DO UPDATE SET "
                       "ciphertext = excluded.ciphertext, needs_reconnect = 0, connected_at = excluded.connected_at",
                       (client_id, user_id, ciphertext, at))

    def get_drive_token(self, client_id: str, user_id: str) -> DriveToken | None:
        with self._db() as db:
            row = db.execute("SELECT ciphertext, needs_reconnect FROM drive_tokens WHERE client_id = ? AND user_id = ?",
                             (client_id, user_id)).fetchone()
        return DriveToken(bytes(row["ciphertext"]), bool(row["needs_reconnect"])) if row else None

    def set_drive_reconnect(self, client_id: str, user_id: str, needed: bool = True) -> None:
        with self._db() as db:
            db.execute("UPDATE drive_tokens SET needs_reconnect = ? WHERE client_id = ? AND user_id = ?",
                       (int(needed), client_id, user_id))

    def delete_drive_token(self, client_id: str, user_id: str) -> None:
        """Delete the row (zeroed in place by secure_delete), then fold the WAL back and truncate it, so the ciphertext
        is left in neither core.db nor core.db-wal. A reader holding the WAL open can delay the truncate."""
        with self._db() as db:
            db.execute("DELETE FROM drive_tokens WHERE client_id = ? AND user_id = ?", (client_id, user_id))
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def add_drive_state(self, state: str, client_id: str, user_id: str, verifier: str, expires_at: str, now: str) -> None:
        with self._db() as db:
            db.execute("DELETE FROM drive_oauth_states WHERE expires_at < ?", (now,))
            db.execute("INSERT INTO drive_oauth_states (state, client_id, user_id, verifier, expires_at) VALUES (?, ?, ?, ?, ?)",
                       (state, client_id, user_id, verifier, expires_at))

    def take_drive_state(self, state: str, client_id: str, user_id: str) -> sqlcipher3.Row | None:
        """Use up the caller's own OAuth state: (verifier, expires_at), or None (unknown, used, another user's)."""
        with self._db() as db:
            return db.execute("DELETE FROM drive_oauth_states WHERE state = ? AND client_id = ? AND user_id = ? "
                              "RETURNING verifier, expires_at", (state, client_id, user_id)).fetchone()

    def queue_drive_upload(self, client_id: str, job_id: str) -> bool:
        """Mark a done job `pending` when its owner has a working Drive connection and there is something new to save:
        nothing saved yet, a failed save, or a newer result revision than the one saved. True when queued now."""
        with self._db() as db:
            return db.execute(
                "UPDATE jobs SET drive_status = 'pending' WHERE client_id = ? AND id = ? AND status = 'done' "
                "AND (drive_status IS NULL OR drive_status = 'failed' OR (drive_status = 'done' AND "
                "     COALESCE(drive_revision, 0) < (SELECT MAX(revision) FROM results r WHERE r.job_id = jobs.id))) "
                "AND EXISTS (SELECT 1 FROM drive_tokens t WHERE t.client_id = jobs.client_id "
                "            AND t.user_id = jobs.user_id AND t.needs_reconnect = 0)", (client_id, job_id)).rowcount == 1

    def claim_drive_upload(self) -> Job | None:
        """Worker only (cross-tenant, like `claim_next_job`): the oldest `pending` job, marked `uploading`, so a job is
        never uploaded twice at once."""
        with self._tx() as db:
            row = db.execute(f"SELECT {JOB_COLUMNS} FROM jobs WHERE drive_status = 'pending' ORDER BY seq LIMIT 1").fetchone()
            if row:
                db.execute("UPDATE jobs SET drive_status = 'uploading' WHERE id = ?", (row["id"],))
        return replace(Job.of(row), drive_status="uploading") if row else None

    def finish_drive_upload(self, job_id: str, status: str, revision: int | None = None) -> None:
        """Worker only: `done` (with the revision saved) or `failed`."""
        with self._db() as db:
            db.execute("UPDATE jobs SET drive_status = ?, drive_revision = COALESCE(?, drive_revision) "
                       "WHERE id = ? AND drive_status = 'uploading'", (status, revision, job_id))

    def reset_drive_uploads(self) -> None:
        """Worker start: an upload cut off by a crash or restart goes back to `pending`."""
        with self._db() as db:
            db.execute("UPDATE jobs SET drive_status = 'pending' WHERE drive_status = 'uploading'")

    # ---- search rows (core/search.py builds the text and the query) ----

    def replace_search_rows(self, client_id: str, user_id: str, job_id: str, rows: list[tuple[int | None, str]]) -> None:
        """The job's search rows become `rows` [(row index or None for the job name, text)]. A job deleted meanwhile
        gets none: its text must not outlive it."""
        with self._tx() as db:
            if db.execute("SELECT 1 FROM jobs WHERE client_id = ? AND id = ?", (client_id, job_id)).fetchone():
                self._replace_search_rows(db, client_id, user_id, job_id, rows)

    @staticmethod
    def _replace_search_rows(db, client_id: str, user_id: str, job_id: str, rows: list[tuple[int | None, str]]) -> None:
        db.execute("DELETE FROM search_index WHERE client_id = ? AND job_id = ?", (client_id, job_id))
        db.executemany("INSERT INTO search_index (text, client_id, user_id, job_id, row) VALUES (?, ?, ?, ?, ?)",
                       [(text, client_id, user_id, job_id, row) for row, text in rows])

    def search(self, client_id: str, user_id: str, match: str, limit: int, offset: int) -> list[dict]:
        """Hits of an FTS5 `match` expression (bound, never formatted in), only this tenant's and this user's rows,
        only jobs that still exist; best first."""
        with self._db() as db:
            rows = db.execute("SELECT s.job_id, j.name AS job_name, s.row, s.text FROM search_index s "
                              "JOIN jobs j ON j.id = s.job_id AND j.client_id = s.client_id "
                              "WHERE search_index MATCH ? AND s.client_id = ? AND s.user_id = ? "
                              "ORDER BY s.rank, j.seq DESC, s.row LIMIT ? OFFSET ?",
                              (match, client_id, user_id, limit, offset)).fetchall()
        return [dict(r) for r in rows]

    def expired_jobs(self, created_before: str, client_ids: frozenset[str] | None = None) -> list[tuple[str, str]]:
        """Retention only (cross-tenant, like `claim_next_job`): (client_id, job_id) of jobs created before the ISO
        time, optionally only of these tenants. Running jobs are left to the worker."""
        if client_ids is not None and not client_ids:
            return []
        tenants = sorted(client_ids or [])
        where = f" AND client_id IN ({', '.join('?' * len(tenants))})" if tenants else ""  # placeholders only
        with self._db() as db:
            rows = db.execute(f"SELECT client_id, id FROM jobs WHERE created_at < ? AND status != 'running'{where} "
                              "ORDER BY seq", (created_before, *tenants)).fetchall()
        return [(r["client_id"], r["id"]) for r in rows]

    def add_audit(self, client_id: str, job_id: str | None, event: str, reason: str | None, at: str) -> None:
        """Who, what, when and why; never document content."""
        with self._db() as db:
            db.execute("INSERT INTO audit (client_id, job_id, event, reason, at) VALUES (?, ?, ?, ?, ?)",
                       (client_id, job_id, event, reason, at))

    def claim_next_job(self) -> Job | None:
        """Mark the next queued job running and return it. Tenants take turns: the tenant served longest ago
        (never served first) goes next, its oldest queued job first. Cross-tenant by design: the worker's query."""
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                row = db.execute("SELECT j.* FROM jobs j "
                                 "LEFT JOIN queue_turns t ON t.client_id = j.client_id "
                                 "WHERE j.status = 'queued' ORDER BY COALESCE(t.turn, 0), j.seq LIMIT 1").fetchone()
                if row:
                    db.execute("UPDATE jobs SET status = 'running' WHERE id = ?", (row["id"],))
                    db.execute("INSERT INTO queue_turns (client_id, turn) "
                               "VALUES (?, (SELECT COALESCE(MAX(turn), 0) + 1 FROM queue_turns)) "
                               "ON CONFLICT (client_id) DO UPDATE SET turn = excluded.turn", (row["client_id"],))
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        return replace(Job.of(row), status="running") if row else None

    def finish_job(self, job_id: str, status: str, error_code: str | None = None, error_message: str | None = None) -> bool:
        """Worker only (cross-tenant, like `claim_next_job`): mark a running job `done` or `failed`. The file stays.
        Only a `running` job moves: False when it was deleted, or already finished or failed by recovery."""
        if status not in ("done", "failed"):
            raise ValueError(f"cannot finish a job as {status!r}")
        with self._db() as db:
            return db.execute("UPDATE jobs SET status = ?, error_code = ?, error_message = ? WHERE id = ? AND status = 'running'",
                              (status, error_code, error_message, job_id)).rowcount > 0

    def fail_running_jobs(self, created_before: str | None = None,
                          message: str = "Reading this file was cut off by a restart of the service. Upload it again.") -> list[Job]:
        """Worker start and retention only (cross-tenant): jobs left `running` by a worker that died (restart, reboot,
        OOM kill) become `failed` with `worker_restarted`; with `created_before`, only jobs created before that ISO time.
        A job that already has a saved result (the worker died between `save_result` and `finish_job`) becomes `done`
        instead, so its result stays openable. Returns both kinds; tell them apart by `status`."""
        old = "status = 'running' AND (? IS NULL OR created_at < ?)"
        with self._tx() as db:
            rows = db.execute(f"UPDATE jobs SET status = 'done' WHERE {old} "
                              "AND EXISTS (SELECT 1 FROM results WHERE job_id = jobs.id) RETURNING *",
                              (created_before, created_before)).fetchall()
            rows += db.execute(f"UPDATE jobs SET status = 'failed', error_code = 'worker_restarted', error_message = ? "
                               f"WHERE {old} RETURNING *", (message, created_before, created_before)).fetchall()
        return sorted((Job.of(r) for r in rows), key=lambda j: j.created_at)

    def save_result(self, client_id: str, job_id: str, result: JobResult,
                    search_rows: list[tuple[int | None, str]] | None = None) -> None:
        """Insert one revision. A revision that exists is never overwritten (sqlcipher3.IntegrityError): the primary key
        is what lets exactly one of two saves on the same base win. With `search_rows` the job's search rows are
        replaced in the same transaction, so an edit is never saved without its index, nor indexed without being saved.
        Likewise with `result.images` (not None) the job's pictures are replaced; None leaves them alone.
        LookupError when the job is not this tenant's (or was deleted meanwhile): nothing is written."""
        # `pages` rides in the body only so a worker that dies before reporting usage can still report it on restart.
        body = json.dumps({"columns": result.columns, "rows": result.rows, "checks": result.checks, "details": result.details,
                           "pages": result.pages})
        with self._tx() as db:
            job = db.execute("SELECT user_id FROM jobs WHERE client_id = ? AND id = ?", (client_id, job_id)).fetchone()
            if not job:
                raise LookupError("no such job")
            db.execute("INSERT INTO results (job_id, revision, body, created_at) VALUES (?, ?, ?, ?)",
                       (job_id, result.revision, body, datetime.now(timezone.utc).isoformat()))
            if search_rows is not None:
                self._replace_search_rows(db, client_id, job["user_id"], job_id, search_rows)
            if result.images is not None:
                db.execute("DELETE FROM images WHERE job_id = ?", (job_id,))
                db.executemany("INSERT INTO images (job_id, seq, page, format, data) VALUES (?, ?, ?, ?, ?)",
                               [(job_id, seq, i["page"], i["format"], i["data"]) for seq, i in enumerate(result.images)])

    def get_images(self, client_id: str, job_id: str) -> list[dict]:
        """The document's pictures `[{page, format, data}]` in order; [] when the job is not this tenant's or has none."""
        if not self.get_job(client_id, job_id):
            return []
        with self._db() as db:
            rows = db.execute("SELECT page, format, data FROM images WHERE job_id = ? ORDER BY seq", (job_id,)).fetchall()
        return [{"page": r["page"], "format": r["format"], "data": bytes(r["data"])} for r in rows]

    def get_result(self, client_id: str, job_id: str, revision: int | None = None) -> JobResult | None:
        """The given revision, or the latest; None when the job is not this tenant's or has no such revision."""
        if not self.get_job(client_id, job_id):
            return None
        with self._db() as db:
            row = db.execute("SELECT revision, body FROM results WHERE job_id = ? AND (? IS NULL OR revision = ?) "
                             "ORDER BY revision DESC LIMIT 1", (job_id, revision, revision)).fetchone()
        if not row:
            return None
        return JobResult(**json.loads(row["body"]), revision=row["revision"], edited_by_user=row["revision"] > 1)
