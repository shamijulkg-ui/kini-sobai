"""কিনি সবাই: সাপ্লায়ারের বিজ্ঞাপন-ফি সংগ্রহ (courier_dispatch.py-র ধাঁচেই — এখন ম্যানুয়াল,
পরে লাইসেন্সড গেটওয়ে চালু হলে HttpAdPayment দিয়ে বদলালেই বাকি কোড অপরিবর্তিত থেকে স্বয়ংক্রিয় হয়ে যাবে।
"""
import urllib.request, json


class ManualAdPayment:
    """সাপ্লায়ার নিজে বিকাশ/নগদে টাকা পাঠায়, অ্যাডমিন মিলিয়ে দেখে verify() ডাকে — তখনই বিজ্ঞাপন সক্রিয়।"""
    def __init__(self):
        self.pending = {}   # ref -> {supplier, amount, note, verified}

    def charge(self, ref, supplier, amount, note=''):
        self.pending[ref] = dict(supplier=supplier, amount=amount, note=note, verified=False)
        return dict(ok=True, mode='manual', verified=False)

    def verify(self, ref):
        rec = self.pending.get(ref)
        if rec is None:
            return False
        rec['verified'] = True
        return True


class HttpAdPayment:
    """লাইসেন্সড পেমেন্ট গেটওয়ে বসলে (চুক্তি+চাবি থাকলে) এটা দিয়ে বদলানো — তখন charge() নিজেই তাৎক্ষণিক
    নিশ্চিত করবে (verified=True), আলাদা করে অ্যাডমিনের ম্যানুয়াল verify() লাগবে না।"""
    def __init__(self, api_url, api_key):
        self.api_url, self.api_key = api_url, api_key

    def charge(self, ref, supplier, amount, note=''):
        req = urllib.request.Request(self.api_url, data=json.dumps(dict(
            ref=ref, supplier=supplier, amount=str(amount), note=note)).encode(),
            headers={'Authorization': f'Bearer {self.api_key}', 'Content-Type': 'application/json'})
        urllib.request.urlopen(req, timeout=5)
        return dict(ok=True, mode='gateway', verified=True)
