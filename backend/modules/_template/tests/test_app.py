from fastapi.testclient import TestClient

from modules._template import service
from modules._template.app import create_app

client = TestClient(create_app())


def test_health_ok():
    assert client.get("/health").json() == {"status": "ok"}


def test_manifest_reports_contract_version():
    body = client.get("/manifest").json()
    assert body["contract_version"] == "ca-extract/1"
    assert body["kind"] in {"ocr", "document", "export", "policy", "compare"}


def test_service_loads_manifest_without_http():
    assert service.load_manifest().name == "template"


def test_unknown_route_uses_error_shape():
    response = client.get("/nope")
    assert response.status_code == 404
    assert set(response.json()) == {"code", "message", "retryable"}
