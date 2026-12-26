"""Retention (PRD 5, 10.1): delete demo tenants' jobs after DEMO_RETENTION_HOURS (720), every job after
RETENTION_DAYS (30), and the finished jobs of users with history off after the 7-day grace (`core/history.py`): the
row, its results, its file and its search rows, all through `Store.delete_job`.

Each deletion goes through the tenant-scoped `Store.delete_job(client_id, job_id)` and writes an audit row with the
job id, tenant, reason and time, never content. Running it twice deletes nothing the second time. Demo tenants are the
client ids in DEMO_CLIENT_IDS. A job still `running` STUCK_RUNNING_HOURS after upload is first failed (`worker_restarted`,
audited), so the rules above apply to it instead of skipping it for ever.

Retention reads `FILE_KEY` from the same `core.env` and opens the encrypted `core.db` with it. With no key, or a key that
does not open the database, the CLI stops with one line and exit code 1, and changes nothing.

Run nightly from backend/:  python -m core.retention      (see core/README.md for the cron line with flock)
"""
import logging
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import history
from .config import Config, file_key_problem, load_config
from .store import Store

log = logging.getLogger("core.retention")
# A job `running` for longer than this (from upload) is taken as stuck. Generous: OCR of the largest allowed file takes
# minutes, so only a job no worker is on gets near it. Its policy hold is not released here; holds expire on their own.
STUCK_RUNNING_HOURS = 24


@dataclass
class Deleted:
    client_id: str
    job_id: str
    reason: str  # demo_expired | retention_expired | history_off


@dataclass
class RetentionReport:
    ran_at: str
    deleted: list[Deleted] = field(default_factory=list)


def run_retention(now: datetime | None = None, *, store: Store | None = None, config: Config | None = None) -> RetentionReport:
    now = now or datetime.now(timezone.utc)
    config = config or load_config()
    store = store or Store(str(Path(config.data_dir) / "core.db"), str(Path(config.data_dir) / "files"),
                           file_key=config.file_key)
    report = RetentionReport(now.isoformat())
    # A job still `running` past the ceiling has no live worker on it (the worker's own start sweep missed it, e.g. the
    # worker never restarted): fail it, so it ends for the user and the rules below can delete it.
    for job in store.fail_running_jobs((now - timedelta(hours=STUCK_RUNNING_HOURS)).isoformat()):
        # (a job with a saved result comes back `done`, not failed; no policy here, so its usage is not reported)
        store.add_audit(job.client_id, job.id, "worker_restarted", "stuck_running", now.isoformat())
    candidates = [(c, j, "demo_expired") for c, j in
                  store.expired_jobs((now - timedelta(hours=config.demo_retention_hours)).isoformat(), config.demo_client_ids)]
    candidates += [(c, j, "retention_expired") for c, j in
                   store.expired_jobs((now - timedelta(days=config.retention_days)).isoformat())]
    candidates += [(c, j, "history_off") for c, j in history.expired_jobs(store, now)]
    seen = set()
    for client_id, job_id, reason in candidates:
        if job_id in seen:  # an old demo job matches both rules
            continue
        seen.add(job_id)
        try:
            deleted = store.delete_job(client_id, job_id)
        except Exception as e:  # one stuck file must not stop the run; nothing is half-deleted, the next run retries
            log.error("retention: job %s not deleted: %s", job_id, type(e).__name__)
            continue
        if deleted:
            store.add_audit(client_id, job_id, "retention_delete", reason, now.isoformat())
            report.deleted.append(Deleted(client_id, job_id, reason))
    return report


def main() -> None:
    try:
        config = load_config()
    except ValueError as e:
        sys.exit(str(e))
    if problem := file_key_problem(config):
        sys.exit(problem)
    try:
        report = run_retention(config=config)
    except ValueError as e:  # DatabaseKeyError: a key that does not open core.db; nothing was changed
        sys.exit(str(e))
    counts = dict(Counter(d.reason for d in report.deleted))
    print(f"retention at {report.ran_at}: deleted {len(report.deleted)} jobs {counts}")


if __name__ == "__main__":
    main()
