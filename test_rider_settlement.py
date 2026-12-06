"""রাইডারের দৈনিক নগদ-হিসাব মেলানো — দোকানদারের settlement.py-র মতোই পুনর্ব্যবহার (আলাদা Settlement instance)।
রাইডার ডেলিভারির সময় কাস্টমারের কাছ থেকে পুরো টাকা (প্রোডাক্টের দাম + ডেলিভারি চার্জ) নগদে নেয়, নিজের
ডেলিভারি-ভাগ রেখে বাকিটা পরদিন কোম্পানিকে জমা দেয় — এই বকেয়া হিসাবটাই এখানে টেস্ট করা হচ্ছে।
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from test_delivery_orders import base, _full_setup

T0 = datetime(2026, 1, 1, 10, 0)


def test_delivery_confirmed_adds_daily_rider_due():
    s = base()
    _full_setup(s)
    o = s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর',
                                 buyer_address='মিরপুর-১০', km='1', buyer='BUYER1')
    otp = s.mark_ready_for_pickup(T0, 'DO1')
    s.rider_pick_up(T0, 'R1', 'DO1')
    s.confirm_delivery(T0, 'R1', 'DO1', otp)
    key = ('R1', T0.date().isoformat())
    expected = o.product_total + o.delivery_total - o.delivery_rider_share
    assert s.market.daily_rider_due[key] == expected


def test_daily_due_closes_into_rider_settlement_next_day():
    s = base()
    _full_setup(s)
    o = s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর',
                                 buyer_address='মিরপুর-১০', km='1', buyer='BUYER1')
    otp = s.mark_ready_for_pickup(T0, 'DO1')
    s.rider_pick_up(T0, 'R1', 'DO1')
    s.confirm_delivery(T0, 'R1', 'DO1', otp)
    # পরদিন advance() হলে আজকের বকেয়া বন্ধ (close) হয়ে যায়
    s.advance(T0 + timedelta(days=1, hours=1))
    dues = s.rider_settlement_due_list('R1')
    assert len(dues) == 1
    assert dues[0].day == T0.date().isoformat()
    assert dues[0].status == 'due'
    expected = o.product_total + o.delivery_total - o.delivery_rider_share
    assert dues[0].amount == expected


def test_rider_submits_proof_and_admin_matches():
    s = base()
    _full_setup(s)
    o = s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর',
                                 buyer_address='মিরপুর-১০', km='1', buyer='BUYER1')
    otp = s.mark_ready_for_pickup(T0, 'DO1')
    s.rider_pick_up(T0, 'R1', 'DO1')
    s.confirm_delivery(T0, 'R1', 'DO1', otp)
    s.advance(T0 + timedelta(days=1, hours=1))
    day = T0.date().isoformat()
    amount = s.rider_settlement_due_list('R1')[0].amount
    s.rider_settlement_submit_proof(T0 + timedelta(days=1, hours=2), 'R1', day, 'bkash', amount, trxid='TRX1')
    assert s.rider_settlement_due_list('R1')[0].status == 'proof_submitted'

    results = s.rider_settlement_match_statement(T0 + timedelta(days=1, hours=3),
                                                  [dict(trxid='TRX1', amount=str(amount))])
    assert any(r['tag'] == 'matched' for r in results)
    assert s.rider_settlement_due_list('R1')[0].status == 'matched'
    # রাইডারকে '✅ নিশ্চিত হয়েছে' নোটিফিকেশন যাওয়ার কথা
    assert any(n['kind'] == 'cash_settled' and 'নিশ্চিত হয়েছে' in n['text'] for n in s.rider_notifications('R1'))


def test_mismatch_amount_flagged():
    s = base()
    _full_setup(s)
    o = s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর',
                                 buyer_address='মিরপুর-১০', km='1', buyer='BUYER1')
    otp = s.mark_ready_for_pickup(T0, 'DO1')
    s.rider_pick_up(T0, 'R1', 'DO1')
    s.confirm_delivery(T0, 'R1', 'DO1', otp)
    s.advance(T0 + timedelta(days=1, hours=1))
    day = T0.date().isoformat()
    amount = s.rider_settlement_due_list('R1')[0].amount
    s.rider_settlement_submit_proof(T0 + timedelta(days=1, hours=2), 'R1', day, 'bkash', amount, trxid='TRX2')
    results = s.rider_settlement_match_statement(T0 + timedelta(days=1, hours=3),
                                                  [dict(trxid='TRX2', amount=str(amount + D(1)))])
    assert any(r['tag'] == 'mismatch_amount' for r in results)
    assert s.rider_settlement_due_list('R1')[0].status == 'mismatch_amount'


def test_shop_and_rider_dues_kept_separate():
    """দোকানের কমিশন-বকেয়া আর রাইডারের নগদ-বকেয়া সম্পূর্ণ আলাদা তালিকায় থাকে, একে অন্যের সাথে মেশে না।"""
    s = base()
    _full_setup(s)
    o = s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর',
                                 buyer_address='মিরপুর-১০', km='1', buyer='BUYER1')
    otp = s.mark_ready_for_pickup(T0, 'DO1')
    s.rider_pick_up(T0, 'R1', 'DO1')
    s.confirm_delivery(T0, 'R1', 'DO1', otp)
    s.advance(T0 + timedelta(days=1, hours=1))
    assert s.settlement_due_list('SHOP1') == []       # এই অর্ডারে শপ নগদ কালেক্ট করেনি, তাই শপের বকেয়া নেই
    assert len(s.rider_settlement_due_list('R1')) == 1
