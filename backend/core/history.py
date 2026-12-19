"""The per-user `keep_history` setting (PRD 10.1). On by default: jobs live RETENTION_DAYS (30). Off: the user's finished
jobs are deleted GRACE (7 days) after the later of switching off and the job's creation (so new jobs follow the same
7-day rule). Switching back on within the grace cancels every pending deletion. `run_retention` does the deleting
(file, results and search rows through `Store.delete_job`, plus an audit row); nothing here deletes.
"""
from datetime import datetime, timedelta

from .store import Store

GRACE = timedelta(days=7)


def settings_of(store: Store, client_id: str, user_id: str) -> dict:
    """`{keep_history}`, plus `delete_after` (ISO time the user's existing jobs go) while a deletion is pending."""
    keep, off_at = store.get_history_setting(client_id, user_id)
    if keep:
        return {"keep_history": True}
    return {"keep_history": False, "delete_after": (datetime.fromisoformat(off_at) + GRACE).isoformat()}


def set_keep_history(store: Store, client_id: str, user_id: str, keep: bool, now: datetime) -> dict:
    store.set_history_setting(client_id, user_id, keep, now.isoformat())
    return settings_of(store, client_id, user_id)


def expired_jobs(store: Store, now: datetime) -> list[tuple[str, str]]:
    """(client_id, job_id) of history-off jobs past their grace, for `run_retention`."""
    return store.history_off_jobs((now - GRACE).isoformat())
