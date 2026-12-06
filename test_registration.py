"""রেজিস্ট্রেশন সিস্টেম: ধাপ ১ প্রি-রেজিস্ট্রেশন (নাম + ফোন/ইমেইল), ধাপ ২ অ্যাক্টিভেশন (ঠিকানা + এনআইডি যাচাই)।
"""
from datetime import datetime, timedelta
from engine import Engine, Config

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    e = Engine(Config(depth=3))
    e.join('C', company=True)
    e.join('M0', 'C')
    return e


def test_preregister_needs_phone_or_email():
    e = base()
    e.join('A', 'M0')
    try:
        e.preregister('A', 'রহিম')   # দুটোই ফাঁকা
        assert False
    except ValueError:
        pass
    e.preregister('A', 'রহিম', phone='01700000000')
    assert e.registration_status('A') == 'pre'


def test_activation_needs_address_and_nid():
    e = base()
    e.join('A', 'M0')
    e.preregister('A', 'রহিম', phone='01700000000')
    try:
        e.activate_registration('A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা')   # এনআইডি ছাড়া
        assert False
    except ValueError:
        pass
    e.activate_registration('A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='১২৩৪৫৬')
    assert e.registration_status('A') == 'active'
    assert e.nid_of[e.din_of('A')] == '১২৩৪৫৬'


def test_activation_needs_full_structured_address():
    """বিভাগ/জেলা/উপজেলা/থানা/মহল্লা-বিস্তারিত — পাঁচটাই বাধ্যতামূলক, একটাও ফাঁকা রাখা যাবে না।"""
    e = base()
    e.join('A', 'M0')
    e.preregister('A', 'রহিম', phone='01700000000')
    full = dict(division='ঢাকা', district='ঢাকা', upazila='মিরপুর', thana='মিরপুর', address='মিরপুর-১০', nid='NID-A')
    for missing in ('division', 'district', 'upazila', 'thana', 'address'):
        bad = dict(full)
        bad[missing] = ''
        try:
            e.activate_registration('A', **bad)
            assert False, f'{missing} ফাঁকা থাকা অবস্থায়ও গ্রহণ হয়ে গেছে'
        except ValueError:
            pass
    e.activate_registration('A', **full)
    assert e.registration_status('A') == 'active'
    assert e.m['A'].reg['division'] == 'ঢাকা'
    assert e.m['A'].reg['thana'] == 'মিরপুর'


def test_cannot_activate_without_preregister_first():
    e = base()
    e.join('A', 'M0')
    try:
        e.activate_registration('A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='৯৯৯')
        assert False
    except ValueError:
        pass


def test_wrong_nid_at_activation_still_blocked_by_din_check():
    e = base()
    e.join('A1', 'M0', din='D-7007', nid='১১১১')
    e.join('A2', 'M0', din='D-7007')
    e.preregister('A2', 'করিম', phone='01800000000')
    try:
        e.activate_registration('A2', division='খুলনা', district='খুলনা', upazila='খুলনা', thana='খুলনা', address='খুলনা', nid='২২২২')   # DIN D-7007 এর এনআইডি ১১১১, মিলছে না
        assert False
    except ValueError:
        pass
    e.activate_registration('A2', division='খুলনা', district='খুলনা', upazila='খুলনা', thana='খুলনা', address='খুলনা', nid='১১১১')       # সঠিক এনআইডি দিলে ঠিক আছে
    assert e.registration_status('A2') == 'active'


def test_business_activation_independent_of_registration_stage():
    """কেউ কেওয়াইসি (রেজিস্ট্রেশন) না করলেও পণ্য কিনলে ব্যবসায়িকভাবে সক্রিয় (ম্যাচিং/লেভেল) ঠিকই হয়;
    দুইটা আলাদা জিনিস, একটা আরেকটাকে আটকায় না।"""
    e = base()
    e.join('A', 'M0')
    e.buy('o1', 'A', 1, T0)
    e.advance(T0 + timedelta(hours=73))
    assert e.m['A'].active is True
    assert e.registration_status('A') == 'none'   # কেওয়াইসি তথ্যই দেওয়া হয়নি
