"""কিনি সবাই: সরবরাহকারীর নিয়ম ভাঙার ছক (সংস্করণ ০.১)।
ধাপ: evidence (প্রমাণ জমা) -> verified (অ্যাডমিন যাচাই করে সত্যি মনে করল) | dismissed (প্রমাণ অপর্যাপ্ত)
     -> notice (লিখিত নোটিশ) -> replied (জবাব) -> decided (শাস্তি) -> appealed (একবার) -> final
শাস্তির ধাপ: warning -> hold (পেমেন্ট আটক) -> suspend (বন্ধ)। গুরুতর হলে সোজা suspend।
সময় ও শাস্তির অঙ্ক আইনজীবী ঠিক করবেন; এখানে শুধু কাঠামো।"""
from datetime import timedelta

TYPES = {
    'off_contact': ('ক্রেতাকে প্ল্যাটফর্মের বাইরে ডাকা', False),
    'packet_card': ('প্যাকেটে কার্ড, নম্বর বা লিংক দেওয়া', False),
    'off_payment': ('বাইরে টাকা চাওয়া', True),
    'price_haggle': ('দাম নিয়ে দরাদরি বা বাইরে কম দামের লোভ', False),
    'data_misuse': ('ক্রেতার তথ্য অপব্যবহার', True),
    'secret_leak': ('কোম্পানির গোপন তথ্য ফাঁস', True),
}
LADDER = ['warning', 'hold', 'suspend']
LABEL = {'warning': 'সতর্কতা', 'hold': 'পেমেন্ট আটক', 'suspend': 'সরবরাহকারী বন্ধ'}

class ViolationError(ValueError): pass

def suggested(kind, prior_confirmed):
    """আগে কতবার প্রমাণ হয়েছে + ধরন দেখে প্রস্তাবিত শাস্তি।"""
    if kind not in TYPES: raise ViolationError('ধরন ঠিক নয়')
    if TYPES[kind][1]: return 'suspend'
    return LADDER[min(prior_confirmed, 2)]

class Case:
    def __init__(self, cid, supplier, kind, evidence, now, settings, prior_confirmed=0):
        if kind not in TYPES: raise ViolationError('ধরন ঠিক নয়')
        if not evidence: raise ViolationError('প্রমাণ ছাড়া মামলা খোলা যায় না')
        self.id, self.supplier, self.kind, self.evidence, self.s = cid, supplier, kind, list(evidence), settings
        self.prior = prior_confirmed; self.st = 'evidence'; self.log = [(now, 'evidence', 'অ্যাডমিন')]
        self.penalty = None; self.appealed = False; self.reply = None; self.notice_at = None

    def _go(self, st, now, who, note=''):
        self.st = st; self.log.append((now, st, who, note))

    def verify(self, now, admin, note):
        if self.st != 'evidence': raise ViolationError('এখন এটা করা যায় না')
        if not note: raise ViolationError('যাচাইয়ের কারণ লিখতে হবে')
        self._go('verified', now, admin, note)

    def dismiss(self, now, admin, note):
        if self.st != 'evidence': raise ViolationError('এখন এটা করা যায় না')
        if not note: raise ViolationError('কারণ লিখতে হবে')
        self._go('dismissed', now, admin, note)

    def send_notice(self, now, admin):
        if self.st != 'verified': raise ViolationError('যাচাই ছাড়া নোটিশ নয়')
        self.notice_at = now; self._go('notice', now, admin)

    def deadline(self):
        return self.notice_at + timedelta(days=self.s.val['violation_reply_days']) if self.notice_at else None

    def supplier_reply(self, now, text):
        if self.st != 'notice': raise ViolationError('এখন জবাব দেওয়া যায় না')
        if now > self.deadline(): raise ViolationError('জবাবের সময় পেরিয়ে গেছে')
        if not text: raise ViolationError('জবাব লিখতে হবে')
        self.reply = text; self._go('replied', now, self.supplier, text)

    def decide(self, now, admin, penalty, note):
        """জবাব এলে বা জবাবের সময় পেরোলে শাস্তি। প্রস্তাবের চেয়ে কম দিলে কারণ লাগে।"""
        if self.st == 'notice' and now < self.deadline(): raise ViolationError('জবাবের সময় এখনও চলছে')
        if self.st not in ('notice', 'replied'): raise ViolationError('এখন এটা করা যায় না')
        if penalty not in LADDER: raise ViolationError('শাস্তি ঠিক নয়')
        if not note: raise ViolationError('সিদ্ধান্তের কারণ লিখতে হবে')
        self.penalty = penalty; self._go('decided', now, admin, note)

    def below_suggestion(self):
        return self.penalty is not None and LADDER.index(self.penalty) < LADDER.index(suggested(self.kind, self.prior))

    def appeal(self, now, text):
        if self.st != 'decided': raise ViolationError('এখন আপিল করা যায় না')
        if self.appealed: raise ViolationError('একবারের বেশি আপিল নয়')
        if not text: raise ViolationError('আপিলে কারণ লিখতে হবে')
        self.appealed = True; self._go('appealed', now, self.supplier, text)

    def final(self, now, admin, penalty, note):
        if self.st not in ('decided', 'appealed'): raise ViolationError('এখন এটা করা যায় না')
        if self.st == 'decided' and self.appealed: raise ViolationError('আপিল চলছে')
        if penalty not in LADDER + ['none']: raise ViolationError('শাস্তি ঠিক নয়')
        if not note: raise ViolationError('কারণ লিখতে হবে')
        self.penalty = None if penalty == 'none' else penalty; self._go('final', now, admin, note)

    @property
    def payout_held(self): return self.st in ('final', 'decided', 'appealed') and self.penalty in ('hold', 'suspend')
    @property
    def suspended(self): return self.st in ('final', 'decided', 'appealed') and self.penalty == 'suspend'

def confirmed_count(cases, supplier):
    """আগে কতবার চূড়ান্তভাবে প্রমাণ হয়েছে।"""
    return sum(1 for c in cases if c.supplier == supplier and c.st == 'final' and c.penalty)
