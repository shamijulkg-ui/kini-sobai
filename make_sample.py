import sys, json, random; sys.path.insert(0,'.')
from datetime import datetime, timedelta
from service import Service
s = Service(':memory:')
T = datetime(2026,11,5,10,0)
s.join(T,'C',company=True)
s.join(T,'S','C')
ids=[]
frontier=['S']
n=0
for lvl in range(4):
    nxt=[]
    for p in frontier:
        for k in range(3):
            n+=1; mid=f'N{n}'; s.join(T,mid,p); nxt.append(mid); ids.append(mid)
    frontier=nxt
rnd=random.Random(7)
s.buy(T+timedelta(days=1),'oS1','S',2)
for i,m in enumerate(ids):
    if rnd.random()<0.8:
        s.buy(T+timedelta(days=rnd.randint(0,13),hours=rnd.randint(0,10)),f'o{m}',m,1)
s.buy(datetime(2026,11,19,11,0),'oS2','S',1)
s.buy(datetime(2026,11,22,18,0),'oS3','S',1)
from decimal import Decimal as D
s.buy(datetime(2026,11,19,9,0),'oS4','S',D('0.45'))
now=datetime(2026,11,23,23,50)
s.advance(now)
s.add_account(datetime(2026,11,5,12,0),'S','বিকাশ ০১৭••••৫৬৭৮')
s.add_account(datetime(2026,11,23,21,0),'S','ডাচ-বাংলা ব্যাংক ••••৪২১')
w1=s.withdraw(datetime(2026,11,22,20,0),'S',10,'বিকাশ ০১৭••••৫৬৭৮'); s.pay_withdrawal(datetime(2026,11,22,23,0),w1,'0.20')
w2=s.withdraw(datetime(2026,11,23,20,0),'S',5,'বিকাশ ০১৭••••৫৬৭৮')
v=s.member_view('S',now); v['id']='নমুনা সদস্য'
json.dump(v,open('sample_view.json','w'),ensure_ascii=False,indent=1)
print(json.dumps({k:v[k] for k in ('status','confirmed','pending_points','today','days_left','withdrawable','target')},ensure_ascii=False))
print([ (l['level'],l['pct']) for l in v['levels'][:5]], v['rank'])
