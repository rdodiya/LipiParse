"""Audit #14: an uploaded PDF is opened in a short-lived child process, so a pathological one fails only its own upload
(`422 pdf_too_complex`) and never grows or kills the core. Same answers as the in-process `open_pdf` for ordinary files."""
import sys

import pytest
from fastapi.testclient import TestClient

from core import pdf_unlock
from core.app import create_app
from core.config import Config
from core.pdf_unlock import PdfError, open_pdf, open_pdf_isolated
from tests.keys import FILE_KEY
from tests.pdfs import make_pdf, objstm_bomb_pdf

PASSWORD = "s3cret-Pass"
A = {"Authorization": "Bearer token-a"}


def outcome(fn, *args):
    try:
        return fn(*args)
    except PdfError as e:
        return e.code, e.message


@pytest.mark.parametrize("name, data, password", [
    ("plain", make_pdf(3), ""),
    ("locked, right password", make_pdf(2, PASSWORD), PASSWORD),
    ("locked, no password", make_pdf(2, PASSWORD), None),
    ("locked, wrong password", make_pdf(2, PASSWORD), "nope"),
    ("too many pages", make_pdf(51), ""),
    ("not a pdf", b"hello", ""),
    ("truncated", make_pdf(3)[:200], ""),
    ("bomb", objstm_bomb_pdf(40), ""),
])
def test_the_child_answers_exactly_as_open_pdf_does(name, data, password):
    assert outcome(open_pdf_isolated, data, password) == outcome(open_pdf, data, password)


def test_the_parsing_does_not_run_in_the_core_process(monkeypatch):
    def in_process(*_):
        raise AssertionError("parsed in the core process")
    monkeypatch.setattr(pdf_unlock, "open_pdf", in_process)
    assert open_pdf_isolated(make_pdf(4), "")[1] == 4


def test_the_upload_route_parses_in_the_child(tmp_path, monkeypatch):
    def in_process(*_):
        raise AssertionError("parsed in the core process")
    monkeypatch.setattr(pdf_unlock, "open_pdf", in_process)
    config = Config(file_key=FILE_KEY, data_dir=str(tmp_path / "data"), modules_file=str(tmp_path / "none.yaml"),
                    dev_login=True, tokens={"token-a": ("t", "a@local")}, rate_limit_jobs_per_min=0)
    client = TestClient(create_app(config))
    ok = client.post("/jobs", files={"file": ("a.pdf", make_pdf(2, PASSWORD), "application/pdf")}, data={"password": PASSWORD}, headers=A)
    assert ok.status_code == 200
    wrong = client.post("/jobs", files={"file": ("a.pdf", make_pdf(2, PASSWORD), "application/pdf")}, data={"password": "no"}, headers=A)
    assert wrong.status_code == 422 and wrong.json()["code"] == "password_wrong"


def test_a_child_that_runs_too_long_is_pdf_too_complex(monkeypatch):
    monkeypatch.setattr(pdf_unlock, "CHILD_TIMEOUT", 0.001)  # the interpreter alone takes longer
    assert outcome(open_pdf_isolated, make_pdf(1), "")[0] == "pdf_too_complex"


@pytest.mark.parametrize("script", [
    "import os; os._exit(137)",                       # killed (the memory limit or the OOM killer)
    "import sys; sys.stdout.write('not json\\n')",    # garbage
    "import sys; sys.stdout.write('{}\\n'); sys.exit(1)",  # a failure that still printed something
    "raise MemoryError",                              # an uncaught error
])
def test_a_child_that_crashes_is_pdf_too_complex(monkeypatch, script):
    monkeypatch.setattr(pdf_unlock, "CHILD_ARGS", [sys.executable, "-c", script])
    assert outcome(open_pdf_isolated, make_pdf(1), "")[0] == "pdf_too_complex"


def test_the_child_does_not_inherit_the_core_environment(monkeypatch):
    monkeypatch.setenv("FILE_KEY", "SECRET-MARKER")
    script = "import os,sys; sys.stdout.write('{\"pages\": %d, \"unlocked\": false}\\n' % (7 if 'FILE_KEY' in os.environ else 1))"
    monkeypatch.setattr(pdf_unlock, "CHILD_ARGS", [sys.executable, "-c", script])
    assert open_pdf_isolated(make_pdf(1), "")[1] == 1  # 7 would mean the child saw FILE_KEY


def test_a_file_that_inflates_within_pypdfs_limits_is_read_with_the_default_memory_limit():
    assert open_pdf_isolated(objstm_bomb_pdf(10), "")[1] == 1  # 10 MB inflated, under the 16 MB stream limit: it reads


@pytest.mark.skipif(sys.platform == "win32", reason="RLIMIT_AS is POSIX only")
def test_the_child_has_a_memory_limit(monkeypatch):
    monkeypatch.setattr(pdf_unlock, "CHILD_MEMORY_MB", 20)  # below what inflating that same file needs: refused, not read
    assert outcome(open_pdf_isolated, objstm_bomb_pdf(10), "")[0] == "pdf_too_complex"
