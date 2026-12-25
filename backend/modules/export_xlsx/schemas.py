"""Pydantic models of the module's requests and responses. Mirror contracts/export.yaml (the contract suite is the judge)."""
import base64
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Health(BaseModel):
    status: str = "ok"


class Manifest(BaseModel):
    name: str
    kind: str
    version: str
    contract_version: str
    capabilities: list[str]


class Error(BaseModel):
    """The one error shape of the contract. `retryable` true means the core may try again."""
    code: str
    message: str
    retryable: bool


class Column(BaseModel):
    field: str = Field(min_length=1)
    header: str


Cell = str | int | float | None
Row = dict[str, Cell]


class Options(BaseModel):
    watermark: str | None = None
    max_rows: int | None = Field(default=None, ge=0)


class Detail(BaseModel):
    label: str
    value: str
    place: Literal["before", "after"]


class Picture(BaseModel):
    data: bytes  # sent as base64; strict, because pydantic's Base64Bytes silently drops characters outside the alphabet

    @field_validator("data", mode="before")
    @classmethod
    def decode(cls, v):
        if not isinstance(v, str):
            raise ValueError("base64 text expected")
        return base64.b64decode(v, validate=True)  # binascii.Error is a ValueError: a 422 invalid_request


class RenderRequest(BaseModel):
    columns: list[Column]
    rows: list[Row]
    format: str
    options: Options | None = None
    details: list[Detail] | None = None
    images: list[Picture] | None = None
