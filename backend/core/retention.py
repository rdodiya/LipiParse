"""Retention (PRD 5, 10.1): delete demo tenants' jobs after DEMO_RETENTION_HOURS (24) and every job after
RETENTION_DAYS (30): the row, its results, its file (and, from B8, its search rows, through `Store.delete_job`).

Each deletion goes through the tenant-scoped `Store.delete_job(client_id, job_id)` and writes an audit row with the
job id, tenant, reason and time, never content. Running it twice deletes nothing the second time. Demo tenants are the
client ids in DEMO_CLIENT_IDS.

Run nightly from backend/:  python -m core.retention      (see core/README.md for the cron line with flock)
"""
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import Config, load_config
from .store import Store


@dataclass
class Deleted:
    client_id: str
    job_id: str
    reason: str  # demo_expired | retention_expired


@dataclass
class RetentionReport:
    ran_at: str
    deleted: list[Deleted] = field(default_factory=list)


def run_retention(now: datetime | None = None, *, store: Store | None = None, config: Config | None = None) -> RetentionReport:
    now = now or datetime.now(timezone.utc)
    config = config or load_config()
    store = store or Store(str(Path(config.data_dir) / "core.db"), str(Path(config.data_dir) / "files"))
    report = RetentionReport(now.isoformat())
    candidates = [(c, j, "demo_expired") for c, j in
                  store.expired_jobs((now - timedelta(hours=config.demo_retention_hours)).isoformat(), config.demo_client_ids)]
    candidates += [(c, j, "retention_expired") for c, j in
                   store.expired_jobs((now - timedelta(days=config.retention_days)).isoformat())]
    seen = set()
    for client_id, job_id, reason in candidates:
        if job_id in seen:  # an old demo job matches both rules
            continue
        seen.add(job_id)
        if store.delete_job(client_id, job_id):
            store.add_audit(client_id, job_id, "retention_delete", reason, now.isoformat())
            report.deleted.append(Deleted(client_id, job_id, reason))
    return report


def main() -> None:
    report = run_retention()
    counts = dict(Counter(d.reason for d in report.deleted))
    print(f"retention at {report.ran_at}: deleted {len(report.deleted)} jobs {counts}")


if __name__ == "__main__":
    main()
