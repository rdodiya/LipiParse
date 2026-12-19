KIND = "policy"

CALLER = {"client_id": "contract-test", "user_id": "u1", "email": "u1@example.test", "ip": "203.0.113.7"}


def test_authorize_returns_decision(http, validate):
    response = http.post("/authorize", json={"caller": CALLER, "action": "scan", "pages": 2})
    assert response.status_code == 200, response.text[:200]
    validate("AuthorizeResult", response.json())  # a denial must carry a reason


def test_usage_returns_ok(http, validate):
    response = http.post("/usage", json={"caller": CALLER, "action": "scan", "pages": 2})
    assert response.status_code == 200, response.text[:200]
    validate("UsageResult", response.json())


def test_usage_without_caller_is_an_error(http, assert_error):
    assert_error(http.post("/usage", json={"action": "scan", "pages": 1}))
