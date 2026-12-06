"""ফিজিক্যাল দোকানের দৈনিক নগদ হিসাব মেলানো: প্রতিদিন রাতে কমিশন বকেয়া বন্ধ হয়ে পাওনা তৈরি হওয়া,
দোকানদারের প্রমাণ জমা, দুপুর ১২টার সময়সীমা পার হলে লক, আর অ্যাডমিনের স্টেটমেন্ট মিলিয়ে দেখা।
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'SHOP1', 'করিম সুপারশপ', kind='individual', nid='SNID1', account='বিকাশ-শপ', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'SHOP1')
    s.approve_supplier(T0, 'SHOP1', 'বাবু', 'কাগজ ঠিক আছে')
    return s


def _sell(s, at, sid='IS1', amount=300):
    s.instore_submit(at, sid, 'SHOP1', 'A', 'super', amount)
    s.instore_confirm(at + timedelta(minutes=5), sid)


def test_no_due_before_day_closes():
    s = base()
    _sell(s, T0)
    assert s.settlement_due_list('SHOP1') == []


def test_due_created_after_midnight_advance():
    s = base()
    _sell(s, T0)   # ৩০০ টাকা, ১০% = ৩০ টাকা কমিশন + ৪.৫০ ভ্যাট (১৫%) = ৩৪.৫০ (২৯ নভেম্বর থেকে ভ্যাটও বকেয়ায় ধরা হয়)
    s.advance(T0 + timedelta(days=1, hours=1))
    dues = s.settlement_due_list('SHOP1')
    assert len(dues) == 1
    assert dues[0].amount == D('34.50')
    assert dues[0].status == 'due'
    assert dues[0].day == T0.date().isoformat()


def test_not_locked_before_noon_deadline():
    s = base()
    _sell(s, T0)
    s.advance(T0 + timedelta(days=1, hours=1))   # পরদিন সকাল
    assert not s.settlement_locked('SHOP1', T0 + timedelta(days=1, hours=1))


def test_locked_after_noon_deadline_if_still_due():
    s = base()
    _sell(s, T0)
    late = T0 + timedelta(days=1, hours=13)   # পরদিন দুপুর ১২টা পার
    s.advance(late)
    assert s.settlement_locked('SHOP1', late)


def test_submit_proof_needs_trxid_or_photo():
    s = base()
    _sell(s, T0)
    s.advance(T0 + timedelta(days=1))
    day = T0.date().isoformat()
    try:
        s.settlement_submit_proof(T0 + timedelta(days=1), 'SHOP1', day, 'bkash', 30)
        assert False
    except ValueError:
        pass


def test_submit_proof_unlocks_from_due_status():
    s = base()
    _sell(s, T0)
    s.advance(T0 + timedelta(days=1))
    day = T0.date().isoformat()
    s.settlement_submit_proof(T0 + timedelta(days=1), 'SHOP1', day, 'bkash', D('34.50'), trxid='TRX1')
    d = s.settlement_due_list('SHOP1')[0]
    assert d.status == 'proof_submitted'
    # প্রমাণ জমা হয়ে গেলে, দুপুর ১২টা পার হয়ে গেলেও আর 'due' না বলে লক হবে না
    late = T0 + timedelta(days=1, hours=13)
    s.advance(late)
    assert not s.settlement_locked('SHOP1', late)


def test_match_statement_marks_matched_and_clears_owed():
    s = base()
    _sell(s, T0)
    s.advance(T0 + timedelta(days=1))
    day = T0.date().isoformat()
    s.settlement_submit_proof(T0 + timedelta(days=1), 'SHOP1', day, 'bkash', D('34.50'), trxid='TRX1')
    results = s.settlement_match_statement(T0 + timedelta(days=1, hours=2), [{'trxid': 'TRX1', 'amount': 34.50}])
    assert results == [dict(shop='SHOP1', day=day, tag='matched')]
    assert s.settlement_due_list('SHOP1')[0].status == 'matched'
    assert s.instore_owed('SHOP1') == D(0)


def test_match_statement_amount_mismatch():
    s = base()
    _sell(s, T0)
    s.advance(T0 + timedelta(days=1))
    day = T0.date().isoformat()
    s.settlement_submit_proof(T0 + timedelta(days=1), 'SHOP1', day, 'bkash', D('34.50'), trxid='TRX1')
    results = s.settlement_match_statement(T0 + timedelta(days=1, hours=2), [{'trxid': 'TRX1', 'amount': 25}])
    assert results == [dict(shop='SHOP1', day=day, tag='mismatch_amount')]
    assert s.settlement_due_list('SHOP1')[0].status == 'mismatch_amount'
    assert s.instore_owed('SHOP1') == D('34.50')   # এখনো বকেয়াই আছে


def test_match_statement_trxid_not_found():
    s = base()
    _sell(s, T0)
    s.advance(T0 + timedelta(days=1))
    day = T0.date().isoformat()
    s.settlement_submit_proof(T0 + timedelta(days=1), 'SHOP1', day, 'bkash', D('34.50'), trxid='TRX1')
    results = s.settlement_match_statement(T0 + timedelta(days=1, hours=2), [{'trxid': 'OTHER', 'amount': 34.50}])
    assert dict(shop='SHOP1', day=day, tag='mismatch_notfound') in results


def test_match_statement_duplicate_claim():
    s = base()
    s.register_supplier(T0, 'SHOP2', 'রহিম স্টোর', kind='individual', nid='SNID2', account='বিকাশ-২', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'SHOP2')
    s.approve_supplier(T0, 'SHOP2', 'বাবু', 'কাগজ ঠিক আছে')
    s.instore_submit(T0, 'IS1', 'SHOP1', 'A', 'super', 300)
    s.instore_confirm(T0 + timedelta(minutes=5), 'IS1')
    s.instore_submit(T0, 'IS2', 'SHOP2', 'A', 'super', 200)
    s.instore_confirm(T0 + timedelta(minutes=5), 'IS2')
    s.advance(T0 + timedelta(days=1))
    day = T0.date().isoformat()
    s.settlement_submit_proof(T0 + timedelta(days=1), 'SHOP1', day, 'bkash', D('34.50'), trxid='TRXSAME')
    s.settlement_submit_proof(T0 + timedelta(days=1), 'SHOP2', day, 'bkash', D('23.00'), trxid='TRXSAME')
    results = s.settlement_match_statement(T0 + timedelta(days=1, hours=2), [{'trxid': 'TRXSAME', 'amount': 34.50}])
    tags = {r['shop']: r['tag'] for r in results}
    assert tags == {'SHOP1': 'duplicate', 'SHOP2': 'duplicate'}


def test_match_statement_unclaimed_line():
    s = base()
    _sell(s, T0)
    s.advance(T0 + timedelta(days=1))
    results = s.settlement_match_statement(T0 + timedelta(days=1, hours=2), [{'trxid': 'GHOST', 'amount': 99}])
    assert results == [dict(shop=None, day=None, tag='unclaimed', trxid='GHOST', amount=D('99'))]


def test_replays_correctly_after_reopen(tmp_path):
    path = str(tmp_path / 'settlement.db')
    s = Service(path)
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'SHOP1', 'করিম সুপারশপ', kind='individual', nid='SNID1', account='বিকাশ-শপ', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'SHOP1')
    s.approve_supplier(T0, 'SHOP1', 'বাবু', 'কাগজ ঠিক আছে')
    _sell(s, T0)
    s.advance(T0 + timedelta(days=1))
    day = T0.date().isoformat()
    s.settlement_submit_proof(T0 + timedelta(days=1), 'SHOP1', day, 'bkash', D('34.50'), trxid='TRX1')
    s.settlement_match_statement(T0 + timedelta(days=1, hours=2), [{'trxid': 'TRX1', 'amount': 34.50}])
    s.db.close()

    s2 = Service(path)
    assert s2.settlement_due_list('SHOP1')[0].status == 'matched'
    assert s2.instore_owed('SHOP1') == D(0)
