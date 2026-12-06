"""ফিজিক্যাল দোকানে ইন-পার্সন বিক্রি: কাস্টমার QR স্ক্যান করে বিল জমা দেয়, দোকানদার কনফার্ম করলে
তবেই পাকা হয় — পয়েন্ট/কমিশন/৭২ ঘণ্টার নিয়ম সাধারণ অর্ডারের মতোই। দৈনিক বকেয়া, লক ও ফেরত-সমন্বয়।
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'SHOP1', 'করিম সুপারশপ', kind='individual', nid='SNID1', account='বিকাশ-শপ', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'SHOP1')
    s.approve_supplier(T0, 'SHOP1', 'বাবু', 'কাগজ ঠিক আছে')
    return s


def test_submit_is_pending_no_points_yet():
    s = base()
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
    sale = s.instore.sales['IS1']
    assert sale.status == 'pending'
    assert s._eng().balance('A') == D(0)


def test_shop_confirm_within_window_makes_sale_final_like_normal_order():
    s = base()
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
    t1 = T0 + timedelta(minutes=10)
    s.instore_confirm(t1, 'IS1')
    sale = s.instore.sales['IS1']
    assert sale.status == 'confirmed'
    assert sale.points == D('1.0000')          # ৩০০ টাকা ১০% = ৩০ টাকা কমিশন = ১ পয়েন্ট
    # engine অর্ডার ৭২ ঘণ্টার মতোই পেন্ডিং, এখনই পাকা না
    assert s._eng().orders['IS1']['status'] == 'pending'
    # দোকানের বকেয়া তৎক্ষণাৎ বেড়ে গেছে (পরদিন পরিশোধের জন্য) — কমিশন ৩০ + ভ্যাট ৪.৫০ (১৫%) = ৩৪.৫০ (২৯ নভেম্বর থেকে)
    assert s.instore_owed('SHOP1') == D('34.50')
    s.advance(t1 + timedelta(hours=73))
    assert s._eng().orders['IS1']['status'] == 'confirmed'
    assert s._eng().m['A'].active is True


def test_confirm_after_window_expires_and_raises():
    s = base()
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
    late = T0 + timedelta(minutes=45)   # ডিফল্ট সীমা ৩০ মিনিট
    try:
        s.instore_confirm(late, 'IS1')
        assert False
    except ValueError:
        pass
    assert s.instore.sales['IS1'].status == 'expired'
    assert s.instore_owed('SHOP1') == D(0)


def test_auto_expire_on_advance():
    s = base()
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
    s.advance(T0 + timedelta(hours=1))
    assert s.instore.sales['IS1'].status == 'expired'


def test_owed_limit_locks_new_sales_until_paid():
    s = base()
    s.set_setting(T0, 'instore_owed_limit', D(20), 'বাবু', 'পরীক্ষা: কম সীমা')
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)   # ৩০ টাকা কমিশন + ৪.৫০ ভ্যাট = ৩৪.৫০, সীমা ২০ পার হবে কনফার্মের পর
    s.instore_confirm(T0 + timedelta(minutes=5), 'IS1')
    assert s.instore_owed('SHOP1') == D('34.50')
    try:
        s.instore_submit(T0, 'IS2', 'SHOP1', 'A', 'super', 300)
        assert False
    except ValueError:
        pass
    s.instore_mark_paid(T0 + timedelta(days=1), 'SHOP1', D('34.50'), note='বিকাশে পাওয়া গেছে')
    assert s.instore_owed('SHOP1') == D(0)
    s.instore_submit(T0 + timedelta(days=1), 'IS2', 'SHOP1', 'A', 'super', 300)   # এখন আর আটকাবে না
    assert s.instore.sales['IS2'].status == 'pending'


def test_refund_credits_owed_instead_of_cash_back():
    s = base()
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
    s.instore_confirm(T0 + timedelta(minutes=5), 'IS1')
    assert s.instore_owed('SHOP1') == D('34.50')
    s.instore_refund(T0 + timedelta(hours=10), 'IS1')
    assert s.instore_owed('SHOP1') == D(0)
    assert s._eng().orders['IS1']['status'] == 'cancelled'
    assert s.market.orders['IS1']['refunded']


def test_owed_list_shows_only_shops_with_positive_balance():
    s = base()
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
    s.instore_confirm(T0 + timedelta(minutes=5), 'IS1')
    rows = s.instore_owed_list()
    assert rows == [{'shop': 'SHOP1', 'owed': D('34.50')}]
    s.instore_mark_paid(T0 + timedelta(days=1), 'SHOP1', D('34.50'))
    assert s.instore_owed_list() == []


def test_replays_correctly_after_reopen(tmp_path):
    path = str(tmp_path / 'instore.db')
    s = Service(path)
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'SHOP1', 'করিম সুপারশপ', kind='individual', nid='SNID1', account='বিকাশ-শপ', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'SHOP1')
    s.approve_supplier(T0, 'SHOP1', 'বাবু', 'কাগজ ঠিক আছে')
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
    s.instore_confirm(T0 + timedelta(minutes=5), 'IS1')
    s.instore_mark_paid(T0 + timedelta(days=1), 'SHOP1', D('34.50'))
    s.db.close()

    s2 = Service(path)
    assert s2.instore.sales['IS1'].status == 'confirmed'
    assert s2.instore_owed('SHOP1') == D(0)


# ---------- দোকানে সরাসরি শুধু অ্যাক্টিভ মেম্বার কিনতে পারবে, সাধারণ কাস্টমার না (২৮ নভেম্বর) ----------

def test_general_customer_cannot_buy_in_store():
    s = base()
    s.join(T0, 'G1', 'C')   # সাধারণ (নন-মেম্বার) কাস্টমার, activate করা হয়নি
    try:
        s.instore_submit(T0, 'IS1', 'SHOP1', 'G1', 'super', 300)
        assert False
    except ValueError:
        pass


def test_active_member_gets_no_coin_on_instore_sale():
    s = base()
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)   # 'A' পূর্ণ সদস্য
    s.instore_confirm(T0 + timedelta(minutes=5), 'IS1')
    assert s.coin_balance('A', T0) == D(0)




# ---------- বিক্রির রসিদ (ভাউচার) — ২৮ নভেম্বর ----------

def test_record_receipt_and_fetch_for_buyer():
    s = base()
    items = [dict(product='P1', name='চাল ৫ কেজি', qty=2, price=D('150')),
             dict(product='P2', name='তেল ১ লিটার', qty=1, price=D('200'))]
    s.instore_record_receipt(T0, 'RC1', 'SHOP1', 'A', items, total=D('500'))
    rs = s.instore_receipts_for('A')
    assert len(rs) == 1
    r = rs[0]
    assert r.shop == 'SHOP1' and r.total == D('500') and len(r.items) == 2
    assert r.items[0]['name'] == 'চাল ৫ কেজি' and r.items[0]['price'] == D('150')


def test_receipt_get_by_id():
    s = base()
    s.instore_record_receipt(T0, 'RC1', 'SHOP1', 'A', [dict(product='P1', name='চাল', qty=1, price=D('150'))],
                              total=D('150'))
    r = s.instore_receipt_get('RC1')
    assert r is not None and r.id == 'RC1'
    assert s.instore_receipt_get('NOPE') is None


def test_receipts_isolated_per_buyer():
    s = base()
    s.join(T0, 'A2', 'C')
    s.preregister(T0, 'A2', 'করিম', phone='01700000002')
    s.activate_registration(T0, 'A2', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A2')
    s.instore_record_receipt(T0, 'RC1', 'SHOP1', 'A', [dict(product='P1', name='চাল', qty=1, price=D('150'))],
                              total=D('150'))
    s.instore_record_receipt(T0, 'RC2', 'SHOP1', 'A2', [dict(product='P1', name='চাল', qty=1, price=D('150'))],
                              total=D('150'))
    assert [r.id for r in s.instore_receipts_for('A')] == ['RC1']
    assert [r.id for r in s.instore_receipts_for('A2')] == ['RC2']


def test_duplicate_receipt_id_rejected():
    s = base()
    items = [dict(product='P1', name='চাল', qty=1, price=D('150'))]
    s.instore_record_receipt(T0, 'RC1', 'SHOP1', 'A', items, total=D('150'))
    try:
        s.instore_record_receipt(T0, 'RC1', 'SHOP1', 'A', items, total=D('150'))
        assert False
    except ValueError:
        pass


def test_receipt_requires_items():
    s = base()
    try:
        s.instore_record_receipt(T0, 'RC1', 'SHOP1', 'A', [], total=D('0'))
        assert False
    except ValueError:
        pass


def test_receipts_sorted_newest_first():
    s = base()
    items = [dict(product='P1', name='চাল', qty=1, price=D('150'))]
    s.instore_record_receipt(T0, 'RC1', 'SHOP1', 'A', items, total=D('150'))
    s.instore_record_receipt(T0 + timedelta(hours=1), 'RC2', 'SHOP1', 'A', items, total=D('150'))
    assert [r.id for r in s.instore_receipts_for('A')] == ['RC2', 'RC1']


def test_receipt_replays_correctly_after_reopen(tmp_path):
    path = str(tmp_path / 'receipt.db')
    s = Service(path)
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    items = [dict(product='P1', name='চাল ৫ কেজি', qty=2, price=D('150'))]
    s.instore_record_receipt(T0, 'RC1', 'SHOP1', 'A', items, total=D('300'))
    s.db.close()

    s2 = Service(path)
    r = s2.instore_receipt_get('RC1')
    assert r.total == D('300') and r.items[0]['name'] == 'চাল ৫ কেজি' and r.items[0]['qty'] == 2
