"""সরবরাহকারীকে (কুরিয়ারসহ) নতুন বুকিং/অর্ডারের খবর দেওয়া: এখন সহজ/ম্যানুয়াল উপায় (queue-এ রাখা,
সরবরাহকারী নিজে প্যানেলে দেখে 'হয়ে গেছে' চিহ্নিত করবে)। পরে Market.dispatcher বদলে HttpCourierDispatch
বসালেই স্বয়ংক্রিয়ভাবে তাদের নিজস্ব সিস্টেমে চলে যাবে — কোডের বাকি অংশ একই থাকবে।
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from service import Service
from market import Market
from courier_dispatch import MockCourierDispatch, HttpCourierDispatch

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.set_category(T0, 'কুরিয়ার সেবা', 10, 'বাবু')
    s.register_supplier(T0, 'CR1', 'রেডএক্স পার্সেল সার্ভিস', kind='business',
                         trade_licence='TL-RX1', tin='TIN-RX1', vat_reg='VAT-RX1', account='ব্যাংক-রেডএক্স', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'CR1'); s.approve_supplier(T0, 'CR1', 'বাবু')
    s.add_product(T0, 'PCL-IN', 'CR1', 'কুরিয়ার সেবা', 'ঢাকার ভেতরে পার্সেল', 70, no_return=True)
    s.approve_product(T0, 'PCL-IN', 'বাবু')
    return s


def test_new_order_appears_in_suppliers_pending_queue():
    s = base()
    s.market_order(T0, 'o1', 'A', 'PCL-IN', 1)
    q = s.supplier_queue('CR1')
    assert len(q) == 1 and q[0]['oid'] == 'o1' and q[0]['status'] == 'pending'


def test_mark_dispatched_removes_it_from_pending():
    s = base()
    s.market_order(T0, 'o1', 'A', 'PCL-IN', 1)
    s.mark_dispatched(T0 + timedelta(minutes=5), 'o1')
    assert s.supplier_queue('CR1') == []
    all_rows = s.supplier_queue('CR1', pending_only=False)
    assert all_rows[0]['status'] == 'dispatched'


def test_cancelled_order_marked_cancelled_in_queue():
    s = base()
    s.market_order(T0, 'o1', 'A', 'PCL-IN', 1)
    s.market_refund(T0 + timedelta(hours=1), 'o1')
    assert s.supplier_queue('CR1') == []   # পেন্ডিং-এ আর নেই
    all_rows = s.supplier_queue('CR1', pending_only=False)
    assert all_rows[0]['status'] == 'cancelled'


def test_default_dispatcher_is_mock_manual():
    s = base()
    s.market_order(T0, 'o1', 'A', 'PCL-IN', 1)
    assert isinstance(s.market.dispatcher, MockCourierDispatch)
    assert any(x['oid'] == 'o1' for x in s.market.dispatcher.sent)


def test_dispatcher_can_be_swapped_for_automatic_http_version_later():
    """এখনই বাস্তব এপিআই কল যাবে না (এই পরিবেশ থেকে বাইরের API পৌঁছায় না), কিন্তু কাঠামোটা প্রস্তুত —
    চুক্তি ও চাবি (api_key) পেলে শুধু এই একটা লাইন বদলালেই স্বয়ংক্রিয় হয়ে যাবে।"""
    s = base()
    s.market.dispatcher = HttpCourierDispatch(api_url='https://redx.example/api/bookings', api_key='DEMO-KEY')
    assert isinstance(s.market.dispatcher, HttpCourierDispatch)
    # notify() বাস্তবে কল করা হচ্ছে না এখানে (নেটওয়ার্ক যাবে না), শুধু কাঠামো যাচাই
    assert s.market.dispatcher.api_url.startswith('https://')


def test_multiple_orders_queue_independently_per_supplier():
    s = base()
    s.register_supplier(T0, 'CR2', 'পাঠাও পার্সেল', kind='business',
                         trade_licence='TL-PT2', tin='TIN-PT2', vat_reg='VAT-PT2', account='ব্যাংক-পাঠাও', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'CR2'); s.approve_supplier(T0, 'CR2', 'বাবু')
    s.add_product(T0, 'PCL-OUT', 'CR2', 'কুরিয়ার সেবা', 'ঢাকার বাইরে পার্সেল', 130, no_return=True)
    s.approve_product(T0, 'PCL-OUT', 'বাবু')
    s.market_order(T0, 'o1', 'A', 'PCL-IN', 1)
    s.market_order(T0, 'o2', 'A', 'PCL-OUT', 1)
    assert len(s.supplier_queue('CR1')) == 1
    assert len(s.supplier_queue('CR2')) == 1


def test_dispatch_status_for_tracks_each_stage():
    """কাস্টমারের 'আমার অর্ডার' পাতার ধাপ-তালিকার জন্য — pending -> ready -> picked_up -> dispatched।"""
    s = base()
    s.market_order(T0, 'o1', 'A', 'PCL-IN', 1)
    assert s.dispatch_status_for('o1') == 'pending'
    s.mark_ready(T0 + timedelta(minutes=5), 'CR1', 'o1')
    assert s.dispatch_status_for('o1') == 'ready'
    s.mark_picked_up(T0 + timedelta(minutes=10), 'CR1', 'o1')
    assert s.dispatch_status_for('o1') == 'picked_up'
    s.mark_dispatched(T0 + timedelta(minutes=20), 'o1')
    assert s.dispatch_status_for('o1') == 'dispatched'


def test_dispatch_status_for_none_when_no_entry_exists():
    """রাইডার-ডেলিভারি/দোকানে-কেনা/বুকিং অর্ডারের জন্য dispatch_queue-তে কোনো এন্ট্রি নেই, তাই None আসবে।"""
    s = base()
    assert s.dispatch_status_for('no-such-order') == None


def test_dispatch_queue_replays_correctly_after_reopen():
    import os, tempfile
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    s = Service(p)
    s.join(T0, 'C', company=True); s.join(T0, 'A', 'C')
    s.set_category(T0, 'কুরিয়ার সেবা', 10, 'বাবু')
    s.register_supplier(T0, 'CR1', 'রেডএক্স পার্সেল সার্ভিস', kind='business',
                         trade_licence='TL-RX1', tin='TIN-RX1', vat_reg='VAT-RX1', account='ব্যাংক-রেডএক্স', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'CR1'); s.approve_supplier(T0, 'CR1', 'বাবু')
    s.add_product(T0, 'PCL-IN', 'CR1', 'কুরিয়ার সেবা', 'ঢাকার ভেতরে পার্সেল', 70, no_return=True)
    s.approve_product(T0, 'PCL-IN', 'বাবু')
    s.market_order(T0, 'o1', 'A', 'PCL-IN', 1)
    s.mark_dispatched(T0 + timedelta(minutes=5), 'o1')
    s.db.close()
    r = Service(p)
    all_rows = r.supplier_queue('CR1', pending_only=False)
    assert len(all_rows) == 1 and all_rows[0]['status'] == 'dispatched'
