"""FastAPI app factory and routes. Thin: read the JSON, call service.py, return the file.

Run from backend/:  uvicorn --factory modules.export_xlsx.app:create_app --host 127.0.0.1 --port 8103
"""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException

from . import service
from .schemas import Error, Health, Manifest, RenderRequest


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

    @app.exception_handler(service.RenderError)
    async def render_error(_: Request, e: service.RenderError):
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

    @app.post("/render")
    def render(req: RenderRequest):
        options = req.options
        data, media_type = service.render([c.model_dump() for c in req.columns], req.rows, req.format,
                                          options.max_rows if options else None, options.watermark if options else None,
                                          [d.model_dump() for d in req.details or []], [p.data for p in req.images or []])
        return Response(data, media_type=media_type)

    return app
