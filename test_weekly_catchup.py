"""সাপ্তাহিক ক্যাচ-আপ নিয়ম: সপ্তাহ মিস হলে পরের বার তত পয়েন্ট (মিস+১) কিনলে ঠিক হয়ে যাবে,
না হলে লাল থাকবে, আর ৯০ দিনেও না হলে পুরো আইডি ব্লক হয়ে যাবে (আগের নিয়মে)।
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


def test_on_time_weekly_buying_stays_green():
    e = base()
    t = T0
    for _ in range(5):
        e.buy(f'o{t}', 'A', 1, t)
        e.advance(t + timedelta(hours=73))
        t += timedelta(days=6)   # প্রতি ৬ দিনে কেনে, কখনো দেরি হয় না
    assert e.status('A', t.date()) == 'green'


def test_one_missed_week_needs_2_points_to_fix():
    e = base()
    e.buy('o1', 'A', 1, T0)
    e.advance(T0 + timedelta(hours=73))
    au = e.m['A'].active_until               # এটাই "কভার আছে এই দিন পর্যন্ত"
    assert e.status('A', au) in ('green', 'yellow')
    # কভার শেষ হওয়ার পরের দিন, কোনো কেনাকাটা নেই, তাই লাল
    late1 = au + timedelta(days=2)
    assert e.status('A', late1) == 'red'
    # এই দেরি-সপ্তাহে মাত্র ১ পয়েন্ট কিনলে এখনো ঠিক হবে না (লাগবে ২)
    t1 = datetime.combine(late1, T0.time())
    e.buy('o2', 'A', 1, t1)
    e.advance(t1 + timedelta(hours=73))
    assert e.status('A', e.orders['o2']['confirm_at'].date() + timedelta(days=1)) == 'red'
    # আরো ১ পয়েন্ট কিনলে মোট ২ হয়ে ঠিক হয়ে যাবে
    t2 = t1 + timedelta(days=1)
    e.buy('o3', 'A', 1, t2)
    e.advance(t2 + timedelta(hours=73))
    assert e.status('A', e.orders['o3']['confirm_at'].date() + timedelta(days=1)) == 'green'


def test_one_shot_two_point_purchase_fixes_missed_week():
    e = base()
    e.buy('o1', 'A', 1, T0)
    e.advance(T0 + timedelta(hours=73))
    au = e.m['A'].active_until
    t1 = datetime.combine(au + timedelta(days=2), T0.time())   # দেরি-সপ্তাহের ভেতরে, একসাথে ২ পয়েন্ট
    e.buy('o2', 'A', 2, t1)
    e.advance(t1 + timedelta(hours=73))
    assert e.status('A', e.orders['o2']['confirm_at'].date() + timedelta(days=1)) == 'green'


def test_two_missed_weeks_needs_3_points():
    e = base()
    e.buy('o1', 'A', 1, T0)
    e.advance(T0 + timedelta(hours=73))
    au = e.m['A'].active_until
    t1 = datetime.combine(au + timedelta(days=9), T0.time())   # দুই সপ্তাহ মিস, এখন তৃতীয় সপ্তাহ
    e.buy('o2', 'A', 2, t1)        # মাত্র ২, যথেষ্ট না (লাগবে ৩)
    e.advance(t1 + timedelta(hours=73))
    assert e.status('A', e.orders['o2']['confirm_at'].date() + timedelta(days=1)) == 'red'
    t2 = t1 + timedelta(days=1)
    e.buy('o3', 'A', 1, t2)        # মোট ৩ হলো, এখন ঠিক
    e.advance(t2 + timedelta(hours=73))
    assert e.status('A', e.orders['o3']['confirm_at'].date() + timedelta(days=1)) == 'green'


def test_never_catching_up_still_blocks_after_90_days():
    e = base()
    e.buy('o1', 'A', 1, T0)
    e.advance(T0 + timedelta(hours=73))
    au = e.m['A'].active_until
    today = au + timedelta(days=95)
    assert e.status('A', today) == 'blocked'
    assert e.withdrawable('A', today) == D(0)
