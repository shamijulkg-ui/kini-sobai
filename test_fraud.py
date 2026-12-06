"""জালিয়াতি সতর্কতা (লাল সংকেত): সিস্টেম নিজে কাউকে আটকায় না, শুধু অ্যাডমিনকে সন্দেহজনক প্যাটার্ন জানায়।
"""
from datetime import datetime, timedelta
from engine import Engine, Config

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    e = Engine(Config(depth=3))
    e.join('C', company=True)
    e.join('M0', 'C')
    return e


def test_same_account_different_din_flagged():
    e = base()
    e.join('A1', 'M0', din='D-1')
    e.join('A2', 'M0', din='D-2')   # ভিন্ন ব্যক্তি
    e.add_account('A1', 'বিকাশ-০১৭xxxxx', T0)
    e.add_account('A2', 'বিকাশ-০১৭xxxxx', T0)   # একই হিসাব নম্বর, কিন্তু ভিন্ন DIN
    alerts = e.fraud_alerts(T0.date())
    kinds = [a['type'] for a in alerts]
    assert 'same_account_multi_din' in kinds


def test_same_din_multiple_aids_same_account_not_flagged():
    """একই ব্যক্তির (একই DIN) একাধিক AID একই হিসাব ব্যবহার করলে এটা স্বাভাবিক, কোনো অ্যালার্ট না।"""
    e = base()
    e.join('A1', 'M0', din='D-9')
    e.join('A2', 'M0', din='D-9')
    e.add_account('A1', 'বিকাশ-০১৯xxxxx', T0)
    e.add_account('A2', 'বিকাশ-০১৯xxxxx', T0)
    alerts = e.fraud_alerts(T0.date())
    assert alerts == []


def test_repeated_buy_return_flagged():
    e = base()
    e.join('A', 'M0')
    for i in range(3):
        oid = f'o{i}'
        e.buy(oid, 'A', 1, T0 + timedelta(hours=i))
        e.refund(oid, T0 + timedelta(hours=i, minutes=30))   # ৭২ ঘণ্টার আগেই বাতিল, তিনবার
    alerts = e.fraud_alerts(T0.date(), return_flag_count=3, return_flag_days=30)
    found = [a for a in alerts if a['type'] == 'repeated_buy_return' and a['member'] == 'A']
    assert len(found) == 1 and found[0]['count'] == 3


def test_one_or_two_cancels_not_flagged_below_threshold():
    e = base()
    e.join('A', 'M0')
    for i in range(2):
        oid = f'o{i}'
        e.buy(oid, 'A', 1, T0 + timedelta(hours=i))
        e.refund(oid, T0 + timedelta(hours=i, minutes=30))
    alerts = e.fraud_alerts(T0.date(), return_flag_count=3, return_flag_days=30)
    assert not any(a['type'] == 'repeated_buy_return' for a in alerts)


def test_fraud_decision_logged_and_not_erasable():
    e = base()
    e.join('A', 'M0')
    e.record_fraud_decision('A', 'তদন্ত শুরু', 'বাবু', T0, 'সন্দেহজনক ফেরত')
    e.record_fraud_decision('A', 'নির্দোষ প্রমাণিত', 'বাবু', T0 + timedelta(days=2), '')
    log = e.fraud_log()
    assert len(log) == 2
    assert 'তদন্ত শুরু' in log[0]['ref'] and 'নির্দোষ প্রমাণিত' in log[1]['ref']


def test_service_level_fraud_alerts_and_decision_log_persist():
    import os, tempfile
    from service import Service
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    s = Service(p)
    s.join(T0, 'C', company=True)
    s.join(T0, 'A1', 'C', din='D-7')
    s.join(T0, 'A2', 'C', din='D-8')
    code1 = s.request_otp(T0, 'A1', 'add_account'); s.verify_otp(T0, 'A1', 'add_account', code1)
    s.add_account(T0, 'A1', 'বিকাশ-শেয়ার্ড')
    code2 = s.request_otp(T0, 'A2', 'add_account'); s.verify_otp(T0, 'A2', 'add_account', code2)
    s.add_account(T0, 'A2', 'বিকাশ-শেয়ার্ড')
    alerts = s.fraud_alerts(T0)
    assert any(a['type'] == 'same_account_multi_din' for a in alerts)
    s.record_fraud_decision(T0, 'A1', 'তদন্ত শুরু', 'বাবু', 'একই হিসাব দুই DIN-এ')
    s.db.close()
    r = Service(p)
    assert len(r.fraud_log()) == 1
