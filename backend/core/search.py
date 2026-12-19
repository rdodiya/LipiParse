"""Full-text search over the caller's own results and job names (PRD 10, SQLite FTS5).

One FTS row per result row (its cells joined) plus one for the job name, tagged with client_id and user_id; every query
filters on both. Rows are written when the worker saves revision 1 and replaced by `reindex` (B9 calls it after an
edit); `Store.delete_job` removes them. The user's text is never FTS syntax: it is split into words (the tokenizer's
own character classes), each quoted as a literal prefix term, and bound as a parameter.

Ceilings: q at most MAX_Q characters and MAX_TERMS words (more are ignored), PAGE hits per call, `offset` at most
MAX_OFFSET (so at most MAX_OFFSET + PAGE hits reachable per query).
"""
import unicodedata

from fastapi import APIRouter, Depends

from .identity import Caller
from .jobs import ApiError, caller, store_of
from .store import Store

PAGE, MAX_OFFSET, MAX_Q, MAX_TERMS = 50, 500, 200, 10


def fts_query(q: str) -> str | None:
    """A safe FTS5 expression: every word as `"word"*` (all must match), or None when q holds no word at all."""
    # Same token characters as the search_index tokenizer (L* N* Co M*); everything else separates words.
    cleaned = "".join(c if unicodedata.category(c)[0] in "LNM" or unicodedata.category(c) == "Co" else " " for c in q)
    terms = cleaned.split()[:MAX_TERMS]
    return " ".join(f'"{t}"*' for t in terms) or None


def row_text(row: dict, columns: list[dict]) -> str:
    fields = [c.get("field") for c in columns] or list(row)
    return " | ".join(str(row[f]) for f in fields if row.get(f) not in (None, ""))


def reindex(store: Store, client_id: str, job_id: str) -> None:
    """Rebuild the job's search rows from its latest revision (no-op for a job not in this tenant)."""
    job = store.get_job(client_id, job_id)
    if not job:
        return
    result = store.get_result(client_id, job_id)
    rows = [(i, text) for i, r in enumerate(result.rows if result else []) if (text := row_text(r, result.columns))]
    store.replace_search_rows(client_id, job.user_id, job_id, [(None, job.name), *rows])


router = APIRouter()


@router.get("/search")
def search(q: str = "", offset: int = 0, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    """`[{job_id, job_name, row, text}]`: `row` is the 0-based result row (null when the job name matched), `text`
    the plain row text; the frontend marks the term itself (history page `Snippet`)."""
    if len(q) > MAX_Q:
        raise ApiError(422, "invalid_request", f"The search is longer than {MAX_Q} characters.")
    if not 0 <= offset <= MAX_OFFSET:
        raise ApiError(422, "invalid_request", f"offset must be between 0 and {MAX_OFFSET}.")
    match = fts_query(q)
    return store.search(who.client_id, who.user_id, match, PAGE, offset) if match else []
