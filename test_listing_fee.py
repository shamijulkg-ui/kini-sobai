"""লিস্টিং-ফি ক্যাটাগরি (বাড়ি ভাড়া, ফ্ল্যাট, জমি): মালিক নির্দিষ্ট ফি দিয়ে তালিকাভুক্ত করে, মেয়াদ শেষে নবায়ন,
কোনো কমিশন/পয়েন্ট নেই, অ্যাডমিন অনুমোদনের পরই ক্যাটাগরি খোলে।
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    return s


def test_cannot_list_before_category_is_listing_kind_and_fee_set():
    s = base()
    s.set_category(T0, 'বাড়িভাড়া', 0, 'বাবু')   # কমিশন % লিস্টিংয়ে অর্থহীন, ০ রাখা হলো
    try:
        s.create_listing(T0, 'L1', 'বাড়িভাড়া', 'মালিক১', '৩ বেড, ধানমন্ডি', 500)
        assert False
    except ValueError:
        pass
    s.set_kind(T0, 'বাড়িভাড়া', 'listing', 'বাবু')
    try:
        s.create_listing(T0, 'L1', 'বাড়িভাড়া', 'মালিক১', '৩ বেড, ধানমন্ডি', 500)   # ফি এখনো ঠিক হয়নি
        assert False
    except ValueError:
        pass
    s.set_listing_fee(T0, 'বাড়িভাড়া', 500, 'বাবু')
    try:
        s.create_listing(T0, 'L1', 'বাড়িভাড়া', 'মালিক১', '৩ বেড, ধানমন্ডি', 500)   # ক্যাটাগরি এখনো অনুমোদিত নয়
        assert False
    except ValueError:
        pass
    s.set_enabled(T0, 'বাড়িভাড়া', True, 'বাবু', 'কাগজপত্র যাচাই হয়েছে')
    l = s.create_listing(T0, 'L1', 'বাড়িভাড়া', 'মালিক১', '৩ বেড, ধানমন্ডি', 500)
    assert l['active'] is True


def listing_ready():
    s = base()
    s.set_category(T0, 'বাড়িভাড়া', 0, 'বাবু')
    s.set_kind(T0, 'বাড়িভাড়া', 'listing', 'বাবু')
    s.set_listing_fee(T0, 'বাড়িভাড়া', 500, 'বাবু')
    s.set_enabled(T0, 'বাড়িভাড়া', True, 'বাবু', 'কাগজপত্র যাচাই হয়েছে')
    return s


def test_wrong_fee_rejected():
    s = listing_ready()
    try:
        s.create_listing(T0, 'L1', 'বাড়িভাড়া', 'মালিক১', '৩ বেড, ধানমন্ডি', 300)
        assert False
    except ValueError:
        pass


def test_listing_earns_no_commission_or_points():
    s = listing_ready()
    s.create_listing(T0, 'L1', 'বাড়িভাড়া', 'মালিক১', '৩ বেড, ধানমন্ডি', 500)
    # কোনো engine অর্ডার তৈরি হয়নি, কোনো member buy হয়নি
    assert s._eng().orders == {}


def test_listing_expires_and_needs_renewal():
    s = listing_ready()
    s.create_listing(T0, 'L1', 'বাড়িভাড়া', 'মালিক১', '৩ বেড, ধানমন্ডি', 500)
    assert s.listing_status('L1', T0.date()) == 'active'
    # listing_days ডিফল্ট ৩০ দিন; ৩১ দিন পর মেয়াদ শেষ
    s.advance(T0 + timedelta(days=31))
    assert s.listing_status('L1', (T0 + timedelta(days=31)).date()) == 'expired'
    s.renew_listing(T0 + timedelta(days=31), 'L1', 500)
    assert s.listing_status('L1', (T0 + timedelta(days=31)).date()) == 'active'


def test_renewal_wrong_fee_rejected():
    s = listing_ready()
    s.create_listing(T0, 'L1', 'বাড়িভাড়া', 'মালিক১', '৩ বেড, ধানমন্ডি', 500)
    try:
        s.renew_listing(T0 + timedelta(days=10), 'L1', 100)
        assert False
    except ValueError:
        pass


def test_listings_replay_correctly_after_reopen():
    import os, tempfile
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    s = Service(p)
    s.join(T0, 'C', company=True)
    s.set_category(T0, 'জমি', 0, 'বাবু')
    s.set_kind(T0, 'জমি', 'listing', 'বাবু')
    s.set_listing_fee(T0, 'জমি', 2000, 'বাবু')
    s.set_enabled(T0, 'জমি', True, 'বাবু', 'কাগজ যাচাই')
    s.create_listing(T0, 'L1', 'জমি', 'মালিক২', '৫ কাঠা, সাভার', 2000)
    s.db.close()
    r = Service(p)
    assert r.market.listings['L1']['category'] == 'জমি'
    assert r.listing_status('L1', T0.date()) == 'active'
