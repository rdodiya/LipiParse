"""The result of a job: `GET /jobs/{id}/result[?revision=n]` and `PATCH /jobs/{id}/result {base_revision, rows, details?}`.

A PATCH adds revision N+1 on top of the latest (`base_revision` must be the latest, else 409 `stale_revision`); earlier
revisions are never touched. Order of checks: tenant (404), job state (409), body (422), stale base (409), the document
module's `/validate` over HTTP (503 `module_unavailable` when it cannot be reached: nothing is saved), then one
transaction saves the revision and replaces the search rows. Two saves on the same base: the primary key lets one win.
"""
import time

import sqlcipher3
from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool

from . import results
from .jobs import ApiError, Caller, caller, owned_job, store_of
from .pipeline import PipelineError, Step, call
from .registry import Registry, check_module
from .results import JobResult
from .search import index_rows
from .store import Store

router = APIRouter()

STALE = "Someone else saved a newer revision. Reload to see it."


@router.get("/jobs/{job_id}/result")
def get_result(job_id: str, revision: int | None = None, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    ready(job_id, who, store)
    result = store.get_result(who.client_id, job_id, revision)
    if result is None:
        raise ApiError(404, "not_found", "No such revision.")
    return result.to_dict()


def ready(job_id: str, who: Caller, store: Store):
    """The tenant's job, once it is done: 404 for another tenant's, 409 `job_failed` / `not_ready` otherwise."""
    job = owned_job(job_id, who, store)
    if job.status == "failed":
        raise ApiError(409, "job_failed", job.error_message or "The job failed.")
    if job.status != "done":
        raise ApiError(409, "not_ready", "The job has not finished.", retryable=True)
    return job


def document_step(registry: Registry) -> tuple[Step, str]:
    """The document module of the first pipeline (as the worker does: uploads carry no document type yet) and its
    document type; ApiError 503 when there is none or it is down or refused. Checked live: a module that was down at
    startup is used as soon as it is back."""
    doc_type, names = next(iter(registry.pipelines.items()), (None, []))
    for name in names:
        cached = registry.statuses.get(name)
        if cached and cached.kind not in (None, "document"):
            continue
        status = check_module(name, registry.modules[name], 2.0) if name in registry.modules else None
        if status and status.status == "ok" and status.kind == "document":
            return Step(name, "document", status.url), doc_type
    raise ApiError(503, "module_unavailable", "The data checker is not available. Try again shortly; nothing was saved.", retryable=True)


def recheck(registry: Registry, result: JobResult) -> list[dict]:
    """The document module's checks over the edited rows."""
    step, doc_type = document_step(registry)
    try:
        answer = call(step, "/validate", attempts=3, backoff=0.5, sleep=time.sleep, timeout=30,
                      json={"columns": result.columns, "rows": result.rows, "document_type": doc_type})
    except PipelineError as e:
        if e.code in ("module_unavailable", "module_timeout"):
            raise ApiError(503, "module_unavailable", "The data checker is not available. Try again shortly; nothing was saved.", retryable=True)
        raise ApiError(502, "module_error", "The data checker could not check these rows; nothing was saved.")
    checks = answer.get("checks")
    if not isinstance(checks, list) or not all(isinstance(c, dict) for c in checks):
        raise ApiError(502, "module_error", "The data checker sent an unreadable answer; nothing was saved.")
    return checks


def save_edit(request: Request, job_id: str, who: Caller, store: Store, raw: bytes | None) -> dict:
    job = ready(job_id, who, store)
    latest = store.get_result(who.client_id, job_id)
    if latest is None:
        raise ApiError(404, "not_found", "The job has no result.")
    try:
        base, rows, details = results.parse_edit(raw, latest.columns)
    except ValueError as e:
        raise ApiError(422, "invalid_request", str(e))
    if base != latest.revision:
        raise ApiError(409, "stale_revision", STALE)
    new = JobResult(latest.columns, rows, [], revision=latest.revision + 1, edited_by_user=True,
                    details=latest.details if details is None else details)  # no details in the body: keep them; images stay as stored
    new.checks = recheck(request.app.state.registry, new)
    try:
        store.save_result(who.client_id, job_id, new, search_rows=index_rows(job.name, new))
    except sqlcipher3.IntegrityError:  # another save took this revision number between our check and our insert
        raise ApiError(409, "stale_revision", STALE)
    except LookupError:  # the job was deleted meanwhile
        raise ApiError(404, "not_found", "No such job.")
    return new.to_dict()


async def read_body(request: Request) -> bytes | None:
    """The body, or None when it is over the ceiling (read no further than that)."""
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > results.MAX_BODY:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


@router.patch("/jobs/{job_id}/result")
async def patch_result(request: Request, job_id: str, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    raw = await read_body(request)
    return await run_in_threadpool(save_edit, request, job_id, who, store, raw)  # SQLite and the module call block
