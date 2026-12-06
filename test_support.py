"""সাহায্য ও যোগাযোগ — মেসেঞ্জারের মতো দুই-মুখী চ্যাট, প্রতি সদস্য/দোকানদারের জন্য অ্যাডমিনের সাথে একটা থ্রেড।"""
from datetime import datetime, timedelta
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    return s


def test_member_sends_message_creates_thread():
    s = base()
    s.support_send_user_message(T0, 'member', 'A', 'আমার পয়েন্ট জমা হয়নি')
    th = s.support_thread('member', 'A')
    assert len(th.messages) == 1
    assert th.messages[0].sender == 'user' and th.messages[0].text == 'আমার পয়েন্ট জমা হয়নি'
    assert s.support_pending_reply_count() == 1


def test_supplier_sends_message():
    s = base()
    s.support_send_user_message(T0, 'supplier', 'S1', 'আমার পেমেন্ট আসেনি')
    th = s.support_thread('supplier', 'S1')
    assert th.sender_type == 'supplier' and th.sender_id == 'S1'


def test_empty_message_rejected():
    s = base()
    try:
        s.support_send_user_message(T0, 'member', 'A', '   ')
        assert False
    except ValueError:
        pass


def test_bad_sender_type_rejected():
    s = base()
    try:
        s.support_send_user_message(T0, 'admin', 'A', 'কিছু একটা')
        assert False
    except ValueError:
        pass


def test_admin_reply_appends_to_same_thread():
    s = base()
    s.support_send_user_message(T0, 'member', 'A', 'সমস্যা আছে')
    s.support_send_admin_reply(T0 + timedelta(minutes=5), 'member', 'A', 'দেখছি, একটু অপেক্ষা করো')
    th = s.support_thread('member', 'A')
    assert len(th.messages) == 2
    assert th.messages[1].sender == 'admin' and th.messages[1].text == 'দেখছি, একটু অপেক্ষা করো'
    assert s.support_pending_reply_count() == 0   # শেষ বার্তা অ্যাডমিনের, তাই উত্তরের অপেক্ষায় নেই


def test_user_can_reply_again_after_admin():
    s = base()
    s.support_send_user_message(T0, 'member', 'A', 'সমস্যা আছে')
    s.support_send_admin_reply(T0 + timedelta(minutes=5), 'member', 'A', 'দেখছি')
    s.support_send_user_message(T0 + timedelta(minutes=10), 'member', 'A', 'ঠিক আছে, ধন্যবাদ')
    th = s.support_thread('member', 'A')
    assert [m.sender for m in th.messages] == ['user', 'admin', 'user']
    assert s.support_pending_reply_count() == 1


def test_admin_reply_notifies_member():
    """২৯ নভেম্বর: অ্যাডমিন উত্তর দিলে সদস্যের বেল-নোটিফিকেশনে জানানো হয় — আগে এটা হতো না।"""
    s = base()
    s.support_send_user_message(T0, 'member', 'A', 'সমস্যা আছে')
    assert s.notifications_unread_count('A') == 0
    s.support_send_admin_reply(T0 + timedelta(minutes=5), 'member', 'A', 'দেখছি, একটু অপেক্ষা করো')
    assert s.notifications_unread_count('A') == 1


def test_admin_reply_notifies_supplier():
    s = base()
    s.register_supplier(T0, 'SHOP1', 'করিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-শপ',
                         division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.support_send_user_message(T0, 'supplier', 'SHOP1', 'আমার পেমেন্ট আসেনি')
    assert s.supplier_notifications_unread_count('SHOP1') == 0
    s.support_send_admin_reply(T0 + timedelta(minutes=5), 'supplier', 'SHOP1', 'দেখছি')
    assert s.supplier_notifications_unread_count('SHOP1') == 1


def test_admin_reply_without_existing_thread_rejected():
    s = base()
    try:
        s.support_send_admin_reply(T0, 'member', 'NOPE', 'হ্যালো')
        assert False
    except ValueError:
        pass


def test_threads_are_isolated_per_sender():
    s = base()
    s.support_send_user_message(T0, 'member', 'A', 'আমার সমস্যা')
    s.support_send_user_message(T0, 'supplier', 'S1', 'আমার সমস্যা')
    assert s.support_thread('member', 'A') is not s.support_thread('supplier', 'S1')
    assert len(s.support_all_threads()) == 2


def test_all_threads_sorted_newest_first():
    s = base()
    s.support_send_user_message(T0, 'member', 'A', 'প্রথম')
    s.support_send_user_message(T0 + timedelta(hours=1), 'supplier', 'S1', 'দ্বিতীয়')
    threads = s.support_all_threads()
    assert [t.sender_id for t in threads] == ['S1', 'A']


def test_replays_correctly_after_reopen(tmp_path):
    path = str(tmp_path / 'support.db')
    s = Service(path)
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    s.support_send_user_message(T0, 'member', 'A', 'আমার পয়েন্ট জমা হয়নি')
    s.support_send_admin_reply(T0 + timedelta(minutes=5), 'member', 'A', 'দেখছি')
    s.db.close()

    s2 = Service(path)
    th = s2.support_thread('member', 'A')
    assert [m.sender for m in th.messages] == ['user', 'admin']
