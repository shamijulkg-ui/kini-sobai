import sys, random, time
sys.path.insert(0,'.')
from engine import *
from datetime import datetime, timedelta
from decimal import Decimal as D
T0=datetime(2026,1,1,10)
cfg=Config()
e=Engine(cfg); e.join('C',company=True); e.join('M0','C')
N=(3**13-1)//2
for i in range(1,N): e.join(f'M{i}',f'M{(i-1)//3}')
ids=list(range(N)); random.Random(1).shuffle(ids)
t=time.time()
for i in ids: e.buy(f'o{i}',f'M{i}',1,T0)
e.advance(T0+timedelta(hours=100))
print('সময়',round(time.time()-t),'সেকেন্ড')
from collections import Counter
c=Counter(); 
for x in e.ledger: c[x['kind']]+=x['amount']
sales=N
print('বিক্রি',sales)
print('ম্যাচিং+রিওয়ার্ড প্রতি পয়েন্টে', round((c['matching']+c['reward'])/sales,4))
print('লেভেল উপহার', int(c['level_gift']), 'প্রতি পয়েন্টে', round(c['level_gift']/sales,4))
print('র‍্যাংক উপহার', int(c['rank_gift']), 'প্রতি পয়েন্টে', round(c['rank_gift']/sales,4))
print('M0 ম্যাচিং+রিওয়ার্ড', e.balance('M0',('matching','reward')))
print('সর্বোচ্চ ম্যাচিং+রিওয়ার্ড', max(sum(x['amount'] for x in e.ledger if False) or 0 for _ in [0]))
print('ফ্লাশ', e.flushed, 'রিজার্ভ', round(e.reserve))
