import sys; sys.path.insert(0,'.')
from datetime import datetime, timedelta
from decimal import Decimal as D
from settings import Settings
from bookings import Booking, Listing
N = datetime(2026,11,24,9,0)
def mk():
    s = Settings()
    for c,p in (('হোটেল',8),('কোর্স',20),('জমি',0),('মুদি',10)): s.set_category(c,p,'বাবু',N)
    s.set_kind('হোটেল','timed','বাবু',N); s.set_kind('কোর্স','timed','বাবু',N); s.set_kind('জমি','listing','বাবু',N)
    s.set_cancel('হোটেল',[(168,100),(72,50)],'বাবু',N); s.set_cancel('কোর্স',[(72,100)],'বাবু',N)
    return s
def test_hotel_steps():
    s=mk(); start=N+timedelta(days=10)
    for d,exp in ((9,'1000.00'),(7,'1000.00'),(5,'500.00'),(3,'500.00'),(2,'0.00')):
        b=Booking(s,'হোটেল',1000,start,start+timedelta(days=1)); assert b.cancel(start-timedelta(days=d))==D(exp),(d,exp)
def test_course_and_after_start():
    s=mk(); st=N+timedelta(days=5); b=Booking(s,'কোর্স',5000,st,st+timedelta(days=30))
    assert b.cancel(st-timedelta(days=4))==D(5000)
    b=Booking(s,'কোর্স',5000,st,st+timedelta(days=30)); assert b.cancel(st-timedelta(days=2))==D(0)
    b=Booking(s,'কোর্স',5000,st,st+timedelta(days=30))
    try: b.cancel(st+timedelta(hours=1)); assert False
    except ValueError: pass
def test_points_after_service_end():
    s=mk(); st=N+timedelta(days=2); b=Booking(s,'হোটেল',1000,st,st+timedelta(days=1))
    assert b.points_state(st+timedelta(days=1,hours=71))=='pending' and b.points_state(st+timedelta(days=1,hours=72))=='confirmed'
    s.set('service_confirm_hours',24,'বাবু',N); assert b.points_state(st+timedelta(days=1,hours=24))=='confirmed'
def test_policy_must_be_sane():
    s=mk()
    try: s.set_cancel('হোটেল',[(168,50),(72,100)],'বাবু',N); assert False
    except ValueError: pass
    try: s.set_cancel('মুদি',[(24,100)],'বাবু',N); assert False
    except ValueError: pass
def test_change_logged_and_new_policy_applies():
    s=mk(); s.set_cancel('হোটেল',[(240,100),(48,25)],'বাবু',N,'সরবরাহকারীর সাথে কথা'); st=N+timedelta(days=10)
    assert Booking(s,'হোটেল',1000,st,st+timedelta(days=1)).cancel(st-timedelta(days=4))==D('250.00')
    assert s.log[-1]['key']=='cancel:হোটেল'
def test_listing_needs_admin_open_and_has_no_points():
    s=mk()
    try: Listing(s,'জমি',N); assert False
    except ValueError: pass
    try: s.set_enabled('জমি',True,'বাবু',N); assert False
    except ValueError: pass
    s.set_enabled('জমি',True,'বাবু',N,'দলিল ও খতিয়ান যাচাইয়ের নিয়ম ঠিক হয়েছে'); s.set_listing_fee('জমি',500,'বাবু',N)
    l=Listing(s,'জমি',N); assert l.fee==D(500) and l.points==0 and l.active(N+timedelta(days=29)) and not l.active(N+timedelta(days=30))
    assert l.renew(N+timedelta(days=29))
def test_service_replay():
    import tempfile,os
    from service import Service
    p=tempfile.mktemp(); sv=Service(p); sv.set_category(N,'হোটেল',8,'বাবু'); sv.set_kind(N,'হোটেল','timed','বাবু'); sv.set_cancel(N,'হোটেল',[(168,100),(72,50)],'বাবু')
    sv2=Service(p); assert sv2.settings.refund_pct('হোটেল',100)==D(50) and sv2.settings.kinds['হোটেল']=='timed'
if __name__=='__main__':
    n=f=0
    for k,v in list(globals().items()):
        if k.startswith('test_'):
            try: v(); n+=1
            except Exception as e: f+=1; print('ফেল',k,repr(e))
    print(f'মোট পাস {n}, ফেল {f}')
