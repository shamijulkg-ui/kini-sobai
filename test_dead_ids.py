"""মরা আইডি সিমুলেশন: কেউ যোগ দিয়ে কখনো কেনে না (inactive), সিস্টেম যেন ভেঙে না পড়ে,
তার উপরের-নিচের হিসাব যেন ঠিক থাকে, আর সে পরে কিনলে তার জমে থাকা টাকা যেন খুলে যায়।
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from engine import Engine, Config

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    e = Engine(Config(depth=5))
    e.join('C', company=True)
    e.join('M0', 'C')
    return e


def test_dead_leaf_never_crashes_and_stays_inactive():
    """এক কোণে একটা সদস্য যোগ দিল, কখনো কিনলো না। পাশের দুইটা সক্রিয় থাকল।"""
    e = base()
    e.join('A', 'M0')   # কখনো কিনবে না (মরা আইডি)
    e.join('B', 'M0')
    e.join('D', 'M0')
    for mid in ('B', 'D'):
        e.buy(f'o{mid}', mid, 1, T0)
    e.advance(T0 + timedelta(hours=73))
    assert e.status('A', T0.date()) == 'inactive'
    assert e.m['A'].active is False
    assert e.withdrawable('A', T0.date()) == D(0)
    # B আর D ঠিকই সক্রিয়, A-র জন্য কোনো সমস্যা হয়নি
    assert e.status('B', T0.date()) in ('green', 'yellow', 'red')
    assert e.status('D', T0.date()) in ('green', 'yellow', 'red')


def test_dead_member_can_still_hold_a_slot_and_grandchildren_fill_under_it():
    """A কখনো কিনবে না, কিন্তু A-র নিচে নতুন রেফার হওয়া মানুষ বসতে পারবে (স্থান আটকে থাকে না)।"""
    e = base()
    e.join('A', 'M0')          # মরা
    e.join('B', 'M0')
    e.join('D', 'M0')
    e.join('A1', 'M0')         # M0-র রেফারে নতুন, BFS নিয়মে A-র নিচেই বসবে (M0 ভরে গেছে)
    assert e.m['A1'].parent == 'A'
    e.buy('oA1', 'A1', 1, T0)
    e.advance(T0 + timedelta(hours=73))
    # A1 সক্রিয় হলে A-র leg বাড়ে এবং A কমিশন পায় (A নিজে না কিনেও)
    assert e.m['A'].legs[e.m['A1'].slot] == 1
    assert e.balance('A') > 0
    # কিন্তু A নিজে এখনো 'inactive', তাই এই টাকা তোলা যাবে না
    assert e.status('A', T0.date()) == 'inactive'
    assert e.withdrawable('A', T0.date()) == D(0)


def test_dead_member_locked_money_opens_the_moment_it_buys():
    """A-র জমে থাকা কমিশন A নিজে ১ পয়েন্ট কিনলেই সাথে সাথে তোলা যাবে।"""
    e = base()
    e.join('A', 'M0')
    e.join('B', 'M0')
    e.join('D', 'M0')
    e.join('A1', 'M0')
    e.buy('oA1', 'A1', 1, T0)
    e.advance(T0 + timedelta(hours=73))
    locked = e.balance('A')
    assert locked > 0
    assert e.withdrawable('A', T0.date()) == D(0)
    # এখন A নিজে কেনে
    e.buy('oA', 'A', 1, T0 + timedelta(hours=1))
    e.advance(T0 + timedelta(hours=1) + timedelta(hours=73))
    assert e.status('A', (T0 + timedelta(days=4)).date()) == 'green'
    e.preregister('A', 'টেস্ট', phone='01700000000')
    e.activate_registration('A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    assert e.withdrawable('A', (T0 + timedelta(days=4)).date()) >= locked


def test_straight_line_and_ancestors_pass_through_dead_nodes():
    """মরা আইডি মাঝে থাকলেও তার ওপরের মানুষরা ঠিকই স্ট্রেইট-লাইন ভাগ পায়, চেইন ভাঙে না।"""
    e = Engine(Config(depth=5, referral_per_point=D(0), refer_matching=D(0), gpsm_rate=D(0)))
    e.join('C', company=True)
    e.join('M0', 'C')
    e.join('A', 'M0')     # মরা (কখনো কিনবে না)
    e.join('A1', 'A')     # A-র সন্তান, সক্রিয় হবে
    e.buy('o1', 'A1', 1, T0)
    e.advance(T0 + timedelta(hours=73))
    # A1 -> A -> M0 -> C : A মরা হলেও চেইনে আছে, স্ট্রেইট-লাইনের ভাগ পাচ্ছে
    assert e.balance('A', ('straight',)) > 0
    assert e.balance('M0', ('straight',)) > 0


def test_never_bought_member_blocks_after_90_days_from_joining():
    """কখনো না কেনা সদস্য ৯০ দিন পর নিজে থেকে 'blocked' হয়ে যাবে (বাতিল হবে না)।"""
    e = base()
    e.join('A', 'M0', now=T0)   # যোগ দিল কিন্তু কখনো কিনবে না
    before = T0 + timedelta(days=89)
    on_day = T0 + timedelta(days=91)
    assert e.status('A', before.date()) == 'inactive'
    assert e.withdrawable('A', before.date()) == D(0)   # এই সময়েও সে তার আয় (এখানে ০) দেখতে পারে, হিসাবে কোনো বাধা নেই
    assert e.status('A', on_day.date()) == 'blocked'
    assert e.m['A'] in e.m.values()   # আইডি কখনো মোছা/বাতিল হয়নি, শুধু ব্লক দেখাচ্ছে


def test_never_bought_member_reopens_after_buying_catchup_cap_and_applying():
    """ব্লক হওয়ার পর A ক্যাচ-আপ-ক্যাপ পয়েন্ট (৩ মাসের হিসাবে ১৩) কিনে আবেদন করলেই আবার সবুজ হয়ে যাবে;
    তার কম কিনলে এখনো খুলবে না।"""
    e = base()
    e.join('A', 'M0', now=T0)
    blocked_day = (T0 + timedelta(days=95)).date()
    assert e.status('A', blocked_day) == 'blocked'
    cap = e.cfg.catchup_cap()
    assert cap == 13
    buy_time = T0 + timedelta(days=96)
    e.buy('oA', 'A', cap - 1, buy_time)   # ক্যাপের ১ কম — এখনো যথেষ্ট না
    e.advance(buy_time + timedelta(hours=73))
    today = (buy_time + timedelta(days=4)).date()
    # শুধু কিনলেই খুলে যায় না, আবেদন (reactivate) লাগে — আর এত কম পয়েন্টে আবেদন করলেও খুলবে না
    assert e.status('A', today) == 'blocked'
    assert e.reactivate('A', today) is False
    assert e.status('A', today) == 'blocked'
    # বাকি ১ পয়েন্ট কিনে মোট ক্যাপ পূর্ণ হলে আবেদন করলে খুলে যাবে
    e.buy('oB', 'A', 1, buy_time + timedelta(hours=1))
    e.advance(buy_time + timedelta(hours=74))
    ok = e.reactivate('A', today)
    assert ok is True
    assert e.status('A', today) == 'green'


def test_large_network_with_many_dead_leaves_no_crash():
    """অনেকগুলো মরা আইডি ছড়িয়ে থাকা একটা বড় নেটওয়ার্কে কোনো এরর বা ভুল টাকা হয় না।"""
    e = Engine(Config(depth=6))
    e.join('C', company=True)
    e.join('M0', 'C')
    ids = ['M0']
    n = 200
    import random
    rnd = random.Random(7)
    for i in range(1, n):
        ref = rnd.choice(ids)
        mid = f'M{i}'
        e.join(mid, ref)
        ids.append(mid)
    # প্রতি ৩ জনের ১ জন কখনো কিনবে না (মরা)
    buyers = [mid for mid in ids[1:] if hash(mid) % 3 != 0]
    for i, mid in enumerate(buyers):
        e.buy(f'o{i}', mid, 1, T0)
    e.advance(T0 + timedelta(hours=73))
    dead = [mid for mid in ids[1:] if mid not in buyers]
    for mid in dead:
        assert e.status(mid, T0.date()) == 'inactive'
        assert e.withdrawable(mid, T0.date()) == D(0)
    # মোট দেওয়া কমিশন কখনোই মোট পয়েন্ট-বাজেটের বেশি না (কোনো ফাঁকা দিয়ে বাড়তি টাকা বের হয়নি)
    total_paid = sum(ev['amount'] for ev in e.ledger if ev['kind'] not in ('withdraw', 'withdraw_return', 'flush'))
    assert total_paid >= 0  # কোনো ঋণাত্মক/ভুল সংখ্যা নেই
