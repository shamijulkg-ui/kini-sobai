"""ক্যাশ উইথড্র (২৯ নভেম্বর): বিকাশ/ব্যাংক "সেন্ড মানি" ছাড়াও মেম্বার দুইভাবে ক্যাশে টাকা তুলতে পারবে —
(১) অফিস থেকে সরাসরি (অ্যাডমিন OTP+NID যাচাই করে সাধারণ pay_withdrawal দিয়েই পরিশোধ করে, আলাদা কোড লাগে না),
(২) পার্টনার দোকান থেকে — মেম্বার একটা পিকআপ-ওটিপি পায়, দোকানে দেখালে দোকানদার সেটা যাচাই করে ক্যাশ দেয়,
    আর সাথে সাথে দোকানদারের নিজের হিসাবে (টপ-আপ হলে পয়েন্ট, দৈনিক-বকেয়া হলে বকেয়া-ছাড়) সমপরিমাণ + বোনাস
    ক্রেডিট হয়ে যায় — দোকানদারের আসল ক্ষতি হয় না, উল্টো একটু বাড়তি লাভ হয়। দুটো পথই অ্যাডমিন সুইচ দিয়ে
    আলাদাভাবে চালু/বন্ধ করা যায়, বিকাশ সেন্ড-মানির খরচ বাঁচানোর জন্য।
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from test_instore import base

T0 = datetime(2026, 1, 1, 10, 0)


def _withdrawable_base():
    s = base()
    s.buy(T0, 'O1', 'A', 5)
    s.advance(T0 + timedelta(hours=100))
    return s, T0 + timedelta(hours=100)


def _otp(s, at, mid, purpose='withdraw'):
    code = s.request_otp(at, mid, purpose)
    s.verify_otp(at, mid, purpose, code)


def _make_topup_shop(s, at):
    """cash_shop এখন শুধু টপ-আপ মোডের দোকানের জন্য (daily_due-এ owed কম থাকলে ক্রেডিট হারিয়ে যেত)।"""
    s.market.suppliers['SHOP1'].physical = True
    s.set_setting(at, 'shop_topup_enabled', True, 'বাবু', 'টপ-আপ পরীক্ষা')
    s.set_settlement_mode(at, 'SHOP1', 'topup')


def test_cash_office_blocked_unless_switch_on():
    s, t1 = _withdrawable_base()
    _otp(s, t1, 'A')
    try:
        s.withdraw(t1, 'A', D('5'), method='cash_office')
        assert False
    except ValueError:
        pass
    s.set_setting(t1, 'cash_withdraw_office_enabled', True, 'বাবু', 'অফিস ক্যাশ চালু')
    _otp(s, t1, 'A')
    wid = s.withdraw(t1, 'A', D('5'), method='cash_office')
    w = s._eng().withdrawals[wid]
    assert w['method'] == 'cash_office' and w['status'] == 'pending'
    # অফিস-ক্যাশ: অ্যাডমিন যথারীতি pay_withdrawal দিয়েই পরিশোধ করে, আলাদা ওটিপি/দোকান লাগে না
    s.pay_withdrawal(t1, wid, D(0))
    assert s._eng().withdrawals[wid]['status'] == 'paid'


def test_cash_shop_blocked_unless_switch_on():
    s, t1 = _withdrawable_base()
    _otp(s, t1, 'A')
    try:
        s.withdraw(t1, 'A', D('5'), method='cash_shop', shop='SHOP1')
        assert False
    except ValueError:
        pass


def test_cash_shop_requires_shop():
    s, t1 = _withdrawable_base()
    s.set_setting(t1, 'cash_withdraw_shop_enabled', True, 'বাবু', 'দোকান ক্যাশ চালু')
    _otp(s, t1, 'A')
    try:
        s.withdraw(t1, 'A', D('5'), method='cash_shop', shop=None)
        assert False
    except ValueError:
        pass


def test_cash_shop_generates_pickup_otp_and_confirm_pays_member():
    s, t1 = _withdrawable_base()
    _make_topup_shop(s, t1)
    s.set_setting(t1, 'cash_withdraw_shop_enabled', True, 'বাবু', 'দোকান ক্যাশ চালু')
    _otp(s, t1, 'A')
    wid = s.withdraw(t1, 'A', D('10'), method='cash_shop', shop='SHOP1')
    w = s._eng().withdrawals[wid]
    assert w['method'] == 'cash_shop' and w['shop'] == 'SHOP1' and w['status'] == 'pending'
    assert w['pickup_otp'] is not None and len(w['pickup_otp']) == 4

    amount = s.confirm_cash_shop_withdraw(t1 + timedelta(minutes=5), 'SHOP1', 'A', w['pickup_otp'])
    assert amount == D('10')
    w2 = s._eng().withdrawals[wid]
    assert w2['status'] == 'paid'
    assert w2['charge'] == D(0)          # দোকান-বোনাসের খরচ মেম্বারের উপর যায় না
    assert w2['net'] == D('10')


def test_cash_shop_confirm_credits_shop_topup_balance_with_bonus():
    """দৈনিক-বকেয়া দোকান টপ-আপ মোডে বদলানো, ১০ টাকা ক্যাশ-আউটে ডিফল্ট ০.৫% বোনাসসহ = ১০.০৫ টাকা
    সরাসরি দোকানের টপ-আপ ব্যালেন্সে টাকায় ক্রেডিট হয় (২ ডিসেম্বর: কোনো পয়েন্ট-রূপান্তর নেই)।"""
    s, t1 = _withdrawable_base()
    _make_topup_shop(s, t1)
    s.set_setting(t1, 'cash_withdraw_shop_enabled', True, 'বাবু', 'দোকান ক্যাশ চালু')
    _otp(s, t1, 'A')
    wid = s.withdraw(t1, 'A', D('10'), method='cash_shop', shop='SHOP1')
    otp = s._eng().withdrawals[wid]['pickup_otp']

    assert s.market.topup_balance_of('SHOP1') == D(0)
    s.confirm_cash_shop_withdraw(t1 + timedelta(minutes=5), 'SHOP1', 'A', otp)
    assert s.market.topup_balance_of('SHOP1') == D('10.05')


def test_cash_shop_rejected_for_daily_due_mode_shop():
    """দৈনিক-বকেয়া (ডিফল্ট) মোডের দোকান থেকে ক্যাশ-উইথড্র করা যাবে না — কারণ শুধু টপ-আপ মোডেই
    ক্রেডিটটা কোনো টাকা না হারিয়ে পুরোপুরি জমা হয় (daily_due-এর owed শূন্য/কম থাকলে mark_paid()-এর
    ফ্লোরে বাড়তি ক্রেডিট হারিয়ে যেত), তাই আগেই আটকে দেওয়া হয়।"""
    s, t1 = _withdrawable_base()
    assert s.market.suppliers['SHOP1'].settlement_mode == 'daily_due'
    s.set_setting(t1, 'cash_withdraw_shop_enabled', True, 'বাবু', 'দোকান ক্যাশ চালু')
    _otp(s, t1, 'A')
    try:
        s.withdraw(t1, 'A', D('10'), method='cash_shop', shop='SHOP1')
        assert False
    except ValueError:
        pass


def test_wrong_otp_or_wrong_shop_rejected():
    s, t1 = _withdrawable_base()
    _make_topup_shop(s, t1)
    s.set_setting(t1, 'cash_withdraw_shop_enabled', True, 'বাবু', 'দোকান ক্যাশ চালু')
    _otp(s, t1, 'A')
    wid = s.withdraw(t1, 'A', D('10'), method='cash_shop', shop='SHOP1')
    try:
        s.confirm_cash_shop_withdraw(t1, 'SHOP1', 'A', '0000')
        assert False
    except ValueError:
        pass
    assert s._eng().withdrawals[wid]['status'] == 'pending'


def test_cannot_confirm_twice():
    s, t1 = _withdrawable_base()
    _make_topup_shop(s, t1)
    s.set_setting(t1, 'cash_withdraw_shop_enabled', True, 'বাবু', 'দোকান ক্যাশ চালু')
    _otp(s, t1, 'A')
    wid = s.withdraw(t1, 'A', D('10'), method='cash_shop', shop='SHOP1')
    otp = s._eng().withdrawals[wid]['pickup_otp']
    s.confirm_cash_shop_withdraw(t1, 'SHOP1', 'A', otp)
    try:
        s.confirm_cash_shop_withdraw(t1, 'SHOP1', 'A', otp)
        assert False
    except ValueError:
        pass


def test_replays_correctly_after_reopen():
    import os, tempfile
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    from service import Service
    s = Service(p)
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'SHOP1', 'করিম সুপারশপ', kind='individual', nid='SNID1', account='বিকাশ-শপ',
                         division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত',
                         physical=True, phone='01777000000', commission_mode='product',
                         map_link='https://maps.google.com/?q=23.78,90.40')
    s.give_supplier_consent(T0, 'SHOP1')
    s.approve_supplier(T0, 'SHOP1', 'বাবু', 'কাগজ ঠিক আছে')
    s.set_setting(T0, 'shop_topup_enabled', True, 'বাবু', 'টপ-আপ পরীক্ষা')
    s.set_settlement_mode(T0, 'SHOP1', 'topup')
    s.buy(T0, 'O1', 'A', 5)
    s.advance(T0 + timedelta(hours=100))
    t1 = T0 + timedelta(hours=100)
    s.set_setting(t1, 'cash_withdraw_shop_enabled', True, 'বাবু', 'দোকান ক্যাশ চালু')
    _otp(s, t1, 'A')
    wid = s.withdraw(t1, 'A', D('10'), method='cash_shop', shop='SHOP1')
    otp = s._eng().withdrawals[wid]['pickup_otp']
    s.confirm_cash_shop_withdraw(t1 + timedelta(minutes=5), 'SHOP1', 'A', otp)
    bal_after = s.market.topup_balance_of('SHOP1')
    s.db.close()

    s2 = Service(p)
    assert s2._eng().withdrawals[wid]['status'] == 'paid'
    assert s2._eng().withdrawals[wid]['pickup_otp'] == otp
    assert s2.market.topup_balance_of('SHOP1') == bal_after
