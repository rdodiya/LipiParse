"""The only place that touches SQLite and the tenant file folders. Every tenant query takes `client_id`.

The one deliberate exception is `claim_next_job`: the worker serves all tenants, round-robin.
"""
import json
import re
import sqlite3
import uuid
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from .results import JobResult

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
CREATE TABLE IF NOT EXISTS queue_turns (client_id TEXT PRIMARY KEY, turn INTEGER NOT NULL);
"""

SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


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

    @classmethod
    def of(cls, row: sqlite3.Row) -> "Job":
        return cls(**{k: row[k] for k in cls.__dataclass_fields__})


class Store:
    def __init__(self, db_path: str, files_dir: str):
        self.db_path, self.files_dir = db_path, Path(files_dir)
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.files_dir.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self):
        # One connection per call: safe across FastAPI's threadpool and the separate worker process.
        with closing(sqlite3.connect(self.db_path, timeout=10, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            yield db

    def _file(self, client_id: str, job_id: str) -> Path:
        if not (SAFE_ID.match(client_id) and SAFE_ID.match(job_id)):
            raise ValueError("unsafe id")
        return self.files_dir / client_id / job_id

    def create_job(self, client_id: str, user_id: str, name: str, data: bytes,
                   party_id: str | None = None, content_type: str | None = None) -> Job:
        job_id = uuid.uuid4().hex
        path = self._file(client_id, job_id)
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)  # ponytail: raw bytes in the tenant folder; B8 moves this behind the gzip storage adapter
        created = datetime.now(timezone.utc).isoformat()
        with self._db() as db:
            db.execute("INSERT INTO jobs (id, client_id, user_id, name, party_id, content_type, created_at) "
                       "VALUES (?, ?, ?, ?, ?, ?, ?)", (job_id, client_id, user_id, name, party_id, content_type, created))
        return self.get_job(client_id, job_id)

    def get_job(self, client_id: str, job_id: str) -> Job | None:
        with self._db() as db:
            row = db.execute("SELECT * FROM jobs WHERE client_id = ? AND id = ?", (client_id, job_id)).fetchone()
        return Job.of(row) if row else None

    def list_jobs(self, client_id: str, party_id: str | None = None) -> list[Job]:
        """Newest first; with party_id only that party's jobs."""
        with self._db() as db:
            rows = db.execute("SELECT * FROM jobs WHERE client_id = ? AND (? IS NULL OR party_id = ?) "
                              "ORDER BY seq DESC", (client_id, party_id, party_id)).fetchall()
        return [Job.of(r) for r in rows]

    def read_file(self, client_id: str, job_id: str) -> bytes | None:
        if not self.get_job(client_id, job_id):
            return None
        path = self._file(client_id, job_id)
        return path.read_bytes() if path.is_file() else None

    def delete_job(self, client_id: str, job_id: str) -> bool:
        with self._db() as db:
            deleted = db.execute("DELETE FROM jobs WHERE client_id = ? AND id = ?", (client_id, job_id)).rowcount
        if deleted:
            with self._db() as db:
                db.execute("DELETE FROM results WHERE job_id = ?", (job_id,))
            self._file(client_id, job_id).unlink(missing_ok=True)
        return bool(deleted)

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

    def finish_job(self, job_id: str, status: str, error_code: str | None = None, error_message: str | None = None) -> None:
        """Worker only (cross-tenant, like `claim_next_job`): mark a running job `done` or `failed`. The file stays."""
        if status not in ("done", "failed"):
            raise ValueError(f"cannot finish a job as {status!r}")
        with self._db() as db:
            db.execute("UPDATE jobs SET status = ?, error_code = ?, error_message = ? WHERE id = ?",
                       (status, error_code, error_message, job_id))

    def save_result(self, client_id: str, job_id: str, result: JobResult) -> None:
        """Insert one revision. A revision that exists is never overwritten (sqlite3.IntegrityError)."""
        if not self.get_job(client_id, job_id):
            raise LookupError("no such job")
        body = json.dumps({"columns": result.columns, "rows": result.rows, "checks": result.checks})
        with self._db() as db:
            db.execute("INSERT INTO results (job_id, revision, body, created_at) VALUES (?, ?, ?, ?)",
                       (job_id, result.revision, body, datetime.now(timezone.utc).isoformat()))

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
