"""FastAPI app factory and routes. Thin: read the JSON, call service.py, shape the response.

Run from backend/:  uvicorn --factory modules.policy_demo.app:create_app --host 127.0.0.1 --port 8104
State: the SQLite file at POLICY_DEMO_DB (default data/policy_demo.db).
"""
import os
from datetime import datetime, timezone

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from . import service
from .schemas import AuthorizeRequest, AuthorizeResult, BalanceResult, Error, Health, Manifest, UsageRequest, UsageResult


class ModuleError(Exception):
    """Raise this from a route; it is answered as {code, message, retryable}."""

    def __init__(self, code: str, message: str, status: int = 400, retryable: bool = False):
        self.error, self.status = Error(code=code, message=message, retryable=retryable), status


def create_app(db_path: str | None = None) -> FastAPI:
    manifest = service.load_manifest()
    policy = service.DemoPolicy(db_path or os.environ.get("POLICY_DEMO_DB", "data/policy_demo.db"),
                                int(os.environ.get("DEMO_EXPORT_MAX_ROWS", service.EXPORT_MAX_ROWS)))
    app = FastAPI(title=manifest.name)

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
    def get_manifest() -> Manifest:
        return manifest

    @app.post("/authorize", response_model=AuthorizeResult)
    def authorize(req: AuthorizeRequest):
        return policy.authorize(req.caller.model_dump(), req.action, req.pages, datetime.now(timezone.utc))

    @app.post("/usage", response_model=UsageResult)
    def usage(req: UsageRequest):
        policy.usage(req.caller.model_dump(), req.action, req.pages, req.job_id, datetime.now(timezone.utc))
        return UsageResult()

    @app.get("/balance", response_model=BalanceResult)
    def balance(client_id: str = Query(min_length=1, max_length=256), user_id: str = Query(min_length=1, max_length=256)):
        return policy.balance({"client_id": client_id, "user_id": user_id})

    return app
