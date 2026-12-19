"""Open a password-protected PDF in memory (PRD 12.1 Task 13). pypdf (BSD-3, pure Python) reads RC4 and AES (40/128-bit,
AES-128, AES-256) with the `cryptography` package; no native binary, so it installs the same on Windows and the VM.

`open_pdf(data, password) -> (bytes, pages)` and `unlock_pdf(data, password) -> bytes` return bytes a reader can open
without a password: the input itself when the PDF is not encrypted (or encrypted with an empty user password, which
every reader opens without asking), otherwise a decrypted rewrite. The password is used here and nowhere else: it is
never logged, stored or put in an error message, and nothing is written to disk by this module.

Errors (`PdfError`, never retryable): `password_required` (locked, none given), `password_wrong`, `corrupt_file`
(not a PDF, or one that cannot be read).
"""
import io

from pypdf import PasswordType, PdfReader, PdfWriter
from pypdf.errors import DependencyError

MAX_PASSWORD = 1024  # characters; PDF passwords are truncated far below this, so a longer one cannot be right


class PdfError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def looks_like_pdf(data: bytes) -> bool:
    return b"%PDF" in data[:1024]  # the same rule as the ocr module's check_file


def open_pdf(data: bytes, password: str | None = "") -> tuple[bytes, int | None]:
    """(bytes to read, page count or None when the page tree is unreadable); see the module docstring."""
    if not looks_like_pdf(data):
        raise PdfError("corrupt_file", "The file is not a readable PDF.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if not reader.is_encrypted or reader.decrypt("") != PasswordType.NOT_DECRYPTED:
            return data, pages_of(reader)
        if not password:
            raise PdfError("password_required", "This PDF is locked. Enter its password.")
        if len(password) > MAX_PASSWORD or reader.decrypt(password) == PasswordType.NOT_DECRYPTED:
            raise PdfError("password_wrong", "That password did not open the PDF.")
        out = io.BytesIO()
        PdfWriter(clone_from=reader).write(out)
        return out.getvalue(), pages_of(reader)
    except (PdfError, DependencyError):  # DependencyError: `cryptography` missing, a broken install, not the user's file
        raise
    except Exception:  # pypdf raises many types on damaged input; the message could quote the file, so say nothing of it
        raise PdfError("corrupt_file", "The file is not a readable PDF.") from None


def unlock_pdf(data: bytes, password: str | None = "") -> bytes:
    return open_pdf(data, password)[0]


def pages_of(reader: PdfReader) -> int | None:
    try:
        return len(reader.pages)
    except Exception:
        return None
