"""s.apply_reactivate(): ব্লকড আইডির মেম্বার-মুখী 'আবেদন করো' সার্ভিস-লেয়ার ফাংশন।
"""
import sys, os, tempfile; sys.path.insert(0, '.')
from datetime import datetime, timedelta
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def build():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    return s


def test_cannot_apply_when_not_blocked():
    s = build()
    try:
        s.apply_reactivate(T0, 'A')
        assert False
    except ValueError as e:
        assert 'ব্লকড নয়' in str(e)


def test_apply_fails_with_exact_gap_when_not_enough_points():
    s = build()
    blocked_day = T0 + timedelta(days=95)
    s.advance(blocked_day)   # বাস্তবে প্রতিটা রিকোয়েস্টেই এটা হয় (before_request), ব্লক-ফ্ল্যাগ সেট করে দেয়
    assert s._eng().status('A', blocked_day.date()) == 'blocked'
    cap = s._eng().cfg.catchup_cap()
    buy_time = blocked_day + timedelta(days=1)
    s.buy(buy_time, 'o1', 'A', cap - 1)
    s.advance(buy_time + timedelta(hours=73))
    today = buy_time + timedelta(days=4)
    try:
        s.apply_reactivate(today, 'A')
        assert False
    except ValueError as e:
        assert 'এখনো 1 পয়েন্টের কেনাকাটা কম আছে' in str(e)


def test_apply_succeeds_once_cap_points_bought():
    s = build()
    blocked_day = T0 + timedelta(days=95)
    s.advance(blocked_day)
    assert s._eng().status('A', blocked_day.date()) == 'blocked'
    cap = s._eng().cfg.catchup_cap()
    buy_time = blocked_day + timedelta(days=1)
    s.buy(buy_time, 'o1', 'A', cap)
    s.advance(buy_time + timedelta(hours=73))
    today = buy_time + timedelta(days=4)
    s.apply_reactivate(today, 'A')
    assert s._eng().status('A', today.date()) == 'green'


def test_reactivation_log_records_for_admin_visibility():
    s = build()
    blocked_day = T0 + timedelta(days=95)
    s.advance(blocked_day)
    cap = s._eng().cfg.catchup_cap()
    buy_time = blocked_day + timedelta(days=1)
    s.buy(buy_time, 'o1', 'A', cap)
    s.advance(buy_time + timedelta(hours=73))
    today = buy_time + timedelta(days=4)
    assert s.reactivation_log() == []
    s.apply_reactivate(today, 'A')
    log = s.reactivation_log()
    assert len(log) == 1
    assert log[0]['mid'] == 'A'
    assert log[0]['day'] == today.date().isoformat()
