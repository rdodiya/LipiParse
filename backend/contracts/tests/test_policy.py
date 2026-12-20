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


def test_balance_is_optional_and_well_formed(http, validate):
    """GET /balance is optional: a module without plans answers 404 in the error shape; one with it answers BalanceResult."""
    response = http.get("/balance", params={"client_id": CALLER["client_id"], "user_id": CALLER["user_id"]})
    assert response.status_code in (200, 404), response.text[:200]
    validate("BalanceResult" if response.status_code == 200 else "Error", response.json())


def test_usage_without_caller_is_an_error(http, assert_error):
    assert_error(http.post("/usage", json={"action": "scan", "pages": 1}))
