"""কিনি সবাই: ফিজিক্যাল পার্টনারের (দোকান, সুপারশপ, হোটেল, রেস্তোরাঁ, ক্লিনিক, মল — সশরীরে সার্ভিস
দেন এমন যেকোনো ধরনের সরবরাহকারী) ইন-পার্সন বিক্রি। কাস্টমার নিজের আইডি/QR স্ক্যান করে বিল জমা দেয়,
পার্টনার একটা সময়সীমার মধ্যে কনফার্ম করলে তবেই পাকা হয় — দুইজনের সম্মতি ছাড়া কিছু হয় না।

পাকা হওয়ার সাথে সাথে market.place_order()-এর মতোই engine.buy() ডাকা হয় — তাই পয়েন্ট, ম্যাচিং,
রেফার কমিশন, ৭২ ঘণ্টার ফেরত-নিয়ম সব অনলাইন অর্ডারের মতোই একই পথে চলে, আলাদা কোনো হিসাব নেই।

শুধু টাকা-পরিশোধের দিকটা আলাদা: পার্টনার সাধারণ সরবরাহকারীর মতো সপ্তাহে একবার টাকা পান না, উল্টো
তিনি প্রতিদিনের কমিশন আমাদের দেন (দিন শেষে হিসাব, পরদিন বিকাশ/ব্যাংকে পাঠান)। এটা এখন সম্পূর্ণ
ম্যানুয়াল (অ্যাডমিন টাকা পেয়ে mark_paid() ডাকেন) — shop_topup_enabled সুইচ (settings.py) চালু হলে
ভবিষ্যতে স্বয়ংক্রিয় করা যাবে, কোডের এই অংশ তখনও লাগবে (বকেয়ার হিসাব, লক, ফেরত-সমন্বয়)।
"""
from dataclasses import dataclass
from decimal import Decimal as D
from datetime import timedelta


@dataclass
class Receipt:
    """দোকানে বিক্রির পুরো ঝুড়ির রসিদ — প্রতিটা প্রোডাক্ট/পরিমাণ/দাম + টোটাল, কাস্টমারকে দেখানোর জন্য।
    পয়েন্ট এখানে ইচ্ছা করেই রাখা হয়নি — পয়েন্ট সরাসরি কাস্টমারের অ্যাকাউন্টে যোগ হয়ে যায়, কাস্টমার
    নিজের ওয়ালেট/প্রোফাইল থেকেই সেটা দেখবে, দোকানদারেরও এটা জানার দরকার নেই।"""
    id: str
    shop: str
    buyer: str
    items: list    # [{'product': pid, 'name': ..., 'qty': int, 'price': D}]
    total: D
    at: object = None


@dataclass
class InStoreSale:
    id: str
    shop: str            # ফিজিক্যাল পার্টনারের আইডি
    buyer: str            # কাস্টমারের মেম্বার আইডি
    category: str
    amount: D             # কাস্টমারের লেখা বিলের টাকা
    submitted_at: object
    status: str = 'pending'          # pending | confirmed | expired | cancelled
    confirmed_at: object = None
    commission: D = D(0)
    points: D = D(0)
    vat_on_supplier: D = D(0)   # confirm()-এর সময় পার্টনারের থেকে (টপ-আপ হলে) যে ভ্যাট অংশও কাটা হয়েছিল — ফেরতে এটাও ফিরিয়ে দিতে লাগে
    topup_amount_deducted: D = D(0)   # টপ-আপ মোডে এই বিক্রিতে টাকায় ঠিক কত কাটা হয়েছিল (২ ডিসেম্বর, টাকায়) —
                                       # ফেরতে ঠিক এই টাকাটাই ফেরত দিতে হয়


class InStore:
    def __init__(self):
        self.sales = {}
        self.owed = {}        # পার্টনার -> আজকের বকেয়া কমিশন (টাকা)
        self.paid_log = []    # [{shop, amount, day, note}]
        self.credit_log = []  # ফেরতের সমন্বয়ের হিসাব (নগদে ফেরত না দিয়ে পরের বিল থেকে বাদ)
        self.daily_commission = {}   # (shop, day-iso) -> সেদিন যোগ হওয়া কমিশন (দৈনিক হিসাব মেলানোর জন্য,
                                      # owed-এর মতো পরিশোধে কমে না — শুধু একটা দিনে ঠিক কত জমলো তার হিসাব)
        self.receipts = {}           # id -> Receipt (পুরো ঝুড়ির রসিদ, instore.sales-এর ক্যাটাগরি-ভাগের থেকে আলাদা)

    # ---------- রসিদ (পুরো ঝুড়ি, একাধিক প্রোডাক্ট/ক্যাটাগরি একসাথে) ----------
    def record_receipt(self, id, shop, buyer, items, total, now):
        if id in self.receipts:
            raise ValueError('এই আইডিতে রসিদ আগেই আছে')
        if not items:
            raise ValueError('রসিদে অন্তত একটা প্রোডাক্ট থাকতে হবে')
        self.receipts[id] = Receipt(id=id, shop=shop, buyer=buyer, items=items, total=D(str(total)), at=now)

    def receipts_for(self, buyer):
        return sorted((r for r in self.receipts.values() if r.buyer == buyer), key=lambda r: r.at, reverse=True)

    def receipt_get(self, id):
        return self.receipts.get(id)

    # ---------- কাস্টমার: বিল জমা ----------
    def submit(self, engine, settings, sid, shop, buyer, category, amount, now, market=None):
        """দোকানদার কাস্টমারের আইডি দেখে বিল জমা দেয়। এখনো পেন্ডিং, কোনো পয়েন্ট/কমিশন হয়নি।
        দোকানে সরাসরি (ফিজিক্যালি) শুধু অ্যাক্টিভ মেম্বাররাই কিনতে পারবে — সাধারণ/নন-মেম্বার কাস্টমার
        শুধু অনলাইনে/কুরিয়ারে অর্ডার করতে পারবে (২৮ নভেম্বর সিদ্ধান্ত)।
        market দিলে এবং পার্টনার 'topup' মোডে থাকলে, এই বিলের সম্ভাব্য কমিশন পার্টনারের প্রিপেইড
        ব্যালেন্সের চেয়ে বেশি হলে এখানেই আটকে যাবে (দৈনিক-বকেয়া মোডের owed-সীমার বদলে এটাই লক)।"""
        if sid in self.sales:
            raise ValueError('এই নামে এন্ট্রি আগেই আছে')
        if engine.registration_status(buyer) != 'active':
            raise ValueError('দোকানে সরাসরি কিনতে হলে অ্যাক্টিভ মেম্বার হতে হবে')
        amount = D(str(amount))
        if amount <= 0:
            raise ValueError('বিলের টাকা ধনাত্মক হতে হবে')
        sup = market.suppliers.get(shop) if market is not None else None
        if sup is not None and sup.settlement_mode == 'topup':
            _, commission_est = settings.points_for(amount, category)
            vat_est = commission_est * D(str(settings.val['vat_rate'])) / D(100)
            vat_on_supplier_est = vat_est if settings.val['vat_payer'] == 'supplier' else D(0)
            if sup.topup_balance < commission_est + vat_on_supplier_est:
                raise ValueError('এই পার্টনারের টপ-আপ ব্যালেন্স যথেষ্ট না, আগে রিচার্জ করতে হবে')
        elif self.owed.get(shop, D(0)) > D(str(settings.val['instore_owed_limit'])):
            raise ValueError('এই পার্টনারের বকেয়া সীমার বেশি, পরিশোধ না হওয়া পর্যন্ত নতুন বিক্রি নেওয়া যাবে না')
        self.sales[sid] = InStoreSale(id=sid, shop=shop, buyer=buyer, category=category, amount=amount,
                                       submitted_at=now)
        return self.sales[sid]

    # ---------- পার্টনার: কনফার্ম ----------
    def confirm(self, market, engine, settings, sid, now):
        """পার্টনার মিলিয়ে দেখে কনফার্ম করলে তবেই পাকা — সাধারণ অর্ডারের মতোই engine.buy() ডাকা হয়
        (৭২ ঘণ্টার নিয়ম, পয়েন্ট, কমিশন, ভ্যাট সব একই সূত্রে)।"""
        s = self.sales[sid]
        if s.status != 'pending':
            raise ValueError('এই এন্ট্রি আর পেন্ডিং নেই')
        if now > s.submitted_at + timedelta(minutes=int(settings.val['instore_confirm_minutes'])):
            s.status = 'expired'
            raise ValueError('সময় পার হয়ে গেছে, কাস্টমারকে আবার বিল জমা দিতে বলুন')
        sup = market.suppliers.get(s.shop)
        topup_mode = sup is not None and sup.settlement_mode == 'topup'
        pts, commission = settings.points_for(s.amount, s.category)
        vat = commission * D(str(settings.val['vat_rate'])) / D(100)
        vat_on_supplier = vat if settings.val['vat_payer'] == 'supplier' else D(0)
        # টপ-আপ ব্যালেন্স থেকে কমিশনের সাথে ভ্যাটও কাটা হয় (নিরাপত্তার জন্য — কে আসলে ভ্যাট
        # বহন/জমা করবে তা হিসাবরক্ষক নিশ্চিত না করা পর্যন্ত, কোম্পানি যেন টাকা কম না পড়ে — ২৯ নভেম্বর)
        due_now = commission + vat_on_supplier
        if topup_mode:
            if sup.topup_balance < due_now:
                raise ValueError('এই পার্টনারের টপ-আপ ব্যালেন্স যথেষ্ট না, আগে রিচার্জ করতে হবে')
        elif self.owed.get(s.shop, D(0)) > D(str(settings.val['instore_owed_limit'])):
            raise ValueError('এই পার্টনারের বকেয়া সীমার বেশি, আগে পরিশোধ করতে হবে')
        net = s.amount - commission - vat_on_supplier
        if pts > 0:
            engine.buy(sid, s.buyer, pts, now)
        market.orders[sid] = dict(product=None, supplier=s.shop, category=s.category, buyer=s.buyer,
                                   qty=1, unit_price=s.amount, price=s.amount, commission=commission, vat=vat,
                                   net=net, points=pts, at=now, refunded=False, address={}, courier=None,
                                   channel='in_store')
        if settings.val['vat_payer'] == 'supplier':
            market.vat_payable.append(dict(supplier=s.shop, oid=sid, vat=vat, day=now.date()))

        # ---- কেনাকাটা-কয়েন: অনলাইন অর্ডারের মতোই, শুধু সাধারণ (নন-মেম্বার) কাস্টমারের বেলায় ----
        buyer_is_active_member = engine.registration_status(s.buyer) == 'active'
        coin_fund_total = pts * settings.val['coin_fund'] if not buyer_is_active_member else D(0)
        if coin_fund_total > 0:
            expiry = timedelta(days=int(settings.val['coin_purchase_expiry_days']))
            buyer_coin = coin_fund_total * settings.val['coin_buyer_share_pct'] / D(100)
            market.award_coins(s.buyer, buyer_coin, now, expiry, kind='purchase', oid=sid)
            market.engagement_coin_pool += coin_fund_total * settings.val['coin_engagement_share_pct'] / D(100)
        s.status = 'confirmed'
        s.confirmed_at = now
        s.commission = commission
        s.points = pts
        s.vat_on_supplier = vat_on_supplier    # ২৯ নভেম্বর: কমিশনের সাথে ভ্যাটও এখন সব মোডেই পার্টনারের থেকে কাটা হয় (নিরাপত্তার জন্য)
        if topup_mode:
            # কমিশন + ভ্যাট দুটোই আগে থেকে জমানো টপ-আপ ব্যালেন্স থেকেই টাকায় কাটা — কোনো বকেয়া জমে না
            pct = settings.categories.get(s.category, D(0))
            s.topup_amount_deducted = market.topup_deduct_for_sale(s.shop, due_now, sid, s.category, commission,
                                                                     vat_on_supplier, pct, now)
        else:
            self.owed[s.shop] = self.owed.get(s.shop, D(0)) + due_now
            key = (s.shop, now.date().isoformat())
            self.daily_commission[key] = self.daily_commission.get(key, D(0)) + due_now
        return s

    def expire_overdue(self, settings, now):
        """সময়সীমা পার হওয়া পেন্ডিং এন্ট্রি বাতিল করে (প্রতিদিন advance()-এর পাশে ডাকা যায়)।"""
        mins = int(settings.val['instore_confirm_minutes'])
        out = []
        for s in self.sales.values():
            if s.status == 'pending' and now > s.submitted_at + timedelta(minutes=mins):
                s.status = 'expired'
                out.append(s.id)
        return out

    # ---------- ফেরত (বিরল, অ্যাডমিন/পার্টনার সরাসরি অনুমোদন করবেন) ----------
    def refund(self, engine, market, sid, now):
        """ইন-পার্সন বিক্রির ফেরত সরাসরি — অনলাইন ডেলিভারির দাবি/আপিল ধাপ এখানে প্রযোজ্য না
        (কাস্টমার-পার্টনার সামনাসামনি, বিরল ঘটনা)। কমিশন পার্টনারের বকেয়া থেকে বাদ যাবে,
        নগদে ফেরত না দিয়ে পরের দিনের বিল থেকে সমন্বয় হবে।"""
        s = self.sales[sid]
        if s.status != 'confirmed':
            raise ValueError('শুধু পাকা হওয়া বিক্রিই ফেরত দেওয়া যায়')
        engine.refund(sid, now)
        market.on_refund(sid)
        sup = market.suppliers.get(s.shop)
        if sup is not None and sup.settlement_mode == 'topup':
            # ঠিক যে টাকা কাটা হয়েছিল (সেলের রেকর্ডে সংরক্ষিত), সেটাই আবার ফিরিয়ে দেওয়া হয়
            market.topup_credit_refund(s.shop, s.topup_amount_deducted, sid, now)
        else:
            due_back = s.commission + s.vat_on_supplier
            self.owed[s.shop] = max(D(0), self.owed.get(s.shop, D(0)) - due_back)
            self.credit_log.append(dict(shop=s.shop, oid=sid, amount=due_back, at=now))
        s.status = 'cancelled'
        return s

    # ---------- দৈনিক বকেয়া ও পরিশোধ ----------
    def daily_owed(self, shop):
        return self.owed.get(shop, D(0))

    def owed_list(self):
        """অ্যাডমিন পাতায় দেখানোর জন্য — কোন পার্টনারের কত বকেয়া।"""
        return sorted(({'shop': k, 'owed': v} for k, v in self.owed.items() if v > 0), key=lambda d: -d['owed'])

    def mark_paid(self, shop, amount, day, note=''):
        """পার্টনার বিকাশ/ব্যাংকে টাকা পাঠালে, অ্যাডমিন মিলিয়ে দেখে এটা ডাকবেন।"""
        amount = D(str(amount))
        if amount <= 0:
            raise ValueError('পরিশোধের টাকা ধনাত্মক হতে হবে')
        self.owed[shop] = max(D(0), self.owed.get(shop, D(0)) - amount)
        self.paid_log.append(dict(shop=shop, amount=amount, day=day, note=note))

    def is_locked(self, settings, shop, market=None):
        """বকেয়া সীমার বেশি হলে নতুন বিক্রি (জমা বা কনফার্ম) আটকে যায়। 'topup' মোডের পার্টনারের জন্য
        এই owed-ভিত্তিক লক প্রযোজ্য না — ব্যালেন্স কম থাকলে submit()/confirm() নিজেই প্রতিটা বিল-ভিত্তিক আটকায়।"""
        sup = market.suppliers.get(shop) if market is not None else None
        if sup is not None and sup.settlement_mode == 'topup':
            return False
        return self.owed.get(shop, D(0)) > D(str(settings.val['instore_owed_limit']))
