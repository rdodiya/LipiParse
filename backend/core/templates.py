"""Templates (PRD 12.1 Task 14): a saved column mapping `{field: header}` for a party or for no party.

`GET /templates?party_id=` lists the caller's tenant's templates of that party (no `party_id`: those saved with no party),
`POST /templates {name, party_id, mapping}` saves one, `GET` and `DELETE /templates/{id}` read and remove one; another
tenant's template is `404` everywhere. `POST /jobs` takes an optional `template_id`; the worker then calls `use_template`
on the table `/parse` returned, before `/validate`, so the checks run on the mapped table.

Mapping semantics (`apply_mapping`): for each `field: header` in mapping order, the file's column with that field id is
taken; if the file has none (or it is already taken) the first free column whose header text equals `header` (NFC,
whitespace collapsed, case folded; an empty header never matches by text). A taken column leaves in mapping order, named
`field` with the mapping's `header`. Columns the mapping does not take follow, in their own order, unchanged, so no data
is silently dropped. A mapped column the file lacks is left out and reported as a failed check `template_column_missing-N`
(N: its place in the mapping); it never fails the job.
"""
import json
import re
import unicodedata

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from .jobs import ApiError, Caller, caller, store_of
from .parties import BAD_CATEGORIES, clean_name
from .store import Store

router = APIRouter()

MAX_BODY = 64 * 1024
MAX_COLUMNS, MAX_HEADER = 200, 200
FIELD = re.compile(r"[A-Za-z0-9_.-]{1,64}")  # what the document modules emit (c1, date, ...)
RESERVED = {"__proto__", "constructor", "prototype"}  # harmless here, but the frontend is JavaScript: refuse them as keys
INVALID = ("A template needs a name of 1 to 120 characters and a mapping of column ids to header texts "
           f"(1 to {MAX_COLUMNS} columns, headers up to {MAX_HEADER} characters), without control characters.")


def clean_header(raw) -> str:
    """The header text to store: NFC, whitespace collapsed, up to MAX_HEADER characters (empty is allowed: an OCR table can
    have a column with no header); ValueError for anything else."""
    if not isinstance(raw, str) or any(unicodedata.category(c) in BAD_CATEGORIES for c in raw):
        raise ValueError("bad header")
    header = " ".join(unicodedata.normalize("NFC", raw).split())
    if len(header) > MAX_HEADER:
        raise ValueError("bad header")
    return header


def clean_mapping(raw) -> dict[str, str]:
    if not isinstance(raw, dict) or not 1 <= len(raw) <= MAX_COLUMNS:
        raise ValueError("bad mapping")
    if not all(isinstance(k, str) and FIELD.fullmatch(k) and k not in RESERVED for k in raw):
        raise ValueError("bad mapping")
    return {k: clean_header(v) for k, v in raw.items()}


def _no_constant(name: str):
    raise ValueError(name)  # NaN, Infinity: not JSON


def parse_body(raw: bytes | None) -> tuple[str, str | None, dict[str, str]]:
    """`(name, party_id, mapping)` of a POST body (None: it was over the ceiling); ApiError 422 otherwise. A party id of
    the wrong type is refused here; whether it is this tenant's is the route's check."""
    try:
        body = json.loads(raw, parse_constant=_no_constant) if raw is not None else None
        if not isinstance(body, dict) or not {"name", "mapping"} <= body.keys() <= {"name", "party_id", "mapping"}:
            raise ValueError
        party_id = body.get("party_id")
        if party_id is not None and not isinstance(party_id, str):
            raise ValueError
        return clean_name(body["name"]), party_id or None, clean_mapping(body["mapping"])
    except (ValueError, RecursionError):  # also json and unicode decode errors; the message never repeats what was sent
        raise ApiError(422, "invalid_request", INVALID)


def norm(text) -> str:
    return " ".join(unicodedata.normalize("NFC", str(text)).split()).casefold()


def apply_mapping(columns: list[dict], rows: list[dict], mapping: dict[str, str]) -> tuple[list[dict], list[dict], list[dict]]:
    """`(columns, rows, notes)`: the table with the mapping applied (semantics in the module docstring); `notes` are
    failed checks, one per mapped column the table lacks. The inputs are not modified."""
    by_field = {c["field"]: c for c in columns}
    by_header: dict[str, list[dict]] = {}
    for c in columns:
        if key := norm(c.get("header", "")):
            by_header.setdefault(key, []).append(c)
    used: set[str] = set()
    taken: list[tuple[str, str, str]] = []  # (the file's field, the mapping's field, the mapping's header)
    notes = []
    for n, (field, header) in enumerate(mapping.items(), 1):
        source = by_field.get(field)
        if source is None or source["field"] in used:
            source = next((c for c in by_header.get(norm(header), []) if c["field"] not in used), None)
        if source is None:
            notes.append({"id": f"template_column_missing-{n}", "ok": False,
                          "message": f'The template column "{header}" was not found in this file.'})
            continue
        used.add(source["field"])
        taken.append((source["field"], field, header))
    # The fields of the columns left over cannot equal a mapping field: that field would have taken the column by id.
    rest = [c for c in columns if c["field"] not in used]
    out_columns = [{"field": field, "header": header} for _, field, header in taken] + [dict(c) for c in rest]
    out_rows = []
    for row in rows:
        new = {field: row[src] for src, field, _ in taken if src in row}
        new.update({c["field"]: row[c["field"]] for c in rest if c["field"] in row})
        for key in row.keys() - by_field.keys():  # a stray cell no column names: kept, so the checks still see it
            new.setdefault(key, row[key])
        out_rows.append(new)
    return out_columns, out_rows, notes


def use_template(template: dict | None, columns: list[dict], rows: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """What the worker calls for a job that has a `template_id`: `(columns, rows, notes)`. Never raises: a template that
    was deleted since the upload, or a table it cannot be applied to, leaves the table as `/parse` returned it and says so."""
    if template is None:
        return columns, rows, [{"id": "template_unavailable", "ok": False,
                                "message": "The template was deleted before this file was read, so it was not applied."}]
    try:
        return apply_mapping(columns, rows, template["mapping"])
    except (KeyError, TypeError, AttributeError):  # a module answered with a table that is not {field, header} columns
        return columns, rows, [{"id": "template_not_applied", "ok": False, "message": "The template could not be applied to this file."}]


@router.get("/templates")
def list_templates(party_id: str | None = None, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    return store.list_templates(who.client_id, party_id or None, who.owner)  # another tenant's party id matches nothing


@router.post("/templates")
async def create_template(request: Request, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    chunks, size = [], 0
    async for chunk in request.stream():  # stop reading at the ceiling
        size += len(chunk)
        if size > MAX_BODY:
            break
        chunks.append(chunk)
    name, party_id, mapping = parse_body(b"".join(chunks) if size <= MAX_BODY else None)
    return await run_in_threadpool(save_template, store, who, name, party_id, mapping)


def save_template(store: Store, who: Caller, name: str, party_id: str | None, mapping: dict) -> dict:
    if party_id and not store.has_party(who.client_id, party_id, who.owner):
        raise ApiError(404, "not_found", "No such party.")
    template = store.add_template(who.client_id, party_id, name, mapping, who.owner)
    if template is None:
        raise ApiError(409, "duplicate_name", "This party already has a template with that name. Choose another name.")
    return template


@router.get("/templates/{template_id}")
def get_template(template_id: str, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    template = store.get_template(who.client_id, template_id, who.owner)
    if not template:
        raise ApiError(404, "not_found", "No such template.")
    return template


@router.delete("/templates/{template_id}", status_code=204)
def delete_template(template_id: str, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    if not store.delete_template(who.client_id, template_id, who.owner):
        raise ApiError(404, "not_found", "No such template.")
    return Response(status_code=204)
