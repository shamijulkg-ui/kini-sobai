"""DIN (ব্যক্তি) বনাম AID (আইডি/গাছের অবস্থান) আলাদা করার পরীক্ষা।
একজন ব্যক্তির (DIN) একাধিক AID থাকতে পারবে, প্রতিটা AID-এর নিজের ইনকাম ও ক্যাপ আলাদা।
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


def test_default_join_each_mid_is_its_own_din():
    """din না দিলে আগের মতোই প্রতিটা আইডি নিজেই নিজের একমাত্র DIN/AID।"""
    e = base()
    e.join('A', 'M0')
    assert e.din_of('A') == 'A'
    assert e.aids_of('A') == ['A']


def test_one_person_can_hold_multiple_aids():
    """একই ব্যক্তি (DIN) আলাদা আলাদা জায়গায় একাধিক AID রাখতে পারবে।"""
    e = base()
    e.join('A1', 'M0', din='D-1001', nid='১২৩৪৫৬৭৮৯')   # একই ব্যক্তির প্রথম আইডি
    e.join('A2', 'M0', din='D-1001')                      # একই ব্যক্তির দ্বিতীয় আইডি
    e.join('A3', 'M0', din='D-1001')                      # একই ব্যক্তির তৃতীয় আইডি
    assert e.din_of('A1') == e.din_of('A2') == e.din_of('A3') == 'D-1001'
    assert set(e.aids_of('D-1001')) == {'A1', 'A2', 'A3'}
    assert e.nid_of['D-1001'] == '১২৩৪৫৬৭৮৯'


def test_each_aid_keeps_its_own_income_and_cap_independently():
    """একই DIN-এর নিচে দুইটা AID থাকলেও, প্রতিটার কেনাকাটা/ইনকাম/ক্যাপ পুরোপুরি আলাদা হিসাব হয়।"""
    e = base()
    e.join('A1', 'M0', din='D-2002')
    e.join('A2', 'M0', din='D-2002')
    e.buy('o1', 'A1', 1, T0)
    e.advance(T0 + timedelta(hours=73))
    # A1 কিনেছে, সক্রিয় হয়েছে; A2 কিছুই কেনেনি, তাই এখনো inactive
    assert e.status('A1', T0.date()) in ('green', 'yellow')
    assert e.status('A2', T0.date()) == 'inactive'
    assert e.balance('A1') >= D(0)
    assert e.withdrawable('A2', T0.date()) == D(0)
    # দুইজনের DIN এক হলেও তারা আলাদা গাছের অবস্থান (আলাদা referrer/parent চেইন)
    assert e.m['A1'].id != e.m['A2'].id


def test_different_people_are_different_dins():
    e = base()
    e.join('X', 'M0')
    e.join('Y', 'M0')
    assert e.din_of('X') != e.din_of('Y')


def test_nid_mismatch_blocks_wrong_din_linking():
    """একই DIN-এ আগেই একটা এনআইডি বসানো থাকলে, ভুল/অন্য এনআইডি দিয়ে নতুন AID জোড়া যাবে না।"""
    e = base()
    e.join('A1', 'M0', din='D-3003', nid='১১১১')
    try:
        e.join('A2', 'M0', din='D-3003', nid='২২২২')   # ভুল এনআইডি
        assert False, 'ভুল এনআইডি দিয়েও জোড়া হয়ে গেল, এটা হওয়ার কথা না'
    except ValueError:
        pass
    assert e.aids_of('D-3003') == ['A1']   # A2 জোড়া হয়নি


def test_nid_matching_or_absent_allows_linking():
    e = base()
    e.join('A1', 'M0', din='D-4004', nid='৫৫৫৫')
    e.join('A2', 'M0', din='D-4004', nid='৫৫৫৫')   # একই এনআইডি, ঠিক আছে
    e.join('A3', 'M0', din='D-4004')                 # এনআইডি না দিলেও বিশ্বাস করে জুড়ে দেয়
    assert set(e.aids_of('D-4004')) == {'A1', 'A2', 'A3'}


def test_person_view_aggregates_all_aids_for_admin():
    e = base()
    e.join('A1', 'M0', din='D-5005')
    e.join('A2', 'M0', din='D-5005')
    e.buy('o1', 'A1', 1, T0)
    e.advance(T0 + timedelta(hours=73))
    v = e.person_view('D-5005', (T0 + timedelta(days=1)).date())
    assert v['aid_count'] == 2
    assert {r['aid'] for r in v['aids']} == {'A1', 'A2'}
