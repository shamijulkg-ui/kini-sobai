"""টেস্টের জন্য নমুনা ডেটা দিয়ে ইঞ্জিন তৈরি করে, demo.db-তে সেভ করে।
দ্বিতীয়বার চালালে পুরনো demo.db থাকলে সেটাই আবার খোলে — নতুন করে বানায় না।
"""
import os, random, sys
from datetime import datetime, timedelta
from decimal import Decimal as D

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from service import Service

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'demo.db')

NAMES = ['রহিম', 'করিম', 'জামাল', 'কামাল', 'সালমা', 'ফাতেমা', 'নিলয়', 'তানভীর', 'রাকিব', 'সুমি',
         'আলো', 'হাসান', 'জুঁই', 'মিঠুন', 'শান্তা', 'রাফি', 'তিশা', 'ওমর', 'লিমা', 'সজীব',
         'নয়ন', 'রুমা', 'ইমন', 'মৌ', 'শুভ', 'পলি', 'আরিফ', 'নদী', 'তপু', 'হিয়া',
         'বাবু', 'মিতু', 'রাজু', 'তৃষা', 'সোহান', 'নওশিন', 'আকাশ', 'রিয়া', 'ফাহিম', 'ঝুমা']


def build():
    T0 = datetime(2026, 9, 1, 10, 0)
    s = Service(DB_PATH)
    s.join(T0, 'C', company=True)
    s.set_category(T0, 'super', 10, 'বাবু', reason='চালু')
    s.set_category(T0, 'electronics', 8, 'বাবু', reason='চালু')
    s.set_category(T0, 'fashion', 12, 'বাবু', reason='চালু')

    s.join(T0, 'BABU', 'C')
    s.preregister(T0, 'BABU', 'বাবু', phone='01711000000')
    s.activate_registration(T0, 'BABU', division='ঢাকা', district='ঢাকা', upazila='মিরপুর', thana='মিরপুর', address='ঢাকা', nid='NID-BABU')
    s.pass_training(T0, 'BABU')  # ডেমো ডেটা: কুইজ-ট্রেনিং আগে থেকেই পাস করা ধরে নেওয়া হলো

    # সাধারণ (নন-মেম্বার) ওয়েবসাইট কাস্টমার — শুধু join() করা, কখনো সদস্য হিসেবে activate হয়নি।
    # কয়েন/ভাউচার সিস্টেম টেস্ট করার জন্য এই আইডি দিয়ে লগইন করা যাবে (নমুনা আইডি: GUEST1)।
    s.join(T0, 'GUEST1', 'C')

    rnd = random.Random(42)
    ids, frontier, n = [], ['BABU'], 0
    for lvl in range(4):
        nxt = []
        for p in frontier:
            for k in range(3):
                n += 1
                mid = f'M{n}'
                at = T0 + timedelta(days=rnd.randint(0, 20))
                s.join(at, mid, p)
                name = rnd.choice(NAMES)
                s.preregister(at, mid, name, phone=f'017{rnd.randint(10000000,99999999)}')
                s.activate_registration(at, mid, division='ঢাকা', district='ঢাকা', upazila='মিরপুর', thana='মিরপুর', address='ঢাকা', nid=f'NID-{mid}')
                s.pass_training(at, mid)  # ডেমো ডেটা: কুইজ-ট্রেনিং আগে থেকেই পাস করা ধরে নেওয়া হলো
                ids.append(mid)
                nxt.append(mid)
        frontier = nxt

    s.register_supplier(T0, 'SHOP1', 'করিম সুপারশপ', kind='individual', nid='SNID1', account='বিকাশ-শপ', division='ঢাকা', district='ঢাকা', upazila='মিরপুর', thana='মিরপুর', area='মিরপুর-১০')
    s.give_supplier_consent(T0, 'SHOP1')
    s.approve_supplier(T0, 'SHOP1', 'বাবু', 'কাগজ ঠিক আছে')
    s.add_product(T0, 'P1', 'SHOP1', 'super', 'চাল ৫ কেজি', 320)
    s.approve_product(T0, 'P1', 'বাবু', reason='যাচাই করা হয়েছে')
    # ফিজিক্যাল পার্টনার হিসেবে SHOP1-এর নিজস্ব কমিশন % (দোকানের গড় মার্জিন অনুযায়ী, অ্যাডমিন ঠিক করেছে)
    s.set_category(T0, 'SHOP1', 9, 'বাবু', reason='ফিজিক্যাল পার্টনারের নিজস্ব %')

    # ডেমো: SHOP1-কে অ্যাডমিন হোলসেলার হিসেবে যাচাই করেছে, আর P1-এ পাইকারি দামের ধাপ বসানো আছে
    # (/wholesale পাতায় দেখানোর জন্য বাস্তবসম্মত নমুনা)
    s.set_supplier_type(T0, 'SHOP1', 'wholesale', by='বাবু', reason='কাগজ/ব্যবসার আকার দেখে যাচাই করা হয়েছে')
    s.set_price_tiers(T0, 'P1', [(5, 300), (10, 280)])

    # নতুন প্রোডাক্ট, এখনো অ্যাডমিন অনুমোদন করেনি (অ্যাডমিন টেস্ট পাতার জন্য পেন্ডিং নমুনা)
    s.add_product(T0 + timedelta(days=5), 'P2', 'SHOP1', 'super', 'ডাল ১ কেজি', 140)

    # SHOP1-এর এই সপ্তাহের VAT চালান ইচ্ছাকৃতভাবে জমা দেওয়া হয়নি —
    # অ্যাডমিন সাপ্লায়ার পাতায় পাওনা-আটকে-থাকার অবস্থাটা দেখা যাবে, "জমা হয়েছে মার্ক করো" চাপলেই পাওনা আসবে।

    # প্রোডাক্ট-বিজ্ঞাপন প্যাকেজ (১/৩/৭/১০ ছবি) — ফি ও মেয়াদ অ্যাডমিন সেটিংস থেকে বদলানো যায়
    s.set_ad_package(T0, 1, 50, 3, 'বাবু', reason='প্রাথমিক মূল্য')
    s.set_ad_package(T0, 3, 120, 7, 'বাবু', reason='প্রাথমিক মূল্য')
    s.set_ad_package(T0, 7, 250, 15, 'বাবু', reason='প্রাথমিক মূল্য')
    s.set_ad_package(T0, 10, 400, 30, 'বাবু', reason='প্রাথমিক মূল্য')

    s.add_product(T0 + timedelta(days=6), 'P3', 'SHOP1', 'super', 'বিস্কুট প্যাকেট', 90)
    s.approve_product(T0 + timedelta(days=6), 'P3', 'বাবু', reason='যাচাই করা হয়েছে')

    # অনুমোদনের অপেক্ষায় থাকা একটা নমুনা পার্টনার (অ্যাডমিন টেস্ট পাতার জন্য)
    s.register_supplier(T0, 'SHOP2', 'নিলয় স্টোর', kind='individual', nid='SNID2', account='বিকাশ-নিলয়', division='ঢাকা', district='ঢাকা', upazila='মিরপুর', thana='মিরপুর', area='মিরপুর-১০')
    s.give_supplier_consent(T0, 'SHOP2')

    # ---------- হোটেল ও কোর্স (সময়-ভিত্তিক সেবা) ----------
    s.set_category(T0, 'হোটেল', 10, 'বাবু', reason='চালু')
    s.set_kind(T0, 'হোটেল', 'timed', 'বাবু')
    s.set_cancel(T0, 'হোটেল', [(72, 100), (24, 50)], 'বাবু', reason='ডিফল্ট: ৩ দিন পূর্ণ, ১ দিন অর্ধেক')
    s.set_category(T0, 'কোর্স', 10, 'বাবু', reason='চালু')
    s.set_kind(T0, 'কোর্স', 'timed', 'বাবু')
    s.set_cancel(T0, 'কোর্স', [(72, 100)], 'বাবু', reason='ডিফল্ট: ৩ দিন পূর্ণ')

    s.register_supplier(T0, 'HOTEL_SUP1', 'সি বিচ রিসোর্ট', kind='business',
                         trade_licence='TL-SB1', tin='TIN-SB1', vat_reg='VAT-SB1', account='ব্যাংক-সিবিচ', division='ঢাকা', district='ঢাকা', upazila='মিরপুর', thana='মিরপুর', area='মিরপুর-১০')
    s.give_supplier_consent(T0, 'HOTEL_SUP1'); s.approve_supplier(T0, 'HOTEL_SUP1', 'বাবু')
    s.add_product(T0, 'HOTEL1', 'HOTEL_SUP1', 'হোটেল', 'ডিলাক্স রুম (কক্সবাজার)', 3500, capacity=3)
    s.approve_product(T0, 'HOTEL1', 'বাবু', reason='যাচাই করা হয়েছে')
    s.add_product(T0, 'HOTEL2', 'HOTEL_SUP1', 'হোটেল', 'সুইট রুম (কক্সবাজার)', 6000, capacity=1)
    s.approve_product(T0, 'HOTEL2', 'বাবু', reason='যাচাই করা হয়েছে')

    s.register_supplier(T0, 'COURSE_SUP1', 'স্কিলআপ একাডেমি', kind='individual', nid='SNID3', account='বিকাশ-স্কিলআপ', division='ঢাকা', district='ঢাকা', upazila='মিরপুর', thana='মিরপুর', area='মিরপুর-১০')
    s.give_supplier_consent(T0, 'COURSE_SUP1'); s.approve_supplier(T0, 'COURSE_SUP1', 'বাবু')
    s.add_product(T0, 'COURSE1', 'COURSE_SUP1', 'কোর্স', 'এক্সেল বেসিক টু অ্যাডভান্স', 1500, capacity=20)
    s.approve_product(T0, 'COURSE1', 'বাবু', reason='যাচাই করা হয়েছে')
    s.add_product(T0, 'COURSE2', 'COURSE_SUP1', 'কোর্স', 'জাপানি ভাষা শিক্ষা (বেসিক)', 2500, capacity=15)
    s.approve_product(T0, 'COURSE2', 'বাবু', reason='যাচাই করা হয়েছে')
    s.add_product(T0, 'COURSE3', 'COURSE_SUP1', 'কোর্স', 'কোরিয়ান ভাষা শিক্ষা (বেসিক)', 2500, capacity=15)
    s.approve_product(T0, 'COURSE3', 'বাবু', reason='যাচাই করা হয়েছে')
    s.add_product(T0, 'COURSE4', 'COURSE_SUP1', 'কোর্স', 'স্পোকেন ইংলিশ', 1800, capacity=25)
    s.approve_product(T0, 'COURSE4', 'বাবু', reason='যাচাই করা হয়েছে')
    s.add_product(T0, 'COURSE5', 'COURSE_SUP1', 'কোর্স', 'ডিজিটাল মার্কেটিং', 3000, capacity=20)
    s.approve_product(T0, 'COURSE5', 'বাবু', reason='যাচাই করা হয়েছে')

    # ---------- কুরিয়ার সেবা (কুরিয়ার পার্টনার কাস্টমারকে সরাসরি পার্সেল সেবা বিক্রি করলে) ----------
    s.set_category(T0, 'কুরিয়ার সেবা', 10, 'বাবু', reason='চালু')
    s.register_supplier(T0, 'CR_DEMO1', 'র‍্যাপিড এক্সপ্রেস কুরিয়ার', kind='business',
                         trade_licence='TL-RE1', tin='TIN-RE1', vat_reg='VAT-RE1', account='ব্যাংক-র‍্যাপিড', division='ঢাকা', district='ঢাকা', upazila='মিরপুর', thana='মিরপুর', area='মিরপুর-১০')
    s.give_supplier_consent(T0, 'CR_DEMO1'); s.approve_supplier(T0, 'CR_DEMO1', 'বাবু')
    s.add_product(T0, 'CRSVC1', 'CR_DEMO1', 'কুরিয়ার সেবা', 'ঢাকার মধ্যে পার্সেল (৫ কেজি পর্যন্ত)', 60)
    s.approve_product(T0, 'CRSVC1', 'বাবু', reason='যাচাই করা হয়েছে')
    s.add_product(T0, 'CRSVC2', 'CR_DEMO1', 'কুরিয়ার সেবা', 'ঢাকার বাইরে পার্সেল (৫ কেজি পর্যন্ত)', 120)
    s.approve_product(T0, 'CRSVC2', 'বাবু', reason='যাচাই করা হয়েছে')

    # নমুনা একটা বুকিং, যাতে ক্যালেন্ডারে কিছু তারিখ 'বুক হয়ে গেছে' দেখা যায়
    hotel_demo_start = datetime.now() + timedelta(days=10)
    s.book_service(T0, 'HBK1', 'M1', 'HOTEL1', 1, start_at=hotel_demo_start, end_at=hotel_demo_start + timedelta(days=2))

    buyers = ['BABU'] + ids
    for m in buyers:
        if rnd.random() < 0.85:
            at = T0 + timedelta(days=rnd.randint(1, 60), hours=rnd.randint(0, 20))
            pts = rnd.choice([1, 1, 1, 2, 3])
            try:
                s.buy(at, f'o{m}', m, pts)
            except Exception:
                pass

    now = datetime(2026, 11, 25, 9, 0)
    s.advance(now)

    # বিজ্ঞাপন বাস্তব আজকের তারিখের কাছাকাছি সময়ে তৈরি হয় যাতে মেয়াদ এখনই শেষ হয়ে না যায়
    ad_at = datetime.now()
    s.create_ad(ad_at, 'AD1', 'P1', 1, 50, note='বিকাশ ট্রানজেকশন: 8N7X2K')
    s.verify_ad_payment(ad_at, 'AD1')   # সক্রিয়, মার্কেট পাতার স্পনসরড ব্যানারে দেখা যাবে
    s.create_ad(ad_at, 'AD2', 'P3', 3, 120, note='নগদ ট্রানজেকশন: 55KD91')   # ইচ্ছাকৃতভাবে পেমেন্ট-অপেক্ষায় রাখা হলো

    e = s._eng()
    for m in ['M1', 'M2', 'M4', 'M5', 'M9', 'M13', 'BABU']:
        if m in e.m and e.balance(m) > D('50'):
            try:
                s.add_account(T0 + timedelta(days=30), m, f'বিকাশ ০১৭••••{rnd.randint(1000,9999)}')
            except Exception:
                pass
    return s


def get_service():
    if os.path.exists(DB_PATH):
        return Service(DB_PATH)
    return build()


if __name__ == '__main__':
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    s = build()
    print('নমুনা ডেটা তৈরি হলো:', DB_PATH)
    print('লগইন করার জন্য কিছু আইডি: BABU, M1, M2, M3, M5, M10')
