"""Pydantic models of the module's requests and responses. Mirror contracts/compare.yaml (the contract suite is the judge)."""
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, StrictStr, model_validator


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


Money = StrictStr | StrictInt | StrictFloat | None  # text as printed, or a JSON number; a bool is neither


class Row(BaseModel):
    date: StrictStr
    amount: Money = None
    debit: Money = None
    credit: Money = None
    narration: StrictStr | None = None


class Period(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    from_: StrictStr = Field(alias="from", pattern=r"^\d{4}-\d{2}-\d{2}$")
    to: StrictStr = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")

    @model_validator(mode="after")
    def real_dates_in_order(self):
        if date.fromisoformat(self.from_) > date.fromisoformat(self.to):  # fromisoformat refuses 2026-02-31
            raise ValueError("period ends before it starts")
        return self


class Ledger(BaseModel):
    period: Period | None = None
    rows: list[Row]


class CompareRequest(BaseModel):
    ledger_1: Ledger
    ledger_2: Ledger
