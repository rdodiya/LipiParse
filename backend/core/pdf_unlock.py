"""Open a password-protected PDF in memory (PRD 12.1 Task 13). pypdf (BSD-3, pure Python) reads RC4 and AES (40/128-bit,
AES-128, AES-256) with the `cryptography` package; no native binary, so it installs the same on Windows and the VM.

`open_pdf(data, password) -> (bytes, pages)` and `unlock_pdf(data, password) -> bytes` return bytes a reader can open
without a password: the input itself when the PDF is not encrypted (or encrypted with an empty user password, which
every reader opens without asking), otherwise a decrypted rewrite. The password is used here and nowhere else: it is
never logged, stored or put in an error message, and nothing is written to disk by this module.

Errors (`PdfError`, never retryable): `password_required` (locked, none given), `password_wrong`, `corrupt_file`
(not a PDF, or one that cannot be read), `page_limit` (declares more than MAX_PDF_PAGES pages), `pdf_too_complex` (a
pypdf resource limit was hit, or the child below ran out of time or memory). This runs before `authorize`, so pypdf is
held to limits that fit the core's memory (`_limits`), not its defaults.

`open_pdf_isolated` is what the upload route calls: the same work in a short-lived child process (this module run with
`python -m core.pdf_unlock`), so a pathological PDF fails only its own upload and never grows or kills the core.
"""
import io
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

from pypdf import PasswordType, PdfReader, PdfWriter
from pypdf._configuration import apply_configuration
from pypdf.errors import DependencyError, LimitReachedError

TOO_COMPLEX = "This PDF is too large or complex to read. Split it into smaller parts."
CHILD_ARGS = [sys.executable, "-m", "core.pdf_unlock"]  # the child process of `open_pdf_isolated`, run from backend/
CHILD_TIMEOUT = 20  # seconds of wall clock for one PDF; an ordinary 50-page file takes about one
CHILD_MEMORY_MB = 768  # RLIMIT_AS of the child (POSIX only): the interpreter, pypdf and `cryptography` map about 250 MB
_ONE_CHILD = threading.Lock()  # ponytail: a wait of at most CHILD_TIMEOUT per queued upload; MAX_CONCURRENT_UPLOADS (2) bounds the queue
MAX_PASSWORD = 1024  # characters; PDF passwords are truncated far below this, so a longer one cannot be right
MAX_PDF_PAGES = 50  # the most pages any policy could allow: the ocr module's own ceiling (modules/ocr_liteparse MAX_PAGES)
_STREAM = 16 * 1024 * 1024  # one decoded stream: pypdf's 75 MB default is over half of the core's 128 MB MemoryMax
_ENTRIES = 10_000  # array items, dictionary pairs and page-tree entries (pypdf's default is 100,000); a real page tree is far below


def _limits(data: bytes) -> dict:
    """pypdf's resource limits for parsing an untrusted upload inside the core (this runs before `authorize`)."""
    out = {k: _STREAM for k in ("array_based_stream_maximum_output_length", "jbig2_maximum_output_length", "lzw_maximum_output_length",
                                "run_length_maximum_output_length", "zlib_maximum_output_length", "brotli_maximum_output_length",
                                "ascii85_maximum_output_length", "image_maximum_buffer_size")}
    out.update(maximum_declared_stream_length=len(data), stream_decoding_work_maximum_length=2 * _STREAM,
               array_maximum_element_count=_ENTRIES, dictionary_maximum_element_count=_ENTRIES, page_tree_maximum_entries=_ENTRIES)
    return out


class PdfError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def looks_like_pdf(data: bytes) -> bool:
    return b"%PDF" in data[:1024]  # the same rule as the ocr module's check_file


def open_pdf(data: bytes, password: str | None = "", max_pages: int = MAX_PDF_PAGES) -> tuple[bytes, int | None]:
    """(bytes to read, page count or None when the page tree is unreadable); see the module docstring.
    Parsing runs under `_limits`; a file that declares more than `max_pages` pages (`page_limit`) or hits a limit
    (`pdf_too_complex`) is refused before a decrypted copy is built."""
    if not looks_like_pdf(data):
        raise PdfError("corrupt_file", "The file is not a readable PDF.")

    def counted(reader: PdfReader) -> int | None:
        pages = pages_of(reader)
        if pages is not None and pages > max_pages:
            raise PdfError("page_limit", f"This file has {pages} pages; at most {max_pages} can be read.")
        return pages

    try:
        with apply_configuration(**_limits(data)):
            reader = PdfReader(io.BytesIO(data))
            if not reader.is_encrypted or reader.decrypt("") != PasswordType.NOT_DECRYPTED:
                return data, counted(reader)
            if not password:
                raise PdfError("password_required", "This PDF is locked. Enter its password.")
            if len(password) > MAX_PASSWORD or reader.decrypt(password) == PasswordType.NOT_DECRYPTED:
                raise PdfError("password_wrong", "That password did not open the PDF.")
            pages = counted(reader)
            out = io.BytesIO()
            PdfWriter(clone_from=reader).write(out)
            return out.getvalue(), pages
    except (PdfError, DependencyError):  # DependencyError: `cryptography` missing, a broken install, not the user's file
        raise
    except (LimitReachedError, MemoryError):
        raise PdfError("pdf_too_complex", TOO_COMPLEX) from None
    except Exception:  # pypdf raises many types on damaged input; the message could quote the file, so say nothing of it
        raise PdfError("corrupt_file", "The file is not a readable PDF.") from None


def open_pdf_isolated(data: bytes, password: str | None = "", max_pages: int = MAX_PDF_PAGES) -> tuple[bytes, int | None]:
    """`open_pdf` in a short-lived child process (`python -m core.pdf_unlock`), for an upload the core cannot trust: a
    pathological file can only fail its own upload. The child has a wall-clock timeout, a memory limit where the OS has
    one (RLIMIT_AS), and none of the core's environment (FILE_KEY and the like). Same result and `PdfError`s as `open_pdf`;
    a child that times out, dies (memory limit, OOM kill) or answers nothing readable is `pdf_too_complex`.
    The password goes to the child over its stdin, never on a command line."""
    head = json.dumps({"password": password or "", "max_pages": max_pages, "memory_mb": CHILD_MEMORY_MB}).encode() + b"\n"
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT") if k in os.environ} | {"PYTHONDONTWRITEBYTECODE": "1"}
    try:
        with _ONE_CHILD:  # the child shares the unit's MemoryMax with the core: one at a time (uploads wait about a second)
            done = subprocess.run(CHILD_ARGS, input=head + data, capture_output=True, timeout=CHILD_TIMEOUT, env=env,
                                  cwd=Path(__file__).resolve().parent.parent)
        answer, _, body = done.stdout.partition(b"\n")
        info = json.loads(answer) if done.returncode == 0 else None
    except (subprocess.TimeoutExpired, ValueError):  # ValueError: the answer is not JSON
        info = None
    if not isinstance(info, dict) or not ({"error"} <= info.keys() or {"pages", "unlocked"} <= info.keys()):
        raise PdfError("pdf_too_complex", TOO_COMPLEX)
    if "error" in info:
        if info["error"] == "dependency":
            raise DependencyError(info["message"])
        raise PdfError(info["error"], info["message"])
    return (body if info["unlocked"] else data), info["pages"]


def _child() -> None:
    """Entry of the child: a JSON line (password, max_pages, memory_mb), then the PDF, on stdin; a JSON line, then the
    decrypted copy when there is one, on stdout. Nothing else is read or written."""
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    args = json.loads(stdin.readline())
    try:
        import resource  # POSIX only; elsewhere the timeout and pypdf's limits are what is left
        limit = args["memory_mb"] * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    except (ImportError, ValueError):  # no `resource` (Windows), or a hard limit already below ours: carry on without
        pass
    data, body = stdin.read(), b""
    try:
        readable, pages = open_pdf(data, args["password"], args["max_pages"])
        info = {"pages": pages, "unlocked": readable is not data}
        if info["unlocked"]:
            body = readable
    except PdfError as e:
        info = {"error": e.code, "message": e.message}
    except DependencyError as e:
        info = {"error": "dependency", "message": str(e)}
    stdout.write(json.dumps(info).encode() + b"\n" + body)
    stdout.flush()


def unlock_pdf(data: bytes, password: str | None = "") -> bytes:
    return open_pdf(data, password)[0]


def pages_of(reader: PdfReader) -> int | None:
    try:
        return len(reader.pages)
    except (LimitReachedError, MemoryError):  # not "unreadable": a resource limit, which open_pdf refuses
        raise
    except Exception:
        return None


if __name__ == "__main__":
    _child()
