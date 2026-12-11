"""কিনি সবাই: অ্যাডমিন ছাড়াও মডারেটর (সীমিত ক্ষমতার স্টাফ) ব্যবস্থাপনা — ১১ ডিসেম্বর।

অ্যাডমিন (BABU) একজনই, সব ডিপার্টমেন্টের পূর্ণ অ্যাক্সেস তার সবসময়ই থাকে। প্রয়োজনমতো
মডারেটর যোগ করা যায় — প্রতিটা মডারেটরকে নির্দিষ্ট কিছু "ডিপার্টমেন্ট"-এর অ্যাক্সেস-সুইচ
(অন/অফ) দেওয়া হয়, অ্যাডমিন যেটা যেকোনো সময় বদলাতে পারে। মডারেটর লগইন সম্পূর্ণ আলাদা ও
গোপন পথ দিয়ে (/staff/login) — কাস্টমার/সাপ্লায়ার অ্যাপের কোথাও এর লিংক নেই।

ডিপার্টমেন্টের তালিকা আপাতত একটা প্রাথমিক সেট — পরে প্রয়োজনমতো আরও যোগ/বদল করা যাবে।
"""

# ডিপার্টমেন্ট কোড -> বাংলা নাম। webapp/app.py-র ADMIN_DEPARTMENT_OF_ENDPOINT ম্যাপে
# প্রতিটা অ্যাডমিন-পাতা কোন ডিপার্টমেন্টের আওতায় তা বাঁধা আছে।
DEPARTMENTS = {
    'suppliers': 'সাপ্লায়ার/দোকান ব্যবস্থাপনা',
    'products': 'প্রোডাক্ট অনুমোদন ও দাম',
    'riders_couriers': 'রাইডার ও কুরিয়ার',
    'support': 'সাপোর্ট/অভিযোগ/ফ্রড',
    'reviews': 'রিভিউ মডারেশন',
    'withdrawals': 'মেম্বার-উত্তোলন অনুমোদন',
    'settlement': 'সেটেলমেন্ট ও পেমেন্ট',
    'members_reports': 'মেম্বার তালিকা ও রিপোর্ট',
    'notify': 'নোটিফিকেশন পাঠানো',
    'settings': 'সিস্টেম সেটিংস (স্পর্শকাতর)',
}


class Moderator:
    __slots__ = ('id', 'name', 'phone', 'email', 'password', 'permissions', 'active', 'note')

    def __init__(self, id, name, phone, password, permissions=None, email=None):
        self.id = id
        self.name = name
        self.phone = phone
        self.email = email   # ১২ ডিসেম্বর: থাকলে লগইন-ওটিপি এখানে যায়, নাহলে ফোনে (টেস্ট মোড)
        self.password = password
        self.permissions = set(permissions or [])
        self.active = True
        self.note = ''


class Staff:
    """মডারেটরদের সংরক্ষণ ও ব্যবস্থাপনা — event-sourced Service-এর ভেতর থেকে চালিত হয়।"""

    def __init__(self):
        self.moderators = {}   # stid -> Moderator

    def _check_perms(self, permissions):
        bad = set(permissions or []) - set(DEPARTMENTS)
        if bad:
            raise ValueError(f'অজানা ডিপার্টমেন্ট: {", ".join(sorted(bad))}')

    def add(self, stid, name, phone, password, permissions=None, email=None):
        if stid in self.moderators:
            raise ValueError('এই আইডিতে মডারেটর আগেই আছে')
        if not stid or not name or not phone or not password:
            raise ValueError('আইডি, নাম, ফোন ও পাসওয়ার্ড দিতে হবে')
        self._check_perms(permissions)
        self.moderators[stid] = Moderator(stid, name, phone, password, permissions, email=email or None)

    def set_email(self, stid, email):
        mo = self.moderators.get(stid)
        if mo is None:
            raise ValueError('এই মডারেটর পাওয়া যায়নি')
        mo.email = email or None

    def set_permissions(self, stid, permissions):
        mo = self.moderators.get(stid)
        if mo is None:
            raise ValueError('এই মডারেটর পাওয়া যায়নি')
        self._check_perms(permissions)
        mo.permissions = set(permissions or [])

    def set_active(self, stid, active):
        mo = self.moderators.get(stid)
        if mo is None:
            raise ValueError('এই মডারেটর পাওয়া যায়নি')
        mo.active = bool(active)

    def check_login(self, stid, password):
        """আইডি+পাসওয়ার্ড মিলিয়ে দেখে, ঠিক থাকলে Moderator অবজেক্ট ফেরত দেয় (OTP-এর আগের ধাপ)।"""
        mo = self.moderators.get(stid)
        if mo is None or mo.password != password:
            raise ValueError('আইডি বা পাসওয়ার্ড ঠিক নেই')
        if not mo.active:
            raise ValueError('এই আইডি নিষ্ক্রিয় করা আছে, অ্যাডমিনের সাথে যোগাযোগ করো')
        return mo

    def has_permission(self, stid, department):
        mo = self.moderators.get(stid)
        return bool(mo and mo.active and department in mo.permissions)
