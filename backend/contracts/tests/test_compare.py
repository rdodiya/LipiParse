KIND = "compare"


def row(date, amount):
    return {"date": date, "amount": amount, "narration": f"Entry on {date}"}  # amount_differs needs the same narration too


PERIOD = {"from": "2026-04-01", "to": "2026-04-30"}
LEDGER_1 = {"period": PERIOD, "rows": [row("2026-04-01", 100), row("2026-04-02", 200), row("2026-04-03", 300)]}
LEDGER_2 = {"period": PERIOD, "rows": [row("2026-04-01", 100), row("2026-04-02", 250), row("2026-04-05", 500)]}


def bare(item):
    """A result row as it was sent: the optional result-only fields (`date_iso`, `amount_value`) are dropped."""
    if "ledger_1" in item:
        return {k: bare(v) for k, v in item.items()}
    return {k: v for k, v in item.items() if k not in ("date_iso", "amount_value")}


def test_four_buckets(http, validate):
    response = http.post("/compare", json={"ledger_1": LEDGER_1, "ledger_2": LEDGER_2})
    assert response.status_code == 200, response.text[:200]
    result = response.json()
    validate("CompareResult", result)
    assert [bare(p) for p in result["matched"]] == [{"ledger_1": row("2026-04-01", 100), "ledger_2": row("2026-04-01", 100)}]
    assert [bare(p) for p in result["amount_differs"]] == [{"ledger_1": row("2026-04-02", 200), "ledger_2": row("2026-04-02", 250)}]
    assert [bare(r) for r in result["only_in_1"]] == [row("2026-04-03", 300)]
    assert [bare(r) for r in result["only_in_2"]] == [row("2026-04-05", 500)]
    assert result["warnings"] == []


def test_period_mismatch_warning(http):
    other = {**LEDGER_2, "period": {"from": "2026-05-01", "to": "2026-05-31"}}
    result = http.post("/compare", json={"ledger_1": LEDGER_1, "ledger_2": other}).json()
    assert [w["code"] for w in result["warnings"]] == ["period_mismatch"]


def test_missing_ledger_is_an_error(http, assert_error):
    assert_error(http.post("/compare", json={"ledger_1": LEDGER_1}))
