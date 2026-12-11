"""মডারেটর/স্টাফ ব্যবস্থাপনা (১১ ডিসেম্বর): অ্যাডমিন (BABU) একাই সব ডিপার্টমেন্টের পূর্ণ অ্যাক্সেস
পায়, মডারেটরদের শুধু নির্দিষ্ট ডিপার্টমেন্টের সুইচ অন থাকলে সেটুকুই পায়। লগইন দুই ধাপে —
আইডি+পাসওয়ার্ড, তারপর ফোনে পাঠানো ওটিপি যাচাই।
"""
from datetime import datetime, timedelta
from service import Service
from staff import DEPARTMENTS

T0 = datetime(2026, 1, 1, 10, 0)


def build():
    s = Service(':memory:')
    s.join(T0, 'BABU', company=True)
    return s


def test_add_moderator_with_permissions():
    s = build()
    s.add_moderator(T0, 'MOD1', 'করিম', '01700000001', 'pass123', permissions=['suppliers', 'products'])
    mo = s.staff.moderators['MOD1']
    assert mo.name == 'করিম'
    assert mo.permissions == {'suppliers', 'products'}
    assert mo.active is True


def test_cannot_add_duplicate_moderator_id():
    s = build()
    s.add_moderator(T0, 'MOD1', 'করিম', '01700000001', 'pass123', permissions=['suppliers'])
    try:
        s.add_moderator(T0, 'MOD1', 'রহিম', '01700000002', 'pass456', permissions=['products'])
        assert False
    except ValueError:
        pass


def test_unknown_department_rejected():
    s = build()
    try:
        s.add_moderator(T0, 'MOD1', 'করিম', '01700000001', 'pass123', permissions=['not_a_real_department'])
        assert False
    except ValueError:
        pass


def test_admin_can_change_moderator_permissions_later():
    s = build()
    s.add_moderator(T0, 'MOD1', 'করিম', '01700000001', 'pass123', permissions=['suppliers'])
    s.set_moderator_permissions(T0, 'MOD1', ['reviews', 'withdrawals'])
    assert s.staff.moderators['MOD1'].permissions == {'reviews', 'withdrawals'}


def test_moderator_login_requires_correct_password():
    s = build()
    s.add_moderator(T0, 'MOD1', 'করিম', '01700000001', 'pass123', permissions=['suppliers'])
    try:
        s.staff.check_login('MOD1', 'wrongpass')
        assert False
    except ValueError:
        pass
    mo = s.staff.check_login('MOD1', 'pass123')   # সঠিক পাসওয়ার্ডে ঠিকই যাচাই হয়
    assert mo.id == 'MOD1'


def test_deactivated_moderator_cannot_login():
    s = build()
    s.add_moderator(T0, 'MOD1', 'করিম', '01700000001', 'pass123', permissions=['suppliers'])
    s.set_moderator_active(T0, 'MOD1', False)
    try:
        s.staff.check_login('MOD1', 'pass123')
        assert False
    except ValueError:
        pass


def test_deactivated_moderator_has_no_permission():
    s = build()
    s.add_moderator(T0, 'MOD1', 'করিম', '01700000001', 'pass123', permissions=['suppliers'])
    assert s.staff.has_permission('MOD1', 'suppliers') is True
    s.set_moderator_active(T0, 'MOD1', False)
    assert s.staff.has_permission('MOD1', 'suppliers') is False


def test_moderator_has_only_assigned_department_access():
    s = build()
    s.add_moderator(T0, 'MOD1', 'করিম', '01700000001', 'pass123', permissions=['suppliers'])
    assert s.staff.has_permission('MOD1', 'suppliers') is True
    assert s.staff.has_permission('MOD1', 'products') is False


def test_staff_otp_login_flow():
    """লগইন-ওটিপি: আইডি+পাসওয়ার্ড ঠিক থাকার পর ফোনে পাঠানো কোড যাচাই করেই লগইন সম্পূর্ণ হয়।"""
    s = build()
    s.add_moderator(T0, 'MOD1', 'করিম', '01700000001', 'pass123', permissions=['suppliers'])
    s.staff.check_login('MOD1', 'pass123')
    code = s.request_staff_otp(T0, 'MOD1', 'staff_login')
    s.verify_staff_otp(T0, 'MOD1', 'staff_login', code)   # ভুল কোড হলে ValueError ছুঁড়তো


def test_staff_otp_wrong_code_rejected():
    s = build()
    s.add_moderator(T0, 'MOD1', 'করিম', '01700000001', 'pass123', permissions=['suppliers'])
    s.request_staff_otp(T0, 'MOD1', 'staff_login')
    try:
        s.verify_staff_otp(T0, 'MOD1', 'staff_login', '000000')
        assert False
    except ValueError:
        pass


def test_moderator_survives_reopen():
    """সার্ভার রিস্টার্টেও মডারেটরের তথ্য ও পারমিশন অক্ষুণ্ণ থাকে (ইভেন্ট-সোর্সিং)।"""
    import os, tempfile
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    s = Service(p)
    s.join(T0, 'BABU', company=True)
    s.add_moderator(T0, 'MOD1', 'করিম', '01700000001', 'pass123', permissions=['suppliers', 'reviews'])
    s.db.close()
    r = Service(p)
    assert r.staff.moderators['MOD1'].permissions == {'suppliers', 'reviews'}


def test_departments_list_is_nonempty():
    assert len(DEPARTMENTS) > 0
