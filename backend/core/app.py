"""The core process. Run from backend/:  uvicorn --factory core.app:create_app --host 127.0.0.1 --port 8000"""
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from . import drive
from .body_limit import BodyLimitMiddleware, BodyTooLarge
from .config import Config, drive_problem, file_key_problem, load_config
from .identity import CertsTransport
from .jobs import ApiError, router as jobs_router
from .parties import router as parties_router
from .plan import router as plan_router
from .policy_client import PolicyClient
from .ratelimit import RateLimitMiddleware, RateLimited, RateLimiter, too_many
from .registry import load_registry
from .routes_compare import router as compare_router
from .routes_export import router as export_router
from .routes_results import router as results_router
from .search import router as search_router
from .settings import router as settings_router
from .store import Store
from .templates import router as templates_router


def error(status: int, code: str, message: str, retryable: bool = False) -> JSONResponse:
    return JSONResponse({"code": code, "message": message, "retryable": retryable}, status_code=status)


def create_app(config: Config | None = None) -> FastAPI:
    config = config or load_config()
    if problem := drive_problem(config):  # a Config built in code is checked like core.env
        raise ValueError(problem)
    if problem := file_key_problem(config):  # no key, no files: refuse to start
        raise ValueError(problem)
    registry = load_registry(config.modules_file)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        registry.check()  # refuse unsupported contract versions before the first job
        yield

    app = FastAPI(title="LipiParse core", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    data = Path(config.data_dir)
    app.state.config, app.state.registry = config, registry
    app.state.store = Store(str(data / "core.db"), str(data / "files"), file_key=config.file_key)
    app.state.policy = PolicyClient(registry)
    app.state.limiter = RateLimiter()  # tests replace it to inject a clock
    app.state.google_transport = CertsTransport()  # tests replace it, so no test fetches Google's certificates
    app.state.clock = lambda: datetime.now(timezone.utc)  # tests replace it
    app.state.drive_keys = drive.keys(config) if config.drive_enabled else None
    app.state.drive_client = (drive.HttpDriveClient(config.drive_client_id, config.drive_client_secret, config.drive_redirect_uri)
                              if config.drive_enabled else None)  # tests replace it

    @app.exception_handler(ApiError)
    async def api_error(_: Request, e: ApiError):
        return error(e.status, e.code, e.message, e.retryable)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, e: RequestValidationError):
        return error(422, "invalid", "The request is missing a field or has a wrong value.")

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, e: HTTPException):
        return error(e.status_code, "not_found" if e.status_code == 404 else "http_error", str(e.detail))

    @app.exception_handler(BodyTooLarge)
    async def too_large(_: Request, e: BodyTooLarge):
        return error(413, e.code, e.message)

    @app.exception_handler(RateLimited)
    async def rate_limited(_: Request, e: RateLimited):
        return too_many(e.wait, e.message)

    app.add_middleware(BodyLimitMiddleware, config=config)  # added first, so it is innermost: its 413 still carries CORS headers
    app.add_middleware(RateLimitMiddleware, config=config)  # outside the body limit (a flood is refused before anything is read), inside CORS
    app.add_middleware(CORSMiddleware, allow_origins=[config.cors_origin], allow_headers=["Authorization", "Content-Type"],
                       expose_headers=["Content-Disposition"], allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"])

    @app.middleware("http")  # added last, so it runs first: other origins never reach CORS or a route
    async def reject_other_origins(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and origin != config.cors_origin:
            return error(403, "forbidden_origin", "Origin not allowed.")
        return await call_next(request)

    @app.get("/public-config")
    def public_config():
        return {**config.public_config, "googleClientId": config.google_client_id, "devLogin": config.dev_login,
                "drive": config.drive_enabled}  # on only when fully configured (drive_problem)

    @app.get("/status")
    def status():
        return {"core": "ok", "modules": {name: asdict(s) for name, s in registry.check().items()}}

    app.include_router(jobs_router)
    app.include_router(parties_router)
    app.include_router(templates_router)
    app.include_router(results_router)
    app.include_router(export_router)
    app.include_router(compare_router)
    app.include_router(settings_router)
    app.include_router(plan_router)
    app.include_router(search_router)
    app.include_router(drive.router)
    return app
