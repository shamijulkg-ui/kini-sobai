"""কিনি সবাই: সরবরাহকারী ও পণ্যের খাতা (ক্যাটালগ), অর্ডার থেকে কমিশন/ভ্যাট/পয়েন্ট বের করা,
আর সরবরাহকারীর সাপ্তাহিক (বৃহস্পতিবার) পাওনার হিসাব।
এমএলএম ইঞ্জিন (engine.py) শুধু পয়েন্ট বোঝে; এই ফাইলটা আসল টাকার দাম থেকে পয়েন্ট বের করে
engine.buy()-কে ডাকে, আর সরবরাহকারীর ভাগ (দাম − কমিশন − ভ্যাট) আলাদাভাবে হিসাব রাখে।
"""
import re
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal as D
from courier_dispatch import MockCourierDispatch
from ad_payment import ManualAdPayment

COIN_REFUND_RESTORE_DAYS = 365   # অর্ডার বাতিল হলে কয়েন দিয়ে মেটানো অংশ ফেরত দিতে ব্যবহৃত মেয়াদ (settings লাগবে না বলে ধ্রুবক)

# গুগল ম্যাপের শেয়ার-লিংক থেকে অক্ষাংশ/দ্রাঘিমাংশ বের করার জন্য পরিচিত প্যাটার্নগুলো (দীর্ঘ লিংকে কাজ করে;
# ছোট করা লিংকে (maps.app.goo.gl) কো-অর্ডিনেট লিংকের ভেতরেই থাকে না, তাই সেক্ষেত্রে শুধু লিংকটা সেভ থাকবে,
# দূরত্ব হিসাব হবে না — দোকান তখনও তালিকায় থাকবে, শুধু "কতদূর" দেখাবে না)
_MAP_LINK_PATTERNS = [
    re.compile(r'@(-?\d{1,3}\.\d+),(-?\d{1,3}\.\d+)'),
    re.compile(r'!3d(-?\d{1,3}\.\d+)!4d(-?\d{1,3}\.\d+)'),
    re.compile(r'[?&]q=(-?\d{1,3}\.\d+),(-?\d{1,3}\.\d+)'),
    re.compile(r'[?&]ll=(-?\d{1,3}\.\d+),(-?\d{1,3}\.\d+)'),
]


def parse_map_link_latlng(map_link):
    """গুগল ম্যাপ লিংক থেকে (lat, lng) বের করার চেষ্টা — না পারলে (None, None)।"""
    if not map_link:
        return None, None
    for pat in _MAP_LINK_PATTERNS:
        m = pat.search(map_link)
        if m:
            try:
                return float(m.group(1)), float(m.group(2))
            except ValueError:
                continue
    return None, None


# EAN-13 বারকোড — বাম পাশের ৬ অঙ্ক L-কোড (বিজোড় প্যারিটি) বা G-কোড (জোড় প্যারিটি) দিয়ে এনকোড হয়, কোনটা
# কখন সেটা প্রথম অঙ্ক ঠিক করে দেয়; ডান পাশের ৬ অঙ্ক সবসময় R-কোড দিয়ে। প্রতিটা অঙ্ক ৭টা করে বার/গ্যাপ (0/1)।
_EAN13_L = ['0001101', '0011001', '0010011', '0111101', '0100011',
            '0110001', '0101111', '0111011', '0110111', '0001011']
_EAN13_G = ['0100111', '0110011', '0011011', '0100001', '0011101',
            '0111001', '0000101', '0010001', '0001001', '0010111']
_EAN13_R = [''.join('1' if b == '0' else '0' for b in code) for code in _EAN13_L]
_EAN13_FIRST_DIGIT_PARITY = ['LLLLLL', 'LLGLGG', 'LLGGLG', 'LLGGGL', 'LGLLGG',
                             'LGGLLG', 'LGGGLL', 'LGLGLG', 'LGLGGL', 'LGGLGL']


def ean13_check_digit(digits12):
    """EAN-13-এর ১২ অঙ্কের শুরুর অংশ থেকে ১৩তম (চেক) অঙ্কটা বের করে — প্রমিত নিয়ম: ডান থেকে বাঁয়ে
    পর্যায়ক্রমে ৩ ও ১ দিয়ে গুণ করে যোগফল বের করা, তারপর ১০ থেকে যোগফলের শেষ অঙ্ক বাদ দেওয়া।"""
    digits = [int(c) for c in digits12]
    total = sum(d * (3 if i % 2 == 1 else 1) for i, d in enumerate(digits))
    return str((10 - (total % 10)) % 10)


def ean13_bars(code13):
    """পুরো ১৩-অঙ্কের বারকোড থেকে ৯৫টা মডিউলের (বার=১/ফাঁকা=০) বিট-স্ট্রিং বানায় — ছবিতে আঁকার জন্য।
    গঠন: শুরুর গার্ড (৩) + বামের ৬ অঙ্ক (৬×৭=৪২, প্রথম অঙ্ক অনুযায়ী L/G মিশিয়ে) + মাঝের গার্ড (৫) +
    ডানের ৬ অঙ্ক (৬×৭=৪২, R-কোড) + শেষের গার্ড (৩) = মোট ৯৫।"""
    if len(code13) != 13 or not code13.isdigit():
        raise ValueError('EAN-13 বারকোড অবশ্যই ১৩ অঙ্কের হতে হবে')
    if ean13_check_digit(code13[:12]) != code13[12]:
        raise ValueError('বারকোডের চেক-অঙ্ক ভুল')
    first, left, right = code13[0], code13[1:7], code13[7:13]
    parity = _EAN13_FIRST_DIGIT_PARITY[int(first)]
    left_bits = ''.join((_EAN13_L if parity[i] == 'L' else _EAN13_G)[int(d)] for i, d in enumerate(left))
    right_bits = ''.join(_EAN13_R[int(d)] for d in right)
    return '101' + left_bits + '01010' + right_bits + '101'


def haversine_km(lat1, lng1, lat2, lng2):
    """দুইটা অক্ষাংশ/দ্রাঘিমাংশের মধ্যে সরলরৈখিক দূরত্ব (কিমি) — "কাছের দোকান" ফিচারেও ব্যবহৃত, এখানে
    ডেলিভারি চার্জ হিসাব ও কাছের-ফাঁকা-রাইডার বাছাইয়েও একই ফাংশন ব্যবহার হবে।"""
    from math import radians, sin, cos, asin, sqrt
    lat1, lng1, lat2, lng2 = map(radians, (lat1, lng1, lat2, lng2))
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlng / 2) ** 2
    return 2 * 6371 * asin(sqrt(a))


@dataclass
class Supplier:
    id: str
    name: str
    kind: str = 'individual'          # individual | business
    nid: str = None
    trade_licence: str = None
    tin: str = None
    vat_reg: str = None
    account: str = None               # নিজের নামে ব্যাংক/বিকাশ (পাওনা এখানেই যাবে)
    phone: str = None                 # ওটিপি পাঠানোর নম্বর (যেমন কমিশন % বসানোর সময় সম্মতি যাচাই); রেজিস্ট্রেশনে একবারই বসে, পরে বদলানোর কোনো পথ রাখা হয়নি
    email: str = None                 # ১২ ডিসেম্বর: থাকলে ওটিপি এখানে যায় (নাহলে ফোনে, টেস্ট মোড) — দোকানদার নিজে পরে বসায়/বদলায়
    physical: bool = False            # ফিজিক্যাল/ইন-পার্সন দোকান (নিজস্ব পাবলিক পেজ+QR, কাস্টমার সরাসরি দোকানে গিয়ে কেনে)
    commission_mode: str = None       # শুধু physical=True হলে প্রযোজ্য: 'fixed' (দোকানের নিজস্ব এক % — ওটিপি যাচাই করে বসাতে হয়) | 'product' (প্রতি প্রোডাক্টে আগে থেকে ঠিক করা আসল ক্যাটাগরির %)
    area: str = None                  # মহল্লা/বিস্তারিত ঠিকানা (ভবিষ্যতে "কাছের দোকান" খোঁজার জন্য)
    division: str = None              # বিভাগ (ভোটার আইডির ফরম্যাট অনুযায়ী, বাধ্যতামূলক)
    district: str = None              # জেলা (বাধ্যতামূলক)
    upazila: str = None               # উপজেলা/এলাকা (বাধ্যতামূলক)
    thana: str = None                 # থানা (বাধ্যতামূলক — রাইডার-রেফারেন্স থানা-মিলানোর কাজেও লাগবে)
    map_link: str = None              # গুগল ম্যাপ শেয়ার-লিংক (কাস্টমারকে "ম্যাপে দেখো" বাটনে নিয়ে যেতে ব্যবহার হয়)
    lat: float = None                 # map_link থেকে বের করা অক্ষাংশ (পারলে) — দূরত্ব হিসাবের জন্য
    lng: float = None                 # map_link থেকে বের করা দ্রাঘিমাংশ (পারলে) — দূরত্ব হিসাবের জন্য
    consented: bool = False           # চুক্তিতে টিক + ওটিপি সম্মতি
    approved: bool = False            # অ্যাডমিন ফোনে কথা বলে/কাগজ দেখে অনুমোদন
    note: str = ''
    pickup_method: str = 'drop'       # drop (সরবরাহকারী কুরিয়ারে জমা দেয়) | pickup (কুরিয়ার এসে নিয়ে যায়)
    supplier_type: str = 'retail'      # retail | wholesale — অ্যাডমিন কাগজ/ব্যবসার আকার দেখে ঠিক করে, সরবরাহকারী নিজে বেছে নিতে পারে না;
                                        # "পাইকারি" তালিকায় শুধু wholesale-ট্যাগ করা সরবরাহকারীর পাইকারি-দামের প্রোডাক্ট দেখা যায়
    referred_by: str = None            # যে টিম মেম্বার এলাকায় গিয়ে এই সাপ্লায়ারকে রেজিস্টার করিয়েছে (থাকলে "সাপ্লায়ার রেফারেল কমিশন" প্রযোজ্য)
    referral_registered_at: object = None   # datetime — এখান থেকে ৩০-দিনের মেয়াদ গোনা শুরু
    referral_active: bool = True       # প্রথম বছরে কোনো ৩০-দিনের মেয়াদে পেস-টার্গেট মিস হলে False — সাপ্লায়ার নিজে স্বাভাবিক বিক্রি চালিয়ে যায়, শুধু কমিশন-সম্পর্কটাই বন্ধ হয়
    referral_notices: set = field(default_factory=set)   # কোন (মেয়াদ-নম্বর, চেকপয়েন্ট-দিন) নোটিস ইতিমধ্যে পাঠানো হয়েছে, ডুপ্লিকেট ঠেকাতে
    settlement_mode: str = 'daily_due'  # শুধু physical=True হলে প্রযোজ্য: 'daily_due' (প্রতিদিন বকেয়া জমে, পরদিন পরিশোধ — আগের নিয়ম)
                                        # | 'topup' (পার্টনার আগে থেকে ব্যালেন্স রিচার্জ করে রাখে, প্রতি বিক্রিতে সেখান থেকেই কাটা হয়, কোনো বকেয়া জমে না)
                                        # | 'gateway' (ভবিষ্যতে — SSLCommerz-এর মতো আসল পেমেন্ট গেটওয়ে যুক্ত হলে, কাস্টমার সরাসরি আমাদের অ্যাকাউন্টে পে করবে)
    topup_balance: D = D(0)             # 'topup' মোডে পার্টনারের প্রিপেইড ব্যালেন্স, টাকায় (২ ডিসেম্বর: পয়েন্ট থেকে টাকায়
                                        # ফিরিয়ে আনা হয়েছে — দোকানদারকে এখন প্রতি বিক্রিতে টাকা+পার্সেন্ট দুটোই খোলাখুলি দেখানো হয়)
    shop_photo: str = None              # দোকানের নিজের পরিচিতি-ছবি (৩ ডিসেম্বর) — প্রোডাক্টের ছবি না, দোকানের পাতায় উপরে দেখানো হয়
    shop_video: str = None              # দোকানের নিজের ছোট পরিচিতি-ভিডিও (ঐচ্ছিক) — ভবিষ্যতে পেইড-প্রমোশনেও ব্যবহার হতে পারে
    commission_proposal: dict = None    # ১১ ডিসেম্বর: মডারেটর কমিশন % সরাসরি বসাতে পারে না, শুধু প্রস্তাব
                                        # জমা দিতে পারে (ঘুষ খেয়ে কম কমিশনে সুবিধা দেওয়া ঠেকানোর জন্য) —
                                        # {pct, by, reason, at}; অ্যাডমিন নিজে ওটিপি দিয়ে চূড়ান্ত করলে খালি হয়ে যায়


@dataclass
class CourierPartner:
    """আমাদের নিজস্ব অর্ডার ডেলিভারি দেওয়ার জন্য কুরিয়ার পার্টনার (স্টেডফাস্ট, পাঠাও, রেডএক্স...)।
    এটা মার্কেটে 'সরবরাহকারী' হিসেবে পণ্য বিক্রি করা (কুরিয়ার সেবা বিক্রি, নিচের Supplier/Product দিয়ে হয়) থেকে আলাদা।"""
    id: str
    name: str
    trade_licence: str = None
    areas: str = ''                 # যেসব থানা/জেলায় ডেলিভারি দেয় (ফ্রি-টেক্সট তালিকা, admin পড়বে)
    rate_note: str = ''             # রেট কার্ড/চার্জের বিবরণ (ফ্রি-টেক্সট, চুক্তিতে চূড়ান্ত হবে)
    contact: str = None             # ফোন/ইমেইল
    account: str = None             # পেমেন্ট পাঠানোর নিজের নামে হিসাব
    consented: bool = False         # চুক্তিতে টিক + ওটিপি সম্মতি
    approved: bool = False          # অ্যাডমিন যাচাই করে অনুমোদন
    note: str = ''


@dataclass
class Rider:
    """ফিজিক্যাল পার্টনারের কাছাকাছি-এলাকার ডেলিভারির জন্য নিজস্ব রাইডার — নিজে আবেদন করে, দুইটা
    রেফারেন্স (যে দোকানের মাধ্যমে আসছে তার রেফারেল-টিম-মেম্বার + একজন টপ ম্যাচার টিম মেম্বার) ছাড়া
    আবেদন গ্রহণ হয় না। টাকার নিরাপত্তার জন্য এনআইডি, নিজের নামে হিসাব ও জামিনদারের তথ্য বাধ্যতামূলক।"""
    id: str
    name: str
    phone: str
    nid: str
    division: str                   # বিভাগ (ভোটার আইডির ফরম্যাট অনুযায়ী, বাধ্যতামূলক)
    district: str                   # জেলা
    upazila: str                    # উপজেলা/এলাকা
    thana: str                      # যে থানায় কাজ করবে — রেফারেন্সদের থানার সাথে মিলতে হবে
    present_address: str            # মহল্লা/বিস্তারিত ঠিকানা
    account: str                    # নিজের নামে বিকাশ/নগদ/ব্যাংক হিসাব (হারানো টাকা/পালানোর ক্ষেত্রে ট্রেইল রাখার জন্য)
    guarantor_name: str
    guarantor_nid: str
    guarantor_phone: str
    shop_ref: str                   # রেফারেন্স ১: এই দোকানের মাধ্যমে আবেদন — দোকানের referred_by টিম-মেম্বারই আসল রেফারেন্স
    top_matcher_ref: str            # রেফারেন্স ২: টপ ম্যাচার হয়েছে এমন টিম-মেম্বারের আইডি
    vehicle: str = None             # মোটরসাইকেল/সাইকেল/পায়ে হেঁটে ইত্যাদি
    license_no: str = None          # মোটরসাইকেল হলে ড্রাইভিং লাইসেন্স নম্বর
    nid_photo: str = None
    selfie_photo: str = None
    agreement_accepted: bool = False   # চুক্তিপত্রে সম্মতি (টাকা জমা না দিলে বিশ্বাসভঙ্গ/প্রতারণা মামলার শর্ত মেনে নেওয়া)
    approved: bool = False
    note: str = ''
    available: bool = True          # এখন ডেলিভারির জন্য ফাঁকা কিনা (কাছের-ফাঁকা-রাইডার অটো-বাছাইয়ে ব্যবহার হবে)
    on_duty: bool = True            # আজ ডিউটিতে আছে কিনা — রাইডার নিজে চালু/বন্ধ করতে পারে, বন্ধ থাকলে অর্ডার বরাদ্দ হবে না


@dataclass
class DeliveryOrder:
    """ফিজিক্যাল দোকান থেকে রাইডার-ডেলিভারি অর্ডার — পর্যায়: pending_shop → ready_for_pickup →
    picked_up → delivered (বা cancelled)। কাস্টমার app থেকে বা দোকানদারকে ফোনে বলে অর্ডার করতে পারে,
    তাই buyer (সদস্য আইডি) অথবা buyer_name/buyer_phone (ফোন-অর্ডারের ক্ষেত্রে) — অন্তত বর্তমান সংস্করণে
    ওটিপি-ভিত্তিক ডেলিভারি-নিশ্চিতের জন্য buyer (অ্যাপ-সদস্য) থাকা লাগবে, কারণ ওটিপি তার নোটিফিকেশন
    বারেই যায়।"""
    id: str
    shop: str
    items: list                     # [{product, name, qty, price}]
    product_total: D
    buyer_thana: str                # ডেলিভারির থানা — রাইডার বাছাইয়ে ব্যবহার হয়
    buyer_address: str
    rider: str                      # অটো-বাছাই হওয়া রাইডারের আইডি
    km: D
    delivery_total: D
    delivery_rider_share: D
    delivery_company_share: D
    buyer: str = None                # অ্যাপ-সদস্যের আইডি (থাকলে, ওটিপি তার নোটিফিকেশনে যায়)
    buyer_name: str = None           # ফোনে অর্ডার করা কাস্টমারের নাম (buyer না থাকলে)
    buyer_phone: str = None
    status: str = 'pending_shop'
    otp: str = None
    created_at: object = None
    note: str = ''
    order_ids: list = None          # প্রতিটা আইটেমের জন্য আলাদা মার্কেট-অর্ডার আইডি (পয়েন্ট/কমিশনের হিসাব এখানেই)
    delivered_at: object = None     # প্রকৃত ডেলিভারি হওয়ার সময় — নগদ-হিসাব এই তারিখেই ধরা হয়
    ready_at: object = None         # দোকান 'রেডি' মার্ক করার সময় — এখান থেকেই রাইডারের পিকআপের সময় গোনা শুরু
    rider_assigned_at: object = None  # বর্তমান রাইডারকে বরাদ্দ/পুনর্বরাদ্দ হওয়ার সময় (রি-অ্যাসাইন টাইমআউটের জন্য)
    reassigned_from: list = None    # আগে যাদের কাছে বরাদ্দ ছিল কিন্তু সাড়া দেয়নি, তাদের আইডি (ভবিষ্যতে এড়াতে)


@dataclass
class Product:
    id: str
    supplier: str
    category: str
    name: str
    price: D                      # ১ পিসের (ন্যূনতম পরিমাণের) দাম
    active: bool = True
    approved: bool = False        # নতুন প্রোডাক্ট যোগ হলেই পেন্ডিং থাকে, অ্যাডমিন অনুমোদনের আগে কেনা যায় না
    no_return: bool = None        # None হলে ক্যাটাগরির নিয়ম চলে (দরজায়-দেখে-নেওয়া পণ্যে True)
    tiers: list = field(default_factory=list)   # [(ন্যূনতম পরিমাণ, প্রতি পিস দাম), ...] পাইকারি ধাপ (আলিবাবা-স্টাইল)
    capacity: int = None           # সময়-ভিত্তিক সেবায় (হোটেল/কোর্স) একই সময়ে একসাথে কতজন/কয়টা বুক করা যায়
    cancel_override: list = None   # এই প্রোডাক্টের নিজস্ব বাতিল-নিয়ম (ক্যাটাগরির ডিফল্টের বদলে), যেমন [(ঘণ্টা, ফেরত%)]
    image: str = None              # আপলোড করা ছবির ফাইলের নাম (static/uploads/products/ এর ভেতরে), না থাকলে None
    weight_kg: D = None            # ১ পিসের ওজন (কেজি) — রাইডার ডেলিভারির বাড়তি চার্জ হিসাবে লাগে, না থাকলে ০ ধরা হয়
    size: str = 'small'            # 'small'|'medium'|'large'|'xlarge' — রাইডার বহনের কঠিনতা, xlarge হলে রাইডার ডেলিভারি দেয় না
    blocked_dates: set = field(default_factory=set)   # সময়-ভিত্তিক সেবায় (হোটেল/কোর্স) সরবরাহকারীর নিজের হাতে
                                                        # ব্লক করা তারিখ (date অবজেক্ট) — ওয়াক-ইন/অন্য চ্যানেলে ভরে
                                                        # গেলে এখানে বুকিং বন্ধ রাখতে ব্যবহার হয় (২৯ নভেম্বর)
    barcode: str = None             # ১৩ সংখ্যার বারকোড (EAN-13) — অনুমোদনের সময় নিজে থেকে তৈরি হয়, যেসব
                                     # প্রোডাক্টে কোম্পানির নিজস্ব বারকোড নেই (দোকানদার নিজে প্যাকেট করেছে)
                                     # সেগুলোর জন্য "২০" প্রিফিক্সের (আন্তর্জাতিকভাবে অভ্যন্তরীণ-ব্যবহারের জন্য
                                     # সংরক্ষিত রেঞ্জ) একটা নতুন নম্বর বসে যায় (৩ ডিসেম্বর)
    cost_price: D = None             # দোকানদারের নিজের ক্রয়মূল্য (ঐচ্ছিক, শুধু তার নিজের "আমার হিসাব"
                                      # পাতার গ্রস-প্রফিট হিসাবের জন্য — অ্যাডমিন/কমিশনের সাথে এর সম্পর্ক নেই,
                                      # কখনো অনুমোদনের দরকার নেই, দোকানদার নিজেই বসায়/বদলায় (৩ ডিসেম্বর)
    stock: int = None                # মজুদ-সংখ্যা (ঐচ্ছিক) — None মানে সীমাহীন (আগের মতোই)। বসানো থাকলে
                                      # প্রতি বিক্রিতে (অনলাইন + দোকানে সরাসরি, দুটোতেই) কমতে থাকে, শূন্য
                                      # হয়ে গেলে আর কেনা যাবে না। সংখ্যাটা প্রোডাক্টের নিজের এককেই (যেমন
                                      # "আলু" কেজির দামে বিক্রি হলে স্টকও কেজিতেই) — আলাদা এক-থেকে-অন্য-এককে
                                      # রূপান্তরের হিসাব নেই, qty যেভাবে এমনিতেই ব্যবহার হয় ঠিক সেভাবেই (৩ ডিসেম্বর)
    unit: str = None                 # একক-লেবেল (যেমন 'কেজি'/'পিস'/'লিটার'/'মিটার') — শুধু দেখানোর জন্য,
                                      # হিসাবে কোনো প্রভাব ফেলে না (৩ ডিসেম্বর)
    low_stock_notified: bool = False # কম-স্টক নোটিফিকেশন একবার পাঠানো হয়ে গেলে True — একই নিচু মাত্রায়
                                      # থাকতে থাকতে বারবার নোটিফিকেশন যাতে না যায়; পুনরায় সীমার উপরে উঠলে
                                      # স্বয়ংক্রিয়ভাবে False হয়ে যায়, পরেরবার আবার কমলে ফের নোটিফিকেশন যাবে (৩ ডিসেম্বর)
    created_at: object = None        # প্রোডাক্ট কখন যোগ হয়েছে — মার্কেট পেজে "নতুন আগে" সর্ট করার জন্য (৩ ডিসেম্বর)

    def unit_price_for(self, qty):
        """কত পিস কেনা হচ্ছে তার ওপর ভিত্তি করে কার্যকর প্রতি পিস দাম (বেশি কিনলে কম দাম)।"""
        price = self.price
        for min_qty, p in self.tiers:   # tiers সবসময় min_qty অনুযায়ী ছোট থেকে বড় সাজানো থাকে
            if qty >= min_qty:
                price = p
        return price


@dataclass
class MarginProposal:
    """ফিজিক্যাল দোকানদার/সার্ভিস-হোল্ডার নিজে থেকে জানায় — এই প্রোডাক্ট/ব্র্যান্ডে তার মার্জিন কত%।
    শুধু তথ্য/প্রমাণ — এর থেকে সরাসরি কোনো কমিশন বসে না; অ্যাডমিন একই ব্র্যান্ডের অন্য দোকানের প্রস্তাবের
    সাথে মিলিয়ে দেখে একটা শেয়ার% ঠিক করেন, তারপর সেই হিসাব করা কমিশন% আগের OTP-যাচাই পদ্ধতিতেই বসানো হয়।"""
    id: str
    sid: str
    product: str
    brand: str
    margin_pct: D
    cost_price: D = None
    sale_price: D = None
    note: str = ''
    submitted_at: object = None


class Market:
    def __init__(self):
        self.suppliers = {}
        self.products = {}
        self.margin_proposals = {}     # id -> MarginProposal
        self.orders = {}               # oid -> {product, supplier, buyer, price, commission, vat, points, net, refunded}
        self.vat_payable = []          # ভ্যাট প্রতিবেদনের জন্য (tds_payable-এর ধাঁচে)
        self.paid_batches = []         # সরবরাহকারীকে পাঠানোর ব্যাচ (অডিট)
        self.claims = {}               # ফেরত/ক্লেইমের আবেদন
        self.listings = {}             # বাড়ি ভাড়া/জমি/ফ্ল্যাট ইত্যাদি তালিকা-ফি ক্যাটাগরি
        self.bookings = {}             # হোটেল/কোর্সের মতো সময়-ভিত্তিক সেবা বুকিং
        self.ads = {}                   # সাপ্লায়ারের প্রোডাক্ট-বিজ্ঞাপন (১/৩/৭/১০ ছবির ফ্ল্যাট-ফি প্যাকেজ)
        self.ad_gateway = ManualAdPayment()   # এখন ম্যানুয়াল (অ্যাডমিন যাচাই করে); পরে HttpAdPayment দিয়ে বদলালেই স্বয়ংক্রিয়
        self.product_notes = {}         # pid -> অনুমোদনের সময়ের নোট (অ্যাডমিন যা লিখেছেন)
        self.vat_challan_week = {}      # sid -> (বছর, সপ্তাহ) — সর্বশেষ যে সপ্তাহের চালান জমা দিয়েছে
        self.vat_challan_log = []       # অডিট: [{sid, day, note}, ...], কিছু মোছা হয় না
        self.couriers = {}              # ডেলিভারি কুরিয়ার পার্টনার (আমাদের নিজের অর্ডার পাঠানোর জন্য)
        self.primary_courier = None     # ডিফল্টভাবে অর্ডারে বসবে এমন কুরিয়ার (না বসালে None)
        self.dispatcher = MockCourierDispatch()   # এখন ম্যানুয়াল (queue-এ রাখা); পরে HttpCourierDispatch দিয়ে বদলালেই স্বয়ংক্রিয়
        self.dispatch_queue = []        # সরবরাহকারীর 'নতুন বুকিং/অর্ডার' তালিকা (সহজ/ম্যানুয়াল উপায়ে দেখার জন্য)
        self.price_requests = {}        # rid -> {pid, new_price, reason, by, status: pending/approved/rejected, decided_by, decided_reason}
        self.coin_wallets = {}          # mid -> [{amount, remaining, earned_at, expires_at, kind: purchase/engagement/referral}, ...]
        self.engagement_coin_pool = D(0)  # ভিজিট-কয়েনের জন্য জমা হওয়া কোম্পানি-পর্যায়ের তহবিল (শুধু অ্যাডমিন রিপোর্টিং, খরচের হিসাবে হার্ড সীমা না)
        self.coin_visits = {}           # mid -> {date: আজ কতবার ভিজিট-কয়েন নেওয়া হয়েছে}
        self.reviews = {}               # rid -> {id, pid, mid, stars, comment, photo, created_at, edited_at, deleted, approved}
        self.coin_browses = {}          # mid -> {date: {pid, pid, ...} আজ যেসব ইউনিক প্রোডাক্টে ব্রাউজ-কয়েন পাওয়া হয়ে গেছে}
        self.supplier_notifications = []   # দোকানদারের নোটিফিকেশন বার (engine.py-র সদস্যদের নোটিফিকেশনের মতোই, কিন্তু সাপ্লায়ারের জন্য)
        self._supplier_notif_seq = 0       # আইডি গোনার কাউন্টার — মুছে ফেললেও আইডি রিপিট না হওয়ার জন্য
        self.riders = {}                   # rid -> Rider (স্থানীয় ডেলিভারি রাইডার)
        self.delivery_orders = {}          # oid -> DeliveryOrder
        self.daily_rider_due = {}          # (rider, day-iso) -> সেদিন ডেলিভারিতে কালেক্ট করা নগদের মধ্যে
                                            # কোম্পানিকে জমা দিতে হবে এমন অংশ (রাইডারের নিজের ভাগ বাদে)
        self.rider_notifications = []      # রাইডারের নোটিফিকেশন বার (supplier_notifications-এর মতোই)
        self._rider_notif_seq = 0
        self.topup_log = []                # ফিজিক্যাল পার্টনারের প্রিপেইড টপ-আপের অডিট: [{shop, amount, at, note}, ...]
        self._barcode_seq = 0               # নিজস্ব বারকোড (EAN-13, প্রিফিক্স '20') বসানোর ক্রমিক কাউন্টার (৩ ডিসেম্বর)
        self.favorites = {}                  # mid -> set of pid — কাস্টমারের "প্রিয়" তালিকা (৩ ডিসেম্বর)
        self.recently_viewed = {}            # mid -> [pid, ...] নতুন আগে, সর্বোচ্চ ১০টা — ইভেন্ট-সোর্স করা হয় না
                                              # (শুধু মেমোরিতে থাকে, সার্ভার রিস্টার্টে রিসেট হয়ে যায়, ৩ ডিসেম্বর)
        self.product_chats = {}              # (mid, sid) -> [{'sender','text','at'}, ...] — কাস্টমার-সাপ্লায়ার
                                              # সরাসরি চ্যাট, ইভেন্ট-সোর্স করা হয় (৩ ডিসেম্বর)
        self.carts = {}                      # mid -> [{'pid','qty'}, ...] — একাধিক প্রোডাক্ট (বিভিন্ন
                                              # সাপ্লায়ারেরও হতে পারে) একসাথে কার্টে রেখে একবারে চেকআউট করার
                                              # জন্য — রিসেন্টলি-ভিউডের মতোই ইভেন্ট-সোর্স করা হয় না, সার্ভার
                                              # রিস্টার্টে রিসেট হয়ে যাওয়া ঠিক আছে (৩ ডিসেম্বর)

    # ---------- সরবরাহকারী ----------
    def register_supplier(self, sid, name, kind='individual', nid=None, trade_licence=None,
                           tin=None, vat_reg=None, account=None, phone=None, physical=False,
                           commission_mode=None, area=None, map_link=None,
                           division=None, district=None, upazila=None, thana=None):
        if sid in self.suppliers:
            raise ValueError('এই সরবরাহকারী আগেই আছে')
        if kind not in ('individual', 'business'):
            raise ValueError('individual বা business')
        if kind == 'individual' and not (nid and account):
            raise ValueError('ছোট/ব্যক্তি সরবরাহকারীর এনআইডি ও নিজের নামে হিসাব লাগবে')
        if kind == 'business' and not (trade_licence and tin and vat_reg and account):
            raise ValueError('প্রতিষ্ঠানের ট্রেড লাইসেন্স, টিআইএন, ভ্যাট নিবন্ধন ও হিসাব লাগবে')
        # প্রত্যেক সরবরাহকারীর সম্পূর্ণ ঠিকানা (ভোটার আইডির ফরম্যাট অনুযায়ী) বাধ্যতামূলক — ২০২৬-১১-২৮ থেকে
        if not division:
            raise ValueError('বিভাগ দিতে হবে')
        if not district:
            raise ValueError('জেলা দিতে হবে')
        if not upazila:
            raise ValueError('উপজেলা/এলাকা দিতে হবে')
        if not thana:
            raise ValueError('থানা দিতে হবে')
        if not area:
            raise ValueError('মহল্লা/বিস্তারিত ঠিকানা দিতে হবে')
        lat, lng = parse_map_link_latlng(map_link)
        if physical:
            if not phone:
                raise ValueError('ফিজিক্যাল দোকানের ফোন নম্বর লাগবে (কমিশন % বসানোর সময় ওটিপি যাচাইয়ের জন্য)')
            if commission_mode not in ('fixed', 'product'):
                raise ValueError('ফিজিক্যাল দোকানের কমিশন মোড (fixed/product) বেছে নিতে হবে')
            if not map_link:
                raise ValueError('ফিজিক্যাল দোকানের গুগল ম্যাপ লিংক লাগবে ("কাছের দোকান" খোঁজায় দূরত্ব দেখানোর জন্য)')
            if lat is None or lng is None:
                raise ValueError('এই গুগল ম্যাপ লিংক থেকে অবস্থান বোঝা যাচ্ছে না — সম্পূর্ণ লিংক দাও (ছোট করা '
                                  '(যেমন maps.app.goo.gl) লিংক চলবে না), যেখানে অক্ষাংশ/দ্রাঘিমাংশ সংখ্যা '
                                  '(যেমন @23.78,90.27) দেখা যায়')
        self.suppliers[sid] = Supplier(id=sid, name=name, kind=kind, nid=nid, trade_licence=trade_licence,
                                        tin=tin, vat_reg=vat_reg, account=account, phone=phone,
                                        physical=physical, commission_mode=commission_mode, area=area,
                                        map_link=map_link, lat=lat, lng=lng,
                                        division=division, district=district, upazila=upazila, thana=thana)

    def set_supplier_email(self, sid, email):
        if sid not in self.suppliers:
            raise ValueError('সরবরাহকারী খুঁজে পাওয়া যায়নি')
        self.suppliers[sid].email = email or None

    def give_consent(self, sid):
        """চুক্তিতে টিক + ওটিপি সম্মতি (ওটিপি যাচাই service.py-র ওটিপি দিয়েই হবে, এখানে শুধু সম্মতির চিহ্ন)।"""
        self.suppliers[sid].consented = True

    def approve_supplier(self, sid, by, reason=''):
        s = self.suppliers[sid]
        if not s.consented:
            raise ValueError('আগে চুক্তিতে সম্মতি লাগবে')
        s.approved = True
        s.note = f'{by}: {reason}' if reason else s.note

    # ---------- স্থানীয় ডেলিভারি রাইডার ----------
    def apply_rider(self, engine, rid, name, phone, nid, division, district, upazila, thana, present_address,
                     account, guarantor_name, guarantor_nid, guarantor_phone, shop_ref, top_matcher_ref,
                     vehicle=None, license_no=None, nid_photo=None, selfie_photo=None, agreement_accepted=False):
        """রাইডার নিজে আবেদন করে — কোনো শিথিলতা নেই, সবকিছু বাধ্যতামূলক:
        পূর্ণ ঠিকানা, এনআইডি, নিজের হিসাব, জামিনদারের তথ্য, দুইটা রেফারেন্স (যে দোকান থেকে আসছে তার
        রেফারেল-টিম-মেম্বার + একজন টপ ম্যাচার টিম-মেম্বার), আর দুই রেফারেন্সেরই থানা রাইডারের নিজের
        থানার সাথে মিলতে হবে, এবং চুক্তিতে সম্মতি।"""
        if rid in self.riders:
            raise ValueError('এই আইডিতে রাইডার আগেই আছে')
        for field_name, val in (('নাম', name), ('ফোন', phone), ('এনআইডি', nid), ('বিভাগ', division),
                                 ('জেলা', district), ('উপজেলা/এলাকা', upazila), ('থানা', thana),
                                 ('মহল্লা/বিস্তারিত ঠিকানা', present_address), ('হিসাব নম্বর', account),
                                 ('জামিনদারের নাম', guarantor_name), ('জামিনদারের এনআইডি', guarantor_nid),
                                 ('জামিনদারের ফোন', guarantor_phone)):
            if not val:
                raise ValueError(f'{field_name} দিতে হবে')
        if not agreement_accepted:
            raise ValueError('চুক্তিপত্রে সম্মতি দিতে হবে')
        # রেফারেন্স ১: এই দোকানের মাধ্যমে আবেদন — দোকানের referred_by টিম-মেম্বারই আসল রেফারেন্স
        shop = self.suppliers.get(shop_ref)
        if shop is None:
            raise ValueError('এই দোকান পাওয়া যায়নি')
        if not shop.referred_by:
            raise ValueError('এই দোকানের কোনো রেফারেল-টিম-মেম্বার নেই, তাই এই দোকানের মাধ্যমে রাইডার নেওয়া যাবে না')
        ref1 = shop.referred_by
        ref1_m = engine.m.get(ref1)
        if ref1_m is None or ref1_m.reg is None or not ref1_m.reg.get('thana'):
            raise ValueError('দোকানের রেফারেল-টিম-মেম্বারের থানা পাওয়া যায়নি (আগে তার রেজিস্ট্রেশন সম্পূর্ণ করতে হবে)')
        # রেফারেন্স ২: টপ ম্যাচার হয়েছে এমন টিম-মেম্বার
        ref2_m = engine.m.get(top_matcher_ref)
        if ref2_m is None:
            raise ValueError('এই টপ ম্যাচার টিম-মেম্বার পাওয়া যায়নি')
        if 'TM' not in ref2_m.done:
            raise ValueError('এই সদস্য টপ ম্যাচার না')
        if ref2_m.reg is None or not ref2_m.reg.get('thana'):
            raise ValueError('টপ ম্যাচারের থানা পাওয়া যায়নি (আগে তার রেজিস্ট্রেশন সম্পূর্ণ করতে হবে)')
        # দুই রেফারেন্সেরই থানা রাইডারের নিজের থানার সাথে মিলতে হবে
        if ref1_m.reg['thana'] != thana:
            raise ValueError('দোকানের রেফারেল-টিম-মেম্বার তোমার থানার না')
        if ref2_m.reg['thana'] != thana:
            raise ValueError('টপ ম্যাচার তোমার থানার না')
        self.riders[rid] = Rider(id=rid, name=name, phone=phone, nid=nid, division=division, district=district,
                                  upazila=upazila, thana=thana, present_address=present_address, account=account,
                                  guarantor_name=guarantor_name, guarantor_nid=guarantor_nid,
                                  guarantor_phone=guarantor_phone, shop_ref=shop_ref, top_matcher_ref=top_matcher_ref,
                                  vehicle=vehicle, license_no=license_no, nid_photo=nid_photo,
                                  selfie_photo=selfie_photo, agreement_accepted=agreement_accepted)

    def approve_rider(self, rid, by, day, reason=''):
        r = self.riders.get(rid)
        if r is None:
            raise ValueError('এই রাইডার পাওয়া যায়নি')
        r.approved = True
        r.note = f'{by}: {reason}' if reason else r.note
        self.notify_rider(rid, 'rider_approved', 'অভিনন্দন! তোমার রাইডার আবেদন অনুমোদিত হয়েছে — এখন থেকে ডেলিভারি নিতে পারবে।', day)

    def set_rider_duty(self, rid, on_duty):
        """রাইডার নিজে 'আজ ডিউটিতে আছি/নাই' টগল করে — বন্ধ থাকলে নতুন অর্ডার তার কাছে বরাদ্দ হবে না।"""
        r = self.riders.get(rid)
        if r is None:
            raise ValueError('এই রাইডার পাওয়া যায়নি')
        r.on_duty = bool(on_duty)

    # ---------- রাইডার ডেলিভারি চার্জ: দূরত্ব (settings.delivery_tiers) + ওজন + সাইজ ----------
    _SIZE_RANK = {'small': 0, 'medium': 1, 'large': 2, 'xlarge': 3}

    def rider_delivery_charge(self, settings, km, items):
        """items: [(weight_kg অথবা None, size, qty), ...] — পুরো অর্ডারের সব আইটেম।
        রিটার্ন করে dict(total, rider_share, company_share, km, weight_kg, size); দূরত্ব/ওজন/সাইজ
        সীমার বাইরে হলে ValueError (ডেলিভারি সার্ভিস নেই)।"""
        total, rider_share, company_share = settings.delivery_charge_for(km)
        total_weight = D(0)
        max_size = 'small'
        for weight_kg, size, qty in items:
            if weight_kg:
                total_weight += D(str(weight_kg)) * qty
            if self._SIZE_RANK.get(size, 0) > self._SIZE_RANK.get(max_size, 0):
                max_size = size
        if max_size == 'xlarge':
            raise ValueError('এত বড় প্রোডাক্ট রাইডার ডেলিভারি দিতে পারবে না')
        max_w = D(str(settings.val['rider_max_weight_kg']))
        if total_weight > max_w:
            raise ValueError(f'মোট ওজন {total_weight} কেজি — রাইডার সর্বোচ্চ {max_w} কেজি পর্যন্ত নেয়')
        free_kg = D(str(settings.val['rider_weight_free_kg']))
        extra_kg = max(D(0), total_weight - free_kg)
        weight_extra = extra_kg * D(str(settings.val['rider_weight_extra_per_kg']))
        size_fee = D(0)
        if max_size == 'medium':
            size_fee = D(str(settings.val['rider_size_medium_fee']))
        elif max_size == 'large':
            size_fee = D(str(settings.val['rider_size_large_fee']))
        # ওজন ও সাইজের বাড়তি অংশ পুরোটাই রাইডারের — ভারী/বড় জিনিস বহনের বাড়তি কষ্ট তারই
        total += weight_extra + size_fee
        rider_share += weight_extra + size_fee
        company_share = total - rider_share
        return dict(total=total, rider_share=rider_share, company_share=company_share, km=D(str(km)),
                    weight_kg=total_weight, size=max_size)

    # ---------- রাইডার-ডেলিভারি অর্ডার: pending_shop → ready_for_pickup → picked_up → delivered ----------
    def create_delivery_order(self, engine, settings, oid, sid, items_in, buyer_thana, buyer_address, km, now,
                               buyer=None, buyer_name=None, buyer_phone=None):
        """items_in: [(pid, qty), ...]। শুধু অ্যাক্টিভ (রেজিস্ট্রেশন সম্পূর্ণ) মেম্বারই রাইডার-ডেলিভারি অর্ডার
        করতে পারবে — buyer (মেম্বার আইডি) বাধ্যতামূলক, কারণ ওটিপি-ভিত্তিক ডেলিভারি-নিশ্চিত তার নোটিফিকেশন
        বারেই যায়। [ভবিষ্যতে এসএমএস-সার্ভিস চালু হলে বাবুর সাথে আলোচনা করে অ্যাপ-সদস্য নয় এমন ফোন-অর্ডার
        (buyer_name+buyer_phone) আবার চালু করা যেতে পারে — এখন নয়।] সিস্টেম নিজে থেকে বুকিংয়ের থানায় এখন
        ফাঁকা থাকা অনুমোদিত রাইডার বেছে নেয় (লাইভ জিপিএস ছাড়া, থানা-ভিত্তিক)।"""
        if oid in self.delivery_orders:
            raise ValueError('এই আইডিতে অর্ডার আগেই আছে')
        shop = self.suppliers.get(sid)
        if shop is None:
            raise ValueError('এই দোকান পাওয়া যায়নি')
        if not (shop.physical and shop.approved):
            raise ValueError('শুধু অনুমোদিত ফিজিক্যাল দোকান থেকেই রাইডার-ডেলিভারি অর্ডার নেওয়া যাবে')
        if not buyer_thana:
            raise ValueError('ডেলিভারির থানা দিতে হবে')
        if not buyer_address:
            raise ValueError('ডেলিভারির ঠিকানা দিতে হবে')
        if not buyer:
            raise ValueError('শুধু অ্যাক্টিভ মেম্বাররাই এই ডেলিভারি অর্ডার করতে পারবে — মেম্বার আইডি দিতে হবে')
        if buyer not in engine.m:
            raise ValueError('এই আইডির কোনো সদস্য নেই')
        if engine.registration_status(buyer) != 'active':
            raise ValueError('শুধু অ্যাক্টিভ (রেজিস্ট্রেশন সম্পূর্ণ) মেম্বারই এই ডেলিভারি অর্ডার করতে পারবে')
        if not items_in:
            raise ValueError('অর্ডারে অন্তত একটা প্রোডাক্ট থাকতে হবে')
        items, charge_items = [], []
        product_total = D(0)
        for pid, qty in items_in:
            qty = int(qty)
            if qty <= 0:
                raise ValueError('পরিমাণ ধনাত্মক হতে হবে')
            p = self.products.get(pid)
            if p is None or p.supplier != sid:
                raise ValueError(f'{pid} প্রোডাক্ট এই দোকানে নেই')
            if not p.approved or not p.active:
                raise ValueError(f'{p.name} এখন কেনা যাচ্ছে না')
            price = p.unit_price_for(qty)
            product_total += price * qty
            items.append(dict(product=pid, name=p.name, qty=qty, price=str(price)))
            charge_items.append((p.weight_kg, p.size, qty))
        charge = self.rider_delivery_charge(settings, km, charge_items)   # সীমার বাইরে হলে এখানেই ValueError
        candidates = sorted((r for r in self.riders.values()
                              if r.approved and r.available and r.on_duty and r.thana == buyer_thana),
                             key=lambda r: r.id)
        if not candidates:
            raise ValueError('এই থানায় এখন কোনো ফাঁকা (ডিউটিতে থাকা) রাইডার নেই')
        rider = candidates[0]
        # সব যাচাই সফল হওয়ার পরেই (এরপর আর raise হওয়ার কথা না) — প্রতিটা প্রোডাক্টের জন্য সাধারণ অর্ডারের
        # মতোই পয়েন্ট/কমিশন/ভ্যাট যোগ হয় (place_order), শুধু fulfillment='rider' দিয়ে কুরিয়ার queue বাদ।
        reg = engine.m[buyer].reg or {}
        addr = dict(phone=reg.get('phone'), full=buyer_address, thana=buyer_thana, district=reg.get('district'))
        order_ids = []
        for i, (pid, qty) in enumerate(items_in):
            suboid = f'{oid}-L{i + 1}'
            self.place_order(engine, settings, suboid, buyer, pid, int(qty), now, address=addr, fulfillment='rider')
            order_ids.append(suboid)
        self.delivery_orders[oid] = DeliveryOrder(
            id=oid, shop=sid, items=items, product_total=product_total, buyer_thana=buyer_thana,
            buyer_address=buyer_address, rider=rider.id, km=charge['km'], delivery_total=charge['total'],
            delivery_rider_share=charge['rider_share'], delivery_company_share=charge['company_share'],
            buyer=buyer, buyer_name=buyer_name, buyer_phone=buyer_phone, created_at=now, order_ids=order_ids,
            rider_assigned_at=now, reassigned_from=[])
        rider.available = False
        day = now.date()
        self.notify_supplier(sid, 'delivery_order_new', f'নতুন ডেলিভারি অর্ডার এসেছে ({oid}) — প্রস্তুত করো।',
                              day, link=oid)
        self.notify_rider(rider.id, 'delivery_order_assigned',
                           f'নতুন ডেলিভারি অর্ডার ({oid}) — {shop.name} থেকে তোলার জন্য প্রস্তুত থাকো।',
                           day, link=oid)
        if buyer:
            engine.notify(buyer, 'delivery_order_placed',
                           f'তোমার অর্ডার ({oid}) দোকানে পাঠানো হয়েছে, প্রস্তুত হলে জানানো হবে।', day, link=oid)
        return self.delivery_orders[oid]

    def mark_ready_for_pickup(self, engine, oid, otp, now):
        """otp বাইরে থেকে (service.py) জেনারেট করে পাঠাতে হবে — ডিটারমিনিস্টিক রিপ্লের জন্য এখানে
        র‍্যান্ডম জেনারেট করা হয় না।"""
        o = self.delivery_orders.get(oid)
        if o is None:
            raise ValueError('এই অর্ডার পাওয়া যায়নি')
        if o.status != 'pending_shop':
            raise ValueError('এই অর্ডার এখন প্রস্তুত করার পর্যায়ে নেই')
        o.status = 'ready_for_pickup'
        o.otp = otp
        o.ready_at = now
        o.rider_assigned_at = now   # এখান থেকেই ১৫ মিনিটের পিকআপ-সময়সীমা গোনা শুরু
        day = now.date()
        self.notify_rider(o.rider, 'delivery_ready_for_pickup',
                           f'অর্ডার ({oid}) প্রস্তুত — এখন দোকানে গিয়ে নিয়ে এসো।', day, link=oid)
        if o.buyer:
            engine.notify(o.buyer, 'delivery_otp',
                           f'তোমার ডেলিভারি ওটিপি: {otp} — রাইডার এলে এটা তাকে দাও।', day, link=oid)

    def rider_pick_up(self, rid, oid, now):
        o = self.delivery_orders.get(oid)
        if o is None:
            raise ValueError('এই অর্ডার পাওয়া যায়নি')
        if o.rider != rid:
            raise ValueError('এই অর্ডার তোমার না')
        if o.status != 'ready_for_pickup':
            raise ValueError('এই অর্ডার এখন পিকআপের পর্যায়ে নেই')
        o.status = 'picked_up'

    def reassign_overdue_deliveries(self, settings, now):
        """রাইডার 'রেডি' হওয়ার পর নির্দিষ্ট সময়ের (settings['rider_pickup_timeout_minutes']) মধ্যে পিকআপ না
        করলে — ব্যস্ত/ছুটি/ইচ্ছা না থাকা যা-ই হোক — একই থানার পরের ফাঁকা-ডিউটিরত রাইডারের কাছে অর্ডারটা
        স্বয়ংক্রিয়ভাবে সরিয়ে দেওয়া হয়। কোনো বিকল্প রাইডার না পেলে বর্তমান রাইডারের কাছেই থাকে (প্রতি
        advance()-এ আবার চেষ্টা হবে)।"""
        timeout = timedelta(minutes=int(settings.val['rider_pickup_timeout_minutes']))
        for o in self.delivery_orders.values():
            if o.status != 'ready_for_pickup' or o.rider_assigned_at is None:
                continue
            if now - o.rider_assigned_at < timeout:
                continue
            old_rid = o.rider
            tried = set(o.reassigned_from or []) | {old_rid}
            candidates = sorted((r for r in self.riders.values()
                                  if r.approved and r.available and r.on_duty and r.thana == o.buyer_thana
                                  and r.id not in tried), key=lambda r: r.id)
            if not candidates:
                continue
            new_rider = candidates[0]
            old = self.riders.get(old_rid)
            if old is not None:
                old.available = True
            new_rider.available = False
            o.reassigned_from = list(tried)
            o.rider = new_rider.id
            o.rider_assigned_at = now
            day = now.date()
            self.notify_rider(old_rid, 'delivery_reassigned',
                               f'সময়মতো পিকআপ না করায় অর্ডার ({o.id}) অন্য রাইডারকে দেওয়া হয়েছে।', day, link=o.id)
            self.notify_rider(new_rider.id, 'delivery_ready_for_pickup',
                               f'অর্ডার ({o.id}) প্রস্তুত — এখন দোকানে গিয়ে নিয়ে এসো।', day, link=o.id)

    def confirm_delivery(self, rid, oid, otp_entered, now):
        o = self.delivery_orders.get(oid)
        if o is None:
            raise ValueError('এই অর্ডার পাওয়া যায়নি')
        if o.rider != rid:
            raise ValueError('এই অর্ডার তোমার না')
        if o.status != 'picked_up':
            raise ValueError('এই অর্ডার এখন ডেলিভারি-নিশ্চিতের পর্যায়ে নেই')
        if otp_entered != o.otp:
            raise ValueError('ওটিপি মিলছে না')
        o.status = 'delivered'
        o.delivered_at = now
        r = self.riders.get(rid)
        if r is not None:
            r.available = True   # এখন আবার পরের অর্ডারের জন্য ফাঁকা
        # রাইডার কাস্টমারের কাছ থেকে পুরো টাকা (প্রোডাক্টের দাম + ডেলিভারি চার্জ) নগদে নিয়েছে — নিজের
        # ডেলিভারি-ভাগ রেখে বাকিটা দৈনিক নগদ-হিসাবে কোম্পানিকে জমা দিতে হবে (দোকানদারের কমিশন-বকেয়ার মতোই)
        owed = o.product_total + o.delivery_total - o.delivery_rider_share
        key = (rid, now.date().isoformat())
        self.daily_rider_due[key] = self.daily_rider_due.get(key, D(0)) + owed

    LOW_STOCK_THRESHOLD = 3   # এর সমান বা নিচে নামলে দোকানদারকে একবার সতর্কতা যাবে (৩ ডিসেম্বর)

    def _check_low_stock(self, p, day):
        """স্টক প্রথমবার থ্রেশহোল্ডে বা নিচে নামলেই একবার নোটিফিকেশন — বারবার বিক্রি হতে থাকলেও আর না,
        যতক্ষণ না আবার থ্রেশহোল্ডের উপরে উঠে (রিস্টক) আবার নতুন করে কমে।"""
        if p.stock is None:
            return
        if p.stock <= self.LOW_STOCK_THRESHOLD:
            if not p.low_stock_notified:
                p.low_stock_notified = True
                unit_txt = f' {p.unit}' if p.unit else ''
                self.notify_supplier(p.supplier, 'low_stock',
                                      f'"{p.name}"-এর মজুদ কমে গেছে — এখন আছে {p.stock}{unit_txt}', day)
        else:
            p.low_stock_notified = False

    # ---------- দোকানদারের নোটিফিকেশন বার (engine.py-র সদস্যদের নোটিফিকেশনের মতোই, কিন্তু সাপ্লায়ারের জন্য) ----------
    def notify_supplier(self, sid, kind, text, day, link=None):
        if sid not in self.suppliers:
            return
        self._supplier_notif_seq += 1
        self.supplier_notifications.append(dict(id=f'SN{self._supplier_notif_seq}', supplier=sid, kind=kind,
                                                  text=text, day=day, read=False, link=link))

    def supplier_notifications_for(self, sid, unread_only=False):
        rows = [n for n in self.supplier_notifications if n['supplier'] == sid]
        if unread_only:
            rows = [n for n in rows if not n['read']]
        return sorted(rows, key=lambda n: int(n['id'][2:]), reverse=True)

    def mark_supplier_notification_read(self, nid, sid=None):
        for n in self.supplier_notifications:
            if n['id'] == nid:
                if sid is not None and n['supplier'] != sid:
                    raise ValueError('এই নোটিফিকেশন তোমার না')
                n['read'] = True
                return True
        return False

    def delete_supplier_notification(self, nid, sid):
        for i, n in enumerate(self.supplier_notifications):
            if n['id'] == nid:
                if n['supplier'] != sid:
                    raise ValueError('এই নোটিফিকেশন তোমার না')
                del self.supplier_notifications[i]
                return
        raise ValueError('নোটিফিকেশন পাওয়া যায়নি')

    def clear_supplier_notifications(self, sid):
        self.supplier_notifications = [n for n in self.supplier_notifications if n['supplier'] != sid]

    # ---------- রাইডারের নোটিফিকেশন বার (supplier_notifications-এর মতোই) ----------
    def notify_rider(self, rid, kind, text, day, link=None):
        if rid not in self.riders:
            return
        self._rider_notif_seq += 1
        self.rider_notifications.append(dict(id=f'RN{self._rider_notif_seq}', rider=rid, kind=kind,
                                              text=text, day=day, read=False, link=link))

    def rider_notifications_for(self, rid, unread_only=False):
        rows = [n for n in self.rider_notifications if n['rider'] == rid]
        if unread_only:
            rows = [n for n in rows if not n['read']]
        return sorted(rows, key=lambda n: int(n['id'][2:]), reverse=True)

    def mark_rider_notification_read(self, nid, rid=None):
        for n in self.rider_notifications:
            if n['id'] == nid:
                if rid is not None and n['rider'] != rid:
                    raise ValueError('এই নোটিফিকেশন তোমার না')
                n['read'] = True
                return True
        return False

    def delete_rider_notification(self, nid, rid):
        for i, n in enumerate(self.rider_notifications):
            if n['id'] == nid:
                if n['rider'] != rid:
                    raise ValueError('এই নোটিফিকেশন তোমার না')
                del self.rider_notifications[i]
                return
        raise ValueError('নোটিফিকেশন পাওয়া যায়নি')

    def clear_rider_notifications(self, rid):
        self.rider_notifications = [n for n in self.rider_notifications if n['rider'] != rid]

    # ---------- মার্জিন প্রস্তাব (ফিজিক্যাল দোকানদার জানায়, অ্যাডমিন মিলিয়ে দেখে কমিশন% ঠিক করে) ----------
    def submit_margin_proposal(self, id, sid, product, brand, margin_pct=None, cost_price=None, sale_price=None,
                                note='', now=None):
        if id in self.margin_proposals:
            raise ValueError('এই আইডিতে প্রস্তাব আগেই আছে')
        if sid not in self.suppliers:
            raise ValueError('দোকান খুঁজে পাওয়া যায়নি')
        if product not in self.products or self.products[product].supplier != sid:
            raise ValueError('এই প্রোডাক্টটা তোমার দোকানের না')
        if not brand or not brand.strip():
            raise ValueError('ব্র্যান্ডের নাম লিখতে হবে')
        if margin_pct is None:
            if cost_price is None or sale_price is None:
                raise ValueError('মার্জিন% অথবা ক্রয়মূল্য+বিক্রয়মূল্য — একটা দিতে হবে')
            cost_price = D(str(cost_price))
            sale_price = D(str(sale_price))
            if sale_price <= 0:
                raise ValueError('বিক্রয়মূল্য ধনাত্মক হতে হবে')
            if cost_price < 0 or cost_price >= sale_price:
                raise ValueError('ক্রয়মূল্য বিক্রয়মূল্যের চেয়ে কম হতে হবে')
            margin_pct = (sale_price - cost_price) / sale_price * D(100)
        else:
            margin_pct = D(str(margin_pct))
            if cost_price is not None:
                cost_price = D(str(cost_price))
            if sale_price is not None:
                sale_price = D(str(sale_price))
        if margin_pct <= 0 or margin_pct >= 100:
            raise ValueError('মার্জিন% ০ থেকে ১০০-এর মধ্যে হতে হবে')
        self.margin_proposals[id] = MarginProposal(id=id, sid=sid, product=product, brand=brand.strip(),
                                                     margin_pct=margin_pct, cost_price=cost_price,
                                                     sale_price=sale_price, note=note, submitted_at=now)
        return self.margin_proposals[id]

    def set_pickup_method(self, sid, method):
        if method not in ('drop', 'pickup'):
            raise ValueError('drop বা pickup')
        self.suppliers[sid].pickup_method = method

    def propose_commission_pct(self, sid, pct, by, reason, now):
        """১১ ডিসেম্বর: মডারেটর এখানে শুধু প্রস্তাব জমা দেয়, সরাসরি কমিশন % বসায় না — অ্যাডমিন নিজে
        ওটিপি দিয়ে চূড়ান্ত না করা পর্যন্ত এটা কার্যকর হয় না (ঘুষ খেয়ে কম কমিশন দেওয়া ঠেকানোর সুরক্ষা)।"""
        if sid not in self.suppliers:
            raise ValueError('দোকান খুঁজে পাওয়া যায়নি')
        pct = D(str(pct))
        if pct < 0 or pct > 100:
            raise ValueError('কমিশন % ০ থেকে ১০০-এর মধ্যে হতে হবে')
        self.suppliers[sid].commission_proposal = dict(pct=str(pct), by=by, reason=reason, at=now.isoformat())

    def clear_commission_proposal(self, sid):
        if sid in self.suppliers:
            self.suppliers[sid].commission_proposal = None

    # ---------- কুরিয়ার পার্টনার (ডেলিভারির জন্য, আবেদন ফর্ম → সম্মতি → অ্যাডমিন অনুমোদন) ----------
    def register_courier(self, cid, name, trade_licence=None, areas='', rate_note='', contact=None, account=None):
        if cid in self.couriers:
            raise ValueError('এই নামে কুরিয়ার পার্টনার আগেই আছে')
        if not (name and trade_licence and account):
            raise ValueError('কুরিয়ার কোম্পানির নাম, ট্রেড লাইসেন্স ও নিজের নামে হিসাব লাগবে')
        self.couriers[cid] = CourierPartner(id=cid, name=name, trade_licence=trade_licence, areas=areas,
                                             rate_note=rate_note, contact=contact, account=account)

    def give_courier_consent(self, cid):
        self.couriers[cid].consented = True

    def approve_courier(self, cid, by, reason=''):
        c = self.couriers[cid]
        if not c.consented:
            raise ValueError('আগে চুক্তিতে সম্মতি লাগবে')
        c.approved = True
        c.note = f'{by}: {reason}' if reason else c.note

    def set_primary_courier(self, cid):
        if cid is not None and (cid not in self.couriers or not self.couriers[cid].approved):
            raise ValueError('অনুমোদিত কুরিয়ার পার্টনার ছাড়া প্রাইমারি করা যাবে না')
        self.primary_courier = cid

    def assign_courier(self, oid, cid):
        if cid is not None and (cid not in self.couriers or not self.couriers[cid].approved):
            raise ValueError('অনুমোদিত কুরিয়ার পার্টনার ছাড়া অর্ডারে বসানো যাবে না')
        self.orders[oid]['courier'] = cid

    # ---------- পণ্য ----------
    PRODUCT_SIZES = ('small', 'medium', 'large', 'xlarge')

    def add_product(self, pid, sid, category, name, price, settings, no_return=None, capacity=None, image=None,
                     weight_kg=None, size='small', cost_price=None, created_at=None):
        if sid not in self.suppliers or not self.suppliers[sid].approved:
            raise ValueError('সরবরাহকারী এখনো অনুমোদিত নয়')
        if category not in settings.categories:
            raise ValueError('এই ক্যাটাগরি এখনো নেই (অ্যাডমিন অনুমোদন লাগবে)')
        if not settings.is_open(category):
            raise ValueError('এই ক্যাটাগরি এখন বন্ধ')
        price = D(str(price))
        if price <= 0:
            raise ValueError('দাম ধনাত্মক হতে হবে')
        if settings.kinds.get(category) == 'timed':
            if capacity is None:
                raise ValueError('সময়-ভিত্তিক সেবায় (হোটেল/কোর্স) ধারণক্ষমতা (কয়টা রুম/কয়জন আসন) লাগবে')
            capacity = int(capacity)
            if capacity <= 0:
                raise ValueError('ধারণক্ষমতা অন্তত ১ হতে হবে')
        else:
            capacity = None
        if size not in self.PRODUCT_SIZES:
            raise ValueError('সাইজ small/medium/large/xlarge হতে হবে')
        weight_kg = D(str(weight_kg)) if weight_kg is not None else None
        if weight_kg is not None and weight_kg < 0:
            raise ValueError('ওজন ঋণাত্মক হতে পারে না')
        cost_price = D(str(cost_price)) if cost_price not in (None, '') else None
        if cost_price is not None:
            if cost_price < 0:
                raise ValueError('ক্রয়মূল্য ঋণাত্মক হতে পারে না')
            if cost_price >= price:
                raise ValueError('ক্রয়মূল্য বিক্রয়মূল্যের চেয়ে কম হতে হবে')
        self.products[pid] = Product(id=pid, supplier=sid, category=category, name=name, price=price,
                                      no_return=no_return, capacity=capacity, image=image,
                                      weight_kg=weight_kg, size=size, cost_price=cost_price, created_at=created_at)

    def set_product_cost_price(self, pid, sid, cost_price):
        """দোকানদার নিজের ক্রয়মূল্য বসায়/বদলায় — শুধু তার নিজের "আমার হিসাব" পাতার জন্য, অ্যাডমিন
        অনুমোদনের দরকার নেই, বিক্রয়মূল্য/কমিশনেও এর কোনো প্রভাব নেই (৩ ডিসেম্বর)।"""
        if pid not in self.products:
            raise KeyError('এই প্রোডাক্ট নেই')
        p = self.products[pid]
        if p.supplier != sid:
            raise ValueError('এই প্রোডাক্টটা তোমার দোকানের না')
        if cost_price in (None, ''):
            p.cost_price = None
            return
        cost_price = D(str(cost_price))
        if cost_price < 0:
            raise ValueError('ক্রয়মূল্য ঋণাত্মক হতে পারে না')
        if cost_price >= p.price:
            raise ValueError('ক্রয়মূল্য বিক্রয়মূল্যের চেয়ে কম হতে হবে')
        p.cost_price = cost_price

    def set_product_barcode(self, pid, sid, barcode):
        """কোম্পানির নিজস্ব (ম্যানুফ্যাকচারার) বারকোড থাকা প্যাকেটজাত পণ্যে দোকানদার নিজে বারকোড-নম্বর
        বসায়/বদলায় (টাইপ করে বা ক্যামেরা-স্ক্যান করে) — অ্যাডমিন অনুমোদন লাগে না, বিক্রয়মূল্য/কমিশনে কোনো
        প্রভাব নেই (৩ ডিসেম্বর)। একবার বসালে approve_product() আর নিজে থেকে অভ্যন্তরীণ বারকোড বসায় না।
        একই বারকোড এই দোকানের মধ্যেই একবার থাকতে পারে (অন্য দোকানের সাথে সংঘর্ষ হয় না — দোকান-স্কোপড চেক,
        কারণ একই ব্র্যান্ডের পণ্য ভিন্ন দোকান নিজের দামে/কমিশনে আলাদা এন্ট্রি হিসেবে বিক্রি করে)।"""
        if pid not in self.products:
            raise KeyError('এই প্রোডাক্ট নেই')
        p = self.products[pid]
        if p.supplier != sid:
            raise ValueError('এই প্রোডাক্টটা তোমার দোকানের না')
        if barcode in (None, ''):
            p.barcode = None
            return
        barcode = barcode.strip()
        if not barcode.isdigit() or not (8 <= len(barcode) <= 14):
            raise ValueError('বারকোড শুধু সংখ্যা হতে হবে, ৮ থেকে ১৪ অঙ্কের মধ্যে')
        dup = any(other.id != pid and other.supplier == sid and other.barcode == barcode
                  for other in self.products.values())
        if dup:
            raise ValueError('তোমার আরেকটা প্রোডাক্টে এই একই বারকোড আগে থেকেই বসানো আছে')
        p.barcode = barcode

    def find_product_by_barcode(self, sid, barcode):
        """এই দোকানের নিজের প্রোডাক্ট-তালিকায় বারকোড মিলিয়ে খোঁজে (POS স্ক্যানের জন্য) — শুধু এই sid-র
        নিজের প্রোডাক্টে, অন্য দোকানের একই বারকোডের প্রোডাক্টের সাথে কখনো মেলে না।"""
        barcode = (barcode or '').strip()
        for p in self.products.values():
            if p.supplier == sid and p.barcode == barcode and p.active and p.approved:
                return p
        return None

    # ---------- মজুদ/স্টক হিসাব (ঐচ্ছিক, ৩ ডিসেম্বর) ----------
    def set_product_stock(self, pid, sid, stock, unit=None, day=None):
        """দোকানদার নিজের প্রোডাক্টে মজুদ-সংখ্যা বসায়/বদলায় — ঐচ্ছিক, না বসালে আগের মতোই সীমাহীন।
        বসালে প্রতি বিক্রিতে (অনলাইন + দোকানে সরাসরি) কমতে থাকবে, শূন্য হয়ে গেলে আর কেনা যাবে না।
        একক (কেজি/পিস/লিটার/মিটার) শুধু দেখানোর জন্য, হিসাবে কোনো প্রভাব নেই।"""
        if pid not in self.products:
            raise KeyError('এই প্রোডাক্ট নেই')
        p = self.products[pid]
        if p.supplier != sid:
            raise ValueError('এই প্রোডাক্টটা তোমার দোকানের না')
        if stock in (None, ''):
            p.stock = None
        else:
            stock = int(stock)
            if stock < 0:
                raise ValueError('মজুদ ঋণাত্মক হতে পারে না')
            p.stock = stock
        p.unit = (unit or '').strip() or None
        if day is not None:
            if p.stock is None or p.stock > self.LOW_STOCK_THRESHOLD:
                p.low_stock_notified = False
            else:
                self._check_low_stock(p, day)

    def consume_stock(self, items, day=None):
        """items: [(pid, qty), ...] — অনলাইন অর্ডারের বাইরে (যেমন দোকানে সরাসরি POS বিক্রি, একসাথে একাধিক
        প্রোডাক্ট) আগে সবগুলোতে যথেষ্ট মজুদ আছে কিনা যাচাই করে, তারপরই সবগুলো থেকে একসাথে বিয়োগ করে —
        আংশিক বিয়োগ হয়ে মাঝপথে একটাতে আটকে গেলে যেন আগেরগুলো উল্টাতে না হয়।"""
        for pid, qty in items:
            p = self.products.get(pid)
            if p is not None and p.stock is not None and qty > p.stock:
                raise ValueError(f'"{p.name}"-এ যথেষ্ট মজুদ নেই — এখন আছে {p.stock}')
        for pid, qty in items:
            p = self.products.get(pid)
            if p is not None and p.stock is not None:
                p.stock -= qty
                if day is not None:
                    self._check_low_stock(p, day)

    # ---------- প্রিয় তালিকা (উইশলিস্ট, ৩ ডিসেম্বর) ----------
    def toggle_favorite(self, mid, pid):
        """না থাকলে যোগ করে, থাকলে বাদ দেয় — ফেরত দেয় এখন প্রিয় আছে কিনা (True/False)।"""
        if pid not in self.products:
            raise KeyError('এই প্রোডাক্ট নেই')
        favs = self.favorites.setdefault(mid, set())
        if pid in favs:
            favs.discard(pid)
            return False
        favs.add(pid)
        return True

    def favorites_for(self, mid):
        return self.favorites.get(mid, set())

    # ---------- সাম্প্রতিক দেখা প্রোডাক্ট (৩ ডিসেম্বর) ----------
    # ইভেন্ট-সোর্স করা হয় না (বারবার দেখলে ইভেন্ট-লগ অযথা বড় হয়ে যেত) — শুধু মেমোরিতে থাকে,
    # তাই সার্ভার রিস্টার্ট হলে এই তালিকা মুছে যায় (এটা মেনেই রাখা হয়েছে, বাবুর সিদ্ধান্ত অনুযায়ী)।
    RECENTLY_VIEWED_MAX = 10

    def record_view(self, mid, pid):
        if pid not in self.products:
            return
        lst = self.recently_viewed.setdefault(mid, [])
        if pid in lst:
            lst.remove(pid)
        lst.insert(0, pid)
        del lst[self.RECENTLY_VIEWED_MAX:]

    def recently_viewed_for(self, mid):
        """এখনো সক্রিয়/অনুমোদিত আছে এমন প্রোডাক্টের আইডি, সবচেয়ে সাম্প্রতিকটা আগে।"""
        lst = self.recently_viewed.get(mid, [])
        return [pid for pid in lst if (p := self.products.get(pid)) and p.active and p.approved]

    # ---------- কার্ট (একাধিক প্রোডাক্ট একসাথে, বিভিন্ন সাপ্লায়ারেরও হতে পারে) (৩ ডিসেম্বর) ----------
    # ইভেন্ট-সোর্স করা হয় না (সাধারণ শপিং-কার্টের মতোই সাময়িক ডেটা) — শুধু মেমোরিতে থাকে, সার্ভার
    # রিস্টার্ট হলে মুছে যায় (বাবুর সিদ্ধান্ত অনুযায়ী, রিসেন্টলি-ভিউডের মতোই ঠিক আছে)।
    def add_to_cart(self, mid, pid, qty=1):
        p = self.products.get(pid)
        if p is None or not p.active or not p.approved:
            raise ValueError('এই প্রোডাক্ট এখন কেনা যাচ্ছে না')
        qty = int(qty)
        if qty < 1:
            raise ValueError('পরিমাণ অন্তত ১ হতে হবে')
        lst = self.carts.setdefault(mid, [])
        for row in lst:
            if row['pid'] == pid:
                row['qty'] += qty
                return
        lst.append(dict(pid=pid, qty=qty))

    def update_cart_qty(self, mid, pid, qty):
        qty = int(qty)
        lst = self.carts.get(mid, [])
        if qty < 1:
            self.carts[mid] = [row for row in lst if row['pid'] != pid]
            return
        for row in lst:
            if row['pid'] == pid:
                row['qty'] = qty
                return

    def remove_from_cart(self, mid, pid):
        lst = self.carts.get(mid, [])
        self.carts[mid] = [row for row in lst if row['pid'] != pid]

    def clear_cart(self, mid):
        self.carts[mid] = []

    def cart_for(self, mid):
        """এখনো সক্রিয়/অনুমোদিত আছে এমন কার্ট-লাইন — {'pid','qty'}, কার্টে রাখার ক্রমেই।"""
        lst = self.carts.get(mid, [])
        return [dict(row) for row in lst if (p := self.products.get(row['pid'])) and p.active and p.approved]

    def cart_count(self, mid):
        return sum(row['qty'] for row in self.cart_for(mid))

    def set_product_cancel(self, pid, steps, by, reason=''):
        """এই নির্দিষ্ট প্রোডাক্টের (হোটেল/কোর্স) নিজস্ব বাতিল-নিয়ম — ক্যাটাগরির ডিফল্টের বদলে প্রযোজ্য হবে
        (আলাদা চুক্তি হলে)। steps একই ফরম্যাট settings.set_cancel()-এর মতো: [(ঘণ্টা, ফেরত%)]।
        খালি তালিকা (steps=[]) দিলে প্রোডাক্টের নিজস্ব নিয়ম মুছে আবার ক্যাটাগরির ডিফল্টে ফিরে যায়।"""
        if pid not in self.products:
            raise KeyError('এই প্রোডাক্ট নেই')
        if not steps:
            self.products[pid].cancel_override = None
            return
        st = sorted(((int(h), D(str(p))) for h, p in steps), key=lambda x: -x[0])
        for h, p in st:
            if h < 0 or not (D(0) <= p <= D(100)):
                raise ValueError('ঘণ্টা ০-এর ওপরে, শতাংশ ০ থেকে ১০০')
        for a, b in zip(st, st[1:]):
            if a[1] < b[1]:
                raise ValueError('দেরিতে বাতিলে বেশি ফেরত হতে পারে না')
        self.products[pid].cancel_override = st

    def approve_product(self, pid, by, reason=''):
        """নতুন প্রোডাক্ট পেন্ডিং অবস্থায় থাকে, অ্যাডমিন এটা অনুমোদন না করা পর্যন্ত কেনা যায় না।
        কোনো সুইচ দিয়ে এই ধাপ বাদ দেওয়ার সুযোগ রাখা হয়নি — সব প্রোডাক্টের জন্য বাধ্যতামূলক।
        অনুমোদনের সাথে সাথেই, এই প্রোডাক্টের এখনো কোনো বারকোড না থাকলে (কোম্পানির বারকোড লিংক করা না থাকলে),
        একটা নতুন নিজস্ব বারকোড বসিয়ে দেওয়া হয় — যাতে দোকানদার সাথে সাথে লেবেল প্রিন্ট করতে পারে (৩ ডিসেম্বর)।"""
        if pid not in self.products:
            raise KeyError('এই প্রোডাক্ট নেই')
        self.products[pid].approved = True
        self.product_notes[pid] = f'{by}: {reason}' if reason else ''
        if not self.products[pid].barcode:
            self.products[pid].barcode = self._next_internal_barcode()

    def _next_internal_barcode(self):
        """অভ্যন্তরীণ ব্যবহারের জন্য আন্তর্জাতিকভাবে সংরক্ষিত EAN-13 রেঞ্জ (প্রিফিক্স '20') থেকে একটা নতুন,
        কখনো-না-দেওয়া বারকোড নম্বর বানিয়ে দেয়: '20' + ক্রমিক কাউন্টার (১০ অঙ্কে, শূন্য দিয়ে পূর্ণ) = ১২ অঙ্ক,
        শেষে EAN-13-এর নিয়ম অনুযায়ী ১৩তম চেক-অঙ্ক যোগ হয়।"""
        self._barcode_seq += 1
        body = f'20{self._barcode_seq:010d}'
        return body + ean13_check_digit(body)

    def set_price(self, pid, price, by, reason=''):
        """অ্যাডমিন সরাসরি প্রোডাক্টের দাম বসাতে/বদলাতে পারে — যেমন সরবরাহকারীর সাথে আলাদা রেট চুক্তি হলে
        (সরবরাহকারীর দেওয়া দামের বদলে অ্যাডমিনের ঠিক করা দাম কার্যকর হবে)।"""
        if pid not in self.products:
            raise KeyError('এই প্রোডাক্ট নেই')
        price = D(str(price))
        if price <= 0:
            raise ValueError('দাম ধনাত্মক হতে হবে')
        p = self.products[pid]
        for q, pr in p.tiers:
            if pr > price:
                raise ValueError('নতুন দাম বিদ্যমান পাইকারি-ধাপের দামের চেয়ে কম হয়ে যাচ্ছে — আগে ধাপগুলো ঠিক করো')
        old = p.price
        p.price = price
        note = f'{by}: দাম ৳{old} থেকে ৳{price}'
        if reason:
            note += f' — {reason}'
        self.product_notes[pid] = note

    def set_supplier_type(self, sid, supplier_type, by, reason=''):
        """অ্যাডমিন সরবরাহকারীর কাগজপত্র/ব্যবসার আকার দেখে 'রিটেইল' বা 'হোলসেলার' ঠিক করে —
        সরবরাহকারী নিজে এটা দাবি করে ঠিক করতে পারে না, শুধু অ্যাডমিন।"""
        if sid not in self.suppliers:
            raise KeyError('এই সরবরাহকারী নেই')
        if supplier_type not in ('retail', 'wholesale'):
            raise ValueError("ধরন 'retail' অথবা 'wholesale' হতে হবে")
        self.suppliers[sid].supplier_type = supplier_type
        note = f'{by}: সরবরাহকারীর ধরন {"হোলসেলার" if supplier_type == "wholesale" else "রিটেইল"} করা হয়েছে'
        if reason:
            note += f' — {reason}'
        self.suppliers[sid].note = note

    # ---------- ফিজিক্যাল পার্টনারের সেটলমেন্ট মোড (দৈনিক বকেয়া | টপ-আপ | গেটওয়ে) ----------
    def set_settlement_mode(self, sid, mode, settings):
        """অ্যাডমিন ঠিক করে দেয় পার্টনার কোন মোডে টাকা মেটাবে — যে মোডটা তখন settings-এ চালু আছে,
        শুধু সেটাই বেছে নেওয়া যাবে (বন্ধ থাকা মোডে কাউকে সরানো যাবে না)।"""
        sup = self.suppliers.get(sid)
        if sup is None:
            raise KeyError('এই পার্টনার নেই')
        if not sup.physical:
            raise ValueError('শুধু ফিজিক্যাল পার্টনারের জন্যই সেটলমেন্ট মোড প্রযোজ্য')
        if mode not in ('daily_due', 'topup', 'gateway'):
            raise ValueError('ভুল সেটলমেন্ট মোড')
        if mode == 'topup' and not settings.val['shop_topup_enabled']:
            raise ValueError('টপ-আপ সিস্টেম এখনো চালু করা হয়নি (অ্যাডমিন সেটিংসে সুইচ অন করতে হবে আগে)')
        if mode == 'gateway' and not settings.val['gateway_payment_enabled']:
            raise ValueError('পেমেন্ট গেটওয়ে এখনো চালু/সংযুক্ত করা হয়নি')
        sup.settlement_mode = mode

    POINT_VALUE_TAKA = D(30)   # ১ পয়েন্ট = ৳৩০ — পুরো সিস্টেমের স্থির হার, কমিশন হিসাবের জন্য ভেতরে ভেতরে এখনও লাগে
                                # (settings.points_for), কিন্তু টপ-আপ ব্যালেন্স/লেনদেন এখন সরাসরি টাকায় (২ ডিসেম্বর)

    def topup_add(self, sid, amount_taka, now, note=''):
        """পার্টনার বিকাশ/ব্যাংকে রিচার্জের টাকা পাঠালে, অ্যাডমিন যাচাই করে এটা ডেকে ব্যালেন্সে যোগ করবেন
        (এখন সম্পূর্ণ ম্যানুয়াল — gateway_payment_enabled চালু হলে ভবিষ্যতে স্বয়ংক্রিয় করা যাবে)। টাকাই সরাসরি
        ব্যালেন্সে যোগ হয়, কোনো রূপান্তর নেই (২ ডিসেম্বর সিদ্ধান্ত: দোকানদার টাকায়ই দেখবে, পয়েন্টে না)।"""
        sup = self.suppliers.get(sid)
        if sup is None:
            raise KeyError('এই পার্টনার নেই')
        amount_taka = D(str(amount_taka))
        if amount_taka <= 0:
            raise ValueError('টপ-আপের টাকা ধনাত্মক হতে হবে')
        sup.topup_balance += amount_taka
        self.topup_log.append(dict(shop=sid, kind='recharge', amount_taka=amount_taka,
                                    balance_after=sup.topup_balance, at=now, note=note, sale_id=None,
                                    category=None, commission=None, vat=None, pct=None))
        return sup.topup_balance

    def topup_balance_of(self, sid):
        sup = self.suppliers.get(sid)
        return sup.topup_balance if sup else D(0)

    def topup_deduct_for_sale(self, sid, due_taka, sale_id, category, commission, vat, pct, now):
        """instore.confirm()-এ টপ-আপ ব্যালেন্স থেকে কমিশন+ভ্যাটের টাকা সরাসরি কেটে নেয় (২ ডিসেম্বর: টাকায়,
        কোনো পয়েন্ট-রূপান্তর নেই)। দোকানদারের নিজের স্ক্রিনে এখন প্রোডাক্ট/ক্যাটাগরি, বিক্রির টাকা, এই ক্যাটাগরির
        কমিশন %, আর কাটা টাকা — সবই একসাথে দেখানো হয় (আগে গোপন রাখা হতো, এখন থেকে খোলাখুলি — এতে শুধু
        প্রতি-ক্যাটাগরি কমিশন-রেট প্রকাশ পায়, ভেতরের MLM পয়েন্ট-বিভাজন না)।"""
        sup = self.suppliers[sid]
        due_taka = D(str(due_taka))
        sup.topup_balance -= due_taka
        self.topup_log.append(dict(shop=sid, kind='sale', amount_taka=due_taka,
                                    balance_after=sup.topup_balance, at=now, note='', sale_id=sale_id,
                                    category=category, commission=commission, vat=vat, pct=pct))
        return due_taka

    def topup_credit_refund(self, sid, due_taka, sale_id, now):
        """রিফান্ডে ঠিক যে টাকা কাটা হয়েছিল, সেটাই আবার ফিরিয়ে দেওয়া হয়।"""
        sup = self.suppliers[sid]
        due_taka = D(str(due_taka))
        sup.topup_balance += due_taka
        self.topup_log.append(dict(shop=sid, kind='refund', amount_taka=due_taka,
                                    balance_after=sup.topup_balance, at=now, note='', sale_id=sale_id,
                                    category=None, commission=None, vat=None, pct=None))

    def topup_ledger(self, sid):
        """এই পার্টনারের টপ-আপ লেনদেনের পুরো ইতিহাস (রিচার্জ/বিক্রি-কর্তন/ফেরত), সময়ক্রম অনুযায়ী।"""
        return [e for e in self.topup_log if e['shop'] == sid]

    # ---------- সাপ্লায়ার রেফারেল কমিশন (টিম মেম্বার এলাকায় সাপ্লায়ার রেজিস্টার করিয়েছে) ----------
    def set_supplier_referrer(self, sid, mid, at):
        """টিম মেম্বার (mid) এই সাপ্লায়ারকে (sid) এলাকায় গিয়ে রেজিস্টার করিয়েছে — আজ (at) থেকে
        ৩০-দিনের মেয়াদ গুনে "সাপ্লায়ার রেফারেল কমিশন" হিসাব শুরু হবে।"""
        if sid not in self.suppliers:
            raise KeyError('এই সরবরাহকারী নেই')
        s = self.suppliers[sid]
        s.referred_by = mid
        s.referral_registered_at = at
        s.referral_active = True
        s.referral_notices = set()

    def _referral_period_index(self, registered_at, at):
        """registered_at থেকে at পর্যন্ত কত নম্বর ৩০-দিনের মেয়াদে আছে (১ম মেয়াদ = ১); ক্যালেন্ডার মাস না, রোলিং ৩০ দিন।"""
        days = (at - registered_at).days
        if days < 0:
            return 0
        return days // 30 + 1

    def supplier_referral_rate(self, sid, at, settings):
        """এই মুহূর্তে (at) এই সাপ্লায়ারের বিক্রিতে টিম মেম্বার প্রতি পয়েন্টে কত টাকা কমিশন পাবে —
        ১ম মেয়াদে সর্বোচ্চ, প্রতি ৩০ দিনে একটু কমে একটা স্থায়ী সর্বনিম্ন হারে নামে। রেফারেল না থাকলে বা
        নিষ্ক্রিয় হয়ে গেলে None।"""
        s = self.suppliers.get(sid)
        if not s or not s.referred_by or not s.referral_active or not s.referral_registered_at:
            return None
        period = self._referral_period_index(s.referral_registered_at, at)
        if period < 1:
            return None
        start = D(str(settings.val['supplier_referral_start_rate']))
        decay = D(str(settings.val['supplier_referral_decay']))
        floor = D(str(settings.val['supplier_referral_floor_rate']))
        rate = start - decay * (period - 1)
        return max(floor, rate)

    def check_supplier_referral_progress(self, engine, settings, now):
        """প্রথম কিছু ৩০-দিনের মেয়াদে (supplier_referral_probation_periods) প্রতিটায় ১০/২০/৩০ দিনে
        পেস-টার্গেট (supplier_referral_monthly_target) চেক করে — কম থাকলে ১০ ও ২০ দিনে টিম মেম্বারকে
        নোটিফিকেশন, আর ৩০ দিনে টার্গেট পূরণ না হলে এই রেফারেল-সম্পর্ক (শুধু কমিশন) নিষ্ক্রিয় হয়ে যায়।
        সাপ্লায়ার নিজে প্ল্যাটফর্মে স্বাভাবিকভাবে বিক্রি চালিয়ে যেতে পারে, এতে কোনো প্রভাব পড়ে না।"""
        probation = int(settings.val['supplier_referral_probation_periods'])
        target = D(str(settings.val['supplier_referral_monthly_target']))
        for sid, s in self.suppliers.items():
            if not s.referred_by or not s.referral_active or not s.referral_registered_at:
                continue
            period = self._referral_period_index(s.referral_registered_at, now)
            if period < 1 or period > probation:
                continue
            period_start = s.referral_registered_at + timedelta(days=30 * (period - 1))
            period_end = period_start + timedelta(days=30)
            day_in_period = (now - period_start).days + 1
            if day_in_period < 1:
                continue
            sold = sum((o['points'] for o in self.orders.values()
                        if o['supplier'] == sid and not o['refunded']
                        and period_start <= o['at'] < period_end), D(0))
            for checkpoint in (10, 20, 30):
                key = (period, checkpoint)
                if day_in_period >= checkpoint and key not in s.referral_notices:
                    s.referral_notices.add(key)
                    expected = target * checkpoint / D(30)
                    if sold < expected:
                        if checkpoint < 30:
                            engine.notify(s.referred_by, 'supplier_referral_warning',
                                          f'{sid}-এর এই মেয়াদে {checkpoint} দিনে লক্ষ্যমাত্রা পূরণ হয়নি, যোগাযোগ রাখো।',
                                          now.date())
                        else:
                            s.referral_active = False
                            engine.notify(s.referred_by, 'supplier_referral_stopped',
                                          f'{sid}-এর এই মেয়াদে লক্ষ্যমাত্রা পূরণ না হওয়ায় সাপ্লায়ার রেফারেল কমিশন বন্ধ হয়ে গেছে। '
                                          'দোকানের বিক্রি স্বাভাবিকভাবে চলবে।', now.date())

    def set_product_active(self, pid, active, by, reason=''):
        """প্রোডাক্ট বিক্রির জন্য খোলা/বন্ধ করা (যেমন স্টক শেষ হলে) — দাম বদলায় না, তাই সরবরাহকারী নিজেই
        এটা করতে পারে, অ্যাডমিন অনুমোদন লাগে না।"""
        if pid not in self.products:
            raise KeyError('এই প্রোডাক্ট নেই')
        self.products[pid].active = bool(active)
        note = f'{by}: প্রোডাক্ট {"চালু" if active else "বন্ধ"} করা হয়েছে'
        if reason:
            note += f' — {reason}'
        self.product_notes[pid] = note

    def set_product_image(self, pid, image, by):
        """প্রোডাক্টের ছবি বসানো/বদলানো — শুধু উপস্থাপনা, দাম বা অন্য কিছু বদলায় না, তাই সরবরাহকারী নিজেই
        যেকোনো সময় করতে পারে, অ্যাডমিন অনুমোদন লাগে না (ছবি পরিষ্কার কিনা অ্যাডমিন প্রোডাক্ট অনুমোদনের সময় দেখে নেয়)।"""
        if pid not in self.products:
            raise KeyError('এই প্রোডাক্ট নেই')
        self.products[pid].image = image

    def set_shop_photo(self, sid, photo, by):
        """দোকানের নিজের পরিচিতি-ছবি বসানো/বদলানো (৩ ডিসেম্বর) — শুধু উপস্থাপনা, তাই সরবরাহকারী
        নিজেই যেকোনো সময় করতে পারে, অ্যাডমিন অনুমোদন লাগে না।"""
        if sid not in self.suppliers:
            raise KeyError('এই সরবরাহকারী নেই')
        self.suppliers[sid].shop_photo = photo

    def set_shop_video(self, sid, video, by):
        """দোকানের নিজের পরিচিতি-ভিডিও বসানো/বদলানো (৩ ডিসেম্বর) — ছবির মতোই, শুধু উপস্থাপনা।"""
        if sid not in self.suppliers:
            raise KeyError('এই সরবরাহকারী নেই')
        self.suppliers[sid].shop_video = video

    def request_price_change(self, rid, pid, new_price, by, reason=''):
        """সরবরাহকারী দাম বদলের অনুরোধ পাঠায় — অ্যাডমিন অনুমোদন না দেওয়া পর্যন্ত আসল দাম বদলায় না
        (কাস্টমারের কাছ থেকে নিজে থেকে বেশি দাম নেওয়ার সুযোগ ঠেকাতে)।"""
        if pid not in self.products:
            raise KeyError('এই প্রোডাক্ট নেই')
        new_price = D(str(new_price))
        if new_price <= 0:
            raise ValueError('দাম ধনাত্মক হতে হবে')
        self.price_requests[rid] = dict(id=rid, pid=pid, new_price=new_price, reason=reason, by=by,
                                         status='pending', decided_by=None, decided_reason='')

    def decide_price_change(self, rid, approve, by, reason=''):
        """অ্যাডমিন দাম বদলের অনুরোধ অনুমোদন বা বাতিল করে। অনুমোদন করলে set_price() দিয়ে আসল দাম বদলায়।"""
        if rid not in self.price_requests:
            raise KeyError('এই অনুরোধ নেই')
        req = self.price_requests[rid]
        if req['status'] != 'pending':
            raise ValueError('এই অনুরোধ আগেই সিদ্ধান্ত হয়ে গেছে')
        if approve:
            self.set_price(req['pid'], req['new_price'], by, reason=reason or req['reason'])
            req['status'] = 'approved'
        else:
            req['status'] = 'rejected'
        req['decided_by'] = by
        req['decided_reason'] = reason

    def set_price_tiers(self, pid, tiers):
        """পাইকারি দামের ধাপ (আলিবাবা-স্টাইল): tiers = [(ন্যূনতম পরিমাণ, প্রতি পিস দাম), ...]।
        বেশি পরিমাণে অবশ্যই কম বা সমান দাম হতে হবে, মূল দামের (১ পিসের) বেশি কখনো না।"""
        p = self.products[pid]
        clean = sorted(((int(q), D(str(pr))) for q, pr in tiers), key=lambda t: t[0])
        for q, pr in clean:
            if q < 1:
                raise ValueError('ন্যূনতম পরিমাণ অন্তত ১ হতে হবে')
            if pr <= 0:
                raise ValueError('দাম ধনাত্মক হতে হবে')
            if pr > p.price:
                raise ValueError('বেশি পরিমাণের দাম ১ পিসের দামের চেয়ে বেশি হতে পারে না')
        for a, b in zip(clean, clean[1:]):
            if b[1] > a[1]:
                raise ValueError('পরিমাণ বাড়লে দাম আরও কমতে হবে, বাড়তে পারে না')
        p.tiers = clean

    # ---------- কাস্টমার কয়েন (দারাজ-স্টাইল লয়্যালটি, এমএলএম পয়েন্ট থেকে সম্পূর্ণ আলাদা) ----------
    # কাস্টমার শুধু "কয়েন" দেখে, পয়েন্ট কখনো না — ১০০ কয়েন = ১ টাকা, ভেতরে টাকা হিসেবেই জমা থাকে।
    def award_coins(self, mid, amount, at, expiry, kind='purchase', oid=None):
        """at: কখন দেওয়া হলো (datetime), expiry: কতক্ষণ পর মেয়াদ ফুরাবে (timedelta)।
        oid দেওয়া থাকলে (কেনাকাটা/রেফারকারী কয়েন) অর্ডার বাতিল হলে এই ব্যাচ খুঁজে বাতিল করা যায়।"""
        if amount is None or amount <= 0:
            return
        self.coin_wallets.setdefault(mid, []).append(
            dict(amount=amount, remaining=amount, earned_at=at, expires_at=at + expiry, kind=kind, oid=oid))

    def coin_balance(self, mid, at):
        """মেয়াদ-না-ফুরানো কয়েনের মোট পরিমাণ (টাকায়), at সময় অনুযায়ী।"""
        return sum((b['remaining'] for b in self.coin_wallets.get(mid, []) if b['expires_at'] >= at), D(0))

    def voucher_balance(self, mid, at):
        """রেফারেল স্বাগত ভাউচার (kind='referral') বাবদ এখনো ব্যবহারযোগ্য কয়েন (টাকায়) —
        সাধারণ কেনাকাটা-কয়েন থেকে আলাদা করে দেখানো, যাতে চেকআউটে আলাদা 'ভাউচার' হিসেবে দেখানো যায়।"""
        return sum((b['remaining'] for b in self.coin_wallets.get(mid, [])
                     if b['kind'] == 'referral' and b['expires_at'] >= at), D(0))

    def redeem_coins(self, mid, amount, at):
        """বিল মেটাতে কয়েন খরচ — যে ব্যাচের মেয়াদ আগে ফুরাবে সেটা থেকে আগে কাটা হয়।"""
        if amount is None or amount <= 0:
            return D(0)
        if amount > self.coin_balance(mid, at):
            raise ValueError('পর্যাপ্ত কয়েন নেই')
        left = amount
        for b in sorted(self.coin_wallets.get(mid, []), key=lambda x: x['expires_at']):
            if left <= 0:
                break
            if b['expires_at'] < at or b['remaining'] <= 0:
                continue
            take = min(b['remaining'], left)
            b['remaining'] -= take
            left -= take
        return amount

    def visit_checkin(self, mid, settings, now, engine):
        """কাস্টমার অ্যাপে এসে (দিনে সীমিত বার) ছোট কয়েন পায় — কেনাকাটার সাথে সম্পর্কহীন,
        কোম্পানির জমা হওয়া এনগেজমেন্ট-কয়েন তহবিল (engagement_coin_pool) থেকে, সরাসরি বিজ্ঞাপন/মার্কেটিং খরচ।
        মেয়াদ কম (ঘণ্টায়), রোজ আসতে উৎসাহ দিতে। শুধু সাধারণ (নন-মেম্বার) কাস্টমারদের জন্য — অ্যাক্টিভ
        সদস্যরা এমনিতেই পয়েন্ট/কমিশনের আলাদা সিস্টেমে আছে, তাই কয়েন পায় না।"""
        if engine.registration_status(mid) == 'active':
            raise ValueError('এই সুবিধা শুধু সাধারণ কাস্টমারদের জন্য, সদস্যদের জন্য না')
        today = now.date()
        count = self.coin_visits.setdefault(mid, {}).get(today, 0)
        max_per_day = int(settings.val['coin_visit_max_per_day'])
        if count >= max_per_day:
            raise ValueError('আজকের ভিজিট-কয়েনের সুযোগ শেষ')
        amount_coins = int(settings.val['coin_visit_amount'])
        cap_coins = int(settings.val['coin_daily_cap'])
        if count * amount_coins + amount_coins > cap_coins:
            raise ValueError('আজকের কয়েনের সর্বোচ্চ সীমা শেষ')
        self.coin_visits[mid][today] = count + 1
        amount_taka = D(amount_coins) / D(100)
        expiry = timedelta(hours=int(settings.val['coin_engagement_expiry_hours']))
        self.award_coins(mid, amount_taka, now, expiry, kind='engagement')
        return amount_coins

    def coin_wallet_summary(self, mid, at):
        """প্রোফাইল পাতায় দেখানোর জন্য: মোট ব্যালেন্স (কয়েনে) আর সবচেয়ে আগে মেয়াদ শেষ হওয়া ব্যাচ।"""
        balance_taka = self.coin_balance(mid, at)
        active = [b for b in self.coin_wallets.get(mid, []) if b['remaining'] > 0 and b['expires_at'] >= at]
        soonest = min(active, key=lambda b: b['expires_at']) if active else None
        return dict(
            balance_coins=int((balance_taka * 100).to_integral_value()),
            soonest_coins=int((soonest['remaining'] * 100).to_integral_value()) if soonest else 0,
            soonest_expires_at=soonest['expires_at'] if soonest else None,
        )

    def coin_checkin_status(self, mid, settings, now):
        """আজকে কতবার ভিজিট-কয়েন নেওয়া হয়েছে, আর আরেকবার নেওয়া এখনো সম্ভব কিনা।"""
        today = now.date()
        count = self.coin_visits.get(mid, {}).get(today, 0)
        max_per_day = int(settings.val['coin_visit_max_per_day'])
        amount = int(settings.val['coin_visit_amount'])
        cap = int(settings.val['coin_daily_cap'])
        can = count < max_per_day and (count * amount + amount) <= cap
        return dict(count=count, max_per_day=max_per_day, amount=amount, can_checkin=can)

    # ---------- রিভিউ/কমেন্ট (শুধু যে কিনেছে সে দিতে পারবে — সত্য রিভিউ নিশ্চিত করতে) ----------
    _CONTACT_DIGIT_RUN = re.compile(r'(?:\d[\s\-.]?){7,}')
    _CONTACT_KEYWORDS = re.compile(
        r'facebook|ফেসবুক|fb\.com|m\.me|হোয়াটসঅ্যাপ|whatsapp|wa\.me|ইমো\b|\bimo\b|ভাইবার|viber|'
        r'টেলিগ্রাম|telegram|মেসেঞ্জার|messenger|instagram|ইনস্টাগ্রাম|https?://|www\.|\.com\b|\.net\b|\.bd\b',
        re.IGNORECASE)

    @classmethod
    def _has_contact_info(cls, text):
        """রিভিউ/কমেন্ট/রিপ্লাইয়ের লেখায় ফোন নম্বর বা সামাজিক যোগাযোগের হদিস আছে কিনা — কাস্টমার-সাপ্লায়ার
        সরাসরি যোগাযোগ করে প্ল্যাটফর্মের বাইরে ডিল করার (কমিশন ফাঁকি) ঝুঁকি ঠেকাতে। বার্তাটা ইচ্ছাকৃতভাবে
        অস্পষ্ট রাখা হয় (ঠিক কী ধরনের তথ্য আটকানো হচ্ছে তা বলা হয় না), যাতে কেউ এখান থেকে ফাঁক খোঁজার
        আইডিয়া না পায়।"""
        if not text:
            return False
        return bool(cls._CONTACT_DIGIT_RUN.search(text) or cls._CONTACT_KEYWORDS.search(text))

    def _has_purchased(self, pid, mid):
        """এই কাস্টমার এই প্রোডাক্টটা সত্যিই কিনেছে/বুক করেছে কিনা — সাধারণ প্রোডাক্ট অর্ডারের খাতায়
        (self.orders), আর হোটেল/কোর্সের মতো সময়-ভিত্তিক সেবা হলে বুকিংয়ের খাতায় (self.bookings) খুঁজে।
        রিভিউ দেওয়ার আগে যাচাই।"""
        return (any(o['product'] == pid and o['buyer'] == mid for o in self.orders.values())
                or any(b['product'] == pid and b['buyer'] == mid for b in self.bookings.values()))

    # ---------- কাস্টমার-সাপ্লায়ার সরাসরি চ্যাট (আলিবাবা-স্টাইল, ৩ ডিসেম্বর) ----------
    # প্রতিটা (কাস্টমার, সাপ্লায়ার) জোড়ার জন্য একটাই চলমান থ্রেড। রিভিউর মতোই একই কন্টাক্ট-ইনফো
    # ফিল্টার ব্যবহার হয় (_has_contact_info), যাতে কেউ প্ল্যাটফর্মের বাইরে গিয়ে ডিল করতে না পারে।
    # অ্যাডমিন সব থ্রেড পড়তে পারে (নজরদারির জন্য) কিন্তু নিজে লেখে না — এটা শুধু কাস্টমার-সাপ্লায়ারের কথোপকথন।
    def _clean_chat_text(self, text):
        text = (text or '').strip()
        if not text:
            raise ValueError('বার্তা লিখতে হবে')
        if len(text) > 2000:
            raise ValueError('বার্তা অনেক বড়, একটু ছোট করো')
        if self._has_contact_info(text):
            raise ValueError('এই বার্তাটা পাঠানো যাচ্ছে না, আবার লেখো।')
        return text

    def customer_message_supplier(self, mid, sid, text, now):
        sup = self.suppliers.get(sid)
        if sup is None or not sup.approved:
            raise ValueError('এই সরবরাহকারী নেই')
        text = self._clean_chat_text(text)
        key = (mid, sid)
        self.product_chats.setdefault(key, []).append(dict(sender='customer', text=text, at=now))

    def supplier_reply_to_customer(self, sid, mid, text, now):
        key = (mid, sid)
        if key not in self.product_chats:
            raise ValueError('এই কথোপকথন পাওয়া যায়নি')
        text = self._clean_chat_text(text)
        self.product_chats[key].append(dict(sender='supplier', text=text, at=now))

    def chat_thread(self, mid, sid):
        return self.product_chats.get((mid, sid), [])

    def supplier_chat_threads(self, sid):
        """এই সরবরাহকারীর সব কাস্টমার-কথোপকথন, সাম্প্রতিক আগে।"""
        rows = [dict(mid=m, messages=msgs, last_at=msgs[-1]['at'])
                for (m, s), msgs in self.product_chats.items() if s == sid and msgs]
        return sorted(rows, key=lambda r: r['last_at'], reverse=True)

    def customer_chat_threads(self, mid):
        """এই কাস্টমারের সব সাপ্লায়ার-কথোপকথন, সাম্প্রতিক আগে।"""
        rows = [dict(sid=s, messages=msgs, last_at=msgs[-1]['at'])
                for (m, s), msgs in self.product_chats.items() if m == mid and msgs]
        return sorted(rows, key=lambda r: r['last_at'], reverse=True)

    def all_product_chats(self):
        """অ্যাডমিনের নজরদারির জন্য — সব কাস্টমার-সাপ্লায়ার থ্রেড, সাম্প্রতিক আগে (শুধু পড়ার জন্য)।"""
        rows = [dict(mid=m, sid=s, messages=msgs, last_at=msgs[-1]['at'])
                for (m, s), msgs in self.product_chats.items() if msgs]
        return sorted(rows, key=lambda r: r['last_at'], reverse=True)

    def _engagement_coins_today(self, mid, today):
        """আজকে এই কাস্টমার মোট কত এনগেজমেন্ট-কয়েন (ভিজিট+রিভিউ+ব্রাউজ মিলিয়ে) পেয়েছে —
        দৈনিক সর্বোচ্চ সীমা (coin_daily_cap) মানা হচ্ছে কিনা যাচাই করতে।"""
        total = 0
        for b in self.coin_wallets.get(mid, []):
            if b['kind'] == 'engagement' and b['earned_at'].date() == today:
                total += int((b['amount'] * 100).to_integral_value())
        return total

    REVIEW_MAX_PHOTOS = 3

    def submit_review(self, rid, pid, mid, stars, comment, now, engine, settings, photos=None):
        """একই প্রোডাক্টে একজন কাস্টমার একবারই রিভিউ দিতে পারবে (না-মোছা থাকলে), আর শুধু যে প্রোডাক্টটা
        কিনেছে সেই দিতে পারবে (সত্য রিভিউ নিশ্চিত করতে)। review_approval_required সেটিং বন্ধ থাকলে
        সাথে সাথেই পাবলিক, চালু থাকলে অ্যাডমিন-অনুমোদনের অপেক্ষায় থাকে। রিভিউ-কয়েন প্রতি প্রোডাক্টে একবার
        (সদস্য রিভিউ দিতে পারেন কিন্তু কয়েন পান না), দৈনিক সর্বোচ্চ সীমার (coin_daily_cap) ভেতরে থেকে।
        photos: সর্বোচ্চ REVIEW_MAX_PHOTOS-টা ফাইলের নামের তালিকা (ঐচ্ছিক)। নেগেটিভ রিভিউ (স্টার
        review_negative_max_stars বা তার কম) হলে সাথে সাথেই সাপ্লায়ারকে নোটিফিকেশন যায়, শুধু হার-বেশি
        হওয়ার অপেক্ষা না করে (review_negative_flags এখনো আলাদাভাবে হার-ভিত্তিক লাল-চিহ্নের জন্য আছে)।
        rid: webapp-এ new_id('RV') দিয়ে বানানো, event-sourcing-এ অন্যান্য আইডির (oid/cid/aid) মতোই বাইরে থেকে আসে।"""
        if pid not in self.products:
            raise ValueError('পণ্য নেই')
        if not self._has_purchased(pid, mid):
            raise ValueError('এই প্রোডাক্টটা কিনলেই শুধু রিভিউ দিতে পারবেন')
        stars = int(stars)
        if not (1 <= stars <= 5):
            raise ValueError('তারা ১ থেকে ৫-এর মধ্যে হতে হবে')
        if any(r['pid'] == pid and r['mid'] == mid and not r['deleted'] for r in self.reviews.values()):
            raise ValueError('এই প্রোডাক্টে আপনি আগেই রিভিউ দিয়েছেন, এডিট করুন')
        if self._has_contact_info(comment):
            raise ValueError('এই লেখায় কিছু অংশ রাখা যাচ্ছে না, একটু বদলে আবার জমা দিন')
        photos = list(photos or [])[:self.REVIEW_MAX_PHOTOS]
        approved = not bool(settings.val['review_approval_required'])
        self.reviews[rid] = dict(id=rid, pid=pid, mid=mid, stars=stars, comment=comment or '', photos=photos,
                                  created_at=now, edited_at=None, deleted=False, approved=approved,
                                  reply=None, reply_at=None)
        p = self.products[pid]
        if stars <= int(settings.val['review_negative_max_stars']):
            self.notify_supplier(p.supplier, 'negative_review',
                                  f'{p.name}-এ {stars} তারার রিভিউ এসেছে — একটু দেখো।', now.date())
        coins = 0
        if engine.registration_status(mid) != 'active':
            today = now.date()
            amount_coins = int(settings.val['coin_review_amount'])
            cap_coins = int(settings.val['coin_daily_cap'])
            if self._engagement_coins_today(mid, today) + amount_coins <= cap_coins:
                expiry = timedelta(hours=int(settings.val['coin_engagement_expiry_hours']))
                self.award_coins(mid, D(amount_coins) / D(100), now, expiry, kind='engagement')
                coins = amount_coins
        return rid, coins

    def edit_review(self, rid, mid, stars, comment, now, photos=None):
        r = self.reviews[rid]
        if r['deleted'] or r['mid'] != mid:
            raise ValueError('এই রিভিউ সম্পাদনার অনুমতি নেই')
        stars = int(stars)
        if not (1 <= stars <= 5):
            raise ValueError('তারা ১ থেকে ৫-এর মধ্যে হতে হবে')
        if self._has_contact_info(comment):
            raise ValueError('এই লেখায় কিছু অংশ রাখা যাচ্ছে না, একটু বদলে আবার জমা দিন')
        r['stars'] = stars
        r['comment'] = comment or ''
        if photos is not None:
            r['photos'] = list(photos)[:self.REVIEW_MAX_PHOTOS]
        r['edited_at'] = now
        return r

    def delete_review(self, rid, mid=None):
        """mid দেওয়া থাকলে নিজের রিভিউ মোছা (মালিকানা যাচাই); mid=None হলে অ্যাডমিনের মোছা
        (গালিগালাজ/মিথ্যা/ক্ষতিকর রিভিউ সরানোর ক্ষমতা, অনুমোদন-ব্যবস্থা বন্ধ থাকলেও)।"""
        r = self.reviews[rid]
        if mid is not None and r['mid'] != mid:
            raise ValueError('এই রিভিউ মোছার অনুমতি নেই')
        r['deleted'] = True

    def approve_review(self, rid):
        """review_approval_required সুইচ চালু থাকলে, অ্যাডমিন একটা পেন্ডিং রিভিউ অনুমোদন করে পাবলিক করে।"""
        r = self.reviews[rid]
        r['approved'] = True

    def reply_review(self, rid, sid, text, now):
        """সাপ্লায়ার নিজের প্রোডাক্টের একটা রিভিউতে একটা রিপ্লাই দেয় (সবাই পাবলিকভাবে দেখবে) —
        প্রতি রিভিউতে একটাই রিপ্লাই, আবার কল করলে আগেরটা বদলে যায় (এডিট)।"""
        r = self.reviews[rid]
        if r['deleted']:
            raise ValueError('এই রিভিউ মুছে ফেলা হয়েছে')
        p = self.products.get(r['pid'])
        if p is None or p.supplier != sid:
            raise ValueError('এই রিভিউ তোমার প্রোডাক্টের না')
        if self._has_contact_info(text):
            raise ValueError('এই লেখায় কিছু অংশ রাখা যাচ্ছে না, একটু বদলে আবার জমা দিন')
        r['reply'] = text or ''
        r['reply_at'] = now
        return r

    def product_reviews(self, pid, include_pending=False):
        return [r for r in self.reviews.values()
                if r['pid'] == pid and not r['deleted'] and (include_pending or r.get('approved', True))]

    def supplier_rating(self, sid):
        """এই সাপ্লায়ারের সব প্রোডাক্টের সব অনুমোদিত রিভিউ মিলিয়ে সামগ্রিক গড় রেটিং (দোকান-পর্যায়ে,
        প্রোডাক্ট-ভিত্তিক গড়ের বদলে সব রিভিউ একসাথে ধরে গড় করা হয়, যাতে বেশি-রিভিউ-পাওয়া প্রোডাক্ট বেশি
        গুরুত্ব পায়) — রিটার্ন (avg_stars বা None, রিভিউ-সংখ্যা) (৩ ডিসেম্বর)।"""
        my_pids = {p.id for p in self.products.values() if p.supplier == sid}
        stars = [r['stars'] for r in self.reviews.values()
                 if r['pid'] in my_pids and not r['deleted'] and r.get('approved', True)]
        if not stars:
            return None, 0
        return round(sum(stars) / len(stars), 1), len(stars)

    def pending_reviews(self):
        """review_approval_required চালু থাকাকালীন অ্যাডমিনের অনুমোদনের অপেক্ষায় থাকা রিভিউর তালিকা।"""
        return [r for r in self.reviews.values() if not r['deleted'] and not r.get('approved', True)]

    def all_reviews(self):
        """অ্যাডমিনের "সব রিভিউ" পাতার জন্য — পাবলিক ও পেন্ডিং দুটোই, নতুন আগে, মুছে ফেলা বাদে।"""
        return sorted((r for r in self.reviews.values() if not r['deleted']),
                      key=lambda r: r['created_at'], reverse=True)

    def review_negative_flags(self, settings):
        """সাপ্লায়ারের প্রোডাক্টে নেগেটিভ রিভিউর হার বেশি হলে লাল সংকেত (supplier_reject_flags-এর ধাঁচেই,
        শুধু জানানো, শাস্তি না)। নেগেটিভ = review_negative_max_stars বা তার কম তারা।"""
        by_sup = {}
        for r in self.reviews.values():
            if r['deleted'] or r['pid'] not in self.products:
                continue
            sid = self.products[r['pid']].supplier
            d = by_sup.setdefault(sid, dict(total=0, negative=0))
            d['total'] += 1
            if r['stars'] <= int(settings.val['review_negative_max_stars']):
                d['negative'] += 1
        out = []
        min_cases = int(settings.val['review_flag_min_cases'])
        pct = int(settings.val['review_negative_flag_pct'])
        for sid, d in by_sup.items():
            if d['total'] >= min_cases and (d['negative'] * 100 / d['total']) >= pct:
                out.append(dict(type='high_negative_review_rate', supplier=sid, total=d['total'], negative=d['negative']))
        return out

    # ---------- ব্রাউজ-কয়েন (প্রোডাক্ট পেজে ন্যূনতম সময় থাকলে) ----------
    def browse_product(self, pid, mid, seconds, now, engine, settings):
        """প্রোডাক্ট পেজে অন্তত coin_browse_min_seconds সময় থাকলে ছোট কয়েন, দিনে সর্বোচ্চ
        coin_browse_max_per_day-টা আলাদা (ইউনিক) প্রোডাক্টের জন্য। ফ্রন্টএন্ড নিজে থেকেই কল করে,
        তাই সদস্য/শর্ত না মিললে চুপচাপ ০ ফেরত দেয় (visit_checkin-এর মতো এরর ছোঁড়ে না, কারণ এটা কোনো
        বাটন-ক্লিক অ্যাকশন না, ব্যাকগ্রাউন্ডে অটো-ট্রিগার)।"""
        if engine.registration_status(mid) == 'active':
            return 0
        if int(seconds) < int(settings.val['coin_browse_min_seconds']):
            return 0
        today = now.date()
        seen = self.coin_browses.setdefault(mid, {}).setdefault(today, set())
        if pid in seen:
            return 0
        if len(seen) >= int(settings.val['coin_browse_max_per_day']):
            return 0
        seen.add(pid)
        amount_coins = int(settings.val['coin_browse_amount'])
        expiry = timedelta(hours=int(settings.val['coin_engagement_expiry_hours']))
        self.award_coins(mid, D(amount_coins) / D(100), now, expiry, kind='engagement')
        return amount_coins

    def order_preview(self, settings, pid, qty, mid=None, at=None):
        """চেকআউটে অর্ডার বসানোর আগে পরিমাণ/পয়েন্ট/সর্বোচ্চ কয়েন-ছাড় দেখানোর জন্য (সাইড ইফেক্ট নেই)।
        mid/at দেওয়া থাকলে এই ক্রেতার হাতে থাকা রেফারেল স্বাগত ভাউচার (থাকলে) এই অর্ডারে কতটুকু
        প্রয়োগযোগ্য সেটাও হিসাব করে দেয় (voucher_coins), যাতে চেকআউটে ক্লিক করে প্রয়োগ করা যায়।"""
        p = self.products[pid]
        unit_price = p.unit_price_for(qty)
        total = unit_price * qty
        pts, commission = settings.points_for(total, p.category)
        max_coins_taka = pts * settings.val['office_fund']
        voucher_coins = 0
        if mid is not None:
            voucher_taka = min(self.voucher_balance(mid, at), max_coins_taka, total)
            voucher_coins = int((voucher_taka * 100).to_integral_value())
        return dict(unit_price=unit_price, total=total, pts=pts,
                     max_coins=int((max_coins_taka * 100).to_integral_value()),
                     voucher_coins=voucher_coins)

    # ---------- অর্ডার: দাম থেকে কমিশন/ভ্যাট/পয়েন্ট, engine.buy()-কে ডাকা ----------
    def place_order(self, engine, settings, oid, buyer, pid, qty, at, address=None, redeem_coins=None, sharer=None,
                     fulfillment='courier'):
        """address (ঐচ্ছিক): {'phone':, 'full':, 'thana':, 'district':} — কাস্টমারের পূর্ণ ঠিকানা/ফোন
        শুধু অর্ডারের খাতায় (ও কুরিয়ার ম্যানিফেস্টে) থাকে, সরবরাহকারীকে কখনো দেওয়া হয় না (label_for() দেখুন)।
        redeem_coins (ঐচ্ছিক, টাকায়): কাস্টমার কত টাকার কয়েন দিয়ে বিল মেটাতে চায় — কোম্পানির ঐ অর্ডারের আসল
        লাভের (office_fund ভাগ) বেশি কখনো দেওয়া হয় না, তাই এতে কোম্পানির লোকসান হতে পারে না।
        fulfillment='courier' (স্বাভাবিক অনলাইন অর্ডার, কুরিয়ার dispatch_queue-তে যায়) অথবা 'rider' (ফিজিক্যাল
        দোকান থেকে নিজস্ব রাইডার-ডেলিভারি, DeliveryOrder নিজেই পিকআপ/ডেলিভারি সামলায় — কুরিয়ার queue-তে
        দ্বিতীয়বার দেখানো হয় না, শুধু পয়েন্ট/কমিশন/ভ্যাট হিসাবটা এখান থেকেই নেওয়া হয়)।
        sharer (ঐচ্ছিক): শেয়ার-লিংক দিয়ে এলে কে শেয়ার করেছিল — ক্রেতার জীবনের প্রথম অর্ডার হলে একবারই
        রেফারকারী কয়েন-তহবিলের একটা অংশ কয়েন হিসেবে পায়।"""
        if pid not in self.products or not self.products[pid].active:
            raise ValueError('পণ্য নেই বা বন্ধ')
        if not self.products[pid].approved:
            raise ValueError('এই প্রোডাক্ট এখনো অ্যাডমিন অনুমোদন করেননি')
        p = self.products[pid]
        if p.stock is not None and qty > p.stock:
            raise ValueError(f'মজুদ যথেষ্ট নেই — এখন আছে {p.stock}')
        unit_price = p.unit_price_for(qty)
        total = unit_price * qty
        pts, commission = settings.points_for(total, p.category)

        redeem_coins = D(str(redeem_coins)) if redeem_coins else D(0)
        if redeem_coins > 0:
            if redeem_coins > total:
                raise ValueError('কয়েনে বিলের চেয়ে বেশি মেটানো যাবে না')
            safety_cap = pts * settings.val['office_fund']   # কোম্পানির আসল লাভ, এর বেশি কয়েনে দেওয়া যাবে না
            if redeem_coins > safety_cap:
                raise ValueError(f'এই অর্ডারে সর্বোচ্চ {safety_cap.quantize(D("0.01"))} টাকার কয়েন ব্যবহার করা যাবে')
            self.redeem_coins(buyer, redeem_coins, at)
        cash_due = total - redeem_coins

        vat = (commission * D(str(settings.val['vat_rate'])) / D(100))
        vat_on_supplier = vat if settings.val['vat_payer'] == 'supplier' else D(0)
        net = total - commission - vat_on_supplier
        extra_credits = []
        if pts > 0:
            rate = self.supplier_referral_rate(p.supplier, at, settings)
            if rate:
                amt = (pts * rate).quantize(D('0.0001'))
                if amt > 0:
                    extra_credits.append((self.suppliers[p.supplier].referred_by, 'supplier_referral', amt))
            engine.buy(oid, buyer, pts, at, extra_credits=extra_credits)

        # ---- কয়েন-তহবিল বিতরণ: ক্রেতার কেনাকাটার কয়েন / ভিজিট-তহবিল / রেফারকারীর কয়েন (প্রথম অর্ডারে একবার) ----
        # শুধু সাধারণ (নন-মেম্বার) ক্রেতার অর্ডারেই কয়েন-তহবিল কাজ করে; অ্যাক্টিভ সদস্যরা আলাদা
        # পয়েন্ট/কমিশন সিস্টেমে আছে বলেই তাদের অর্ডারে কয়েন-তহবিল একদমই ধরা হয় না।
        buyer_is_active_member = engine.registration_status(buyer) == 'active'
        coin_fund_total = pts * settings.val['coin_fund'] if not buyer_is_active_member else D(0)
        if coin_fund_total > 0:
            is_first_order = not any(o['buyer'] == buyer for o in self.orders.values())
            expiry = timedelta(days=int(settings.val['coin_purchase_expiry_days']))
            buyer_coin = coin_fund_total * settings.val['coin_buyer_share_pct'] / D(100)
            self.award_coins(buyer, buyer_coin, at, expiry, kind='purchase', oid=oid)
            self.engagement_coin_pool += coin_fund_total * settings.val['coin_engagement_share_pct'] / D(100)
            if sharer and is_first_order:
                # রেফারেল স্বাগত ভাউচার: শেয়ার-লিংক দিয়ে ক্রেতার জীবনের প্রথম অর্ডারে, এই ভাগটা
                # শেয়ারকারীকে না দিয়ে ক্রেতাকেই (একবারই) দেওয়া হয় — দারাজ-স্টাইল "প্রথম অর্ডার ভাউচার"।
                # মেয়াদ এনগেজমেন্ট-কয়েনের মতোই কম (৭২ ঘণ্টা), যাতে দ্রুত ব্যবহার করে।
                voucher_coin = coin_fund_total * settings.val['coin_referrer_share_pct'] / D(100)
                voucher_expiry = timedelta(hours=int(settings.val['coin_engagement_expiry_hours']))
                self.award_coins(buyer, voucher_coin, at, voucher_expiry, kind='referral', oid=oid)

        if p.stock is not None:
            p.stock -= qty
            self._check_low_stock(p, at.date())

        self.orders[oid] = dict(product=pid, supplier=p.supplier, category=p.category, buyer=buyer,
                                 qty=qty, unit_price=unit_price, price=total, commission=commission, vat=vat, net=net,
                                 points=pts, at=at, refunded=False, address=address or {},
                                 courier=self.primary_courier, coins_redeemed=redeem_coins, cash_due=cash_due,
                                 channel=(fulfillment if fulfillment != 'courier' else None))
        if settings.val['vat_payer'] == 'supplier':
            self.vat_payable.append(dict(supplier=p.supplier, oid=oid, vat=vat, day=at.date()))
        if fulfillment == 'courier':
            # সরবরাহকারীকে (কুরিয়ারসহ যে কাউকে) নতুন অর্ডারের খবর: এখন ম্যানুয়াল (queue-এ রাখা),
            # পরে Market.dispatcher = HttpCourierDispatch(...) বসালেই স্বয়ংক্রিয়ভাবে তাদের এপিআই-তে চলে যাবে।
            self.dispatch_queue.append(dict(oid=oid, supplier=p.supplier, status='pending', at=at))
            self.dispatcher.notify(p.supplier, dict(oid=oid, product=pid, qty=qty, at=at.isoformat()))
        # fulfillment='rider' হলে কুরিয়ার queue-তে ঢোকানো হয় না — DeliveryOrder (create_delivery_order)
        # নিজেই দোকান-রেডি/রাইডার-পিকআপ/ডেলিভারি-কনফার্মের পুরো চক্রটা আলাদাভাবে সামলায়।
        return self.orders[oid]

    def on_refund(self, oid):
        """engine.refund()-এর পাশাপাশি ডাকতে হবে: অর্ডার বাতিল হলে সরবরাহকারীর পাওনা/ভ্যাট থেকে বাদ,
        আর এই অর্ডার থেকে দেওয়া কয়েন (ক্রেতার/রেফারকারীর, যতটুকু এখনো খরচ হয়নি) বাতিল, আর কয়েন দিয়ে
        মেটানো অংশ থাকলে সেটা আবার ব্যবহারযোগ্য করে ফেরত — যাতে কিনে-বাতিল-করে কয়েন বানানো না যায়।"""
        if oid in self.orders:
            o = self.orders[oid]
            o['refunded'] = True
            if o.get('product'):
                p = self.products.get(o['product'])
                if p is not None and p.stock is not None:
                    p.stock += o['qty']
                    if p.stock > self.LOW_STOCK_THRESHOLD:
                        p.low_stock_notified = False
            self.vat_payable = [v for v in self.vat_payable if v['oid'] != oid]
            for q in self.dispatch_queue:
                if q['oid'] == oid and q['status'] in ('pending', 'ready', 'picked_up'):
                    q['status'] = 'cancelled'
            for wallet in self.coin_wallets.values():
                for b in wallet:
                    if b.get('oid') == oid:
                        b['remaining'] = D(0)
            redeemed = o.get('coins_redeemed') or D(0)
            if redeemed > 0:
                self.award_coins(o['buyer'], redeemed, o['at'], timedelta(days=COIN_REFUND_RESTORE_DAYS), kind='purchase')

    # ---------- সরবরাহকারীর 'নতুন বুকিং/অর্ডার' তালিকা (সহজ/ম্যানুয়াল উপায়) ----------
    # ধাপগুলো: pending (অর্ডার হয়েছে) -> ready (সরবরাহকারী 'রেডি টু শিপ' বলেছে)
    #         -> picked_up (সরবরাহকারী বলেছে কুরিয়ার নিয়ে গেছে) -> dispatched (অ্যাডমিন নিশ্চিত করেছে কাস্টমার পেয়ে গেছে)
    NOT_YET_DONE = ('pending', 'ready', 'picked_up')

    def supplier_queue(self, sid, pending_only=True):
        rows = [q for q in self.dispatch_queue if q['supplier'] == sid]
        if pending_only:
            rows = [q for q in rows if q['status'] in self.NOT_YET_DONE]
        return sorted(rows, key=lambda q: q['at'])

    def all_active_dispatch(self):
        """এখনো ডেলিভারি সম্পন্ন হয়নি এমন সব অর্ডার (অ্যাডমিনের নোটিফিকেশন/ট্র্যাকিং পাতার জন্য)।"""
        rows = [q for q in self.dispatch_queue if q['status'] in self.NOT_YET_DONE]
        return sorted(rows, key=lambda q: q['at'])

    def dispatch_status_for(self, oid):
        """কাস্টমারের 'আমার অর্ডার' পেজের ধাপ-তালিকার জন্য — এই অর্ডারের কুরিয়ার-ডেলিভারি এখন কোন ধাপে
        (pending/ready/picked_up/dispatched), না থাকলে None (যেমন রাইডার-ডেলিভারি বা দোকানে-কেনা অর্ডার,
        এগুলো dispatch_queue ব্যবহার করে না)।"""
        for q in self.dispatch_queue:
            if q['oid'] == oid:
                return q['status']
        return None

    def mark_ready(self, sid, oid):
        """সরবরাহকারী নিজে বলে 'প্রোডাক্ট রেডি, কুরিয়ারের জন্য অপেক্ষা করছে'।"""
        for q in self.dispatch_queue:
            if q['oid'] == oid and q['status'] == 'pending':
                if q['supplier'] != sid:
                    raise ValueError('এই অর্ডারটা তোমার নয়')
                q['status'] = 'ready'
                return True
        return False

    def mark_picked_up(self, sid, oid):
        """সরবরাহকারী নিজে বলে 'কুরিয়ার এসে প্রোডাক্ট নিয়ে গেছে'।"""
        for q in self.dispatch_queue:
            if q['oid'] == oid and q['status'] == 'ready':
                if q['supplier'] != sid:
                    raise ValueError('এই অর্ডারটা তোমার নয়')
                q['status'] = 'picked_up'
                return True
        return False

    def mark_dispatched(self, oid):
        """অ্যাডমিন নিশ্চিত করে যে কাস্টমার প্রোডাক্ট পেয়ে গেছে (ডেলিভারি সম্পন্ন) — তালিকা থেকে সরে যায়।"""
        for q in self.dispatch_queue:
            if q['oid'] == oid and q['status'] in self.NOT_YET_DONE:
                q['status'] = 'dispatched'
                return True
        return False

    # ---------- কুরিয়ার লেবেল গোপনীয়তা ----------
    def label_for(self, oid):
        """সরবরাহকারীর পার্সেলে লাগানোর লেবেল: কোড/কিউআর + থানা/জেলা মাত্র।
        কাস্টমারের নাম, ফোন, পূর্ণ ঠিকানা এখানে কখনোই থাকে না।"""
        o = self.orders[oid]
        addr = o.get('address') or {}
        code = f'KS-{oid}'
        return dict(code=code, qr=code, thana=addr.get('thana', ''), district=addr.get('district', ''))

    def courier_manifest(self, oid):
        """শুধু নিজস্ব কুরিয়ার/রাইডারের অ্যাপের জন্য (সরবরাহকারীকে কখনো দেখানো হবে না):
        পূর্ণ ঠিকানা, ফোন, কোড — ডেলিভারি দেওয়ার জন্য যা লাগে।"""
        o = self.orders[oid]
        addr = o.get('address') or {}
        code = f'KS-{oid}'
        return dict(code=code, buyer=o['buyer'], phone=addr.get('phone'), full_address=addr.get('full'),
                    thana=addr.get('thana'), district=addr.get('district'), courier=o.get('courier'))

    # ---------- সরবরাহকারীর সাপ্তাহিক পাওনা (বৃহস্পতিবার পেমেন্ট, বুধবার মধ্যরাতের কাটঅফ) ----------
    @staticmethod
    def pay_day(confirm_date, payout_weekday=3):
        """confirm_date-এর পর প্রথম payout_weekday (ডিফল্ট ৩=বৃহস্পতিবার)।"""
        d = confirm_date
        return d + timedelta(days=(payout_weekday - d.weekday()) % 7 or 7)

    # ---------- VAT চালান (সাপ্তাহিক) — hold_payout_without_challan সুইচ দিয়ে চালু/বন্ধ করা যায় ----------
    def submit_vat_challan(self, sid, day, note=''):
        if sid not in self.suppliers:
            raise KeyError('এই সরবরাহকারী নেই')
        self.vat_challan_week[sid] = day.isocalendar()[:2]
        self.vat_challan_log.append(dict(sid=sid, day=day, note=note))

    def challan_ok(self, sid, as_of_day):
        """এই সপ্তাহের চালান জমা হয়েছে কিনা।"""
        return self.vat_challan_week.get(sid) == as_of_day.isocalendar()[:2]

    def payable(self, engine, sid, as_of_day, payout_weekday=3, settings=None):
        """as_of_day পর্যন্ত যা পাঠানো উচিত (নিশ্চিত হয়েছে এমন, বাতিল হয়নি এমন অর্ডার/বুকিং-এর নিট যোগফল)।
        settings-এ hold_payout_without_challan চালু থাকলে, এই সপ্তাহের VAT চালান জমা না দিলে পুরো পাওনা আটকে থাকে।"""
        if settings is not None and settings.val.get('hold_payout_without_challan') and not self.challan_ok(sid, as_of_day):
            return D(0)
        total = D(0)
        for oid, o in list(self.orders.items()) + list(self.bookings.items()):
            if o['supplier'] != sid or o.get('refunded') or o.get('status') == 'cancelled':
                continue
            eo = engine.orders.get(oid)
            if eo is None or eo['status'] != 'confirmed':
                continue
            cday = eo['confirm_at'].date()
            if self.pay_day(cday, payout_weekday) <= as_of_day:
                total += o['net']
        return total

    # ---------- ফেরত/ক্লেইম প্রক্রিয়া ----------
    def file_claim(self, engine, settings, cid, oid, reason, photos, now):
        """reason: defect, wrong, mind, hidden। আবেদন জমা পড়লেই এই অর্ডারের কমিশন (হোল্ড) আটকে যায়,
        ৭২ ঘণ্টা পার হয়ে গেলেও — যতক্ষণ না নিষ্পত্তি হয়।"""
        if cid in self.claims:
            raise ValueError('এই নামে আবেদন আগেই আছে')
        o = self.orders[oid]
        if o['refunded']:
            raise ValueError('এই অর্ডার আগেই বাতিল/ফেরত হয়ে গেছে')
        product = self.products[o['product']]
        rule = settings.return_rule(o['category'], product.no_return)
        if not settings.can_claim_return(rule, reason):
            raise ValueError('এই কারণে এই পণ্যে ফেরতের আবেদন করা যাবে না')
        if settings.val['return_photo_required'] and not photos:
            raise ValueError('ছবি বাধ্যতামূলক')
        engine.hold_order(oid)
        self.claims[cid] = dict(id=cid, oid=oid, reason=reason, photos=photos, filed_at=now,
                                 status='filed', supplier_note='', admin_note='', decided_at=None,
                                 rejected_at=None, refund_done=False)
        return self.claims[cid]

    def _approve(self, engine, cid, now, note=''):
        c = self.claims[cid]
        engine.refund(c['oid'], now)
        self.on_refund(c['oid'])
        c['refund_done'] = True
        c['decided_at'] = now
        return c

    def supplier_respond(self, engine, cid, approve, note, now):
        c = self.claims[cid]
        if c['status'] != 'filed':
            raise ValueError('এই আবেদন আগেই নিষ্পত্তি হয়ে গেছে')
        if not approve and not note:
            raise ValueError('প্রত্যাখ্যানে কারণ (ছবিসহ নোট) লিখতে হবে')
        c['supplier_note'] = note
        if approve:
            c['status'] = 'supplier_approved'
            self._approve(engine, cid, now, note)
        else:
            c['status'] = 'supplier_rejected'
            c['rejected_at'] = now
        return c

    def auto_approve_if_overdue(self, engine, settings, cid, now):
        """সরবরাহকারী return_verify_hours-এর মধ্যে সাড়া না দিলে, এটা চেক করলেই স্বয়ংক্রিয় অনুমোদন।"""
        c = self.claims[cid]
        if c['status'] == 'filed' and now >= c['filed_at'] + timedelta(hours=int(settings.val['return_verify_hours'])):
            c['status'] = 'supplier_approved'
            c['supplier_note'] = '(নির্ধারিত সময়ে সাড়া দেয়নি, স্বয়ংক্রিয় অনুমোদন)'
            self._approve(engine, cid, now)
        return c

    def appeal(self, cid, now):
        c = self.claims[cid]
        if c['status'] != 'supplier_rejected':
            raise ValueError('শুধু সরবরাহকারীর প্রত্যাখ্যানের পরই আপিল করা যায়')
        c['status'] = 'appealed'
        c['appealed_at'] = now
        return c

    def admin_decide(self, engine, cid, approve, note, by, now):
        c = self.claims[cid]
        if c['status'] != 'appealed':
            raise ValueError('শুধু আপিল হওয়া আবেদনেই অ্যাডমিন সিদ্ধান্ত নেবেন')
        c['admin_note'] = f'{by}: {note}'
        if approve:
            c['status'] = 'admin_approved'
            c['loss_from_supplier'] = True   # ক্ষতি সরবরাহকারীর পাওনা থেকে কাটা হবে (প্রকৃত কর্তন সরবরাহকারীর হিসাবে)
            self._approve(engine, cid, now, note)
        else:
            c['status'] = 'admin_rejected'
            engine.release_hold(c['oid'], now)   # নিষ্পত্তি শেষ, বিক্রি দাঁড়িয়ে গেল, কমিশন পাকা হবে
        return c

    def finalize_if_not_appealed(self, engine, settings, cid, now):
        """সরবরাহকারী প্রত্যাখ্যান করার পর কাস্টমার return_appeal_hours সময়ের মধ্যে আপিল না করলে,
        প্রত্যাখ্যানই চূড়ান্ত ধরে কমিশন ছেড়ে দেওয়া হয়।"""
        c = self.claims[cid]
        if c['status'] == 'supplier_rejected' and c['rejected_at'] is not None \
                and now >= c['rejected_at'] + timedelta(hours=int(settings.val['return_appeal_hours'])):
            c['status'] = 'final_rejected'
            engine.release_hold(c['oid'], now)
        return c

    def supplier_reject_flags(self, settings):
        """সরবরাহকারীর প্রত্যাখ্যানের হার বেশি হলে লাল সংকেত (fraud_alerts-এর মতোই, শুধু জানানো, শাস্তি না)।"""
        by_sup = {}
        for c in self.claims.values():
            if c['status'] not in ('supplier_approved', 'supplier_rejected', 'admin_approved', 'admin_rejected', 'final_rejected'):
                continue
            sid = self.orders[c['oid']]['supplier']
            d = by_sup.setdefault(sid, dict(total=0, rejected=0))
            d['total'] += 1
            if 'rejected' in c['status']:
                d['rejected'] += 1
        out = []
        min_cases = int(settings.val['supplier_flag_min_cases'])
        pct = int(settings.val['supplier_reject_flag_pct'])
        for sid, d in by_sup.items():
            if d['total'] >= min_cases and (d['rejected'] * 100 / d['total']) >= pct:
                out.append(dict(type='high_supplier_reject_rate', supplier=sid, total=d['total'], rejected=d['rejected']))
        return out

    # ---------- লিস্টিং-ফি ক্যাটাগরি (বাড়ি ভাড়া, ফ্ল্যাট, জমি) ----------
    def create_listing(self, settings, lid, category, owner, title, fee_paid, now):
        """মালিক একটা নির্দিষ্ট ফি দিয়ে তালিকাভুক্ত করে (কোনো কমিশন/পয়েন্ট নেই); ক্যাটাগরি অ্যাডমিন-অনুমতিতে খোলা থাকতে হবে।"""
        if lid in self.listings:
            raise ValueError('এই নামে তালিকা আগেই আছে')
        if settings.kinds.get(category) != 'listing':
            raise ValueError('এই ক্যাটাগরি তালিকা-ফি ধরনের নয়')
        if not settings.is_open(category):
            raise ValueError('এই ক্যাটাগরি এখনো অ্যাডমিন খোলেননি (কাগজ যাচাই লাগবে)')
        expected = settings.listing_fee.get(category)
        if expected is None:
            raise ValueError('এই ক্যাটাগরির ফি এখনো ঠিক করা হয়নি')
        fee_paid = D(str(fee_paid))
        if fee_paid != expected:
            raise ValueError(f'তালিকা ফি {expected} টাকা হতে হবে')
        day = now.date()
        expires = day + timedelta(days=int(settings.val['listing_days']))
        self.listings[lid] = dict(id=lid, category=category, owner=owner, title=title, fee=fee_paid,
                                   listed_at=day, expires_at=expires, active=True)
        return self.listings[lid]

    def renew_listing(self, settings, lid, fee_paid, now):
        l = self.listings[lid]
        category = l['category']
        expected = settings.listing_fee.get(category)
        if expected is None:
            raise ValueError('এই ক্যাটাগরির ফি এখনো ঠিক করা হয়নি')
        fee_paid = D(str(fee_paid))
        if fee_paid != expected:
            raise ValueError(f'তালিকা ফি {expected} টাকা হতে হবে')
        day = now.date()
        base = l['expires_at'] if l['expires_at'] >= day else day
        l['expires_at'] = base + timedelta(days=int(settings.val['listing_days']))
        l['active'] = True
        return l

    def listing_status(self, lid, today):
        l = self.listings[lid]
        return 'active' if l['active'] and today <= l['expires_at'] else 'expired'

    def expire_listings(self, today):
        """মেয়াদ শেষ হওয়া তালিকা নিষ্ক্রিয় করে (প্রতিদিন advance()-এর সাথে স্বয়ংক্রিয়ভাবে চলে)।"""
        out = []
        for l in self.listings.values():
            if l['active'] and today > l['expires_at']:
                l['active'] = False
                out.append(l['id'])
        return out

    # ---------- সাপ্লায়ারের প্রোডাক্ট-বিজ্ঞাপন (১/৩/৭/১০ ছবির ফ্ল্যাট-ফি প্যাকেজ) ----------
    def create_ad(self, settings, aid, pid, package, fee_paid, now, note='', images=None, video=None):
        """বিদ্যমান (মার্কেটে আগে থেকে থাকা) প্রোডাক্টকেই বুস্ট/হাইলাইট করা হয় — নতুন কিছু পোস্ট না;
        কমিশন/পয়েন্ট নেই, শুধু প্যাকেজ অনুযায়ী ফ্ল্যাট ফি ও মেয়াদ। পেমেন্ট এখন ম্যানুয়াল (অ্যাডমিন
        বিকাশ/নগদে টাকা পেয়ে verify_ad_payment() ডাকলে তখন বিজ্ঞাপন সক্রিয় হয়); gateway বসলে (HttpAdPayment)
        একই কোডে সাথে সাথেই সক্রিয় হয়ে যাবে, কোনো বদল লাগবে না।
        images (ঐচ্ছিক, ৩ ডিসেম্বর): প্যাকেজের সংখ্যা (১/৩/৭/১০) পর্যন্ত ছবির ফাইলনাম — স্পনসরড ব্যানারে
        লেখা (নাম-দাম) এর সাথে দেখানো হবে। video (ঐচ্ছিক): একটা ছোট প্রোমো ভিডিওর ফাইলনাম।"""
        if aid in self.ads:
            raise ValueError('এই নামে বিজ্ঞাপন আগেই আছে')
        if pid not in self.products or not self.products[pid].active:
            raise ValueError('পণ্য নেই বা বন্ধ')
        if not self.products[pid].approved:
            raise ValueError('এই প্রোডাক্ট এখনো অ্যাডমিন অনুমোদন করেননি')
        p = self.products[pid]
        if package not in settings.ad_fee:
            raise ValueError('এই প্যাকেজের ফি/মেয়াদ এখনো ঠিক করা হয়নি')
        expected = settings.ad_fee[package]
        fee_paid = D(str(fee_paid))
        if fee_paid != expected:
            raise ValueError(f'বিজ্ঞাপন ফি {expected} টাকা হতে হবে')
        images = list(images or [])
        if len(images) > package:
            raise ValueError(f'এই প্যাকেজে সর্বোচ্চ {package} টা ছবি দেওয়া যাবে')
        result = self.ad_gateway.charge(aid, p.supplier, fee_paid, note)
        self.ads[aid] = dict(id=aid, product=pid, supplier=p.supplier, package=package, fee=fee_paid, note=note,
                              created_at=now.date(), expires_at=None, active=False, status='pending_payment',
                              renew_pending=False, images=images, video=video)
        if result['verified']:
            self._activate_ad(settings, self.ads[aid], now)
        return self.ads[aid]

    def verify_ad_payment(self, settings, aid, now):
        """ম্যানুয়াল মোডে: অ্যাডমিন বিকাশ/নগদে টাকা পাওয়া নিশ্চিত হলে এটা ডাকবে, তখনই মেয়াদ শুরু হয়ে বিজ্ঞাপন সক্রিয় হয়।"""
        a = self.ads[aid]
        if a['status'] != 'pending_payment':
            raise ValueError('এই বিজ্ঞাপন পেমেন্ট-অপেক্ষায় নেই')
        if not self.ad_gateway.verify(aid):
            raise ValueError('এই রেফারেন্সে কোনো পেমেন্ট পাওয়া যায়নি')
        self._activate_ad(settings, a, now)
        return a

    def _activate_ad(self, settings, a, now):
        day = now.date()
        a['created_at'] = day
        a['expires_at'] = day + timedelta(days=int(settings.ad_days[a['package']]))
        a['active'] = True
        a['status'] = 'active'

    def renew_ad(self, settings, aid, fee_paid, now):
        a = self.ads[aid]
        expected = settings.ad_fee.get(a['package'])
        if expected is None:
            raise ValueError('এই প্যাকেজের ফি/মেয়াদ এখনো ঠিক করা হয়নি')
        fee_paid = D(str(fee_paid))
        if fee_paid != expected:
            raise ValueError(f'বিজ্ঞাপন ফি {expected} টাকা হতে হবে')
        result = self.ad_gateway.charge(f'{aid}-renew', a['supplier'], fee_paid, 'বিজ্ঞাপন রিনিউ ফি')
        if result['verified']:
            self._extend_ad(settings, a, now)
        else:
            a['renew_pending'] = True
        return a

    def verify_ad_renewal(self, settings, aid, now):
        a = self.ads[aid]
        if not a.get('renew_pending'):
            raise ValueError('কোনো রিনিউ অনুরোধ পেমেন্ট-অপেক্ষায় নেই')
        if not self.ad_gateway.verify(f'{aid}-renew'):
            raise ValueError('এই রেফারেন্সে কোনো পেমেন্ট পাওয়া যায়নি')
        self._extend_ad(settings, a, now)
        a['renew_pending'] = False
        return a

    def _extend_ad(self, settings, a, now):
        day = now.date()
        base = a['expires_at'] if a['expires_at'] and a['expires_at'] >= day else day
        a['expires_at'] = base + timedelta(days=int(settings.ad_days[a['package']]))
        a['active'] = True
        a['status'] = 'active'

    def ad_status(self, aid, today):
        a = self.ads[aid]
        if a['status'] == 'pending_payment':
            return 'pending_payment'
        return 'active' if a['active'] and today <= a['expires_at'] else 'expired'

    def expire_ads(self, today):
        """মেয়াদ শেষ হওয়া বিজ্ঞাপন নিষ্ক্রিয় করে (প্রতিদিন advance()-এর সাথে স্বয়ংক্রিয়ভাবে চলে)।"""
        out = []
        for a in self.ads.values():
            if a['active'] and today > a['expires_at']:
                a['active'] = False
                out.append(a['id'])
        return out

    def active_ads(self, today):
        """মার্কেট/হোম পেজের 'স্পনসরড' ব্যানারে দেখানোর জন্য — এখন সক্রিয় সব বিজ্ঞাপন।"""
        out = []
        for a in self.ads.values():
            if a['active'] and today <= a['expires_at']:
                p = self.products[a['product']]
                out.append(dict(id=a['id'], product=a['product'], product_name=p.name, supplier=a['supplier'],
                                 package=a['package'], expires_at=a['expires_at'].isoformat(),
                                 images=a.get('images', []), video=a.get('video')))
        return sorted(out, key=lambda x: x['expires_at'])

    # ---------- সময়-ভিত্তিক সেবা বুকিং (হোটেল, কোর্স) ----------
    def book_service(self, settings, oid, buyer, pid, qty, at, start_at, end_at=None):
        """হোটেল/কোর্সের মতো 'timed' ক্যাটাগরির বুকিং। কমিশন/পয়েন্ট বুকিংয়ের সময় তৈরি হয় না —
        সেবা শেষের service_confirm_hours পর confirm_booking() ডাকলে তখন নিশ্চিত হয়।"""
        if oid in self.bookings:
            raise ValueError('এই নামে বুকিং আগেই আছে')
        if pid not in self.products or not self.products[pid].active:
            raise ValueError('পণ্য/সেবা নেই বা বন্ধ')
        p = self.products[pid]
        if settings.kinds.get(p.category) != 'timed':
            raise ValueError('এই ক্যাটাগরি সময়-ভিত্তিক সেবা (timed) নয়')
        if end_at is not None and end_at < start_at:
            raise ValueError('শেষের সময় শুরুর আগে হতে পারে না')
        eff_end = end_at or start_at
        if self._range_hits_blocked(p, start_at, eff_end):
            raise ValueError('এই তারিখ সরবরাহকারী ব্লক করে রেখেছে (অন্য মাধ্যমে বুকিং আছে)')
        if p.capacity is not None:
            already = self.booked_qty_overlapping(pid, start_at, eff_end)
            if already + qty > p.capacity:
                raise ValueError('এই সময়ে যথেষ্ট রুম/আসন খালি নেই')
        total = p.price * qty
        pts, commission = settings.points_for(total, p.category)
        vat = commission * D(str(settings.val['vat_rate'])) / D(100)
        vat_on_supplier = vat if settings.val['vat_payer'] == 'supplier' else D(0)
        net = total - commission - vat_on_supplier
        self.bookings[oid] = dict(product=pid, supplier=p.supplier, category=p.category, buyer=buyer,
                                   qty=qty, price=total, commission=commission, vat=vat, net=net, points=pts,
                                   booked_at=at, start_at=start_at, end_at=eff_end,
                                   status='booked', refunded=False)
        return self.bookings[oid]

    def bookings_for_product(self, pid):
        """এই প্রোডাক্টের সব সক্রিয় (বাতিল হয়নি এমন) বুকিং — ক্যালেন্ডারে কোন তারিখ খালি নেই তা দেখানোর জন্য।"""
        return [b for oid, b in self.bookings.items() if b['product'] == pid and b['status'] == 'booked']

    @staticmethod
    def _overlap_end(start_at, end_at):
        """কোর্সের মতো 'এক মুহূর্তের' বুকিং (start_at == end_at) আধা-খোলা [start, end) হিসাবে তুলনা করলে
        নিজের সাথেই ওভারল্যাপ ধরা পড়ে না — তাই শূন্য-দৈর্ঘ্যের ক্ষেত্রে এক মাইক্রোসেকেন্ড যোগ করে তুলনা করা হয়
        (হোটেলের মতো আসল রেঞ্জ থাকলে এটা কোনো পার্থক্য করে না, পাশাপাশি দিনগুলো তখনও ওভারল্যাপ করে না)।"""
        return end_at if end_at > start_at else end_at + timedelta(microseconds=1)

    def booked_qty_overlapping(self, pid, start_at, end_at, exclude_oid=None):
        """pid-র জন্য [start_at, end_at) সময়ে ইতিমধ্যে (বাতিল হয়নি এমন) কত পরিমাণ বুক হয়ে আছে —
        ধারণক্ষমতা যাচাই আর ক্যালেন্ডারে 'খালি নেই' দেখানোর জন্য।"""
        total = 0
        new_end = self._overlap_end(start_at, end_at)
        for oid, b in self.bookings.items():
            if b['product'] != pid or b['status'] != 'booked':
                continue
            if exclude_oid and oid == exclude_oid:
                continue
            b_end = self._overlap_end(b['start_at'], b['end_at'])
            if b['start_at'] < new_end and start_at < b_end:
                total += b['qty']
        return total

    @staticmethod
    def _range_hits_blocked(p, start_at, end_at):
        """start_at থেকে end_at (exclusive) পর্যন্ত যে তারিখগুলো পড়ে, তার কোনোটা সরবরাহকারীর
        blocked_dates-এ আছে কিনা — থাকলে সেই সময়ে বুকিং বন্ধ।"""
        if not p.blocked_dates:
            return False
        d = start_at.date()
        last = (end_at - timedelta(microseconds=1)).date() if end_at > start_at else d
        while d <= last:
            if d in p.blocked_dates:
                return True
            d += timedelta(days=1)
        return False

    def block_service_date(self, pid, sid, d):
        """সরবরাহকারী নিজের টাইমড সেবার (হোটেল/কোর্স) একটা তারিখ ব্লক করে — ওয়াক-ইন/অন্য
        মাধ্যমে বুক হয়ে গেলে, আমাদের অ্যাপে যাতে নতুন বুকিং না আসে।"""
        p = self.products.get(pid)
        if p is None or p.supplier != sid:
            raise ValueError('এই প্রোডাক্ট তোমার না')
        p.blocked_dates.add(d)

    def unblock_service_date(self, pid, sid, d):
        p = self.products.get(pid)
        if p is None or p.supplier != sid:
            raise ValueError('এই প্রোডাক্ট তোমার না')
        p.blocked_dates.discard(d)

    def _cancel_pct_for(self, b, hours_before, settings):
        """এই বুকিংয়ের প্রোডাক্টের নিজস্ব বাতিল-নিয়ম থাকলে সেটা, নাহলে ক্যাটাগরির ডিফল্ট নিয়ম অনুযায়ী ফেরত%।"""
        override = self.products.get(b['product']).cancel_override if b['product'] in self.products else None
        if override is not None:
            pct = D(0)
            for h, p in override:
                if hours_before >= h:
                    pct = p
                    break
            return pct
        return settings.refund_pct(b['category'], hours_before)

    def preview_cancel_refund(self, oid, settings, now):
        """এখনই বাতিল করলে কত % ফেরত পাওয়া যাবে — কিছু না বদলিয়ে শুধু হিসাব দেখানোর জন্য
        (বাতিলের বাটনে চাপার আগে মেম্বারকে দেখাতে)। বুকিং শেষ/বাতিল হয়ে গেলে বা সেবা শুরু হয়ে গেলে None।"""
        b = self.bookings.get(oid)
        if b is None or b['status'] != 'booked' or now >= b['start_at']:
            return None
        hours_before = (b['start_at'] - now).total_seconds() / 3600
        return self._cancel_pct_for(b, hours_before, settings)

    def cancel_booking(self, oid, settings, now):
        """শুরুর আগে বাতিল করলে এই প্রোডাক্টের নিজস্ব নিয়ম থাকলে সেটা, নাহলে ক্যাটাগরির ডিফল্ট নিয়ম
        অনুযায়ী আংশিক/পূর্ণ ফেরত।"""
        b = self.bookings[oid]
        if b['status'] != 'booked':
            raise ValueError('এই বুকিং আগেই বাতিল বা নিশ্চিত হয়ে গেছে')
        if now >= b['start_at']:
            raise ValueError('সেবা শুরু হয়ে গেছে, বাতিল করা যাবে না')
        hours_before = (b['start_at'] - now).total_seconds() / 3600
        pct = self._cancel_pct_for(b, hours_before, settings)
        b['status'] = 'cancelled'
        b['refunded'] = True
        b['cancel_refund_pct'] = pct
        b['cancel_refund_amount'] = (b['price'] * pct / D(100))
        b['cancelled_at'] = now
        return b

    def confirm_booking(self, engine, settings, oid, now):
        """সেবা শেষের service_confirm_hours পর ডাকতে হবে — তখনই পয়েন্ট/কমিশন engine-এ ঢোকে ও সাথে সাথে নিশ্চিত হয়
        (নতুন করে আরেকবার ৭২ ঘণ্টা অপেক্ষা নয়)।"""
        b = self.bookings[oid]
        if b['status'] != 'booked':
            raise ValueError('বাতিল হওয়া বুকিংয়ের কমিশন নিশ্চিত হয় না')
        gate = b['end_at'] + timedelta(hours=int(settings.val['service_confirm_hours']))
        if now < gate:
            raise ValueError('সেবা শেষের নির্ধারিত সময় এখনো পার হয়নি')
        if b['points'] > 0:
            o = engine.buy(oid, b['buyer'], b['points'], now)
            o['confirm_at'] = now
            engine.advance(now)
        b['status'] = 'confirmed'
        if settings.val['vat_payer'] == 'supplier':
            self.vat_payable.append(dict(supplier=b['supplier'], oid=oid, vat=b['vat'], day=now.date()))
        return b

    def mark_supplier_paid(self, sid, amount, day, note=''):
        self.paid_batches.append(dict(supplier=sid, amount=D(amount), day=day, note=note))

    def vat_report(self, year, month):
        out = {}
        for r in self.vat_payable:
            if r['day'].year == year and r['day'].month == month:
                o = out.setdefault(r['supplier'], dict(supplier=r['supplier'], vat=D(0)))
                o['vat'] += r['vat']
        return sorted(out.values(), key=lambda o: o['supplier'])
