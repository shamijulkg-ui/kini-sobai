import random
from datetime import datetime, timedelta
from decimal import Decimal as D
from engine import Engine, Config

T0 = datetime(2026, 1, 1, 10, 0)

def full_tree(levels, cfg, seed=1, company=True):
    e = Engine(cfg)
    e.join('C', company=True)
    ids = ['M0']
    e.join('M0', 'C')
    # complete ternary tree under M0 (levels 0..levels)
    n = (3 ** (levels + 1) - 1) // 2
    for i in range(1, n):
        e.join(f'M{i}', f'M{(i-1)//3}')
    return e, n

def run_all(e, n, seed, hours_between=0):
    ids = list(range(n)); random.Random(seed).shuffle(ids)
    for k, i in enumerate(ids):
        e.buy(f'o{i}', f'M{i}', 1, T0)
    e.advance(T0 + timedelta(hours=73))

def test_placement():
    e = Engine(Config(depth=3)); e.join('C', company=True)
    for i in range(1, 8): e.join(f'M{i}')
    assert [e.m[f'M{i}'].parent for i in range(1, 8)] == ['C','C','C','M1','M1','M1','M2']

def test_top_member_gets_exactly_cap():
    for depth in (2, 3, 4):
        cfg = Config(depth=depth, daily_cap=D(1000), gift_levels={}, max_rank=0,
                     referral_per_point=D(0), refer_matching=D(0), straight_total=D(0), gpsm_rate=D(0))
        for seed in (1, 2, 3):
            e, n = full_tree(depth, cfg)
            run_all(e, n, seed)
            got = e.balance('M0', ('matching', 'reward'))
            assert got == cfg.daily_cap, (depth, seed, got)
            assert e.flushed == 0

def test_pending_and_refund():
    e = Engine(Config(depth=2)); e.join('C', company=True); e.join('A', 'C')
    e.buy('o1', 'A', 1, T0)
    e.advance(T0 + timedelta(hours=71))
    assert e.balance('C') == 0 and not e.m['A'].active
    e.refund('o1', T0 + timedelta(hours=71))
    e.advance(T0 + timedelta(hours=100))
    assert not e.m['A'].active
    e.buy('o2', 'A', 1, T0)
    try: e.refund('o2', T0 + timedelta(hours=73)); assert False
    except ValueError: pass

def test_matching_pays_ten_people():
    cfg = Config(depth=10, gift_levels={}, max_rank=0, referral_per_point=D(0), refer_matching=D(0),
                 straight_total=D(0), gpsm_rate=D(0))
    e = Engine(cfg); e.join('C', company=True)
    chain = []
    prev = 'C'
    for i in range(12):                    # ১২ ধাপ সোজা লাইন, প্রতিটার ৩ সন্তান লাগবে
        e.join(f'N{i}', prev); prev = f'N{i}'
    # ম্যাচিং বানানোর জন্য N11-এর তিন সন্তান
    for k in range(3): e.join(f'L{k}', 'N11')
    # বাবার পায়ে: সরাসরি পদ্ধতিতে সন্তানদের জায়গা প্রথম খালি; এখানে N11 নিজেই বাবা
    assert [e.m[f'L{k}'].parent for k in range(3)] == ['N11']*3
    for k in range(3): e.buy(f'o{k}', f'L{k}', 1, T0)
    e.advance(T0 + timedelta(hours=100))
    paid = [m for m in ['N11','N10','N9','N8','N7','N6','N5','N4','N3','N2','N1']
            if e.balance(m, ('matching',)) == 1]
    assert paid == ['N11','N10','N9','N8','N7','N6','N5','N4','N3','N2'], paid   # মোট ১০ জন

def test_daily_cap_flush():
    cfg = Config(depth=3, daily_cap=D(14), gift_levels={}, max_rank=0, referral_per_point=D(0),
                 refer_matching=D(0), straight_total=D(0), gpsm_rate=D(0))
    e, n = full_tree(3, cfg)
    for i in range(n): e.buy(f'o{i}', f'M{i}', 7, T0)       # প্রত্যেকে ৭ পয়েন্ট: নিজের বাড়তি পয়েন্টে বেশি ম্যাচিং
    e.advance(T0 + timedelta(hours=100))                    # দিন বন্ধ হওয়ার পর
    assert e.balance('M0', ('matching', 'reward')) > 14
    assert e.balance('M0', ('matching', 'reward')) + e.balance('M0', ('flush',)) == D(14)
    assert e.flushed > 0

def test_company_share_goes_to_reserve():
    e = Engine(Config(depth=2, gift_levels={}, max_rank=0)); e.join('C', company=True)
    e.join('A', 'C'); e.buy('o', 'A', 1, T0); e.advance(T0 + timedelta(hours=100))
    assert e.balance('C') == 0 and e.reserve > 0          # কোম্পানির নামে জমা নয়
    # রেফার কমিশন ও স্ট্রেইট-লাইনের ফাঁকা অংশ রিজার্ভে
    kinds = {x['kind'] for x in e.ledger if x['member'] == 'RESERVE'}
    assert 'referral' in kinds and 'straight_unfilled' in kinds

def test_referral_and_straight_line():
    e = Engine(Config(depth=3, gift_levels={}, max_rank=0, gpsm_rate=D(0))); e.join('C', company=True)
    e.join('A', 'C'); e.join('B', 'A'); e.join('X', 'B')
    e.buy('o', 'X', 2, T0); e.advance(T0 + timedelta(hours=100))
    assert e.balance('B', ('referral',)) == D('2.00')              # সরাসরি রেফার
    assert e.balance('B', ('straight',)) == D('0.20') and e.balance('A', ('straight',)) == D('0.20')
    assert e.balance('X', ('straight',)) == 0                      # ক্রেতা নিজে নয়

def test_gpsm_equal_split_and_carry():
    e = Engine(Config(depth=3, gift_levels={}, max_rank=0, referral_per_point=D(0), straight_total=D(0)))
    e.join('C', company=True)
    names = ['PA', 'PB', 'PC']
    for n in names: e.join(n, 'C')
    for n in names: e.buy('o'+n, n, 1, T0)
    e.advance(T0 + timedelta(hours=100))
    got = [e.balance(n, ('gpsm',)) for n in names]
    assert got[0] == got[1] == got[2] == D('2.23')
    total_fund = D(3) * D('2.2356')
    assert sum(got) + e.gpsm_carry == total_fund, (got, e.gpsm_carry)

def test_level_gift_and_rank_counts():
    # depth ২ : লেভেল-২ সম্পূর্ণ হলে উপহার (৯ জন), র‍্যাংক ১ = টপ-ম্যাচার ৪ জন
    cfg = Config(depth=2, gift_levels={2: D(30)}, max_rank=2, rank_first_gift=D(50),
                 referral_per_point=D(0), refer_matching=D(0), straight_total=D(0), gpsm_rate=D(0), daily_cap=D(1000))
    e, n = full_tree(4, cfg)               # লেভেল ০..৪
    run_all(e, n, 5)
    assert e.balance('M0', ('level_gift',)) == 30
    # M0 টপ-ম্যাচার (লেভেল ০..২), তার ৩ সন্তানও (লেভেল ১..৩), র‍্যাংক ১ ও ২ (লেভেল ০..৪ লাগে)
    assert e.balance('M0', ('rank_gift',)) == 50 + 100, e.balance('M0', ('rank_gift',))

def test_ledger_append_only_and_reproducible():
    cfg = Config(depth=3, daily_cap=D(100))
    a, n = full_tree(3, cfg); run_all(a, n, 11)
    b, _ = full_tree(3, cfg); run_all(b, n, 12)      # ভিন্ন ক্রম, একই ফল (মোট মিলবে)
    for k in ('matching', 'reward', 'level_gift'):
        sa = sum(x['amount'] for x in a.ledger if x['kind'] == k); sb = sum(x['amount'] for x in b.ledger if x['kind'] == k)
        assert sa == sb, (k, sa, sb)

def test_weekly_lock_block_withdraw():
    from datetime import date
    cfg = Config(depth=2, gift_levels={}, max_rank=0)
    e = Engine(cfg); e.join('C', company=True); e.join('A', 'C'); e.join('B', 'A')
    e.buy('o1', 'B', 1, T0); e.advance(T0 + timedelta(hours=100))
    day0 = (T0 + timedelta(hours=72)).date()
    # B-এর রেফারকারী A: ১ টাকা কমিশন
    e.buy('oa', 'A', 1, T0); e.advance(T0 + timedelta(hours=100))
    assert e.status('A', day0) == 'green'
    got = e.balance('A'); assert got > 0
    e.preregister('A', 'টেস্ট', phone='01700000000')
    e.activate_registration('A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    e.withdraw('A', 1, day0)
    # ৮ দিন পর লাল: তোলা যায় না, কিন্তু টাকা থাকে
    d8 = day0 + timedelta(days=8)
    assert e.status('A', d8) == 'red' and e.withdrawable('A', d8) == 0
    try: e.withdraw('A', 1, d8); assert False
    except ValueError: pass
    assert e.balance('A') == got - 1                       # টাকা সদস্যের নামেই
    # ৩ মাস পরেও টাকা থাকে, ব্লক
    d200 = day0 + timedelta(days=200)
    assert e.status('A', d200) == 'blocked' and e.balance('A') == got - 1
    # একবার মিস করলে পরের বার কিনে লক খোলে, তবে এখন যত সপ্তাহ মিস তত+১ পয়েন্ট লাগে
    # (২০২৬-১১-২৪ সিদ্ধান্ত: সপ্তাহ মিস করলে ক্যাচ-আপ পয়েন্ট বাড়ে, শুধু ১ পয়েন্টে আর খোলে না)
    e2 = Engine(cfg); e2.join('C', company=True); e2.join('X', 'C')
    e2.buy('p1', 'X', 1, T0); e2.advance(T0 + timedelta(hours=100))
    d5 = day0 + timedelta(days=12)
    assert e2.status('X', d5) == 'red'
    # ১ সপ্তাহ মিসের পর মাত্র ১ পয়েন্টে এখনো খোলে না (লাগবে ২)
    e2.buy('p2', 'X', 1, datetime.combine(d5 - timedelta(days=3), datetime.min.time()))
    e2.advance(datetime.combine(d5 + timedelta(days=1), datetime.min.time()))
    assert e2.status('X', d5 + timedelta(days=1)) == 'red'
    # আরেকটা পয়েন্ট কিনে মোট ২ হলে তবেই খুলে যায়
    e2.buy('p3', 'X', 1, datetime.combine(d5 - timedelta(days=2), datetime.min.time()))
    e2.advance(datetime.combine(d5 + timedelta(days=1), datetime.min.time()))
    assert e2.status('X', d5 + timedelta(days=1)) in ('green', 'yellow')

def test_own_point_counts_for_levels_and_matching():
    # depth ১, লেভেল-১ উপহার: ৩ পয়েন্ট। নিজের ৪ পয়েন্ট কিনলে (১ অ্যাক্টিভেশন + ৩ নিজের)
    cfg = Config(depth=1, gift_levels={1: D(30)}, max_rank=0, referral_per_point=D(0),
                 refer_matching=D(0), straight_total=D(0), gpsm_rate=D(0), daily_cap=D(1000))
    e = Engine(cfg); e.join('C', company=True); e.join('A', 'C')
    e.buy('o', 'A', 4, T0); e.advance(T0 + timedelta(hours=100))
    assert e.m['A'].matched == 1 and e.balance('A', ('level_gift',)) == 30
    # অন্য কেউ কিনলেও একই ফল: তিন সন্তান
    f = Engine(cfg); f.join('C', company=True); f.join('A', 'C')
    for k in range(3): f.join(f'K{k}', 'A'); f.buy(f'p{k}', f'K{k}', 1, T0)
    f.advance(T0 + timedelta(hours=100))
    assert f.m['A'].matched == 1 and f.balance('A', ('level_gift',)) == 30

def test_fractional_points_accumulate_then_activate():
    e = Engine(Config(depth=2, gift_levels={}, max_rank=0)); e.join('C', company=True)
    e.join('A', 'C'); e.join('B', 'A')
    for i, p in enumerate(['0.6', '0.3', '0.3']):          # মোট ১.২ পয়েন্ট, তিন কেনায়
        e.buy(f'o{i}', 'B', D(p), T0 + timedelta(days=i))
    e.advance(T0 + timedelta(days=2, hours=1))
    assert not e.m['B'].active                             # তখনো ১.২ হয়নি
    e.advance(T0 + timedelta(days=6))
    assert e.m['B'].active and e.m['B'].rel == 1 and e.m['B'].cum == D('1.2')
    assert e.balance('A', ('referral',)) == D('1.2')       # রেফার কমিশন প্রতি পয়েন্টে ১ টাকা, ভগ্নাংশেও


if __name__ == '__main__':
    import sys
    ok = fail = 0
    for name, fn in sorted(globals().items()):
        if name.startswith('test_'):
            try: fn(); ok += 1; print('পাস  ', name)
            except Exception as ex: fail += 1; print('ফেল  ', name, repr(ex)[:200])
    print(f'\nমোট পাস {ok}, ফেল {fail}'); sys.exit(1 if fail else 0)
