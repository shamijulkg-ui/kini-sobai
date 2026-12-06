"""কুরিয়ার পার্টনার (ডেলিভারির জন্য): স্টেডফাস্ট/পাঠাও/রেডএক্স-এর মতো যেকোনো কুরিয়ার কোম্পানি
আবেদন ফর্ম পূরণ (কাগজপত্র, এলাকা, রেট) → সম্মতি → অ্যাডমিন অনুমোদনের মধ্য দিয়ে আমাদের ডেলিভারি পার্টনার হতে পারবে।
অনুমোদিত কুরিয়ারকেই প্রাইমারি/অর্ডারে বসানো যাবে; সাপ্লায়ারকে এই তথ্য কখনো দেখানো হবে না (কুরিয়ার-ম্যানিফেস্ট দেখুন)।
"""
from datetime import datetime
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)

ADDR = dict(phone='01711112222', full='বাড়ি ১২, রোড ৩, ধানমন্ডি, ঢাকা', thana='ধানমন্ডি', district='ঢাকা')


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


def test_register_requires_licence_and_account():
    s = base()
    try:
        s.register_courier(T0, 'CR1', 'পাঠাও কুরিয়ার')
        assert False
    except ValueError:
        pass
    s.register_courier(T0, 'CR1', 'পাঠাও কুরিয়ার', trade_licence='TL-999', areas='ঢাকা, চট্টগ্রাম',
                        rate_note='প্রতি পার্সেল ৬০ টাকা থেকে শুরু', contact='01800000000', account='ব্যাংক-পাঠাও')
    assert s.market.couriers['CR1'].approved is False


def test_cannot_set_primary_before_approval():
    s = base()
    s.register_courier(T0, 'CR1', 'পাঠাও কুরিয়ার', trade_licence='TL-999', account='ব্যাংক-পাঠাও')
    try:
        s.set_primary_courier(T0, 'CR1')
        assert False
    except ValueError:
        pass
    s.give_courier_consent(T0, 'CR1')
    try:
        s.set_primary_courier(T0, 'CR1')   # সম্মতি দিয়েছে কিন্তু অ্যাডমিন অনুমোদন দেয়নি
        assert False
    except ValueError:
        pass
    s.approve_courier(T0, 'CR1', 'বাবু', 'কাগজপত্র ঠিক আছে')
    s.set_primary_courier(T0, 'CR1')
    assert s.market.primary_courier == 'CR1'


def test_new_orders_get_primary_courier_automatically():
    s = base()
    s.register_courier(T0, 'CR1', 'পাঠাও কুরিয়ার', trade_licence='TL-999', account='ব্যাংক-পাঠাও')
    s.give_courier_consent(T0, 'CR1'); s.approve_courier(T0, 'CR1', 'বাবু')
    s.set_primary_courier(T0, 'CR1')
    s.market_order(T0, 'o1', 'A', 'P1', 1, address=ADDR)
    man = s.courier_manifest('o1')
    assert man['courier'] == 'CR1'


def test_order_without_primary_courier_has_none():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1, address=ADDR)
    assert s.courier_manifest('o1')['courier'] is None


def test_manual_assign_overrides_primary():
    s = base()
    for cid, name in (('CR1', 'পাঠাও'), ('CR2', 'রেডএক্স')):
        s.register_courier(T0, cid, name, trade_licence=f'TL-{cid}', account=f'ব্যাংক-{cid}')
        s.give_courier_consent(T0, cid); s.approve_courier(T0, cid, 'বাবু')
    s.set_primary_courier(T0, 'CR1')
    s.market_order(T0, 'o1', 'A', 'P1', 1, address=ADDR)
    assert s.courier_manifest('o1')['courier'] == 'CR1'
    s.assign_courier(T0, 'o1', 'CR2')
    assert s.courier_manifest('o1')['courier'] == 'CR2'


def test_cannot_assign_unapproved_courier():
    s = base()
    s.register_courier(T0, 'CR1', 'পাঠাও কুরিয়ার', trade_licence='TL-999', account='ব্যাংক-পাঠাও')
    s.market_order(T0, 'o1', 'A', 'P1', 1, address=ADDR)
    try:
        s.assign_courier(T0, 'o1', 'CR1')
        assert False
    except ValueError:
        pass


def test_label_for_supplier_never_shows_courier_assignment():
    """গোপনীয়তা: সরবরাহকারীর লেবেলে কোন কুরিয়ার ডেলিভারি দিচ্ছে তা থাকবে না, শুধু থানা/জেলা+কোড।"""
    s = base()
    s.register_courier(T0, 'CR1', 'পাঠাও কুরিয়ার', trade_licence='TL-999', account='ব্যাংক-পাঠাও')
    s.give_courier_consent(T0, 'CR1'); s.approve_courier(T0, 'CR1', 'বাবু')
    s.set_primary_courier(T0, 'CR1')
    s.market_order(T0, 'o1', 'A', 'P1', 1, address=ADDR)
    label = s.label_for('o1')
    assert 'courier' not in label


def test_courier_partner_replays_correctly_after_reopen():
    import os, tempfile
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    s = Service(p)
    s.join(T0, 'C', company=True); s.join(T0, 'A', 'C')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    s.register_courier(T0, 'CR1', 'পাঠাও কুরিয়ার', trade_licence='TL-999', account='ব্যাংক-পাঠাও')
    s.give_courier_consent(T0, 'CR1'); s.approve_courier(T0, 'CR1', 'বাবু')
    s.set_primary_courier(T0, 'CR1')
    s.market_order(T0, 'o1', 'A', 'P1', 1, address=ADDR)
    s.db.close()
    r = Service(p)
    assert r.market.couriers['CR1'].approved is True
    assert r.market.primary_courier == 'CR1'
    assert r.courier_manifest('o1')['courier'] == 'CR1'
