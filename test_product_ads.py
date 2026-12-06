"""সাপ্লায়ারের প্রোডাক্ট-বিজ্ঞাপন: বিদ্যমান (মার্কেটে আগে থেকে থাকা) প্রোডাক্টকে ১/৩/৭/১০ ছবির প্যাকেজে
বুস্ট করা, ফ্ল্যাট ফি (কমিশন/পয়েন্ট নেই), প্যাকেজ অনুযায়ী মেয়াদ, মেয়াদ শেষে স্বয়ংক্রিয় নিষ্ক্রিয়।
পেমেন্ট এখন ম্যানুয়াল (অ্যাডমিন বিকাশ/নগদে টাকা পেয়ে verify_ad_payment() ডাকলে তখন সক্রিয় হয়);
পরে গেটওয়ে বসলে (HttpAdPayment) একই কোডে create_ad()-এই সাথে সাথে সক্রিয় হয়ে যাবে।
"""
from datetime import timedelta, datetime
from decimal import Decimal as D
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চকলেট বক্স', 300)
    s.approve_product(T0, 'P1', 'বাবু')
    return s


def test_ad_package_fee_not_set_blocks_creation():
    s = base()
    try:
        s.create_ad(T0, 'AD1', 'P1', 1, 50)
        assert False
    except ValueError:
        pass


def test_ad_package_must_be_one_of_the_four_sizes():
    s = base()
    try:
        s.set_ad_package(T0, 5, 100, 10, 'বাবু')
        assert False
    except ValueError:
        pass


def test_create_ad_with_wrong_fee_rejected():
    s = base()
    s.set_ad_package(T0, 1, 50, 3, 'বাবু')
    try:
        s.create_ad(T0, 'AD1', 'P1', 1, 40)
        assert False
    except ValueError:
        pass


def test_create_ad_starts_pending_until_admin_verifies_manual_payment():
    s = base()
    s.set_ad_package(T0, 1, 50, 3, 'বাবু')
    a = s.create_ad(T0, 'AD1', 'P1', 1, 50, note='বিকাশ ট্রানজেকশন: 8N7X2K')
    assert a['active'] is False
    assert s.ad_status('AD1', T0.date()) == 'pending_payment'
    v = s.verify_ad_payment(T0, 'AD1')         # অ্যাডমিন বিকাশে টাকা পেয়ে যাচাই করলো
    assert v['active'] is True
    assert s.ad_status('AD1', T0.date()) == 'active'
    assert v['expires_at'] == T0.date() + timedelta(days=3)


def test_cannot_verify_same_ad_payment_twice():
    s = base()
    s.set_ad_package(T0, 1, 50, 3, 'বাবু')
    s.create_ad(T0, 'AD1', 'P1', 1, 50)
    s.verify_ad_payment(T0, 'AD1')
    try:
        s.verify_ad_payment(T0, 'AD1')
        assert False
    except ValueError:
        pass


def test_create_ad_sets_package_duration_after_verification():
    s = base()
    s.set_ad_package(T0, 1, 50, 3, 'বাবু')
    s.set_ad_package(T0, 10, 400, 30, 'বাবু')
    s.create_ad(T0, 'AD1', 'P1', 1, 50)
    s.create_ad(T0, 'AD2', 'P1', 10, 400)
    a1 = s.verify_ad_payment(T0, 'AD1')
    a10 = s.verify_ad_payment(T0, 'AD2')
    assert a1['expires_at'] == T0.date() + timedelta(days=3)
    assert a10['expires_at'] == T0.date() + timedelta(days=30)


def test_ad_expires_automatically_via_advance():
    s = base()
    s.set_ad_package(T0, 1, 50, 3, 'বাবু')
    s.create_ad(T0, 'AD1', 'P1', 1, 50)
    s.verify_ad_payment(T0, 'AD1')
    s.advance(T0 + timedelta(days=4))
    assert s.ad_status('AD1', (T0 + timedelta(days=4)).date()) == 'expired'


def test_active_ads_lists_only_currently_active_with_product_name():
    s = base()
    s.set_ad_package(T0, 1, 50, 3, 'বাবু')
    s.set_ad_package(T0, 10, 400, 30, 'বাবু')
    s.create_ad(T0, 'AD1', 'P1', 1, 50)
    s.create_ad(T0, 'AD2', 'P1', 10, 400)
    s.verify_ad_payment(T0, 'AD1')
    s.verify_ad_payment(T0, 'AD2')
    s.advance(T0 + timedelta(days=4))     # AD1 (৩ দিন) মেয়াদ শেষ, AD2 (৩০ দিন) চলছে
    rows = s.active_ads((T0 + timedelta(days=4)).date())
    ids = [r['id'] for r in rows]
    assert 'AD2' in ids and 'AD1' not in ids
    assert rows[0]['product_name'] == 'চকলেট বক্স'


def test_pending_ad_never_shows_in_active_ads():
    s = base()
    s.set_ad_package(T0, 1, 50, 3, 'বাবু')
    s.create_ad(T0, 'AD1', 'P1', 1, 50)     # পেমেন্ট যাচাই হয়নি
    assert s.active_ads(T0.date()) == []


def test_renew_ad_pending_until_verified_then_extends_from_current_expiry():
    s = base()
    s.set_ad_package(T0, 1, 50, 3, 'বাবু')
    s.create_ad(T0, 'AD1', 'P1', 1, 50)
    s.verify_ad_payment(T0, 'AD1')
    s.renew_ad(T0 + timedelta(days=1), 'AD1', 50)
    assert s.ad_status('AD1', (T0 + timedelta(days=1)).date()) == 'active'   # পুরনো মেয়াদ তখনো চলছে
    r = s.verify_ad_renewal(T0 + timedelta(days=1), 'AD1')
    assert r['expires_at'] == T0.date() + timedelta(days=3) + timedelta(days=3)   # চলতি মেয়াদের পর থেকেই যোগ হয়


def test_ad_package_replays_correctly_after_reopen():
    import os, tempfile
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    s = Service(p)
    s.join(T0, 'C', company=True)
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চকলেট বক্স', 300)
    s.approve_product(T0, 'P1', 'বাবু')
    s.set_ad_package(T0, 1, 50, 3, 'বাবু')
    s.create_ad(T0, 'AD1', 'P1', 1, 50)
    s.verify_ad_payment(T0, 'AD1')
    s.db.close()
    r = Service(p)
    assert r.market.ads['AD1']['expires_at'] == T0.date() + timedelta(days=3)
    assert r.market.ads['AD1']['active'] is True
    assert r.settings.ad_fee[1] == D(50)


# ---------- বিজ্ঞাপনের ছবি ও ভিডিও (৩ ডিসেম্বর) ----------

def test_create_ad_with_images_and_video():
    s = base()
    s.set_ad_package(T0, 3, 100, 7, 'বাবু')
    a = s.create_ad(T0, 'AD1', 'P1', 3, 100, images=['ad1_1.jpg', 'ad1_2.jpg'], video='ad1.mp4')
    assert a['images'] == ['ad1_1.jpg', 'ad1_2.jpg']
    assert a['video'] == 'ad1.mp4'


def test_create_ad_rejects_more_images_than_package_allows():
    s = base()
    s.set_ad_package(T0, 1, 50, 3, 'বাবু')
    try:
        s.create_ad(T0, 'AD1', 'P1', 1, 50, images=['a.jpg', 'b.jpg'])
        assert False
    except ValueError:
        pass


def test_create_ad_without_images_defaults_to_empty_list():
    s = base()
    s.set_ad_package(T0, 1, 50, 3, 'বাবু')
    a = s.create_ad(T0, 'AD1', 'P1', 1, 50)
    assert a['images'] == []
    assert a['video'] is None


def test_active_ads_includes_images_and_video():
    s = base()
    s.set_ad_package(T0, 1, 50, 3, 'বাবু')
    s.create_ad(T0, 'AD1', 'P1', 1, 50, images=['a.jpg'], video='v.mp4')
    s.verify_ad_payment(T0, 'AD1')
    rows = s.active_ads(T0.date())
    assert rows[0]['images'] == ['a.jpg']
    assert rows[0]['video'] == 'v.mp4'
