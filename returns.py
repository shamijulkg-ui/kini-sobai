"""কিনি সবাই: ফেরতের ধাপ ও সুরক্ষা (সংস্করণ ০.১)।
ধাপ: req (আবেদন) -> pickup (আনতে যাচ্ছে) -> arrived (সরবরাহকারীর হাতে, যাচাইয়ের সময় চলছে)
     -> passed (যাচাই ঠিক / সময় পেরিয়ে নিজে অনুমোদন; টাকা ফেরত)
     -> rejected (সরবরাহকারীর প্রত্যাখ্যান, ছবিসহ) -> appeal (ক্রেতার একবার আপিল)
     -> upheld (অ্যাডমিন প্রত্যাখ্যান ঠিক রাখল, টাকা ফেরত নেই) | overturned (ক্রেতার পক্ষে, টাকা ফেরত, ক্ষতি সরবরাহকারীর)
     | declined (অ্যাডমিন শুরুতেই আবেদন নাকচ)
টাকা ফেরত ও পয়েন্ট বাতিল শুধু passed বা overturned-এ।
"""
from datetime import timedelta

REFUNDED = ('passed', 'overturned')

class ReturnError(ValueError): pass

class ReturnCase:
    def __init__(self, cid, order, item, customer, supplier, reason, photos, now, settings):
        if reason not in ('defect', 'wrong', 'mind', 'hidden'): raise ReturnError('কারণ ঠিক নয়')
        if settings.val['return_photo_required'] and not photos:
            raise ReturnError('ছবি দিতে হবে')
        self.id, self.order, self.item, self.customer, self.supplier = cid, order, item, customer, supplier
        self.reason, self.photos, self.st, self.s = reason, list(photos), 'req', settings
        self.log = [(now, 'req', customer)]
        self.courier_photos = []; self.arrived_at = None; self.reject_photos = []
        self.appealed = False; self.refund_by = None

    def _go(self, st, now, who):
        self.st = st; self.log.append((now, st, who))

    def accept_request(self, now, admin):
        if self.st != 'req': raise ReturnError('এখন এটা করা যায় না')
        self._go('pickup', now, admin)

    def decline_request(self, now, admin, why):
        if self.st != 'req': raise ReturnError('এখন এটা করা যায় না')
        if not why: raise ReturnError('কারণ লিখতে হবে')
        self._go('declined', now, admin)

    def courier_picked(self, now, photos):
        if self.st != 'pickup': raise ReturnError('এখন এটা করা যায় না')
        if not photos: raise ReturnError('কুরিয়ারের ছবি লাগবে')
        self.courier_photos = list(photos)

    def arrive(self, now):
        if self.st != 'pickup': raise ReturnError('এখন এটা করা যায় না')
        if not self.courier_photos: raise ReturnError('কুরিয়ারের ছবি ছাড়া পণ্য পৌঁছেছে ধরা যায় না')
        self.arrived_at = now; self._go('arrived', now, 'কুরিয়ার')

    def deadline(self):
        return self.arrived_at + timedelta(hours=self.s.val['return_verify_hours']) if self.arrived_at else None

    def supplier_ok(self, now):
        if self.st != 'arrived': raise ReturnError('এখন এটা করা যায় না')
        self._pass(now, self.supplier)

    def supplier_reject(self, now, photos, note):
        if self.st != 'arrived': raise ReturnError('এখন এটা করা যায় না')
        if not photos or not note: raise ReturnError('প্রত্যাখ্যানে ছবি আর কারণ দুটোই লাগবে')
        self.reject_photos = list(photos); self.reject_note = note
        self._go('rejected', now, self.supplier)

    def tick(self, now):
        """সময় পেরোলে নিজে অনুমোদন (সরবরাহকারী না জানালে ক্রেতার টাকা আটকায় না)।"""
        if self.st == 'arrived' and now >= self.deadline():
            self._pass(now, 'নিজে অনুমোদন')

    def appeal(self, now):
        if self.st != 'rejected': raise ReturnError('এখন আপিল করা যায় না')
        if self.appealed: raise ReturnError('একবারের বেশি আপিল নয়')
        self.appealed = True; self._go('appeal', now, self.customer)

    def admin_decide(self, now, admin, for_customer, note=''):
        if self.st != 'appeal': raise ReturnError('আপিল ছাড়া রায় নয়')
        if not note: raise ReturnError('রায়ের কারণ লিখতে হবে')
        if for_customer:
            self._go('overturned', now, admin)
            self.refund_by = now + timedelta(hours=72)
            self.loss_to_supplier = True        # সন্দেহে ক্রেতার পক্ষে: ক্ষতি সরবরাহকারীর হিসাব থেকে
        else:
            self._go('upheld', now, admin)

    def _pass(self, now, who):
        self._go('passed', now, who); self.refund_by = now + timedelta(hours=72)

    @property
    def refunded(self): return self.st in REFUNDED
    @property
    def points_cancelled(self): return self.refunded
    @property
    def points_stay(self): return self.st in ('upheld', 'declined')   # প্রত্যাখ্যান ঠিক থাকলে বা নাকচে পয়েন্ট থাকে

# ---- লাল চিহ্ন ----
def customer_flags(cases, now, settings):
    """cases: ReturnCase-এর তালিকা। কোন ক্রেতা নির্দিষ্ট দিনে সীমার বেশি ফেরত চেয়েছে।"""
    n, days = settings.val['return_flag_count'], timedelta(days=settings.val['return_flag_days'])
    cnt = {}
    for c in cases:
        if now - c.log[0][0] <= days: cnt[c.customer] = cnt.get(c.customer, 0) + 1
    return sorted(k for k, v in cnt.items() if v >= n)

def supplier_flags(cases, settings):
    """যে সরবরাহকারীর প্রত্যাখ্যান বা আপিলে ক্রেতার জয়ের হার সীমার বেশি।"""
    pct, mn = settings.val['supplier_reject_flag_pct'], settings.val['supplier_flag_min_cases']
    tot, bad = {}, {}
    for c in cases:
        tot[c.supplier] = tot.get(c.supplier, 0) + 1
        if c.reject_photos or c.st == 'overturned': bad[c.supplier] = bad.get(c.supplier, 0) + 1
    return sorted(k for k, v in tot.items() if v >= mn and bad.get(k, 0) * 100 >= pct * v)
