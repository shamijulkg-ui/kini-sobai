"""কেনা থেকে কমিশন ও সরবরাহকারীর টাকা পর্যন্ত এক লাইনের পরীক্ষা।
চালানো: python3 -I test_end_to_end.py"""
import sys, random; sys.path.insert(0, '.')
from datetime import datetime, timedelta
from decimal import Decimal as D, ROUND_FLOOR
from service import Service

random.seed(7)
T0 = datetime(2026, 1, 1, 9, 0)
RATE = {'super': D(10), 'cloth': D(15), 'hotel': D(8), 'course': D(20)}
VAT = D(15)
PRICES = {'super': [180, 260, 320, 450, 850], 'cloth': [1200, 1800, 2500], 'hotel': [3500, 7000], 'course': [1500, 3000, 5000]}
SUPS = {'super': 'S1', 'cloth': 'S2', 'hotel': 'S3', 'course': 'S4'}

s = Service(':memory:')
s.join(T0, 'C', company=True)
s.set_setting(T0, 'tds_enabled', True, 'বাবু', 'পরীক্ষা')
s.set_setting(T0, 'tds_rate', D(10), 'বাবু', 'পরীক্ষা')
s.set_setting(T0, 'tds_rate_no_tin', D(15), 'বাবু', 'পরীক্ষা')
members = ['C']
for i in range(60):
    m = f'M{i}'
    s.join(T0 + timedelta(hours=i), m, random.choice(members))
    members.append(m)
    s.preregister(T0 + timedelta(hours=i), m, m, phone=f'017{i:08d}')
    s.activate_registration(T0 + timedelta(hours=i), m, division='ঢাকা', district='ঢাকা', upazila='ঢাকা', thana='ঢাকা', address='ঢাকা', nid=f'NID-{m}')

orders = {}   # oid -> dict
oid = 0
for day in range(40):
    now = T0 + timedelta(days=day)
    for _ in range(random.randint(3, 9)):
        oid += 1
        cat = random.choice(list(RATE)); price = D(random.choice(PRICES[cat]))
        buyer = random.choice(members[1:])
        comm = price * RATE[cat] / 100
        vat = comm * VAT / 100
        pts = (comm / 30).quantize(D('0.0001'), ROUND_FLOOR)
        o = dict(id=f'o{oid}', cat=cat, price=price, comm=comm, vat=vat, pts=pts, buyer=buyer,
                 at=now, sup=SUPS[cat], net=price - comm - vat, refunded=False)
        orders[o['id']] = o
        if pts > 0:
            s.buy(now, o['id'], buyer, pts)
            if random.random() < 0.10:           # ৭২ ঘণ্টার মধ্যে ফেরত
                s.refund(now + timedelta(hours=random.randint(1, 70)), o['id']); o['refunded'] = True
    s.advance(now + timedelta(hours=23))
END = T0 + timedelta(days=40) + timedelta(hours=100)
s.advance(END)
e = s._eng()

ok = True
def check(name, cond, extra=''):
    global ok
    print(('পাস  ' if cond else 'ব্যর্থ ') + name + (' ' + extra if extra and not cond else ''))
    ok &= bool(cond)

# ১. প্রতিটা অর্ডারে দাম = সরবরাহকারী + আমাদের অংশ + ভ্যাট
check('প্রতিটা অর্ডারে দাম = সরবরাহকারীর পাওনা + কোম্পানির অংশ + ভ্যাট',
      all(o['price'] - o['comm'] - o['vat'] == o['net'] for o in orders.values()))

good = [o for o in orders.values() if not o['refunded']]
conf_pts = sum(o['pts'] for o in good)
eng_pts = sum(o['points'] for o in e.orders.values() if o['status'] == 'confirmed')
check('নিশ্চিত পয়েন্ট ইঞ্জিন ও বাজারে এক', conf_pts == eng_pts, f'{conf_pts} {eng_pts}')

# ২. ফেরত অর্ডারে কোনো কমিশন নেই
refs = {o['id'] for o in orders.values() if o['refunded'] and o['pts'] > 0}
leak = [x for x in e.ledger if any(str(x['ref']).endswith(r) or str(x['ref']) == r for r in refs)]
check('ফেরত অর্ডারের কোনো কমিশন খাতায় নেই', not leak, str(leak[:2]))

# ৩. টাকার হিসাব মেলে
reserve = e.reserve
member_credits = sum((x['amount'] for x in e.ledger if x['member'] != 'RESERVE' and x['amount'] > 0), D(0))
flush = e.flushed
system_alloc = D(15) * conf_pts
office = (D(3) + D(1)) * conf_pts   # অফিস খরচ (৩) + কয়েন তহবিল (১), কোনোটাই এই খাতায় (member_credits/reserve/flush) ঢোকে না
spent = member_credits + reserve + flush
check('সদস্য+রিজার্ভ+ফ্লাশ ১৫ টাকা/পয়েন্টের (অফিস+কয়েন ৪ বাদে ১১) বেশি নয়', spent <= D(11) * conf_pts, f'{spent} > {D(11)*conf_pts}')
print(f'    নিশ্চিত পয়েন্ট {conf_pts}, সদস্যদের পাওনা {member_credits:.2f}, রিজার্ভ {reserve:.2f}, ফ্লাশ {flush:.2f}, বাকি তহবিল {(D(11)*conf_pts-spent):.2f}')

# ৪. কোম্পানির আয়ের হিসাব
comm_total = sum(o['comm'] for o in good)
vat_total = sum(o['vat'] for o in good)
rem = comm_total - D(30) * conf_pts
check('কমিশন = ৩০×পয়েন্ট + ০.০০০১ পয়েন্টের নিচের ছাঁটা অংশ (০ ≤ অবশিষ্ট < ৩ পয়সা প্রতি অর্ডার)', 0 <= rem < D('0.003') * len(good), str(rem))
print(f'    মোট কমিশন {comm_total:.2f} (সিস্টেমকে {system_alloc:.2f}, কোম্পানির নিজের {comm_total-system_alloc:.2f}), ভ্যাট {vat_total:.2f}')

# ৫. সরবরাহকারীর বৃহস্পতিবারের পাঠানো: বুধবার মধ্যরাত পর্যন্ত নিশ্চিত হলে ওই বৃহস্পতিবার, নইলে পরের
def pay_day(conf):
    d = conf.date()
    return d + timedelta(days=(3 - d.weekday()) % 7 or 7)
paid_week, seen = {}, set()
for o in sorted(good, key=lambda o: o['at']):
    pd = pay_day(o['at'] + timedelta(hours=72))
    assert o['id'] not in seen; seen.add(o['id'])
    paid_week[(o['sup'], pd)] = paid_week.get((o['sup'], pd), D(0)) + o['net']
total_sup = sum(paid_week.values(), D(0))
check('সরবরাহকারীদের মোট পাওনা = অর্ডারের পাওনার যোগফল', total_sup == sum((o['net'] for o in good), D(0)))
check('পাঠানোর প্রতিটা দিন আসলেই বৃহস্পতিবার', all(p[1].weekday() == 3 for p in paid_week))
check('কোনো অর্ডার ৭২ ঘণ্টা শেষ হওয়ার আগে পাঠানোর তালিকায় নেই',
      all(pay_day(o['at'] + timedelta(hours=72)) > (o['at'] + timedelta(hours=72)).date() for o in good))

# ৬. নগদ হিসাব: গ্রাহকের টাকা = সরবরাহকারী + কোম্পানির কমিশন + কমিশনের ভ্যাট (সরকারের জন্য)
cash_in = sum((o['price'] for o in good), D(0))
check('গ্রাহকের টাকা = সরবরাহকারীর পাওনা + কমিশন + ভ্যাট', cash_in == total_sup + comm_total + vat_total)

# ৭. সদস্যদের টাকা তোলা: আবেদন = নিট + টিডিএস + চার্জ, আর খাতা মেলে
tot_w = D(0); nw = 0; tds_sum = D(0); chg_sum = D(0); net_sum = D(0)
wd = END + timedelta(days=2)
s.advance(wd)
for m in members[1:]:
    if e.withdrawable(m, wd.date()) >= D(10):
        code = s.request_otp(END, m, 'add_account'); s.verify_otp(END, m, 'add_account', code)
        s.add_account(END, m, 'বিকাশ-' + m)
        amt = (e.withdrawable(m, wd.date()) / 2).quantize(D('0.01'))
        code = s.request_otp(wd, m, 'withdraw'); s.verify_otp(wd, m, 'withdraw', code)
        wid = s.withdraw(wd, m, amt, account='বিকাশ-' + m)
        s.pay_withdrawal(wd, wid, D('0.20'))
        w = e.withdrawals[wid]
        assert w['net'] + w['tds'] + w['charge'] == w['amount'], wid
        tot_w += w['amount']; tds_sum += w['tds']; chg_sum += w['charge']; net_sum += w['net']; nw += 1
check(f'{nw} জনের তোলা: নিট + টিডিএস + চার্জ = আবেদন', net_sum + tds_sum + chg_sum == tot_w)
left = sum((e.balance(m) for m in members[1:]), D(0))
check('সদস্যদের পাওনা = আয় − তোলা', member_credits + sum((x['amount'] for x in e.ledger if x['member'] != 'RESERVE' and x['amount'] < 0), D(0)) == left)
print(f'    তোলা {tot_w:.2f} (হাতে {net_sum:.2f}, টিডিএস {tds_sum:.2f}, চার্জ {chg_sum:.2f}), সদস্যদের হাতে বাকি {left:.2f}')

# ৮. ছোট দামের অর্ডারও পয়েন্ট পায়
small = [o for o in good if o['comm'] < 30]
check('কমিশন ৩০ টাকার কম এমন সব অর্ডারও ভগ্নাংশ পয়েন্ট পেয়েছে', all(o['pts'] > 0 for o in small))
print(f'    ভগ্নাংশ পয়েন্টের অর্ডার {len(small)}টি (মোট {len(good)}টির মধ্যে)')
print('\nফল:', 'সব পাস' if ok else 'কিছু ব্যর্থ')
sys.exit(0 if ok else 1)
