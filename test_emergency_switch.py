"""জরুরি সুইচ: অ্যাডমিন এক ক্লিকে (বা গোপন ৩-টাচ ইঙ্গিতে) পুরো MLM কার্যকলাপ (ম্যাচিং/রেফার/
স্ট্রেইট-লাইন/জিপিএসএম/লেভেল ও র‍্যাংক উপহার) বন্ধ/হিডেন করতে পারে — সব জায়গায় (ইঞ্জিনের হিসাবেও) একই রকম
থেমে যায়, কিন্তু পণ্য অর্ডার, সাপ্লায়ার পেমেন্ট, সাধারণ ই-কমার্স আগের মতোই চলতে থাকে।
বন্ধ করা যায় কারণ-সহ দ্রুত (emergency_mlm_stop, কারণ নিজে থেকেই লেখা), কিন্তু আবার চালু করতে হলে
শুধু সেটিংস থেকেই (restore_mlm) করা যায়, খালি কারণ দিলে আটকে যায় (বাড়তি নিশ্চয়তা)।
"""
from datetime import timedelta, datetime
from decimal import Decimal as D
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চকলেট বক্স', 300)   # ৩০০ × ১০% = ৩০ টাকা = ১ পয়েন্ট
    s.approve_product(T0, 'P1', 'বাবু')
    return s


def test_mlm_active_true_by_default():
    s = base()
    assert s.is_mlm_active() is True


def test_emergency_stop_freezes_matching_and_referral_commission():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1)                  # A আগে থেকেই সক্রিয় হয়ে যাক (MLM চালু অবস্থায়)
    s.advance(T0 + timedelta(hours=73))
    e = s._eng()
    assert e.m['A'].active is True

    s.emergency_mlm_stop(T0 + timedelta(hours=74), by='বাবু')
    assert s.is_mlm_active() is False

    s.join(T0 + timedelta(hours=74), 'D', 'C')
    s.market_order(T0 + timedelta(hours=74), 'o2', 'D', 'P1', 1)   # নতুন কাস্টমার, সুইচ বন্ধ অবস্থায় কেনে
    at = T0 + timedelta(hours=74 + 73)
    s.advance(at)
    # অর্ডার নিশ্চিত হয় (পণ্য/সাপ্লায়ার ফ্লো অক্ষুণ্ণ), কিন্তু D কখনো সক্রিয় (green) হয় না, কোনো MLM কমিশন জমে না
    assert e.orders['o2']['status'] == 'confirmed'
    assert e.m['D'].active is False
    assert e.balance('D') == D(0)
    assert e.balance('C', kinds=['referral']) == D(0)  # C (D-এর রেফারার) কোনো রেফার কমিশনও পায়নি, সুইচ বন্ধ থাকায়


def test_supplier_side_unaffected_while_mlm_stopped():
    """সুইচ বন্ধ থাকলেও অর্ডারটা স্বাভাবিক ই-কমার্স হিসেবে সম্পন্ন (confirmed) হয়, সাপ্লায়ার পেমেন্ট ফ্লো আগের মতোই।"""
    s = base()
    s.emergency_mlm_stop(T0, by='বাবু')
    s.join(T0, 'D', 'C')
    s.market_order(T0, 'o1', 'D', 'P1', 1)
    at = T0 + timedelta(hours=73)
    s.advance(at)
    assert s._eng().orders['o1']['status'] == 'confirmed'


def test_referral_commission_stays_zero_for_shared_order_while_stopped():
    s = base()
    s.emergency_mlm_stop(T0, by='বাবু')
    s.shared_market_order(T0, 'o1', 'D', 'A', 'P1', 1)   # A-এর শেয়ার লিংকে D কিনলো
    at = T0 + timedelta(hours=73)
    s.advance(at)
    e = s._eng()
    assert e.m['D'].referrer == 'A'            # বসানো (placement) ঠিকই হয়
    assert e.balance('A', kinds=['referral']) == D(0)   # কিন্তু রেফার কমিশন MLM বন্ধ থাকায় জমেনি


def test_restore_requires_a_reason():
    s = base()
    s.emergency_mlm_stop(T0, by='বাবু')
    try:
        s.restore_mlm(T0 + timedelta(hours=1), by='বাবু', reason='')
        assert False
    except ValueError:
        pass
    assert s.is_mlm_active() is False


def test_restore_with_reason_resumes_matching_and_commission():
    s = base()
    s.emergency_mlm_stop(T0, by='বাবু')
    s.restore_mlm(T0 + timedelta(hours=1), by='বাবু', reason='সমস্যা মিটেছে, আইনজীবীর অনুমতি')
    assert s.is_mlm_active() is True
    s.market_order(T0 + timedelta(hours=1), 'o1', 'A', 'P1', 1)
    s.advance(T0 + timedelta(hours=74))
    e = s._eng()
    assert e.m['A'].active is True             # সুইচ আবার চালু হওয়ার পর স্বাভাবিক MLM হিসাব চলছে


def test_gesture_restore_needs_no_reason_and_resumes_matching():
    """৩০-টাচ গেস্টার পথ: কোনো টাইপ-করা কারণ ছাড়াই তাৎক্ষণিক চালু হয়ে যায়, কারণ নিজে থেকেই খাতায় লেখা থাকে।"""
    s = base()
    s.emergency_mlm_stop(T0, by='বাবু')
    s.gesture_restore_mlm(T0 + timedelta(hours=1), by='বাবু')
    assert s.is_mlm_active() is True
    s.market_order(T0 + timedelta(hours=1), 'o1', 'A', 'P1', 1)
    s.advance(T0 + timedelta(hours=74))
    e = s._eng()
    assert e.m['A'].active is True


def test_direct_setting_change_without_reason_is_rejected():
    """mlm_active legal=True চিহ্নিত, তাই সরাসরি set_setting দিয়ে কারণ ছাড়া বদলানো যাবে না।"""
    s = base()
    try:
        s.set_setting(T0, 'mlm_active', False, 'বাবু', reason='')
        assert False
    except ValueError:
        pass


def test_emergency_switch_replays_correctly_after_reopen():
    import os, tempfile
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    s = Service(p)
    s.join(T0, 'C', company=True); s.join(T0, 'A', 'C')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চকলেট বক্স', 300)
    s.approve_product(T0, 'P1', 'বাবু')
    s.emergency_mlm_stop(T0, by='বাবু')
    s.db.close()
    r = Service(p)
    assert r.is_mlm_active() is False
