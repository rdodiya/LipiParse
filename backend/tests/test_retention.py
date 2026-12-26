"""Retention (Task B7): demo tenants after 24 hours, everyone after 30 days; tenant-scoped, idempotent, audited without content."""
import os
import sqlcipher3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tests.keys import FILE_KEY
from core.config import Config
from core.results import JobResult
from core.retention import run_retention
from core.store import Store

NOW = datetime(2026, 12, 19, 2, 0, tzinfo=timezone.utc)
BACKEND = Path(__file__).resolve().parent.parent


@pytest.fixture
def store(tmp_path):
    return Store(str(tmp_path / "core.db"), str(tmp_path / "files"), file_key=FILE_KEY)


def config(**kw):  # 24 hours unless a test says otherwise, so a demo and a firm job differ in the age tests below
    return Config(demo_client_ids=frozenset({"demo"}), **{"demo_retention_hours": 24, **kw})


def test_demo_files_default_to_720_hours(store):
    assert Config().demo_retention_hours == 720
    old_demo = job_aged(store, "demo", timedelta(hours=721))
    new_demo = job_aged(store, "demo", timedelta(hours=719))
    run_retention(NOW, store=store, config=Config(demo_client_ids=frozenset({"demo"})))
    assert gone(store, "demo", old_demo) and store.get_job("demo", new_demo.id)


def job_aged(store, tenant, age: timedelta, status="done", name="SECRET-NAME.pdf"):
    job = store.create_job(tenant, "u@x", name, b"SECRET-BYTES")
    if status != "running":  # a running job has no result yet (one that does is finished `done` by recovery)
        store.save_result(tenant, job.id, JobResult([{"field": "a", "header": "SECRET-HEADER"}], [{"a": "SECRET-CELL"}], []))
    with store._db() as db:
        db.execute("UPDATE jobs SET created_at = ?, status = ? WHERE id = ?", ((NOW - age).isoformat(), status, job.id))
    return job


def gone(store, tenant, job) -> bool:
    return (store.get_job(tenant, job.id) is None and store.read_file(tenant, job.id) is None
            and not store._file(tenant, job.id).exists() and store.get_result(tenant, job.id) is None)


def audit_rows(store):
    with store._db() as db:
        return [dict(r) for r in db.execute("SELECT * FROM audit ORDER BY seq")]


def test_demo_files_deleted_after_24h(store):
    old_demo = job_aged(store, "demo", timedelta(hours=25))
    new_demo = job_aged(store, "demo", timedelta(hours=23))
    old_firm = job_aged(store, "firm", timedelta(hours=25))
    report = run_retention(NOW, store=store, config=config())
    assert gone(store, "demo", old_demo)
    assert store.get_job("demo", new_demo.id) and store.read_file("demo", new_demo.id) == b"SECRET-BYTES"
    assert store.get_job("firm", old_firm.id) and store.get_result("firm", old_firm.id)
    assert [(d.client_id, d.job_id, d.reason) for d in report.deleted] == [("demo", old_demo.id, "demo_expired")]


def test_normal_jobs_deleted_after_30_days(store):
    old = job_aged(store, "firm", timedelta(days=31))
    recent = job_aged(store, "firm", timedelta(days=29))
    report = run_retention(NOW, store=store, config=config())
    assert gone(store, "firm", old)
    assert store.get_job("firm", recent.id) and store.read_file("firm", recent.id) == b"SECRET-BYTES"
    assert [(d.client_id, d.reason) for d in report.deleted] == [("firm", "retention_expired")]


def test_retention_leaves_other_tenants_untouched(store):
    a_old = job_aged(store, "firm-a", timedelta(days=40))
    b_jobs = [job_aged(store, "firm-b", timedelta(days=d)) for d in (1, 10, 29)]
    run_retention(NOW, store=store, config=config())
    assert gone(store, "firm-a", a_old)
    for job in b_jobs:
        assert store.get_job("firm-b", job.id) and store.read_file("firm-b", job.id) == b"SECRET-BYTES"
        assert store.get_result("firm-b", job.id) is not None


def test_retention_is_idempotent_and_audited_without_content(store):
    old = job_aged(store, "demo", timedelta(days=3))
    first = run_retention(NOW, store=store, config=config())
    second = run_retention(NOW, store=store, config=config())
    assert len(first.deleted) == 1 and second.deleted == []
    rows = audit_rows(store)
    assert len(rows) == 1
    assert {k: rows[0][k] for k in ("client_id", "job_id", "event", "reason")} == {
        "client_id": "demo", "job_id": old.id, "event": "retention_delete", "reason": "demo_expired"}
    assert rows[0]["at"] == NOW.isoformat()
    assert "SECRET" not in repr(rows)


def test_running_job_is_not_deleted_under_the_worker(store):
    running = job_aged(store, "demo", timedelta(hours=23), status="running")  # under STUCK_RUNNING_HOURS
    run_retention(NOW, store=store, config=config(demo_retention_hours=1))
    assert store.get_job("demo", running.id).status == "running"


def test_job_running_past_the_ceiling_is_failed_then_deleted_by_the_normal_rules(store):
    stuck_demo = job_aged(store, "demo", timedelta(hours=25), status="running")
    stuck_firm = job_aged(store, "firm", timedelta(hours=25), status="running", name="b.pdf")
    report = run_retention(NOW, store=store, config=config())
    assert gone(store, "demo", stuck_demo)  # failed, then past the demo's 24 hours
    job = store.get_job("firm", stuck_firm.id)  # failed, but kept for the firm's 30 days
    assert (job.status, job.error_code) == ("failed", "worker_restarted")
    assert [(d.job_id, d.reason) for d in report.deleted] == [(stuck_demo.id, "demo_expired")]
    events = [(r["job_id"], r["event"]) for r in audit_rows(store)]
    assert (stuck_firm.id, "worker_restarted") in events and (stuck_demo.id, "worker_restarted") in events
    assert "SECRET" not in repr(audit_rows(store))


def test_files_are_removed_when_the_job_row_cannot_be_written(store):
    with store._db() as db:
        db.execute("ALTER TABLE jobs RENAME TO jobs_gone")  # every INSERT INTO jobs now fails
    with pytest.raises(sqlcipher3.OperationalError):
        store.create_job("firm", "u@x", "a.pdf", b"%PDF-1.4 x", decrypted=b"%PDF-1.4 open")
    assert store.storage.list("firm") == []  # retention walks rows, so orphan files would stay for ever


def test_retention_days_are_configurable(store):
    job = job_aged(store, "firm", timedelta(days=8))
    assert run_retention(NOW, store=store, config=config(retention_days=10)).deleted == []
    assert len(run_retention(NOW, store=store, config=config(retention_days=7)).deleted) == 1
    assert gone(store, "firm", job)


def test_cli_runs_against_core_env(tmp_path):
    env = tmp_path / "core.env"
    env.write_text(f"DATA_DIR={tmp_path / 'data'}\nFILE_KEY={FILE_KEY}\nDEMO_CLIENT_IDS=demo\n", encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", "core.retention"], cwd=BACKEND, capture_output=True, text=True,
                            timeout=60, env={**os.environ, "CORE_ENV": str(env)})
    assert result.returncode == 0, result.stderr
    assert "deleted 0" in result.stdout


def test_cli_without_a_key_stops_cleanly(tmp_path):
    env = tmp_path / "core.env"
    env.write_text(f"DATA_DIR={tmp_path / 'data'}\n", encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "core.retention"], cwd=BACKEND, capture_output=True, text=True, timeout=60,
                       env={**{k: v for k, v in os.environ.items() if k != "FILE_KEY"}, "CORE_ENV": str(env)})
    assert r.returncode == 1 and "FILE_KEY is not set" in r.stderr and "Traceback" not in r.stderr
    assert not (tmp_path / "data" / "core.db").exists()
