import sys, os, tempfile; sys.path.insert(0,'.')
from datetime import datetime, timedelta
from decimal import Decimal as D
from service import Service
T0 = datetime(2026, 1, 1, 10, 0)

def otp(s, at, mid, purpose):
    """পরীক্ষার সুবিধার্থে: ওটিপি চেয়ে সাথে সাথে যাচাইও করে ফেলে।"""
    code = s.request_otp(at, mid, purpose)
    s.verify_otp(at, mid, purpose, code)

def build(path):
    s = Service(path)
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C'); s.join(T0, 'B', 'A'); s.join(T0, 'X', 'B')
    for i, m in enumerate(['A', 'B', 'X']): s.buy(T0, f'o{i}', m, 2)
    s.advance(T0 + timedelta(hours=100))
    for m in ('A', 'B', 'X'):            # তোলার জন্য কেওয়াইসি (রেজিস্ট্রেশন) সম্পূর্ণ করা, নইলে withdraw আটকে যাবে
        s.preregister(T0, m, m, phone='017' + m * 8)
        s.activate_registration(T0, m, division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid='NID-' + m)
    return s

def test_reopen_gives_same_state():
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    a = build(p)
    bal = {m: a._eng().balance(m) for m in ('A', 'B', 'X')}
    n = len(a._eng().ledger)
    a.db.close()
    b = Service(p)                      # নতুন করে খুলে খাতা থেকে ফেরানো
    assert {m: b._eng().balance(m) for m in ('A', 'B', 'X')} == bal and len(b._eng().ledger) == n

def test_failed_action_not_stored():
    s = build(':memory:')
    try: s.buy(T0, 'bad', 'NOBODY', 1); assert False
    except Exception: pass
    otp(s, T0 + timedelta(days=500), 'A', 'withdraw')   # ওটিপি ঠিকঠাক, এটা খাতায় লেখা হবে (ব্যর্থ নয়)
    before = s.db.execute('select count(*) from events').fetchone()[0]
    try: s.withdraw(T0 + timedelta(days=500), 'A', 1); assert False   # লক/ব্লকের কারণে ব্যর্থ, খাতায় কিছু লেখা হবে না
    except ValueError: pass
    assert s.db.execute('select count(*) from events').fetchone()[0] == before

def test_settings_persist_and_apply():
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    s = Service(p); s.join(T0, 'C', company=True)
    s.set_setting(T0, 'own_points_drop', False, 'বাবু', 'পরীক্ষা')
    s.set_setting(T0, 'vat_rate', D(5), 'বাবু', 'হিসাবরক্ষক')
    s.db.close(); r = Service(p)
    assert r._eng().cfg.own_points_drop is False and r.settings.val['vat_rate'] == D(5)
    assert len(r.settings.log) == 2

def test_member_view():
    s = build(':memory:')
    v = s.member_view('A', T0 + timedelta(hours=100))
    assert v['status'] in ('green', 'yellow') and D(v['confirmed']) > 0
    assert len(v['levels']) == 10 and v['rank']['next_name'] == 'যাত্রা'

def test_flush_hidden_from_member():
    from settings import Settings
    s = Service(':memory:'); s.join(T0, 'C', company=True)
    s._eng().cfg.daily_cap = D(14)                                 # পরীক্ষার জন্য ছোট সীমা
    s.join(T0, 'M0', 'C')
    for i in range(1, 40): s.join(T0, f'M{i}', f'M{(i-1)//3}')
    for i in range(40): s.buy(T0, f'o{i}', f'M{i}', 7)
    s.advance(T0 + timedelta(hours=100))
    e = s._eng(); assert e.balance('M0', ('flush',)) < 0           # ভেতরে ফ্লাশ হয়েছে
    v = s.member_view('M0', T0 + timedelta(hours=100))
    shown = sum(D(r['amount']) for r in v['recent'] if r['code'] in ('matching', 'reward'))
    assert shown == D(14)                                            # সদস্য সীমা পর্যন্তই দেখে
    assert all(r['code'] != 'flush' for r in v['recent'])

def test_withdrawals_separate():
    s = build(':memory:')
    otp(s, T0 + timedelta(hours=101), 'A', 'withdraw')
    s.withdraw(T0 + timedelta(hours=101), 'A', D('0.5'))
    v = s.member_view('A', T0 + timedelta(hours=101))
    assert v['withdrawals'][0]['amount'] == '0.5' and all(r['code'] != 'withdraw' for r in v['recent'])

def test_withdraw_flow_account_wait_paid_reject():
    s = build(':memory:'); now = T0 + timedelta(hours=101)
    otp(s, now, 'A', 'add_account')
    s.add_account(now, 'A', 'বিকাশ ০১৭১২৩৪৫৬৭৮')
    otp(s, now + timedelta(hours=1), 'A', 'withdraw')
    try: s.withdraw(now + timedelta(hours=1), 'A', 1, 'বিকাশ ০১৭১২৩৪৫৬৭৮'); assert False   # ২৪ ঘণ্টা পার হয়নি
    except ValueError: pass
    otp(s, now + timedelta(hours=30), 'A', 'withdraw')
    try: s.withdraw(now + timedelta(hours=30), 'A', 1, 'অন্য নম্বর'); assert False             # যোগ করা নেই
    except ValueError: pass
    later = now + timedelta(hours=30)
    bal0 = s._eng().balance('A')
    otp(s, later, 'A', 'withdraw')
    w = s.withdraw(later, 'A', 2, 'বিকাশ ০১৭১২৩৪৫৬৭৮')
    assert s._eng().balance('A') == bal0 - 2
    v = s.member_view('A', later); assert v['withdrawals'][0]['status'] == 'pending'
    s.pay_withdrawal(later, w, '0.5')
    v = s.member_view('A', later); x = v['withdrawals'][0]
    assert x['status'] == 'paid' and x['net'] == '1.5' and x['charge'] == '0.5'
    otp(s, later, 'A', 'withdraw')
    w2 = s.withdraw(later, 'A', 1, 'বিকাশ ০১৭১২৩৪৫৬৭৮'); s.reject_withdrawal(later, w2, 'নম্বর ভুল')
    assert s._eng().balance('A') == bal0 - 2                      # প্রত্যাখ্যানে টাকা ফেরত
    v = s.member_view('A', later)
    assert D(v['total_withdrawn']) == 2 and D(v['total_income']) == D(v['confirmed']) + 2

def test_withdraw_survives_reopen():
    import tempfile, os
    p = os.path.join(tempfile.mkdtemp(), 'k.db'); s = build(p); now = T0 + timedelta(hours=101)
    otp(s, now, 'A', 'add_account'); s.add_account(now, 'A', 'ব্যাংক'); later = now + timedelta(hours=30)
    otp(s, later, 'A', 'withdraw')
    w = s.withdraw(later, 'A', 1, 'ব্যাংক'); s.pay_withdrawal(later, w, '0.1')
    bal = s._eng().balance('A'); s.db.close()
    r = Service(p); assert r._eng().balance('A') == bal and r._eng().withdrawals['W1']['status'] == 'paid'

def test_tds_off_by_default_and_on_with_tin():
    s = build(':memory:'); now = T0 + timedelta(hours=101)
    otp(s, now, 'A', 'add_account'); s.add_account(now, 'A', 'বিকাশ'); later = now + timedelta(hours=30)
    otp(s, later, 'A', 'withdraw')
    w = s.withdraw(later, 'A', 2, 'বিকাশ'); s.pay_withdrawal(later, w, '0.2')
    x = s.member_view('A', later)['withdrawals'][0]
    assert x['tds'] == '0' and x['net'] == '1.8'                      # বন্ধ থাকলে টিডিএস নেই
    # সুইচ চালু (আইনজীবী/হিসাবরক্ষকের অনুমতির পর), টিআইএন সহ ৫%, ছাড়া ১০% (উদাহরণ)
    s.set_setting(later, 'tds_enabled', True, 'বাবু', 'হিসাবরক্ষক নিশ্চিত করেছেন')
    s.set_setting(later, 'tds_rate', D(5), 'বাবু', 'উদাহরণ'); s.set_setting(later, 'tds_rate_no_tin', D(10), 'বাবু', 'উদাহরণ')
    otp(s, later, 'A', 'withdraw')
    w2 = s.withdraw(later, 'A', 2, 'বিকাশ'); s.pay_withdrawal(later, w2, '0.2')
    y = s.member_view('A', later)['withdrawals'][0]
    assert y['tds'] == '0.20' and y['net'] == '1.60'                  # ২ − ০.২০ (১০%) − ০.২০ চার্জ
    s.set_tin(later, 'A', 'TIN123')
    otp(s, later, 'A', 'withdraw')
    w3 = s.withdraw(later, 'A', 2, 'বিকাশ'); s.pay_withdrawal(later, w3, '0.2')
    z = s.member_view('A', later)['withdrawals'][0]
    assert z['tds'] == '0.10' and z['net'] == '1.70'
    rep = s._eng().tds_report(later.year, later.month)
    assert len(rep) == 1 and rep[0]['tds'] == D('0.30') and rep[0]['gross'] == D(4)

def test_tds_survives_reopen():
    import tempfile, os
    p = os.path.join(tempfile.mkdtemp(), 'k.db'); s = build(p); now = T0 + timedelta(hours=101)
    s.set_setting(now, 'tds_enabled', True, 'বাবু', 'পরীক্ষা'); s.set_setting(now, 'tds_rate', D(5), 'বাবু', 'পরীক্ষা')
    s.set_tin(now, 'A', 'T1')
    otp(s, now, 'A', 'add_account'); s.add_account(now, 'A', 'ব্যাংক'); later = now + timedelta(hours=30)
    otp(s, later, 'A', 'withdraw')
    w = s.withdraw(later, 'A', 2, 'ব্যাংক'); s.pay_withdrawal(later, w, '0.1'); s.db.close()
    r = Service(p); assert r._eng().withdrawals['W1']['tds'] == D('0.10') and r._eng().tds_report(later.year, later.month)

def test_return_policy_survives_reopen():
    import tempfile, os
    p = os.path.join(tempfile.mkdtemp(), 'k.db'); s = build(p); now = T0 + timedelta(hours=101)
    s.set_category(now, 'মুদি', 10, 'বাবু'); s.set_return_policy(now, 'মুদি', True, 'বাবু', 'খাবার')
    s.set_setting(now, 'return_hidden_defect_claim', False, 'বাবু', 'আইনজীবী'); s.db.close()
    r = Service(p); st = r.settings
    assert st.return_rule('মুদি') == 'none' and not st.can_claim_return('none', 'hidden')

if __name__ == '__main__':
    ok=fail=0
    for n,f in sorted(globals().items()):
        if n.startswith('test_'):
            try: f(); ok+=1; print('পাস  ',n)
            except Exception as e: fail+=1; print('ফেল  ',n,repr(e)[:200])
    print(f'\nমোট পাস {ok}, ফেল {fail}')
