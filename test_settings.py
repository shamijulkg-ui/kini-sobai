import sys; sys.path.insert(0,'.')
from datetime import datetime
from decimal import Decimal as D
from settings import Settings, Setting, POINT_SHARE
from engine import Engine
N = datetime(2026,11,24,9,0)

def test_default_total_is_15():
    assert Settings().allocation_total() == POINT_SHARE

def test_over_allocation_blocked():
    s = Settings()
    try: s.set('office_fund', 3.5, 'বাবু', N); assert False
    except ValueError as e: assert 'বরাদ্দ' in str(e)
    s.set('office_fund', 2.00, 'বাবু', N)           # কমানো চলে
    assert s.allocation_total() == D('14.00')

def test_reason_required_for_legal():
    s = Settings()
    try: s.set('vat_rate', 5, 'বাবু', N); assert False
    except ValueError: pass
    s.set('vat_rate', 5, 'বাবু', N, 'হিসাবরক্ষক বলেছেন'); assert s.val['vat_rate'] == D(5)
    assert s.log[-1]['old'] == D(15) and s.log[-1]['by'] == 'বাবু'

def test_depth_frozen_after_launch_and_range():
    s = Settings()
    try: s.set('depth', 11, 'বাবু', N, 'x'); assert False
    except ValueError: pass
    s.set('depth', 5, 'বাবু', N, 'আইনজীবীর পরামর্শ')
    assert s.to_config().depth == 5 and s.to_config().matchings_for_top() == 121
    s.launch(N, 'বাবু')
    try: s.set('depth', 10, 'বাবু', N, 'x'); assert False
    except ValueError: pass

def test_type_checks_and_tin_order():
    s = Settings()
    try: s.set('own_points_drop', 'yes', 'বাবু', N); assert False
    except ValueError: pass
    try: s.set('tin_red_pct', 70, 'বাবু', N); assert False
    except ValueError: pass

def test_register_new_switch_later():
    s = Settings()
    s.register(Setting('new_x','নতুন সুইচ','bool',False,'সুইচ'), 'বাবু', N, 'পরে যোগ')
    s.set('new_x', True, 'বাবু', N); assert s.val['new_x'] is True

def test_categories_and_points():
    s = Settings(); s.set_category('মুদি', 3, 'বাবু', N)
    pts, comm = s.points_for(1000, 'মুদি')
    assert comm == D(30) and pts == D(1)

def test_min_commission_and_fraction():
    s = Settings(); s.set_category('মুদি', 3, 'বাবু', N)
    pts, comm = s.points_for(10, 'মুদি')        # ৩% = ০.৩ টাকা, ন্যূনতম ১ টাকা
    assert comm == D(1) and pts == D('0.0333')
    pts, comm = s.points_for(450, 'মুদি')       # ১৩.৫ টাকা
    assert comm == D('13.5') and pts == D('0.45')
    s.set('min_commission', 0, 'বাবু', N)
    assert s.points_for(10, 'মুদি')[1] == D('0.3')

def test_return_policy_two_types_and_hidden_switch():
    s = Settings(); s.set_category('মুদি', 10, 'বাবু', N); s.set_category('পোশাক', 15, 'বাবু', N)
    s.set_return_policy('মুদি', True, 'বাবু', N, 'খাবার')
    assert s.return_rule('মুদি') == 'none' and s.return_rule('পোশাক') == 'window'
    assert s.return_rule('মুদি', product_no_return=False) == 'window'   # পণ্যে আলাদা করলে সেটাই
    assert s.can_claim_return('window', 'mind') and not s.can_claim_return('window', 'hidden')
    assert not s.can_claim_return('none', 'mind') and not s.can_claim_return('none', 'defect')
    assert s.can_claim_return('none', 'hidden')
    s.set('return_hidden_defect_claim', False, 'বাবু', N, 'আইনজীবী বলেছেন')
    assert not s.can_claim_return('none', 'hidden')
    try: s.set_return_policy('নেই', True, 'বাবু', N); assert False
    except KeyError: pass

def test_engine_uses_switch():
    s = Settings(); s.set('own_points_drop', False, 'বাবু', N, 'পরীক্ষা')
    assert Engine(s.to_config()).cfg.own_points_drop is False
    assert s.pending_legal()

if __name__ == '__main__':
    ok=fail=0
    for n,f in sorted(globals().items()):
        if n.startswith('test_'):
            try: f(); ok+=1; print('পাস  ',n)
            except Exception as e: fail+=1; print('ফেল  ',n,repr(e)[:160])
    print(f'\nমোট পাস {ok}, ফেল {fail}')


def test_text_setting_for_social_links():
    s = Settings()
    assert s.val['social_facebook'] == ''
    s.set('social_facebook', 'https://facebook.com/kinisobai', 'বাবু', N)
    assert s.val['social_facebook'] == 'https://facebook.com/kinisobai'
