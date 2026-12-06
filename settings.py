"""কিনি সবাই: অ্যাডমিন সুইচ ও সেটিং (সংস্করণ ০.১)।
- প্রতিটি সেটিংয়ের নাম, ধরন, সীমা, ডিফল্ট ও "আইনি যাচাই বাকি" চিহ্ন আছে।
- প্রতিটি বদলের হিসাব (কে, কখন, আগে-পরে, কারণ) লেখা থাকে, মোছা যায় না।
- বরাদ্দের যোগফল ১৫ টাকার বেশি হতে পারে না, ভুল বসালে আটকে দেয়।
- পরে নতুন সুইচ যোগ করা যায় (register), প্রোগ্রাম নতুন করে না বানিয়েই।
"""
from dataclasses import dataclass
from decimal import Decimal as D, ROUND_FLOOR
from engine import Config

POINT_SHARE = D('15.00')     # প্রতি পয়েন্টে সিস্টেমের বরাদ্দ (৩০ টাকা কমিশনের অর্ধেক)

@dataclass
class Setting:
    key: str; label: str; kind: str; default: object; group: str
    lo: object = None; hi: object = None
    legal: bool = False          # আইনজীবী/হিসাবরক্ষকের নিশ্চিতকরণ বাকি
    frozen_after_launch: bool = False
    note: str = ''

S = Setting
BUILTIN = [
 # ---- বরাদ্দ (প্রতি পয়েন্টে, টাকা) ----
 S('fund_match','ম্যাচিং ও রিওয়ার্ড তহবিল','money',D('3.3414'),'বরাদ্দ',D(0),D(15),frozen_after_launch=True),
 S('fund_level','লেভেল উপহার তহবিল','money',D('2.9909'),'বরাদ্দ',D(0),D(15),frozen_after_launch=True),
 S('fund_rank','র‍্যাংক উপহার তহবিল','money',D('0.8321'),'বরাদ্দ',D(0),D(15),frozen_after_launch=True),
 S('gpsm_rate','জিপিএসএম','money',D('2.2356'),'বরাদ্দ',D(0),D(15)),
 S('refer_matching','রেফার ম্যাচিং','money',D('0.30'),'বরাদ্দ',D(0),D(15)),
 S('straight_total','স্ট্রেইট-লাইন','money',D('0.30'),'বরাদ্দ',D(0),D(15)),
 S('referral_per_point','রেফার কমিশন (রিপারচেজসহ)','money',D('1.00'),'বরাদ্দ',D(0),D(15)),
 S('office_fund','অফিস খরচ','money',D('3.00'),'বরাদ্দ',D(0),D(15)),
 S('coin_fund','কয়েন তহবিল (দারাজ-স্টাইল কাস্টমার কয়েন, অফিস খরচ থেকে সরানো)','money',D('1.00'),'বরাদ্দ',D(0),D(15)),
 # ---- প্ল্যানের নিয়ম ----
 S('depth','লেভেল গভীরতা (১০ থেকে কমানো আইনি ঝুঁকি কমানোর সুইচ)','int',10,'প্ল্যান',1,10,legal=True,frozen_after_launch=True,note='চালুর পরে বদলানো যায় না'),
 S('daily_cap','দৈনিক আয়ের সীমা (ম্যাচিং+রিওয়ার্ড)','money',D(30000),'প্ল্যান',D(1000),D(1000000)),
 S('hold_hours','কেনার পর পেন্ডিং ঘণ্টা','int',72,'প্ল্যান',0,720),
 S('week_days','সাপ্তাহিক কেনার মেয়াদ (দিন)','int',7,'প্ল্যান',1,31),
 S('block_after_days','লকের পর ব্লক হওয়ার দিন','int',90,'প্ল্যান',7,3650),
 S('own_points_drop','নিজের পয়েন্ট নিজের দুর্বল পায়ে ফেলা','bool',True,'সুইচ',legal=True),
 S('multi_id_allowed','এক জনের একাধিক আইডি','bool',True,'সুইচ',legal=True),
 S('member_picks_leg','সদস্য নিজে কাস্টমার এ/বি/সি বেছে নেবে','bool',False,'সুইচ'),
 S('helper_placement','ম্যাচিং-সহায়ক স্বয়ংক্রিয় বসানো (বন্ধ হলে প্রথম ফাঁকা জায়গা)','bool',True,'সুইচ'),
 S('platform_fee_wording','দোকানদারকে "প্ল্যাটফর্ম ফি" বলে দেখানো (বন্ধ করলে "টপ-আপ" শব্দে ফিরে যাবে) — ৩ ডিসেম্বর','bool',True,'সুইচ'),
 S('company_gets_gpsm','কোম্পানির আইডির জিপিএসএম ভাগ (রিজার্ভে যায়)','bool',True,'সুইচ'),
 S('lock_expiry_to_company','লক মেয়াদ শেষে টাকা কোম্পানির','bool',False,'সুইচ',legal=True),
 S('spend_commission_in_app','জমা কমিশন দিয়ে অ্যাপে কেনা','bool',True,'সুইচ',legal=True),
 S('shop_topup_enabled','ফিজিক্যাল পার্টনারের প্রিপেইড টপ-আপ','bool',False,'সুইচ',legal=True),
 S('gateway_payment_enabled','পেমেন্ট গেটওয়ে (যেমন SSLCommerz) — আসল চুক্তি/সংযোগ হওয়ার আগ পর্যন্ত চালু করা যাবে না','bool',False,'সুইচ',legal=True),
 S('dead_leaf_cancel_90d','৯০ দিন না কিনলে নিষ্ক্রিয় আইডি বাতিল','bool',False,'সুইচ'),
 S('mlm_active','MLM কার্যকলাপ (ম্যাচিং/রেফার/স্ট্রেইট/জিপিএসএম/র‍্যাংক) — জরুরি সুইচ','bool',True,'সুইচ',legal=True,
   note='বন্ধ করলে সাধারণ ই-কমার্স/সাপ্লায়ার পেমেন্ট আগের মতোই চলে; বন্ধ ও চালু দুটোতেই কারণ লিখতে হয় (খাতায় থাকে)'),
 # ---- কর ও পরিচয় ----
 S('min_commission','প্রতি পণ্যে ন্যূনতম কোম্পানির কমিশন (টাকা, ০ = সীমা নেই)','money',D(1),'প্ল্যান',D(0),D(30)),
 S('vat_rate','কমিশনের ওপর ভ্যাট (%)','money',D(15),'কর',D(0),D(30),legal=True,note='হিসাবরক্ষক নিশ্চিত করবেন'),
 S('vat_payer','কমিশনের ভ্যাট কে দেয় (supplier/company)','choice','supplier','কর',legal=True),
 S('tds_enabled','সদস্যের কমিশনে টিডিএস','bool',False,'কর',legal=True),
 S('tds_rate','টিডিএস হার (%)','money',D(0),'কর',D(0),D(30),legal=True),
 S('tds_rate_no_tin','টিডিএস হার, টিআইএন না থাকলে (%)','money',D(0),'কর',D(0),D(50),legal=True),
 S('tin_limit','টিআইএন লাগার আয়ের সীমা (টাকা, খালি = চালু নয়)','money_or_none',None,'কর',D(0),None,legal=True),
 S('tin_yellow_pct','টিআইএন হলুদ সতর্কতা (%)','int',80,'কর',1,100),
 S('tin_red_pct','টিআইএন লাল সতর্কতা (%)','int',95,'কর',1,100),
 # ---- টাকা তোলা ----
 S('withdraw_min','ন্যূনতম উত্তোলন (০ = কোনো সীমা নেই)','money',D(0),'উত্তোলন',D(0),D(100000)),
 S('new_account_wait_hours','নতুন ব্যাংক/বিকাশ নম্বরে তোলা বন্ধ (ঘণ্টা)','int',24,'উত্তোলন',0,720),
 S('withdraw_otp','প্রতিবার তোলায় ওটিপি','bool',True,'উত্তোলন'),
 S('cash_withdraw_office_enabled','অফিস থেকে ক্যাশে উইথড্র','bool',False,'উত্তোলন',legal=True),
 S('cash_withdraw_shop_enabled','পার্টনার দোকান থেকে ক্যাশে উইথড্র','bool',False,'উত্তোলন',legal=True),
 S('cash_withdraw_shop_bonus_pct','দোকান ক্যাশ-আউট বোনাস (% — বিকাশ এজেন্ট কমিশনের কাছাকাছি হারে)','money',D('0.50'),'উত্তোলন',D(0),D(10)),
 S('new_account_otp','নতুন ব্যাংক/বিকাশ নম্বর যোগ করতে ওটিপি','bool',True,'উত্তোলন'),
 S('otp_expiry_minutes','ওটিপির মেয়াদ (মিনিট)','int',5,'উত্তোলন',1,60),
 # ---- সরবরাহকারী ----
 S('supplier_payout_days','সরবরাহকারীর পেমেন্ট চক্র (দিন)','int',7,'সরবরাহকারী',1,31),
 S('supplier_payout_weekday','সরবরাহকারীর পেমেন্টের বার (০=সোম...৩=বৃহস্পতি...৬=রবি)','int',3,'সরবরাহকারী',0,6),
 S('return_hidden_defect_claim','"ফেরত নেই" পণ্যেও লুকানো ত্রুটিতে ছবিসহ আবেদন (৭২ ঘণ্টার মধ্যে)','bool',True,'ফেরত',legal=True,note='আইনজীবী বললে বন্ধ করা যাবে'),
 S('return_photo_required','ফেরতের আবেদনে ছবি বাধ্যতামূলক','bool',True,'ফেরত'),
 S('return_verify_hours','সরবরাহকারীর যাচাইয়ের সময় (ঘণ্টা), না জানালে নিজে অনুমোদন','int',48,'ফেরত',1,240),
 S('return_appeal_hours','প্রত্যাখ্যানের পর আপিলের সময় (ঘণ্টা), না করলে প্রত্যাখ্যানই চূড়ান্ত','int',24,'ফেরত',1,240),
 S('return_flag_count','বারবার ফেরতে লাল চিহ্ন: ফেরতের সংখ্যা','int',3,'ফেরত',1,50),
 S('return_flag_days','বারবার ফেরতে লাল চিহ্ন: কত দিনের মধ্যে','int',30,'ফেরত',1,365),
 S('supplier_reject_flag_pct','সরবরাহকারীর প্রত্যাখ্যান বা আপিলে হার বেশি হলে লাল চিহ্ন (%)','int',30,'ফেরত',1,100),
 S('supplier_flag_min_cases','লাল চিহ্ন দিতে অন্তত কয়টি ফেরত দেখা হবে','int',5,'ফেরত',1,200),
 S('violation_reply_days','নিয়ম ভাঙার নোটিশে সরবরাহকারীর জবাবের সময় (দিন)','int',7,'ফেরত',1,60,legal=True,note='আইনজীবী ঠিক করবেন'),
 S('service_confirm_hours','সেবা শেষের কত ঘণ্টা পর পয়েন্ট নিশ্চিত','int',72,'সেবা',0,720),
 S('listing_days','তালিকা ফির মেয়াদ (দিন)','int',30,'সেবা',1,365),
 S('hold_payout_without_challan','এই সপ্তাহের VAT চালান জমা না দিলে পাওনা আটকানো','bool',True,'সরবরাহকারী'),
 # ---- ফিজিক্যাল পার্টনারের (দোকান/রেস্টুরেন্ট/হোটেল/ক্লিনিক ইত্যাদি) ইন-পার্সন বিক্রি ----
 S('instore_confirm_minutes','পার্টনারের কনফার্মের সময়সীমা (মিনিট)','int',30,'ইন-পার্সন',1,1440),
 S('instore_owed_limit','পার্টনারের বকেয়ার সীমা (টাকা), এর বেশি হলে নতুন বিক্রি আটকে','money',D(500),'ইন-পার্সন',D(0),D(100000)),
 # ---- কোম্পানির সোশ্যাল মিডিয়া লিংক (সদস্যের প্রোফাইল পেজে আইকন বারে দেখায়, খালি থাকলে সেই আইকন দেখায় না) ----
 S('social_facebook','ফেসবুক পেজের লিংক','text','','যোগাযোগ'),
 S('social_youtube','ইউটিউব চ্যানেলের লিংক','text','','যোগাযোগ'),
 S('social_instagram','ইনস্টাগ্রাম পেজের লিংক','text','','যোগাযোগ'),
 S('social_whatsapp','হোয়াটসঅ্যাপ নম্বর/লিংক','text','','যোগাযোগ'),
 # ---- কাস্টমার কয়েন (দারাজ-স্টাইল, এমএলএম পয়েন্ট থেকে আলাদা — কাস্টমার শুধু কয়েন দেখে, পয়েন্ট কখনো না) ----
 S('coin_purchase_expiry_days','কেনাকাটার কয়েনের মেয়াদ (দিন)','int',90,'কয়েন',1,3650),
 S('coin_engagement_expiry_hours','ভিজিট-কয়েনের মেয়াদ (ঘণ্টা)','int',72,'কয়েন',1,720),
 S('coin_visit_amount','প্রতিবার ভিজিটে কয়েন','int',20,'কয়েন',1,100000),
 S('coin_visit_max_per_day','দিনে সর্বোচ্চ কতবার ভিজিট-কয়েন পাওয়া যাবে','int',3,'কয়েন',1,20),
 S('coin_review_amount','রিভিউ/কমেন্ট দিলে কয়েন (প্রতি প্রোডাক্টে একবার, দৈনিক সর্বোচ্চ সীমার ভেতরে)','int',20,'কয়েন',1,100000),
 S('coin_browse_amount','প্রোডাক্ট ব্রাউজ করলে কয়েন (প্রতি ইউনিক প্রোডাক্টে একবার)','int',5,'কয়েন',1,100000),
 S('coin_browse_min_seconds','ব্রাউজ-কয়েন পেতে প্রোডাক্ট পেজে ন্যূনতম কত সেকেন্ড থাকতে হবে','int',10,'কয়েন',1,3600),
 S('coin_browse_max_per_day','দিনে সর্বোচ্চ কতটা আলাদা প্রোডাক্টে ব্রাউজ-কয়েন পাওয়া যাবে','int',10,'কয়েন',1,1000),
 S('coin_daily_cap','এনগেজমেন্ট-কয়েনে (ভিজিট+রিভিউ+ব্রাউজ মিলিয়ে) দিনে সর্বোচ্চ কয়েন','int',300,'কয়েন',1,1000000),
 S('coin_buyer_share_pct','কয়েন-তহবিলের কত % ক্রেতা কেনাকাটার কয়েন হিসেবে পায়','money',D('40.00'),'কয়েন',D(0),D(100)),
 S('coin_engagement_share_pct','কয়েন-তহবিলের কত % এনগেজমেন্ট-কয়েন (ভিজিট/রিভিউ/ব্রাউজ) তহবিলে জমা হয়','money',D('30.00'),'কয়েন',D(0),D(100)),
 S('coin_referrer_share_pct','কয়েন-তহবিলের কত % রেফারকারী পায় (ক্রেতার প্রথম অর্ডারে, একবারই)','money',D('30.00'),'কয়েন',D(0),D(100)),
 # ---- রিভিউ/কমেন্ট (শুধু যে প্রোডাক্টটা কিনেছে সেই দিতে পারবে) ----
 S('review_approval_required','নতুন রিভিউ পাবলিক হওয়ার আগে অ্যাডমিন-অনুমোদন লাগবে','bool',False,'রিভিউ',legal=True),
 S('review_negative_max_stars','এর নিচে/সমান তারা হলে "নেগেটিভ রিভিউ" ধরা হবে (৫-এর মধ্যে)','int',2,'রিভিউ',1,4),
 S('review_negative_flag_pct','সরবরাহকারীর নেগেটিভ রিভিউর হার বেশি হলে লাল চিহ্ন (%)','int',10,'রিভিউ',1,100),
 S('review_flag_min_cases','লাল চিহ্ন দিতে অন্তত কয়টি রিভিউ দেখা হবে','int',10,'রিভিউ',1,1000),
 # ---- সাপ্লায়ার রেফারেল কমিশন (টিম মেম্বার এলাকায় সাপ্লায়ার রেজিস্টার করালে, অফিস-খরচের ভাগ থেকে) ----
 S('supplier_referral_start_rate','১ম ৩০ দিনে প্রতি পয়েন্টে কমিশন','money',D('1.00'),'সাপ্লায়ার রেফারেল',D(0),D(15)),
 S('supplier_referral_decay','প্রতি ৩০ দিনে কমার হার (টাকা/পয়েন্ট)','money',D('0.10'),'সাপ্লায়ার রেফারেল',D(0),D(15)),
 S('supplier_referral_floor_rate','সর্বনিম্ন স্থায়ী হার (টাকা/পয়েন্ট)','money',D('0.10'),'সাপ্লায়ার রেফারেল',D(0),D(15)),
 S('supplier_referral_monthly_target','প্রথম বছরে প্রতি ৩০-দিনে ন্যূনতম বিক্রির পয়েন্ট-টার্গেট','int',30,'সাপ্লায়ার রেফারেল',0,1000000),
 S('supplier_referral_probation_periods','কতটা ৩০-দিনের মেয়াদ পর্যন্ত টার্গেট-চেক চলবে (এরপর স্থায়ী, চাপ নেই)','int',12,'সাপ্লায়ার রেফারেল',0,120),
 # ---- রাইডার ডেলিভারি: ওজন ও সাইজ (দূরত্বের চার্জ settings.delivery_tiers-এ, আলাদা স্ট্রাকচার্ড সেটিং) ----
 S('rider_weight_free_kg','এই ওজন (কেজি) পর্যন্ত বাড়তি চার্জ নেই','int',2,'রাইডার ডেলিভারি',0,1000),
 S('rider_weight_extra_per_kg','ফ্রি সীমার পর প্রতি কেজিতে বাড়তি (পুরোটাই রাইডার পায়)','money',D(10),'রাইডার ডেলিভারি',D(0),D(1000)),
 S('rider_max_weight_kg','রাইডার সর্বোচ্চ এত কেজি পর্যন্ত ডেলিভারি নেয়, এর বেশি হলে সার্ভিস নেই','int',15,'রাইডার ডেলিভারি',1,1000),
 S('rider_size_medium_fee','মাঝারি সাইজের প্রোডাক্টে বাড়তি (পুরোটাই রাইডার পায়)','money',D(10),'রাইডার ডেলিভারি',D(0),D(1000)),
 S('rider_size_large_fee','বড় সাইজের প্রোডাক্টে বাড়তি (পুরোটাই রাইডার পায়)','money',D(25),'রাইডার ডেলিভারি',D(0),D(1000)),
 S('rider_pickup_timeout_minutes','রাইডার রেডি হওয়ার পর এই সময়ের (মিনিট) মধ্যে পিকআপ না করলে অন্য রাইডারের কাছে চলে যাবে','int',15,'রাইডার ডেলিভারি',1,1440),
]

class Settings:
    def __init__(self):
        self.defs = {s.key: s for s in BUILTIN}
        self.val = {k: s.default for k, s in self.defs.items()}
        self.categories = {}          # ক্যাটাগরি -> কমিশন % (বিক্রয়মূল্যের ওপর)
        self.noreturn = {}            # ক্যাটাগরি -> True মানে "ফেরত নেই" (দরজায় দেখে নিতে হয়)
        self.kinds = {}               # ক্যাটাগরি -> 'goods' | 'timed' | 'listing'
        self.cancel = {}              # ক্যাটাগরি -> [(কত ঘণ্টা আগে পর্যন্ত, ফেরত %)] বড় ঘণ্টা আগে
        self.listing_fee = {}         # ক্যাটাগরি -> তালিকা ফি (টাকা)
        self.enabled = {}             # ক্যাটাগরি -> অ্যাডমিন অনুমতি দিয়েছেন কি
        self.ad_fee = {}              # বিজ্ঞাপন প্যাকেজ (১/৩/৭/১০ ছবি) -> ফি (টাকা)
        self.ad_days = {}             # বিজ্ঞাপন প্যাকেজ -> মেয়াদ (দিন)
        self.delivery_tiers = [       # [(সর্বোচ্চ কিমি, মোট ডেলিভারি চার্জ, এর মধ্যে রাইডারের ভাগ)], দূরত্ব-ভিত্তিক — ছোট থেকে বড়
            (D(1), D(30), D(20)), (D(3), D(50), D(35)), (D(5), D(70), D(50)),
        ]
        self.log = []                 # বদলের খাতা
        self.launched = False

    # ---- নতুন সুইচ পরে যোগ ----
    def register(self, setting, by, now, reason=''):
        if setting.key in self.defs:
            raise ValueError('এই নামে সুইচ আগেই আছে')
        self.defs[setting.key] = setting
        self.val[setting.key] = setting.default
        self.log.append(dict(at=now, by=by, key=setting.key, old=None, new=setting.default, reason=reason or 'নতুন সুইচ যোগ'))

    def launch(self, now, by):
        self.launched = True
        self.log.append(dict(at=now, by=by, key='LAUNCH', old=False, new=True, reason='চালু'))

    # ---- যাচাই ----
    def _check(self, s, v):
        if s.kind == 'bool':
            if not isinstance(v, bool): raise ValueError(f'{s.label}: চালু/বন্ধ হতে হবে')
        elif s.kind == 'int':
            if isinstance(v, bool) or not isinstance(v, int): raise ValueError(f'{s.label}: পূর্ণসংখ্যা হতে হবে')
        elif s.kind in ('money', 'money_or_none'):
            if v is None and s.kind == 'money_or_none': return v
            v = D(str(v))
        elif s.kind == 'choice':
            if v not in ('supplier', 'company'): raise ValueError('supplier বা company')
        if s.lo is not None and v < s.lo or (s.hi is not None and v is not None and v > s.hi):
            raise ValueError(f'{s.label}: {s.lo} থেকে {s.hi}-এর মধ্যে হতে হবে')
        return v

    def allocation_total(self, over=None):
        v = dict(self.val); v.update(over or {})
        keys = ('fund_match','fund_level','fund_rank','gpsm_rate','refer_matching','straight_total','referral_per_point','office_fund','coin_fund')
        return sum((D(str(v[k])) for k in keys), D(0))

    def coin_share_total(self, over=None):
        """কয়েন-তহবিলের ভাগ (ক্রেতা + ভিজিট-তহবিল + রেফারকারী) মিলিয়ে ১০০%-এর বেশি হতে পারে না।"""
        v = dict(self.val); v.update(over or {})
        keys = ('coin_buyer_share_pct','coin_engagement_share_pct','coin_referrer_share_pct')
        return sum((D(str(v[k])) for k in keys), D(0))

    def set(self, key, value, by, now, reason=''):
        if key not in self.defs: raise KeyError('এই নামে সুইচ নেই')
        s = self.defs[key]
        if s.frozen_after_launch and self.launched:
            raise ValueError(f'{s.label}: চালুর পরে বদলানো যায় না')
        if (s.legal or s.frozen_after_launch) and not reason:
            raise ValueError('এই সেটিং বদলাতে কারণ লিখতে হবে')
        v = self._check(s, value)
        if s.group == 'বরাদ্দ' and self.allocation_total({key: v}) > POINT_SHARE:
            raise ValueError(f'মোট বরাদ্দ {self.allocation_total({key: v})} হয়ে যাচ্ছে, সীমা {POINT_SHARE} টাকা')
        if key in ('coin_buyer_share_pct', 'coin_engagement_share_pct', 'coin_referrer_share_pct') \
                and self.coin_share_total({key: v}) > D(100):
            raise ValueError(f'কয়েনের ভাগ মিলিয়ে {self.coin_share_total({key: v})}% হয়ে যাচ্ছে, সীমা ১০০%')
        if key == 'tin_red_pct' and v <= self.val['tin_yellow_pct']: raise ValueError('লাল হলুদের চেয়ে বেশি হতে হবে')
        if key == 'tin_yellow_pct' and v >= self.val['tin_red_pct']: raise ValueError('হলুদ লালের চেয়ে কম হতে হবে')
        old = self.val[key]
        self.val[key] = v
        self.log.append(dict(at=now, by=by, key=key, old=old, new=v, reason=reason))

    def set_category(self, name, pct, by, now, reason=''):
        pct = D(str(pct))
        if not (D(0) <= pct <= D(100)): raise ValueError('শতাংশ ০ থেকে ১০০')
        old = self.categories.get(name)
        self.categories[name] = pct
        self.log.append(dict(at=now, by=by, key=f'category:{name}', old=old, new=pct, reason=reason))

    def set_return_policy(self, name, no_return, by, now, reason=''):
        if name not in self.categories: raise KeyError('এই ক্যাটাগরি নেই')
        if not isinstance(no_return, bool): raise ValueError('চালু/বন্ধ হতে হবে')
        old = self.noreturn.get(name, False)
        self.noreturn[name] = no_return
        self.log.append(dict(at=now, by=by, key=f'noreturn:{name}', old=old, new=no_return, reason=reason))

    KINDS = ('goods', 'timed', 'listing')

    def set_kind(self, name, kind, by, now, reason=''):
        if name not in self.categories: raise KeyError('এই ক্যাটাগরি নেই')
        if kind not in self.KINDS: raise ValueError('goods, timed বা listing')
        old = self.kinds.get(name, 'goods'); self.kinds[name] = kind
        self.log.append(dict(at=now, by=by, key=f'kind:{name}', old=old, new=kind, reason=reason))

    def set_cancel(self, name, steps, by, now, reason=''):
        """steps: [(ঘণ্টা, ফেরত%)] — শুরুর অন্তত এত ঘণ্টা আগে বাতিল করলে এত % ফেরত। বাকি সময়ে ০%।"""
        if self.kinds.get(name) != 'timed': raise ValueError('শুধু সময় ধরে সেবায় বাতিলের ধাপ বসে')
        st = sorted(((int(h), D(str(p))) for h, p in steps), key=lambda x: -x[0])
        for h, p in st:
            if h < 0 or not (D(0) <= p <= D(100)): raise ValueError('ঘণ্টা ০-এর ওপরে, শতাংশ ০ থেকে ১০০')
        for a, b in zip(st, st[1:]):
            if a[1] < b[1]: raise ValueError('দেরিতে বাতিলে বেশি ফেরত হতে পারে না')
        old = self.cancel.get(name); self.cancel[name] = st
        self.log.append(dict(at=now, by=by, key=f'cancel:{name}', old=old, new=st, reason=reason))

    def set_listing_fee(self, name, fee, by, now, reason=''):
        if self.kinds.get(name) != 'listing': raise ValueError('শুধু তালিকা ধরনে ফি বসে')
        fee = D(str(fee))
        if fee < 0: raise ValueError('ফি ঋণাত্মক হয় না')
        old = self.listing_fee.get(name); self.listing_fee[name] = fee
        self.log.append(dict(at=now, by=by, key=f'listing_fee:{name}', old=old, new=fee, reason=reason))

    AD_PACKAGES = (1, 3, 7, 10)   # সাপ্লায়ারের প্রোডাক্ট-বিজ্ঞাপন প্যাকেজ (ছবির সংখ্যা)

    def set_ad_package(self, size, fee, days, by, now, reason=''):
        """size: প্যাকেজের ছবির সংখ্যা (১/৩/৭/১০); fee ও days দুটোই অ্যাডমিন-এডিটেবল।"""
        if size not in self.AD_PACKAGES:
            raise ValueError('বিজ্ঞাপন প্যাকেজ ১, ৩, ৭ বা ১০ ছবির হতে হবে')
        fee = D(str(fee)); days = int(days)
        if fee < 0:
            raise ValueError('ফি ঋণাত্মক হয় না')
        if days <= 0:
            raise ValueError('মেয়াদ অন্তত ১ দিন হতে হবে')
        old = (self.ad_fee.get(size), self.ad_days.get(size))
        self.ad_fee[size] = fee
        self.ad_days[size] = days
        self.log.append(dict(at=now, by=by, key=f'ad_package:{size}', old=old, new=(fee, days), reason=reason))

    def set_delivery_tiers(self, tiers, by, now, reason=''):
        """tiers: [(সর্বোচ্চ কিমি, মোট চার্জ, রাইডারের ভাগ)] — দূরত্ব অনুযায়ী রাইডার-ডেলিভারির চার্জ ও বণ্টন।
        এই সীমার বাইরের দূরত্বে এখন ডেলিভারি সার্ভিস নেই।"""
        st = sorted(((D(str(km)), D(str(total)), D(str(rider))) for km, total, rider in tiers), key=lambda x: x[0])
        if not st:
            raise ValueError('অন্তত একটা স্তর দিতে হবে')
        for km, total, rider in st:
            if km <= 0:
                raise ValueError('দূরত্ব (কিমি) ধনাত্মক হতে হবে')
            if total < 0 or rider < 0:
                raise ValueError('চার্জ ঋণাত্মক হয় না')
            if rider > total:
                raise ValueError('রাইডারের ভাগ মোট চার্জের বেশি হতে পারে না')
        for a, b in zip(st, st[1:]):
            if a[0] >= b[0]:
                raise ValueError('দূরত্বের স্তরগুলো একটার চেয়ে আরেকটা বড় হতে হবে, ডুপ্লিকেট চলবে না')
        old = self.delivery_tiers
        self.delivery_tiers = st
        self.log.append(dict(at=now, by=by, key='delivery_tiers', old=old, new=st, reason=reason))

    def delivery_charge_for(self, km):
        """দূরত্ব (কিমি) অনুযায়ী (মোট চার্জ, রাইডারের ভাগ, কোম্পানির ভাগ) — স্তরের বাইরে হলে ValueError।"""
        km = D(str(km))
        for max_km, total, rider in self.delivery_tiers:
            if km <= max_km:
                return total, rider, total - rider
        raise ValueError('এই দূরত্বে এখন ডেলিভারি সার্ভিস নেই')

    def set_enabled(self, name, on, by, now, reason=''):
        if name not in self.categories: raise KeyError('এই ক্যাটাগরি নেই')
        if self.kinds.get(name) == 'listing' and on and not reason: raise ValueError('তালিকা ক্যাটাগরি খুলতে কাগজ যাচাইয়ের কারণ লিখুন')
        old = self.enabled.get(name, True); self.enabled[name] = bool(on)
        self.log.append(dict(at=now, by=by, key=f'enabled:{name}', old=old, new=bool(on), reason=reason))

    def is_open(self, name):
        # তালিকা ধরন অনুমতি ছাড়া বন্ধ; বাকিগুলো আগে থেকে খোলা
        return self.enabled.get(name, self.kinds.get(name, 'goods') != 'listing')

    def refund_pct(self, name, hours_before):
        """শুরুর hours_before ঘণ্টা আগে বাতিলে কত % ফেরত।"""
        for h, p in self.cancel.get(name, []):
            if hours_before >= h: return p
        return D(0)

    def return_rule(self, category, product_no_return=None):
        """পণ্যের ফেরতের ধরন: 'window' (৭২ ঘণ্টায় আবেদন) বা 'none' (ফেরত নেই, দরজায় দেখে নিতে হবে)।
        পণ্যে আলাদা করে বসালে সেটাই চলে, নইলে ক্যাটাগরির।"""
        nr = product_no_return if product_no_return is not None else self.noreturn.get(category, False)
        return 'none' if nr else 'window'

    def can_claim_return(self, rule, reason):
        """reason: defect, wrong, mind, hidden। 'none' পণ্যে শুধু hidden, তাও সুইচ চালু থাকলে।"""
        if rule == 'window': return reason in ('defect', 'wrong', 'mind')
        return reason == 'hidden' and bool(self.val['return_hidden_defect_claim'])

    def points_for(self, price, category):
        """বিক্রয়মূল্য × ক্যাটাগরি % = কমিশন (ন্যূনতম কমিশনের নিচে নামে না);
        পয়েন্ট = কমিশন ÷ ৩০, চার দশমিক ঘর পর্যন্ত (নিচের ছাঁটা অংশ কোম্পানির)।"""
        c = D(str(price)) * self.categories[category] / D(100)
        c = max(c, D(str(self.val['min_commission'])))
        return (c / D(30)).quantize(D('0.0001'), ROUND_FLOOR), c

    def pending_legal(self):
        return [s.label for k, s in self.defs.items() if s.legal]

    # ---- ইঞ্জিনের কনফিগ ----
    def to_config(self):
        v = self.val
        return Config(depth=v['depth'], daily_cap=D(v['daily_cap']), hold_hours=v['hold_hours'],
                      referral_per_point=D(v['referral_per_point']), refer_matching=D(v['refer_matching']),
                      straight_total=D(v['straight_total']), gpsm_rate=D(v['gpsm_rate']),
                      own_points_drop=v['own_points_drop'], company_gets_gpsm=v['company_gets_gpsm'],
                      week_days=v['week_days'], block_after_days=v['block_after_days'],
                      lock_expiry_to_company=v['lock_expiry_to_company'],
                      new_account_wait_hours=v['new_account_wait_hours'],
                      tds_enabled=v['tds_enabled'], tds_rate=D(str(v['tds_rate'])), tds_rate_no_tin=D(str(v['tds_rate_no_tin'])),
                      tin_limit=(D(str(v['tin_limit'])) if v['tin_limit'] is not None else None),
                      tin_yellow_pct=v['tin_yellow_pct'], tin_red_pct=v['tin_red_pct'],
                      mlm_active=v['mlm_active'],
                      cash_withdraw_office_enabled=v['cash_withdraw_office_enabled'],
                      cash_withdraw_shop_enabled=v['cash_withdraw_shop_enabled'])
