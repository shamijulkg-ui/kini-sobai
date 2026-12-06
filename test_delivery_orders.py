"""রাইডার-ডেলিভারি অর্ডার: pending_shop → ready_for_pickup → picked_up → delivered।
সিস্টেম নিজে থেকে বুকিংয়ের থানায় ফাঁকা অনুমোদিত রাইডার বেছে নেয় (থানা-ভিত্তিক), ডেলিভারি-নিশ্চিত
ওটিপি দিয়ে হয়, আর ডেলিভারি শেষ হলে রাইডার আবার ফাঁকা (available) হয়ে যায়।
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.set_category(T0, 'super', 10, 'বাবু')
    return s


def _active_member(s, mid, thana, parent='C'):
    s.join(T0, mid, parent)
    s.preregister(T0, mid, mid, phone='017' + str(abs(hash(mid)) % 100000000).zfill(8))
    s.activate_registration(T0, mid, division='ঢাকা', district='ঢাকা', upazila=thana, thana=thana,
                             address='বিস্তারিত ঠিকানা', nid=f'NID-{mid}')


def _approved_physical_shop(s, sid='SHOP1'):
    s.register_supplier(T0, sid, 'করিম সুপারশপ', kind='individual', nid=f'NID-{sid}', account=f'বিকাশ-{sid}',
                         phone='01799990001', physical=True, commission_mode='product',
                         map_link='https://www.google.com/maps/place/X/@23.78,90.27,17z',
                         division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='দোকান-থানা', area='বিস্তারিত')
    s.give_supplier_consent(T0, sid)
    s.approve_supplier(T0, sid, 'বাবু')
    return sid


def _approved_rider(s, rid='R1', thana='মিরপুর', shop_ref='SHOP1', top_matcher_ref='TM1'):
    _active_member(s, shop_ref.replace('SHOP', 'REF'), thana=thana) if False else None
    s.apply_rider(T0, rid=rid, name='রাইডার', phone='01911111111', nid=f'RNID-{rid}',
                  division='ঢাকা', district='ঢাকা', upazila=thana, thana=thana, present_address='বিস্তারিত',
                  account=f'বিকাশ-{rid}', guarantor_name='জামিনদার', guarantor_nid='GNID1',
                  guarantor_phone='01922222222', shop_ref=shop_ref, top_matcher_ref=top_matcher_ref,
                  agreement_accepted=True)
    s.approve_rider(T0, rid, 'বাবু')
    return rid


def _full_setup(s, thana='মিরপুর'):
    """একটা দোকান (SHOP1, রেফারেল REF1), একজন টপ-ম্যাচার (TM1), আর তাদের রেফারেন্সে একজন অনুমোদিত
    রাইডার (R1), দুই রেফারেন্সই 'thana'-তে। তারপর SHOP1-এর একটা প্রোডাক্ট (P1, ১ কেজি, small)।"""
    _active_member(s, 'REF1', thana=thana)
    _approved_physical_shop(s, 'SHOP1')
    s.set_supplier_referrer(T0, 'SHOP1', 'REF1')
    _active_member(s, 'TM1', thana=thana)
    s._eng().m['TM1'].done.add('TM')
    _approved_rider(s, 'R1', thana=thana, shop_ref='SHOP1', top_matcher_ref='TM1')
    s.add_product(T0, 'P1', 'SHOP1', 'super', 'চাল ৫ কেজি', 320, weight_kg='1', size='small')
    s.approve_product(T0, 'P1', 'বাবু')
    _active_member(s, 'BUYER1', thana=thana)


def test_create_delivery_order_success():
    s = base()
    _full_setup(s)
    o = s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর',
                                 buyer_address='মিরপুর-১০', km='1', buyer='BUYER1')
    assert o.status == 'pending_shop'
    assert o.rider == 'R1'
    assert o.product_total == D(320)
    assert o.delivery_total == D(30)
    assert s.riders()['R1'].available is False   # বরাদ্দ হওয়ার পর ব্যস্ত
    # রাইডার-ডেলিভারিতে কেনা প্রোডাক্টেও সাধারণ কেনাকাটার মতোই পয়েন্ট/কমিশন যোগ হয়
    assert o.order_ids == ['DO1-L1']
    sub = s.market.orders['DO1-L1']
    assert sub['buyer'] == 'BUYER1'
    assert sub['points'] > 0
    assert sub['channel'] == 'rider'
    # কুরিয়ার dispatch queue-তে দ্বিতীয়বার ঢোকে না
    assert all(q['oid'] != 'DO1-L1' for q in s.market.dispatch_queue)


def test_create_delivery_order_notifies_shop_and_rider():
    s = base()
    _full_setup(s)
    s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর',
                             buyer_address='মিরপুর-১০', km='1', buyer='BUYER1')
    sup_rows = s.supplier_notifications('SHOP1')
    assert any(n['kind'] == 'delivery_order_new' for n in sup_rows)
    rider_rows = s.rider_notifications('R1')
    assert any(n['kind'] == 'delivery_order_assigned' for n in rider_rows)
    buyer_rows = s.notifications('BUYER1')
    assert any(n['kind'] == 'delivery_order_placed' for n in buyer_rows)


def test_no_available_rider_in_thana_rejected():
    s = base()
    _full_setup(s, thana='মিরপুর')
    try:
        s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='গুলশান',   # রাইডার নেই এই থানায়
                                 buyer_address='গুলশান-১', km='1', buyer='BUYER1')
        assert False
    except ValueError:
        pass


def test_non_physical_or_unapproved_shop_rejected():
    s = base()
    _full_setup(s)
    s2 = base()
    s2.register_supplier(T0, 'S2', 'অনলাইন শপ', kind='individual', nid='NID-S2', account='বিকাশ-S2',
                          division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='বিস্তারিত')
    try:
        s.create_delivery_order(T0, 'DO1', 'S2', [('P1', 1)], buyer_thana='মিরপুর',
                                 buyer_address='মিরপুর-১০', km='1', buyer='BUYER1')
        assert False
    except ValueError:
        pass


def test_requires_active_member_buyer():
    s = base()
    _full_setup(s)
    # বাইয়ার আইডি ছাড়া অর্ডার করা যাবে না
    try:
        s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর', buyer_address='মিরপুর-১০', km='1')
        assert False
    except ValueError:
        pass
    # শুধু নাম+ফোন দিয়ে (অ্যাপ-সদস্য না হয়ে) অর্ডার করা যাবে না — শুধু অ্যাক্টিভ মেম্বারই পারবে
    try:
        s.create_delivery_order(T0, 'DO2', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর', buyer_address='মিরপুর-১০',
                                 km='1', buyer_name='রহিম', buyer_phone='01877778888')
        assert False
    except ValueError:
        pass
    # অ্যাক্টিভ না হওয়া (শুধু প্রি-রেজিস্টার করা) মেম্বারও পারবে না
    s.join(T0, 'PRE1', 'C')
    s.preregister(T0, 'PRE1', 'প্রি-মেম্বার', phone='01700000111')
    try:
        s.create_delivery_order(T0, 'DO3', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর', buyer_address='মিরপুর-১০',
                                 km='1', buyer='PRE1')
        assert False
    except ValueError:
        pass


def test_full_lifecycle_with_otp():
    s = base()
    _full_setup(s)
    s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর',
                             buyer_address='মিরপুর-১০', km='1', buyer='BUYER1')
    otp = s.mark_ready_for_pickup(T0, 'DO1')
    assert len(otp) == 4
    assert s.delivery_orders()['DO1'].status == 'ready_for_pickup'
    # কাস্টমারের নোটিফিকেশনে ওটিপি গেছে
    assert any(n['kind'] == 'delivery_otp' and otp in n['text'] for n in s.notifications('BUYER1'))

    s.rider_pick_up(T0, 'R1', 'DO1')
    assert s.delivery_orders()['DO1'].status == 'picked_up'

    try:
        s.confirm_delivery(T0, 'R1', 'DO1', '0000' if otp != '0000' else '1111')
        assert False
    except ValueError:
        pass

    s.confirm_delivery(T0, 'R1', 'DO1', otp)
    assert s.delivery_orders()['DO1'].status == 'delivered'
    assert s.riders()['R1'].available is True   # ডেলিভারি শেষে আবার ফাঁকা


def test_pick_up_wrong_rider_rejected():
    s = base()
    _full_setup(s)
    s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর',
                             buyer_address='মিরপুর-১০', km='1', buyer='BUYER1')
    s.mark_ready_for_pickup(T0, 'DO1')
    try:
        s.rider_pick_up(T0, 'NOT_R1', 'DO1')
        assert False
    except ValueError:
        pass


def test_weight_over_limit_rejects_whole_order():
    s = base()
    _full_setup(s)
    s.add_product(T0, 'P2', 'SHOP1', 'super', 'চাল ২০ কেজি বস্তা', 1000, weight_kg='20', size='large')
    s.approve_product(T0, 'P2', 'বাবু')
    try:
        s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P2', 1)], buyer_thana='মিরপুর',
                                 buyer_address='মিরপুর-১০', km='1', buyer='BUYER1')
        assert False
    except ValueError:
        pass
    # ব্যর্থ অর্ডার তৈরি হয়নি, রাইডারও ব্যস্ত হয়নি
    assert 'DO1' not in s.delivery_orders()
    assert s.riders()['R1'].available is True


def test_replays_correctly_after_reopen():
    """পুরো প্রবাহটা replay-safe কিনা যাচাই করতে 'TM' স্ট্যাটাস এখানে সরাসরি না বসিয়ে বাস্তব পথেই
    (আসল ম্যাচিং ইভেন্ট থেকে) অর্জন করানো হলো — নইলে db থেকে আবার খুললে replay-এর সময় apply_rider-এর
    টপ-ম্যাচার যাচাই ব্যর্থ হতো (যেহেতু সরাসরি বসানো স্ট্যাটাস কোনো ইভেন্ট থেকে আসে না)।"""
    import tempfile, os
    path = tempfile.mktemp(suffix='.db')
    try:
        s = Service(path)
        s.join(T0, 'C', company=True)
        s.set_category(T0, 'super', 10, 'বাবু')
        s.set_setting(T0, 'depth', 1, 'বাবু', reason='টেস্ট: কম গভীরতায় টপ-ম্যাচার দ্রুত যাচাই')

        _approved_physical_shop(s, 'SHOP1')
        s.add_product(T0, 'P1', 'SHOP1', 'super', 'চাল ৫ কেজি', 320, weight_kg='1', size='small')
        s.approve_product(T0, 'P1', 'বাবু')

        _active_member(s, 'REF1', thana='মিরপুর')
        s.set_supplier_referrer(T0, 'SHOP1', 'REF1')

        # depth=1 হলে topmatch_nodes()=4 — TM1 নিজে একবার কিনলে (d=0) +৩ জন সরাসরি সন্তান কিনলে (d=1)
        # মোট ৪, তখন TM1 বাস্তবেই 'TM' পায় (সরাসরি বসানো নয়, আসল ম্যাচিং-ইভেন্ট থেকে)
        s.join(T0, 'TM1', 'C')
        s.preregister(T0, 'TM1', 'টপ ম্যাচার', phone='01933334444')
        s.activate_registration(T0, 'TM1', division='ঢাকা', district='ঢাকা', upazila='মিরপুর', thana='মিরপুর',
                                 address='বিস্তারিত', nid='NID-TM1')
        s.market_order(T0, 'o_tm1', 'TM1', 'P1', 1)
        for i in range(3):
            cid = f'TC{i}'
            s.join(T0, cid, 'TM1')
            s.market_order(T0, f'o{i}', cid, 'P1', 1)
        s.advance(T0 + timedelta(hours=100))
        assert 'TM' in s._eng().m['TM1'].done

        _approved_rider(s, 'R1', thana='মিরপুর', shop_ref='SHOP1', top_matcher_ref='TM1')
        _active_member(s, 'BUYER1', thana='মিরপুর')

        s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর',
                                 buyer_address='মিরপুর-১০', km='1', buyer='BUYER1')
        otp = s.mark_ready_for_pickup(T0, 'DO1')
        s.rider_pick_up(T0, 'R1', 'DO1')
        s.confirm_delivery(T0, 'R1', 'DO1', otp)
        s.advance(T0 + timedelta(days=1, hours=1))
        day = T0.date().isoformat()
        amount = s.rider_settlement_due_list('R1')[0].amount
        s.rider_settlement_submit_proof(T0 + timedelta(days=1, hours=2), 'R1', day, 'bkash', amount, trxid='TRXR1')
        s.rider_settlement_match_statement(T0 + timedelta(days=1, hours=3), [dict(trxid='TRXR1', amount=str(amount))])

        s2 = Service(path)
        o = s2.delivery_orders()['DO1']
        assert o.status == 'delivered'
        assert o.rider == 'R1'
        assert s2.riders()['R1'].available is True
        assert s2.rider_settlement_due_list('R1')[0].status == 'matched'
    finally:
        if os.path.exists(path):
            os.remove(path)
