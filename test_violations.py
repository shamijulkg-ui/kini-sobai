import sys; sys.path.insert(0, '.')
from datetime import datetime, timedelta
from settings import Settings
from violations import Case, ViolationError, suggested, confirmed_count
T = datetime(2026, 11, 24, 10, 0); S = Settings()
def fails(f):
    try: f()
    except ViolationError: return True
    return False
def mk(kind='packet_card', prior=0, cid='V1'): return Case(cid, 'SA', kind, ['ছবি'], T, S, prior)

def test_no_case_without_evidence():
    assert fails(lambda: Case('V', 'SA', 'packet_card', [], T, S))
    assert fails(lambda: Case('V', 'SA', 'অজানা', ['x'], T, S))

def test_ladder_and_severe():
    assert [suggested('packet_card', n) for n in (0, 1, 2, 5)] == ['warning', 'hold', 'suspend', 'suspend']
    for k in ('off_payment', 'data_misuse', 'secret_leak'): assert suggested(k, 0) == 'suspend'

def test_order_of_steps_enforced():
    c = mk()
    assert fails(lambda: c.send_notice(T, 'অ')) and fails(lambda: c.decide(T, 'অ', 'warning', 'x')) and fails(lambda: c.verify(T, 'অ', ''))
    c.verify(T, 'অ', 'ছবিতে পরিষ্কার'); c.send_notice(T, 'অ')
    assert c.deadline() == T + timedelta(days=7)

def test_reply_window_and_decision_wait():
    c = mk(); c.verify(T, 'অ', 'ঠিক'); c.send_notice(T, 'অ')
    assert fails(lambda: c.decide(T + timedelta(days=3), 'অ', 'warning', 'x'))      # সময় চলছে
    c.decide(T + timedelta(days=8), 'অ', 'warning', 'জবাব আসেনি')                      # সময় পেরোলে
    assert c.st == 'decided' and not c.payout_held
    d = mk(cid='V2'); d.verify(T, 'অ', 'ঠিক'); d.send_notice(T, 'অ')
    assert fails(lambda: d.supplier_reply(T + timedelta(days=9), 'দেরি')) and fails(lambda: d.supplier_reply(T, ''))
    d.supplier_reply(T + timedelta(days=2), 'ভুলে হয়েছে'); d.decide(T + timedelta(days=2), 'অ', 'warning', 'প্রথমবার'); assert d.st == 'decided'

def test_hold_and_suspend_effects_and_appeal_once():
    c = mk(prior=1); c.verify(T, 'অ', 'ঠিক'); c.send_notice(T, 'অ'); c.supplier_reply(T, 'না'); c.decide(T, 'অ', 'hold', 'দ্বিতীয়বার')
    assert c.payout_held and not c.suspended and not c.below_suggestion()
    assert fails(lambda: c.appeal(T, '')); c.appeal(T, 'ভুল বিচার'); assert fails(lambda: c.appeal(T, 'আবার'))
    assert fails(lambda: c.decide(T, 'অ', 'warning', 'x'))
    c.final(T, 'অ', 'warning', 'আপিলে কমানো হলো'); assert not c.payout_held and c.st == 'final'

def test_below_suggestion_flagged():
    c = mk(kind='data_misuse'); c.verify(T, 'অ', 'ঠিক'); c.send_notice(T, 'অ'); c.supplier_reply(T, 'ক'); c.decide(T, 'অ', 'warning', 'ছোট ভুল')
    assert c.below_suggestion()

def test_dismissed_has_no_effect_and_counts():
    c = mk(); c.dismiss(T, 'অ', 'প্রমাণ অপর্যাপ্ত'); assert c.st == 'dismissed' and not c.payout_held and not fails(lambda: None)
    a = mk(cid='A'); a.verify(T, 'অ', 'ঠিক'); a.send_notice(T, 'অ'); a.supplier_reply(T, 'ক'); a.decide(T, 'অ', 'warning', 'ক'); a.final(T, 'অ', 'warning', 'ঠিক')
    assert confirmed_count([a, c], 'SA') == 1 and confirmed_count([a, c], 'SB') == 0
    b = mk(cid='B'); b.verify(T, 'অ', 'ঠিক'); b.send_notice(T, 'অ'); b.supplier_reply(T, 'ক'); b.decide(T, 'অ', 'warning', 'ক'); b.final(T, 'অ', 'none', 'আপিলে বাতিল')
    assert confirmed_count([b], 'SA') == 0

if __name__ == '__main__':
    ok = fail = 0
    for n, f in sorted(globals().items()):
        if n.startswith('test_'):
            try: f(); ok += 1; print('পাস  ', n)
            except Exception as ex: fail += 1; print('ফেল  ', n, repr(ex)[:200])
    print(f'\nমোট পাস {ok}, ফেল {fail}'); sys.exit(1 if fail else 0)
