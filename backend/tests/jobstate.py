"""Fixture helper: finish_job only moves a `running` job, so tests that fabricate a finished job mark it running first."""


def finish(store, job_id, status, error_code=None, error_message=None):
    with store._db() as db:
        db.execute("UPDATE jobs SET status = 'running' WHERE id = ?", (job_id,))
    return store.finish_job(job_id, status, error_code, error_message)
