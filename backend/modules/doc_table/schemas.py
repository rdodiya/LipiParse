"""Pydantic models of the module's requests and responses. Mirror contracts/document.yaml (the contract suite is the judge)."""
import os
from typing import Literal

from pydantic import BaseModel, Field

# Ceilings checked while a request is validated, settings of the module's environment (deploy/modules/doc_table.conf).
# The body as a whole is capped first (MAX_BODY, counted as it arrives) and the blocks of /parse counted before it is
# decoded (app.py). The largest ordinary /parse body (20,000 blocks, 1,000,000 Gujarati characters) is about 5 MB; a saved
# edit's /validate body is at most about 10 MB (core/results.py). Measured on Windows, reading the worst 12 MB /parse body
# the count lets through adds about 20 MB to the process (about 55 MB idle), against MemoryMax=96M.
MAX_BLOCKS = int(os.environ.get("DOC_TABLE_MAX_BLOCKS", 20_000))
MAX_CELLS = int(os.environ.get("DOC_TABLE_MAX_CELLS", 200_000))
MAX_BODY = int(os.environ.get("DOC_TABLE_MAX_BODY_MB", 12)) * 1024 * 1024
MAX_PAGES = 1_000  # the ocr kind sends at most 50
MAX_TEXT = 1_000_000  # characters of one block: the ocr module's limit for a whole document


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
    text: str = Field(max_length=MAX_TEXT)
    bbox: list[float] = Field(min_length=4, max_length=4)  # [x0, y0, x1, y1], origin top left


class Page(BaseModel):
    page: int = Field(ge=1)
    blocks: list[Block] = Field(max_length=MAX_BLOCKS)  # width and height are sent by the ocr kind too; the parser does not need them


class Ocr(BaseModel):
    pages: list[Page] = Field(max_length=MAX_PAGES)


class Column(BaseModel):
    field: str = Field(min_length=1)
    header: str


Cell = str | int | float | None
Row = dict[str, Cell]


class ParseRequest(BaseModel):
    ocr: Ocr
    document_type: str


class Detail(BaseModel):
    """A line outside the table: a label with its value ("" when the line has none), above or below the table."""
    label: str
    value: str
    place: Literal["before", "after"]


class ParseResult(BaseModel):
    columns: list[Column]
    rows: list[Row]
    details: list[Detail] = []


class ValidateRequest(BaseModel):
    columns: list[Column] = Field(max_length=MAX_CELLS)
    rows: list[Row] = Field(max_length=MAX_CELLS)
    document_type: str | None = None


class Check(BaseModel):
    id: str
    ok: bool
    message: str
    row: int | None = Field(default=None, ge=0)  # 0-based row index
    field: str | None = None  # the cell to ring


class ValidateResult(BaseModel):
    checks: list[Check]
