"""নোটিফিকেশন বার (engine.py-তে আগে থেকেই ছিল) — এই ফাইলে নতুন যোগ হওয়া অংশ পরীক্ষা করা হয়:
link (ক্লিক করলে কোথায় যাবে), মুছে ফেলা (delete/clear), মালিকানা-যাচাই, এবং আইডি-কাউন্টার ডিলিটের
পরেও রিপিট না হওয়া। পুরনো নোটিফাই-কল (status/level/rank/withdraw) অক্ষত আছে কিনা সেটাও যাচাই হয়।"""
from datetime import datetime, timedelta
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.join(T0, 'B', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    return s


def test_instore_receipt_sends_notification_with_link():
    s = base()
    items = [dict(product='P1', name='চাল', qty=1, price='150')]
    s.instore_record_receipt(T0, 'RC1', 'SHOP1', 'A', items, total='150')
    rows = s.notifications('A')
    assert len(rows) == 1
    assert rows[0]['link'] == 'RC1'
    assert 'RC1' not in rows[0]['text']  # টেক্সটে রসিদের ভেতরের আইডি না, দোকানের নাম/টাকা থাকে
    assert rows[0]['read'] is False
    assert s.notifications_unread_count('A') == 1


def test_mark_notification_read_decreases_unread_count():
    s = base()
    s.instore_record_receipt(T0, 'RC1', 'SHOP1', 'A', [dict(product='P1', name='চাল', qty=1, price='150')], total='150')
    nid = s.notifications('A')[0]['id']
    s.mark_notification_read(T0, nid, 'A')
    assert s.notifications_unread_count('A') == 0
    assert s.notifications('A')[0]['read'] is True


def test_mark_notification_read_wrong_owner_rejected():
    s = base()
    s.instore_record_receipt(T0, 'RC1', 'SHOP1', 'A', [dict(product='P1', name='চাল', qty=1, price='150')], total='150')
    nid = s.notifications('A')[0]['id']
    try:
        s.mark_notification_read(T0, nid, 'B')
        assert False
    except ValueError:
        pass
    assert s.notifications_unread_count('A') == 1


def test_delete_notification_removes_it():
    s = base()
    s.instore_record_receipt(T0, 'RC1', 'SHOP1', 'A', [dict(product='P1', name='চাল', qty=1, price='150')], total='150')
    nid = s.notifications('A')[0]['id']
    s.delete_notification(T0, nid, 'A')
    assert s.notifications('A') == []


def test_delete_notification_wrong_owner_rejected():
    s = base()
    s.instore_record_receipt(T0, 'RC1', 'SHOP1', 'A', [dict(product='P1', name='চাল', qty=1, price='150')], total='150')
    nid = s.notifications('A')[0]['id']
    try:
        s.delete_notification(T0, nid, 'B')
        assert False
    except ValueError:
        pass
    assert len(s.notifications('A')) == 1


def test_clear_notifications_only_clears_that_member():
    s = base()
    s.instore_record_receipt(T0, 'RC1', 'SHOP1', 'A', [dict(product='P1', name='চাল', qty=1, price='150')], total='150')
    s.instore_record_receipt(T0, 'RC2', 'SHOP1', 'B', [dict(product='P1', name='চাল', qty=1, price='150')], total='150')
    s.clear_notifications(T0, 'A')
    assert s.notifications('A') == []
    assert len(s.notifications('B')) == 1


def test_notification_ids_do_not_repeat_after_delete():
    s = base()
    s.instore_record_receipt(T0, 'RC1', 'SHOP1', 'A', [dict(product='P1', name='চাল', qty=1, price='150')], total='150')
    s.instore_record_receipt(T0 + timedelta(minutes=1), 'RC2', 'SHOP1', 'A', [dict(product='P1', name='চাল', qty=1, price='150')], total='150')
    first_id = s.notifications('A')[-1]['id']
    s.delete_notification(T0, first_id, 'A')
    s.instore_record_receipt(T0 + timedelta(minutes=2), 'RC3', 'SHOP1', 'A', [dict(product='P1', name='চাল', qty=1, price='150')], total='150')
    ids = [n['id'] for n in s.notifications('A')]
    assert len(ids) == len(set(ids)) == 2
    assert first_id not in ids


def test_old_status_notifications_still_work_unaffected():
    """status_green/status_yellow ইত্যাদি পুরনো কল (link ছাড়া) এখনো ঠিকমতো কাজ করে কিনা।"""
    s = base()
    e = s._eng()
    e.notify('A', 'status_yellow', 'টেস্ট বার্তা', T0.date())
    rows = s.notifications('A')
    assert len(rows) == 1
    assert rows[0]['link'] is None


def test_replays_correctly_after_reopen():
    import os
    path = '/tmp/claude-0/-home-claude/01f5cd7e-697d-506f-9c88-ec23c7546d46/scratchpad/test_notif_replay.db'
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        os.remove(path)
    s = Service(path)
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    s.instore_record_receipt(T0, 'RC1', 'SHOP1', 'A', [dict(product='P1', name='চাল', qty=1, price='150')], total='150')
    nid = s.notifications('A')[0]['id']
    s.mark_notification_read(T0, nid, 'A')

    s2 = Service(path)
    rows = s2.notifications('A')
    assert len(rows) == 1 and rows[0]['read'] is True and rows[0]['link'] == 'RC1'
    os.remove(path)


# ---------- সেভ করা ডেলিভারি ঠিকানা (৩ ডিসেম্বর) ----------

def test_save_address_then_list():
    s = base()
    s.save_address(T0, 'A', 'বাসা', '01711111111', 'বাড়ি ১২, রোড ৩', 'ধানমন্ডি', 'ঢাকা')
    rows = s.addresses_for('A')
    assert len(rows) == 1 and rows[0]['label'] == 'বাসা' and rows[0]['phone'] == '01711111111'


def test_save_address_without_label_gets_default():
    s = base()
    s.save_address(T0, 'A', '', '01711111111', 'বাড়ি ১২')
    assert s.addresses_for('A')[0]['label'] == 'ঠিকানা'


def test_save_address_without_phone_or_full_raises():
    s = base()
    try:
        s.save_address(T0, 'A', 'বাসা', '', 'বাড়ি ১২')
        assert False
    except ValueError:
        pass
    try:
        s.save_address(T0, 'A', 'বাসা', '01711111111', '')
        assert False
    except ValueError:
        pass


def test_multiple_addresses_newest_last_per_member():
    s = base()
    s.save_address(T0, 'A', 'বাসা', '01711111111', 'ঠিকানা ১')
    s.save_address(T0, 'A', 'অফিস', '01722222222', 'ঠিকানা ২')
    rows = s.addresses_for('A')
    assert [r['label'] for r in rows] == ['বাসা', 'অফিস']


def test_addresses_are_per_member():
    s = base()
    s.save_address(T0, 'A', 'বাসা', '01711111111', 'ঠিকানা ১')
    assert s.addresses_for('B') == []


def test_delete_own_address():
    s = base()
    s.save_address(T0, 'A', 'বাসা', '01711111111', 'ঠিকানা ১')
    aid = s.addresses_for('A')[0]['id']
    s.delete_address(T0, 'A', aid)
    assert s.addresses_for('A') == []


def test_cannot_delete_someone_elses_address():
    s = base()
    s.save_address(T0, 'A', 'বাসা', '01711111111', 'ঠিকানা ১')
    aid = s.addresses_for('A')[0]['id']
    try:
        s.delete_address(T0, 'B', aid)
        assert False
    except ValueError:
        pass
    assert len(s.addresses_for('A')) == 1


def test_deleting_nonexistent_address_raises():
    s = base()
    try:
        s.delete_address(T0, 'A', 'ADDR999')
        assert False
    except ValueError:
        pass


def test_address_replays_correctly_after_reopen():
    import os
    path = '/tmp/claude-0/-home-claude/01f5cd7e-697d-506f-9c88-ec23c7546d46/scratchpad/test_addr_replay.db'
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        os.remove(path)
    s = Service(path)
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.save_address(T0, 'A', 'বাসা', '01711111111', 'ঠিকানা ১', 'থানা', 'জেলা')

    s2 = Service(path)
    rows = s2.addresses_for('A')
    assert len(rows) == 1 and rows[0]['label'] == 'বাসা' and rows[0]['phone'] == '01711111111'
    os.remove(path)
