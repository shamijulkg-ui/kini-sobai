"""কাস্টমার-সাপ্লায়ার সরাসরি চ্যাট (আলিবাবা-স্টাইল, ৩ ডিসেম্বর): প্রতিটা (কাস্টমার, সাপ্লায়ার) জোড়ার
জন্য একটাই চলমান থ্রেড, কন্টাক্ট-ইনফো ফিল্টার, আর অ্যাডমিনের শুধু-পড়ার নজরদারি।
"""
from datetime import datetime, timedelta
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার',
                         division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1')
    s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    return s


def test_customer_message_then_supplier_reply():
    s = base()
    s.customer_message_supplier(T0, 'A', 'S1', 'ভাই এটা কি অরিজিনাল?')
    th = s.chat_thread('A', 'S1')
    assert len(th) == 1 and th[0]['sender'] == 'customer' and th[0]['text'] == 'ভাই এটা কি অরিজিনাল?'
    s.supplier_reply_to_customer(T0 + timedelta(minutes=5), 'S1', 'A', 'হ্যাঁ ভাই, ১০০% অরিজিনাল।')
    th = s.chat_thread('A', 'S1')
    assert len(th) == 2 and th[1]['sender'] == 'supplier'


def test_messaging_nonexistent_supplier_raises():
    s = base()
    try:
        s.customer_message_supplier(T0, 'A', 'NOPE', 'হ্যালো')
        assert False
    except ValueError:
        pass


def test_supplier_reply_without_existing_thread_raises():
    s = base()
    try:
        s.supplier_reply_to_customer(T0, 'S1', 'A', 'হ্যালো')
        assert False
    except ValueError:
        pass


def test_customer_message_blocks_phone_number():
    s = base()
    try:
        s.customer_message_supplier(T0, 'A', 'S1', 'আমাকে ০১৭০০০০০০০০ নাম্বারে কল দাও')
        assert False
    except ValueError:
        pass
    assert s.chat_thread('A', 'S1') == []


def test_supplier_reply_blocks_social_media_link():
    s = base()
    s.customer_message_supplier(T0, 'A', 'S1', 'দাম কত?')
    try:
        s.supplier_reply_to_customer(T0, 'S1', 'A', 'আমার হোয়াটসঅ্যাপে মেসেজ দাও')
        assert False
    except ValueError:
        pass
    assert len(s.chat_thread('A', 'S1')) == 1   # রিপ্লাইটা যোগ হয়নি


def test_empty_message_raises():
    s = base()
    try:
        s.customer_message_supplier(T0, 'A', 'S1', '   ')
        assert False
    except ValueError:
        pass


def test_threads_are_per_customer_supplier_pair():
    s = base()
    s.join(T0, 'B', 'C')
    s.customer_message_supplier(T0, 'A', 'S1', 'প্রশ্ন ১')
    s.customer_message_supplier(T0, 'B', 'S1', 'প্রশ্ন ২')
    assert len(s.chat_thread('A', 'S1')) == 1
    assert len(s.chat_thread('B', 'S1')) == 1
    assert s.chat_thread('A', 'S1')[0]['text'] == 'প্রশ্ন ১'


def test_supplier_chat_threads_lists_all_customers_newest_first():
    s = base()
    s.join(T0, 'B', 'C')
    s.customer_message_supplier(T0, 'A', 'S1', 'প্রথম প্রশ্ন')
    s.customer_message_supplier(T0 + timedelta(minutes=10), 'B', 'S1', 'পরের প্রশ্ন')
    rows = s.supplier_chat_threads('S1')
    assert [r['mid'] for r in rows] == ['B', 'A']


def test_customer_chat_threads_lists_own_suppliers():
    s = base()
    s.register_supplier(T0, 'S2', 'করিম স্টোর', kind='individual', nid='SNID2', account='বিকাশ-২',
                         division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S2'); s.approve_supplier(T0, 'S2', 'বাবু')
    s.customer_message_supplier(T0, 'A', 'S1', 'প্রশ্ন সাপ্লায়ার ১')
    s.customer_message_supplier(T0, 'A', 'S2', 'প্রশ্ন সাপ্লায়ার ২')
    rows = s.customer_chat_threads('A')
    assert {r['sid'] for r in rows} == {'S1', 'S2'}


def test_admin_can_see_all_chats_readonly():
    s = base()
    s.customer_message_supplier(T0, 'A', 'S1', 'একটা প্রশ্ন')
    rows = s.all_product_chats()
    assert len(rows) == 1 and rows[0]['mid'] == 'A' and rows[0]['sid'] == 'S1'
    assert rows[0]['messages'][0]['text'] == 'একটা প্রশ্ন'


def test_supplier_notified_on_customer_message():
    s = base()
    s.customer_message_supplier(T0, 'A', 'S1', 'একটা প্রশ্ন')
    notifs = [n for n in s.supplier_notifications('S1') if n['kind'] == 'product_chat']
    assert len(notifs) == 1


def test_customer_notified_on_supplier_reply():
    s = base()
    s.customer_message_supplier(T0, 'A', 'S1', 'একটা প্রশ্ন')
    s.supplier_reply_to_customer(T0 + timedelta(minutes=5), 'S1', 'A', 'উত্তর')
    notifs = [n for n in s._eng().notifications_for('A') if n['kind'] == 'product_chat']
    assert len(notifs) == 1
