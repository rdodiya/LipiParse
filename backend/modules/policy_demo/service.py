"""The free demo's rules (PRD 5), no HTTP: 10 lifetime scans per user, 5 pages per scan, 10 scans per IP per UTC day.

State is this module's own SQLite file. A scan is counted when `authorize` allows it (check and insert in one
write transaction), not when the job finishes: otherwise a burst of uploads would all pass before any job is done.
So a job that fails still uses a demo scan. `usage` records the pages a finished job used.
Parameterised SQL only.
"""
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

import yaml

from .schemas import Manifest

MANIFEST_PATH = Path(__file__).with_name("manifest.yaml")
LIFETIME_SCANS = 10
MAX_PAGES = 5
SCANS_PER_IP_PER_DAY = 10
# PRD 5: "the Excel download is watermarked or limited to the first rows". January 2027 alpha: 100 rows.
# DEMO_EXPORT_MAX_ROWS overrides it per deployment (app.py).
EXPORT_MAX_ROWS = 100

SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    ip TEXT,
    day TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS scans_by_user ON scans (client_id, user_id);
CREATE INDEX IF NOT EXISTS scans_by_ip ON scans (ip, day);
CREATE TABLE IF NOT EXISTS usage (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    action TEXT NOT NULL,
    pages INTEGER NOT NULL,
    job_id TEXT,
    at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS refunded_jobs (
    job_id TEXT PRIMARY KEY
);
"""


def load_manifest(path: Path = MANIFEST_PATH) -> Manifest:
    return Manifest(**yaml.safe_load(path.read_text(encoding="utf-8")))


class DemoPolicy:
    def __init__(self, db_path: str, export_max_rows: int = EXPORT_MAX_ROWS):
        self.db_path, self.export_max_rows = db_path, export_max_rows
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self):
        with closing(sqlite3.connect(self.db_path, timeout=10, isolation_level=None)) as db:
            yield db

    def authorize(self, caller: dict, action: str, pages: int | None, now: datetime) -> dict:
        """`caller` has client_id, user_id and optionally ip. Without an ip only the per-user limit applies."""
        limits = {"max_pages": MAX_PAGES}
        if action == "export":  # the core passes these to the export module as render options
            n = self.export_max_rows
            return {"allow": True, "reason": None, "limits": {
                "max_rows": n, "watermark": f"LipiParse free demo: first {n} rows only. The paid plan exports every row."}}
        if action != "scan":
            return {"allow": True, "reason": None, "limits": {}}
        if pages is not None and pages > MAX_PAGES:
            return {"allow": False, "reason": "page_limit", "limits": limits}
        client, user, ip, day = caller["client_id"], caller["user_id"], caller.get("ip"), now.date().isoformat()
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")  # one writer at a time: two parallel uploads cannot both take the last scan
            try:
                db.execute("UPDATE scans SET ip = NULL WHERE ip IS NOT NULL AND day < ?", (day,))
                used = db.execute("SELECT COUNT(*) FROM scans WHERE client_id = ? AND user_id = ?", (client, user)).fetchone()[0]
                from_ip = db.execute("SELECT COUNT(*) FROM scans WHERE ip = ? AND day = ?", (ip, day)).fetchone()[0] if ip else 0
                if used >= LIFETIME_SCANS or from_ip >= SCANS_PER_IP_PER_DAY:
                    db.execute("ROLLBACK")
                    return {"allow": False, "reason": "trial_exhausted", "limits": limits}
                db.execute("INSERT INTO scans (client_id, user_id, ip, day, at) VALUES (?, ?, ?, ?, ?)",
                           (client, user, ip, day, now.isoformat()))
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        return {"allow": True, "reason": None, "limits": limits}

    def usage(self, caller: dict, action: str, pages: int, job_id: str | None, now: datetime) -> None:
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute("INSERT INTO usage (client_id, user_id, action, pages, job_id, at) VALUES (?, ?, ?, ?, ?, ?)",
                           (caller["client_id"], caller["user_id"], action, pages, job_id, now.isoformat()))
                if action == "scan" and pages == 0 and job_id:
                    cur = db.execute("INSERT OR IGNORE INTO refunded_jobs (job_id) VALUES (?)", (job_id,))
                    if cur.rowcount == 1:
                        db.execute("DELETE FROM scans WHERE seq = (SELECT MAX(seq) FROM scans WHERE client_id = ? AND user_id = ?)",
                                   (caller["client_id"], caller["user_id"]))
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise

    def balance(self, caller: dict) -> dict:
        """What this user has used and has left of the lifetime scans, for GET /balance. The per-IP daily limit is not shown:
        it depends on the network, not on the user."""
        with self._db() as db:
            used = db.execute("SELECT COUNT(*) FROM scans WHERE client_id = ? AND user_id = ?",
                              (caller["client_id"], caller["user_id"])).fetchone()[0]
        return {"scans_used": used, "scans_left": max(LIFETIME_SCANS - used, 0), "pages_used": self.pages_used(caller),
                "max_pages_per_scan": MAX_PAGES}

    def pages_used(self, caller: dict) -> int:
        with self._db() as db:
            return db.execute("SELECT COALESCE(SUM(pages), 0) FROM usage WHERE client_id = ? AND user_id = ?",
                              (caller["client_id"], caller["user_id"])).fetchone()[0]
