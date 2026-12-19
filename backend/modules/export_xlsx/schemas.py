"""Pydantic models of the module's requests and responses. Mirror contracts/export.yaml (the contract suite is the judge)."""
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


class RenderRequest(BaseModel):
    columns: list[Column]
    rows: list[Row]
    format: str
    options: Options | None = None
