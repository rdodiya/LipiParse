"""Open a password-protected PDF in memory (PRD 12.1 Task 13). pypdf (BSD-3, pure Python) reads RC4 and AES (40/128-bit,
AES-128, AES-256) with the `cryptography` package; no native binary, so it installs the same on Windows and the VM.

`open_pdf(data, password) -> (bytes, pages)` and `unlock_pdf(data, password) -> bytes` return bytes a reader can open
without a password: the input itself when the PDF is not encrypted (or encrypted with an empty user password, which
every reader opens without asking), otherwise a decrypted rewrite. The password is used here and nowhere else: it is
never logged, stored or put in an error message, and nothing is written to disk by this module.

Errors (`PdfError`, never retryable): `password_required` (locked, none given), `password_wrong`, `corrupt_file`
(not a PDF, or one that cannot be read), `page_limit` (declares more than MAX_PDF_PAGES pages), `pdf_too_complex` (a
pypdf resource limit was hit). This runs in the core before `authorize`, so pypdf is held to limits that fit the core's
memory (`_limits`), not its defaults.
"""
import io

from pypdf import PasswordType, PdfReader, PdfWriter
from pypdf._configuration import apply_configuration
from pypdf.errors import DependencyError, LimitReachedError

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
    except LimitReachedError:
        raise PdfError("pdf_too_complex", "This PDF is too large or complex to read. Split it into smaller parts.") from None
    except Exception:  # pypdf raises many types on damaged input; the message could quote the file, so say nothing of it
        raise PdfError("corrupt_file", "The file is not a readable PDF.") from None


def unlock_pdf(data: bytes, password: str | None = "") -> bytes:
    return open_pdf(data, password)[0]


def pages_of(reader: PdfReader) -> int | None:
    try:
        return len(reader.pages)
    except LimitReachedError:  # not "unreadable": a resource limit, which open_pdf refuses
        raise
    except Exception:
        return None
