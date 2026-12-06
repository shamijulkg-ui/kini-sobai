"""ওটিপি নিরাপত্তা: তোলার আগে ও নতুন ব্যাংক/বিকাশ নম্বর যোগ করার আগে ওটিপি যাচাই বাধ্যতামূলক।
বাস্তব এসএমএস/ইমেইল পাঠানো এখানে নেই (ডেভেলপার পরে সংযোগ দেবে); কোড তৈরি ও যাচাইয়ের যুক্তিটা এখানে।
"""
import os, tempfile
from datetime import datetime, timedelta
from decimal import Decimal as D
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def build():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.buy(T0, 'o1', 'A', 2)
    s.advance(T0 + timedelta(hours=100))
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    return s


def test_withdraw_blocked_without_otp():
    s = build()
    now = T0 + timedelta(hours=101)
    try:
        s.withdraw(now, 'A', 1)
        assert False
    except ValueError:
        pass


def test_withdraw_works_after_correct_otp():
    s = build()
    now = T0 + timedelta(hours=101)
    code = s.request_otp(now, 'A', 'withdraw')
    s.verify_otp(now, 'A', 'withdraw', code)
    w = s.withdraw(now, 'A', 1)
    assert w == 'W1'


def test_wrong_otp_code_rejected():
    s = build()
    now = T0 + timedelta(hours=101)
    s.request_otp(now, 'A', 'withdraw')
    try:
        s.verify_otp(now, 'A', 'withdraw', '000000')   # ভুল কোড (র‍্যান্ডম তৈরি হওয়া আসল কোড নয়)
        s.withdraw(now, 'A', 1)
        assert False
    except ValueError:
        pass


def test_otp_expires_after_its_minutes():
    s = build()
    now = T0 + timedelta(hours=101)
    code = s.request_otp(now, 'A', 'withdraw')
    late = now + timedelta(minutes=10)   # ডিফল্ট মেয়াদ ৫ মিনিট, ১০ মিনিট পরে যাচাই করতে গেলে
    try:
        s.verify_otp(late, 'A', 'withdraw', code)
        s.withdraw(late, 'A', 1)
        assert False
    except ValueError:
        pass


def test_otp_is_one_time_use():
    """একবার তোলার জন্য ব্যবহৃত ওটিপি দিয়ে দ্বিতীয়বার তোলা যাবে না, নতুন ওটিপি লাগবে।"""
    s = build()
    now = T0 + timedelta(hours=101)
    code = s.request_otp(now, 'A', 'withdraw')
    s.verify_otp(now, 'A', 'withdraw', code)
    s.withdraw(now, 'A', 1)
    try:
        s.withdraw(now, 'A', 1)   # একই ওটিপি দিয়ে আরেকবার
        assert False
    except ValueError:
        pass


def test_add_account_needs_its_own_otp():
    s = build()
    now = T0 + timedelta(hours=101)
    try:
        s.add_account(now, 'A', 'বিকাশ ০১৭১২৩৪৫৬৭৮')
        assert False
    except ValueError:
        pass
    code = s.request_otp(now, 'A', 'add_account')
    s.verify_otp(now, 'A', 'add_account', code)
    s.add_account(now, 'A', 'বিকাশ ০১৭১২৩৪৫৬৭৮')   # এবার ঠিকই হবে
    assert 'বিকাশ ০১৭১২৩৪৫৬৭৮' in s._eng().accounts['A']


def test_withdraw_and_add_account_otps_are_independent():
    """তোলার ওটিপি দিয়ে নতুন অ্যাকাউন্ট যোগ করা যাবে না, আলাদা উদ্দেশ্যের আলাদা ওটিপি লাগে।"""
    s = build()
    now = T0 + timedelta(hours=101)
    code = s.request_otp(now, 'A', 'withdraw')
    s.verify_otp(now, 'A', 'withdraw', code)
    try:
        s.add_account(now, 'A', 'বিকাশ ০১৭১২৩৪৫৬৭৮')
        assert False
    except ValueError:
        pass


def test_otp_survives_reopen_within_expiry():
    """সার্ভার বন্ধ হয়ে আবার চালু হলেও যাচাই-করা ওটিপি মেয়াদের মধ্যে কাজ করে।"""
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    s = Service(p)
    s.join(T0, 'C', company=True); s.join(T0, 'A', 'C')
    s.buy(T0, 'o1', 'A', 2); s.advance(T0 + timedelta(hours=100))
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    now = T0 + timedelta(hours=101)
    code = s.request_otp(now, 'A', 'withdraw')
    s.verify_otp(now, 'A', 'withdraw', code)
    s.db.close()
    r = Service(p)
    w = r.withdraw(now, 'A', 1)
    assert w == 'W1'
