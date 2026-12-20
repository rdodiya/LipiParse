"""Pydantic models of the module's requests and responses (contracts/policy.yaml, plus the operator's /grant)."""
from typing import Literal

from pydantic import BaseModel, Field

MAX_PAGES = 1_000_000_000  # keeps every number inside SQLite's integer range


class Health(BaseModel):
    status: str = "ok"


class Manifest(BaseModel):
    name: str
    kind: str
    version: str
    contract_version: str
    capabilities: list[str]


class Error(BaseModel):
    code: str
    message: str
    retryable: bool


class Caller(BaseModel):
    client_id: str = Field(min_length=1, max_length=256)
    user_id: str = Field(min_length=1, max_length=256)
    email: str | None = Field(default=None, max_length=320)
    ip: str | None = Field(default=None, max_length=64)


class AuthorizeRequest(BaseModel):
    caller: Caller
    action: str = Field(min_length=1, max_length=64)
    pages: int | None = Field(default=None, ge=0, le=MAX_PAGES)


class AuthorizeResult(BaseModel):
    allow: bool
    reason: str | None
    limits: dict


class UsageRequest(BaseModel):
    caller: Caller
    action: str = Field(min_length=1, max_length=64)
    pages: int = Field(ge=0, le=MAX_PAGES)
    job_id: str | None = Field(default=None, max_length=128)


class UsageResult(BaseModel):
    ok: bool = True


class BalanceResult(BaseModel):
    trial_pages_left: int | None = None
    pages_left: int | None = None
    annual_until: str | None = None


class GrantRequest(BaseModel):
    client_id: str = Field(min_length=1, max_length=256)
    user_id: str = Field(min_length=1, max_length=256)
    kind: Literal["pack", "annual"]
    pack_id: str | None = Field(default=None, max_length=64)  # required for a pack
    grant_id: str | None = Field(default=None, min_length=1, max_length=128)  # the idempotency key (an order or payment id)


class GrantResult(BalanceResult):
    ok: bool = True
    replayed: bool
    grant_id: str
