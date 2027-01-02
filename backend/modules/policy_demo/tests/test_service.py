"""DemoPolicy without HTTP: 10 lifetime scans per user, 5 pages each, 10 scans per IP per day."""
import threading
from datetime import datetime, timedelta, timezone

import pytest

from modules.policy_demo.service import DemoPolicy

NOW = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)


def who(user="u1", ip="203.0.113.7", client="demo"):
    return {"client_id": client, "user_id": user, "ip": ip}


@pytest.fixture
def policy(tmp_path):
    return DemoPolicy(str(tmp_path / "policy.db"))


def test_ten_lifetime_scans_then_trial_exhausted(policy):
    for day in range(10):
        assert policy.authorize(who(), "scan", None, NOW + timedelta(days=day))["allow"] is True
    eleventh = policy.authorize(who(), "scan", None, NOW + timedelta(days=30))
    assert eleventh == {"allow": False, "reason": "trial_exhausted", "limits": {"max_pages": 5}}


def test_export_is_allowed_with_a_row_cap_and_a_watermark(tmp_path):
    answer = DemoPolicy(str(tmp_path / "p.db")).authorize(who(), "export", None, NOW)
    assert answer["allow"] is True and answer["limits"]["max_rows"] == 100
    assert isinstance(answer["limits"]["watermark"], str) and "100" in answer["limits"]["watermark"]
    assert DemoPolicy(str(tmp_path / "q.db"), export_max_rows=5).authorize(who(), "export", None, NOW)["limits"]["max_rows"] == 5
    assert DemoPolicy(str(tmp_path / "q.db")).authorize(who(), "compare", None, NOW) == {"allow": True, "reason": None, "limits": {}}


def test_allowed_scan_reports_the_page_limit(policy):
    assert policy.authorize(who(), "scan", None, NOW) == {"allow": True, "reason": None, "limits": {"max_pages": 5}}


def test_page_limit_5(policy):
    assert policy.authorize(who(), "scan", 5, NOW)["allow"] is True
    over = policy.authorize(who("u2"), "scan", 6, NOW)
    assert over["allow"] is False and over["reason"] == "page_limit"
    assert policy.authorize(who("u2"), "scan", 1, NOW)["allow"] is True  # a refused upload costs no scan


def test_ten_scans_per_ip_per_day(policy):
    for i in range(10):
        assert policy.authorize(who(f"p{i}"), "scan", None, NOW)["allow"] is True
    assert policy.authorize(who("u3"), "scan", None, NOW)["reason"] == "trial_exhausted"
    assert policy.authorize(who("u3", ip="198.51.100.1"), "scan", None, NOW)["allow"] is True  # another IP
    assert policy.authorize(who("u3"), "scan", None, NOW + timedelta(days=1))["allow"] is True  # the next UTC day


def test_users_are_counted_per_tenant(policy):
    for _ in range(2):
        policy.authorize(who(ip="1.1.1.1"), "scan", None, NOW)
    assert policy.authorize(who(client="other", ip="2.2.2.2"), "scan", None, NOW)["allow"] is True


def test_other_actions_are_allowed_and_not_counted(policy):
    for _ in range(12):
        assert policy.authorize(who(), "export", None, NOW)["allow"] is True
    assert policy.authorize(who(), "scan", None, NOW)["allow"] is True


def test_state_survives_a_restart(tmp_path):
    path = str(tmp_path / "policy.db")
    for _ in range(10):
        DemoPolicy(path).authorize(who(), "scan", None, NOW)
    assert DemoPolicy(path).authorize(who(), "scan", None, NOW)["reason"] == "trial_exhausted"


def test_concurrent_uploads_cannot_exceed_the_limit(policy):
    answers = []
    threads = [threading.Thread(target=lambda: answers.append(policy.authorize(who(), "scan", None, NOW)["allow"]))
               for _ in range(14)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert answers.count(True) == 10


def test_usage_is_recorded(policy):
    policy.usage(who(), "scan", 2, "job1", NOW)
    assert policy.pages_used(who()) == 2


def test_failed_job_refunds_scan_once(policy):
    assert policy.authorize(who(), "scan", None, NOW)["allow"] is True
    assert policy.balance(who())["scans_used"] == 1
    policy.usage(who(), "scan", 0, "failed-job-1", NOW)
    policy.usage(who(), "scan", 0, "failed-job-1", NOW)  # idempotent
    assert policy.balance(who())["scans_used"] == 0


def test_old_ip_addresses_are_cleared_on_next_utc_day(policy):
    assert policy.authorize(who(), "scan", None, NOW)["allow"] is True
    assert policy.authorize(who("u2"), "scan", None, NOW + timedelta(days=1))["allow"] is True
    with policy._db() as db:
        old_ips = db.execute("SELECT ip FROM scans WHERE user_id = 'u1'").fetchall()
    assert old_ips == [(None,)]
    assert policy.balance(who())["scans_used"] == 1


def test_sql_is_parameterised(policy):
    evil = who(user="x'); DROP TABLE scans; --", ip="'; DROP TABLE scans; --")
    for _ in range(10):
        assert policy.authorize(evil, "scan", None, NOW)["allow"] is True
    assert policy.authorize(evil, "scan", None, NOW)["reason"] == "trial_exhausted"
