"""Pure tests of compare_ledger/service.py: no HTTP."""
from datetime import date
from decimal import Decimal

import pytest

from modules.compare_ledger import service
from modules.compare_ledger.service import CompareError, compare, parse_amount, parse_date


def row(d, amount, narration=None, **more):
    return {"date": d, "amount": amount, **({"narration": narration} if narration is not None else {}), **more}


def run(rows_1, rows_2, p1=None, p2=None):
    return compare({"rows": rows_1, **({"period": p1} if p1 else {})}, {"rows": rows_2, **({"period": p2} if p2 else {})})


def raw(result, bucket, side="ledger_1"):
    """(date, amount) of what was given, for one bucket."""
    rows = [r[side] if "ledger_1" in r else r for r in result[bucket]]
    return [(r["date"], r["amount"]) for r in rows]


# ---- amounts -----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("2,13,530.00", "213530.00"), ("1,234,567.50", "1234567.50"), ("12,34,567", "1234567"), ("500", "500"), ("0.50", "0.50"), (".50", "0.50"),
    ("(980.50)", "-980.50"), ("-980.50", "-980.50"), ("980.50-", "-980.50"), ("\u2212980.50", "-980.50"), ("+980.50", "980.50"),
    ("-2,13,530.00", "-213530.00"), ("(2,13,530.00)", "-213530.00"),
    ("500.00 Dr", "-500.00"), ("500.00Cr", "500.00"), ("Dr 500.00", "-500.00"), ("500.00 DR.", "-500.00"), ("500 cr", "500"),
    ("  2,13,530.00 \u00a0", "213530.00"), ("\u20b9 1,000.00", "1000.00"), ("Rs. 1,000.00", "1000.00"), ("INR 1,000", "1000"),
    ("\u0ae7,\u0ae8\u0ae9,\u0aeb\u0ae9\u0ae6.\u0ae6\u0ae6", "123530.00"),  # Gujarati digits
    ("\u0967\u0968\u0969.\u096a\u096b", "123.45"),  # Devanagari digits
    (100, "100"), (2.5, "2.5"), (0.1, "0.1"), (-3, "-3"),
])
def test_parse_amount_reads(text, expected):
    got = parse_amount(text)
    assert got == Decimal(expected) and isinstance(got, Decimal)


@pytest.mark.parametrize("text", ["", " ", "abc", "1,23,45", "1,5", "12,34", "1.2.3", "(-5)", "(500) Dr", "--5", "5-5", "1e5", "NaN", "Infinity", "-", "()",
                                  "1" * 70, "9" * 16, "12/04/2026", None, True, float("nan"), float("inf")])
def test_parse_amount_refuses_what_it_cannot_read(text):
    assert parse_amount(text) is None


def test_decimal_is_exact_not_float():
    assert parse_amount("0.1") + parse_amount("0.2") == parse_amount("0.3")  # 0.1 + 0.2 != 0.3 in floats
    assert parse_amount(0.30000000000000004) != parse_amount(0.3)  # a float that really is different stays different
    assert parse_amount("0.30") == parse_amount(0.3)


def test_signed_amount_from_debit_and_credit():
    f = service.signed_amount
    assert f({"debit": "1,000.00"}) == Decimal("-1000.00")
    assert f({"credit": "2,50,000.00"}) == Decimal("250000.00")
    assert f({"debit": "", "credit": "75.50"}) == Decimal("75.50")
    assert f({"debit": "(40)", "credit": ""}) == Decimal("-40")  # a debit column holds magnitudes
    assert f({"debit": "10", "credit": "25"}) == Decimal("15")
    assert f({"amount": "99", "debit": "1", "credit": "2"}) == Decimal("99")  # amount wins
    assert f({"debit": "", "credit": ""}) is None and f({}) is None
    assert f({"debit": "abc", "credit": "5"}) is None


# ---- dates -------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", ["07/04/2026", "7/4/2026", "07-04-2026", "07.04.2026", "07-Apr-2026", "7 April 2026", "07 apr 26", "07/04/26",
                                  "2026-04-07", "2026/04/07", " 07/04/2026 ", "07/04/2026 10:35", "07-APR-2026", "\u0ae6\u0aed/\u0ae6\u0aea/\u0ae8\u0ae6\u0ae8\u0aec",
                                  "07 Apr, 2026"])
def test_parse_date_reads_indian_formats(text):
    assert parse_date(text) == date(2026, 4, 7)


@pytest.mark.parametrize("text", ["28 Apr", "28/04", "Apr 2026", "04/13/2026", "31/02/2026", "00/04/2026", "32/01/2026", "07/04/1800", "", "  ", "yesterday",
                                  "2026-13-01", "07/Foo/2026", "070426", "07/04/2026/1", None, 20260407])
def test_parse_date_never_guesses(text):
    assert parse_date(text) is None


def test_two_digit_year_means_2000s_and_day_comes_first():
    assert parse_date("01/02/03") == date(2003, 2, 1)
    assert parse_date("01-02-2026") == date(2026, 2, 1)  # 1 February, not January 2 (Indian day-first)


# ---- the four buckets --------------------------------------------------------------------------------------------------

def test_four_buckets_from_fixtures():
    ledger_1 = [row("01/04/2026", "2,13,530.00", "Salary credit"), row("02/04/2026", "(1,000.00)", "Rent paid"),
                row("03/04/2026", "500.00", "Cash deposit"), row("05/04/2026", "75.00", "Only here")]
    ledger_2 = [row("2026-04-01", 213530, "SALARY CREDIT"), row("02-Apr-2026", "-1,000.00", "Rent paid"),
                row("03/04/2026", "550.00", "Cash deposit"), row("09/04/2026", "10.00", "Only there")]
    r = run(ledger_1, ledger_2)
    assert [(p["ledger_1"]["date"], p["ledger_2"]["date"]) for p in r["matched"]] == [("01/04/2026", "2026-04-01"), ("02/04/2026", "02-Apr-2026")]
    assert [(p["ledger_1"]["amount"], p["ledger_2"]["amount"]) for p in r["amount_differs"]] == [("500.00", "550.00")]
    assert [x["narration"] for x in r["only_in_1"]] == ["Only here"] and [x["narration"] for x in r["only_in_2"]] == ["Only there"]
    assert r["warnings"] == []
    m = r["matched"][0]["ledger_1"]
    assert m["date_iso"] == "2026-04-01" and m["amount_value"] == "213530.00"  # echoed as given, plus the readings
    assert r["matched"][1]["ledger_2"]["amount_value"] == "-1000.00"


def test_period_mismatch_warning():
    april, may = {"from": "2026-04-01", "to": "2026-04-30"}, {"from": "2026-05-01", "to": "2026-05-31"}
    rows = [row("2026-04-10", 5)]
    assert [w["code"] for w in run(rows, rows, april, may)["warnings"]] == ["period_mismatch"]
    assert run(rows, rows, april, april)["warnings"] == []
    assert run(rows, rows, april, None)["warnings"] == []  # only one side declares a period: nothing to compare
    assert run(rows, rows)["warnings"] == []


@pytest.mark.parametrize("p1, p2, warns", [
    (("2026-04-01", "2026-04-30"), ("2026-04-02", "2026-05-01"), False),  # starts and ends within 3 days of each other
    (("2026-04-01", "2026-04-30"), ("2026-04-05", "2026-04-30"), True),  # starts 4 days apart
    (("2026-04-01", "2026-04-30"), ("2026-04-01", "2026-05-04"), True),  # ends 4 days apart
    (("2026-04-01", "2026-04-30"), ("2026-04-30", "2026-05-30"), True),  # touching but not matching
    (("2026-04-01", "2026-04-30"), ("2026-05-01", "2026-05-31"), True),  # no overlap
    (("2026-04-01", "2026-06-30"), ("2026-04-01", "2026-04-30"), True),  # one inside the other
])
def test_period_rule_is_three_days_on_each_end(p1, p2, warns):
    period = lambda p: {"from": p[0], "to": p[1]}
    got = run([], [], period(p1), period(p2))["warnings"]
    assert bool(got) is warns and all(w["code"] == "period_mismatch" for w in got)


def test_rows_outside_their_declared_period_warn_once_even_with_equal_periods():
    april = {"from": "2026-04-01", "to": "2026-04-30"}
    out = run([row("2026-03-15", 5)], [row("2026-04-10", 5)], april, april)["warnings"]
    assert [w["code"] for w in out] == ["period_mismatch"]
    assert run([row("2026-04-30", 5), row("2026-05-02", 5)], [], april, april)["warnings"] == []  # within 3 days of the end
    both = run([row("2026-03-15", 5)], [row("2026-04-10", 5)], april, {"from": "2026-05-01", "to": "2026-05-31"})["warnings"]
    assert [w["code"] for w in both] == ["period_mismatch"]  # one warning, however many reasons
    assert run([row("2026-03-15", 5)], [], april, None)["warnings"][0]["code"] == "period_mismatch"  # one side's period is enough here
    assert run([row("28 Mar", 5)], [], april, None)["warnings"][0]["code"] == "unreadable_rows"  # unreadable dates are not "outside"


# ---- multiplicity, order, determinism ----------------------------------------------------------------------------------

def test_multiplicity_three_against_two():
    r = run([row("01/04/2026", "500.00", "a"), row("01/04/2026", "500.00", "b"), row("01/04/2026", "500.00", "c")],
            [row("01/04/2026", "500.00", "a"), row("01/04/2026", "500.00", "c")])
    assert len(r["matched"]) == 2 and len(r["only_in_1"]) == 1 and r["only_in_2"] == [] and r["amount_differs"] == []
    assert r["only_in_1"][0]["narration"] == "b"  # the one nothing resembles is the one left over
    assert [(p["ledger_1"]["narration"], p["ledger_2"]["narration"]) for p in r["matched"]] == [("a", "a"), ("c", "c")]


def test_multiplicity_pairs_by_narration_similarity_then_order():
    r = run([row("01/04/2026", 10, "Zeta"), row("01/04/2026", 10, "Alpha")], [row("01/04/2026", 10, "alpha ")])
    assert [p["ledger_1"]["narration"] for p in r["matched"]] == ["Alpha"] and r["only_in_1"][0]["narration"] == "Zeta"
    same = run([row("01/04/2026", 10, "x"), row("01/04/2026", 10, "x")], [row("01/04/2026", 10, "x")])
    assert same["only_in_1"][0]["date"] == "01/04/2026" and len(same["matched"]) == 1  # equal narrations: the first row pairs first


def test_output_is_in_ledger_order_and_repeatable():
    rows_1 = [row(f"{d:02d}/04/2026", d, f"n{d}") for d in (9, 3, 7, 1)]
    rows_2 = [row(f"{d:02d}/04/2026", d, f"n{d}") for d in (1, 7, 3, 9)] + [row("20/04/2026", 1)]
    first = run(rows_1, rows_2)
    assert [p["ledger_1"]["amount"] for p in first["matched"]] == [9, 3, 7, 1]  # the order of ledger 1
    assert first == run(rows_1, rows_2) == run(list(rows_1), list(rows_2))
    assert run([row("01/04/2026", 5, "x")] * 3, [row("01/04/2026", 5, "x")] * 2) == run([row("01/04/2026", 5, "x")] * 3, [row("01/04/2026", 5, "x")] * 2)


def test_amount_formats_match_across_ledgers():
    r = run([row("01/04/2026", "(980.50)"), row("02/04/2026", "2,13,530.00"), row("03/04/2026", "0.1"), row("04/04/2026", "-5.00")],
            [row("01/04/2026", "-980.50"), row("02/04/2026", 213530), row("03/04/2026", "0.10"), row("04/04/2026", "5.00 Dr")])
    assert len(r["matched"]) == 4


def test_decimal_exactness_in_the_buckets():
    r = run([row("01/04/2026", "0.30")], [row("01/04/2026", 0.1 + 0.2)])  # 0.30000000000000004 is not 0.30
    assert r["matched"] == [] and len(r["amount_differs"]) == 0 and len(r["only_in_1"]) == 1  # no narrations: not the same entry
    assert len(run([row("01/04/2026", 0.1 + 0.2)], [row("01/04/2026", "0.30000000000000004")])["matched"]) == 1


def test_debit_credit_rows_match_signed_amounts():
    r = run([{"date": "01/04/2026", "debit": "1,000.00", "credit": ""}, {"date": "02/04/2026", "debit": "", "credit": "2,500.00"}],
            [row("01/04/2026", "(1,000.00)"), row("02/04/2026", "2500")])
    assert len(r["matched"]) == 2


# ---- amount_differs ----------------------------------------------------------------------------------------------------

def test_amount_differs_needs_same_date_and_same_narration():
    r = run([row("01/04/2026", 100, "Bank charges"), row("02/04/2026", 100, "Rent")], [row("01/04/2026", 90, "  BANK   CHARGES"), row("02/04/2026", 90, "Salary")])
    assert [(p["ledger_1"]["amount"], p["ledger_2"]["amount"]) for p in r["amount_differs"]] == [(100, 90)]
    assert [x["narration"] for x in r["only_in_1"]] == ["Rent"] and [x["narration"] for x in r["only_in_2"]] == ["Salary"]


def test_narration_alone_is_not_the_key():
    r = run([row("01/04/2026", 100, "Rent paid to landlord")], [row("01/04/2026", 100, "Completely different words")])
    assert len(r["matched"]) == 1  # same date and amount: matched whatever the narration says
    none = run([row("01/04/2026", 100, "Rent")], [row("02/04/2026", 100, "Rent")])
    assert none["matched"] == [] and none["amount_differs"] == [] and len(none["only_in_1"]) == len(none["only_in_2"]) == 1


def test_empty_narrations_are_not_evidence_of_the_same_entry():
    r = run([row("01/04/2026", 100)], [row("01/04/2026", 90)])
    assert r["amount_differs"] == [] and len(r["only_in_1"]) == len(r["only_in_2"]) == 1


def test_narration_comparison_is_nfc_and_case_folded():
    composed, decomposed = "Caf\u00e9 Bill", "CAFE\u0301 bill"
    assert len(run([row("01/04/2026", 5, composed)], [row("01/04/2026", 6, decomposed)])["amount_differs"]) == 1


# ---- unreadable and ambiguous rows -------------------------------------------------------------------------------------

def test_ambiguous_or_unreadable_dates_never_match_and_keep_their_raw_text():
    one = [row("28 Apr", 100, "x"), row("04/13/2026", 50, "y"), row("01/04/2026", 7, "ok")]
    r = run(one, [row("28 Apr", 100, "x"), row("04/13/2026", 50, "y"), row("01/04/2026", 7, "ok")])
    assert len(r["matched"]) == 1 and r["amount_differs"] == []
    assert [x["date"] for x in r["only_in_1"]] == ["28 Apr", "04/13/2026"] and [x["date"] for x in r["only_in_2"]] == ["28 Apr", "04/13/2026"]
    assert all(x["date_iso"] is None for x in r["only_in_1"])
    assert [w["code"] for w in r["warnings"]] == ["unreadable_rows"]
    assert "4" in r["warnings"][0]["message"] and "28 Apr" not in r["warnings"][0]["message"]  # a count, never content


def test_unreadable_or_missing_amounts_never_match_or_differ():
    r = run([row("01/04/2026", "abc", "x"), {"date": "02/04/2026", "narration": "y"}], [row("01/04/2026", "abc", "x"), {"date": "02/04/2026", "narration": "y"}])
    assert r["matched"] == [] and r["amount_differs"] == [] and len(r["only_in_1"]) == 2 and len(r["only_in_2"]) == 2


# ---- verbatim text, ceilings -------------------------------------------------------------------------------------------

def test_gujarati_and_hindi_narrations_come_back_verbatim():
    guj, hin = "\u0aad\u0abe\u0aa1\u0ac1 \u0a9a\u0ac2\u0a95\u0ab5\u0acd\u0aaf\u0ac1\u0a82", "\u0935\u0947\u0924\u0928 \u091c\u092e\u093e"
    r = run([row("01/04/2026", 100, guj), row("02/04/2026", 5, hin)], [row("01/04/2026", 100, guj)])
    assert r["matched"][0]["ledger_1"]["narration"] == guj and r["only_in_1"][0]["narration"] == hin


def test_too_many_rows_is_a_non_retryable_error(monkeypatch):
    monkeypatch.setattr(service, "MAX_ROWS", 3)
    with pytest.raises(CompareError) as e:
        run([row("01/04/2026", 1)] * 4, [])
    assert e.value.code == "too_many_rows" and e.value.status == 422
    run([row("01/04/2026", 1)] * 3, [row("01/04/2026", 1)] * 3)  # at the ceiling is fine


def test_a_big_group_of_identical_rows_stays_fast():
    n = 5000
    r = run([row("01/04/2026", 5, f"n{i}") for i in range(n)], [row("01/04/2026", 5, f"m{i}") for i in range(n)])
    assert len(r["matched"]) == n
