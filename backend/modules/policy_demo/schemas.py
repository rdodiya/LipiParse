"""Pydantic models of the module's requests and responses (contracts/policy.yaml)."""
from pydantic import BaseModel, Field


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
    pages: int | None = Field(default=None, ge=0)


class AuthorizeResult(BaseModel):
    allow: bool
    reason: str | None
    limits: dict


class UsageRequest(BaseModel):
    caller: Caller
    action: str = Field(min_length=1, max_length=64)
    pages: int = Field(ge=0)
    job_id: str | None = Field(default=None, max_length=128)


class UsageResult(BaseModel):
    ok: bool = True


class BalanceResult(BaseModel):
    scans_used: int
    scans_left: int
    pages_used: int
    max_pages_per_scan: int
