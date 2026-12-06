import sys, random, time
sys.path.insert(0,'.')
from engine import *
from datetime import datetime, timedelta
from decimal import Decimal as D
pts=int(sys.argv[1]); days=30
T0=datetime(2026,1,1,1,0)
e=Engine(Config()); e.join('C',company=True); e.join('M0','C')
N=(3**13-1)//2
for i in range(1,N): e.join(f'M{i}',f'M{(i-1)//3}')
ids=list(range(N)); random.Random(3).shuffle(ids)
per=N//days+1
worst={'M':D(10)**9,'L':D(10)**9,'R':D(10)**9}
kinds={'M':('matching','reward'),'L':('level_gift',),'R':('rank_gift',)}
rate={'M':D('3.3414'),'L':D('2.9909'),'R':D('0.8321')}
paid={k:D(0) for k in kinds}
idx={'M':0}
for d in range(days+4):
    now=T0+timedelta(days=d)
    for i in ids[d*per:(d+1)*per]: e.buy(f'o{i}',f'M{i}',pts,now)
    e.advance(now+timedelta(days=1)-timedelta(seconds=1)+timedelta(hours=0))
    # নিশ্চিত পয়েন্ট (দিন বন্ধ হয়েছে এমন)
    conf=sum(p for dd,p in e.day_points.items() if dd in e.closed)
    # খাতা থেকে এ পর্যন্ত দেওয়া
    for k in kinds: paid[k]=sum((x['amount'] for x in e.ledger if x['kind'] in kinds[k] and x['member']!='RESERVE'),D(0))
    for k in kinds: worst[k]=min(worst[k], conf*rate[k]-paid[k])
e.advance(T0+timedelta(days=days+10))
conf=sum(e.day_points.values())
for k in kinds: paid[k]=sum((x['amount'] for x in e.ledger if x['kind'] in kinds[k] and x['member']!='RESERVE'),D(0))
print('প্রতি-ক্রেতা পয়েন্ট',pts,'মোট পয়েন্ট',conf)
for k in kinds: print(k,'শেষে বাকি',round(conf*rate[k]-paid[k]),'সবচেয়ে কম বাকি (দিন শেষে)',round(worst[k]))
mx=max((sum(x['amount'] for x in e.ledger if x['member']==m and x['kind'] in ('matching','reward')) for m in ('M0','M1','M2','M3')))
print('M0..M3 ম্যাচিং+রিওয়ার্ড (ফ্লাশের আগে)',mx,'ফ্লাশ হলো',round(e.flushed))
