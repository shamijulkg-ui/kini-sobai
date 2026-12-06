"""কোয়ান্টিটি প্রাইস-টিয়ার (আলিবাবা-স্টাইল পাইকারি দাম): একই পণ্যে পরিমাণ অনুযায়ী আলাদা প্রতি-পিস দাম,
বেশি কিনলে কম দাম। কমিশন সবসময় আসল বিক্রয়মূল্যের ওপর শতাংশ হিসেবে বসে, তাই মার্জিন নষ্ট হয় না।
"""
from datetime import timedelta, datetime
from decimal import Decimal as D
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চকলেট বক্স', 50)
    s.approve_product(T0, 'P1', 'বাবু')
    return s


def test_tier_price_cannot_exceed_base_price():
    s = base()
    try:
        s.set_price_tiers(T0, 'P1', [(6, 55)])   # বেশি পরিমাণে বেশি দাম — অবৈধ
        assert False
    except ValueError:
        pass


def test_tiers_must_decrease_as_quantity_increases():
    s = base()
    try:
        s.set_price_tiers(T0, 'P1', [(6, 45), (12, 46)])   # ১২ পিসে দাম বেড়ে গেছে — অবৈধ
        assert False
    except ValueError:
        pass


def test_order_below_tier_threshold_uses_base_price():
    s = base()
    s.set_price_tiers(T0, 'P1', [(6, 45), (12, 40)])
    o = s.market_order(T0, 'o1', 'A', 'P1', 1)
    assert o['unit_price'] == D(50) and o['price'] == D(50)
    o2 = s.market_order(T0, 'o2', 'A', 'P1', 5)   # ৬-এর কম, তাই বেস দাম
    assert o2['unit_price'] == D(50) and o2['price'] == D(250)


def test_order_at_tier_threshold_uses_tier_price():
    s = base()
    s.set_price_tiers(T0, 'P1', [(6, 45), (12, 40)])
    o = s.market_order(T0, 'o1', 'A', 'P1', 6)
    assert o['unit_price'] == D(45) and o['price'] == D(270)
    o2 = s.market_order(T0, 'o2', 'A', 'P1', 12)
    assert o2['unit_price'] == D(40) and o2['price'] == D(480)
    o3 = s.market_order(T0, 'o3', 'A', 'P1', 20)   # ১২-এর বেশি, সর্বোচ্চ ধাপের দামই চলে
    assert o3['unit_price'] == D(40) and o3['price'] == D(800)


def test_commission_percentage_stays_same_margin_intact():
    """মার্জিন পরীক্ষা: যে দামেই বিক্রি হোক, কমিশন সবসময় category %-এর সমান শতাংশ।"""
    s = base()
    s.set_price_tiers(T0, 'P1', [(6, 45), (12, 40)])
    o_retail = s.market_order(T0, 'o1', 'A', 'P1', 1)
    o_bulk = s.market_order(T0, 'o2', 'A', 'P1', 12)
    assert o_retail['commission'] == o_retail['price'] * D(10) / D(100)
    assert o_bulk['commission'] == o_bulk['price'] * D(10) / D(100)
    # পাইকারি অর্ডারে মোট কমিশন খুচরার চেয়ে বেশিই হয় (বড় বিক্রি), প্রতি পিসে কম হলেও
    assert o_bulk['commission'] > o_retail['commission']


def test_min_commission_floor_still_protects_against_very_low_tier_price():
    s = base()
    s.add_product(T0, 'CHEAP', 'S1', 'super', 'চুইংগাম', '2')   # ২ টাকার পণ্য
    s.approve_product(T0, 'CHEAP', 'বাবু')
    s.set_price_tiers(T0, 'CHEAP', [(100, '1.5')])
    o = s.market_order(T0, 'o1', 'A', 'CHEAP', 100)
    assert o['commission'] >= D(1)   # min_commission সেটিং ডিফল্ট ১ টাকা, নিচে নামবে না


def test_price_tiers_replay_correctly_after_reopen():
    import os, tempfile
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    s = Service(p)
    s.join(T0, 'C', company=True); s.join(T0, 'A', 'C')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চকলেট বক্স', 50)
    s.approve_product(T0, 'P1', 'বাবু')
    s.set_price_tiers(T0, 'P1', [(6, 45), (12, 40)])
    o = s.market_order(T0, 'o1', 'A', 'P1', 12)
    s.db.close()
    r = Service(p)
    assert r.market.products['P1'].tiers == [(6, D(45)), (12, D(40))]
    assert r.market.orders['o1']['unit_price'] == D(40)
