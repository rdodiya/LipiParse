"""POST /compare {job_id_1, job_id_2}: Audit Ledger compare (PRD Task 15) of two finished jobs of the caller's tenant.

Order of checks: token (401), body (422), the same job twice (422 `invalid_request`), tenant (404 `not_found`, one answer
for another tenant's and an unknown id), job state (409), policy (`compare` action), the tables' columns (422
`unsupported_table`), then the `compare` module (down, slow or refused: 503 `module_unavailable`, retryable; it refusing
the request, for example `too_many_rows`: 422 with its code). Each ledger is the LATEST revision of the job's result.

Which columns are the ledger (`pick_columns`, by header text, case-folded; no guessing, no positions):
 - date: a header with `date` / `तारीख` / `दिनांक` / `તારીખ`; a `value date` column is used only when there is no other.
 - amount: `amount` / `amt` / `रकम` / `राशि` / `રકમ`.
 - debit: `debit` / `withdrawal(s)` / `dr` / `डेबिट` / `नामे` / `निकासी` / `ડેબિટ` / `ઉધાર`.
 - credit: `credit` / `deposit(s)` / `cr` / `क्रेडिट` / `जमा` / `ક્રેડિટ` / `જમા`.
 - narration (optional): `narration` / `particulars` / `description` / `details` / `remarks` / `विवरण` / `ब्योरा` / `વિગત` / `વર્ણન`.
 A header that matches several roles takes the first of: debit, credit, date, narration, amount (`Debit Amount` is debit);
 one that matches both debit and credit (`Amount (Dr/Cr)`) is an amount. With both a debit and a credit column the ledger
 amount is credit minus debit (the `amount` column is then ignored); otherwise the amount column. A table with no date
 column, or with neither an amount column nor both a debit and a credit column, is `422 unsupported_table`.
The cells are sent to the module as printed (it reads Indian grouping, brackets, Dr/Cr and the date formats); rows with no
date and no amount (an OCR line that wrapped) are not entries and are dropped; other rows are kept, so a total or a closing
balance row with an amount shows up under only in one ledger.

The period of a ledger is a check of the result carrying `period: {from, to}` (ISO dates); the generic table module
produces none, so for now the module judges the period only when a later document module supplies it. An unreadable
period is ignored.
"""
import logging
import re
import time
import unicodedata
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from .jobs import ApiError, Caller, authorize, caller, owned_job, store_of
from .pipeline import PipelineError, Step, call
from .results import JobResult
from .routes_results import ready
from .store import Store

router = APIRouter()
log = logging.getLogger("core.compare")

# Header words per role. ASCII terms are whole words; the others are looked for inside the header (combining marks
# make "words" of Hindi and Gujarati unreliable).
TERMS = {
    "debit": {"debit", "debits", "withdrawal", "withdrawals", "dr", "डेबिट", "नामे", "निकासी", "ડેબિટ", "ઉધાર"},
    "credit": {"credit", "credits", "deposit", "deposits", "cr", "क्रेडिट", "जमा", "ક્રેડિટ", "જમા"},
    "date": {"date", "तारीख", "दिनांक", "તારીખ"},
    "narration": {"narration", "particulars", "particular", "description", "details", "remarks", "विवरण", "ब्योरा", "વિગત", "વર્ણન"},
    "amount": {"amount", "amt", "रकम", "राशि", "રકમ"},
}
PRIORITY = ("debit", "credit", "date", "narration", "amount")
UNSUPPORTED = ("Cannot compare this file: {what}. A ledger needs a date column and an amount column "
               "(or a debit and a credit column).")


class CompareBody(BaseModel):
    job_id_1: str
    job_id_2: str


def role_of(header: str) -> str | None:
    text = unicodedata.normalize("NFC", header).casefold()
    words = set(re.findall(r"[a-z]+", text))
    roles = {r for r, terms in TERMS.items() if any((t in words) if t.isascii() else (t in text) for t in terms)}
    if {"debit", "credit"} <= roles:
        return "amount"  # `Amount (Dr/Cr)`: one column that carries both
    return next((r for r in PRIORITY if r in roles), None)


def pick_columns(columns: list[dict]) -> dict[str, str]:
    """role -> field for date, amount | debit and credit, and narration when there is one; ApiError 422 `unsupported_table`."""
    found: dict[str, list[tuple[str, str]]] = {}
    for c in columns:
        header = str(c.get("header", ""))
        if role := role_of(header):
            found.setdefault(role, []).append((c["field"], header.casefold()))
    chosen = {role: fields[0][0] for role, fields in found.items()}
    plain = [f for f, h in found.get("date", []) if "value" not in h]
    if plain:
        chosen["date"] = plain[0]
    if "date" not in chosen:
        raise ApiError(422, "unsupported_table", UNSUPPORTED.format(what="no date column was found"))
    if "debit" in chosen and "credit" in chosen:
        chosen.pop("amount", None)
    elif "amount" in chosen:
        chosen.pop("debit", None), chosen.pop("credit", None)
    else:
        raise ApiError(422, "unsupported_table", UNSUPPORTED.format(what="no amount column (or debit and credit pair) was found"))
    return chosen


def blank(value) -> bool:
    return value is None or (isinstance(value, str) and value.strip() in ("", "-", "\u2013", "\u2014"))


def ledger_of(result: JobResult) -> dict:
    """The module's `Ledger` for a result: the picked cells as printed, wrapped-line rows dropped."""
    fields = pick_columns(result.columns)
    rows = []
    for source in result.rows:
        row = {}
        for role, field in fields.items():
            cell = source.get(field)
            if role == "date":
                row["date"] = "" if cell is None else str(cell)
            elif role == "narration":
                if cell is not None:
                    row["narration"] = str(cell)
            elif not blank(cell):
                row[role] = cell if isinstance(cell, int | float) and not isinstance(cell, bool) else str(cell)
        if blank(source.get(fields["date"])) and not any(k in row for k in ("amount", "debit", "credit")):
            continue
        rows.append(row)
    ledger = {"rows": rows}
    if period := period_of(result):
        ledger["period"] = period
    return ledger


def period_of(result: JobResult) -> dict | None:
    """The `{from, to}` of the first check that declares a valid one, else None."""
    for check in result.checks:
        p = check.get("period") if isinstance(check, dict) else None
        if isinstance(p, dict) and isinstance(p.get("from"), str) and isinstance(p.get("to"), str):
            try:
                if date.fromisoformat(p["from"]) <= date.fromisoformat(p["to"]):
                    return {"from": p["from"], "to": p["to"]}
            except ValueError:
                pass
    return None


def amount_of(row: dict):
    """What the frontend shows: the signed number, or the printed text when it could not be read."""
    if row.get("amount_value") is not None:
        return float(Decimal(row["amount_value"]))
    return next((str(row[k]) for k in ("amount", "debit", "credit") if row.get(k) not in (None, "")), "")


def entry(row: dict, other: dict | None = None) -> dict:
    return {"date": row["date"], "narration": row.get("narration") or (other or {}).get("narration") or "", "amount": amount_of(row)}


def shape(answer: dict) -> dict:
    """The module's four lists as the frontend reads them (frontend/app/workspace/compare/page.tsx)."""
    warnings = answer["warnings"]
    return {"matched": [entry(p["ledger_1"], p["ledger_2"]) for p in answer["matched"]],
            "only_in_1": [entry(r) for r in answer["only_in_1"]], "only_in_2": [entry(r) for r in answer["only_in_2"]],
            "amount_differs": [{**{k: v for k, v in entry(p["ledger_1"], p["ledger_2"]).items() if k != "amount"},
                                "amount_1": amount_of(p["ledger_1"]), "amount_2": amount_of(p["ledger_2"])} for p in answer["amount_differs"]],
            "period_mismatch": any(w.get("code") == "period_mismatch" for w in warnings), "warnings": warnings}


def run_module(request: Request, ledger_1: dict, ledger_2: dict) -> dict:
    registry = request.app.state.registry
    unavailable = ApiError(503, "module_unavailable", "The compare service is not available. Try again shortly.", retryable=True)
    try:
        url = registry.url("compare")
    except LookupError:  # refused (unsupported contract version)
        raise unavailable
    if url is None:
        raise unavailable
    try:
        answer = call(Step("compare", "compare", url), "/compare", attempts=3, backoff=0.5, sleep=time.sleep, timeout=60,
                      json={"ledger_1": ledger_1, "ledger_2": ledger_2})
    except PipelineError as e:
        if e.code in ("module_unavailable", "module_timeout"):
            raise unavailable
        if e.code == "module_error":
            raise ApiError(502, "module_error", "The compare service sent an unreadable answer.")
        raise ApiError(422, e.code, e.message)  # it refused this request (too_many_rows, ...)
    if not all(isinstance(answer.get(k), list) for k in ("matched", "only_in_1", "only_in_2", "amount_differs", "warnings")):
        raise ApiError(502, "module_error", "The compare service sent an unreadable answer.")
    return answer


@router.post("/compare")
def compare_jobs(request: Request, body: CompareBody, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    if body.job_id_1 == body.job_id_2:
        raise ApiError(422, "invalid_request", "Choose two different ledgers.")
    jobs = [owned_job(i, who, store) for i in (body.job_id_1, body.job_id_2)]  # both are checked before either one's state is told
    for job in jobs:
        ready(job.id, who, store)
    authorize(request, who, "compare")
    ledgers = []
    for job in jobs:
        result = store.get_result(who.client_id, job.id)  # the latest revision
        if result is None:
            raise ApiError(404, "not_found", "No such job.")
        ledgers.append(ledger_of(result))
    return shape(run_module(request, *ledgers))
