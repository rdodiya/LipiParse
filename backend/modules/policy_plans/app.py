"""FastAPI app factory and routes. Thin: read the JSON, call service.py, shape the response.

Run from backend/:  uvicorn --factory modules.policy_plans.app:create_app --host 127.0.0.1 --port 8107
Environment: POLICY_PLANS_CONFIG (required, the plans YAML), POLICY_PLANS_DB (default data/policy_plans.db),
POLICY_PLANS_ADMIN_TOKEN (enables POST /grant), POLICY_PLANS_PUBLIC_CONFIG (optional, see service.check_public_config).

Loopback only: the contract routes are called by the core, `/grant` by the operator (or later a payment webhook) on the
same machine. `/grant` is behind a shared secret and is not mounted at all when the secret is unset.
"""
import hmac
import os
from datetime import datetime, timezone
from typing import Callable

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from . import service
from .schemas import (AuthorizeRequest, AuthorizeResult, BalanceResult, Error, GrantRequest, GrantResult, Health, Manifest, UsageRequest,
                      UsageResult)

MIN_TOKEN_CHARS = 16


class ModuleError(Exception):
    """Raise this from a route; it is answered as {code, message, retryable}."""

    def __init__(self, code: str, message: str, status: int = 400, retryable: bool = False):
        self.error, self.status = Error(code=code, message=message, retryable=retryable), status


def create_app(db_path: str | None = None, config: service.PlansConfig | None = None,
               clock: Callable[[], datetime] | None = None) -> FastAPI:
    """`config` and `clock` are for tests; a deployment sets the environment. A bad config or token raises ConfigError."""
    if config is None:
        path = os.environ.get("POLICY_PLANS_CONFIG")
        if not path:
            raise service.ConfigError("POLICY_PLANS_CONFIG is not set: point it at the plans YAML (see modules/policy_plans/README.md)")
        config = service.load_config(path)
    if public_file := os.environ.get("POLICY_PLANS_PUBLIC_CONFIG"):
        service.check_public_config(config, public_file)
    admin_token = os.environ.get("POLICY_PLANS_ADMIN_TOKEN", "")
    if admin_token and len(admin_token) < MIN_TOKEN_CHARS:
        raise service.ConfigError(f"POLICY_PLANS_ADMIN_TOKEN must be at least {MIN_TOKEN_CHARS} characters")
    now = clock or (lambda: datetime.now(timezone.utc))
    manifest = service.load_manifest()
    policy = service.PlansPolicy(db_path or os.environ.get("POLICY_PLANS_DB", "data/policy_plans.db"), config)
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
        return policy.authorize(req.caller.model_dump(), req.action, req.pages, now())

    @app.post("/usage", response_model=UsageResult)
    def usage(req: UsageRequest):
        policy.usage(req.caller.model_dump(), req.action, req.pages, req.job_id, now())
        return UsageResult()

    @app.get("/balance", response_model=BalanceResult, response_model_exclude_none=True)
    def balance(client_id: str = Query(min_length=1, max_length=256), user_id: str = Query(min_length=1, max_length=256)):
        return policy.balance(client_id, user_id, now())

    if admin_token:
        def require_admin(x_admin_token: str | None = Header(default=None)) -> None:
            """Runs before the body is read, so a caller without the secret learns nothing about the request format."""
            if x_admin_token is None:
                raise ModuleError("unauthorized", "send the operator token in the X-Admin-Token header", 401)
            if not hmac.compare_digest(x_admin_token.encode("utf-8"), admin_token.encode("utf-8")):  # constant time
                raise ModuleError("forbidden", "that operator token is not accepted", 403)

        @app.post("/grant", response_model=GrantResult, response_model_exclude_none=True, dependencies=[Depends(require_admin)])
        def grant(req: GrantRequest):
            try:
                return policy.grant(req.client_id, req.user_id, req.kind, req.pack_id, req.grant_id, now())
            except service.UnknownPlan as e:
                raise ModuleError("unknown_plan", str(e), 422)
            except service.GrantConflict as e:
                raise ModuleError("grant_conflict", str(e), 409)

    return app
