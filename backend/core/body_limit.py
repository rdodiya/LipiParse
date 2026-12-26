"""Request body ceilings, applied by counting the bytes that arrive, before FastAPI parses a body (it parses a declared
body before it solves the sign-in dependency, so an anonymous request could otherwise make the core decode any size).

Two ceilings: the upload (POST /jobs: `limits.maxFileMb` plus the multipart envelope) and every other route
(`MAX_REQUEST_BODY_KB`). A result edit (PATCH /jobs/{id}/result) is left to its own route, which streams the body up to
`results.MAX_BODY` (10 MB) only after sign-in and answers 422. A declared Content-Length is not trusted: the
streamed bytes are counted too, so a chunked or lying request stops at the ceiling as well."""
import re

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .config import Config, max_file_mb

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


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp, config: Config):
        self.app, self.config = app, config

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if (found := ceiling(self.config, scope["method"], scope["path"])) is None:
            return await self.app(scope, receive, send)
        limit, error = found
        declared = dict(scope["headers"]).get(b"content-length", b"")
        too_big = declared.isdigit() and int(declared) > limit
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
