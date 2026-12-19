"""The contract suite must accept a correct module and reject a broken one (PRD 12.1 Task 1 check)."""
import subprocess
import sys
from pathlib import Path

import pytest

from contracts.stubs import create_stub, serve_in_thread

BACKEND = Path(__file__).resolve().parent.parent


def run_suite(url: str, kind: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "contracts/tests", "--base-url", url, "--kind", kind, "-q", "-p", "no:cacheprovider"],
        cwd=BACKEND, capture_output=True, text=True, timeout=120,
    )


def test_manifest_required():
    with serve_in_thread(create_stub("ocr", broken="no_manifest")) as url:
        result = run_suite(url, "ocr")
    assert result.returncode != 0
    assert "test_manifest" in result.stdout


def test_error_shape():
    """A module whose errors are not {code, message, retryable} fails the suite; a correct one passes it."""
    with serve_in_thread(create_stub("export", broken="bad_error_shape")) as url:
        bad = run_suite(url, "export")
    assert bad.returncode != 0
    assert "test_error_shape" in bad.stdout
    with serve_in_thread(create_stub("export")) as url:
        good = run_suite(url, "export")
    assert good.returncode == 0, good.stdout


def test_unsupported_contract_version_fails_suite():
    with serve_in_thread(create_stub("policy", broken="wrong_version")) as url:
        result = run_suite(url, "policy")
    assert result.returncode != 0
    assert "contract_version" in result.stdout


@pytest.mark.parametrize("kind", ["ocr", "document", "export", "policy", "compare"])
def test_stub_passes_over_base_url(kind):
    with serve_in_thread(create_stub(kind)) as url:
        result = run_suite(url, kind)
    assert result.returncode == 0, result.stdout


def test_base_url_requires_kind():
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "contracts/tests", "--base-url", "http://127.0.0.1:1", "-q", "-p", "no:cacheprovider"],
        cwd=BACKEND, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode != 0
    assert "--kind" in result.stdout + result.stderr
