"""হোটেল/কোর্স সরবরাহকারী নিজে তারিখ ব্লক/আনব্লক করতে পারা — ওয়াক-ইন/অন্য মাধ্যমে বুকিং হয়ে গেলে
আমাদের অ্যাপে সেই তারিখে নতুন বুকিং যাতে না আসে।
"""
from datetime import datetime, date, timedelta
from decimal import Decimal as D
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.set_category(T0, 'হোটেল', 10, 'বাবু')
    s.set_kind(T0, 'হোটেল', 'timed', 'বাবু')
    s.set_cancel(T0, 'হোটেল', [(168, 100), (72, 50)], 'বাবু')
    s.set_category(T0, 'কোর্স', 10, 'বাবু')
    s.set_kind(T0, 'কোর্স', 'timed', 'বাবু')
    s.set_cancel(T0, 'কোর্স', [(72, 100)], 'বাবু')
    s.register_supplier(T0, 'S1', 'সি বিচ রিসোর্ট', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.register_supplier(T0, 'S2', 'অন্য হোটেল', kind='individual', nid='SNID2', account='বিকাশ-সাপ্লায়ার২', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S2'); s.approve_supplier(T0, 'S2', 'বাবু')
    s.add_product(T0, 'HOTEL1', 'S1', 'হোটেল', 'ডিলাক্স রুম ১ রাত', 2000, capacity=1)
    s.approve_product(T0, 'HOTEL1', 'বাবু')
    s.add_product(T0, 'COURSE1', 'S1', 'কোর্স', 'এক্সেল কোর্স', 1000, capacity=20)
    s.approve_product(T0, 'COURSE1', 'বাবু')
    return s


def test_supplier_can_block_and_unblock_a_date():
    s = base()
    d = date(2026, 2, 10)
    s.block_service_date(T0, 'HOTEL1', 'S1', d)
    assert d in s.market.products['HOTEL1'].blocked_dates
    s.unblock_service_date(T0, 'HOTEL1', 'S1', d)
    assert d not in s.market.products['HOTEL1'].blocked_dates


def test_blocking_prevents_booking_on_that_date():
    s = base()
    start = T0 + timedelta(days=20)
    s.block_service_date(T0, 'HOTEL1', 'S1', start.date())
    try:
        s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start)
        assert False, 'ব্লক করা তারিখে বুকিং হয়ে যাওয়া উচিত না'
    except ValueError as e:
        assert 'ব্লক' in str(e)


def test_blocking_does_not_affect_other_dates():
    s = base()
    blocked_day = T0 + timedelta(days=20)
    other_day = T0 + timedelta(days=21)
    s.block_service_date(T0, 'HOTEL1', 'S1', blocked_day.date())
    # অন্য তারিখে বুকিং স্বাভাবিকভাবে হবে
    b = s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=other_day)
    assert b['product'] == 'HOTEL1'


def test_unblocking_allows_booking_again():
    s = base()
    start = T0 + timedelta(days=20)
    s.block_service_date(T0, 'HOTEL1', 'S1', start.date())
    s.unblock_service_date(T0, 'HOTEL1', 'S1', start.date())
    b = s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start)
    assert b['product'] == 'HOTEL1'


def test_cannot_block_another_suppliers_product():
    s = base()
    try:
        s.block_service_date(T0, 'HOTEL1', 'S2', date(2026, 2, 10))
        assert False, 'অন্য সরবরাহকারীর প্রোডাক্ট ব্লক করতে পারার কথা না'
    except ValueError:
        pass


def test_blocking_a_multiday_course_range():
    s = base()
    start = T0 + timedelta(days=10)
    end = start + timedelta(days=3)   # ৩ দিনের কোর্স
    # মাঝের একটা দিন ব্লক করলেও পুরো রেঞ্জ আটকে যাবে
    s.block_service_date(T0, 'COURSE1', 'S1', (start + timedelta(days=1)).date())
    try:
        s.book_service(T0, 'B1', 'A', 'COURSE1', 1, start_at=start, end_at=end)
        assert False
    except ValueError:
        pass


def test_blocked_dates_survive_replay():
    import tempfile, os
    path = tempfile.mktemp(suffix='.db')
    try:
        s = Service(path)
        s.join(T0, 'C', company=True)
        s.join(T0, 'A', 'C')
        s.set_category(T0, 'হোটেল', 10, 'বাবু')
        s.set_kind(T0, 'হোটেল', 'timed', 'বাবু')
        s.set_cancel(T0, 'হোটেল', [(168, 100), (72, 50)], 'বাবু')
        s.register_supplier(T0, 'S1', 'সি বিচ রিসোর্ট', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
        s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
        s.add_product(T0, 'HOTEL1', 'S1', 'হোটেল', 'ডিলাক্স রুম ১ রাত', 2000, capacity=1)
        s.approve_product(T0, 'HOTEL1', 'বাবু')
        d = date(2026, 2, 10)
        s.block_service_date(T0, 'HOTEL1', 'S1', d)
        s.close() if hasattr(s, 'close') else None

        s2 = Service(path)
        assert d in s2.market.products['HOTEL1'].blocked_dates
    finally:
        if os.path.exists(path):
            os.remove(path)
