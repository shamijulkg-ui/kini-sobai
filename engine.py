"""কিনি সবাই: হিসাবের ইঞ্জিন (সংস্করণ ০.১)।
শুধু পাইথনের নিজস্ব লাইব্রেরি। ডাটাবেস ছাড়া মেমরিতে চলে; পরে ডাটাবেস বসানো হবে।
সব টাকার হিসাব Decimal-এ, প্রতিটি লেনদেন 'খাতা' (ledger)-য় লেখা হয়, কিছু মোছা হয় না।
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, date
from decimal import Decimal as D, ROUND_DOWN
from collections import deque

CENT = D('0.01')
CAPPED = ('matching', 'reward')          # দৈনিক ৩০,০০০ সীমার ভেতরের খাত


@dataclass
class Config:
    depth: int = 10                      # লেভেল গভীরতা (আইনি সুইচ: ১০ থেকে কমানো যায়)
    daily_cap: D = D(30000)
    hold_hours: int = 72
    gift_levels: dict = field(default_factory=lambda: {3: D(30), 7: D(3000), 10: D(30000)})
    rank_first_gift: D = D(50000)        # র‍্যাংক ১; পরের প্রতিটিতে দ্বিগুণ
    max_rank: int = 10
    referral_per_point: D = D('1.00')
    refer_matching: D = D('0.30')
    straight_total: D = D('0.30')        # ওপরের depth জনে সমান ভাগ
    gpsm_rate: D = D('2.2356')
    gpsm_window_days: int = 7
    own_points_drop: bool = True         # নিজের বাড়তি পয়েন্ট নিজের দুর্বল পায়ে
    company_gets_gpsm: bool = True       # কোম্পানির আইডির ভাগ রিজার্ভে যায়
    week_days: int = 7                   # সাপ্তাহিক ১ পয়েন্ট
    yellow_days: int = 2                 # মেয়াদ শেষের ২ দিন আগে হলুদ
    block_after_days: int = 90           # লক শুরুর ৩ মাস পর ব্লক
    lock_expiry_to_company: bool = False # মেয়াদ শেষে টাকা কোম্পানির (আইনজীবীর অনুমতি না আসা পর্যন্ত বন্ধ)
    new_account_wait_hours: int = 24     # নতুন ব্যাংক/বিকাশ নম্বরে তোলা বন্ধ
    tds_enabled: bool = False            # উৎসে কর (হিসাবরক্ষক নিশ্চিত না করা পর্যন্ত বন্ধ)
    tds_rate: D = D(0)                   # টিআইএন থাকলে হার (%)
    tds_rate_no_tin: D = D(0)            # টিআইএন না থাকলে হার (%)
    tin_limit: D = None                  # এই আয়ের সীমা পার হলে টিআইএন লাগবে (None = বন্ধ)
    tin_yellow_pct: int = 80             # সীমার এই % ছুঁলে হলুদ সতর্কতা
    tin_red_pct: int = 95                # সীমার এই % ছুঁলে লাল সতর্কতা, টিআইএন ছাড়া তোলা বন্ধ
    mlm_active: bool = True              # জরুরি সুইচ: বন্ধ হলে MLM হিসাব (ম্যাচিং/রেফার/স্ট্রেইট/জিপিএসএম/র‍্যাংক) থেমে যায়,
                                          # কিন্তু পণ্য অর্ডার, সাপ্লায়ার পেমেন্ট, সাধারণ ই-কমার্স আগের মতোই চলে
    cash_withdraw_office_enabled: bool = False   # ২৯ নভেম্বর: অফিস থেকে ক্যাশে উইথড্র চালু/বন্ধ
    cash_withdraw_shop_enabled: bool = False     # ২৯ নভেম্বর: পার্টনার দোকান থেকে ক্যাশে উইথড্র চালু/বন্ধ

    def catchup_cap(self):
        """লাল অবস্থায় ক্যাচ-আপ পয়েন্টের সর্বোচ্চ সীমা — ব্লক হওয়ার আগে (৩ মাস/সপ্তাহে ১ পয়েন্ট হিসেবে)
        সর্বোচ্চ যত পয়েন্ট জমতে পারে, সেটাই; ব্লকড আইডি পুনরায় চালু (reactivate) করতেও এই একই পয়েন্ট লাগে।"""
        return -(-self.block_after_days // self.week_days)   # ceil(৯০/৭) = ১৩

    def topmatch_nodes(self):            # টপ-ম্যাচার হতে লাগে: লেভেল ০..depth সব সক্রিয়
        return (3 ** (self.depth + 1) - 1) // 2

    def matchings_for_top(self):         # ২৯,৫২৪ (depth=10)
        return (3 ** self.depth - 1) // 2

    def reward(self):                    # ৪৭৬ = ৩০,০০০ − ২৯,৫২৪
        return max(D(0), self.daily_cap - self.matchings_for_top())


class Member:
    __slots__ = ('id', 'parent', 'referrer', 'slot', 'children', 'is_company', 'active',
                 'legs', 'matched', 'lvl', 'tot', 'tmc', 'done', 'active_days', 'pts_log', 'active_until', 'blocked',
                 'cum', 'rel', 'joined', 'reg', 'last_status', 'training_passed')

    def __init__(self, mid, parent, referrer, slot, is_company=False, joined=None):
        self.id, self.parent, self.referrer, self.slot = mid, parent, referrer, slot
        self.children = []
        self.is_company = is_company
        self.active = False
        self.joined = joined          # যোগ দেওয়ার দিন (কখনো না কিনলে এখান থেকেই ৯০ দিনের হিসাব)
        self.legs = [0, 0, 0]
        self.matched = 0
        self.lvl = {}
        self.tot = 0
        self.tmc = {}
        self.done = set()
        self.active_days = set()
        self.pts_log = []                 # (দিন, পয়েন্ট)
        self.active_until = None          # এই দিন পর্যন্ত সবুজ
        self.blocked = False
        self.cum = D(0)                   # এ পর্যন্ত নিশ্চিত মোট পয়েন্ট (ভগ্নাংশসহ)
        self.rel = 0                      # এর মধ্যে পূর্ণ যে পয়েন্ট গাছে ঢুকে গেছে
        self.reg = None                   # রেজিস্ট্রেশনের তথ্য: {name, phone, email, address, education, stage}
        self.last_status = None           # নোটিফিকেশনের জন্য: শেষবার কোন অবস্থায় ছিল (yellow/red/blocked/green)
        self.training_passed = False      # ৬ ডিসেম্বর: কুইজ-ভিত্তিক ট্রেনিং পাস করেছে কিনা (ওয়েবঅ্যাপের দরজা মাত্র,
                                           # ম্যাচিং/পয়েন্ট/জিপিএসএম হিসাবে কোনো প্রভাব নেই)


class Engine:
    def __init__(self, cfg=None):
        self.cfg = cfg or Config()
        self.m = {}                       # id -> Member
        self.orders = {}                  # id -> dict
        self.ledger = []                  # খাতা, শুধু যোগ হয়
        self.reserve = D(0)               # রিজার্ভ ফান্ড (কোম্পানির আইডির ভাগ ইত্যাদি)
        self.flushed = D(0)               # সীমার বাড়তি, ফ্লাশ হওয়া
        self.gpsm_carry = D(0)
        self.day_points = {}              # দিন -> নিশ্চিত পয়েন্ট
        self.closed = set()
        self._fillq = {}
        self.company = None
        self.accounts = {}                # সদস্য -> {হিসাব: ব্যবহারযোগ্য হওয়ার সময়}
        self.withdrawals = {}             # আবেদন নম্বর -> বিবরণ
        self.tin = {}                     # সদস্য -> টিআইএন
        self.tds_payable = []             # পাঠানো হয়ে গেলে কাটা টিডিএসের খাতা
        self.notifications = []           # সদস্যের নোটিফিকেশন বার
        self._notif_seq = 0                # আইডি গোনার কাউন্টার — মুছে ফেললেও পুরনো আইডির সাথে না মেলার জন্য
                                            # (শুধু len(self.notifications) ব্যবহার করলে ডিলিটের পর আইডি রিপিট হতে পারত)
        self.person_of = {}               # AID (mid) -> DIN (যে ব্যক্তির অধীনে)
        self.persons = {}                 # DIN -> [AID, AID, ...] (একজনের একাধিক আইডি)
        self.nid_of = {}                  # DIN -> NID (এনআইডি নম্বর, থাকলে)
        self.saved_addresses = {}         # mid -> [{'id','label','phone','full','thana','district','lat','lng'}, ...]
        self._addr_seq = 0                # ঠিকানার আইডি গোনার কাউন্টার (৩ ডিসেম্বর)

    # ---------- সদস্য ও বসানো ----------
    def join(self, mid, referrer=None, company=False, now=None, din=None, nid=None):
        """din দিলে এই নতুন AID (mid) সেই DIN-এর (ব্যক্তির) অধীনে যোগ হবে;
        না দিলে এই mid নিজেই নিজের একমাত্র AID/DIN হিসেবে গণ্য হবে (আগের মতোই আচরণ)।"""
        if mid in self.m:
            raise ValueError('আইডি আগেই আছে')
        joined = now.date() if now is not None else None
        if company:
            if self.company is not None:
                raise ValueError('কোম্পানির আইডি একটাই')
            self.m[mid] = Member(mid, None, None, None, True, joined=joined)
            self.company = mid
            self._link_person(mid, din, nid)
            return mid
        if self.company is None:
            raise ValueError('আগে কোম্পানির আইডি খুলুন')
        ref = referrer if referrer in self.m else self.company
        parent, slot = self._place(ref)
        mem = Member(mid, parent, ref, slot, joined=joined)
        self.m[mid] = mem
        self.m[parent].children.append(mid)
        self._link_person(mid, din, nid)
        return mid

    def _link_person(self, mid, din, nid=None):
        if din is None:
            din = mid                     # ডিফল্ট: এই আইডি-ই নিজের একমাত্র AID
        # একই DIN-এ আগে থেকে একটা এনআইডি বসানো থাকলে, নতুন আইডি জোড়ার সময় এনআইডি মিলতে হবে
        # (যাতে ভুলে বা ইচ্ছা করে অন্য কারো DIN-এর নিচে কেউ আইডি বসিয়ে না দিতে পারে)
        if din in self.nid_of and nid is not None and nid != self.nid_of[din]:
            raise ValueError('এই DIN-এর এনআইডির সাথে মিলছে না, নতুন AID জোড়া যাবে না')
        self.person_of[mid] = din
        self.persons.setdefault(din, [])
        if mid not in self.persons[din]:
            self.persons[din].append(mid)
        if nid is not None:
            self.nid_of[din] = nid

    def din_of(self, mid):
        return self.person_of.get(mid, mid)

    def aids_of(self, din):
        """এই DIN (ব্যক্তি)-এর অধীনে থাকা সব AID (আইডি) এর তালিকা।"""
        return list(self.persons.get(din, []))

    def person_view(self, din, today):
        """এক ব্যক্তির (DIN) সব AID মিলিয়ে একনজরে অবস্থা — প্রতিটা AID-এর হিসাব আলাদাই থাকে,
        শুধু অ্যাডমিন/কর্তৃপক্ষের দেখার জন্য এক জায়গায় যোগ করে দেখানো।"""
        aids = self.aids_of(din)
        rows = [dict(aid=a, status=self.status(a, today), balance=str(self.balance(a)),
                     withdrawable=str(self.withdrawable(a, today))) for a in aids]
        return dict(din=din, nid=self.nid_of.get(din), aid_count=len(aids), aids=rows,
                    total_withdrawable=str(sum((D(r['withdrawable']) for r in rows), D(0))))

    # ---------- রেজিস্ট্রেশন: ধাপ ১ প্রি-রেজিস্ট্রেশন, ধাপ ২ অ্যাক্টিভেশন (কেওয়াইসি) ----------
    def preregister(self, mid, name, phone=None, email=None):
        """যোগ দেওয়ার (join) পরপরই: নাম আর ফোন/ইমেইলের অন্তত একটা লাগবে।
        এটা শুধু তথ্য জমা রাখে, গাছে সক্রিয় হওয়া (প্রথম কেনাকাটা) থেকে আলাদা জিনিস।"""
        if mid not in self.m:
            raise ValueError('আগে join() করতে হবে')
        if not phone and not email:
            raise ValueError('ফোন বা ইমেইল অন্তত একটা দিতে হবে')
        self.m[mid].reg = dict(name=name, phone=phone, email=email, address=None, education=None, stage='pre')

    def set_email(self, mid, email):
        """১২ ডিসেম্বর: সদস্য নিজে পরে ইমেইল যোগ/বদলাতে পারে — প্রি-রেজিস্ট্রেশনে email না দিয়ে থাকলেও।"""
        m = self.m[mid]
        if m.reg is None:
            raise ValueError('আগে রেজিস্ট্রেশন করতে হবে')
        m.reg['email'] = email or None

    def activate_registration(self, mid, division, district, upazila, thana, address, education=None, nid=None):
        """প্রথম পয়েন্ট কেনার সময় বা তার পরে: সম্পূর্ণ ঠিকানা (বিভাগ/জেলা/উপজেলা/থানা/মহল্লা-বিস্তারিত)
        ও এনআইডি DIN-এর সাথে মিলিয়ে বসে। সম্পূর্ণ ঠিকানা বাধ্যতামূলক (২০২৬-১১-২৮ থেকে, ভোটার আইডির
        ফরম্যাট অনুযায়ী) — রাইডার-রেফারেন্সের মতো ভবিষ্যতের থানা-মিলানোর কাজেও লাগবে।
        এটা কেওয়াইসি সম্পূর্ণ হওয়ার ধাপ — গাছে ম্যাচিং/লেভেল সক্রিয় হওয়া (কেনাকাটায় স্বয়ংক্রিয়) থেকে আলাদা।"""
        m = self.m[mid]
        if m.reg is None:
            raise ValueError('আগে প্রি-রেজিস্ট্রেশন করা হয়নি')
        if not division:
            raise ValueError('বিভাগ দিতে হবে')
        if not district:
            raise ValueError('জেলা দিতে হবে')
        if not upazila:
            raise ValueError('উপজেলা/এলাকা দিতে হবে')
        if not thana:
            raise ValueError('থানা দিতে হবে')
        if not address:
            raise ValueError('মহল্লা/বিস্তারিত ঠিকানা দিতে হবে')
        din = self.din_of(mid)
        if nid is not None or din not in self.nid_of:
            if nid is None:
                raise ValueError('এনআইডি দিতে হবে')
            self._link_person(mid, din, nid)   # এনআইডি মিলিয়ে বসায়, না মিললে ValueError
        m.reg['division'] = division
        m.reg['district'] = district
        m.reg['upazila'] = upazila
        m.reg['thana'] = thana
        m.reg['address'] = address
        m.reg['education'] = education
        m.reg['stage'] = 'active'

    def registration_status(self, mid):
        m = self.m[mid]
        if m.reg is None:
            return 'none'
        return m.reg['stage']

    def pass_training(self, mid):
        """৬ ডিসেম্বর: কুইজ-ভিত্তিক ট্রেনিং পাস করলে এই ফ্ল্যাগ সেট হয়, ওয়েবঅ্যাপ এর ভিত্তিতে পূর্ণ
        ড্যাশবোর্ড/টাকা-তোলা খুলে দেয়। হিসাব-ইঞ্জিনের বাকি কিছুর (ম্যাচিং, পয়েন্ট, জিপিএসএম) উপর কোনো প্রভাব নেই।"""
        if mid not in self.m:
            raise ValueError('আইডি পাওয়া যায়নি')
        self.m[mid].training_passed = True

    def _place(self, ref):
        q = self._fillq.setdefault(ref, deque([ref]))
        while q:
            n = self.m[q[0]]
            if len(n.children) < 3:
                used = {self.m[c].slot for c in n.children}
                return n.id, min({0, 1, 2} - used)
            q.popleft()
            q.extend(n.children)
        raise RuntimeError('জায়গা নেই')

    def ancestors(self, mid, limit):
        out, u = [], self.m[mid].parent
        while u is not None and len(out) < limit:
            out.append(u)
            u = self.m[u].parent
        return out

    # ---------- অর্ডার ----------
    def buy(self, oid, mid, points, at, extra_credits=None):
        """extra_credits (ঐচ্ছিক): [(mid, kind, amount), ...] — মার্কেট লেয়ার (যেমন সাপ্লায়ার রেফারেল
        কমিশন) থেকে আসা বাড়তি কমিশন, অর্ডার বসানোর সময়ই হিসাব করা, কিন্তু বাকি সব কমিশনের মতোই
        ৭২ ঘণ্টা পর (_confirm-এ) পেমেন্ট হয়।"""
        if mid not in self.m or points <= 0:
            raise ValueError('ভুল অর্ডার')
        self.orders[oid] = dict(id=oid, member=mid, points=D(points), at=at,
                                confirm_at=at + timedelta(hours=self.cfg.hold_hours),
                                status='pending', held=False, extra_credits=list(extra_credits or []))
        return self.orders[oid]

    def refund(self, oid, now):
        o = self.orders[oid]
        if o['status'] != 'pending' or (now >= o['confirm_at'] and not o.get('held')):
            raise ValueError('৭২ ঘণ্টার পরে বা নিষ্পত্তি হয়ে গেছে, ফেরত নয়')
        o['status'] = 'cancelled'

    def hold_order(self, oid):
        """ফেরতের আবেদন জমা পড়লে এই একটা অর্ডারের কমিশন ৭২ ঘণ্টা পার হলেও আটকে রাখে,
        যতক্ষণ না আবেদনের নিষ্পত্তি হয় (বাকি সব অর্ডার আগের মতোই ৭২ ঘণ্টায় পাকা হতে থাকে)।"""
        o = self.orders[oid]
        if o['status'] != 'pending':
            raise ValueError('এই অর্ডার আর পেন্ডিং নেই, হোল্ড করা যাবে না')
        o['held'] = True

    def release_hold(self, oid, now):
        """আবেদন নিষ্পত্তি হয়ে গেলে (ফেরত না হলে) হোল্ড তুলে দেয়; মেয়াদ আগেই পার হয়ে থাকলে সাথে সাথে পাকা করে।"""
        if oid in self.orders:
            self.orders[oid]['held'] = False
        self.advance(now)

    def advance(self, now):
        """now পর্যন্ত যা নিশ্চিত হওয়ার, দিনের ক্রমে নিশ্চিত করে; আগের দিন বন্ধ করে। হোল্ড করা অর্ডার বাদ।"""
        due = sorted((o for o in self.orders.values()
                      if o['status'] == 'pending' and o['confirm_at'] <= now and not o.get('held')),
                     key=lambda o: (o['confirm_at'], str(o['id'])))
        for o in due:
            self._close_before(o['confirm_at'].date())
            self._confirm(o)
        self._close_before(now.date())
        today = now.date()
        for m in self.m.values():
            if not m.is_company:
                self._maybe_notify_status(m, self.status(m.id, today), today)

    def _close_before(self, day):
        days = sorted(d for d in self.day_points if d < day and d not in self.closed)
        for d in days:
            self.close_day(d)

    # ---------- খাতা ----------
    def _credit(self, mid, kind, amount, day, ref=''):
        amount = D(amount)
        if amount == 0:
            return
        if self.m[mid].is_company:
            self.reserve += amount
            self.ledger.append(dict(member='RESERVE', kind=kind, amount=amount, day=day, ref=f'{mid}:{ref}'))
        else:
            self.ledger.append(dict(member=mid, kind=kind, amount=amount, day=day, ref=ref))

    def balance(self, mid, kinds=None):
        return sum((e['amount'] for e in self.ledger
                    if e['member'] == mid and (kinds is None or e['kind'] in kinds)), D(0))

    # ---------- নিশ্চিত হওয়া ----------
    def _confirm(self, o):
        o['status'] = 'confirmed'
        x, pts, day = self.m[o['member']], o['points'], o['confirm_at'].date()
        cfg = self.cfg
        if not cfg.mlm_active:
            # জরুরি সুইচ বন্ধ: অর্ডার নিশ্চিত হয় (পণ্য/সাপ্লায়ার/কুরিয়ার আগের মতোই চলে),
            # কিন্তু MLM-এর কোনো হিসাব (সক্রিয়তা, রেফার, স্ট্রেইট-লাইন, ম্যাচিং, লেভেল/র‍্যাংক, জিপিএসএম) এগোয় না
            return
        self.day_points[day] = self.day_points.get(day, D(0)) + pts
        x.active_days.add(day)
        x.pts_log.append((day, pts))
        lo = day - timedelta(days=cfg.week_days - 1)
        if not x.blocked:
            if x.active_until is None:
                # প্রথমবার সক্রিয় হওয়া: শুধু ১ পয়েন্ট লাগবে, কোনো ক্যাচ-আপ শর্ত নেই
                if sum(p for d, p in x.pts_log if lo <= d <= day) >= 1:
                    x.active_until = day + timedelta(days=cfg.week_days - 1)
            elif day <= x.active_until:
                # এখনো সময়মতো (সবুজ); নিয়মিত কেনাকাটা চলতে থাকলে সপ্তাহ এগিয়ে যায়
                if sum(p for d, p in x.pts_log if lo <= d <= day) >= 1:
                    x.active_until = max(x.active_until, day + timedelta(days=cfg.week_days - 1))
            else:
                # দেরি হয়ে গেছে (লাল): যত সপ্তাহ মিস হয়েছে তত পয়েন্ট জমলে তবেই ঠিক হবে (৩ মাসের ক্যাপ পর্যন্ত)
                weeks_late = ((day - x.active_until).days - 1) // cfg.week_days + 1
                required = min(weeks_late + 1, cfg.catchup_cap())
                owed_since = sum(p for d, p in x.pts_log if x.active_until < d <= day)
                if owed_since >= required:
                    x.active_until = day + timedelta(days=cfg.week_days - 1)
        # সরাসরি রেফার কমিশন
        if x.referrer is not None and not x.is_company:
            self._credit(x.referrer, 'referral', cfg.referral_per_point * pts, day, o['id'])
        # সাপ্লায়ার রেফারেল কমিশন (মার্কেট থেকে আসা, অর্ডার বসানোর সময় হিসাব করা, এখন শুধু পেমেন্ট)
        for credit_mid, kind, amount in o.get('extra_credits', []):
            self._credit(credit_mid, kind, amount, day, o['id'])
        # স্ট্রেইট-লাইন: ওপরের depth জনে সমান ভাগ, ফাঁকা অংশ রিজার্ভে
        ups = self.ancestors(x.id, cfg.depth)
        share = cfg.straight_total * pts / cfg.depth
        for a in ups:
            self._credit(a, 'straight', share, day, o['id'])
        missing = cfg.depth - len(ups)
        if missing:
            self.reserve += share * missing
            self.ledger.append(dict(member='RESERVE', kind='straight_unfilled', amount=share * missing, day=day, ref=o['id']))
        # ভগ্নাংশ পয়েন্ট জমে; পূর্ণ ১ হলেই গাছে ঢোকে (প্রথম ১টা সক্রিয়করণ, বাকিগুলো নিজের পায়ে)
        x.cum += pts
        whole = int(x.cum)
        newly = whole - x.rel
        x.rel = whole
        if newly >= 1 and not x.active:
            x.active = True
            newly -= 1                    # প্রথম ১ পয়েন্ট বাবার পায়ে, বাকিটা নিজের
            self._activate(x, day, o['id'])
        if newly > 0 and x.active and cfg.own_points_drop:
            self._drop_own(x, newly, day, o['id'])

    def _activate(self, x, day, ref):
        if x.parent is not None:
            p = self.m[x.parent]
            p.legs[x.slot] += 1
            if not p.is_company:
                self.notify(p.id, 'team_active', 'তোমার টিমে একজন নতুন সদস্য সক্রিয় (সবুজ) হয়েছে।', day)
            self._match(p, day, ref)
        self._point(x.id, 0, day)         # x নিজে গাছে একটা বিক্রি, গভীরতা ০

    def _point(self, owner, k, day):
        """owner-এর k গভীরতায় একটা পয়েন্ট (k=0: সে নিজে, k=1: তার নিচের ফাঁকা জায়গায় ফেলা পয়েন্ট)।
        ওপরের depth লেভেল পর্যন্ত গণনা, উপহার ও টপ-ম্যাচার ধরা হয়।"""
        cfg = self.cfg
        chain, u, d = [], owner, k
        while u is not None and d <= cfg.depth:
            a = self.m[u]
            if d >= 1:
                a.lvl[d] = a.lvl.get(d, 0) + 1
                if d in cfg.gift_levels and a.lvl[d] >= 3 ** d and ('L', d) not in a.done:
                    a.done.add(('L', d))
                    self._credit(u, 'level_gift', cfg.gift_levels[d], day, f'L{d}')
                    self.notify(u, 'level_gift', f'অভিনন্দন! তুমি লেভেল {d} সম্পূর্ণ করেছো, উপহার {cfg.gift_levels[d]} টাকা।', day)
            a.tot += 1
            chain.append(u)
            u, d = a.parent, d + 1
        for aid in chain:
            a = self.m[aid]
            if a.tot >= cfg.topmatch_nodes() and 'TM' not in a.done:
                a.done.add('TM')
                self._credit(aid, 'reward', cfg.reward(), day, 'topmatch')
                self._rank_progress(aid, day)

    def _rank_progress(self, t, day):
        cfg = self.cfg
        u, hop = t, 0
        while u is not None and hop <= cfg.max_rank:
            a = self.m[u]
            for r in range(max(hop, 1), cfg.max_rank + 1):
                a.tmc[r] = a.tmc.get(r, 0) + 1
                if a.tmc[r] == (3 ** (r + 1) - 1) // 2 and ('R', r) not in a.done:
                    a.done.add(('R', r))
                    self._credit(u, 'rank_gift', cfg.rank_first_gift * (2 ** (r - 1)), day, f'R{r}')
                    self.notify(u, 'rank_gift', f'অভিনন্দন! তুমি র‍্যাংক {r} অর্জন করেছো।', day)
            u, hop = a.parent, hop + 1

    def _drop_own(self, x, n, day, ref):
        for _ in range(n):
            j = min(range(3), key=lambda q: x.legs[q])
            x.legs[j] += 1
            self._match(x, day, ref)
            self._point(x.id, 1, day)     # নিজের ফেলা পয়েন্টও লেভেল গণনায় ধরা হয়

    def _match(self, a, day, ref):
        m = min(a.legs)
        while m > a.matched:
            a.matched += 1
            for rid in [a.id] + self.ancestors(a.id, self.cfg.depth - 1):
                self._credit(rid, 'matching', 1, day, ref)
            if a.referrer is not None and not a.is_company:
                self._credit(a.referrer, 'refer_matching', self.cfg.refer_matching, day, ref)

    # ---------- দিন বন্ধ ----------
    def close_day(self, day):
        if day in self.closed:
            return
        self.closed.add(day)
        cfg = self.cfg
        # ১) দৈনিক সীমা, বাড়তি ফ্লাশ
        tot = {}
        for e in self.ledger:
            if e['day'] == day and e['kind'] in CAPPED and e['member'] != 'RESERVE':
                tot[e['member']] = tot.get(e['member'], D(0)) + e['amount']
        for mid, s in tot.items():
            if s > cfg.daily_cap:
                ex = s - cfg.daily_cap
                self.flushed += ex
                self.ledger.append(dict(member=mid, kind='flush', amount=-ex, day=day, ref='সীমার বাড়তি'))
        # ২) জিপিএসএম: গত ৭ দিনে সক্রিয়দের সমান ভাগ
        fund = self.day_points.get(day, D(0)) * cfg.gpsm_rate + self.gpsm_carry
        lo = day - timedelta(days=cfg.gpsm_window_days - 1)
        act = [m for m in self.m.values()
               if any(lo <= d <= day for d in m.active_days) and (cfg.company_gets_gpsm or not m.is_company)]
        if act and fund > 0:
            each = (fund / len(act)).quantize(CENT, ROUND_DOWN)
            for m in act:
                self._credit(m.id, 'gpsm', each, day, 'দৈনিক')
            self.gpsm_carry = fund - each * len(act)
        else:
            self.gpsm_carry = fund

    # ---------- সদস্যের হিসাব ----------
    def summary(self, mid, now):
        pend = sum((o['points'] for o in self.orders.values() if o['member'] == mid and o['status'] == 'pending'), D(0))
        return dict(confirmed=self.balance(mid), pending_points=pend,
                    matchings=self.m[mid].matched, active=self.m[mid].active)

    # ---------- সাপ্তাহিক লক, ব্লক, উত্তোলন ----------
    def status(self, mid, today):
        """green / yellow / red(লক) / blocked / company"""
        m = self.m[mid]
        if m.is_company:
            return 'company'
        cfg = self.cfg
        if m.blocked:
            return 'blocked'
        if m.active_until is None:
            if m.joined is not None and today > m.joined + timedelta(days=cfg.block_after_days):
                m.blocked = True
                return 'blocked'
            return 'red' if m.active else 'inactive'
        if today > m.active_until + timedelta(days=cfg.block_after_days):
            m.blocked = True
            return 'blocked'
        if today > m.active_until:
            return 'red'
        if (m.active_until - today).days < cfg.yellow_days:
            return 'yellow'
        return 'green'

    def week_progress(self, mid, today):
        """সাপ্তাহিক পয়েন্ট-গ্যাপ: এই মুহূর্তে সক্রিয় থাকতে/আবার সক্রিয় হতে কত পয়েন্ট লাগবে (required),
        কত কেনা হয়েছে (bought) আর কত বাকি (gap)। কোম্পানি আইডির জন্য None।
        'ব্লকড' অবস্থায় required/bought শুধু তথ্যের জন্য — আইডি খুলতে এখনো আলাদা আবেদন/অনুমোদন লাগে,
        এখানে শুধু সংখ্যাগুলো দেখানো হয়।"""
        m = self.m[mid]
        if m.is_company:
            return None
        cfg = self.cfg
        if m.blocked:
            gate = (m.active_until + timedelta(days=cfg.block_after_days)) if m.active_until is not None \
                else (m.joined if m.joined is not None else today)
            bought = sum((p for d, p in m.pts_log if gate < d <= today), D(0))
            required = D(cfg.catchup_cap())
        elif m.active_until is not None and today > m.active_until:
            weeks_late = ((today - m.active_until).days - 1) // cfg.week_days + 1
            required = D(min(weeks_late + 1, cfg.catchup_cap()))
            bought = sum((p for d, p in m.pts_log if m.active_until < d <= today), D(0))
        else:
            lo = today - timedelta(days=cfg.week_days - 1)
            bought = sum((p for d, p in m.pts_log if lo <= d <= today), D(0))
            required = D(1)
        gap = max(D(0), required - bought)
        return dict(required=required, bought=bought, gap=gap)

    def reactivate(self, mid, today):
        """ব্লক সদস্য ব্লক হওয়ার পর থেকে মোট ক্যাচ-আপ-ক্যাপ পয়েন্ট (cfg.catchup_cap(), যেমন ৩ মাসের
        হিসাবে ১৩ পয়েন্ট) কিনে (৭২ ঘণ্টা পার হয়ে নিশ্চিত হয়ে) আবেদন করলে ফেরে — এক সপ্তাহের মধ্যে হতে হবে
        এমন কোনো বাধ্যবাধকতা নেই, ব্লক হওয়ার পর থেকে জমে থাকা মোট পয়েন্ট গোনা হয়।"""
        m = self.m[mid]
        if not m.blocked:
            return False
        cfg = self.cfg
        gate = (m.active_until + timedelta(days=cfg.block_after_days)) if m.active_until is not None \
            else (m.joined if m.joined is not None else today)
        bought = sum(p for d, p in m.pts_log if d > gate and d <= today)
        if bought < cfg.catchup_cap():
            return False
        m.blocked = False
        m.active_until = today + timedelta(days=cfg.week_days - 1)
        self.notify(mid, 'reactivated', 'তোমার আইডি আবার সচল হয়েছে, এখন থেকে তোলা যাবে।', today)
        m.last_status = 'green'
        self.ledger.append(dict(member='REACTIVATE_LOG', kind='reactivated', amount=D(0), day=today, ref=mid))
        return True

    def reactivation_log(self):
        """অ্যাডমিনের নজরদারির জন্য: কে কবে ব্লকড অবস্থা থেকে (পয়েন্ট কিনে আবেদন করে) আবার সচল হয়েছে।"""
        return sorted(({'mid': e['ref'], 'day': e['day']} for e in self.ledger if e['member'] == 'REACTIVATE_LOG'),
                      key=lambda x: x['day'], reverse=True)

    def lifetime_income(self, mid):
        taken = sum((w['amount'] for w in self.withdrawals.values() if w['member'] == mid and w['status'] != 'rejected'), D(0))
        return self.balance(mid) + taken

    def tin_status(self, mid, today):
        """টিআইএন সতর্কতা: আয়ের সীমা (tin_limit) বসানো থাকলে এবং টিআইএন না থাকলে, মোট আয়ের শতাংশ
        অনুযায়ী 'none' (ঠিক আছে) / 'yellow' (সতর্কতা) / 'red' (সীমা পার, তোলা বন্ধ)।"""
        if self.cfg.tin_limit is None or self.cfg.tin_limit <= 0 or mid in self.tin:
            return 'none'
        pct = self.lifetime_income(mid) / self.cfg.tin_limit * 100
        if pct >= self.cfg.tin_red_pct:
            return 'red'
        if pct >= self.cfg.tin_yellow_pct:
            return 'yellow'
        return 'none'

    def withdrawable(self, mid, today):
        if self.status(mid, today) not in ('green', 'yellow'):
            return D(0)
        m = self.m[mid]
        if not m.is_company and self.registration_status(mid) != 'active':
            return D(0)       # কেওয়াইসি (ঠিকানা+এনআইডি যাচাই) সম্পূর্ণ না হলে তোলা যাবে না, টাকা জমে থাকে
        if not m.is_company and self.tin_status(mid, today) == 'red':
            return D(0)        # আয় সীমা পার করেছে, টিআইএন ছাড়া তোলা বন্ধ (টাকা জমে থাকে)
        return max(D(0), self.balance(mid))

    def add_account(self, mid, account, now):
        """ওটিপি ও এনআইডির নাম মেলানো বাইরে হয়; এখানে শুধু ২৪ ঘণ্টার অপেক্ষা ধরা হয়।"""
        self.accounts.setdefault(mid, {})[account] = now + timedelta(hours=self.cfg.new_account_wait_hours)

    def withdraw(self, mid, amount, today, account=None, now=None, method='account', shop=None, pickup_otp=None):
        """method: 'account' (বিকাশ/ব্যাংক সেন্ড মানি) | 'cash_office' (অফিসে এসে ক্যাশ) |
        'cash_shop' (নির্দিষ্ট পার্টনার দোকান থেকে ক্যাশ, ওটিপি দেখিয়ে — shop/pickup_otp লাগে)।"""
        amount = D(amount)
        if amount <= 0 or amount > self.withdrawable(mid, today):
            raise ValueError('উত্তোলন সম্ভব নয় (লক/ব্লক, কেওয়াইসি অসম্পূর্ণ, টিআইএন প্রয়োজন, বা টাকা কম)')
        if method == 'account':
            if account is not None:
                ok_from = self.accounts.get(mid, {}).get(account)
                if ok_from is None:
                    raise ValueError('এই হিসাব যোগ করা নেই')
                if now is not None and now < ok_from:
                    raise ValueError('নতুন হিসাবে এখনো তোলা বন্ধ (অপেক্ষার সময় চলছে)')
        elif method == 'cash_office':
            if not self.cfg.cash_withdraw_office_enabled:
                raise ValueError('অফিস ক্যাশ উইথড্র এখন বন্ধ আছে')
        elif method == 'cash_shop':
            if not self.cfg.cash_withdraw_shop_enabled:
                raise ValueError('দোকান ক্যাশ উইথড্র এখন বন্ধ আছে')
            if not shop:
                raise ValueError('কোন দোকান থেকে নেবে সেটা বেছে নিতে হবে')
        else:
            raise ValueError('ভুল উইথড্র পদ্ধতি')
        wid = f'W{len(self.withdrawals) + 1}'
        tds = D(0)
        if self.cfg.tds_enabled:
            rate = self.cfg.tds_rate if mid in self.tin else self.cfg.tds_rate_no_tin
            tds = (amount * rate / D(100)).quantize(CENT, ROUND_DOWN)
        self.withdrawals[wid] = dict(id=wid, member=mid, amount=amount, charge=D(0), tds=tds, net=None,
                                     account=account or '', day=today, status='pending',
                                     method=method, shop=shop, pickup_otp=pickup_otp)
        self.ledger.append(dict(member=mid, kind='withdraw', amount=-amount, day=today, ref=wid))
        return wid

    def confirm_cash_pickup(self, wid, shop, otp_entered, day):
        """দোকানদার মেম্বারকে ক্যাশ হাতে দেওয়ার পর, ওটিপি মিলিয়ে এই উইথড্র আবেদন পরিশোধ হিসেবে বন্ধ করে।
        রিটার্ন করে মূল উইথড্র-টাকার পরিমাণ, যাতে দোকানদারের হিসাবে সেটা (+বোনাস) জমা করা যায়।"""
        w = self.withdrawals.get(wid)
        if w is None:
            raise ValueError('এই উইথড্র আবেদন নেই')
        if w['method'] != 'cash_shop':
            raise ValueError('এটা দোকান-ক্যাশ উইথড্র না')
        if w['status'] != 'pending':
            raise ValueError('আবেদন আগেই নিষ্পত্তি হয়ে গেছে')
        if w['shop'] != shop:
            raise ValueError('এই উইথড্র তোমার দোকানের জন্য না')
        if w['pickup_otp'] != otp_entered:
            raise ValueError('ওটিপি মেলেনি')
        self.mark_paid(wid, D(0), day)
        return w['amount']

    def mark_paid(self, wid, charge, day):
        w = self.withdrawals[wid]
        if w['status'] != 'pending': raise ValueError('আবেদন আগেই নিষ্পত্তি হয়ে গেছে')
        charge = D(charge)
        if charge + w['tds'] > w['amount']: raise ValueError('চার্জ ও টিডিএস টাকার বেশি হতে পারে না')
        w.update(status='paid', charge=charge, net=w['amount'] - w['tds'] - charge, paid_day=day)
        if w['tds'] > 0:
            self.tds_payable.append(dict(member=w['member'], tin=self.tin.get(w['member']), wid=wid,
                                         gross=w['amount'], tds=w['tds'], day=day))
        self.notify(w['member'], 'withdraw_paid', f'তোমার {w["net"]} টাকা তোলার আবেদন পাঠানো হয়েছে।', day)

    def reject_withdrawal(self, wid, day, reason=''):
        w = self.withdrawals[wid]
        if w['status'] != 'pending': raise ValueError('আবেদন আগেই নিষ্পত্তি হয়ে গেছে')
        w.update(status='rejected', paid_day=day)
        self.ledger.append(dict(member=w['member'], kind='withdraw_return', amount=w['amount'], day=day, ref=wid + ' ' + reason))
        self.notify(w['member'], 'withdraw_rejected', f'তোমার তোলার আবেদন বাতিল হয়েছে ({reason}), টাকা ফেরত জমা হয়েছে।', day)

    # ---------- টিআইএন ও টিডিএস রিপোর্ট ----------
    def set_tin(self, mid, tin):
        self.tin[mid] = tin

    # ---------- জালিয়াতি সতর্কতা: শুধু অ্যাডমিনকে লাল সংকেত দেখায়, নিজে থেকে কাউকে আটকায়/শাস্তি দেয় না ----------
    def fraud_alerts(self, today, return_flag_count=3, return_flag_days=30):
        """সন্দেহজনক প্যাটার্ন খুঁজে তালিকা দেয়; সিদ্ধান্ত সবসময় অ্যাডমিন নেবে।
        একই DIN-এর একাধিক AID (একই ব্যক্তির অনেক আইডি) কোনো অ্যালার্ট না — এটা স্বাভাবিক ও অনুমোদিত।"""
        alerts = []
        # ১) একই ব্যাংক/বিকাশ হিসাব ভিন্ন ভিন্ন DIN (ভিন্ন ব্যক্তি) ব্যবহার করছে
        acct_to_dins = {}
        for mid, accs in self.accounts.items():
            din = self.din_of(mid)
            for acc in accs:
                acct_to_dins.setdefault(acc, set()).add(din)
        for acc, dins in acct_to_dins.items():
            if len(dins) > 1:
                alerts.append(dict(type='same_account_multi_din', account=acc, dins=sorted(dins)))
        # ২) বারবার কিনে-ফেরত (বাতিল) করা, অল্প দিনের মধ্যে বহুবার
        lo = today - timedelta(days=return_flag_days)
        cancels = {}
        for o in self.orders.values():
            if o['status'] == 'cancelled' and lo <= o['at'].date() <= today:
                cancels[o['member']] = cancels.get(o['member'], 0) + 1
        for mid, n in cancels.items():
            if n >= return_flag_count:
                alerts.append(dict(type='repeated_buy_return', member=mid, count=n, window_days=return_flag_days))
        return alerts

    def record_fraud_decision(self, target, decision, by, now, reason=''):
        """প্রতিটা সিদ্ধান্ত (তদন্ত/নির্দোষ/বাতিল ইত্যাদি) লেখা থাকবে, কিছু মোছা যাবে না।"""
        self.ledger.append(dict(member='FRAUD_LOG', kind='fraud_decision', amount=D(0), day=now.date() if hasattr(now, 'date') else now,
                                ref=f'{target}:{decision}:{by}:{reason}'))

    def fraud_log(self):
        return [e for e in self.ledger if e['member'] == 'FRAUD_LOG']

    # ---------- সদস্যের নোটিফিকেশন বার ----------
    NOTIFY_STATUS_TEXT = {
        'yellow': 'তোমার সাপ্তাহিক কেনাকাটার মেয়াদ প্রায় শেষ, সময়মতো পণ্য কেনো যেন উত্তোলন বন্ধ না হয়ে যায়।',
        'red': 'এই সপ্তাহে পয়েন্টের কেনাকাটা হয়নি, তোলা বন্ধ হয়ে গেছে। পণ্য কিনলে আবার চালু হবে।',
        'blocked': 'দীর্ঘদিন কেনাকাটা না হওয়ায় আইডি ব্লক হয়ে গেছে। পণ্য কিনে আবেদন করলে আবার চালু হবে।',
        'green': 'তুমি এখন সক্রিয় (সবুজ), তোলা চালু আছে।',
    }

    def notify(self, mid, kind, text, day, link=None):
        """link দিলে (যেমন রসিদের আইডি) নোটিফিকেশনে ক্লিক করলে সরাসরি সেখানে নিয়ে যাওয়া যায়।"""
        if mid not in self.m:
            return
        self._notif_seq += 1
        self.notifications.append(dict(id=f'N{self._notif_seq}', member=mid, kind=kind,
                                        text=text, day=day, read=False, link=link))

    def _maybe_notify_status(self, m, cur, day):
        prev = m.last_status
        if cur == prev:
            return
        if cur in ('yellow', 'red', 'blocked'):
            text = self.NOTIFY_STATUS_TEXT[cur]
            wp = self.week_progress(m.id, day)
            if wp is not None and wp['gap'] > 0:
                text += f" (দরকার {wp['required']} পয়েন্টের কেনাকাটা, করা হয়েছে {wp['bought']} পয়েন্টের, বাকি {wp['gap']} পয়েন্টের)"
            self.notify(m.id, 'status_' + cur, text, day)
        elif cur == 'green' and prev in ('yellow', 'red'):
            self.notify(m.id, 'status_green', self.NOTIFY_STATUS_TEXT['green'], day)
        m.last_status = cur

    def notifications_for(self, mid, unread_only=False):
        rows = [n for n in self.notifications if n['member'] == mid]
        if unread_only:
            rows = [n for n in rows if not n['read']]
        return sorted(rows, key=lambda n: int(n['id'][1:]), reverse=True)

    def mark_notification_read(self, nid, mid=None):
        """mid দিলে নিজের নোটিফিকেশন ছাড়া অন্যেরটা পড়া-চিহ্নিত করা যাবে না।"""
        for n in self.notifications:
            if n['id'] == nid:
                if mid is not None and n['member'] != mid:
                    raise ValueError('এই নোটিফিকেশন তোমার না')
                n['read'] = True
                return True
        return False

    def delete_notification(self, nid, mid):
        """নিজের নোটিফিকেশন নিজে মুছে ফেলা — অন্যেরটা মোছা যাবে না।"""
        for i, n in enumerate(self.notifications):
            if n['id'] == nid:
                if n['member'] != mid:
                    raise ValueError('এই নোটিফিকেশন তোমার না')
                del self.notifications[i]
                return
        raise ValueError('নোটিফিকেশন পাওয়া যায়নি')

    def clear_notifications(self, mid):
        self.notifications = [n for n in self.notifications if n['member'] != mid]

    # ---------- সেভ করা ডেলিভারি ঠিকানা (৩ ডিসেম্বর) ----------
    def save_address(self, mid, label, phone, full, thana='', district='', lat=None, lng=None):
        full = (full or '').strip()
        phone = (phone or '').strip()
        if not full or not phone:
            raise ValueError('ফোন নম্বর আর পূর্ণ ঠিকানা লাগবে')
        self._addr_seq += 1
        row = dict(id=f'ADDR{self._addr_seq}', label=(label or '').strip() or 'ঠিকানা',
                   phone=phone, full=full, thana=(thana or '').strip(), district=(district or '').strip(),
                   lat=lat, lng=lng)
        self.saved_addresses.setdefault(mid, []).append(row)
        return row

    def addresses_for(self, mid):
        return self.saved_addresses.get(mid, [])

    def delete_address(self, mid, aid):
        """নিজের সেভ করা ঠিকানা নিজে মুছে ফেলা — অন্যেরটা মোছা যাবে না।"""
        rows = self.saved_addresses.get(mid, [])
        for i, a in enumerate(rows):
            if a['id'] == aid:
                del rows[i]
                return
        raise ValueError('ঠিকানা পাওয়া যায়নি')

    def tds_report(self, year, month):
        """মাসের শেষে সরকারকে জমার জন্য: কার কত টিডিএস কাটা হলো, টিআইএনসহ।"""
        out = {}
        for r in self.tds_payable:
            if r['day'].year == year and r['day'].month == month:
                o = out.setdefault(r['member'], dict(member=r['member'], tin=r['tin'], gross=D(0), tds=D(0)))
                o['gross'] += r['gross']; o['tds'] += r['tds']
        return sorted(out.values(), key=lambda o: o['member'])
