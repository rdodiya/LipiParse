"""What every module of every kind must do (PRD 8.2)."""
import pytest

from contracts import CONTRACT_VERSION

# One request per kind that no module can accept; the answer must be the shared error shape.
INVALID = {
    "ocr": ("POST", "/extract", {"content": b""}),
    "document": ("POST", "/parse", {"json": {}}),
    "export": ("POST", "/render", {"json": {"rows": [], "columns": [], "format": "no-such-format"}}),
    "policy": ("POST", "/authorize", {"json": {}}),
    "compare": ("POST", "/compare", {"json": {}}),
}


def test_health_ok(http, validate):
    response = http.get("/health")
    assert response.status_code == 200
    validate("Health", response.json())


def test_manifest_present(http, validate, kind):
    response = http.get("/manifest")
    assert response.status_code == 200, "GET /manifest is required by the contract"
    manifest = response.json()
    validate("Manifest", manifest)
    assert manifest["kind"] == kind, f"manifest kind {manifest['kind']!r} but the module was checked as {kind!r}"


def test_manifest_contract_version(http):
    manifest = http.get("/manifest").json()
    assert manifest.get("contract_version") == CONTRACT_VERSION, f"contract_version must be {CONTRACT_VERSION}, got {manifest.get('contract_version')!r}"


def test_manifest_capabilities_not_empty(http):
    assert http.get("/manifest").json().get("capabilities"), "capabilities lists languages, document types or formats"


def test_error_shape(http, kind, assert_error):
    method, path, kwargs = INVALID[kind]
    body = assert_error(http.request(method, path, **kwargs))
    assert body["retryable"] is False, "bad input is never worth retrying"
