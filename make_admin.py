import sys, json, random; sys.path.insert(0,'.')
from datetime import datetime, timedelta
from decimal import Decimal as D
from service import Service
from settings import Settings, POINT_SHARE
s = Service(':memory:')
T = datetime(2026,11,5,10,0)
s.join(T,'C',company=True)
rnd = random.Random(11)
ids = []
frontier = ['C']
n = 0
for lvl in range(5):
    nxt = []
    for p in frontier:
        for k in range(3):
            n += 1; mid = f'M{n}'; s.join(T,mid,p); nxt.append(mid); ids.append(mid)
    frontier = nxt
for m in ids:
    if rnd.random() < 0.85:
        s.buy(T+timedelta(days=rnd.randint(0,14),hours=rnd.randint(0,10)), f'o{m}', m, rnd.choice([1,1,1,2,3]))
now = datetime(2026,11,24,0,40)
s.buy(datetime(2026,11,23,15,0),'late1','M5',1); s.buy(datetime(2026,11,22,9,0),'late2','M7',2)
s.advance(now)
e = s._eng()
# টাকা তোলার নমুনা আবেদন
req = []
for m in ['M1','M2','M4','M5','M9','M13']:
    if e.balance(m) > 1:
        s.add_account(datetime(2026,11,10,9,0), m, f'বিকাশ ০১৭••••{rnd.randint(1000,9999)}')
for m in ['M1','M2','M4','M5','M9','M13']:
    if m in e.accounts and e.withdrawable(m, now.date()) > 1:
        acc = list(e.accounts[m])[0]
        w = s.withdraw(now - timedelta(hours=3), m, round(float(e.withdrawable(m, now.date()))*0.6, 2), acc)
        req.append(dict(id=w, member='সদস্য '+m[1:], account=acc, amount=str(e.withdrawals[w]['amount']), tds='0'))
req += [dict(id='W2',member='সদস্য 27',account='বিকাশ ০১৮••••২২০৯',amount='120',tds='0'),dict(id='W3',member='সদস্য 58',account='ডাচ-বাংলা ব্যাংক ••••৭৭১',amount='450',tds='0'),dict(id='W4',member='সদস্য 141',account='নগদ ০১৯••••৫০৫৫',amount='35.50',tds='0')]
kinds = {}
for x in e.ledger:
    if x['member']!='RESERVE': kinds[x['kind']] = kinds.get(x['kind'],D(0)) + x['amount']
st = Settings()
defs = []
for k, d in st.defs.items():
    v = st.val[k]
    defs.append(dict(key=k,label=d.label,kind=d.kind,val=None if v is None else (v if isinstance(v,(bool,int)) else str(v)),
                     group=d.group,lo=None if d.lo is None else str(d.lo),hi=None if d.hi is None else str(d.hi),
                     legal=d.legal,frozen=d.frozen_after_launch,note=d.note))
from datetime import datetime as _dt
_n=_dt(2026,11,24)
cats=[]
for name,pct,nr,kind in [('মুদি ও খাবার',10,True,'product'),('প্রসাধনী ও সাবান',12,True,'product'),('পোশাক',15,False,'product'),('ঘরের জিনিস',12,False,'product'),('হোটেল',8,False,'service'),('কোর্স',20,False,'service')]:
    st.set_category(name,pct,'বাবু',_n)
    if kind=='product': st.set_return_policy(name,nr,'বাবু',_n,'শুরুর তালিকা')
    d=dict(name=name,pct=str(pct),nr=nr,kind=kind)
    if kind=='service':
        st.set_kind(name,'timed','বাবু',_n)
        steps=[(168,100),(72,50)] if name=='হোটেল' else [(72,100)]
        st.set_cancel(name,steps,'বাবু',_n,'শুরুর আন্দাজ, সরবরাহকারীর সাথে কথা বলে বদলাবে')
        d['steps']=[[h,str(p)] for h,p in st.cancel[name]]
    cats.append(d)
for name,fee in (('জমি, ফ্ল্যাট কেনাবেচা',1000),('বাসা ভাড়া',300)):
    st.set_category(name,0,'বাবু',_n); st.set_kind(name,'listing','বাবু',_n); st.set_listing_fee(name,fee,'বাবু',_n,'শুরুর আন্দাজ')
    cats.append(dict(name=name,pct='0',nr=False,kind='listing',fee=str(fee),open=st.is_open(name),days=st.val['listing_days']))
from returns import ReturnCase, customer_flags, supplier_flags
_cs=[]
def _mk(cid,cust,sup,days,rej=False):
    c=ReturnCase(cid,1,'পণ্য',cust,sup,'defect',['x'],_n-timedelta(days=days),st)
    c.accept_request(_n,'অ'); c.courier_picked(_n,['c']); c.arrive(_n)
    if rej: c.supplier_reject(_n,['p'],'নষ্ট')
    else: c.supplier_ok(_n)
    _cs.append(c)
for i in range(4): _mk(f'a{i}','সদস্য ৭২','রূপসী বস্ত্রালয়',i*4)
for i in range(6): _mk(f'b{i}',f'সদস্য {i+10}','আরিফ ফ্যাশন',i,rej=i<3)
for i in range(6): _mk(f'c{i}',f'সদস্য {i+30}','সিলেট টি হাউস',i)
rflags=dict(customers=customer_flags(_cs,_n,st),suppliers=supplier_flags(_cs,st))
from violations import TYPES as _VT
vtypes=[dict(k=k,n=v[0],severe=v[1]) for k,v in _VT.items()]
act = sum(1 for m in e.m.values() if m.active and not m.is_company)
data = dict(
  members=len(e.m)-1, active=act, inactive=len(e.m)-1-act,
  pending_pts=str(sum((o['points'] for o in e.orders.values() if o['status']=='pending'),D(0))),
  confirmed_pts=str(sum(e.day_points.values())),
  reserve=str(round(e.reserve,2)), flushed=str(round(e.flushed,2)),
  paid={k:str(round(v,2)) for k,v in kinds.items()},
  cats=cats, rflags=rflags, vtypes=vtypes, vdays=st.val['violation_reply_days'], defs=defs, cap=str(POINT_SHARE), requests=req)
json.dump(data, open('admin_data.json','w',encoding='utf8'), ensure_ascii=False, indent=1)
print(data['members'],data['active'],data['confirmed_pts'],len(req), data['reserve'])
