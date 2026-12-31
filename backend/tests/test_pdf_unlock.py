"""core/pdf_unlock.py (Task B10): open a locked PDF in memory. RC4 and AES, empty user password, corrupt input."""
import pytest

from core.pdf_unlock import PdfError, open_pdf, unlock_pdf
from tests.pdfs import ALGORITHMS, make_pdf, objstm_bomb_pdf, page_texts

PASSWORD = "s3cret-Pass"


def code_of(fn, *args) -> str:
    with pytest.raises(PdfError) as e:
        fn(*args)
    return e.value.code


def test_locked_pdf_without_password_is_password_required():
    locked = make_pdf(password=PASSWORD)
    assert code_of(unlock_pdf, locked, "") == "password_required"
    assert code_of(unlock_pdf, locked, None) == "password_required"


def test_wrong_password_is_password_wrong():
    locked = make_pdf(password=PASSWORD)
    assert code_of(unlock_pdf, locked, "nope") == "password_wrong"
    assert code_of(unlock_pdf, locked, PASSWORD.upper()) == "password_wrong"
    assert code_of(unlock_pdf, locked, "x" * 5000) == "password_wrong"


@pytest.mark.parametrize("algorithm", ALGORITHMS)
def test_right_password_unlocks(algorithm):
    locked = make_pdf(3, PASSWORD, algorithm)
    data, pages = open_pdf(locked, PASSWORD)
    assert pages == 3
    assert data != locked and b"/Encrypt" not in data
    assert page_texts(data) == ["Rent paid page 1", "Rent paid page 2", "Rent paid page 3"]
    assert unlock_pdf(locked, PASSWORD) == data


def test_unicode_password():
    locked = make_pdf(password="પાસવર્ડ-1")
    assert page_texts(unlock_pdf(locked, "પાસવર્ડ-1")) == ["Rent paid page 1"]


def test_unencrypted_pdf_is_returned_as_is_and_a_password_is_ignored():
    plain = make_pdf(2)
    assert open_pdf(plain, "") == (plain, 2)
    assert unlock_pdf(plain, "whatever") is plain


def test_empty_user_password_is_treated_as_unencrypted():
    open_locked = make_pdf(2, "")  # encrypted, but opens with no password
    assert b"/Encrypt" in open_locked
    data, pages = open_pdf(open_locked, "")
    assert pages == 2 and data is open_locked  # no derived copy needed: readers open it without a password
    assert unlock_pdf(open_locked, "unused") is open_locked


@pytest.mark.parametrize("data", [b"", b"hello", b"\x89PNG\r\n\x1a\n....", b"%PDF-1.4 not really a pdf", b"%PDF-1.7\n" + b"\x00" * 100])
def test_not_a_readable_pdf_is_corrupt_file(data):
    assert code_of(unlock_pdf, data, PASSWORD) == "corrupt_file"
    assert code_of(unlock_pdf, data, "") == "corrupt_file"


def test_truncated_locked_pdf_is_corrupt_file_not_a_crash():
    locked = make_pdf(2, PASSWORD)
    assert code_of(unlock_pdf, locked[: len(locked) // 2], PASSWORD) in ("corrupt_file", "password_wrong", "password_required")


def test_a_pdf_with_more_pages_than_the_ceiling_is_refused_before_a_copy_is_built():
    assert code_of(open_pdf, make_pdf(51), "") == "page_limit"  # the default ceiling is the OCR module's 50
    assert open_pdf(make_pdf(50), "")[1] == 50
    assert code_of(open_pdf, make_pdf(10), "", 9) == "page_limit"  # the ceiling is a parameter
    assert open_pdf(make_pdf(10), "", 10)[1] == 10
    locked = make_pdf(10, PASSWORD)
    assert code_of(open_pdf, locked, PASSWORD, 9) == "page_limit"  # after the password, before the decrypted copy is built


def test_a_small_pdf_that_inflates_far_past_the_memory_budget_is_refused_not_expanded():
    bomb = objstm_bomb_pdf(40)  # 40 MB once inflated, about 40 KB on disk: pypdf's own limit is 75 MB
    assert len(bomb) < 100_000
    assert code_of(open_pdf, bomb, "") == "pdf_too_complex"


def test_errors_never_carry_the_password():
    locked = make_pdf(password=PASSWORD)
    with pytest.raises(PdfError) as e:
        unlock_pdf(locked, "my-guess-MARKER")
    assert "MARKER" not in e.value.message and "MARKER" not in repr(e.value)
