"""FastAPI app factory and routes. Keep it thin: parse the request, call service.py, shape the response.

Run from backend/:  uvicorn --factory modules._template.app:create_app --host 127.0.0.1 --port 8190
"""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from . import service
from .schemas import Error, Health, Manifest


class ModuleError(Exception):
    """Raise this from a route; it is answered as {code, message, retryable}. Never put document content in `message`."""

    def __init__(self, code: str, message: str, status: int = 400, retryable: bool = False):
        self.error, self.status = Error(code=code, message=message, retryable=retryable), status


def create_app() -> FastAPI:
    app = FastAPI(title=service.load_manifest().name)

    def answer(e: ModuleError) -> JSONResponse:
        return JSONResponse(e.error.model_dump(), status_code=e.status)

    @app.exception_handler(ModuleError)
    async def module_error(_: Request, e: ModuleError):
        return answer(e)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, e: RequestValidationError):
        return answer(ModuleError("invalid_request", "the request does not match the contract", 422))

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, e: HTTPException):
        return answer(ModuleError("not_found" if e.status_code == 404 else "http_error", str(e.detail), e.status_code))

    @app.get("/health", response_model=Health)
    def health() -> Health:
        return Health()

    @app.get("/manifest", response_model=Manifest)
    def manifest() -> Manifest:
        return service.load_manifest()

    # Add the kind's endpoint here (/extract, /parse + /validate, /render, /authorize + /usage, /compare), see contracts/<kind>.yaml.
    return app
