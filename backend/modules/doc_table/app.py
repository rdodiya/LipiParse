"""FastAPI app factory and routes. Thin: read the JSON, call service.py / rules.py, shape the response.

Run from backend/:  uvicorn --factory modules.doc_table.app:create_app --host 127.0.0.1 --port 8102
"""
import json
import re

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from . import rules, service
from .schemas import MAX_BODY, MAX_PAGES, Error, Health, Manifest, ParseRequest, ParseResult, ValidateRequest, ValidateResult

STRINGS = re.compile(rb'"[^"\\]*(?:\\.[^"\\]*)*"?')  # a JSON string (to its end when it is not closed)


class ModuleError(Exception):
    """Raise this from a route; it is answered as {code, message, retryable}. Never put document content in `message`."""

    def __init__(self, code: str, message: str, status: int = 400, retryable: bool = False):
        self.error, self.status = Error(code=code, message=message, retryable=retryable), status


def read_parse_request(body: bytes) -> ParseRequest:
    """The /parse body as a model, its objects, arrays and values counted first: decoded, a small block takes about ten
    times its bytes, so the block limit must hold before the body is decoded, not after its models are built. A block
    is one object, one array (bbox) and a few values; the counts leave room for two more fields per block."""
    shape = STRINGS.sub(b"", body)
    limit = service.MAX_BLOCKS + MAX_PAGES
    if shape.count(b"{") + shape.count(b"[") > 2 * limit + 8 or shape.count(b",") > 8 * limit:
        raise service.ParseError("too_many_blocks", f"the OCR output has more than {service.MAX_BLOCKS} text blocks", 422)
    try:
        return ParseRequest.model_validate(json.loads(body))
    except ValueError:  # not JSON, or not the contract (pydantic's ValidationError); never echo it: it carries text
        raise ModuleError("invalid_request", "the request does not match the contract", 422) from None


def create_app() -> FastAPI:
    manifest = service.load_manifest()
    app = FastAPI(title=manifest.name, max_body_size=MAX_BODY)  # counted as it arrives, before anything is decoded

    def answer(e: ModuleError) -> JSONResponse:
        return JSONResponse(e.error.model_dump(), status_code=e.status)

    @app.exception_handler(ModuleError)
    async def module_error(_: Request, e: ModuleError):
        return answer(e)

    @app.exception_handler(service.ParseError)
    async def parse_error(_: Request, e: service.ParseError):
        return answer(ModuleError(e.code, e.message, e.status))

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, e: RequestValidationError):  # never echo `e`: it carries the request's text
        return answer(ModuleError("invalid_request", "the request does not match the contract", 422))

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, e: HTTPException):
        return answer(ModuleError("not_found" if e.status_code == 404 else "http_error", str(e.detail), e.status_code))

    @app.get("/health", response_model=Health)
    def health() -> Health:
        return Health()

    @app.get("/manifest", response_model=Manifest)
    def get_manifest() -> Manifest:
        return manifest

    def run_parse(body: bytes) -> dict:
        req = read_parse_request(body)
        if req.document_type not in manifest.capabilities:
            raise ModuleError("unsupported_document_type", f"supported document types: {', '.join(manifest.capabilities)}", 422)
        columns, table_rows, details = service.parse(req.ocr)
        return {"columns": columns, "rows": table_rows, "details": details}

    @app.post("/parse", response_model=ParseResult)
    async def parse(request: Request):
        return await run_in_threadpool(run_parse, await request.body())

    @app.post("/validate", response_model=ValidateResult, response_model_exclude_none=True)
    def validate(req: ValidateRequest):
        return {"checks": rules.validate(req.columns, req.rows)}

    return app
