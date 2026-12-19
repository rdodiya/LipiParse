"""Pydantic models of the module's requests and responses. Mirror contracts/ocr.yaml (the contract suite is the judge)."""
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


class Block(BaseModel):
    text: str
    bbox: list[float] = Field(min_length=4, max_length=4)  # [x0, y0, x1, y1] in page points, origin top left
    confidence: float | None = Field(default=None, ge=0, le=1)


class Page(BaseModel):
    page: int = Field(ge=1)
    width: float
    height: float
    blocks: list[Block]


class ExtractResult(BaseModel):
    pages: list[Page] = Field(min_length=1)
