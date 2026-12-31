"""PlansPolicy without HTTP: trial cap, packs, annual plan, reservation and consumption, grants, config checks.
All numbers below are made up for the tests."""
import json
import sqlite3
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from modules.policy_plans.service import (ConfigError, GrantConflict, PlansConfig, PlansPolicy, UnknownPlan, check_public_config,
                                          load_config, public_plans)

NOW = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
CONFIG = {"trial_pages": 10, "currency": "INR",
          "packs": [{"id": "small", "pages": 20, "price": 111}, {"id": "big", "pages": 50, "price": 222}],
          "annual": {"price": 333, "days": 30}}


def who(user="u1", client="c1"):
    return {"client_id": client, "user_id": user}


def make(tmp_path, **changes) -> PlansPolicy:
    return PlansPolicy(str(tmp_path / "plans.db"), PlansConfig(**{**CONFIG, **changes}))


@pytest.fixture
def policy(tmp_path):
    return make(tmp_path)


def allowed(policy, pages, at=NOW, user="u1"):
    return policy.authorize(who(user), "scan", pages, at)["allow"]


# ---- trial cap ------------------------------------------------------------------------------------------------------

def test_a_denial_says_how_many_pages_are_left(policy):
    assert policy.authorize(who(), "scan", 8, NOW)["allow"]  # the trial is 10 pages
    assert policy.authorize(who(), "scan", 3, NOW) == {"allow": False, "reason": "trial_exhausted", "limits": {"pages_left": 2}}
    assert policy.authorize(who(), "scan", 2, NOW)["allow"]
    assert policy.authorize(who(), "scan", None, NOW)["limits"] == {"pages_left": 0}


def test_trial_cap_denies_with_trial_exhausted_when_pages_do_not_fit(policy):
    assert allowed(policy, 6)
    denied = policy.authorize(who(), "scan", 5, NOW)
    assert denied["allow"] is False and denied["reason"] == "trial_exhausted"
    assert allowed(policy, 4)  # a refusal holds nothing
    assert policy.authorize(who(), "scan", 1, NOW)["reason"] == "trial_exhausted"


def test_allowed_scan_is_limited_to_the_pages_it_reserved(policy):
    assert policy.authorize(who(), "scan", 6, NOW) == {"allow": True, "reason": None, "limits": {"max_pages": 6}}


def test_unknown_page_count_is_allowed_while_balance_is_left_and_bounded_by_it(policy):
    assert policy.authorize(who(), "scan", None, NOW) == {"allow": True, "reason": None, "limits": {"max_pages": 10}}
    assert allowed(policy, 9)  # the unknown count only held one page
    assert policy.authorize(who(), "scan", None, NOW)["reason"] == "trial_exhausted"


def test_zero_trial_pages_denies_everything_until_a_grant(tmp_path):
    policy = make(tmp_path, trial_pages=0)
    assert policy.authorize(who(), "scan", None, NOW)["reason"] == "trial_exhausted"
    policy.grant("c1", "u1", "pack", "small", None, NOW)
    assert allowed(policy, 20)


def test_other_actions_are_free_and_hold_nothing(policy):
    for action in ("export", "compare"):
        assert policy.authorize(who(), action, None, NOW) == {"allow": True, "reason": None, "limits": {}}
    assert allowed(policy, 10)


def test_users_and_tenants_have_separate_balances(policy):
    assert allowed(policy, 10)
    assert not allowed(policy, 1)
    assert allowed(policy, 10, user="u2")
    assert policy.authorize(who(client="c2"), "scan", 10, NOW)["allow"] is True


# ---- packs ----------------------------------------------------------------------------------------------------------

def test_pack_adds_pages_to_the_balance(policy):
    assert allowed(policy, 10) and not allowed(policy, 1)
    policy.grant("c1", "u1", "pack", "small", None, NOW)
    assert allowed(policy, 20)
    assert not allowed(policy, 1)


def test_packs_accumulate(policy):
    policy.grant("c1", "u1", "pack", "small", None, NOW)
    policy.grant("c1", "u1", "pack", "big", None, NOW)
    assert policy.balance("c1", "u1", NOW) == {"trial_pages_left": 10, "pages_left": 70}


def test_balance_spends_trial_pages_first_then_pack_pages(policy):
    policy.grant("c1", "u1", "pack", "small", None, NOW)
    policy.usage(who(), "scan", 13, "j1", NOW)
    assert policy.balance("c1", "u1", NOW) == {"trial_pages_left": 0, "pages_left": 17}


def test_pack_pages_are_fixed_when_granted(tmp_path):
    path = str(tmp_path / "plans.db")
    PlansPolicy(path, PlansConfig(**CONFIG)).grant("c1", "u1", "pack", "small", None, NOW)
    bigger = {**CONFIG, "packs": [{"id": "small", "pages": 999, "price": 111}]}
    assert PlansPolicy(path, PlansConfig(**bigger)).balance("c1", "u1", NOW)["pages_left"] == 20  # config change is not retroactive


# ---- annual plan ----------------------------------------------------------------------------------------------------

def test_annual_plan_removes_the_cap_until_it_expires(policy):
    assert allowed(policy, 10) and not allowed(policy, 1)
    policy.grant("c1", "u1", "annual", None, None, NOW)
    assert policy.authorize(who(), "scan", 5000, NOW) == {"allow": True, "reason": None, "limits": {}}
    assert policy.authorize(who(), "scan", None, NOW)["limits"] == {}


def test_annual_expiry_boundary_with_an_injected_clock(policy):
    policy.grant("c1", "u1", "annual", None, None, NOW)
    until = NOW + timedelta(days=30)
    assert allowed(policy, 100, at=until - timedelta(microseconds=1))
    assert not allowed(policy, 100, at=until)  # the instant it ends, the cap is back
    assert policy.balance("c1", "u1", until - timedelta(seconds=1))["annual_until"] == until.isoformat()
    assert "annual_until" not in policy.balance("c1", "u1", until)


def test_buying_annual_again_extends_from_the_current_end(policy):
    policy.grant("c1", "u1", "annual", None, None, NOW)
    policy.grant("c1", "u1", "annual", None, None, NOW + timedelta(days=10))
    assert allowed(policy, 100, at=NOW + timedelta(days=59))
    assert not allowed(policy, 100, at=NOW + timedelta(days=60))


def test_annual_usage_does_not_spend_the_pack_balance(policy):
    policy.grant("c1", "u1", "pack", "small", None, NOW)
    policy.grant("c1", "u1", "annual", None, None, NOW)
    policy.usage(who(), "scan", 500, "j1", NOW + timedelta(days=1))
    after = NOW + timedelta(days=31)
    assert policy.balance("c1", "u1", after) == {"trial_pages_left": 10, "pages_left": 20}


def test_annual_without_configuration_is_refused(tmp_path):
    policy = make(tmp_path, annual=None)
    with pytest.raises(UnknownPlan, match="annual"):
        policy.grant("c1", "u1", "annual", None, None, NOW)


# ---- reservation and consumption --------------------------------------------------------------------------------------

@pytest.mark.parametrize("pages,expected", [(1, 10), (3, 3)])
def test_a_burst_of_authorizations_cannot_spend_more_than_the_balance(tmp_path, pages, expected):
    policy = make(tmp_path)
    answers = []
    threads = [threading.Thread(target=lambda: answers.append(allowed(policy, pages))) for _ in range(24)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert answers.count(True) == expected


def test_usage_turns_the_hold_into_consumption(policy):
    policy.authorize(who(), "scan", 6, NOW)
    assert policy.balance("c1", "u1", NOW)["trial_pages_left"] == 4  # held
    policy.usage(who(), "scan", 5, "j1", NOW)
    assert policy.balance("c1", "u1", NOW)["trial_pages_left"] == 5  # 5 used, the hold of 6 released
    assert allowed(policy, 5) and not allowed(policy, 1)


def test_usage_is_recorded_once_per_job_id(policy):
    policy.authorize(who(), "scan", 3, NOW)
    for _ in range(3):  # a replay, for example a retried HTTP call
        policy.usage(who(), "scan", 3, "j1", NOW)
    assert policy.balance("c1", "u1", NOW)["trial_pages_left"] == 7


def test_a_failed_job_reports_zero_pages_and_gets_its_hold_back(policy):
    policy.authorize(who(), "scan", 8, NOW)
    assert not allowed(policy, 3)
    policy.usage(who(), "scan", 0, "j-failed", NOW)
    assert policy.balance("c1", "u1", NOW)["trial_pages_left"] == 10
    policy.usage(who(), "scan", 0, "j-failed", NOW)  # replay releases nothing more
    policy.authorize(who(), "scan", 4, NOW)
    policy.usage(who(), "scan", 0, "j-failed", NOW)
    assert policy.balance("c1", "u1", NOW)["trial_pages_left"] == 6


def test_a_hold_nobody_reported_on_expires(tmp_path):
    policy = make(tmp_path, hold_minutes=30)
    policy.authorize(who(), "scan", 10, NOW)
    assert not allowed(policy, 1, at=NOW + timedelta(minutes=29))
    assert allowed(policy, 10, at=NOW + timedelta(minutes=30))


def test_usage_for_other_actions_changes_nothing(policy):
    policy.usage(who(), "export", 40, "j1", NOW)
    assert policy.balance("c1", "u1", NOW)["trial_pages_left"] == 10


def test_state_survives_a_restart(tmp_path):
    path = str(tmp_path / "plans.db")
    first = PlansPolicy(path, PlansConfig(**CONFIG))
    first.grant("c1", "u1", "pack", "small", "g1", NOW)
    first.authorize(who(), "scan", 10, NOW)
    first.usage(who(), "scan", 10, "j1", NOW)
    again = PlansPolicy(path, PlansConfig(**CONFIG))
    assert again.balance("c1", "u1", NOW) == {"trial_pages_left": 0, "pages_left": 20}


def test_sql_is_parameterised(policy):
    evil = {"client_id": "c'); DROP TABLE grants; --", "user_id": "u'); DROP TABLE usage; --"}
    assert policy.authorize(evil, "scan", 5, NOW)["allow"] is True
    policy.grant(evil["client_id"], evil["user_id"], "pack", "small", "g'); --", NOW)
    policy.usage(evil, "scan", 5, "j'); --", NOW)
    assert policy.balance(evil["client_id"], evil["user_id"], NOW) == {"trial_pages_left": 5, "pages_left": 20}


# ---- grants ---------------------------------------------------------------------------------------------------------

def test_grant_is_idempotent_by_grant_id(policy):
    first = policy.grant("c1", "u1", "pack", "small", "order-1", NOW)
    again = policy.grant("c1", "u1", "pack", "small", "order-1", NOW + timedelta(hours=1))
    assert first["replayed"] is False and again["replayed"] is True
    assert policy.balance("c1", "u1", NOW)["pages_left"] == 20  # credited once


def test_the_same_grant_id_for_something_else_is_a_conflict(policy):
    policy.grant("c1", "u1", "pack", "small", "order-1", NOW)
    for other in (("c1", "u2", "pack", "small"), ("c1", "u1", "pack", "big"), ("c1", "u1", "annual", None)):
        with pytest.raises(GrantConflict):
            policy.grant(*other[:4], "order-1", NOW)


def test_grants_without_an_id_are_each_applied(policy):
    policy.grant("c1", "u1", "pack", "small", None, NOW)
    policy.grant("c1", "u1", "pack", "small", None, NOW)
    assert policy.balance("c1", "u1", NOW)["pages_left"] == 40


def test_unknown_pack_is_refused_and_credits_nothing(policy):
    with pytest.raises(UnknownPlan, match="nope"):
        policy.grant("c1", "u1", "pack", "nope", None, NOW)
    assert "pages_left" not in policy.balance("c1", "u1", NOW)


def test_concurrent_replays_of_one_grant_credit_once(policy):
    threads = [threading.Thread(target=lambda: policy.grant("c1", "u1", "pack", "small", "order-9", NOW)) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert policy.balance("c1", "u1", NOW)["pages_left"] == 20


def test_the_grant_audit_row_holds_no_document_content(policy, tmp_path):
    policy.grant("c1", "u1", "pack", "small", "order-1", NOW)
    with sqlite3.connect(tmp_path / "plans.db") as db:
        cols = [c[1] for c in db.execute("PRAGMA table_info(grants)")]
        row = db.execute("SELECT * FROM grants").fetchone()
    assert cols == ["grant_id", "client_id", "user_id", "kind", "pack_id", "pages", "annual_until", "at"]
    assert row[:6] == ("order-1", "c1", "u1", "pack", "small", 20)


# ---- balance --------------------------------------------------------------------------------------------------------

def test_balance_of_a_user_with_nothing_but_the_trial(policy):
    assert policy.balance("c1", "u1", NOW) == {"trial_pages_left": 10}


def test_balance_without_a_trial_or_grants_is_empty(tmp_path):
    assert make(tmp_path, trial_pages=0).balance("c1", "u1", NOW) == {}


# ---- config ---------------------------------------------------------------------------------------------------------

def load_config_from(data: dict):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "plans.yaml"
        path.write_text(yaml.safe_dump(data), encoding="utf-8")
        return load_config(str(path))


def bad(**changes) -> str:
    with pytest.raises(ConfigError) as e:
        load_config_from({**CONFIG, **changes})
    return str(e.value)


def test_a_good_config_loads():
    cfg = load_config_from(CONFIG)
    assert cfg.trial_pages == 10 and [p.id for p in cfg.packs] == ["small", "big"] and cfg.annual.days == 30


def test_negative_pages_are_refused_with_a_clear_error():
    assert "trial_pages" in bad(trial_pages=-1)
    assert "packs.0.pages" in bad(packs=[{"id": "x", "pages": -5, "price": 1}])
    assert "packs.0.pages" in bad(packs=[{"id": "x", "pages": 0, "price": 1}])


def test_duplicate_pack_ids_are_refused():
    assert "duplicate" in bad(packs=[{"id": "x", "pages": 5, "price": 1}, {"id": "x", "pages": 9, "price": 2}])


@pytest.mark.parametrize("price", ["cheap", "100", None, True, -1, float("nan"), float("inf")])
def test_a_price_that_is_not_a_non_negative_number_is_refused(price):
    assert "price" in bad(packs=[{"id": "x", "pages": 5, "price": price}])
    assert "annual.price" in bad(annual={"price": price, "days": 30})


def test_other_config_mistakes_are_refused():
    assert "trial_pages" in bad(trial_pages="ten")
    assert "annual.days" in bad(annual={"price": 1, "days": 0})
    assert "trial_page" in bad(trial_page=5)  # a typo is not silently ignored
    assert "pack" in bad(packs=[{"id": "has space", "pages": 5, "price": 1}])
    assert "currency" in bad(currency="rupees")


def test_missing_trial_pages_missing_file_and_non_mapping_are_refused(tmp_path):
    with pytest.raises(ConfigError, match="trial_pages"):  # required: a typo must not silently mean "no trial"
        load_config_from({"packs": []})
    with pytest.raises(ConfigError, match="not found"):
        load_config(str(tmp_path / "missing.yaml"))
    (tmp_path / "list.yaml").write_text("- 1\n- 2\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="mapping"):
        load_config(str(tmp_path / "list.yaml"))
    (tmp_path / "broken.yaml").write_text("trial_pages: [\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="YAML"):
        load_config(str(tmp_path / "broken.yaml"))


def test_the_shipped_example_config_loads_and_says_its_numbers_are_samples():
    path = Path(__file__).resolve().parents[1] / "plans.example.yaml"
    cfg = load_config(str(path))
    assert public_plans(cfg)["packs"] and cfg.annual
    assert "NOT REAL PRICES" in path.read_text(encoding="utf-8")


def test_the_error_does_not_echo_values(tmp_path):
    assert "SECRET-VALUE" not in bad(packs=[{"id": "x", "pages": 5, "price": "SECRET-VALUE"}])


# ---- the plans block of /public-config -------------------------------------------------------------------------------

def test_public_plans_has_prices_from_the_config_and_no_trial_or_days():
    assert public_plans(PlansConfig(**CONFIG)) == {
        "currency": "INR", "packs": [{"id": "small", "pages": 20, "price": 111}, {"id": "big", "pages": 50, "price": 222}],
        "annual": {"price": 333}}


def test_public_plans_is_absent_when_nothing_is_for_sale():
    assert public_plans(PlansConfig(trial_pages=5, currency="INR")) is None


def test_check_public_config_accepts_the_matching_block_and_names_the_mismatch(tmp_path):
    cfg = PlansConfig(**CONFIG)
    path = tmp_path / "public-config.json"
    path.write_text(json.dumps({"brand": {"name": "X"}, "plans": public_plans(cfg)}), encoding="utf-8")
    check_public_config(cfg, str(path))
    path.write_text(json.dumps({"plans": {**public_plans(cfg), "annual": {"price": 1}}}), encoding="utf-8")
    with pytest.raises(ConfigError, match="plans"):
        check_public_config(cfg, str(path))
    path.write_text(json.dumps({"brand": {"name": "X"}}), encoding="utf-8")
    with pytest.raises(ConfigError, match="plans"):
        check_public_config(cfg, str(path))
    check_public_config(PlansConfig(trial_pages=5), str(path))  # nothing for sale, nothing published
