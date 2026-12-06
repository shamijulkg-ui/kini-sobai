"""সময় ধরে সেবা (হোটেল, কোর্স, সেলুন…) ও তালিকা (বাসা, জমি…) — নিয়ম আসে settings থেকে, এখানে কোনো সংখ্যা গাঁথা নেই।"""
from datetime import timedelta
from decimal import Decimal as D

class Booking:
    def __init__(self, st, category, price, start, end):
        if st.kinds.get(category) != 'timed': raise ValueError('এটা সময় ধরে সেবা নয়')
        if not st.is_open(category): raise ValueError('এই ক্যাটাগরি এখন বন্ধ')
        if end <= start: raise ValueError('শেষ শুরুর পরে হতে হবে')
        self.st, self.cat, self.price, self.start, self.end = st, category, D(str(price)), start, end
        self.state = 'booked'; self.refund = D(0); self.used = D(0)

    def hours_before(self, now): return (self.start - now).total_seconds() / 3600

    def cancel(self, now):
        """শুরুর আগে বাতিল: ধাপ অনুযায়ী ফেরত; শুরুর পরে বাতিল চলে না (ব্যবহার হয়ে গেছে)।"""
        if self.state != 'booked': raise ValueError('বাতিল করা যায় না')
        if now >= self.start: raise ValueError('শুরু হয়ে গেছে, ফেরত নেই')
        p = self.st.refund_pct(self.cat, self.hours_before(now))
        self.refund = (self.price * p / D(100)).quantize(D('0.01'))
        self.state = 'cancelled'; return self.refund

    def points_confirm_at(self):
        return self.end + timedelta(hours=self.st.val['service_confirm_hours'])

    def points_state(self, now):
        if self.state == 'cancelled': return 'none' if self.refund == self.price else 'partial_kept'
        return 'confirmed' if now >= self.points_confirm_at() else 'pending'

class Listing:
    """তালিকা: ফি দিয়ে খোলা, মেয়াদ শেষে নবায়ন; কমিশন/পয়েন্ট নেই।"""
    def __init__(self, st, category, paid_at):
        if st.kinds.get(category) != 'listing': raise ValueError('এটা তালিকা ধরন নয়')
        if not st.is_open(category): raise ValueError('অ্যাডমিন অনুমতি না দিলে তালিকা খোলা যায় না')
        self.st, self.cat, self.paid_at = st, category, paid_at
        self.fee = st.listing_fee.get(category, D(0)); self.points = D(0)
    def expires(self): return self.paid_at + timedelta(days=self.st.val['listing_days'])
    def active(self, now): return now < self.expires()
    def renew(self, now): self.paid_at = max(now, self.paid_at); return self.expires()
