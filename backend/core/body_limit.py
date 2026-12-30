"""Request body ceilings, applied by counting the bytes that arrive, before FastAPI parses a body (it parses a declared
body before it solves the sign-in dependency, so an anonymous request could otherwise make the core decode any size).

Two ceilings: the upload (POST /jobs: `limits.maxFileMb` plus the multipart envelope) and every other route
(`MAX_REQUEST_BODY_KB`). A result edit (PATCH /jobs/{id}/result) is left to its own route, which streams the body up to
`results.MAX_BODY` (10 MB) only after sign-in and answers 422. A declared Content-Length is not trusted: the
streamed bytes are counted too, so a chunked or lying request stops at the ceiling as well.

An upload is also signed in here, before its multipart body is read (FastAPI reads a form before it solves `caller`), and
at most `MAX_CONCURRENT_UPLOADS` are read at once: one more is answered `503 uploads_busy`, retryable."""
import re

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .config import Config, max_file_mb
from .identity import AuthError, caller_from_header
from .ratelimit import too_many

ENVELOPE = 1024 * 1024  # multipart boundaries, the other form fields and a password: room above the file itself
EDIT = re.compile(r"^/jobs/[^/]+/result$")


class BodyTooLarge(HTTPException):
    """Rendered by the app as {code, message, retryable} with status 413."""

    def __init__(self, code: str, message: str):
        super().__init__(status_code=413, detail=message)
        self.code, self.message = code, message


def ceiling(config: Config, method: str, path: str) -> tuple[int, BodyTooLarge] | None:
    """The most bytes a request may carry, and the error for one that carries more; None: the route caps itself."""
    if method == "POST" and path == "/jobs":
        mb = max_file_mb(config)
        return mb * 1024 * 1024 + ENVELOPE, BodyTooLarge("file_too_large", f"The file is larger than {mb} MB.")
    if method == "PATCH" and EDIT.match(path):
        return None
    kb = config.max_body_kb
    return kb * 1024, BodyTooLarge("payload_too_large", f"The request is larger than {kb} KB.")


def refusal(status: int, code: str, message: str, retryable: bool = False) -> JSONResponse:
    return JSONResponse({"code": code, "message": message, "retryable": retryable}, status_code=status)


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp, config: Config):
        self.app, self.config = app, config
        self.uploads = 0  # uploads being read now (one event loop: no lock needed)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if (found := ceiling(self.config, scope["method"], scope["path"])) is None:
            return await self.app(scope, receive, send)
        limit, error = found
        declared = dict(scope["headers"]).get(b"content-length", b"")
        too_big = declared.isdigit() and int(declared) > limit
        if scope["method"] == "POST" and scope["path"] == "/jobs" and not too_big:
            try:  # the route signs in again (the token is checked per request); this only keeps anonymous bodies unread
                who = await run_in_threadpool(caller_from_header, Headers(scope=scope).get("authorization"), self.config,
                                              scope["app"].state.google_transport)
            except AuthError as e:
                return await refusal(e.status, e.code, e.message, e.retryable)(scope, receive, send)
            per_min = self.config.rate_limit_jobs_per_min
            if per_min > 0 and (wait := scope["app"].state.limiter.hit(f"jobs:{who.client_id}:{who.user_id}", per_min, 60)):
                return await too_many(wait, f"Too many uploads. Try again in {wait} seconds.")(scope, receive, send)
            if self.uploads >= self.config.max_uploads:
                return await refusal(503, "uploads_busy", "Too many files are being uploaded right now.", retryable=True)(scope, receive, send)
            self.uploads += 1
            try:
                return await self.read(scope, receive, send, limit, error, too_big)
            finally:
                self.uploads -= 1
        await self.read(scope, receive, send, limit, error, too_big)

    async def read(self, scope: Scope, receive: Receive, send: Send, limit: int, error: BodyTooLarge, too_big: bool) -> None:
        seen = 0

        async def counted() -> Message:
            nonlocal seen
            if too_big:
                raise error
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    raise error
            return message

        await self.app(scope, counted, send)
