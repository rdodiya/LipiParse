"""Fixtures of the contract suite. It is language-neutral: it only talks HTTP to a base URL.

With --base-url/--kind it checks one live module. Without them it checks the stubs of every kind (self-check of the suite).
Test modules named test_<kind>.py set `KIND = "<kind>"` and only run for that kind; test_common.py runs for every kind.
"""
import contextlib

import httpx
import pytest

from contracts import KINDS, load_spec, schema_for
from contracts.stubs import create_stub, serve_in_thread


def active_kinds(config) -> list[str]:
    base_url, kind = config.getoption("--base-url"), config.getoption("--kind")
    if base_url and not kind:
        raise pytest.UsageError("--base-url needs --kind ocr|document|export|policy|compare")
    return [kind] if kind else list(KINDS)


def pytest_generate_tests(metafunc):
    if "kind" in metafunc.fixturenames:
        metafunc.parametrize("kind", active_kinds(metafunc.config), scope="session")


def pytest_collection_modifyitems(config, items):
    drop = [i for i in items if getattr(i.module, "KIND", None) not in (None, getattr(getattr(i, "callspec", None), "params", {}).get("kind"))]
    config.hook.pytest_deselected(items=drop)
    items[:] = [i for i in items if i not in drop]


@pytest.fixture(scope="session")
def targets(request):
    """kind -> base URL."""
    base_url = request.config.getoption("--base-url")
    kinds = active_kinds(request.config)
    if base_url:
        yield {kinds[0]: base_url.rstrip("/")}
        return
    with contextlib.ExitStack() as stack:
        yield {k: stack.enter_context(serve_in_thread(create_stub(k))) for k in kinds}


@pytest.fixture
def http(kind, targets):
    # verify=False: plain http on loopback, and it skips loading the CA bundle (0.3 s per client on Windows).
    with httpx.Client(base_url=targets[kind], timeout=30, verify=False) as client:
        yield client


@pytest.fixture(scope="session")
def spec():
    return {k: load_spec(k) for k in KINDS}


@pytest.fixture
def validate(spec, kind):
    """validate(schema_name, instance) against components of the kind's OpenAPI file."""
    import jsonschema

    def check(name: str, instance) -> None:
        jsonschema.validate(instance, schema_for(spec[kind], name))
    return check


@pytest.fixture
def assert_error(validate):
    def check(response: httpx.Response, *, status: set[int] = frozenset({400, 413, 415, 422})) -> dict:
        assert response.status_code in status, f"expected a 4xx error, got {response.status_code}: {response.text[:200]}"
        body = response.json()
        validate("Error", body)
        return body
    return check


@pytest.fixture(scope="session")
def tiny_pdf() -> bytes:
    """A valid one-page PDF with the text 'Hello', built with a correct xref so strict parsers accept it."""
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length 36 >>\nstream\nBT /F1 12 Tf 20 100 Td (Hello) Tj ET\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return out
