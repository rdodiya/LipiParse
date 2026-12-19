"""Run one job's configured steps in order over HTTP (PRD 8.3). Knows contract kinds, never a module's code.

`ocr` -> POST /extract (file bytes); `document` -> POST /parse then /validate; `export` is on demand (B6 renders the
latest revision), so the pipeline passes over it. Only errors whose body says `retryable: true` are retried, a few
times with a short growing pause. A module that is down, slow or answering nonsense fails the job with a message;
nothing here ever touches the stored file. Messages carry codes and module names, never document content.
"""
import time
from dataclasses import dataclass

import httpx

from .results import JobResult
from .store import Job


@dataclass
class Step:
    name: str  # the name in modules.yaml
    kind: str  # ocr | document | export (from the module's manifest)
    url: str


class PipelineError(Exception):
    """Why a job failed: stored as the job's `error.code` and `error.message`."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def call(step: Step, path: str, *, attempts: int, backoff: float, sleep, timeout: float, **request) -> dict:
    """POST to the module; return its JSON. Retry only `retryable` errors, `attempts` tries in all."""
    for attempt in range(1, attempts + 1):
        try:
            r = httpx.post(f"{step.url}{path}", timeout=timeout, **request)
        except httpx.TimeoutException:
            raise PipelineError("module_timeout", f"The {step.name} module did not answer in time.")
        except httpx.HTTPError:
            raise PipelineError("module_unavailable", f"The {step.name} module is not reachable. Try again later.")
        if r.is_success:
            try:
                body = r.json()
            except ValueError:
                body = None
            if isinstance(body, dict):
                return body
            raise PipelineError("module_error", f"The {step.name} module answered with something unreadable.")
        try:
            err = r.json()
            code, message, retryable = str(err["code"]), str(err["message"])[:300], err["retryable"] is True
        except (ValueError, KeyError, TypeError):
            raise PipelineError("module_error", f"The {step.name} module failed (HTTP {r.status_code}).")
        if not retryable or attempt == attempts:
            raise PipelineError(code, message)
        sleep(backoff * 2 ** (attempt - 1))
    raise AssertionError("unreachable")  # attempts >= 1


def run_pipeline(job: Job, steps: list[Step], data: bytes, *, document_type: str = "table", attempts: int = 3,
                 backoff: float = 0.5, sleep=time.sleep, timeout: float = 120.0) -> JobResult:
    """The result (revision 1) of running `steps` over the job's file bytes, with `pages` set to the OCR page count.
    A file with more pages than `job.max_pages` (the policy's limit at upload) fails with `page_limit`.
    Raises PipelineError."""
    http = dict(attempts=attempts, backoff=backoff, sleep=sleep, timeout=timeout)
    ocr = table = None
    pages = 0
    for step in steps:
        if step.kind == "ocr":
            ocr = call(step, "/extract", content=data, headers={"Content-Type": "application/octet-stream"}, **http)
            pages = len(ocr["pages"]) if isinstance(ocr.get("pages"), list) else 0
            if job.max_pages is not None and pages > job.max_pages:
                raise PipelineError("page_limit", f"The file has {pages} pages; the limit is {job.max_pages}.")
        elif step.kind == "document":
            if ocr is None:
                raise PipelineError("pipeline_misconfigured", f"Step {step.name} needs an ocr step before it.")
            parsed = call(step, "/parse", json={"ocr": ocr, "document_type": document_type}, **http)
            checks = call(step, "/validate", json={"columns": parsed.get("columns"), "rows": parsed.get("rows"),
                                                   "document_type": document_type}, **http)
            table = JobResult(parsed.get("columns") or [], parsed.get("rows") or [], checks.get("checks") or [], pages=pages)
        # ponytail: export is rendered on demand (B6), so a pipeline `export` step has nothing to do here.
    if table is None:
        raise PipelineError("pipeline_misconfigured", "The pipeline has no document step, so there is no result.")
    return table
