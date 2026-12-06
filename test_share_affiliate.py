"""শেয়ার-অ্যাফিলিয়েট: সদস্য প্রোডাক্ট শেয়ার করলে রেডি লিংক+লেখা পায়; সেই লিংকে নতুন কাস্টমার কিনলে
সে স্বয়ংক্রিয়ভাবে শেয়ারকারীর অধীনে রেজিস্টার হয়ে যায় (আলাদা অনুমতি/ধাপ ছাড়াই), আর আগে থেকে
সদস্য হলে তার নিজের পুরনো অবস্থান/রেফারার অপরিবর্তিত থাকে। এনআইডি/ঠিকানা শুধু উইথড্রর সময় লাগে।
"""
from datetime import timedelta, datetime
from decimal import Decimal as D
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')          # A = যে শেয়ার করবে
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চকলেট বক্স', 300)   # ৩০০ টাকা × ১০% কমিশন = ৩০ টাকা = ১ পয়েন্ট
    s.approve_product(T0, 'P1', 'বাবু')
    return s


def test_share_content_has_link_and_product_info():
    s = base()
    c = s.share_content('A', 'P1')
    assert c['link'] == 'https://kinisobai.com/p/P1?ref=A'
    assert 'চকলেট বক্স' in c['text'] and 'P1?ref=A' in c['text']
    assert c['price'] == '300'


def test_new_customer_via_shared_link_autojoins_under_sharer():
    s = base()
    o = s.shared_market_order(T0, 'o1', 'D', 'A', 'P1', 1)
    assert o['buyer'] == 'D'
    e = s._eng()
    assert 'D' in e.m
    assert e.m['D'].referrer == 'A'          # D শেয়ারকারী Aর অধীনে বসে গেছে


def test_sharer_gets_referral_commission_after_order_confirms():
    s = base()
    s.shared_market_order(T0, 'o1', 'D', 'A', 'P1', 1)
    s.advance(T0 + timedelta(hours=73))      # ৭২ ঘণ্টা পার, অর্ডার নিশ্চিত
    e = s._eng()
    referral = e.balance('A', kinds=['referral'])
    assert referral == D('1.00')             # ১ পয়েন্টের অর্ডার: referral_per_point = ১.০০


def test_existing_member_via_shared_link_keeps_own_referrer():
    s = base()
    s.join(T0, 'B', 'C')                     # B আগে থেকেই Cর অধীনে সদস্য
    o = s.shared_market_order(T0, 'o1', 'B', 'A', 'P1', 1)
    assert o['buyer'] == 'B'
    e = s._eng()
    assert e.m['B'].referrer == 'C'          # A-এর শেয়ার লিংক দিয়ে কিনলেও রেফারার বদলায়নি


def test_shared_order_fails_for_unknown_sharer():
    s = base()
    try:
        s.shared_market_order(T0, 'o1', 'D', 'NOBODY', 'P1', 1)
        assert False
    except ValueError:
        pass


def test_sharer_can_withdraw_only_after_kyc_not_before():
    """নিবন্ধন/অ্যাক্টিভেশনে এনআইডি লাগে না (২০২৬-১১-২৫ সিদ্ধান্ত): শুধু উইথড্রর সময় activate_registration() লাগবে।
    A আগে নিজে একবার কিনে সক্রিয় (সবুজ) হয়েছে, তারপর D-এর শেয়ার-কেনা থেকে রেফার কমিশন পায়।"""
    s = base()
    s.market_order(T0, 'o0', 'A', 'P1', 1)                 # A নিজে সক্রিয় হলো
    s.shared_market_order(T0, 'o1', 'D', 'A', 'P1', 1)      # D কিনলো A-এর শেয়ার লিংকে, A রেফার কমিশন পাবে
    at = T0 + timedelta(hours=73)
    s.advance(at)
    e = s._eng()
    assert e.balance('A', kinds=['referral']) > D(0)
    assert e.withdrawable('A', at.date()) == D(0)           # কেওয়াইসি ছাড়া তোলা যাবে না (টাকা জমেই থাকে)
    s.preregister(T0, 'A', 'করিম', phone='01800000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='ANID1')
    assert e.withdrawable('A', at.date()) > D(0)            # এখন তোলা যাবে


def test_shared_order_replays_correctly_after_reopen():
    import os, tempfile
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    s = Service(p)
    s.join(T0, 'C', company=True); s.join(T0, 'A', 'C')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চকলেট বক্স', 30)
    s.approve_product(T0, 'P1', 'বাবু')
    s.shared_market_order(T0, 'o1', 'D', 'A', 'P1', 1)
    s.db.close()
    r = Service(p)
    assert r._eng().m['D'].referrer == 'A'
    assert r.market.orders['o1']['buyer'] == 'D'
