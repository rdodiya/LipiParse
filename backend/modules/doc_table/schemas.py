"""Pydantic models of the module's requests and responses. Mirror contracts/document.yaml (the contract suite is the judge)."""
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
    """One text block of the `ocr` kind (contracts/ocr.yaml)."""
    text: str
    bbox: list[float] = Field(min_length=4, max_length=4)  # [x0, y0, x1, y1], origin top left


class Page(BaseModel):
    page: int = Field(ge=1)
    blocks: list[Block]  # width and height are sent by the ocr kind too; the parser does not need them


class Ocr(BaseModel):
    pages: list[Page]


class Column(BaseModel):
    field: str = Field(min_length=1)
    header: str


Cell = str | int | float | None
Row = dict[str, Cell]


class ParseRequest(BaseModel):
    ocr: Ocr
    document_type: str


class ParseResult(BaseModel):
    columns: list[Column]
    rows: list[Row]


class ValidateRequest(BaseModel):
    columns: list[Column]
    rows: list[Row]
    document_type: str | None = None


class Check(BaseModel):
    id: str
    ok: bool
    message: str
    row: int | None = Field(default=None, ge=0)  # 0-based row index
    field: str | None = None  # the cell to ring


class ValidateResult(BaseModel):
    checks: list[Check]
