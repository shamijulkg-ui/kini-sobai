"""ফেরত/ক্লেইম প্রক্রিয়া: আবেদন জমা দিলে সেই অর্ডারের কমিশন ৭২ ঘণ্টা পার হলেও আটকে থাকে,
যতক্ষণ না সরবরাহকারী/অ্যাডমিন সিদ্ধান্ত নেয়। বাকি সব অর্ডার আগের মতোই ৭২ ঘণ্টায় পাকা হতে থাকে।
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
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    return s


def test_claim_holds_commission_past_72_hours():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.file_claim(T0 + timedelta(hours=70), 'CL1', 'o1', 'defect', True)
    # এই অর্ডার না পাকা না বাতিল, "held" অবস্থায়; ৭২ ঘণ্টা পার হলেও advance() এটাকে পাকা করবে না
    s.advance(T0 + timedelta(hours=100))
    assert s._eng().orders['o1']['status'] == 'pending'
    assert s._eng().orders['o1']['held'] is True


def test_other_orders_confirm_normally_while_one_is_held():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.market_order(T0, 'o2', 'A', 'P1', 1)
    s.file_claim(T0 + timedelta(hours=70), 'CL1', 'o1', 'defect', True)
    s.advance(T0 + timedelta(hours=100))
    assert s._eng().orders['o1']['status'] == 'pending'       # হোল্ড হয়ে আটকে আছে
    assert s._eng().orders['o2']['status'] == 'confirmed'      # বাকিটা ঠিকই পাকা হয়েছে


def test_supplier_approves_claim_refunds_order():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.file_claim(T0 + timedelta(hours=10), 'CL1', 'o1', 'defect', True)
    s.supplier_respond(T0 + timedelta(hours=12), 'CL1', True)
    assert s._eng().orders['o1']['status'] == 'cancelled'
    assert s.market.orders['o1']['refunded'] is True
    assert s.market.claims['CL1']['status'] == 'supplier_approved'


def test_supplier_reject_needs_a_reason():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.file_claim(T0 + timedelta(hours=10), 'CL1', 'o1', 'defect', True)
    try:
        s.supplier_respond(T0 + timedelta(hours=12), 'CL1', False, '')
        assert False
    except ValueError:
        pass
    s.supplier_respond(T0 + timedelta(hours=12), 'CL1', False, 'পণ্য ঠিকই ছিল, ছবিতে প্রমাণ')
    assert s.market.claims['CL1']['status'] == 'supplier_rejected'


def test_no_supplier_response_auto_approves_after_window():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.file_claim(T0 + timedelta(hours=10), 'CL1', 'o1', 'defect', True)
    # ৪৮ ঘণ্টা সরবরাহকারীর যাচাইয়ের সময়; তার আগে চেক করলে কিছু হবে না
    s.auto_approve_claim(T0 + timedelta(hours=20), 'CL1')
    assert s.market.claims['CL1']['status'] == 'filed'
    # ৪৮ ঘণ্টা পার হওয়ার পর চেক করলে স্বয়ংক্রিয় অনুমোদন, অর্ডার বাতিল
    s.auto_approve_claim(T0 + timedelta(hours=10 + 49), 'CL1')
    assert s.market.claims['CL1']['status'] == 'supplier_approved'
    assert s._eng().orders['o1']['status'] == 'cancelled'


def test_customer_appeal_and_admin_approves():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.file_claim(T0 + timedelta(hours=10), 'CL1', 'o1', 'defect', True)
    s.supplier_respond(T0 + timedelta(hours=12), 'CL1', False, 'ঠিক ছিল')
    s.appeal_claim(T0 + timedelta(hours=13), 'CL1')
    assert s.market.claims['CL1']['status'] == 'appealed'
    s.admin_decide_claim(T0 + timedelta(hours=20), 'CL1', True, 'বাবু', 'প্রমাণ অস্পষ্ট, কাস্টমারের পক্ষে')
    assert s.market.claims['CL1']['status'] == 'admin_approved'
    assert s._eng().orders['o1']['status'] == 'cancelled'
    assert s.market.claims['CL1']['loss_from_supplier'] is True


def test_admin_rejects_appeal_releases_hold_and_confirms_sale():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.file_claim(T0 + timedelta(hours=70), 'CL1', 'o1', 'defect', True)   # ৭২ ঘণ্টার কাছাকাছি সময়ে আবেদন
    s.supplier_respond(T0 + timedelta(hours=90), 'CL1', False, 'ঠিক ছিল')   # ৭২ ঘণ্টা পার হয়ে গেছে, তবুও হোল্ডে আছে
    s.appeal_claim(T0 + timedelta(hours=95), 'CL1')
    s.admin_decide_claim(T0 + timedelta(hours=100), 'CL1', False, 'বাবু', 'সরবরাহকারীর প্রমাণ যথেষ্ট')
    assert s.market.claims['CL1']['status'] == 'admin_rejected'
    assert s._eng().orders['o1']['status'] == 'confirmed'      # এতক্ষণে বিক্রি দাঁড়িয়ে গেল, কমিশন পাকা


def test_no_appeal_within_window_finalizes_rejection():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.file_claim(T0 + timedelta(hours=10), 'CL1', 'o1', 'defect', True)
    s.supplier_respond(T0 + timedelta(hours=12), 'CL1', False, 'ঠিক ছিল')
    s.finalize_claim(T0 + timedelta(hours=20), 'CL1')          # ২৪ ঘণ্টার আপিল-সময় এখনো পার হয়নি
    assert s.market.claims['CL1']['status'] == 'supplier_rejected'
    s.finalize_claim(T0 + timedelta(hours=12 + 25), 'CL1')     # এখন পার হয়ে গেছে, আপিলও করেনি (হোল্ড উঠে গেল)
    assert s.market.claims['CL1']['status'] == 'final_rejected'
    s.advance(T0 + timedelta(hours=100))   # স্বাভাবিক ৭২ ঘণ্টার সময় পার হলে এবার পাকা হবে
    assert s._eng().orders['o1']['status'] == 'confirmed'


def test_cannot_claim_without_reason_match_or_photo():
    s = base()
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    try:
        s.file_claim(T0 + timedelta(hours=10), 'CL1', 'o1', 'defect', False)   # ছবি নেই
        assert False
    except ValueError:
        pass
    s.set_return_policy(T0, 'super', True, 'বাবু', 'দরজায় দেখে নিতে হবে')   # এখন থেকে "ফেরত নেই" ক্যাটাগরি
    s.market_order(T0, 'o2', 'A', 'P1', 1)
    try:
        s.file_claim(T0 + timedelta(hours=10), 'CL2', 'o2', 'mind', True)   # দরজায়-দেখা না-ফেরত পণ্যে মন-বদল চলে না
        assert False
    except ValueError:
        pass
    s.file_claim(T0 + timedelta(hours=10), 'CL3', 'o2', 'hidden', True)   # লুকানো ত্রুটিতে তবুও আবেদন চলে


def test_high_supplier_reject_rate_flagged():
    s = base()
    for i in range(5):
        oid = f'o{i}'
        s.market_order(T0, oid, 'A', 'P1', 1)
        s.file_claim(T0 + timedelta(hours=10), f'CL{i}', oid, 'defect', True)
        s.supplier_respond(T0 + timedelta(hours=12), f'CL{i}', False, 'ঠিক ছিল')   # সবগুলোই প্রত্যাখ্যান
    alerts = s.fraud_alerts(T0 + timedelta(hours=20))
    assert any(a['type'] == 'high_supplier_reject_rate' and a['supplier'] == 'S1' for a in alerts)


def test_claims_replay_correctly_after_reopen():
    import os, tempfile
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    s = Service(p)
    s.join(T0, 'C', company=True); s.join(T0, 'A', 'C')
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    s.activate_registration(T0, 'A', division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-A')
    s.set_category(T0, 'super', 10, 'বাবু')
    s.register_supplier(T0, 'S1', 'রহিম স্টোর', kind='individual', nid='SNID1', account='বিকাশ-সাপ্লায়ার', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    s.add_product(T0, 'P1', 'S1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু')
    s.market_order(T0, 'o1', 'A', 'P1', 1)
    s.file_claim(T0 + timedelta(hours=10), 'CL1', 'o1', 'defect', True)
    s.supplier_respond(T0 + timedelta(hours=12), 'CL1', True)
    s.db.close()
    r = Service(p)
    assert r.market.claims['CL1']['status'] == 'supplier_approved'
    assert r._eng().orders['o1']['status'] == 'cancelled'
