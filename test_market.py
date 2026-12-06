"""সরবরাহকারী ও পণ্যের খাতা (বাজার/মার্কেটপ্লেস): নিবন্ধন-অনুমোদন, পণ্য যোগ, অর্ডার থেকে
কমিশন/ভ্যাট/পয়েন্ট বের হওয়া, আর সরবরাহকারীর বৃহস্পতিবারের পাওনা।
"""
from datetime import datetime, timedelta, date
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
    return s


def test_cannot_add_product_before_supplier_approved():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    try:
        s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
        assert False
    except ValueError:
        pass
    s.give_supplier_consent(T0, 'S1')
    s.approve_supplier(T0, 'S1', 'বাবু', 'কাগজ ঠিক আছে')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    assert s.market.products['P1'].price == D(320)


def test_individual_supplier_needs_nid_and_account():
    s = base()
    try:
        s.register_supplier(T0, 'S2', 'ভুল দোকান', kind='individual', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')   # এনআইডি/হিসাব ছাড়া
        assert False
    except ValueError:
        pass


def test_order_computes_commission_vat_and_points_and_pays_matching():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    o = s.market_order(T0, 'o1', 'A', 'P1', 1)
    # দাম ৩২০, কমিশন ১০% = ৩২, ভ্যাট ১৫% এর = ৪.৮০, নিট = ৩২০-৩২-৪.৮ = ২৮৩.২০
    assert o['commission'] == D('32.00')
    assert o['vat'] == D('4.8000')
    assert o['net'] == D('283.2000')
    s.advance(T0 + timedelta(hours=100))
    # পয়েন্ট ইঞ্জিনে পৌঁছেছে, A সক্রিয় হয়ে গেছে
    assert s._eng().m['A'].active is True


def test_refund_excludes_from_supplier_payable():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.market_refund(T0 + timedelta(hours=10), 'o1')   # ৭২ ঘণ্টার আগেই বাতিল
    s.advance(T0 + timedelta(hours=100))
    assert s.supplier_payable('S1', date(2026, 2, 1)) == D(0)


def test_supplier_payable_follows_thursday_cutoff():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    o = s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.advance(T0 + timedelta(hours=100))
    confirm_day = s._eng().orders['o1']['confirm_at'].date()
    pay_day = s.supplier_pay_day(confirm_day)
    assert pay_day.weekday() == 3   # বৃহস্পতিবার
    s.submit_vat_challan(datetime(pay_day.year, pay_day.month, pay_day.day), 'S1')   # এই সপ্তাহের চালান জমা
    assert s.supplier_payable('S1', pay_day - timedelta(days=1)) == D(0)   # আগের দিন পর্যন্ত এখনো না
    assert s.supplier_payable('S1', pay_day) == o['net']                    # পে-ডে-তেই চলে আসে


def test_vat_report_and_supplier_paid_log():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.advance(T0 + timedelta(hours=100))
    rep = s.vat_report(2026, 1)
    assert len(rep) == 1 and rep[0]['supplier'] == 'S1' and rep[0]['vat'] == D('4.8000')
    s.mark_supplier_paid(T0 + timedelta(days=10), 'S1', D('283.20'), 'বৃহস্পতিবারের পাঠানো')
    assert len(s.market.paid_batches) == 1


def test_replays_correctly_after_reopen():
    import os, tempfile
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    s = Service(p)
    s.join(T0, 'C', company=True); s.join(T0, 'A', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.advance(T0 + timedelta(hours=100))
    s.db.close()
    r = Service(p)
    assert r.market.products['P1'].price == D(320)
    assert r.market.orders['o1']['commission'] == D('32.00')


def test_admin_can_set_product_price():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    s.set_product_price(T0, 'P1', 280, by='বাবু', reason='চুক্তি অনুযায়ী রেট')
    assert s.market.products['P1'].price == D(280)
    # নতুন দাম অর্ডারে প্রযোজ্য হয়
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    assert s.market.orders['o1']['price'] == D(280)


def test_set_product_price_rejects_non_positive():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    try:
        s.set_product_price(T0, 'P1', 0, by='বাবু')
        assert False
    except ValueError:
        pass
    assert s.market.products['P1'].price == D(320)


def test_set_product_price_rejects_below_existing_tiers():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    s.market.set_price_tiers('P1', [(10, 300)])
    try:
        s.set_product_price(T0, 'P1', 250, by='বাবু')
        assert False
    except ValueError:
        pass
    assert s.market.products['P1'].price == D(320)


def test_supplier_can_toggle_product_active():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    assert s.market.products['P1'].active is True
    s.set_product_active(T0, 'P1', False, by='S1', reason='স্টক শেষ')
    assert s.market.products['P1'].active is False
    try:
        s.market_order(T0, 'o1', 'A', 'P1', 1)
        assert False
    except ValueError:
        pass
    s.set_product_active(T0, 'P1', True, by='S1')
    assert s.market.products['P1'].active is True
    s.market_order(T0, 'o2', 'A', 'P1', 1)
    assert s.market.orders['o2']['price'] == D(320)


def test_product_image_set_at_add_and_changed_later():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320, image='P1.jpg')
    assert s.market.products['P1'].image == 'P1.jpg'
    s.set_product_image(T0, 'P1', 'P1_new.jpg', by='S1')
    assert s.market.products['P1'].image == 'P1_new.jpg'


def test_price_change_request_needs_admin_approval():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    s.request_price_change(T0, 'R1', 'P1', 400, by='S1', reason='কাঁচামালের দাম বেড়েছে')
    # অ্যাডমিন অনুমোদন না দেওয়া পর্যন্ত আসল দাম বদলায় না
    assert s.market.products['P1'].price == D(320)
    assert s.market.price_requests['R1']['status'] == 'pending'
    s.decide_price_change(T0, 'R1', approve=True, by='বাবু', reason='ঠিক আছে')
    assert s.market.products['P1'].price == D(400)
    assert s.market.price_requests['R1']['status'] == 'approved'


def test_price_change_request_rejected_keeps_old_price():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    s.request_price_change(T0, 'R1', 'P1', 999, by='S1')
    s.decide_price_change(T0, 'R1', approve=False, by='বাবু', reason='বেশি মনে হচ্ছে')
    assert s.market.products['P1'].price == D(320)
    assert s.market.price_requests['R1']['status'] == 'rejected'


def test_cannot_decide_same_price_request_twice():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    s.request_price_change(T0, 'R1', 'P1', 400, by='S1')
    s.decide_price_change(T0, 'R1', approve=True, by='বাবু')
    try:
        s.decide_price_change(T0, 'R1', approve=False, by='বাবু')
        assert False
    except ValueError:
        pass


def test_admin_sets_supplier_type_retail_or_wholesale():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    assert s.market.suppliers['S1'].supplier_type == 'retail'
    s.set_supplier_type(T0, 'S1', 'wholesale', by='বাবু', reason='ট্রেড লাইসেন্স দেখে যাচাই করা হয়েছে')
    assert s.market.suppliers['S1'].supplier_type == 'wholesale'
    s.set_supplier_type(T0, 'S1', 'retail', by='বাবু')
    assert s.market.suppliers['S1'].supplier_type == 'retail'


def test_set_supplier_type_rejects_bad_value():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    try:
        s.set_supplier_type(T0, 'S1', 'xyz', by='বাবু')
        assert False
    except ValueError:
        pass


# ---------- কাস্টমার কয়েন (দারাজ-স্টাইল লয়্যালটি, এমএলএম পয়েন্ট থেকে আলাদা) ----------
# কয়েন শুধু সাধারণ (নন-মেম্বার) কাস্টমারদের জন্য, তাই এখানে ক্রেতা হিসেবে 'A' (base()-এ অ্যাক্টিভ
# করা সদস্য) না ব্যবহার করে 'G1' (শুধু join() করা, কখনো activate_registration হয়নি — সাধারণ কাস্টমার)
# ব্যবহার করা হয়েছে।

def _coin_shop(s):
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 1000)
    s.approve_product(T0, 'P1', 'বাবু')
    s.join(T0, 'G1', 'C')   # সাধারণ কাস্টমার: join করা আছে কিন্তু activate_registration হয়নি


def test_purchase_awards_buyer_coins_and_engagement_pool():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    pts = s.market.orders['o1']['points']
    coin_fund_total = pts * D('1.00')
    expected_buyer_coin = coin_fund_total * D('40') / D(100)
    expected_engagement = coin_fund_total * D('30') / D(100)
    assert s.coin_balance('G1', T0) == expected_buyer_coin
    assert s.market.engagement_coin_pool == expected_engagement


def test_active_member_gets_no_purchase_coins():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'A', 'P1', 1)   # A অ্যাক্টিভ সদস্য (base()-এ activate_registration করা)
    assert s.coin_balance('A', T0) == D(0)
    assert s.market.engagement_coin_pool == D(0)


def test_active_member_cannot_visit_checkin():
    s = base()
    try:
        s.coin_visit_checkin(T0, 'A')
        assert False
    except ValueError:
        pass


def test_redeem_coins_within_profit_cap_reduces_cash_due():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    bal = s.coin_balance('G1', T0)
    assert bal > 0
    o2 = s.market_order(T0, 'o2', 'G1', 'P1', 1, redeem_coins=str(bal))
    assert o2['coins_redeemed'] == bal
    assert o2['cash_due'] == o2['price'] - bal
    pts2 = o2['points']
    new_buyer_coin = pts2 * D('1.00') * D('40') / D(100)
    assert s.coin_balance('G1', T0) == new_buyer_coin   # আগেরটা খরচ হয়ে গেছে, শুধু এই অর্ডারেরটাই বাকি


def test_redeem_coins_beyond_order_profit_blocked():
    s = base()
    _coin_shop(s)
    for i in range(10):
        s.market_order(T0, f'o{i}', 'G1', 'P1', 1)
    bal = s.coin_balance('G1', T0)
    assert bal > D('10')
    try:
        s.market_order(T0, 'o_big', 'G1', 'P1', 1, redeem_coins=str(bal))
        assert False
    except ValueError:
        pass


def test_welcome_voucher_goes_to_buyer_not_sharer_only_on_first_order():
    s = base()
    _coin_shop(s)
    s.shared_market_order(T0, 'o1', 'B', 'A', 'P1', 1)   # B নতুন (নন-মেম্বার) কাস্টমার, A শেয়ার করেছিল
    assert s.coin_balance('A', T0) == D(0)               # শেয়ারকারী A কিছু পায়নি, এখন ক্রেতাই পায়
    voucher_bal = s.market.voucher_balance('B', T0)
    assert voucher_bal > 0
    bal_after_first = s.coin_balance('B', T0)
    assert bal_after_first >= voucher_bal
    s.market_order(T0, 'o2', 'B', 'P1', 1)                # B-এর দ্বিতীয় অর্ডার, সরাসরি (শেয়ার-লিংক ছাড়া)
    assert s.market.voucher_balance('B', T0) == voucher_bal   # দ্বিতীয়বার আর নতুন ভাউচার আসেনি


def test_welcome_voucher_expires_in_72_hours():
    s = base()
    _coin_shop(s)
    s.shared_market_order(T0, 'o1', 'B', 'A', 'P1', 1)
    assert s.market.voucher_balance('B', T0 + timedelta(hours=71)) > 0
    assert s.market.voucher_balance('B', T0 + timedelta(hours=73)) == D(0)


def test_visit_checkin_awards_coins_up_to_daily_limit():
    s = base()
    s.join(T0, 'G1', 'C')
    for i in range(3):
        s.coin_visit_checkin(T0 + timedelta(minutes=i), 'G1')
    assert s.coin_balance('G1', T0) > 0
    try:
        s.coin_visit_checkin(T0 + timedelta(minutes=5), 'G1')
        assert False
    except ValueError:
        pass


def test_visit_coins_expire_after_72_hours():
    s = base()
    s.join(T0, 'G1', 'C')
    s.coin_visit_checkin(T0, 'G1')
    assert s.coin_balance('G1', T0 + timedelta(hours=71)) > 0
    assert s.coin_balance('G1', T0 + timedelta(hours=73)) == D(0)


def test_refund_reverses_granted_and_redeemed_coins():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    bal1 = s.coin_balance('G1', T0)
    assert bal1 > 0
    o2 = s.market_order(T0, 'o2', 'G1', 'P1', 1, redeem_coins=str(bal1))
    assert o2['coins_redeemed'] == bal1
    bal_after_o2 = s.coin_balance('G1', T0)   # o2 নিজের কয়েনও দিয়েছে
    assert bal_after_o2 > 0
    s.market_refund(T0 + timedelta(hours=1), 'o2')
    # o2 থেকে পাওয়া কয়েন বাতিল, কিন্তু redeem করা bal1 আবার ফেরত
    assert s.coin_balance('G1', T0 + timedelta(hours=1)) == bal1


# ---------- সাপ্লায়ার রেফারেল কমিশন (টিম মেম্বার এলাকায় সাপ্লায়ার রেজিস্টার করিয়েছে) ----------

def _referral_shop(s):
    s.join(T0, 'M1', 'C')   # টিম মেম্বার যে সাপ্লায়ার রেজিস্টার করাবে
    _coin_shop(s)           # S1/P1 বানায় (super ক্যাটাগরি, দাম ১০০০, ১০% কমিশন)
    s.set_supplier_referrer(T0, 'S1', 'M1')


def test_supplier_referral_first_period_full_rate():
    s = base()
    _referral_shop(s)
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    pts = s.market.orders['o1']['points']
    s.advance(T0 + timedelta(hours=73))
    assert s._eng().balance('M1', kinds=['supplier_referral']) == (pts * D('1.00')).quantize(D('0.0001'))


def test_supplier_referral_rate_decays_each_30_days():
    s = base()
    _referral_shop(s)
    at2 = T0 + timedelta(days=31)
    s.market_order(at2, 'o1', 'A', 'P1', 1)
    pts = s.market.orders['o1']['points']
    s.advance(at2 + timedelta(hours=73))
    # ২য় মেয়াদ (দিন ৩১-৬০): ১.০০ - ০.১০ = ০.৯০ টাকা/পয়েন্ট
    assert s._eng().balance('M1', kinds=['supplier_referral']) == (pts * D('0.90')).quantize(D('0.0001'))


def test_supplier_referral_floor_rate_after_many_periods():
    s = base()
    _referral_shop(s)
    at_far = T0 + timedelta(days=400)   # অনেক মেয়াদ পার, সর্বনিম্ন ০.১০ টাকায় স্থির
    s.market_order(at_far, 'o1', 'A', 'P1', 1)
    pts = s.market.orders['o1']['points']
    s.advance(at_far + timedelta(hours=73))
    assert s._eng().balance('M1', kinds=['supplier_referral']) == (pts * D('0.10')).quantize(D('0.0001'))


def test_supplier_referral_notice_at_10_and_20_days_when_behind_target():
    s = base()
    _referral_shop(s)
    s.advance(T0 + timedelta(days=10, hours=1))
    warn1 = [n for n in s.notifications('M1') if n['kind'] == 'supplier_referral_warning']
    assert len(warn1) == 1
    s.advance(T0 + timedelta(days=20, hours=1))
    warn2 = [n for n in s.notifications('M1') if n['kind'] == 'supplier_referral_warning']
    assert len(warn2) == 2


def test_supplier_referral_deactivated_after_30_days_if_target_missed_but_shop_stays_normal():
    s = base()
    _referral_shop(s)
    s.advance(T0 + timedelta(days=29, hours=1))   # মেয়াদের ৩০তম দিন (রেজিস্ট্রেশনের দিনটাই ১ম দিন)
    assert s.market.suppliers['S1'].referral_active is False
    stopped = [n for n in s.notifications('M1') if n['kind'] == 'supplier_referral_stopped']
    assert len(stopped) == 1
    # দোকান নিজে স্বাভাবিকভাবে বিক্রি চালিয়ে যেতে পারে, শুধু আর কমিশন যাবে না
    s.market_order(T0 + timedelta(days=31), 'o1', 'A', 'P1', 1)
    pts = s.market.orders['o1']['points']
    assert pts > 0
    s.advance(T0 + timedelta(days=31, hours=73))
    assert s._eng().balance('M1', kinds=['supplier_referral']) == D(0)


def test_supplier_referral_meeting_target_avoids_notice_and_keeps_commission():
    s = base()
    _referral_shop(s)
    # ৩০ পয়েন্ট টার্গেট দ্রুত পূরণ করার জন্য বড় অর্ডার বসানো (কমিশন ১০% এ, বড় দামে যথেষ্ট পয়েন্ট আসবে)
    s.market_order(T0 + timedelta(days=1), 'o1', 'A', 'P1', 10)   # total commission অনেক বেশি পয়েন্ট দেবে
    s.advance(T0 + timedelta(days=29, hours=1))
    assert s.market.suppliers['S1'].referral_active is True
    stopped = [n for n in s.notifications('M1') if n['kind'] == 'supplier_referral_stopped']
    assert len(stopped) == 0


# ---------- রিভিউ/কমেন্ট ও ব্রাউজ-কয়েন (২৮-২৯ নভেম্বর) ----------
# ২৯ নভেম্বর: রিভিউ এখন শুধু যে প্রোডাক্টটা কিনেছে সেই দিতে পারবে (সত্য রিভিউ নিশ্চিত করতে); কয়েন প্রতি
# প্রোডাক্টে একবার করে (দৈনিক ক্যাপের ভেতরে), আগের মতো দিনে-সর্বমোট-একবার না; রিভিউতে ছবি (ঐচ্ছিক) যোগ করা যায়;
# review_approval_required সুইচ (ডিফল্ট বন্ধ) চালু থাকলে নতুন রিভিউ অ্যাডমিন-অনুমোদনের আগে পাবলিক হয় না।

def test_cannot_review_without_purchase():
    s = base()
    _coin_shop(s)
    try:
        s.submit_review(T0, 'RV1', 'P1', 'G1', 5, 'খুব ভালো পণ্য')
        assert False
    except ValueError:
        pass


def test_purchaser_can_submit_review():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    r = s.submit_review(T0, 'RV1', 'P1', 'G1', 5, 'খুব ভালো পণ্য')
    assert r['stars'] == 5
    assert s.product_reviews('P1')[0]['id'] == 'RV1'


def test_one_review_per_customer_per_product():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    s.submit_review(T0, 'RV1', 'P1', 'G1', 5, 'ভালো')
    try:
        s.submit_review(T0, 'RV2', 'P1', 'G1', 1, 'আবার চেষ্টা')
        assert False
    except ValueError:
        pass


def test_review_coin_awarded_per_product_within_daily_cap():
    s = base()
    _coin_shop(s)
    s.add_product(T0, 'P2', 'S1', 'super', 'তেল ৫ লিটার', 500)
    s.approve_product(T0, 'P2', 'বাবু')
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    s.market_order(T0, 'o2', 'G1', 'P2', 1)
    before = s.coin_balance('G1', T0)
    s.submit_review(T0, 'RV1', 'P1', 'G1', 4, 'ভালো')
    after1 = s.coin_balance('G1', T0)
    assert after1 - before == D('0.20')   # coin_review_amount=20 কয়েন = ০.২০ টাকা
    s.submit_review(T0 + timedelta(minutes=5), 'RV2', 'P2', 'G1', 3, 'মোটামুটি')
    after2 = s.coin_balance('G1', T0)
    assert after2 - after1 == D('0.20')   # দ্বিতীয় প্রোডাক্টেও আলাদা কয়েন (দৈনিক ক্যাপের ভেতরে)


def test_review_coin_capped_by_daily_engagement_cap():
    s = base()
    _coin_shop(s)
    # দৈনিক ক্যাপ ৩০০ কয়েন, ভিজিট-কয়েন (দিনে ৩ বার, ২০ কয়েন করে = ৬০) আগে নিয়ে নিলে বাকি ২৪০ কয়েন জায়গা থাকে
    for _ in range(3):
        s.coin_visit_checkin(T0, 'G1')
    assert s.coin_balance('G1', T0) == D('0.60')
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    before = s.coin_balance('G1', T0)
    s.submit_review(T0, 'RV1', 'P1', 'G1', 5, 'ভালো')
    assert s.coin_balance('G1', T0) - before == D('0.20')   # ক্যাপের ভেতরে থাকায় রিভিউ-কয়েন পেল


def test_active_member_can_review_but_gets_no_coin():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.submit_review(T0, 'RV1', 'P1', 'A', 4, 'ঠিক আছে')   # A অ্যাক্টিভ সদস্য
    assert s.coin_balance('A', T0) == D(0)
    assert s.product_reviews('P1')[0]['mid'] == 'A'


def test_review_edit_and_delete():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    s.submit_review(T0, 'RV1', 'P1', 'G1', 2, 'ভালো না')
    s.edit_review(T0, 'RV1', 'G1', 4, 'আসলে ঠিকই আছে')
    assert s.market.reviews['RV1']['stars'] == 4
    try:
        s.edit_review(T0, 'RV1', 'OTHER', 1, 'জাল')   # অন্যের রিভিউ এডিট করা যাবে না
        assert False
    except ValueError:
        pass
    s.delete_review(T0, 'RV1', 'G1')   # নিজে মুছতে পারবে
    assert s.product_reviews('P1') == []


def test_admin_can_delete_abusive_review():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    s.submit_review(T0, 'RV1', 'P1', 'G1', 1, 'গালিগালাজ')
    s.delete_review(T0, 'RV1')   # mid=None হলে অ্যাডমিনের মোছা
    assert s.product_reviews('P1') == []


def test_high_negative_review_rate_flagged():
    s = base()
    _coin_shop(s)
    for i in range(10):
        mid = f'G{i+2}'
        s.join(T0, mid, 'C')
        s.market_order(T0, f'o{i}', mid, 'P1', 1)
        s.submit_review(T0, f'RV{i}', 'P1', mid, 2 if i < 2 else 5, 'রিভিউ')   # ১০টার মধ্যে ২টা নেগেটিভ = ২০%
    alerts = s.fraud_alerts(T0)
    assert any(a['type'] == 'high_negative_review_rate' and a['supplier'] == 'S1' for a in alerts)


def test_review_with_photos():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    r = s.submit_review(T0, 'RV1', 'P1', 'G1', 5, 'ছবিসহ রিভিউ', photos=['rv1_1.jpg', 'rv1_2.jpg'])
    assert r['photos'] == ['rv1_1.jpg', 'rv1_2.jpg']
    s.edit_review(T0, 'RV1', 'G1', 4, 'ছবি বদলালাম', photos=['rv1_new.jpg'])
    assert s.market.reviews['RV1']['photos'] == ['rv1_new.jpg']


def test_review_photos_capped_at_three():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    r = s.submit_review(T0, 'RV1', 'P1', 'G1', 5, 'অনেক ছবি', photos=['a.jpg', 'b.jpg', 'c.jpg', 'd.jpg'])
    assert r['photos'] == ['a.jpg', 'b.jpg', 'c.jpg']   # সর্বোচ্চ ৩টা, বাকিগুলো বাদ


def test_negative_review_notifies_supplier_immediately():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    s.submit_review(T0, 'RV1', 'P1', 'G1', 2, 'খারাপ অভিজ্ঞতা')   # review_negative_max_stars=2, তাই নোটিফিকেশন যাবে
    notifs = s.supplier_notifications('S1')
    assert any(n['kind'] == 'negative_review' for n in notifs)


def test_good_review_does_not_notify_supplier():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    s.submit_review(T0, 'RV1', 'P1', 'G1', 5, 'চমৎকার')
    notifs = s.supplier_notifications('S1')
    assert not any(n['kind'] == 'negative_review' for n in notifs)


def test_supplier_can_reply_to_own_product_review():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    s.submit_review(T0, 'RV1', 'P1', 'G1', 3, 'মোটামুটি')
    r = s.reply_review(T0, 'RV1', 'S1', 'ধন্যবাদ, পরের বার আরও ভালো করব।')
    assert r['reply'] == 'ধন্যবাদ, পরের বার আরও ভালো করব।'
    # আবার কল করলে রিপ্লাই এডিট হয়
    r2 = s.reply_review(T0, 'RV1', 'S1', 'আপডেট করা উত্তর')
    assert s.market.reviews['RV1']['reply'] == 'আপডেট করা উত্তর'


def test_supplier_cannot_reply_to_others_product_review():
    s = base()
    _coin_shop(s)
    s.register_supplier(T0, 'S2', 'অন্য দোকান', kind='individual', nid='SNID2', account='বিকাশ-২', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S2'); s.approve_supplier(T0, 'S2', 'বাবু')
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    s.submit_review(T0, 'RV1', 'P1', 'G1', 3, 'মোটামুটি')
    try:
        s.reply_review(T0, 'RV1', 'S2', 'এটা আসলে আমার প্রোডাক্টও না')
        assert False
    except ValueError:
        pass


def test_review_comment_blocked_for_phone_number():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    try:
        s.submit_review(T0, 'RV1', 'P1', 'G1', 5, 'ভালো, আমাকে কল দিন ০১৭১২৩৪৫৬৭৮')
        assert False
    except ValueError:
        pass
    assert s.product_reviews('P1', include_pending=True) == []


def test_review_comment_blocked_for_social_keyword():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    try:
        s.submit_review(T0, 'RV1', 'P1', 'G1', 5, 'আমার ফেসবুকে নক দিয়েন')
        assert False
    except ValueError:
        pass


def test_review_edit_blocked_for_contact_info():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    s.submit_review(T0, 'RV1', 'P1', 'G1', 4, 'ভালো')
    try:
        s.edit_review(T0, 'RV1', 'G1', 5, 'whatsapp এ মেসেজ দিয়েন')
        assert False
    except ValueError:
        pass
    assert s.market.reviews['RV1']['comment'] == 'ভালো'   # এডিট প্রত্যাখ্যাত, পুরনো মন্তব্যই থাকলো


def test_supplier_reply_blocked_for_contact_info():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    s.submit_review(T0, 'RV1', 'P1', 'G1', 3, 'মোটামুটি')
    try:
        s.reply_review(T0, 'RV1', 'S1', 'সরাসরি ০১৮৯৮৭৬৫৪৩২১ নম্বরে যোগাযোগ করুন')
        assert False
    except ValueError:
        pass
    assert s.market.reviews['RV1']['reply'] is None


def test_review_comment_with_ordinary_short_numbers_allowed():
    s = base()
    _coin_shop(s)
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    r = s.submit_review(T0, 'RV1', 'P1', 'G1', 5, '৩ দিনে ডেলিভারি পেয়েছি, ভালো মানের ২ পিস কিনেছিলাম')
    assert r['stars'] == 5


def test_review_coin_withheld_once_daily_cap_exceeded():
    s = base()
    _coin_shop(s)
    s.set_setting(T0, 'coin_daily_cap', 25, 'বাবু', reason='টেস্ট')   # ক্যাপ এত কম যে একটা রিভিউ-কয়েনও ধরবে না পুরো ২য়টা
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    before = s.coin_balance('G1', T0)
    s.submit_review(T0, 'RV1', 'P1', 'G1', 5, 'ভালো')
    after = s.coin_balance('G1', T0)
    assert after - before == D('0.20')   # প্রথমটা ক্যাপের (২৫) ভেতরে এঁটে যায় (২০ ≤ ২৫)
    s.add_product(T0, 'P2', 'S1', 'super', 'তেল ৫ লিটার', 500)
    s.approve_product(T0, 'P2', 'বাবু')
    s.market_order(T0, 'o2', 'G1', 'P2', 1)
    before2 = s.coin_balance('G1', T0)
    s.submit_review(T0, 'RV2', 'P2', 'G1', 5, 'ভালো')
    assert s.coin_balance('G1', T0) == before2   # দ্বিতীয়টা ক্যাপ ছাড়িয়ে যেত (২০+২০>২৫), তাই কয়েন পায়নি
    assert s.product_reviews('P2')[0]['id'] == 'RV2'   # তবে রিভিউটা ঠিকই জমা হয়েছে, শুধু কয়েন না


def test_review_approval_required_switch():
    s = base()
    _coin_shop(s)
    s.set_setting(T0, 'review_approval_required', True, 'বাবু', reason='টেস্ট')
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    rid, coins = s.market.submit_review('RV1', 'P1', 'G1', 5, 'ভালো', T0, s._eng(), s.settings)
    assert s.product_reviews('P1') == []           # অনুমোদনের আগে কেউ দেখবে না
    assert s.product_reviews('P1', include_pending=True)[0]['id'] == 'RV1'
    assert s.pending_reviews()[0]['id'] == 'RV1'
    s.approve_review(T0, 'RV1')
    assert s.product_reviews('P1')[0]['id'] == 'RV1'
    assert s.pending_reviews() == []


def test_all_reviews_lists_public_and_pending_but_not_deleted():
    s = base()
    _coin_shop(s)
    s.add_product(T0, 'P2', 'S1', 'super', 'তেল ৫ লিটার', 500)
    s.approve_product(T0, 'P2', 'বাবু')
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    s.market_order(T0, 'o2', 'G1', 'P2', 1)
    s.submit_review(T0, 'RV1', 'P1', 'G1', 5, 'ভালো')
    s.submit_review(T0, 'RV2', 'P2', 'G1', 2, 'খারাপ')
    s.delete_review(T0, 'RV2')
    ids = {r['id'] for r in s.all_reviews()}
    assert ids == {'RV1'}   # মোছা রিভিউ বাদ


def test_admin_can_bulk_delete_reviews():
    s = base()
    _coin_shop(s)
    s.add_product(T0, 'P2', 'S1', 'super', 'তেল ৫ লিটার', 500)
    s.approve_product(T0, 'P2', 'বাবু')
    s.market_order(T0, 'o1', 'G1', 'P1', 1)
    s.market_order(T0, 'o2', 'G1', 'P2', 1)
    s.submit_review(T0, 'RV1', 'P1', 'G1', 1, 'গালিগালাজ')
    s.submit_review(T0, 'RV2', 'P2', 'G1', 1, 'আবারও গালিগালাজ')
    for rid in ['RV1', 'RV2']:
        s.delete_review(T0, rid)
    assert s.all_reviews() == []


def test_browse_coin_awarded_once_per_unique_product_with_min_dwell_time():
    s = base()
    _coin_shop(s)
    s.add_product(T0, 'P2', 'S1', 'super', 'তেল ৫ লিটার', 500)
    s.approve_product(T0, 'P2', 'বাবু')
    s.browse_product(T0, 'P1', 'G1', 3)     # ৩ সেকেন্ড, ন্যূনতম ১০ সেকেন্ডের কম — কয়েন নেই
    assert s.coin_balance('G1', T0) == D(0)
    s.browse_product(T0, 'P1', 'G1', 15)    # এবার যথেষ্ট সময়
    assert s.coin_balance('G1', T0) == D('0.05')   # coin_browse_amount=5 কয়েন
    s.browse_product(T0, 'P1', 'G1', 15)    # একই প্রোডাক্ট আবার — নতুন কয়েন নেই
    assert s.coin_balance('G1', T0) == D('0.05')
    s.browse_product(T0, 'P2', 'G1', 15)    # ভিন্ন প্রোডাক্ট — আরেকটা কয়েন
    assert s.coin_balance('G1', T0) == D('0.10')


def test_browse_coin_capped_at_max_unique_products_per_day():
    s = base()
    _coin_shop(s)
    for i in range(12):
        pid = f'P{i+1}'
        s.add_product(T0, pid, 'S1', 'super', f'প্রোডাক্ট {i}', 100)
        s.approve_product(T0, pid, 'বাবু')
        s.browse_product(T0, pid, 'G1', 15)
    assert s.coin_balance('G1', T0) == D('0.50')   # coin_browse_max_per_day=10 টা প্রোডাক্ট পর্যন্তই


def test_active_member_browsing_gets_no_coin():
    s = base()
    _coin_shop(s)
    s.browse_product(T0, 'P1', 'A', 15)
    assert s.coin_balance('A', T0) == D(0)


# ---------- ফিজিক্যাল/ইন-পার্সন দোকানের কমিশন % — ওটিপি-যাচাই সম্মতি (২৮ নভেম্বর) ----------

def _phone_shop(s):
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1',
                         account='বিকাশ-সাপ্লায়ার', phone='01799990000', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1')
    s.approve_supplier(T0, 'S1', 'বাবু', 'কাগজ ঠিক আছে')
    return s


def test_commission_pct_blocked_without_otp():
    s = base()
    _phone_shop(s)
    try:
        s.set_supplier_commission_pct(T0, 'S1', 9, 'বাবু', reason='দোকানির সাথে কথা বলে ঠিক হলো')
        assert False
    except ValueError:
        pass


def test_commission_pct_set_after_correct_otp():
    s = base()
    _phone_shop(s)
    code = s.request_supplier_otp(T0, 'S1', 'commission_pct')
    assert s.sms.sent[-1]['to'] == '01799990000'
    s.verify_supplier_otp(T0, 'S1', 'commission_pct', code)
    s.set_supplier_commission_pct(T0, 'S1', 9, 'বাবু', reason='দোকানির সাথে কথা বলে ঠিক হলো')
    assert s.settings.categories['S1'] == D(9)


def test_commission_pct_wrong_otp_code_rejected():
    s = base()
    _phone_shop(s)
    s.request_supplier_otp(T0, 'S1', 'commission_pct')
    try:
        s.verify_supplier_otp(T0, 'S1', 'commission_pct', '000000')
        assert False
    except ValueError:
        pass
    try:
        s.set_supplier_commission_pct(T0, 'S1', 9, 'বাবু')
        assert False
    except ValueError:
        pass


def test_commission_pct_otp_one_time_use():
    s = base()
    _phone_shop(s)
    code = s.request_supplier_otp(T0, 'S1', 'commission_pct')
    s.verify_supplier_otp(T0, 'S1', 'commission_pct', code)
    s.set_supplier_commission_pct(T0, 'S1', 9, 'বাবু')
    # একই ওটিপি দিয়ে দ্বিতীয়বার % বদলানো যাবে না — নতুন করে ওটিপি লাগবে
    try:
        s.set_supplier_commission_pct(T0, 'S1', 7, 'বাবু')
        assert False
    except ValueError:
        pass


def test_commission_pct_otp_expires():
    s = base()
    _phone_shop(s)
    code = s.request_supplier_otp(T0, 'S1', 'commission_pct')
    s.verify_supplier_otp(T0, 'S1', 'commission_pct', code)
    later = T0 + timedelta(minutes=int(s.settings.val.get('otp_expiry_minutes', 5)) + 1)
    try:
        s.set_supplier_commission_pct(later, 'S1', 9, 'বাবু')
        assert False
    except ValueError:
        pass


# ---------- ফিজিক্যাল দোকান রেজিস্ট্রেশন: ফোন ও কমিশন-মোড বাধ্যতামূলক (২৮ নভেম্বর) ----------

def test_physical_shop_requires_phone():
    s = base()
    try:
        s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1',
                             account='বিকাশ-সাপ্লায়ার', physical=True, commission_mode='fixed', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
        assert False
    except ValueError:
        pass


def test_physical_shop_requires_commission_mode():
    s = base()
    try:
        s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1',
                             account='বিকাশ-সাপ্লায়ার', phone='01799990000', physical=True, division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
        assert False
    except ValueError:
        pass


def test_physical_shop_registers_fine_with_phone_and_mode():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1',
                         account='বিকাশ-সাপ্লায়ার', phone='01799990000', physical=True, commission_mode='fixed',
                         map_link='https://www.google.com/maps/place/X/@23.78,90.27,17z', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    sup = s.market.suppliers['S1']
    assert sup.physical and sup.commission_mode == 'fixed' and sup.phone == '01799990000'
    assert sup.lat == 23.78 and sup.lng == 90.27


def test_physical_shop_requires_map_link():
    s = base()
    try:
        s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার',
                             phone='01799990000', physical=True, commission_mode='fixed', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
        assert False
    except ValueError:
        pass


def test_physical_shop_rejects_shortened_map_link():
    s = base()
    try:
        s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার',
                             phone='01799990000', physical=True, commission_mode='fixed',
                             map_link='https://maps.app.goo.gl/shortABC', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
        assert False
    except ValueError:
        pass


def test_non_physical_supplier_unaffected_by_new_fields():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    sup = s.market.suppliers['S1']
    assert not sup.physical and sup.commission_mode is None and sup.phone is None


# ---------- মার্জিন প্রস্তাব (২৮ নভেম্বর) ----------

def _shop_with_product(s):
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার',
                         phone='01799990000', physical=True, commission_mode='fixed',
                         map_link='https://www.google.com/maps/place/X/@23.78,90.27,17z', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1')
    s.approve_supplier(T0, 'S1', 'বাবু', 'কাগজ ঠিক আছে')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)


def test_margin_proposal_direct_pct():
    s = base()
    _shop_with_product(s)
    s.submit_margin_proposal(T0, 'MP1', 'S1', 'P1', 'প্রাণ', margin_pct=20)
    mp = s.market.margin_proposals['MP1']
    assert mp.margin_pct == D('20') and mp.brand == 'প্রাণ'


def test_margin_proposal_computed_from_cost_and_sale():
    s = base()
    _shop_with_product(s)
    s.submit_margin_proposal(T0, 'MP1', 'S1', 'P1', 'প্রাণ', cost_price=80, sale_price=100)
    mp = s.market.margin_proposals['MP1']
    assert mp.margin_pct == D('20')   # (100-80)/100*100


def test_margin_proposal_needs_margin_or_cost_sale():
    s = base()
    _shop_with_product(s)
    try:
        s.submit_margin_proposal(T0, 'MP1', 'S1', 'P1', 'প্রাণ')
        assert False
    except ValueError:
        pass


def test_margin_proposal_rejects_cost_above_sale():
    s = base()
    _shop_with_product(s)
    try:
        s.submit_margin_proposal(T0, 'MP1', 'S1', 'P1', 'প্রাণ', cost_price=110, sale_price=100)
        assert False
    except ValueError:
        pass


def test_margin_proposal_needs_brand():
    s = base()
    _shop_with_product(s)
    try:
        s.submit_margin_proposal(T0, 'MP1', 'S1', 'P1', '', margin_pct=20)
        assert False
    except ValueError:
        pass


def test_margin_proposal_product_must_belong_to_shop():
    s = base()
    _shop_with_product(s)
    s.register_supplier(T0, 'S2', 'করিম স্টোর', kind='individual', nid='SNID2', account='বিকাশ-২',
                         phone='01799990001', physical=True, commission_mode='fixed',
                         map_link='https://www.google.com/maps/place/Y/@23.70,90.40,17z', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S2')
    s.approve_supplier(T0, 'S2', 'বাবু', 'কাগজ ঠিক আছে')
    try:
        s.submit_margin_proposal(T0, 'MP1', 'S2', 'P1', 'প্রাণ', margin_pct=20)   # P1 আসলে S1-এর
        assert False
    except ValueError:
        pass


def test_margin_proposal_replays_correctly(tmp_path):
    path = str(tmp_path / 'margin.db')
    s = Service(path)
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    s.set_category(T0, 'super', 10, 'বাবু')
    _shop_with_product(s)
    s.submit_margin_proposal(T0, 'MP1', 'S1', 'P1', 'প্রাণ', margin_pct=20)
    s.db.close()

    s2 = Service(path)
    assert s2.market.margin_proposals['MP1'].margin_pct == D('20')


# ---------- দোকানদারের নোটিফিকেশন বার ----------

def _approved_shop(s, sid='S1'):
    s.register_supplier(T0, sid, 'করিম স্টোর', kind='individual', nid=f'NID-{sid}', account=f'বিকাশ-{sid}',
                         phone='01799990001', physical=True, commission_mode='product',
                         map_link='https://www.google.com/maps/place/X/@23.78,90.27,17z', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, sid)
    s.approve_supplier(T0, sid, 'বাবু', 'ঠিক আছে')
    return sid


def test_supplier_notification_via_receipt_link():
    s = base()
    _approved_shop(s)
    items = [dict(product='P1', name='চাল', qty=1, price='150')]
    s.instore_record_receipt(T0, 'RC1', 'S1', 'A', items, total='150')
    # রসিদ নোটিফিকেশন কাস্টমারকে (A) যায়, দোকানদারকে (S1) না — এটা নিশ্চিত করা
    assert s.supplier_notifications('S1') == []


def test_admin_notify_single_supplier():
    s = base()
    _approved_shop(s)
    s.admin_notify(T0, 'supplier', 'তোমার কাগজ আপডেট করতে হবে', target='S1')
    rows = s.supplier_notifications('S1')
    assert len(rows) == 1 and 'কাগজ আপডেট' in rows[0]['text']
    assert s.supplier_notifications_unread_count('S1') == 1


def test_admin_notify_single_supplier_unknown_target_rejected():
    s = base()
    _approved_shop(s)
    try:
        s.admin_notify(T0, 'supplier', 'বার্তা', target='NOPE')
        assert False
    except ValueError:
        pass


def test_admin_notify_all_suppliers_reaches_only_suppliers():
    s = base()
    _approved_shop(s, 'S1')
    _approved_shop(s, 'S2')
    s.admin_notify(T0, 'all_suppliers', 'ঈদ উপলক্ষে বন্ধ থাকবে')
    assert len(s.supplier_notifications('S1')) == 1
    assert len(s.supplier_notifications('S2')) == 1
    assert s.notifications('A') == []   # কাস্টমার কিছু পায়নি


def test_admin_notify_all_members_reaches_only_members():
    s = base()
    _approved_shop(s)
    s.admin_notify(T0, 'all_members', 'নতুন অফার এসেছে')
    assert len(s.notifications('A')) == 1
    assert s.supplier_notifications('S1') == []   # দোকানদার কিছু পায়নি


def test_admin_notify_single_member():
    s = base()
    s.join(T0, 'B', 'C')
    s.admin_notify(T0, 'member', 'তোমার জন্য বিশেষ বার্তা', target='A')
    assert len(s.notifications('A')) == 1
    assert s.notifications('B') == []


def test_admin_notify_empty_text_rejected():
    s = base()
    try:
        s.admin_notify(T0, 'all_members', '   ')
        assert False
    except ValueError:
        pass


def test_admin_notify_bad_audience_rejected():
    s = base()
    try:
        s.admin_notify(T0, 'everyone', 'বার্তা')
        assert False
    except ValueError:
        pass


def test_supplier_notification_mark_read_and_delete():
    s = base()
    _approved_shop(s)
    s.admin_notify(T0, 'supplier', 'বার্তা ১', target='S1')
    nid = s.supplier_notifications('S1')[0]['id']
    s.mark_supplier_notification_read(T0, nid, 'S1')
    assert s.supplier_notifications_unread_count('S1') == 0
    s.delete_supplier_notification(T0, nid, 'S1')
    assert s.supplier_notifications('S1') == []


def test_supplier_notification_ownership_enforced():
    s = base()
    _approved_shop(s, 'S1')
    _approved_shop(s, 'S2')
    s.admin_notify(T0, 'supplier', 'শুধু S1-এর জন্য', target='S1')
    nid = s.supplier_notifications('S1')[0]['id']
    try:
        s.mark_supplier_notification_read(T0, nid, 'S2')
        assert False
    except ValueError:
        pass
    try:
        s.delete_supplier_notification(T0, nid, 'S2')
        assert False
    except ValueError:
        pass


def test_clear_supplier_notifications_only_clears_that_shop():
    s = base()
    _approved_shop(s, 'S1')
    _approved_shop(s, 'S2')
    s.admin_notify(T0, 'all_suppliers', 'সবাইকে বার্তা')
    s.clear_supplier_notifications(T0, 'S1')
    assert s.supplier_notifications('S1') == []
    assert len(s.supplier_notifications('S2')) == 1


def test_admin_notify_replays_correctly(tmp_path):
    path = str(tmp_path / 'notify.db')
    s = Service(path)
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    s.set_category(T0, 'super', 10, 'বাবু')
    _approved_shop(s)
    s.admin_notify(T0, 'all_members', 'টেস্ট ঘোষণা')
    s.admin_notify(T0, 'supplier', 'দোকানের জন্য বার্তা', target='S1')
    s.db.close()

    s2 = Service(path)
    assert len(s2.notifications('A')) == 1
    assert len(s2.supplier_notifications('S1')) == 1


# ৩ ডিসেম্বর — অনুমোদনের সময় নিজস্ব বারকোড (EAN-13) বসে যাওয়ার টেস্ট
from market import ean13_check_digit, ean13_bars


def test_ean13_check_digit_known_value():
    # প্রমিত পরীক্ষার বারকোড (৪০০৬৩৮১৩৩৩৯৩১) — শেষ অঙ্কটাই চেক-অঙ্ক
    assert ean13_check_digit('400638133393') == '1'


def test_ean13_bars_length_and_rejects_bad_check_digit():
    bars = ean13_bars('4006381333931')
    assert len(bars) == 95
    assert set(bars) == {'0', '1'}
    try:
        ean13_bars('4006381333939')  # ভুল চেক-অঙ্ক
        assert False
    except ValueError:
        pass


def test_product_gets_internal_barcode_on_approval():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    assert s.market.products['P1'].barcode is None   # অনুমোদনের আগে নেই
    s.approve_product(T0, 'P1', 'বাবু')
    bc = s.market.products['P1'].barcode
    assert bc is not None
    assert len(bc) == 13 and bc.isdigit()
    assert bc.startswith('20')   # অভ্যন্তরীণ-ব্যবহারের সংরক্ষিত রেঞ্জ
    assert ean13_check_digit(bc[:12]) == bc[12]


def test_each_product_gets_a_unique_barcode():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.add_product(T0, 'P2', 'S1', 'super', 'ডাল ২ কেজি', 220)
    s.approve_product(T0, 'P1', 'বাবু')
    s.approve_product(T0, 'P2', 'বাবু')
    assert s.market.products['P1'].barcode != s.market.products['P2'].barcode


def test_approving_again_does_not_change_existing_barcode():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    bc1 = s.market.products['P1'].barcode
    s.approve_product(T0, 'P1', 'বাবু', 'আবার')
    assert s.market.products['P1'].barcode == bc1


def test_barcode_survives_replay(tmp_path):
    path = str(tmp_path / 'barcode.db')
    s = Service(path)
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    s.set_category(T0, 'super', 10, 'বাবু')
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    bc = s.market.products['P1'].barcode
    s.db.close()

    s2 = Service(path)
    assert s2.market.products['P1'].barcode == bc


# ৩ ডিসেম্বর — দোকানদারের নিজের ক্রয়মূল্য (cost_price), শুধু তার "আমার হিসাব" পাতার জন্য
def test_add_product_with_cost_price():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320, cost_price=280)
    assert s.market.products['P1'].cost_price == D(280)


def test_add_product_rejects_cost_price_not_below_price():
    s = base()
    _approved_shop(s, 'S1')
    try:
        s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320, cost_price=320)
        assert False
    except ValueError:
        pass


def test_add_product_cost_price_optional():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    assert s.market.products['P1'].cost_price is None


def test_supplier_can_set_and_clear_cost_price():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.set_product_cost_price(T0, 'P1', 'S1', 280)
    assert s.market.products['P1'].cost_price == D(280)
    s.set_product_cost_price(T0, 'P1', 'S1', None)
    assert s.market.products['P1'].cost_price is None


def test_cannot_set_cost_price_on_another_shops_product():
    s = base()
    _approved_shop(s, 'S1')
    _approved_shop(s, 'S2')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    try:
        s.set_product_cost_price(T0, 'P1', 'S2', 280)
        assert False
    except ValueError:
        pass


# ---------- দোকানদারের নিজে-বসানো ম্যানুফ্যাকচারার বারকোড (ক্যামেরা-স্ক্যানের জন্য, ৩ ডিসেম্বর) ----------

def test_supplier_can_set_manufacturer_barcode():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'চিপস', 20)
    s.set_product_barcode(T0, 'P1', 'S1', '8964000123456')
    assert s.market.products['P1'].barcode == '8964000123456'


def test_set_product_barcode_rejects_non_digits_or_bad_length():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'চিপস', 20)
    for bad in ('89640ABC123', '123', '1' * 20):
        try:
            s.set_product_barcode(T0, 'P1', 'S1', bad)
            assert False
        except ValueError:
            pass


def test_supplier_can_clear_barcode():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'চিপস', 20)
    s.set_product_barcode(T0, 'P1', 'S1', '8964000123456')
    s.set_product_barcode(T0, 'P1', 'S1', None)
    assert s.market.products['P1'].barcode is None


def test_cannot_set_barcode_on_another_shops_product():
    s = base()
    _approved_shop(s, 'S1')
    _approved_shop(s, 'S2')
    s.add_product(T0, 'P1', 'S1', 'super', 'চিপস', 20)
    try:
        s.set_product_barcode(T0, 'P1', 'S2', '8964000123456')
        assert False
    except ValueError:
        pass


def test_same_shop_cannot_reuse_barcode_on_two_products():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'চিপস', 20)
    s.add_product(T0, 'P2', 'S1', 'super', 'বিস্কুট', 15)
    s.set_product_barcode(T0, 'P1', 'S1', '8964000123456')
    try:
        s.set_product_barcode(T0, 'P2', 'S1', '8964000123456')
        assert False
    except ValueError:
        pass


def test_two_different_shops_can_share_the_same_manufacturer_barcode():
    s = base()
    _approved_shop(s, 'S1')
    _approved_shop(s, 'S2')
    s.add_product(T0, 'P1', 'S1', 'super', 'চিপস', 20)
    s.add_product(T0, 'P2', 'S2', 'super', 'চিপস', 22)
    s.set_product_barcode(T0, 'P1', 'S1', '8964000123456')
    s.set_product_barcode(T0, 'P2', 'S2', '8964000123456')   # দুই দোকান একই বারকোডের একই পণ্য রাখতে পারবে
    assert s.market.products['P1'].barcode == s.market.products['P2'].barcode == '8964000123456'


def test_find_product_by_barcode_is_scoped_per_shop():
    s = base()
    _approved_shop(s, 'S1')
    _approved_shop(s, 'S2')
    s.add_product(T0, 'P1', 'S1', 'super', 'চিপস', 20)
    s.add_product(T0, 'P2', 'S2', 'super', 'চিপস', 22)
    s.approve_product(T0, 'P1', by='BABU')
    s.approve_product(T0, 'P2', by='BABU')
    s.set_product_barcode(T0, 'P1', 'S1', '8964000123456')
    s.set_product_barcode(T0, 'P2', 'S2', '8964000123456')
    assert s.find_product_by_barcode('S1', '8964000123456').id == 'P1'
    assert s.find_product_by_barcode('S2', '8964000123456').id == 'P2'
    assert s.find_product_by_barcode('S1', '0000000000000') is None


def test_manufacturer_barcode_survives_auto_assign_on_approval():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'চিপস', 20)
    s.set_product_barcode(T0, 'P1', 'S1', '8964000123456')
    s.approve_product(T0, 'P1', by='BABU')
    assert s.market.products['P1'].barcode == '8964000123456'   # অভ্যন্তরীণ বারকোড চাপিয়ে দেয়নি


# ---------- দোকানদারের নোটিফিকেশন-ইনবক্সে ৪টা নতুন সংকেত (৩ ডিসেম্বর) ----------

def test_product_approval_notifies_supplier():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    assert s.supplier_notifications('S1') == []
    s.approve_product(T0, 'P1', 'বাবু')
    rows = s.supplier_notifications('S1')
    assert len(rows) == 1
    assert 'চাল ৫ কেজি' in rows[0]['text']
    assert 'অনুমোদন' in rows[0]['text']
    assert '৳' not in rows[0]['text']   # টাকার হিসাব থাকবে না, শুধু কী ঘটলো সেটুকু
    assert rows[0]['link'] == 'P1'


def test_new_online_order_notifies_supplier_without_money_details():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    s.supplier_notifications('S1')  # অনুমোদনের নোটিফিকেশন আগেই আছে, নতুন অর্ডারেরটা যোগ হবে এরপর
    s.market_order(T0, 'o1', 'A', 'P1', 2)
    rows = s.supplier_notifications('S1')
    order_rows = [r for r in rows if 'অর্ডার' in r['text']]
    assert len(order_rows) == 1
    assert 'চাল ৫ কেজি' in order_rows[0]['text']
    assert '২' in order_rows[0]['text'] or '2' in order_rows[0]['text']
    assert '৩২০' not in order_rows[0]['text']   # দামের হিসাব নেই
    assert '৩২' not in order_rows[0]['text']    # কমিশনও নেই
    assert order_rows[0]['link'] == 'o1'


def test_new_booking_notifies_supplier():
    s = base()
    s.set_category(T0, 'হোটেল', 10, 'বাবু')
    s.set_kind(T0, 'হোটেল', 'timed', 'বাবু')
    s.register_supplier(T0, 'S1', 'সি বিচ রিসোর্ট', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'HOTEL1', 'S1', 'হোটেল', 'ডিলাক্স রুম ১ রাত', 2000, capacity=1)
    s.approve_product(T0, 'HOTEL1', 'বাবু')
    start = T0 + timedelta(days=20)
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start)
    rows = s.supplier_notifications('S1')
    booking_rows = [r for r in rows if 'বুকিং' in r['text']]
    assert len(booking_rows) == 1
    assert 'ডিলাক্স রুম ১ রাত' in booking_rows[0]['text']
    assert booking_rows[0]['link'] == 'B1'


def test_price_change_approval_notifies_supplier_with_new_price():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    s.request_price_change(T0, 'R1', 'P1', 350, 'S1', 'দাম বেড়েছে')
    s.decide_price_change(T0, 'R1', True, 'বাবু')
    rows = s.supplier_notifications('S1')
    decided_rows = [r for r in rows if 'দাম বদলের অনুরোধ' in r['text']]
    assert len(decided_rows) == 1
    assert 'অনুমোদন' in decided_rows[0]['text']
    assert '350' in decided_rows[0]['text']
    assert decided_rows[0]['link'] == 'P1'


def test_price_change_rejection_notifies_supplier_with_reason():
    s = base()
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    s.request_price_change(T0, 'R1', 'P1', 350, 'S1', 'দাম বেড়েছে')
    s.decide_price_change(T0, 'R1', False, 'বাবু', reason='বাজারদর যাচাই হয়নি')
    rows = s.supplier_notifications('S1')
    decided_rows = [r for r in rows if 'দাম বদলের অনুরোধ' in r['text']]
    assert len(decided_rows) == 1
    assert 'বাতিল' in decided_rows[0]['text']
    assert 'বাজারদর যাচাই হয়নি' in decided_rows[0]['text']


# ---------- ঐচ্ছিক মজুদ/স্টক হিসাব (৩ ডিসেম্বর) ----------

def test_stock_not_set_means_unlimited():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    assert s.market.products['P1'].stock is None
    s.market_order(T0, 'o1', 'A', 'P1', 50)   # স্টক না বসালে যত খুশি কেনা যাবে
    assert s.market.products['P1'].stock is None


def test_setting_stock_decrements_on_online_order():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    s.set_product_stock(T0, 'P1', 'S1', 50, unit='কেজি')
    s.market_order(T0, 'o1', 'A', 'P1', 3)
    assert s.market.products['P1'].stock == 47
    assert s.market.products['P1'].unit == 'কেজি'


def test_order_blocked_when_stock_insufficient():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    s.set_product_stock(T0, 'P1', 'S1', 5, unit='কেজি')
    try:
        s.market_order(T0, 'o1', 'A', 'P1', 10)
        assert False
    except ValueError:
        pass
    assert s.market.products['P1'].stock == 5   # ব্যর্থ অর্ডারে স্টক কমেনি


def test_refund_restores_stock_for_online_order():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    s.set_product_stock(T0, 'P1', 'S1', 10, unit='কেজি')
    s.market_order(T0, 'o1', 'A', 'P1', 4)
    assert s.market.products['P1'].stock == 6
    s.market_refund(T0 + timedelta(hours=1), 'o1')
    assert s.market.products['P1'].stock == 10


def test_consume_stock_checks_all_before_decrementing_any():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.add_product(T0, 'P2', 'S1', 'super', 'পেঁয়াজ', 60)
    s.approve_product(T0, 'P1', 'বাবু')
    s.approve_product(T0, 'P2', 'বাবু')
    s.set_product_stock(T0, 'P1', 'S1', 10, unit='কেজি')
    s.set_product_stock(T0, 'P2', 'S1', 2, unit='কেজি')
    try:
        s.consume_stock(T0, [('P1', 5), ('P2', 5)])   # P2-তে যথেষ্ট নেই
        assert False
    except ValueError:
        pass
    assert s.market.products['P1'].stock == 10   # P1 আগেই কমে যায়নি
    assert s.market.products['P2'].stock == 2


def test_consume_stock_succeeds_when_all_sufficient():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    s.set_product_stock(T0, 'P1', 'S1', 10, unit='কেজি')
    s.consume_stock(T0, [('P1', 4)])
    assert s.market.products['P1'].stock == 6


def test_cannot_set_stock_on_another_shops_product():
    s = base()
    _approved_shop(s, 'S1')
    _approved_shop(s, 'S2')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    try:
        s.set_product_stock(T0, 'P1', 'S2', 10)
        assert False
    except ValueError:
        pass


def test_clearing_stock_makes_it_unlimited_again():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    s.set_product_stock(T0, 'P1', 'S1', 5, unit='কেজি')
    s.set_product_stock(T0, 'P1', 'S1', None)
    assert s.market.products['P1'].stock is None


# ---------- প্রিয় তালিকা (উইশলিস্ট, ৩ ডিসেম্বর) ----------

def test_toggle_favorite_adds_then_removes():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    assert s.toggle_favorite(T0, 'M1', 'P1') is True
    assert s.favorites_for('M1') == {'P1'}
    assert s.toggle_favorite(T0, 'M1', 'P1') is False
    assert s.favorites_for('M1') == set()


def test_favorites_are_per_member():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    s.toggle_favorite(T0, 'M1', 'P1')
    assert s.favorites_for('M2') == set()
    assert s.favorites_for('M1') == {'P1'}


def test_favoriting_nonexistent_product_raises():
    s = base()
    try:
        s.toggle_favorite(T0, 'M1', 'NOPE')
        assert False
    except KeyError:
        pass
    assert s.favorites_for('M1') == set()


# ---------- সাম্প্রতিক দেখা প্রোডাক্ট (৩ ডিসেম্বর) ----------

def test_recently_viewed_newest_first():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.add_product(T0, 'P2', 'S1', 'super', 'পেঁয়াজ', 40)
    s.approve_product(T0, 'P1', 'বাবু'); s.approve_product(T0, 'P2', 'বাবু')
    s.record_view('M1', 'P1')
    s.record_view('M1', 'P2')
    assert s.recently_viewed_for('M1') == ['P2', 'P1']


def test_recently_viewed_rewatching_moves_to_front_without_duplicate():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.add_product(T0, 'P2', 'S1', 'super', 'পেঁয়াজ', 40)
    s.approve_product(T0, 'P1', 'বাবু'); s.approve_product(T0, 'P2', 'বাবু')
    s.record_view('M1', 'P1')
    s.record_view('M1', 'P2')
    s.record_view('M1', 'P1')
    assert s.recently_viewed_for('M1') == ['P1', 'P2']


def test_recently_viewed_capped_at_ten():
    s = base()
    _approved_shop(s, 'S1')
    for i in range(12):
        s.add_product(T0, f'P{i}', 'S1', 'super', f'প্রোডাক্ট {i}', 30)
        s.approve_product(T0, f'P{i}', 'বাবু')
        s.record_view('M1', f'P{i}')
    assert len(s.recently_viewed_for('M1')) == 10
    assert s.recently_viewed_for('M1')[0] == 'P11'   # সবচেয়ে সাম্প্রতিক
    assert 'P0' not in s.recently_viewed_for('M1')   # সবচেয়ে পুরনোটা বাদ পড়েছে
    assert 'P1' not in s.recently_viewed_for('M1')


def test_recently_viewed_is_per_member():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    s.record_view('M1', 'P1')
    assert s.recently_viewed_for('M2') == []
    assert s.recently_viewed_for('M1') == ['P1']


def test_recently_viewed_skips_unapproved_or_inactive_products():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    s.record_view('M1', 'P1')
    s.market.products['P1'].active = False
    assert s.recently_viewed_for('M1') == []


def test_recording_view_of_nonexistent_product_is_ignored():
    s = base()
    s.record_view('M1', 'NOPE')
    assert s.recently_viewed_for('M1') == []


# ---------- কম-স্টক সতর্কতা (৩ ডিসেম্বর) ----------

def _low_stock_notifs(s, sid):
    return [n for n in s.supplier_notifications(sid) if n['kind'] == 'low_stock']


def test_low_stock_notifies_once_when_crossing_threshold():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    s.set_product_stock(T0, 'P1', 'S1', 5, unit='কেজি')
    s.market_order(T0, 'o1', 'A', 'P1', 1)   # ৫ -> ৪, থ্রেশহোল্ড (৩) এখনো ছাড়ায়নি
    assert _low_stock_notifs(s, 'S1') == []
    s.market_order(T0, 'o2', 'A', 'P1', 2)   # ৪ -> ২, থ্রেশহোল্ডে/নিচে নামলো — একবার নোটিফিকেশন
    notifs = _low_stock_notifs(s, 'S1')
    assert len(notifs) == 1
    assert 'আলু' in notifs[0]['text']
    assert '2' in notifs[0]['text']


def test_low_stock_does_not_repeat_while_still_low():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    s.set_product_stock(T0, 'P1', 'S1', 3, unit='কেজি')
    s.market_order(T0, 'o1', 'A', 'P1', 1)   # ৩ -> ২, নোটিফিকেশন যাবে
    assert len(_low_stock_notifs(s, 'S1')) == 1
    s.market_order(T0, 'o2', 'A', 'P1', 1)   # ২ -> ১, আগেই নোটিফাই হয়েছে, আবার যাবে না
    assert len(_low_stock_notifs(s, 'S1')) == 1


def test_low_stock_notifies_again_after_restock_above_threshold():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    s.set_product_stock(T0, 'P1', 'S1', 3, unit='কেজি')
    s.market_order(T0, 'o1', 'A', 'P1', 1)   # ৩ -> ২, নোটিফিকেশন
    assert len(_low_stock_notifs(s, 'S1')) == 1
    s.set_product_stock(T0, 'P1', 'S1', 20, unit='কেজি')   # রিস্টক, থ্রেশহোল্ডের অনেক উপরে
    s.market_order(T0, 'o2', 'A', 'P1', 18)   # ২০ -> ২, আবার নিচে নামলো — নতুন নোটিফিকেশন
    assert len(_low_stock_notifs(s, 'S1')) == 2


def test_low_stock_via_consume_stock_pos_sale():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    s.set_product_stock(T0, 'P1', 'S1', 4, unit='কেজি')
    s.consume_stock(T0, [('P1', 2)])   # ৪ -> ২, থ্রেশহোল্ডে নামলো
    assert len(_low_stock_notifs(s, 'S1')) == 1


def test_refund_resets_low_stock_flag_when_restored_above_threshold():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    s.set_product_stock(T0, 'P1', 'S1', 5, unit='কেজি')
    s.market_order(T0, 'o1', 'A', 'P1', 4)   # ৫ -> ১, নোটিফিকেশন
    assert len(_low_stock_notifs(s, 'S1')) == 1
    s.market_refund(T0 + timedelta(hours=1), 'o1')   # ১ -> ৫, থ্রেশহোল্ডের উপরে ফিরে গেলো
    s.market_order(T0 + timedelta(hours=2), 'o2', 'A', 'P1', 4)   # ৫ -> ১, আবার নিচে — নতুন নোটিফিকেশন
    assert len(_low_stock_notifs(s, 'S1')) == 2


def test_no_low_stock_notification_for_unlimited_stock():
    s = base()
    _approved_shop(s, 'S1')
    s.add_product(T0, 'P1', 'S1', 'super', 'আলু', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    s.market_order(T0, 'o1', 'A', 'P1', 100)   # স্টক বসানো হয়নি — সীমাহীন
    assert _low_stock_notifs(s, 'S1') == []
