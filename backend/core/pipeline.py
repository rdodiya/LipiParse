"""Run one job's configured steps in order over HTTP (PRD 8.3). Knows contract kinds, never a module's code.

`ocr` -> POST /extract (file bytes); `document` -> POST /parse then /validate; `export` is on demand (B6 renders the
latest revision), so the pipeline passes over it. Only errors whose body says `retryable: true` are retried, a few
times with a short growing pause. A module that is down, slow or answering nonsense fails the job with a message;
nothing here ever touches the stored file. Messages carry codes and module names, never document content.
"""
import base64
import json
import time
from dataclasses import dataclass

import httpx

from .results import MAX_ROWS, JobResult
from .store import Job
from .templates import use_template


@dataclass
class Step:
    name: str  # the name in modules.yaml
    kind: str  # ocr | document | export (from the module's manifest)
    url: str


class PipelineError(Exception):
    """Why a job failed: stored as the job's `error.code` and `error.message`."""

    def __init__(self, code: str, message: str, sent: bool = False):
        super().__init__(message)
        self.code, self.message = code, message
        self.sent = sent  # the request had gone out when the connection was lost: the module may have died on this file


# Default of MAX_MODULE_RESPONSE_MB (core/config.py). The largest ordinary OCR answer (20,000 blocks holding 1,000,000
# Gujarati characters, and 20 pictures within 5 MB) is about 12 MB; measured on Windows, reading and decoding a 12 MB answer
# takes the worker from 66 MB to 116 MB, under its MemoryMax=128M with the upload itself.
MAX_RESPONSE = 12 * 1024 * 1024


def call(step: Step, path: str, *, attempts: int, backoff: float, sleep, timeout: float, max_bytes: int = MAX_RESPONSE, **request) -> dict:
    """POST to the module; return its JSON. Retry only `retryable` errors, `attempts` tries in all. The answer is read as it
    arrives and refused past `max_bytes` (never retried: the same file gives the same answer)."""
    for attempt in range(1, attempts + 1):
        try:
            with httpx.stream("POST", f"{step.url}{path}", timeout=timeout, **request) as r:
                content = bytearray()
                for chunk in r.iter_bytes():
                    content += chunk
                    if len(content) > max_bytes:
                        raise PipelineError("module_response_too_large", f"The {step.name} module answered with more data than can be "
                                                                         f"read (over {max_bytes // (1024 * 1024)} MB). Try a smaller document.")
        except httpx.TimeoutException:
            raise PipelineError("module_timeout", f"The {step.name} module did not answer in time.")
        except httpx.ConnectError:  # never connected: nothing was sent, so nothing can be blamed on the file
            raise PipelineError("module_unavailable", f"The {step.name} module is not reachable. Try again later.")
        except httpx.HTTPError as e:  # a connection lost while sending or waiting: the module may have died on this file
            raise PipelineError("module_unavailable", f"The {step.name} module is not reachable. Try again later.",
                                sent=isinstance(e, httpx.TransportError))
        if r.is_success:
            try:
                body = json.loads(content)
            except ValueError:
                body = None
            if isinstance(body, dict):
                return body
            raise PipelineError("module_error", f"The {step.name} module answered with something unreadable.")
        try:
            err = json.loads(content)
            code, message, retryable = str(err["code"]), str(err["message"])[:300], err["retryable"] is True
        except (ValueError, KeyError, TypeError):
            raise PipelineError("module_error", f"The {step.name} module failed (HTTP {r.status_code}).")
        if not retryable or attempt == attempts:
            raise PipelineError(code, message)
        sleep(backoff * 2 ** (attempt - 1))
    raise AssertionError("unreachable")  # attempts >= 1


MAX_IMAGES, MAX_IMAGE_BYTES = 20, 5 * 1024 * 1024  # pictures kept per document: how many, and their raw bytes together


def clean_images(raw) -> tuple[list[dict], int]:
    """The OCR module's `images` as `[{page, format, data: bytes}]`: the readable entries, in order, up to MAX_IMAGES and
    MAX_IMAGE_BYTES (the first one that does not fit and everything after it is left out); with how many readable pictures
    the caps left out. A malformed entry is dropped without a word: a picture is never worth failing the job."""
    if not isinstance(raw, list):
        return [], 0
    valid = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        page, fmt, data = entry.get("page"), entry.get("format"), entry.get("data")
        if type(page) is not int or page < 1 or not isinstance(fmt, str) or not isinstance(data, str):
            continue
        try:
            valid.append({"page": page, "format": fmt, "data": base64.b64decode(data, validate=True)})
        except ValueError:
            continue
    kept, size = [], 0
    for image in valid[:MAX_IMAGES]:
        size += len(image["data"])
        if size > MAX_IMAGE_BYTES:
            break
        kept.append(image)
    return kept, len(valid) - len(kept)


def clean_details(raw) -> list[dict]:
    """The document module's `details` as `[{label, value, place}]`: well-formed entries only, at most MAX_ROWS."""
    if not isinstance(raw, list):
        return []
    good = [{k: d[k] for k in ("label", "value", "place")} for d in raw
            if isinstance(d, dict) and isinstance(d.get("label"), str) and isinstance(d.get("value"), str) and d.get("place") in ("before", "after")]
    return good[:MAX_ROWS]


def run_pipeline(job: Job, steps: list[Step], data: bytes, *, document_type: str = "table", attempts: int = 3,
                 backoff: float = 0.5, sleep=time.sleep, timeout: float = 180.0, template: dict | None = None,
                 max_bytes: int = MAX_RESPONSE) -> JobResult:
    """The result (revision 1) of running `steps` over the job's file bytes, with `pages` set to the OCR page count.
    A file with more pages than `job.max_pages` (the policy's limit at upload) fails with `page_limit`.
    A job with a `template_id` gets `template` (None: it was deleted since) applied between /parse and /validate, so the
    checks run on the mapped table; what could not be applied comes first among the checks, never as an error.
    Raises PipelineError."""
    http = dict(attempts=attempts, backoff=backoff, sleep=sleep, timeout=timeout, max_bytes=max_bytes)
    ocr = table = None
    pages, images, skipped = 0, [], 0
    for step in steps:
        if step.kind == "ocr":
            ocr = call(step, "/extract", content=data, headers={"Content-Type": "application/octet-stream"}, **http)
            pages = len(ocr["pages"]) if isinstance(ocr.get("pages"), list) else 0
            if job.max_pages is not None and pages > job.max_pages:
                raise PipelineError("page_limit", f"The file has {pages} pages; the limit is {job.max_pages}.")
            # Pictures are kept by the core and never go to the document module (it would only have to read past them).
            images, dropped = clean_images(ocr.pop("images", None))
            module_skipped = ocr.pop("images_skipped", None)
            skipped = dropped + (module_skipped if type(module_skipped) is int and module_skipped > 0 else 0)
        elif step.kind == "document":
            if ocr is None:
                raise PipelineError("pipeline_misconfigured", f"Step {step.name} needs an ocr step before it.")
            parsed = call(step, "/parse", json={"ocr": ocr, "document_type": document_type}, **http)
            columns, rows, notes = parsed.get("columns"), parsed.get("rows"), []
            if job.template_id:
                columns, rows, notes = use_template(template, columns or [], rows or [])
            checks = call(step, "/validate", json={"columns": columns, "rows": rows, "document_type": document_type}, **http)
            checks = notes + (checks.get("checks") or [])
            if skipped:
                checks.append({"id": "images_skipped", "ok": False, "message": f"{skipped} more pictures in the document were not kept: "
                                                                               f"at most {MAX_IMAGES} pictures and {MAX_IMAGE_BYTES // (1024 * 1024)} MB are kept."})
            table = JobResult(columns or [], rows or [], checks, pages=pages, details=clean_details(parsed.get("details")), images=images)
        # ponytail: export is rendered on demand (B6), so a pipeline `export` step has nothing to do here.
    if table is None:
        raise PipelineError("pipeline_misconfigured", "The pipeline has no document step, so there is no result.")
    return table
