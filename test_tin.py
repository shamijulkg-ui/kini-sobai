"""টিআইএন সতর্কতা: আয়ের সীমা বসানো থাকলে, টিআইএন না থাকলে ৮০% এ হলুদ, ৯৫% এ লাল (তোলা বন্ধ)।
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from engine import Engine, Config
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base_engine(**cfg_over):
    e = Engine(Config(depth=3, **cfg_over))
    e.join('C', company=True)
    e.join('M0', 'C')
    e.join('A', 'M0')
    return e


def test_no_warning_when_limit_not_set():
    e = base_engine()   # tin_limit ডিফল্ট None
    assert e.tin_status('A', T0.date()) == 'none'


def test_yellow_then_red_as_income_crosses_thresholds():
    e = base_engine(tin_limit=D(1000), tin_yellow_pct=80, tin_red_pct=95)
    e.buy('o1', 'A', 1, T0); e.advance(T0 + timedelta(hours=73))
    # এখনো আয় কম, 'none'
    assert e.tin_status('A', (T0 + timedelta(days=1)).date()) == 'none'
    # সরাসরি ব্যালেন্স বাড়িয়ে পরীক্ষা করা কঠিন, তাই রেফার কমিশন দিয়ে আয় বাড়াই
    e2 = Engine(Config(depth=3, tin_limit=D(10), tin_yellow_pct=80, tin_red_pct=95, referral_per_point=D(9)))
    e2.join('C', company=True); e2.join('M0', 'C'); e2.join('A', 'M0')
    e2.buy('o1', 'A', 1, T0); e2.advance(T0 + timedelta(hours=73))   # M0 রেফার কমিশন ৯ পাবে
    status = e2.tin_status('M0', (T0 + timedelta(days=1)).date())
    assert status in ('yellow', 'red')   # ৯/১০ = ৯০%, হলুদের (৮০%) ওপরে


def test_tin_red_blocks_withdraw_until_tin_given():
    e = Engine(Config(depth=3, tin_limit=D(10), tin_yellow_pct=80, tin_red_pct=90, referral_per_point=D(9)))
    e.join('C', company=True); e.join('M0', 'C'); e.join('A', 'M0')
    e.buy('oM', 'M0', 1, T0)      # M0 নিজেও কিনবে, যাতে 'green' হয় (শুধু রেফার করলে সক্রিয় হয় না)
    e.buy('o1', 'A', 1, T0); e.advance(T0 + timedelta(hours=73))
    day = (T0 + timedelta(days=1)).date()
    assert e.status('M0', day) in ('green', 'yellow')
    assert e.tin_status('M0', day) == 'red'   # ৯/১০ = ৯০% ≥ ৯০%
    e.preregister('M0', 'করিম', phone='01700000000')
    e.activate_registration('M0', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-M0')
    assert e.withdrawable('M0', day) == D(0)      # টিআইএন ছাড়া তোলা বন্ধ, টাকা জমে আছে
    e.set_tin('M0', 'TIN-123')
    assert e.tin_status('M0', day) == 'none'      # টিআইএন দিলেই সতর্কতা উঠে যায়
    assert e.withdrawable('M0', day) > D(0)       # এখন তোলা যাবে


def test_service_member_view_exposes_tin_status():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    s.buy(T0, 'o1', 'A', 2)
    s.advance(T0 + timedelta(hours=100))
    v = s.member_view('A', T0 + timedelta(hours=100))
    assert v['tin_status'] == 'none'   # সীমা বসানো নেই বলে ডিফল্টে কিছু হবে না
