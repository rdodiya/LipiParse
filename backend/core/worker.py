"""The worker: one process, one job at a time, tenants served round-robin (`Store.claim_next_job`).

Run from backend/:  python -m core.worker       (same `core.env` / environment as the core)
A failed job never stops the worker; the uploaded file is never deleted by a failure.
"""
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

from . import drive_worker
from .config import file_key_problem, load_config
from .drive import HttpDriveClient, keys as drive_keys
from .pipeline import PipelineError, Step, run_pipeline
from .policy_client import PolicyClient
from .registry import Registry, load_registry
from .search import reindex
from .store import Job, Store

log = logging.getLogger("core.worker")
MODULE_DOWN_PAUSES = (5, 10, 15, 30, 30, 30)  # seconds between tries while a module is not reachable: 120 in all
SENDS_THAT_MAY_KILL = 2  # a file whose connection was lost after it was sent is sent once more (a restart), never a third time


def build_steps(registry: Registry, names: list[str]) -> list[Step]:
    """Resolve the pipeline's module names against a fresh registry check; a missing or broken module fails early."""
    registry.check()
    steps = []
    for name in names:
        try:
            url = registry.url(name)
        except LookupError as e:
            raise PipelineError("module_refused", f"The {name} module is not accepted by this core: {e}")
        status = registry.statuses.get(name)
        if url is None or status is None:
            raise PipelineError("pipeline_misconfigured", f"The {name} module is not configured.")
        if status.status == "down":
            raise PipelineError("module_unavailable", f"The {name} module is not reachable. Try again later.")
        steps.append(Step(name, status.kind or "", url))
    return steps


def process(store: Store, registry: Registry, job: Job, **options) -> None:
    # ponytail: uploads carry no document type yet, so every job uses the first pipeline in modules.yaml.
    doc_type, names = next(iter(registry.pipelines.items()), (None, None))
    try:
        if not names:
            raise PipelineError("pipeline_misconfigured", "No pipeline is configured.")
        data = store.read_input(job.client_id, job.id)  # a locked PDF's decrypted copy, never the encrypted original
        if data is None:
            raise PipelineError("file_missing", "The uploaded file is no longer stored.")
        template = store.get_template(job.client_id, job.template_id) if job.template_id else None  # None: deleted since upload
        # ponytail: a module that is down is waited for in this loop, at most sum(MODULE_DOWN_PAUSES) = 120 s per job, and the
        # whole queue waits with it (one worker). Only "not reachable" is retried, never timeouts or errors about the
        # document. Past the ceiling the job fails as before. A file whose connection was lost after it was sent is sent twice
        # at most (it may be what kills the module). A real queue (requeue with a retry-after) if restarts get longer.
        sleep = options.get("sleep", time.sleep)
        lost = 0  # connections lost after the file was sent: past SENDS_THAT_MAY_KILL it is the file, not a restart
        for pause in (*MODULE_DOWN_PAUSES, None):
            try:
                result = run_pipeline(job, build_steps(registry, names), data, document_type=doc_type, template=template, **options)
                break
            except PipelineError as e:
                if e.code != "module_unavailable" or pause is None:
                    raise
                lost += e.sent
                if lost >= SENDS_THAT_MAY_KILL:
                    raise PipelineError("module_crashed", "This file stopped the service that reads it, twice, so it was not tried again. "
                                                          "Try a smaller or simpler copy of the document.")
            sleep(pause)
            if store.get_job(job.client_id, job.id) is None:  # deleted while waiting: nothing to run, no pages used
                log.info("job %s was deleted while it waited for a module", job.id)
                release_policy_hold(registry, job)
                return
        try:
            store.save_result(job.client_id, job.id, result)
        except LookupError:  # deleted while it ran: nothing was written, no pages were used
            log.info("job %s was deleted while it ran", job.id)
            release_policy_hold(registry, job)
            return
        try:
            reindex(store, job.client_id, job.id)
        except Exception as e:  # a search-index failure must not lose a saved result; the job is just not searchable
            log.error("job %s not indexed: %s", job.id, type(e).__name__)
        if not store.finish_job(job.id, "done") and store.get_job(job.client_id, job.id) is None:  # deleted meanwhile: no pages used
            log.info("job %s was deleted before it finished", job.id)
            release_policy_hold(registry, job)
            return
        # After done, never before: a usage call that fails is logged and the job stays done.
        if not PolicyClient(registry).usage(job.client_id, job.user_id, "scan", result.pages or 0, job.id):
            log.warning("job %s: policy usage not recorded", job.id)
        try:  # the Drive save runs later (core/drive_worker.py); queueing it can never fail the job
            store.queue_drive_upload(job.client_id, job.id)
        except Exception as e:
            log.warning("job %s: drive upload not queued: %s", job.id, type(e).__name__)
    except PipelineError as e:
        store.finish_job(job.id, "failed", e.code, e.message)
        release_policy_hold(registry, job)
    except Exception as e:  # a bug must not stop the queue; log the type only, the message could hold content
        log.error("job %s crashed: %s", job.id, type(e).__name__)
        store.finish_job(job.id, "failed", "internal_error", "Something went wrong while reading this file.")
        release_policy_hold(registry, job)
    log.info("job %s finished", job.id)


def release_policy_hold(registry: Registry, job: Job) -> None:
    """A failed job used no pages: report 0 so a policy that reserved pages at `authorize` (policy_plans) gives them back.
    Never raises; a policy that does not hear of it expires its own reservation."""
    if not PolicyClient(registry).usage(job.client_id, job.user_id, "scan", 0, job.id):
        log.warning("job %s: policy usage not recorded", job.id)


def recover_running_jobs(store: Store, registry: Registry, clock=lambda: datetime.now(timezone.utc)) -> list[Job]:
    """Worker start, before polling (one worker per deployment, so nothing else is running): jobs left `running` by a
    crash, restart or OOM kill are failed, not requeued (a file that kills the worker would crash-loop it into systemd's
    StartLimitBurst and stop the whole queue). Each one's policy hold is released and audited, never with content.
    A job that already had its result saved is finished `done` instead, and its pages are reported, not released."""
    jobs = store.fail_running_jobs()
    for job in jobs:
        if job.status == "done":
            result = store.get_result(job.client_id, job.id, 1)
            PolicyClient(registry).usage(job.client_id, job.user_id, "scan", (result and result.pages) or 0, job.id)
        else:
            release_policy_hold(registry, job)
        store.add_audit(job.client_id, job.id, "worker_restarted", "result_saved" if job.status == "done" else None, clock().isoformat())
    return jobs


def run_once(store: Store, registry: Registry, **options) -> bool:
    """Take the next queued job and run it to done or failed. False when the queue is empty.
    `options` go to run_pipeline (attempts, backoff, sleep, timeout, max_bytes)."""
    job = store.claim_next_job()
    if job is None:
        return False
    process(store, registry, job, **options)
    return True


def main(poll_seconds: float = 2.0) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    config = load_config()
    if problem := file_key_problem(config):
        raise ValueError(problem)
    store = Store(str(Path(config.data_dir) / "core.db"), str(Path(config.data_dir) / "files"), file_key=config.file_key)
    registry = load_registry(config.modules_file)
    if recovered := recover_running_jobs(store, registry):
        log.warning("worker start: %d job(s) left running were failed", len(recovered))
    drive_step = None
    if config.drive_enabled:  # Drive saves run between jobs, in this one process
        store.reset_drive_uploads()
        client = HttpDriveClient(config.drive_client_id, config.drive_client_secret, config.drive_redirect_uri)
        fernet = drive_keys(config)
        drive_step = lambda: drive_worker.run_once(store, registry, client, fernet)  # noqa: E731
    log.info("worker started")
    try:
        while True:
            if not run_once(store, registry, max_bytes=config.max_module_response_mb * 1024 * 1024) and not (drive_step and drive_step()):
                time.sleep(poll_seconds)
    except KeyboardInterrupt:
        log.info("worker stopped")


if __name__ == "__main__":
    main()
