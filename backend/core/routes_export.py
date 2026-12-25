"""GET /jobs/{id}/export?format=xlsx|csv|md: the latest revision, rendered on demand by the `export` module over HTTP.

Order of checks: tenant (404), format (422), job state (409), policy (`export` action; its limits `max_rows` and
`watermark` become render options), then the module (down, slow or refused: 503 module_unavailable, retryable).
"""
import base64
import logging
import re
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response

from .jobs import ApiError, Caller, authorize, caller, owned_job, store_of
from .policy_client import Decision
from .registry import Registry
from .results import JobResult
from .store import Store

FORMATS = {"xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "csv": "text/csv", "md": "text/markdown"}
OPTIONS = ("max_rows", "watermark")  # the policy limits that are render options
UNSAFE = re.compile(r'[\x00-\x1f\x7f/\\:*?"<>|;]')  # control characters and what file systems or headers dislike

router = APIRouter()
log = logging.getLogger("core.export")


def download_name(job_name: str, fmt: str) -> str:
    """The job's name with its extension swapped: 'Statement 2026.pdf' -> 'Statement 2026.xlsx'."""
    stem = UNSAFE.sub("", job_name.rsplit(".", 1)[0] if "." in job_name else job_name).strip(" .")
    return f"{stem[:100] or 'export'}.{fmt}"


@router.get("/jobs/{job_id}/export")
def export_job(request: Request, job_id: str, format: str = "", who: Caller = Depends(caller), store: Store = Depends(store_of)):
    job = owned_job(job_id, who, store)
    if format not in FORMATS:
        raise ApiError(422, "invalid_request", f"format must be one of: {', '.join(FORMATS)}.")
    if job.status == "failed":
        raise ApiError(409, "job_failed", job.error_message or "The job failed.")
    if job.status != "done":
        raise ApiError(409, "not_ready", "The job has not finished.", retryable=True)
    result = store.get_result(who.client_id, job_id)  # the latest revision
    if result is None:
        raise ApiError(404, "not_found", "The job has no result.")

    decision = authorize(request, who, "export")
    images = store.get_images(who.client_id, job_id) if format == "xlsx" else []  # owner checked above
    content = render(request.app.state.registry, result, format, render_options(decision), images)
    # The export has succeeded; saving to Drive is queued after it (core/drive_worker.py) and can never undo it.
    if request.app.state.config.drive_enabled and job.user_id == who.user_id:
        try:
            store.queue_drive_upload(who.client_id, job_id)
        except Exception as e:
            log.warning("job %s: drive upload not queued: %s", job_id, type(e).__name__)
    return Response(content, media_type=FORMATS[format],
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(download_name(job.name, format))}"})


def render_options(decision: Decision) -> dict:
    return {k: decision.limits[k] for k in OPTIONS if decision.limits.get(k) is not None}


def render(registry: Registry, result: JobResult, fmt: str, options: dict, images: list[dict] = ()) -> bytes:
    """The file from the export module, or ApiError (503 module_unavailable, the module's own refusal, 502).
    Only xlsx carries the document's details and pictures (`images`: `Store.get_images`); csv and md stay table only."""
    unavailable = ApiError(503, "module_unavailable", "The export service is not available. Try again shortly.", retryable=True)
    try:
        url = registry.url("export")
    except LookupError:  # refused (unsupported contract version)
        raise unavailable
    if url is None:
        raise unavailable
    body = {"columns": result.columns, "rows": result.rows, "format": fmt, "options": options}
    if fmt == "xlsx":  # the pictures go as base64: at most 20 and 5 MB raw (~6.7 MB sent); the module sets no body limit
        body |= {"details": result.details, "images": [{"data": base64.b64encode(i["data"]).decode()} for i in images]}
    try:
        r = httpx.post(f"{url}/render", timeout=60, json=body)
    except httpx.HTTPError:
        raise unavailable
    if r.status_code >= 500:
        raise unavailable
    if r.status_code != 200:  # the module refused this request (too many rows, ...): pass its reason on
        try:
            body = r.json()
            raise ApiError(r.status_code, str(body["code"]), str(body["message"]), bool(body.get("retryable")))
        except (ValueError, KeyError, TypeError):
            raise ApiError(502, "module_error", "The export service sent an unreadable answer.")
    return r.content
