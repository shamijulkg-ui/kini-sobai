"""সাপ্লায়ারের সামগ্রিক (দোকান-পর্যায়ের) রেটিং — তার সব প্রোডাক্টের সব অনুমোদিত রিভিউ মিলিয়ে গড় (৩ ডিসেম্বর)।
আগে শুধু প্রোডাক্ট-ভিত্তিক রেটিং ছিল, এখানে সেটার ওপর একটা নতুন (sid-ভিত্তিক) অ্যাগ্রিগেশন।
"""
from datetime import datetime
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.join(T0, 'B', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    s.preregister(T0, 'B', 'করিম', phone='01700000001')
    s.activate_registration(T0, 'B', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-B')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার',
                         division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1')
    s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    s.add_product(T0, 'P2', 'S1', 'super', 'তেল ২ লিটার', 350)
    s.approve_product(T0, 'P2', 'বাবু')
    return s


def test_no_reviews_returns_none():
    s = base()
    avg, count = s.supplier_rating('S1')
    assert avg is None and count == 0


def test_single_review_rating():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.submit_review(T0, 'RV1', 'P1', 'A', 5, 'চমৎকার')
    avg, count = s.supplier_rating('S1')
    assert avg == 5.0 and count == 1


def test_averages_across_different_products_of_same_supplier():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.submit_review(T0, 'RV1', 'P1', 'A', 5)
    s.market_order(T0, 'o2', 'B', 'P2', 1)
    s.submit_review(T0, 'RV2', 'P2', 'B', 3)
    avg, count = s.supplier_rating('S1')
    assert avg == 4.0 and count == 2


def test_different_supplier_not_mixed_in():
    s = base()
    s.register_supplier(T0, 'S2', 'করিম স্টোর', kind='individual', nid='SNID2', account='বিকাশ-২',
                         division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S2')
    s.approve_supplier(T0, 'S2', 'বাবু')
    s.add_product(T0, 'P3', 'S2', 'super', 'লবণ', 40)
    s.approve_product(T0, 'P3', 'বাবু')
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.submit_review(T0, 'RV1', 'P1', 'A', 5)
    s.market_order(T0, 'o2', 'A', 'P3', 1)
    s.submit_review(T0, 'RV2', 'P3', 'A', 1)
    avg, count = s.supplier_rating('S1')
    assert avg == 5.0 and count == 1
    avg2, count2 = s.supplier_rating('S2')
    assert avg2 == 1.0 and count2 == 1


def test_deleted_review_excluded():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    rv = s.submit_review(T0, 'RV1', 'P1', 'A', 2)
    s.delete_review(T0, 'RV1', 'A')
    avg, count = s.supplier_rating('S1')
    assert avg is None and count == 0
