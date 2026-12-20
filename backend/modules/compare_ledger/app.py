"""FastAPI app factory and routes. Thin: read the JSON, call service.py, return the four lists.

Run from backend/:  uvicorn --factory modules.compare_ledger.app:create_app --host 127.0.0.1 --port 8105
"""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from . import service
from .schemas import CompareRequest, Error, Health, Manifest


class ModuleError(Exception):
    """Raise this from a route; it is answered as {code, message, retryable}. Never put document content in `message`."""

    def __init__(self, code: str, message: str, status: int = 400, retryable: bool = False):
        self.error, self.status = Error(code=code, message=message, retryable=retryable), status


def create_app() -> FastAPI:
    manifest = service.load_manifest()
    app = FastAPI(title=manifest.name)

    def answer(e: ModuleError) -> JSONResponse:
        return JSONResponse(e.error.model_dump(), status_code=e.status)

    @app.exception_handler(ModuleError)
    async def module_error(_: Request, e: ModuleError):
        return answer(e)

    @app.exception_handler(service.CompareError)
    async def compare_error(_: Request, e: service.CompareError):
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

    @app.post("/compare")
    def compare(req: CompareRequest):
        dump = lambda ledger: ledger.model_dump(by_alias=True, exclude_none=True)
        return service.compare(dump(req.ledger_1), dump(req.ledger_2))

    return app
