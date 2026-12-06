"""ফিজিক্যাল দোকানের দৈনিক নগদ হিসাব মেলানো।

প্রতিদিন রাত ১২টায় সেদিন একটা দোকানে যত কমিশন জমেছে (instore.daily_commission থেকে), সেটা একটা
নির্দিষ্ট "পাওনা" (DailyDue) হিসেবে বন্ধ হয়ে যায় — লাল চিহ্ন, "বাকি আছে"। দোকানদারকে পরদিন দুপুর
১২টার মধ্যে বিকাশ/নগদ/ব্যাংকে টাকা পাঠিয়ে প্রমাণ (ট্রানজেকশন নম্বর ও/অথবা স্ক্রিনশট) জমা দিতে হবে।

অ্যাডমিন আসল দিনের বিকাশ/নগদ/ব্যাংক স্টেটমেন্ট আপলোড করলে সিস্টেম নিজে থেকেই প্রতিটা জমা দেওয়া
প্রমাণের সাথে মিলিয়ে ৫ রকম ফলাফলে ভাগ করে দেয় — মেলা, পরিমাণে গরমিল, আইডি মিলছে না, ডুপ্লিকেট দাবি,
দাবিহীন পেমেন্ট। মিলে গেলে instore.mark_paid() ডাকা হয়, আসল বকেয়া (owed) কমে যায়।

দুপুর ১২টার মধ্যে প্রমাণ জমা না পড়লে দোকানের QR সাময়িকভাবে লক হয়ে যায় (is_locked) — স্থায়ী ব্যান না,
পরে টাকা মিলে গেলেই (status == 'matched') নিজে থেকে খুলে যাবে।
"""
from dataclasses import dataclass
from decimal import Decimal as D
from datetime import timedelta, datetime, date, time as dtime


@dataclass
class DailyDue:
    shop: str
    day: str                      # ISO তারিখ (yyyy-mm-dd) — যেদিনের কমিশন
    amount: D
    status: str = 'due'           # due | proof_submitted | matched | mismatch_amount | mismatch_notfound | duplicate
    proof_method: str = None      # bkash | nagad | bank
    proof_amount: D = None
    proof_trxid: str = None
    proof_photo: str = None
    proof_submitted_at: object = None
    matched_at: object = None


class Settlement:
    def __init__(self):
        self.dues = {}             # (shop, day) -> DailyDue
        self.closed_days = set()   # {(shop, day)} — ডুপ্লিকেট বন্ধ আটকাতে
        self.last_results = []     # সর্বশেষ match_statement()-এর ফলাফল (অ্যাডমিন পাতায় দেখানোর জন্য)

    # ---------- প্রতিদিন রাতে বন্ধ হওয়া (advance()-এর পাশে ডাকা হয়) ----------
    def close_day(self, shop, day, amount):
        key = (shop, day)
        if key in self.closed_days:
            return
        self.closed_days.add(key)
        if amount and amount > 0:
            self.dues[key] = DailyDue(shop=shop, day=day, amount=D(str(amount)))

    def close_days_before(self, daily_commission, today):
        """daily_commission: instore.daily_commission ডিকশনারি — {(shop, day-iso): amount}।
        আজকের আগের সব দিন বন্ধ করে দেয় (একবারই, ডুপ্লিকেট-প্রুফ)।"""
        for (shop, day_iso), amount in daily_commission.items():
            if date.fromisoformat(day_iso) < today:
                self.close_day(shop, day_iso, amount)

    # ---------- দোকানদার: প্রমাণ জমা দেয় ----------
    def submit_proof(self, shop, day, method, amount, trxid, photo, now):
        key = (shop, day)
        if key not in self.dues:
            raise ValueError('এই দিনের কোনো বকেয়া পাওয়া যায়নি')
        d = self.dues[key]
        if d.shop != shop:
            raise ValueError('এটা তোমার দোকানের বকেয়া না')
        if d.status != 'due':
            raise ValueError('এই বকেয়ার জন্য প্রমাণ আগেই জমা হয়ে গেছে')
        if method not in ('bkash', 'nagad', 'bank'):
            raise ValueError('পেমেন্ট মাধ্যম (বিকাশ/নগদ/ব্যাংক) বেছে নিতে হবে')
        amount = D(str(amount))
        if amount <= 0:
            raise ValueError('টাকার অঙ্ক ধনাত্মক হতে হবে')
        if not trxid and not photo:
            raise ValueError('ট্রানজেকশন নম্বর অথবা স্ক্রিনশট — অন্তত একটা দিতে হবে')
        d.proof_method = method
        d.proof_amount = amount
        d.proof_trxid = trxid
        d.proof_photo = photo
        d.proof_submitted_at = now
        d.status = 'proof_submitted'
        return d

    # ---------- দুপুর ১২টার সময়সীমা পার হলে দোকান সাময়িকভাবে লক ----------
    def is_locked(self, shop, now, noon_hour=12):
        for (s, day), d in self.dues.items():
            if s != shop or d.status != 'due':
                continue
            deadline = datetime.combine(date.fromisoformat(day) + timedelta(days=1), dtime(hour=noon_hour))
            if now > deadline:
                return True
        return False

    def due_list(self, shop):
        return sorted((d for (s, _), d in self.dues.items() if s == shop), key=lambda d: d.day)

    def all_due_list(self):
        return sorted(self.dues.values(), key=lambda d: (d.day, d.shop))

    # ---------- অ্যাডমিন: আসল স্টেটমেন্ট আপলোড করে মিলিয়ে দেখা ----------
    def match_statement(self, rows, mark_paid_fn):
        """rows: [{'trxid':.., 'amount':..}, ...] — আসল বিকাশ/নগদ/ব্যাংক স্টেটমেন্টের লাইন।
        প্রতিটা 'proof_submitted' বকেয়ার সাথে ট্রানজেকশন নম্বর মিলিয়ে ৫ রকম ফলাফলে ভাগ করে:
        matched | mismatch_amount | mismatch_notfound | duplicate | unclaimed (স্টেটমেন্টে আছে, কেউ দাবি করেনি)।
        মিলে গেলে mark_paid_fn(shop, amount) ডাকা হয়।"""
        statement_by_trxid = {}
        for row in rows:
            statement_by_trxid.setdefault(row['trxid'], []).append(D(str(row['amount'])))

        claim_count = {}
        for (shop, day), d in self.dues.items():
            if d.status == 'proof_submitted' and d.proof_trxid:
                claim_count[d.proof_trxid] = claim_count.get(d.proof_trxid, 0) + 1

        results = []
        claimed_trxids = set()
        for (shop, day), d in self.dues.items():
            if d.status != 'proof_submitted':
                continue
            claimed_trxids.add(d.proof_trxid)
            if claim_count.get(d.proof_trxid, 0) > 1:
                d.status = 'duplicate'
                results.append(dict(shop=shop, day=day, tag='duplicate'))
                continue
            amounts = statement_by_trxid.get(d.proof_trxid)
            if not amounts:
                d.status = 'mismatch_notfound'
                results.append(dict(shop=shop, day=day, tag='mismatch_notfound'))
                continue
            if amounts[0] != d.amount:
                d.status = 'mismatch_amount'
                results.append(dict(shop=shop, day=day, tag='mismatch_amount'))
                continue
            d.status = 'matched'
            mark_paid_fn(shop, d.amount, day)
            results.append(dict(shop=shop, day=day, tag='matched'))

        for trxid in statement_by_trxid:
            if trxid not in claimed_trxids:
                for amount in statement_by_trxid[trxid]:
                    results.append(dict(shop=None, day=None, tag='unclaimed', trxid=trxid, amount=amount))
        self.last_results = results
        return results
