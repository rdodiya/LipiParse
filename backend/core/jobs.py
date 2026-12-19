"""Job routes: upload, list, read, delete. Thin: every query goes through `Store`, always with the caller's client_id.
Running a job is the worker's part (B3)."""
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response

from .identity import AuthError, Caller, caller_from_header, client_ip
from .policy_client import Decision
from .store import Job, Store

MIME = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}


class ApiError(Exception):
    """Rendered as {code, message, retryable} with `status` (PRD 8.2)."""

    def __init__(self, status: int, code: str, message: str, retryable: bool = False):
        self.status, self.code, self.message, self.retryable = status, code, message, retryable


def caller(request: Request) -> Caller:
    """Checked on every request and only then: a job already queued or running never depends on the token."""
    try:
        return caller_from_header(request.headers.get("authorization"), request.app.state.config,
                                  request.app.state.google_transport)
    except AuthError as e:
        raise ApiError(e.status, e.code, e.message, e.retryable)


def authorize(request: Request, who: Caller, action: str) -> Decision:
    """Ask the policy module; a denial becomes an ApiError with the policy's reason as `code`."""
    ip = client_ip(request, request.app.state.config.trusted_proxies)
    decision = request.app.state.policy.authorize(who.client_id, who.user_id, action, email=who.email, ip=ip)
    if not decision.allow:
        status = {"trial_exhausted": 402, "page_limit": 422, "policy_unavailable": 503}.get(decision.reason, 403)
        raise ApiError(status, decision.reason, f"This {action} is not allowed.", retryable=status == 503)
    return decision


def store_of(request: Request) -> Store:
    return request.app.state.store


def public_job(job: Job) -> dict:
    """The shape the frontend reads (frontend/mock-core/server.mjs publicJob)."""
    out = {"id": job.id, "status": job.status, "name": job.name, "party_id": job.party_id,
           "created_at": job.created_at, "edited_by_user": False}  # revisions arrive in B9
    if job.status == "failed":
        out["error"] = {"code": job.error_code, "message": job.error_message}
    return out


def owned_job(job_id: str, who: Caller, store: Store) -> Job:
    job = store.get_job(who.client_id, job_id)
    if not job:
        raise ApiError(404, "not_found", "No such job.")
    return job


router = APIRouter()


@router.post("/jobs")
def create_job(request: Request, file: UploadFile = File(...), party_id: str | None = Form(None),
               password: str | None = Form(None), who: Caller = Depends(caller), store: Store = Depends(store_of)):
    # `password` is accepted and never stored; opening locked PDFs is B10 (in memory only).
    limits = request.app.state.config.public_config.get("limits", {})
    max_bytes = int(limits.get("maxFileMb", 10)) * 1024 * 1024
    data = file.file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ApiError(413, "file_too_large", f"The file is larger than {max_bytes // (1024 * 1024)} MB.")
    if not data:
        raise ApiError(422, "invalid", "No file in the upload.")
    decision = authorize(request, who, "scan")
    max_pages = decision.limits.get("max_pages")
    max_pages = max_pages if isinstance(max_pages, int) and not isinstance(max_pages, bool) else None
    name = (file.filename or "upload").replace("\\", "/").rsplit("/", 1)[-1][:255] or "upload"
    job = store.create_job(who.client_id, who.user_id, name, data, party_id or None, file.content_type, max_pages=max_pages)
    return public_job(job)


@router.get("/jobs")
def list_jobs(party_id: str | None = None, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    return [public_job(j) for j in store.list_jobs(who.client_id, party_id or None)]


@router.get("/jobs/{job_id}")
def get_job(job_id: str, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    return public_job(owned_job(job_id, who, store))


@router.delete("/jobs/{job_id}", status_code=204)
def delete_job(request: Request, job_id: str, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    if not store.delete_job(who.client_id, job_id):
        raise ApiError(404, "not_found", "No such job.")
    store.add_audit(who.client_id, job_id, "user_delete", None, request.app.state.clock().isoformat())
    return Response(status_code=204)


@router.get("/jobs/{job_id}/result")
def get_result(job_id: str, revision: int | None = None, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    job = owned_job(job_id, who, store)
    if job.status == "failed":
        raise ApiError(409, "job_failed", job.error_message or "The job failed.")
    if job.status != "done":
        raise ApiError(409, "not_ready", "The job has not finished.", retryable=True)
    result = store.get_result(who.client_id, job_id, revision)
    if result is None:
        raise ApiError(404, "not_found", "No such revision.")
    return result.to_dict()


@router.get("/jobs/{job_id}/file")
def get_file(job_id: str, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    job = owned_job(job_id, who, store)
    data = store.read_file(who.client_id, job_id)
    if data is None:
        raise ApiError(404, "not_found", "The file is no longer stored.")
    media = MIME.get(job.name.rsplit(".", 1)[-1].lower(), "application/octet-stream")  # never echo the client's type
    return Response(data, media_type=media,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(job.name)}"})
