"""Job routes: upload, list, read, delete. Thin: every query goes through `Store`, always with the caller's client_id.
Running a job is the worker's part (B3)."""
import logging
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response

from .config import max_file_mb
from .identity import AuthError, Caller, caller_from_header, client_ip
from .pdf_unlock import PdfError, looks_like_pdf, open_pdf_isolated
from .policy_client import Decision
from .ratelimit import PASSWORD_WINDOW, RateLimited, password_keys
from .storage import StorageError
from .store import Job, Store
from .word import word_kind

log = logging.getLogger("core.jobs")

MIME = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
# What the OCR module reads (modules/ocr_liteparse/service.py ACCEPTED; the core may not import it): PNG, JPEG, TIFF by
# their first bytes, PDF by `%PDF` in the first 1024 bytes (looks_like_pdf), Word .docx by its zip content (word_kind).
IMAGE_MAGIC = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"II*\x00", b"MM\x00*")
SUPPORTED = "PDF, PNG, JPG/JPEG, TIFF or Word (.docx)"
WORD_REFUSED = {"macro": "Macro-enabled Word files (.docm) are not supported. Save the document as .docx and upload that.",
                "legacy": "Old Word (.doc) and password-protected Word files are not supported. Save the document as .docx without a password and upload that."}
TOO_BIG = "This Word file holds more than can be read. Split the document into smaller parts."  # the ocr module's own wording and code


class ApiError(Exception):
    """Rendered as {code, message, retryable} with `status` (PRD 8.2)."""

    def __init__(self, status: int, code: str, message: str, retryable: bool = False):
        self.status, self.code, self.message, self.retryable = status, code, message, retryable


def caller(request: Request) -> Caller:
    """Checked on every request and only then: a job already queued or running never depends on the token."""
    config = request.app.state.config
    try:
        who = caller_from_header(request.headers.get("authorization"), config, request.app.state.google_transport)
    except AuthError as e:
        raise ApiError(e.status, e.code, e.message, e.retryable)
    if config.rate_limit_user_per_min > 0 and (wait := request.app.state.limiter.hit(
            f"user:{who.client_id}:{who.user_id}", config.rate_limit_user_per_min, 60)):
        raise RateLimited(wait)
    return who


def authorize(request: Request, who: Caller, action: str, pages: int | None = None) -> Decision:
    """Ask the policy module (`pages`: the file's page count when known); a denial becomes an ApiError with the policy's
    reason as `code`."""
    ip = client_ip(request, request.app.state.config.trusted_proxies)
    decision = request.app.state.policy.authorize(who.client_id, who.user_id, action, pages, email=who.email, ip=ip)
    if not decision.allow:
        status = {"trial_exhausted": 402, "page_limit": 422, "policy_unavailable": 503}.get(decision.reason, 403)
        raise ApiError(status, decision.reason, denial_message(action, decision, pages), retryable=status == 503)
    return decision


def denial_message(action: str, decision: Decision, pages: int | None) -> str:
    """What the user reads when the policy says no: what is left, not just that it is refused."""
    limit, left = decision.limits.get("max_pages"), decision.limits.get("pages_left")
    if decision.reason == "page_limit" and pages and isinstance(limit, int):
        return f"This file has {pages} pages; the limit is {limit}."
    if decision.reason == "trial_exhausted" and action == "scan":
        if isinstance(left, int) and not isinstance(left, bool) and left >= 0:  # a page balance (policy_plans)
            if pages and pages > left:
                return f"This file has {pages} page{'s' * (pages != 1)} but you have {left} page{'s' * (left != 1)} left."
            return "You have no pages left."
        return "You have used all of your free scans, or this network has reached today's limit."
    if decision.reason == "policy_unavailable":
        return "Usage limits cannot be checked right now."
    return f"This {action} is not allowed."


def store_of(request: Request) -> Store:
    return request.app.state.store


def public_job(job: Job) -> dict:
    """The shape the frontend reads (frontend/mock-core/server.mjs publicJob)."""
    out = {"id": job.id, "status": job.status, "name": job.name, "party_id": job.party_id,
           "created_at": job.created_at, "edited_by_user": job.edited_by_user,
           "drive_status": "pending" if job.drive_status == "uploading" else job.drive_status}  # null | pending | done | failed
    if job.status == "failed":
        out["error"] = {"code": job.error_code, "message": job.error_message}
    return out


def read_pdf(data: bytes, password: str | None) -> tuple[bytes | None, int | None]:
    """(the decrypted copy when the PDF was locked, else None; the page count when readable), in memory. The password is
    used here and dropped: a locked PDF without it or with a wrong one is `422 password_required` / `password_wrong`.
    Other files (images, and PDFs this cannot read) pass through: the ocr module reports `corrupt_file` on the job, as
    PDFium can repair some files pypdf cannot."""  # ponytail: no upload-time corrupt_file; add it if the ocr step is too late
    if not looks_like_pdf(data):
        return None, None  # a password sent with an image is ignored
    try:
        readable, pages = open_pdf_isolated(data, password)  # in a child process: an untrusted PDF never grows the core
    except PdfError as e:
        if e.code == "corrupt_file":
            return None, None
        raise ApiError(422, e.code, e.message)
    return (readable if readable is not data else None), pages


def read_pdf_guarded(request: Request, who: Caller, name: str, data: bytes, password: str | None):
    """`read_pdf` with a cap on wrong passwords (a locked bank PDF's password is a guessable secret): each wrong one counts
    against this user and file name and against this address; at the cap even the right password waits until the window ends."""
    config, limiter = request.app.state.config, request.app.state.limiter
    keys = password_keys(config, who, name, client_ip(request, config.trusted_proxies)) if password else []
    for key, limit in keys:
        if wait := limiter.check(key, limit, PASSWORD_WINDOW):
            raise RateLimited(wait, f"Too many wrong passwords for this file. Try again in {max(1, round(wait / 60))} minutes.")
    try:
        return read_pdf(data, password)
    except ApiError as e:
        if e.code == "password_wrong":
            for key, _ in keys:
                limiter.add(key, PASSWORD_WINDOW)
        raise


def owned_job(job_id: str, who: Caller, store: Store) -> Job:
    job = store.get_job(who.client_id, job_id, who.owner)
    if not job:
        raise ApiError(404, "not_found", "No such job.")
    return job


router = APIRouter()


@router.post("/jobs")
def create_job(request: Request, file: UploadFile = File(...), party_id: str | None = Form(None),
               password: str | None = Form(None), template_id: str | None = Form(None),
               who: Caller = Depends(caller), store: Store = Depends(store_of)):
    max_bytes = max_file_mb(request.app.state.config) * 1024 * 1024
    data = file.file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ApiError(413, "file_too_large", f"The file is larger than {max_bytes // (1024 * 1024)} MB.")
    if not data:
        raise ApiError(422, "invalid", "No file in the upload.")
    # Everything that can refuse the upload for the user's own mistake (type, party, locked PDF) runs before `authorize`:
    # the demo policy counts a scan when it allows one, so a wrong file, password or party must not use one up.
    word = word_kind(data)  # a Word file has no pages to count here: the ocr module estimates them and the worker enforces the limit
    if word == "too_big":
        raise ApiError(422, "too_much_text", TOO_BIG)
    if word in WORD_REFUSED:
        raise ApiError(415, "unsupported_type", WORD_REFUSED[word])
    if not (word or data.startswith(IMAGE_MAGIC) or looks_like_pdf(data)):
        raise ApiError(415, "unsupported_type", f"This file type is not supported. Upload a {SUPPORTED} file.")
    if party_id and not store.has_party(who.client_id, party_id, who.owner):
        raise ApiError(404, "not_found", "No such party.")
    if template_id:  # this tenant's, and for this job's party when it has one
        template = store.get_template(who.client_id, template_id, who.owner)
        if not template:
            raise ApiError(404, "not_found", "No such template.")
        if template["party_id"] and template["party_id"] != (party_id or None):
            raise ApiError(422, "template_party_mismatch", "That template belongs to another party.")
    # Before the PDF is parsed and before `authorize`: a refused upload costs no scan and no hold. Failed jobs keep their file
    # (History download), so they count. ponytail: read then insert, so two parallel uploads can pass the cap together by one
    # file each (MAX_CONCURRENT_UPLOADS bounds that); a count inside create_job's transaction if the cap must be exact.
    config = request.app.state.config
    stored_jobs, stored_bytes = store.stored_usage(who.client_id, who.user_id)
    if stored_jobs >= config.max_stored_jobs or stored_bytes + len(data) > config.max_stored_mb * 1024 * 1024:
        raise ApiError(429, "storage_limit", f"You have reached the limit of stored files ({config.max_stored_jobs} files or "
                                             f"{config.max_stored_mb} MB). Delete some from History and try again.")
    name = (file.filename or "upload").replace("\\", "/").rsplit("/", 1)[-1][:255] or "upload"
    decrypted, pages = read_pdf_guarded(request, who, name, data, password)
    decision = authorize(request, who, "scan", pages)
    max_pages = decision.limits.get("max_pages")
    max_pages = max_pages if isinstance(max_pages, int) and not isinstance(max_pages, bool) else None
    job = store.create_job(who.client_id, who.user_id, name, data, party_id or None, file.content_type, max_pages=max_pages,
                           decrypted=decrypted, template_id=template_id or None)
    return public_job(job)


@router.get("/jobs")
def list_jobs(party_id: str | None = None, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    return [public_job(j) for j in store.list_jobs(who.client_id, party_id or None, who.owner)]


@router.get("/jobs/{job_id}")
def get_job(job_id: str, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    return public_job(owned_job(job_id, who, store))


@router.delete("/jobs/{job_id}", status_code=204)
def delete_job(request: Request, job_id: str, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    if not store.delete_job(who.client_id, job_id, who.owner):
        raise ApiError(404, "not_found", "No such job.")
    store.add_audit(who.client_id, job_id, "user_delete", None, request.app.state.clock().isoformat())
    return Response(status_code=204)


@router.get("/jobs/{job_id}/file")
def get_file(job_id: str, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    job = owned_job(job_id, who, store)
    try:
        data = store.read_file(who.client_id, job_id)
    except StorageError:  # never quote the key or the bytes; the job id is enough to find it
        log.error("job %s: stored file cannot be decrypted", job_id)
        raise ApiError(500, "file_unreadable", "This file cannot be read. Contact support.")
    if data is None:
        raise ApiError(404, "not_found", "The file is no longer stored.")
    media = MIME.get(job.name.rsplit(".", 1)[-1].lower(), "application/octet-stream")  # never echo the client's type
    return Response(data, media_type=media,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(job.name)}"})
