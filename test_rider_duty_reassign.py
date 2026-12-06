"""রাইডারের 'আজ ডিউটিতে আছি/নাই' টগল + নির্দিষ্ট সময়ের (rider_pickup_timeout_minutes) মধ্যে পিকআপ না
করলে অন্য রাইডারের কাছে স্বয়ংক্রিয় পুনর্বরাদ্দ।
"""
from datetime import datetime, timedelta
from test_delivery_orders import base, _full_setup, _approved_rider

T0 = datetime(2026, 1, 1, 10, 0)


def _with_two_riders(s):
    """_full_setup()-এর R1 ছাড়াও একই থানায়, একই রেফারেন্সে দ্বিতীয় রাইডার R2।"""
    _full_setup(s)
    _approved_rider(s, rid='R2', thana='মিরপুর', shop_ref='SHOP1', top_matcher_ref='TM1')


def test_off_duty_rider_not_assigned():
    s = base()
    _with_two_riders(s)
    s.set_rider_duty(T0, 'R1', False)
    o = s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর',
                                 buyer_address='ক', km='1', buyer='BUYER1')
    assert o.rider == 'R2'


def test_both_off_duty_rejected():
    s = base()
    _with_two_riders(s)
    s.set_rider_duty(T0, 'R1', False)
    s.set_rider_duty(T0, 'R2', False)
    try:
        s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর',
                                 buyer_address='ক', km='1', buyer='BUYER1')
        assert False
    except ValueError:
        pass


def test_overdue_pickup_reassigns_to_other_rider():
    s = base()
    _with_two_riders(s)
    o = s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর',
                                 buyer_address='ক', km='1', buyer='BUYER1')
    first_rider = o.rider
    s.mark_ready_for_pickup(T0, 'DO1')
    # ১৫ মিনিটের মধ্যে কিছু হবে না
    s.advance(T0 + timedelta(minutes=10))
    assert s.delivery_orders()['DO1'].rider == first_rider
    # ১৫ মিনিট পার হলে অন্য রাইডারের কাছে চলে যাবে
    s.advance(T0 + timedelta(minutes=16))
    o = s.delivery_orders()['DO1']
    assert o.rider != first_rider
    assert o.reassigned_from == [first_rider]
    # পুরনো রাইডার আবার ফাঁকা, নতুন রাইডার ব্যস্ত
    assert s.riders()[first_rider].available is True
    assert s.riders()[o.rider].available is False
    # দুজনকেই নোটিফিকেশন যাওয়ার কথা
    old_notifs = s.rider_notifications(first_rider)
    assert any(n['kind'] == 'delivery_reassigned' for n in old_notifs)
    new_notifs = s.rider_notifications(o.rider)
    assert any(n['kind'] == 'delivery_ready_for_pickup' for n in new_notifs)


def test_no_other_candidate_stays_with_same_rider():
    s = base()
    _full_setup(s)   # শুধু একজন রাইডার (R1)
    o = s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর',
                                 buyer_address='ক', km='1', buyer='BUYER1')
    s.mark_ready_for_pickup(T0, 'DO1')
    s.advance(T0 + timedelta(minutes=30))
    assert s.delivery_orders()['DO1'].rider == 'R1'


def test_rider_picked_up_before_timeout_not_reassigned():
    s = base()
    _with_two_riders(s)
    o = s.create_delivery_order(T0, 'DO1', 'SHOP1', [('P1', 1)], buyer_thana='মিরপুর',
                                 buyer_address='ক', km='1', buyer='BUYER1')
    first_rider = o.rider
    s.mark_ready_for_pickup(T0, 'DO1')
    s.rider_pick_up(T0, first_rider, 'DO1')
    s.advance(T0 + timedelta(minutes=30))
    assert s.delivery_orders()['DO1'].rider == first_rider
    assert s.delivery_orders()['DO1'].status == 'picked_up'
