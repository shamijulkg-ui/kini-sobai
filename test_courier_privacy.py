"""কুরিয়ার লেবেল গোপনীয়তা: সরবরাহকারীর প্যাকেটে যে লেবেল যাবে, তাতে কাস্টমারের নাম/ফোন/পূর্ণ ঠিকানা থাকবে না —
শুধু কোড (কিউআর/সিরিয়াল) ও থানা/জেলা। পূর্ণ ঠিকানা শুধু কুরিয়ার/রাইডারের নিজস্ব ম্যানিফেস্টে পাওয়া যাবে।
"""
from datetime import datetime
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    return s


ADDR = dict(phone='01711112222', full='বাড়ি ১২, রোড ৩, ধানমন্ডি, ঢাকা', thana='ধানমন্ডি', district='ঢাকা')


def test_label_has_no_name_phone_or_full_address():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1, address=ADDR)
    label = s.label_for('o1')
    assert label['thana'] == 'ধানমন্ডি' and label['district'] == 'ঢাকা'
    assert 'code' in label and label['code']
    assert 'phone' not in label and 'full' not in label and 'buyer' not in label
    # কোনোভাবে যেন পূর্ণ ঠিকানা বা ফোন নম্বর লেবেলের কোনো মানেও লুকানো না থাকে
    for v in label.values():
        assert '01711112222' not in str(v)
        assert 'ধানমন্ডি, ঢাকা' != str(v) or v in ('ধানমন্ডি',)


def test_courier_manifest_has_full_details_for_delivery():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1, address=ADDR)
    man = s.courier_manifest('o1')
    assert man['phone'] == '01711112222'
    assert man['full_address'] == ADDR['full']
    assert man['buyer'] == 'A'


def test_order_without_address_gives_empty_label_fields():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1)   # ঠিকানা দেওয়া হয়নি
    label = s.label_for('o1')
    assert label['thana'] == '' and label['district'] == ''


def test_supplier_pickup_method_switch():
    s = base()
    sup = s.market.suppliers['S1']
    assert sup.pickup_method == 'drop'   # ডিফল্ট: সরবরাহকারী কুরিয়ারে জমা দেয়
    s.set_pickup_method(T0, 'S1', 'pickup')
    assert s.market.suppliers['S1'].pickup_method == 'pickup'
    try:
        s.set_pickup_method(T0, 'S1', 'ভুল')
        assert False
    except ValueError:
        pass
