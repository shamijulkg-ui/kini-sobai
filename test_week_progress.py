"""সাপ্তাহিক পয়েন্ট-গ্যাপ (week_progress): এই সপ্তাহে কত পয়েন্ট দরকার, কত কেনা হয়েছে, কত বাকি —
সদস্যকে স্পষ্ট সংখ্যা দেখানোর জন্য (হোম/টিম পেজ ও নোটিফিকেশনে)।
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from engine import Engine, Config

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    e = Engine(Config(depth=3))
    e.join('C', company=True)
    e.join('M0', 'C')
    e.join('A', 'M0')
    return e


def test_never_bought_needs_1_point_gap_1():
    e = base()
    wp = e.week_progress('A', T0.date())
    assert wp == dict(required=D(1), bought=D(0), gap=D(1))


def test_green_member_with_point_this_week_has_no_gap():
    e = base()
    e.buy('o1', 'A', 1, T0)
    e.advance(T0 + timedelta(hours=73))
    today = e.orders['o1']['confirm_at'].date()
    wp = e.week_progress('A', today)
    assert wp['gap'] == D(0)
    assert wp['bought'] >= D(1)


def test_red_member_needs_missed_weeks_plus_1():
    e = base()
    e.buy('o1', 'A', 1, T0)
    e.advance(T0 + timedelta(hours=73))
    au = e.m['A'].active_until
    late = au + timedelta(days=2)
    assert e.status('A', late) == 'red'
    wp = e.week_progress('A', late)
    assert wp == dict(required=D(2), bought=D(0), gap=D(2))


def test_blocked_member_shows_gap_against_catchup_cap():
    e = base()
    e.buy('o1', 'A', 1, T0)
    e.advance(T0 + timedelta(hours=73))
    au = e.m['A'].active_until
    today = au + timedelta(days=95)
    assert e.status('A', today) == 'blocked'
    cap = e.cfg.catchup_cap()
    assert cap == 13
    wp = e.week_progress('A', today)
    assert wp == dict(required=D(cap), bought=D(0), gap=D(cap))


def test_red_required_caps_at_catchup_cap_before_blocking():
    e = base()
    e.buy('o1', 'A', 1, T0)
    e.advance(T0 + timedelta(hours=73))
    au = e.m['A'].active_until
    today = au + timedelta(days=90)   # ব্লক হওয়ার ঠিক আগের শেষ দিন, এখনো লাল
    assert e.status('A', today) == 'red'
    wp = e.week_progress('A', today)
    assert wp['required'] == D(e.cfg.catchup_cap())


def test_company_id_has_no_week_progress():
    e = base()
    assert e.week_progress('C', T0.date()) is None


def test_status_notification_includes_exact_gap_numbers():
    e = base()
    e.buy('o1', 'A', 1, T0)
    e.advance(T0 + timedelta(hours=73))
    au = e.m['A'].active_until
    late = au + timedelta(days=2)
    e.advance(datetime.combine(late, T0.time()))
    notes = [n for n in e.notifications_for('A') if n['kind'] == 'status_red']
    assert notes
    assert 'দরকার 2 পয়েন্টের কেনাকাটা' in notes[0]['text']
    assert 'বাকি 2 পয়েন্টের' in notes[0]['text']
