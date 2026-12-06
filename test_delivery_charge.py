"""রাইডার ডেলিভারির চার্জ: দূরত্ব-ভিত্তিক স্তর (settings.delivery_tiers) + ওজন + সাইজের বাড়তি —
বাড়তি (ওজন/সাইজ) অংশ পুরোটাই রাইডারের, দূরত্বের ভাগ সেটিংয়ে যেভাবে বসানো সেভাবেই।
"""
from decimal import Decimal as D
from datetime import datetime
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    return s


def test_default_delivery_tiers():
    s = base()
    total, rider, company = s.delivery_charge_for('0.5')
    assert (total, rider, company) == (D(30), D(20), D(10))
    total, rider, company = s.delivery_charge_for('2')
    assert (total, rider, company) == (D(50), D(35), D(15))
    total, rider, company = s.delivery_charge_for('5')
    assert (total, rider, company) == (D(70), D(50), D(20))


def test_distance_beyond_tiers_rejected():
    s = base()
    try:
        s.delivery_charge_for('5.01')
        assert False
    except ValueError:
        pass


def test_set_delivery_tiers_validates():
    s = base()
    try:
        s.set_delivery_tiers(T0, [(2, 40, 50)], 'বাবু')   # রাইডারের ভাগ মোটের চেয়ে বেশি
        assert False
    except ValueError:
        pass
    try:
        s.set_delivery_tiers(T0, [(2, 40, 20), (2, 60, 30)], 'বাবু')   # ডুপ্লিকেট দূরত্ব
        assert False
    except ValueError:
        pass
    s.set_delivery_tiers(T0, [(2, 40, 25), (6, 80, 55)], 'বাবু')
    assert s.delivery_charge_for('1') == (D(40), D(25), D(15))
    assert s.delivery_charge_for('6') == (D(80), D(55), D(25))


def test_rider_delivery_charge_within_free_weight():
    s = base()
    items = [(D('1.5'), 'small', 1)]   # ১.৫ কেজি, ফ্রি সীমা ২ কেজির মধ্যে
    r = s.rider_delivery_charge('1', items)
    assert r['total'] == D(30)
    assert r['rider_share'] == D(20)
    assert r['weight_kg'] == D('1.5')


def test_rider_delivery_charge_extra_weight_goes_to_rider():
    s = base()
    items = [(D('5'), 'small', 1)]   # ৫ কেজি, ফ্রি ২ কেজি, বাড়তি ৩ কেজি × ৳১০ = ৳৩০
    r = s.rider_delivery_charge('1', items)
    assert r['total'] == D(30) + D(30)
    assert r['rider_share'] == D(20) + D(30)
    assert r['company_share'] == D(10)   # কোম্পানির ভাগ অপরিবর্তিত


def test_rider_delivery_charge_size_fee_goes_to_rider():
    s = base()
    items = [(D('1'), 'large', 1)]
    r = s.rider_delivery_charge('1', items)
    assert r['total'] == D(30) + D(25)
    assert r['rider_share'] == D(20) + D(25)
    assert r['company_share'] == D(10)


def test_rider_delivery_charge_xlarge_rejected():
    s = base()
    try:
        s.rider_delivery_charge('1', [(D('1'), 'xlarge', 1)])
        assert False
    except ValueError:
        pass


def test_rider_delivery_charge_over_max_weight_rejected():
    s = base()
    try:
        s.rider_delivery_charge('1', [(D('20'), 'small', 1)])   # ডিফল্ট সর্বোচ্চ ১৫ কেজি
        assert False
    except ValueError:
        pass


def test_rider_delivery_charge_qty_multiplies_weight():
    s = base()
    items = [(D('1'), 'small', 5)]   # ৫ পিস × ১ কেজি = ৫ কেজি, বাড়তি ৩ কেজি × ৳১০ = ৳৩০
    r = s.rider_delivery_charge('1', items)
    assert r['weight_kg'] == D(5)
    assert r['total'] == D(30) + D(30)
