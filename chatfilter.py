"""কিনি সবাই: ক্রেতা-সরবরাহকারীর চ্যাটে যোগাযোগের তথ্য আটকানো (সংস্করণ ০.১)।
নম্বর (বাংলা/ইংরেজি অঙ্ক, ফাঁকা বা ড্যাশ দিয়ে ভাঙা, কথায় লেখা), ইমেইল, লিংক, @নাম,
আর "হোয়াটসঅ্যাপ/ইমো/ফেসবুক" ধরনের কথা ধরে। ধরা অংশ ঢেকে দেয়, কত ধরা পড়ল তার সংখ্যা ফেরত দেয়।
পুরোপুরি ১০০% আটকানো যায় না, তাই অ্যাডমিনের রিপোর্ট ও চুক্তিও লাগে।"""
import re, unicodedata

_BN = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')
_W0 = {'শূন্য': '0', 'জিরো': '0', 'এক': '1', 'দুই': '2', 'দুই': '2', 'তিন': '3', 'চার': '4', 'পাঁচ': '5', 'পাচ': '5',
          'ছয়': '6', 'ছয়': '6', 'সাত': '7', 'আট': '8', 'নয়': '9', 'নয়': '9',
          'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4', 'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9'}
_WORDS = {unicodedata.normalize('NFC', k): v for k, v in _W0.items()}
_APPS0 = ['হোয়াটসঅ্যাপ', 'হোয়াটস অ্যাপ', 'whatsapp', 'ইমো', 'imo', 'মেসেঞ্জার', 'messenger', 'টেলিগ্রাম', 'telegram',
         'ফেসবুক পেজ', 'facebook', 'ইনবক্স', 'ফোন করুন', 'কল দিন', 'নম্বর দিন', 'নাম্বার দিন', 'বিকাশ নম্বর', 'সরাসরি অর্ডার', 'বাইরে লেনদেন']
_APPS = [unicodedata.normalize('NFC', a) for a in _APPS0]
_EMAIL = re.compile(r'[\w.+-]+\s*(?:@|এট|\[at\]|\(at\))\s*[\w-]+\s*(?:\.|ডট|\[dot\])\s*\w+', re.I)
_URL = re.compile(r'(?:https?://|www\.)\S+|\b[\w-]+\.(?:com|net|org|bd|co|me|link)\b', re.I)
_HANDLE = re.compile(r'(?<!\w)@\w{3,}')
MASK = '••••'

def _digit_runs(text):
    """অঙ্ক বা অঙ্কের শব্দ ধরে চলা অংশ (মাঝে ফাঁকা, ., -, , , (, ) চলবে) খুঁজে বের করে (শুরু, শেষ, মোট অঙ্ক)।"""
    t = unicodedata.normalize('NFC', text).translate(_BN).lower()
    toks = [(m.start(), m.end(), m.group()) for m in re.finditer(r'\d|[ঀ-৿]+|[a-z]+|\S', t)]
    runs, cur = [], None
    for s, e, w in toks:
        d = w if w.isdigit() else _WORDS.get(w)
        if d is not None:
            if cur is None: cur = [s, e, 0]
            cur[1] = e; cur[2] += len(d)
        elif w in '-.,()+' and cur is not None:
            continue           # সংখ্যার মাঝের চিহ্ন
        else:
            if cur: runs.append(tuple(cur)); cur = None
    if cur: runs.append(tuple(cur))
    return runs

def mask(text, min_digits=6):
    """-> (ঢাকা লেখা, ধরা পড়া ঘটনার সংখ্যা)"""
    text = unicodedata.normalize('NFC', text); hits = 0; spans = []
    for s, e, n in _digit_runs(text):
        if n >= min_digits: spans.append((s, e)); hits += 1
    for rx in (_EMAIL, _URL, _HANDLE):
        for m in rx.finditer(text): spans.append(m.span()); hits += 1
    low = text.lower()
    for a in _APPS:
        i = low.find(a)
        while i != -1: spans.append((i, i + len(a))); hits += 1; i = low.find(a, i + len(a))
    if not spans: return text, 0
    spans.sort(); merged = [list(spans[0])]
    for s, e in spans[1:]:
        if s <= merged[-1][1]: merged[-1][1] = max(merged[-1][1], e)
        else: merged.append([s, e])
    out, last = [], 0
    for s, e in merged:
        out.append(text[last:s]); out.append(MASK); last = e
    out.append(text[last:])
    return ''.join(out), hits

# ---- দাম নিয়ে দরাদরি ও আগে লেখার নিয়ম ----
_PRICE = [unicodedata.normalize('NFC', p) for p in
          ['দাম কমিয়ে', 'দাম কমাব', 'দাম কমাই', 'কম দামে দেব', 'কমে দেব', 'ডিসকাউন্ট', 'discount', 'দরদাম', 'বাইরে কম',
           'সরাসরি দিলে', 'কম দামে পাবেন', 'আলাদা দামে', 'দামে ছাড়']]

def price_talk(text):
    low = unicodedata.normalize('NFC', text).lower()
    return any(p in low for p in _PRICE)

class Chat:
    """একটা অর্ডার বা পণ্যের চ্যাট। সরবরাহকারী আগে লিখতে পারে না, ক্রেতা প্রশ্ন করলে উত্তর দেবে।
    লেখা পাঠানোর নিয়ম: যোগাযোগের তথ্য ঢাকা পড়ে; সরবরাহকারীর দাম-দরাদরি পুরো ঢাকা পড়ে।
    ক্রেতা বা সরবরাহকারীর যোগাযোগ-চেষ্টা গুনে রাখা হয়, ৩ হলে অ্যাডমিনের কাছে লাল চিহ্ন।"""
    def __init__(self, flag_at=3):
        self.msgs = []; self.strikes = {'c': 0, 's': 0}; self.flag_at = flag_at

    def can_send(self, sender):
        return sender == 'c' or any(m['w'] == 'c' for m in self.msgs)

    def send(self, sender, text):
        if sender not in ('c', 's'): raise ValueError('পাঠানেওয়ালা ঠিক নয়')
        if not self.can_send(sender): return None, 'ক্রেতা আগে প্রশ্ন না করলে আপনি লিখতে পারবেন না'
        shown, hits = mask(text); note = ''
        if sender == 's' and price_talk(text):
            shown, hits = MASK, hits + 1; note = 'দাম শুধু কোম্পানির সিস্টেমে ঠিক হয়, দাম নিয়ে কথা বলা যায় না'
        elif sender == 'c' and price_talk(text):
            note = 'দাম কোম্পানির সিস্টেমে ঠিক করা, সরবরাহকারীর সঙ্গে দরদাম হয় না'
        elif hits: note = 'যোগাযোগের তথ্য পাঠানো যায় না, ঢেকে দেওয়া হয়েছে'
        if hits: self.strikes[sender] += 1
        self.msgs.append(dict(w=sender, t=shown, hit=hits > 0))
        return shown, note

    def flagged(self):
        return [w for w, n in self.strikes.items() if n >= self.flag_at]
