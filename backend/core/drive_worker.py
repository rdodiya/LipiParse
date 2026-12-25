"""The Drive save (PRD 10.1, Task 12): runs in the worker process, never in a request, so it can never fail a job or an
export. A job is queued (`drive_status = 'pending'`, `Store.queue_drive_upload`) when it reaches done, when its owner
exports a newer revision, and by `POST /jobs/{id}/drive/retry`; only when its owner has a working connection.

`run_once` claims one pending job (`uploading`: never two uploads of one job at once), renders the latest revision as
xlsx through the export module (with the same policy limits as a download), and saves it, plus the original the first
time, to the user's `LipiParse/` folder. Up to `attempts` (3) tries with `backoff`, `2*backoff` pauses; a dead connection
(invalid_grant, 401, or a token the current DRIVE_TOKEN_KEY cannot read) is not retried and marks the connection
`needs_reconnect`. Logs carry job ids and short error codes only, never tokens or content.
"""
import logging
import time

from cryptography.fernet import InvalidToken, MultiFernet

from .drive import FOLDER, DriveClient, DriveError
from .jobs import ApiError
from .policy_client import PolicyClient
from .registry import Registry
from .routes_export import download_name, render, render_options
from .storage import StorageError
from .store import Job, Store

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MIME = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}

log = logging.getLogger("core.drive_worker")


def upload(store: Store, registry: Registry, client: DriveClient, fernet: MultiFernet, job: Job, *,
           attempts: int = 3, backoff: float = 1.0, sleep=time.sleep) -> str:
    """Save one claimed job; returns and records `done` or `failed`."""
    token = store.get_drive_token(job.client_id, job.user_id)
    if token is None or token.needs_reconnect:
        return finish(store, job, "failed", "not connected")
    try:
        refresh_token = fernet.decrypt(token.ciphertext).decode()
    except InvalidToken:
        store.set_drive_reconnect(job.client_id, job.user_id)
        return finish(store, job, "failed", "stored token unreadable (DRIVE_TOKEN_KEY changed?); user must reconnect")
    result = store.get_result(job.client_id, job.id)
    if result is None:
        return finish(store, job, "failed", "no result")
    decision = PolicyClient(registry).authorize(job.client_id, job.user_id, "export")
    if not decision.allow:
        return finish(store, job, "failed", f"export not allowed ({decision.reason})")
    try:
        images = store.get_images(job.client_id, job.id)
        files = [(download_name(job.name, "xlsx"), render(registry, result, "xlsx", render_options(decision), images), XLSX)]
    except ApiError as e:
        return finish(store, job, "failed", f"export render failed ({e.code})")
    if job.drive_revision is None:  # the original goes up once, with the first result
        try:
            original = store.read_file(job.client_id, job.id)
        except StorageError:
            return finish(store, job, "failed", "original unreadable")
        if original is None:
            return finish(store, job, "failed", "original missing")
        files.insert(0, (job.name, original, MIME.get(job.name.rsplit(".", 1)[-1].lower(), "application/octet-stream")))

    for attempt in range(1, attempts + 1):
        try:
            access_token = client.refresh(refresh_token)
            while files:  # a file saved in an earlier attempt is not saved again
                client.upload(access_token, FOLDER, *files[0])
                files.pop(0)
            store.finish_drive_upload(job.id, "done", result.revision)
            log.info("job %s saved to drive", job.id)
            return "done"
        except DriveError as e:
            if e.dead:
                store.set_drive_reconnect(job.client_id, job.user_id)
                return finish(store, job, "failed", f"connection no longer works ({e}); user must reconnect")
            log.warning("job %s: drive attempt %d of %d failed: %s", job.id, attempt, attempts, e)
        if attempt < attempts:
            sleep(backoff * 2 ** (attempt - 1))
    return finish(store, job, "failed", "gave up")


def finish(store: Store, job: Job, status: str, why: str) -> str:
    store.finish_drive_upload(job.id, status)
    log.warning("job %s: drive save failed: %s", job.id, why)
    return status


def run_once(store: Store, registry: Registry, client: DriveClient, fernet: MultiFernet, **options) -> bool:
    """Save the next pending job. False when none is pending. A crash marks that job failed; the caller carries on."""
    job = store.claim_drive_upload()
    if job is None:
        return False
    try:
        upload(store, registry, client, fernet, job, **options)
    except Exception as e:  # never stop the worker; the type only, a message could hold content
        finish(store, job, "failed", f"crashed: {type(e).__name__}")
    return True
