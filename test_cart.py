"""একাধিক প্রোডাক্ট কার্টে রেখে একসাথে চেকআউট (বিভিন্ন সাপ্লায়ারেরও হতে পারে, ৩ ডিসেম্বর)।
রিসেন্টলি-ভিউডের মতোই ইচ্ছাকৃতভাবে ইভেন্ট-সোর্স করা হয় না, সার্ভার রিস্টার্টে রিসেট হওয়া ঠিক আছে।
"""
from datetime import datetime
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-১',
                         division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1')
    s.approve_supplier(T0, 'S1', 'বাবু')
    s.register_supplier(T0, 'S2', 'করিম স্টোর', kind='individual', nid='SNID2', account='বিকাশ-২',
                         division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S2')
    s.approve_supplier(T0, 'S2', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    s.add_product(T0, 'P2', 'S2', 'super', 'তেল ২ লিটার', 350)
    s.approve_product(T0, 'P2', 'বাবু')
    return s


def test_add_to_cart_then_list():
    s = base()
    s.add_to_cart('A', 'P1', 2)
    rows = s.cart_for('A')
    assert rows == [dict(pid='P1', qty=2)]


def test_add_same_product_twice_increases_qty():
    s = base()
    s.add_to_cart('A', 'P1', 1)
    s.add_to_cart('A', 'P1', 2)
    rows = s.cart_for('A')
    assert rows == [dict(pid='P1', qty=3)]


def test_cart_can_hold_different_suppliers_products():
    s = base()
    s.add_to_cart('A', 'P1', 1)
    s.add_to_cart('A', 'P2', 1)
    pids = {r['pid'] for r in s.cart_for('A')}
    assert pids == {'P1', 'P2'}


def test_update_cart_qty():
    s = base()
    s.add_to_cart('A', 'P1', 1)
    s.update_cart_qty('A', 'P1', 5)
    assert s.cart_for('A') == [dict(pid='P1', qty=5)]


def test_update_cart_qty_to_zero_removes_item():
    s = base()
    s.add_to_cart('A', 'P1', 1)
    s.update_cart_qty('A', 'P1', 0)
    assert s.cart_for('A') == []


def test_remove_from_cart():
    s = base()
    s.add_to_cart('A', 'P1', 1)
    s.add_to_cart('A', 'P2', 1)
    s.remove_from_cart('A', 'P1')
    assert [r['pid'] for r in s.cart_for('A')] == ['P2']


def test_clear_cart():
    s = base()
    s.add_to_cart('A', 'P1', 1)
    s.add_to_cart('A', 'P2', 1)
    s.clear_cart('A')
    assert s.cart_for('A') == []


def test_cart_count_sums_quantities():
    s = base()
    s.add_to_cart('A', 'P1', 2)
    s.add_to_cart('A', 'P2', 3)
    assert s.cart_count('A') == 5


def test_add_to_cart_invalid_qty_raises():
    s = base()
    try:
        s.add_to_cart('A', 'P1', 0)
        assert False
    except ValueError:
        pass


def test_add_to_cart_unknown_product_raises():
    s = base()
    try:
        s.add_to_cart('A', 'NOPE', 1)
        assert False
    except ValueError:
        pass


def test_cart_hides_deactivated_product():
    s = base()
    s.add_to_cart('A', 'P1', 1)
    s.set_product_active(T0, 'P1', False, 'বাবু')
    assert s.cart_for('A') == []


def test_carts_are_per_member():
    s = base()
    s.join(T0, 'B', 'C')
    s.add_to_cart('A', 'P1', 1)
    assert s.cart_for('B') == []
