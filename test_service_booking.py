"""হোটেল/কোর্সের মতো সময়-ভিত্তিক সেবা বুকিং ও বাতিল নীতি:
হোটেল — ৭ দিন আগ পর্যন্ত পূর্ণ ফেরত, ৩ দিন আগ পর্যন্ত অর্ধেক, তারপর কিছু না।
কোর্স — ৩ দিন আগ পর্যন্ত পূর্ণ ফেরত, তারপর কিছু না।
কমিশন/পয়েন্ট বুকিংয়ের সময় তৈরি হয় না, সেবা শেষের ৭২ ঘণ্টা (service_confirm_hours) পরই নিশ্চিত হয়।
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.set_category(T0, 'হোটেল', 10, 'বাবু')
    s.set_kind(T0, 'হোটেল', 'timed', 'বাবু')
    s.set_cancel(T0, 'হোটেল', [(168, 100), (72, 50)], 'বাবু')   # ৭ দিন পূর্ণ, ৩ দিন অর্ধেক
    s.set_category(T0, 'কোর্স', 10, 'বাবু')
    s.set_kind(T0, 'কোর্স', 'timed', 'বাবু')
    s.set_cancel(T0, 'কোর্স', [(72, 100)], 'বাবু')   # ৩ দিন আগ পর্যন্ত পূর্ণ
    s.register_supplier(T0, 'S1', 'সি বিচ রিসোর্ট', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'HOTEL1', 'S1', 'হোটেল', 'ডিলাক্স রুম ১ রাত', 2000, capacity=1)
    s.approve_product(T0, 'HOTEL1', 'বাবু')
    s.add_product(T0, 'COURSE1', 'S1', 'কোর্স', 'এক্সেল কোর্স', 1000, capacity=20)
    s.approve_product(T0, 'COURSE1', 'বাবু')
    return s


def test_cancel_more_than_7_days_before_hotel_full_refund():
    s = base()
    start = T0 + timedelta(days=20)
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start)
    b = s.cancel_booking(T0 + timedelta(days=5), 'B1')   # শুরুর ১৫ দিন আগে
    assert b['cancel_refund_pct'] == D(100)
    assert b['cancel_refund_amount'] == D(2000)
    assert b['status'] == 'cancelled'


def test_cancel_between_3_and_7_days_before_hotel_half_refund():
    s = base()
    start = T0 + timedelta(days=20)
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start)
    b = s.cancel_booking(start - timedelta(days=5), 'B1')   # শুরুর ৫ দিন আগে
    assert b['cancel_refund_pct'] == D(50)
    assert b['cancel_refund_amount'] == D(1000)


def test_cancel_within_3_days_hotel_no_refund():
    s = base()
    start = T0 + timedelta(days=20)
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start)
    b = s.cancel_booking(start - timedelta(days=1), 'B1')   # শুরুর ১ দিন আগে
    assert b['cancel_refund_pct'] == D(0)
    assert b['cancel_refund_amount'] == D(0)


def test_cannot_cancel_after_start():
    s = base()
    start = T0 + timedelta(days=5)
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start)
    try:
        s.cancel_booking(start + timedelta(hours=1), 'B1')
        assert False
    except ValueError:
        pass


def test_course_full_refund_until_3_days_then_none():
    s = base()
    start = T0 + timedelta(days=10)
    s.book_service(T0, 'B1', 'A', 'COURSE1', 1, start_at=start)
    b = s.cancel_booking(start - timedelta(days=4), 'B1')
    assert b['cancel_refund_pct'] == D(100)

    s2 = base()
    s2.book_service(T0, 'B2', 'A', 'COURSE1', 1, start_at=start)
    b2 = s2.cancel_booking(start - timedelta(days=2), 'B2')
    assert b2['cancel_refund_pct'] == D(0)


def test_commission_confirms_only_after_service_ends_plus_window():
    s = base()
    start = T0 + timedelta(days=5)
    end = start + timedelta(hours=24)   # ১ রাতের হোটেল
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start, end_at=end)
    # সেবা শেষ হওয়ার আগে নিশ্চিত করা যাবে না
    try:
        s.confirm_booking(end - timedelta(hours=1), 'B1')
        assert False
    except ValueError:
        pass
    # সেবা শেষের ৭২ ঘণ্টা (service_confirm_hours ডিফল্ট) আগে নিশ্চিত করা যাবে না
    try:
        s.confirm_booking(end + timedelta(hours=10), 'B1')
        assert False
    except ValueError:
        pass
    b = s.confirm_booking(end + timedelta(hours=73), 'B1')
    assert b['status'] == 'confirmed'
    assert s._eng().orders['B1']['status'] == 'confirmed'
    assert s._eng().balance('A') > D(0)   # কমিশন থেকে ম্যাচিং/রেফারেল ইত্যাদি ঢুকে গেছে


def test_cancelled_booking_cannot_be_confirmed():
    s = base()
    start = T0 + timedelta(days=5)
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start)
    s.cancel_booking(start - timedelta(days=10), 'B1')
    try:
        s.confirm_booking(start + timedelta(days=100), 'B1')
        assert False
    except ValueError:
        pass


def test_supplier_payable_includes_confirmed_bookings():
    s = base()
    start = T0 + timedelta(days=5)
    end = start + timedelta(hours=24)
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start, end_at=end)
    s.confirm_booking(end + timedelta(hours=73), 'B1')
    confirm_day = s._eng().orders['B1']['confirm_at'].date()
    pay_day = s.supplier_pay_day(confirm_day)
    s.submit_vat_challan(datetime(pay_day.year, pay_day.month, pay_day.day), 'S1')   # এই সপ্তাহের চালান জমা
    amt = s.supplier_payable('S1', pay_day)
    assert amt == s.market.bookings['B1']['net']


def test_bookings_replay_correctly_after_reopen():
    import os, tempfile
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    s = Service(p)
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.set_category(T0, 'হোটেল', 10, 'বাবু')
    s.set_kind(T0, 'হোটেল', 'timed', 'বাবু')
    s.set_cancel(T0, 'হোটেল', [(168, 100), (72, 50)], 'বাবু')
    s.register_supplier(T0, 'S1', 'রিসোর্ট', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'HOTEL1', 'S1', 'হোটেল', 'রুম', 2000, capacity=1)
    s.approve_product(T0, 'HOTEL1', 'বাবু')
    start = T0 + timedelta(days=5)
    end = start + timedelta(hours=24)
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start, end_at=end)
    s.confirm_booking(end + timedelta(hours=73), 'B1')
    s.db.close()
    r = Service(p)
    assert r.market.bookings['B1']['status'] == 'confirmed'
    assert r._eng().orders['B1']['status'] == 'confirmed'


def test_hotel_room_cannot_be_double_booked_same_dates():
    s = base()
    s.join(T0, 'B', 'C')
    start = T0 + timedelta(days=20)
    end = start + timedelta(hours=24)
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start, end_at=end)
    try:
        s.book_service(T0, 'B2', 'B', 'HOTEL1', 1, start_at=start, end_at=end)
        assert False
    except ValueError:
        pass


def test_hotel_room_free_after_non_overlapping_dates():
    s = base()
    s.join(T0, 'B', 'C')
    start1 = T0 + timedelta(days=20)
    end1 = start1 + timedelta(hours=24)
    start2 = end1   # পরের রাত থেকে, ওভারল্যাপ নেই
    end2 = start2 + timedelta(hours=24)
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start1, end_at=end1)
    b2 = s.book_service(T0, 'B2', 'B', 'HOTEL1', 1, start_at=start2, end_at=end2)
    assert b2['status'] == 'booked'


def test_course_seats_fill_up_to_capacity_then_blocked():
    s = base()
    start = T0 + timedelta(days=10)
    s.book_service(T0, 'B1', 'A', 'COURSE1', 15, start_at=start)   # ২০-এর মধ্যে ১৫
    try:
        s.book_service(T0, 'B2', 'A', 'COURSE1', 10, start_at=start)   # বাকি আছে ৫, চাইছে ১০
        assert False
    except ValueError:
        pass
    b3 = s.book_service(T0, 'B3', 'A', 'COURSE1', 5, start_at=start)   # ঠিক বাকি ৫ পরিমাণ
    assert b3['status'] == 'booked'


def test_cancelled_booking_frees_up_capacity():
    s = base()
    s.join(T0, 'B', 'C')
    start = T0 + timedelta(days=20)
    end = start + timedelta(hours=24)
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start, end_at=end)
    s.cancel_booking(T0 + timedelta(days=1), 'B1')
    b2 = s.book_service(T0, 'B2', 'B', 'HOTEL1', 1, start_at=start, end_at=end)
    assert b2['status'] == 'booked'


def test_product_cancel_override_takes_priority_over_category_default():
    s = base()
    # ক্যাটাগরির ডিফল্ট: ৭ দিন পূর্ণ, ৩ দিন অর্ধেক — কিন্তু এই নির্দিষ্ট হোটেলের নিজস্ব চুক্তি: ২ দিন পূর্ণ, তারপর কিছু না
    s.set_product_cancel(T0, 'HOTEL1', [(48, 100)], 'বাবু', reason='বিশেষ চুক্তি')
    start = T0 + timedelta(days=20)
    b = s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start)
    out = s.cancel_booking(start - timedelta(days=5), 'B1')   # ক্যাটাগরি-ডিফল্টে এটা হতো অর্ধেক, কিন্তু নিজস্ব নিয়মে পূর্ণ
    assert out['cancel_refund_pct'] == D(100)


def test_product_without_override_still_uses_category_default():
    s = base()
    start = T0 + timedelta(days=20)
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start)
    out = s.cancel_booking(start - timedelta(days=5), 'B1')
    assert out['cancel_refund_pct'] == D(50)   # ক্যাটাগরির ডিফল্ট (৩-৭ দিন = অর্ধেক)


def test_preview_cancel_refund_matches_actual_cancel():
    s = base()
    start = T0 + timedelta(days=20)
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start)
    preview_now = start - timedelta(days=5)
    preview = s.preview_cancel_refund('B1', preview_now)
    assert preview == D(50)
    out = s.cancel_booking(preview_now, 'B1')
    assert out['cancel_refund_pct'] == preview


def test_preview_cancel_refund_none_after_start():
    s = base()
    start = T0 + timedelta(days=5)
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start)
    assert s.preview_cancel_refund('B1', start + timedelta(hours=1)) is None


def test_bookings_awaiting_confirm_lists_only_past_the_gate():
    s = base()
    start = T0 + timedelta(days=5)
    end = start + timedelta(hours=24)
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start, end_at=end)
    assert s.bookings_awaiting_confirm(end + timedelta(hours=10)) == []
    waiting = s.bookings_awaiting_confirm(end + timedelta(hours=73))
    assert len(waiting) == 1 and waiting[0]['oid'] == 'B1'


def test_can_review_hotel_after_booking_not_just_regular_orders():
    """রিভিউর আগের শর্ত ছিল self.orders-এ খোঁজা, যা হোটেল/কোর্স বুকিং (self.bookings) মিস করত — এই বাগ
    ঠিক করার পরের টেস্ট।"""
    s = base()
    start = T0 + timedelta(days=5)
    s.book_service(T0, 'B1', 'A', 'HOTEL1', 1, start_at=start)
    r = s.submit_review(T0, 'RV1', 'HOTEL1', 'A', 5, 'চমৎকার হোটেল')
    assert r['stars'] == 5
    assert s.product_reviews('HOTEL1')[0]['id'] == 'RV1'


def test_cannot_review_hotel_without_booking():
    s = base()
    try:
        s.submit_review(T0, 'RV1', 'HOTEL1', 'A', 5, 'বুক না করেই')
        assert False
    except ValueError:
        pass
