"""Job routes: upload, list, read, delete. Thin: every query goes through `Store`, always with the caller's client_id.
Running a job is the worker's part (B3)."""
from dataclasses import dataclass
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response

from .store import Job, Store

MIME = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}


class ApiError(Exception):
    """Rendered as {code, message, retryable} with `status` (PRD 8.2)."""

    def __init__(self, status: int, code: str, message: str, retryable: bool = False):
        self.status, self.code, self.message, self.retryable = status, code, message, retryable


@dataclass
class Caller:
    client_id: str
    user_id: str


def caller(request: Request) -> Caller:
    # ponytail: fixed dev token map; B7 replaces it with Google sign-in and access keys.
    scheme, _, token = (request.headers.get("authorization") or "").partition(" ")
    found = request.app.state.config.tokens.get(token) if scheme.lower() == "bearer" else None
    if not found:
        raise ApiError(401, "unauthorized", "Sign in to continue.")
    return Caller(*found)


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
    decision = request.app.state.policy.authorize(who.client_id, who.user_id, "scan")
    if not decision.allow:
        status = {"trial_exhausted": 402, "policy_unavailable": 503}.get(decision.reason, 403)
        raise ApiError(status, decision.reason, "This upload is not allowed.", retryable=status == 503)
    name = (file.filename or "upload").replace("\\", "/").rsplit("/", 1)[-1][:255] or "upload"
    job = store.create_job(who.client_id, who.user_id, name, data, party_id or None, file.content_type)
    return public_job(job)


@router.get("/jobs")
def list_jobs(party_id: str | None = None, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    return [public_job(j) for j in store.list_jobs(who.client_id, party_id or None)]


@router.get("/jobs/{job_id}")
def get_job(job_id: str, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    return public_job(owned_job(job_id, who, store))


@router.delete("/jobs/{job_id}", status_code=204)
def delete_job(job_id: str, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    if not store.delete_job(who.client_id, job_id):
        raise ApiError(404, "not_found", "No such job.")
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
