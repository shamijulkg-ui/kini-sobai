"""ফিজিক্যাল পার্টনারের প্রিপেইড টপ-আপ সিস্টেম (২৯ নভেম্বর, ২ ডিসেম্বরে পয়েন্ট থেকে টাকায় ফিরিয়ে আনা হয়েছে):
দোকানদার আগে থেকে টাকার ব্যালেন্স রিচার্জ করে রাখলে, প্রতি বিক্রিতে কমিশন+ভ্যাটের টাকা সেখান থেকেই সরাসরি
কাটা হয় — দৈনিক বকেয়া জমে না, কাস্টমার সরাসরি দোকানদারকে নগদ দিলেও সমস্যা নেই। অ্যাডমিন টাকা (বিকাশ/ব্যাংক)
পেয়ে রিচার্জ করলে সরাসরি টাকায়ই ব্যালেন্সে যোগ হয়। দোকানদার এখন প্রতি বিক্রিতে ক্যাটাগরি, বিক্রির টাকা,
কমিশন %, কাটা টাকা — সবই খোলাখুলি দেখে (২ ডিসেম্বর সিদ্ধান্ত: শুধু ক্যাটাগরি-কমিশন রেট প্রকাশ পায়, ভেতরের
MLM পয়েন্ট-বিভাজন না, তাই ঝুঁকি কম)। অ্যাডমিন সুইচ (shop_topup_enabled) চালু না থাকলে কোনো দোকানকে এই
মোডে রাখা যাবে না। gateway মোডও একই কাঠামোতে (এখনো শুধু কাঠামো, আসল সংযোগ নেই)।
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from service import Service
from test_instore import base

T0 = datetime(2026, 1, 1, 10, 0)


def _topup_shop(s):
    s.market.suppliers['SHOP1'].physical = True   # test_instore.base()-এর দোকানটা physical না, এখানে দরকার
    s.set_setting(T0, 'shop_topup_enabled', True, 'বাবু', 'টপ-আপ পরীক্ষা')
    s.set_settlement_mode(T0, 'SHOP1', 'topup')
    return s


def test_cannot_switch_to_topup_while_switch_is_off():
    s = base()
    try:
        s.set_settlement_mode(T0, 'SHOP1', 'topup')
        assert False
    except ValueError:
        pass


def test_switch_to_topup_mode_and_recharge():
    """৳৫০০ রিচার্জ করলে ব্যালেন্সেও ৳৫০০ই যোগ হয় — কোনো রূপান্তর নেই।"""
    s = base()
    _topup_shop(s)
    assert s.market.suppliers['SHOP1'].settlement_mode == 'topup'
    bal = s.topup_add(T0, 'SHOP1', 500, note='বিকাশে পাওয়া গেছে')
    assert bal == D('500')
    assert s.topup_balance('SHOP1') == D('500')


def test_sale_deducts_commission_from_balance_not_daily_owed():
    s = base()
    _topup_shop(s)
    s.topup_add(T0, 'SHOP1', 100, note='রিচার্জ')
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)   # কমিশন ৩০ + ভ্যাট ৪.৫০ = ৩৪.৫০ টাকা
    s.instore_confirm(T0 + timedelta(minutes=5), 'IS1')
    assert s.topup_balance('SHOP1') == D('65.50')       # ১০০ − ৩৪.৫০
    assert s.instore_owed('SHOP1') == D(0)               # দৈনিক বকেয়ায় কিছুই জমেনি
    assert s.instore_owed_list() == []


def test_topup_deduction_includes_vat_on_commission():
    """৩০ নভেম্বর সিদ্ধান্ত (আগের দিন থেকে চলমান): কমিশনের উপর ভ্যাটও (ডিফল্ট ১৫%, vat_payer='supplier')
    টপ-আপ ব্যালেন্স থেকে কাটা হবে — কে আসলে এই ভ্যাট সরকারকে জমা দেবে (কোম্পানি না দোকান) সেটা হিসাবরক্ষক
    এখনো নিশ্চিত করেননি, তাই নিরাপত্তার জন্য কমিশন+ভ্যাট দুটোই টাকায় সরাসরি কাটা হয়।"""
    s = base()
    _topup_shop(s)
    s.topup_add(T0, 'SHOP1', 1000)
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
    s.instore_confirm(T0 + timedelta(minutes=5), 'IS1')
    sale = s.instore.sales['IS1']
    assert sale.commission == D('30.00')
    assert sale.vat_on_supplier == D('4.50')
    assert sale.topup_amount_deducted == D('34.50')
    assert s.topup_balance('SHOP1') == D('1000') - D('34.50')


def test_submit_blocked_when_balance_insufficient():
    s = base()
    _topup_shop(s)
    s.topup_add(T0, 'SHOP1', 10, note='সামান্য রিচার্জ')   # ৩০০ টাকার বিলে ৩৪.৫০ টাকা লাগবে, যথেষ্ট না
    try:
        s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
        assert False
    except ValueError:
        pass
    assert 'IS1' not in s.instore.sales


def test_recharge_unblocks_submission():
    s = base()
    _topup_shop(s)
    s.topup_add(T0, 'SHOP1', 10)
    try:
        s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
        assert False
    except ValueError:
        pass
    s.topup_add(T0, 'SHOP1', 100)   # এখন ব্যালেন্স ৳১১০, যথেষ্ট
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
    assert s.instore.sales['IS1'].status == 'pending'


def test_refund_credits_back_to_topup_balance():
    """ফেরতে ঠিক যে টাকা কাটা হয়েছিল (সেলের রেকর্ডে সংরক্ষিত) সেটাই ফেরত যায় — ব্যালেন্স একদম আগের জায়গায় ফিরে আসে।"""
    s = base()
    _topup_shop(s)
    s.topup_add(T0, 'SHOP1', 100)
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
    s.instore_confirm(T0 + timedelta(minutes=5), 'IS1')
    assert s.topup_balance('SHOP1') == D('65.50')
    s.instore_refund(T0 + timedelta(hours=1), 'IS1')
    assert s.topup_balance('SHOP1') == D('100')


def test_topup_ledger_records_sale_and_refund_details():
    """২ ডিসেম্বর: দোকানদারের স্ক্রিনেও এখন ক্যাটাগরি/কমিশন%/ভ্যাট/টাকা খোলাখুলি দেখানো হয়, আর অ্যাডমিনের
    জন্যও একই বিস্তারিত লগে থাকে — প্যাচ হলে বুঝিয়ে দেওয়ার জন্য।"""
    s = base()
    _topup_shop(s)
    s.topup_add(T0, 'SHOP1', 1000, note='বিকাশে পাওয়া গেছে')
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
    s.instore_confirm(T0 + timedelta(minutes=5), 'IS1')
    s.instore_refund(T0 + timedelta(hours=1), 'IS1')
    ledger = s.topup_ledger('SHOP1')
    assert [e['kind'] for e in ledger] == ['recharge', 'sale', 'refund']
    sale_e = ledger[1]
    assert sale_e['sale_id'] == 'IS1'
    assert sale_e['category'] == 'super'
    assert sale_e['pct'] == D('10')
    assert sale_e['commission'] == D('30.00')
    assert sale_e['vat'] == D('4.50')
    assert sale_e['amount_taka'] == D('34.50')
    refund_e = ledger[2]
    assert refund_e['sale_id'] == 'IS1'
    assert refund_e['amount_taka'] == D('34.50')
    assert refund_e['balance_after'] == D('1000')   # একদম রিচার্জের সময়কার ব্যালেন্সে ফিরে এসেছে


def test_topup_shop_never_gets_owed_based_pos_lock():
    """টপ-আপ মোডে instore_owed_limit (দৈনিক বকেয়া সীমা) প্রযোজ্য না — শুধু ব্যালেন্স কম থাকলেই আটকায়।"""
    s = base()
    s.set_setting(T0, 'instore_owed_limit', D(1), 'বাবু', 'খুব কম সীমা')   # সাধারণ মোডে হলে সাথে সাথেই লক হতো
    _topup_shop(s)
    s.topup_add(T0, 'SHOP1', 1000)
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
    s.instore_confirm(T0 + timedelta(minutes=5), 'IS1')
    s.instore_submit(T0, 'IS2', 'SHOP1', 'A', 'super', 300)   # বকেয়া-সীমা না, ব্যালেন্সই আসল কথা
    assert s.instore.sales['IS2'].status == 'pending'


def test_daily_due_shop_unaffected_by_topup_feature():
    """পুরনো দোকান (daily_due মোডে, ডিফল্ট) আগের মতোই টাকায় চলবে — টপ-আপ ফিচারের কোনো প্রভাব নেই।"""
    s = base()
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
    s.instore_confirm(T0 + timedelta(minutes=5), 'IS1')
    assert s.instore_owed('SHOP1') == D('34.50')   # কমিশন ৩০ + ভ্যাট ৪.৫০ — daily_due মোডে এখনো টাকায়
    assert s.topup_balance('SHOP1') == D(0)


def test_gateway_mode_requires_its_own_switch():
    s = base()
    s.market.suppliers['SHOP1'].physical = True
    try:
        s.set_settlement_mode(T0, 'SHOP1', 'gateway')
        assert False
    except ValueError:
        pass
    s.set_setting(T0, 'gateway_payment_enabled', True, 'বাবু', 'ভবিষ্যতের জন্য কাঠামো প্রস্তুত')
    s.set_settlement_mode(T0, 'SHOP1', 'gateway')
    assert s.market.suppliers['SHOP1'].settlement_mode == 'gateway'


def test_replays_correctly_after_reopen(tmp_path):
    path = str(tmp_path / 'topup.db')
    s = Service(path)
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'SHOP1', 'করিম সুপারশপ', kind='individual', nid='SNID1', account='বিকাশ-শপ', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত',
                         physical=True, commission_mode='fixed', phone='01800000000',
                         map_link='https://maps.google.com/?q=23.7,90.4')
    s.give_supplier_consent(T0, 'SHOP1')
    s.approve_supplier(T0, 'SHOP1', 'বাবু', 'কাগজ ঠিক আছে')
    s.set_setting(T0, 'shop_topup_enabled', True, 'বাবু', 'পরীক্ষা')
    s.set_settlement_mode(T0, 'SHOP1', 'topup')
    s.topup_add(T0, 'SHOP1', 500, note='বিকাশে পাওয়া গেছে')
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
    s.instore_confirm(T0 + timedelta(minutes=5), 'IS1')
    s.db.close()

    s2 = Service(path)
    assert s2.market.suppliers['SHOP1'].settlement_mode == 'topup'
    assert s2.topup_balance('SHOP1') == D('465.50')   # ৫০০ − ৩৪.৫০
    assert len(s2.topup_log()) == 2   # ১টা রিচার্জ + ১টা বিক্রি-কর্তন
    ledger = s2.topup_ledger('SHOP1')
    assert [e['kind'] for e in ledger] == ['recharge', 'sale']
    assert ledger[0]['balance_after'] == D('500')
    assert ledger[1]['balance_after'] == D('465.50')
    assert ledger[1]['amount_taka'] == D('34.50')
