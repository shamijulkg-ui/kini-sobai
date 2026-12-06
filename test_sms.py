"""ওটিপি চাওয়ার সাথে সাথে এসএমএস গেটওয়েতে (এখন নকল/mock) পাঠানো হচ্ছে কিনা, তার পরীক্ষা।
আসল কোম্পানির সাথে চুক্তি হলে sms.py-র HttpSmsGateway বসিয়ে বদলাতে হবে, এই পরীক্ষাগুলো তখনও একইভাবে চলবে
(sms.MockSmsGateway বদলে না দেওয়া পর্যন্ত)।
"""
from datetime import datetime, timedelta
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.buy(T0, 'o1', 'A', 2)
    s.advance(T0 + timedelta(hours=100))
    return s


def test_otp_request_sends_sms_when_phone_known():
    s = base()
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    now = T0 + timedelta(hours=101)
    code = s.request_otp(now, 'A', 'withdraw')
    assert len(s.sms.sent) == 1
    assert s.sms.sent[0]['to'] == '01700000000'
    assert code in s.sms.sent[0]['text']


def test_otp_request_sends_nothing_without_phone():
    """কারো এখনো প্রি-রেজিস্ট্রেশনই করা হয়নি (ফোন নম্বর জানা নেই) — এসএমএস পাঠানোর চেষ্টাই হবে না।"""
    s = base()
    now = T0 + timedelta(hours=101)
    s.request_otp(now, 'A', 'withdraw')
    assert len(s.sms.sent) == 0


def test_replaying_from_db_never_resends_old_otp_sms():
    """সার্ভার বন্ধ-খোলা হলে পুরনো ঘটনা আবার চালানো (replay) হয়, কিন্তু এসএমএস আবার পাঠানো হবে না।"""
    import os, tempfile
    p = os.path.join(tempfile.mkdtemp(), 'k.db')
    s = Service(p)
    s.join(T0, 'C', company=True); s.join(T0, 'A', 'C')
    s.buy(T0, 'o1', 'A', 2); s.advance(T0 + timedelta(hours=100))
    s.preregister(T0, 'A', 'রহিম', phone='01700000000')
    now = T0 + timedelta(hours=101)
    s.request_otp(now, 'A', 'withdraw')
    s.db.close()
    r = Service(p)                       # পুরনো ঘটনা থেকে ফেরানো (replay)
    assert len(r.sms.sent) == 0          # নতুন গেটওয়ে অবজেক্ট, কোনো পুরনো এসএমএস আবার পাঠানো হয়নি
