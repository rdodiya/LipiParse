"""Parties (PRD 12.1 Task 13): one workspace per client of the firm. `GET /parties` lists the caller's tenant's parties,
`POST /parties {name}` adds one. A name is trimmed, inner whitespace collapsed, NFC-normalized, 1 to 120 characters, with
no control characters; adding a name the tenant already has (any case) answers with the existing party, so the picker
can always select what it just added. Jobs reference a party by id; `POST /jobs` checks the id against the tenant.
"""
import json
import unicodedata

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool

from .jobs import ApiError, Caller, caller, store_of
from .store import Store

router = APIRouter()

MAX_NAME = 120
MAX_BODY = 4096
BAD_CATEGORIES = {"Cc", "Cs", "Zl", "Zp"}  # controls (NUL, tab, newline...), lone surrogates, line and paragraph separators


def clean_name(raw) -> str:
    """The name to store; ValueError when it is not acceptable. Format characters (ZWJ, ZWNJ) stay: Hindi and Gujarati use them."""
    if not isinstance(raw, str) or any(unicodedata.category(c) in BAD_CATEGORIES for c in raw):
        raise ValueError("bad party name")
    name = " ".join(unicodedata.normalize("NFC", raw).split())
    if not 1 <= len(name) <= MAX_NAME:
        raise ValueError("bad party name")
    return name


def parse_body(raw: bytes | None) -> str:
    """The clean name from a request body (None: it was over the ceiling); ApiError 422 otherwise."""
    try:
        body = json.loads(raw) if raw is not None else None
        if not isinstance(body, dict):
            raise ValueError
        return clean_name(body.get("name"))
    except (ValueError, RecursionError):  # also json, unicode and nesting errors; the message never repeats what was sent
        raise ApiError(422, "invalid_request", f"A party needs a name of 1 to {MAX_NAME} characters, without control characters.")


@router.get("/parties")
def list_parties(who: Caller = Depends(caller), store: Store = Depends(store_of)):
    return store.list_parties(who.client_id, who.owner)


@router.post("/parties")
async def create_party(request: Request, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    chunks, size = [], 0
    async for chunk in request.stream():  # stop reading at the ceiling
        size += len(chunk)
        if size > MAX_BODY:
            break
        chunks.append(chunk)
    name = parse_body(b"".join(chunks) if size <= MAX_BODY else None)
    return await run_in_threadpool(store.add_party, who.client_id, name, who.owner)
