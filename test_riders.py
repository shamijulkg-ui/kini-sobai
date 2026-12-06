"""স্থানীয় ডেলিভারি রাইডার: নিজে আবেদন করে, দুইটা রেফারেন্স (যে দোকানের মাধ্যমে আসছে তার রেফারেল-টিম-মেম্বার +
একজন টপ ম্যাচার টিম-মেম্বার) ছাড়া আবেদন গ্রহণ হয় না, দুই রেফারেন্সেরই থানা রাইডারের নিজের থানার সাথে মিলতে হবে,
আর কোনো শর্তই এখানে শিথিল করা যাবে না (ঠিকানা/এনআইডি/হিসাব/জামিনদার/রেফারেন্স/চুক্তি — সবই বাধ্যতামূলক)।
"""
from datetime import datetime
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.set_category(T0, 'super', 10, 'বাবু')
    return s


def _active_member(s, mid, thana, parent='C'):
    """একজন সদস্য join+preregister+activate করে পূর্ণ সদস্য বানানো (থানা-সহ)।"""
    s.join(T0, mid, parent)
    s.preregister(T0, mid, mid, phone='017' + str(abs(hash(mid)) % 100000000).zfill(8))
    s.activate_registration(T0, mid, division='ঢাকা', district='ঢাকা', upazila=thana, thana=thana,
                             address='বিস্তারিত ঠিকানা', nid=f'NID-{mid}')


def _shop_with_referrer(s, sid, referrer_mid):
    """একটা দোকান রেজিস্টার+অনুমোদন করে তার রেফারেল-টিম-মেম্বার বসানো (রাইডারের রেফারেন্স ১)।"""
    s.register_supplier(T0, sid, 'দোকান', kind='individual', nid=f'SNID-{sid}', account=f'বিকাশ-{sid}',
                         division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='দোকান-থানা', area='বিস্তারিত')
    s.give_supplier_consent(T0, sid)
    s.approve_supplier(T0, sid, 'বাবু')
    s.set_supplier_referrer(T0, sid, referrer_mid)


def _make_top_matcher(s, mid):
    """বাস্তবে 'TM' স্ট্যাটাস বিপুল ম্যাচিং থেকে স্বয়ংক্রিয়ভাবে আসে (engine.py: a.tot >= topmatch_nodes())।
    এখানে টেস্টের সুবিধার জন্য সরাসরি বসানো হলো — শুধু apply_rider-এর নিজের যাচাই-যুক্তি পরীক্ষা করার জন্য।"""
    s._eng().m[mid].done.add('TM')


def _full_app(**overrides):
    kw = dict(rid='R1', name='রাইডার ১', phone='01911111111', nid='RNID1',
              division='ঢাকা', district='ঢাকা', upazila='মিরপুর', thana='মিরপুর',
              present_address='মিরপুর-১০', account='বিকাশ-রাইডার১',
              guarantor_name='জামিনদার ১', guarantor_nid='GNID1', guarantor_phone='01922222222',
              shop_ref='S1', top_matcher_ref='TM1', agreement_accepted=True)
    kw.update(overrides)
    return kw


def _setup_valid(s):
    """রাইডারের নিজের থানা 'মিরপুর' — দুই রেফারেন্সকেই একই থানায় বসানো হলো।"""
    _active_member(s, 'REF1', thana='মিরপুর')
    _shop_with_referrer(s, 'S1', 'REF1')
    _active_member(s, 'TM1', thana='মিরপুর')
    _make_top_matcher(s, 'TM1')


def test_apply_rider_success():
    s = base()
    _setup_valid(s)
    s.apply_rider(T0, **_full_app())
    r = s.riders()['R1']
    assert r.name == 'রাইডার ১'
    assert r.approved is False
    assert r.thana == 'মিরপুর'


def test_apply_rider_missing_field_rejected():
    s = base()
    _setup_valid(s)
    required = ('name', 'phone', 'nid', 'division', 'district', 'upazila', 'thana',
                'present_address', 'account', 'guarantor_name', 'guarantor_nid', 'guarantor_phone')
    for field in required:
        try:
            s.apply_rider(T0, **_full_app(**{field: ''}))
            assert False, f'{field} ফাঁকা থাকা অবস্থায়ও আবেদন গ্রহণ হয়ে গেছে'
        except ValueError:
            pass


def test_apply_rider_without_agreement_rejected():
    s = base()
    _setup_valid(s)
    try:
        s.apply_rider(T0, **_full_app(agreement_accepted=False))
        assert False
    except ValueError:
        pass


def test_apply_rider_unknown_shop_rejected():
    s = base()
    _setup_valid(s)
    try:
        s.apply_rider(T0, **_full_app(shop_ref='NOPE'))
        assert False
    except ValueError:
        pass


def test_shop_without_referrer_rejected():
    s = base()
    _active_member(s, 'TM1', thana='মিরপুর')
    _make_top_matcher(s, 'TM1')
    # S1 দোকান আছে কিন্তু কোনো রেফারেল-টিম-মেম্বার বসানো হয়নি
    s.register_supplier(T0, 'S1', 'দোকান', kind='individual', nid='SNID-S1', account='বিকাশ-S1',
                         division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='দোকান-থানা', area='বিস্তারিত')
    s.give_supplier_consent(T0, 'S1'); s.approve_supplier(T0, 'S1', 'বাবু')
    try:
        s.apply_rider(T0, **_full_app())
        assert False
    except ValueError:
        pass


def test_non_top_matcher_rejected():
    s = base()
    _active_member(s, 'REF1', thana='মিরপুর')
    _shop_with_referrer(s, 'S1', 'REF1')
    _active_member(s, 'TM1', thana='মিরপুর')   # 'TM' স্ট্যাটাস বসানো হয়নি
    try:
        s.apply_rider(T0, **_full_app())
        assert False
    except ValueError:
        pass


def test_thana_mismatch_referrer_rejected():
    s = base()
    _active_member(s, 'REF1', thana='গুলশান')   # রাইডারের থানা 'মিরপুর'-এর সাথে মিলছে না
    _shop_with_referrer(s, 'S1', 'REF1')
    _active_member(s, 'TM1', thana='মিরপুর')
    _make_top_matcher(s, 'TM1')
    try:
        s.apply_rider(T0, **_full_app())
        assert False
    except ValueError:
        pass


def test_thana_mismatch_top_matcher_rejected():
    s = base()
    _active_member(s, 'REF1', thana='মিরপুর')
    _shop_with_referrer(s, 'S1', 'REF1')
    _active_member(s, 'TM1', thana='গুলশান')   # থানা মিলছে না
    _make_top_matcher(s, 'TM1')
    try:
        s.apply_rider(T0, **_full_app())
        assert False
    except ValueError:
        pass


def test_duplicate_rider_id_rejected():
    s = base()
    _setup_valid(s)
    s.apply_rider(T0, **_full_app())
    try:
        s.apply_rider(T0, **_full_app())
        assert False
    except ValueError:
        pass


def test_approve_rider():
    s = base()
    _setup_valid(s)
    s.apply_rider(T0, **_full_app())
    s.approve_rider(T0, 'R1', 'বাবু', 'সব ঠিক আছে')
    r = s.riders()['R1']
    assert r.approved is True
    assert 'বাবু' in r.note


def test_approve_rider_sends_notification():
    s = base()
    _setup_valid(s)
    s.apply_rider(T0, **_full_app())
    s.approve_rider(T0, 'R1', 'বাবু')
    rows = s.rider_notifications('R1')
    assert len(rows) == 1
    assert rows[0]['kind'] == 'rider_approved'


def test_approve_unknown_rider_rejected():
    s = base()
    try:
        s.approve_rider(T0, 'NOPE', 'বাবু')
        assert False
    except ValueError:
        pass


def test_apply_rider_persists_as_event():
    """apply_rider/approve_rider সরাসরি do()-এর মাধ্যমে যায়, ইভেন্ট-লগে জমা থাকে।"""
    s = base()
    _setup_valid(s)
    s.apply_rider(T0, **_full_app())
    s.approve_rider(T0, 'R1', 'বাবু')
    kinds = [row[0] for row in s.db.execute("select kind from events order by id").fetchall()]
    assert 'apply_rider' in kinds
    assert 'approve_rider' in kinds
