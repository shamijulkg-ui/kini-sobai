"""কিনি সবাই: সদস্যের ওয়েব অ্যাপ (প্রথম ধাপ — কাঠামো + লগইন + Main পেজ)।
ব্যাকএন্ডের service.py/engine.py হুবহু ব্যবহার করা হয়েছে, নতুন কোনো হিসাব এখানে নেই।
টেস্টের জন্য OTP ছাড়া সহজ লগইন (শুধু মেম্বার আইডি) — আসল হোস্টিংয়ে ডেভেলপার আসল OTP বসাবেন।
"""
import os
import re
import time
import uuid
from datetime import datetime, timedelta
from decimal import Decimal as D, InvalidOperation

from flask import Flask, flash, redirect, render_template, request, session, url_for, jsonify, send_from_directory
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

from seed import get_service
from market import haversine_km, ean13_bars
from training_content import LESSONS, QUIZ

app = Flask(__name__)
# ৭ ডিসেম্বর: আসল হোস্টিং (Render)-এ SECRET_KEY এনভায়রনমেন্ট ভ্যারিয়েবল থেকে নেওয়া হবে (র‍্যান্ডম, গোপন);
# লোকালি/টেস্টে সেট করা না থাকলে পুরোনো ডেভ-ভ্যালুই ব্যবহার হবে, আচরণ অপরিবর্তিত।
app.secret_key = os.environ.get('SECRET_KEY', 'dev-only-not-secret')

PRODUCT_IMAGE_DIR = os.path.join(app.root_path, 'static', 'uploads', 'products')
PRODUCT_IMAGE_EXTS = {'jpg', 'jpeg', 'png', 'webp'}
PRODUCT_IMAGE_MAX_BYTES = 5 * 1024 * 1024  # ৫ মেগাবাইট


def _save_product_image(file_storage, pid):
    """আপলোড করা ছবির ফাইল যাচাই করে static/uploads/products/-এ সংরক্ষণ করে, সংরক্ষিত ফাইলের নাম ফেরত দেয়।
    শুধু ফাইলের ধরন (jpg/png/webp) ও আকার (৫ মেগাবাইটের মধ্যে) যাচাই হয় — ছবি আসলেই পরিষ্কার কিনা সেটা
    সার্ভার বিচার করে না, অ্যাডমিন প্রোডাক্ট অনুমোদনের সময় নিজে চোখে দেখে বিচার করে।"""
    filename = secure_filename(file_storage.filename or '')
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext not in PRODUCT_IMAGE_EXTS:
        raise ValueError('শুধু jpg, jpeg, png বা webp ছবি আপলোড করা যাবে।')
    data = file_storage.read()
    if len(data) > PRODUCT_IMAGE_MAX_BYTES:
        raise ValueError('ছবির আকার ৫ মেগাবাইটের বেশি হতে পারবে না।')
    if len(data) == 0:
        raise ValueError('ছবি খালি/নষ্ট মনে হচ্ছে, আবার চেষ্টা করো।')
    os.makedirs(PRODUCT_IMAGE_DIR, exist_ok=True)
    out_name = f'{pid}.{ext}'
    with open(os.path.join(PRODUCT_IMAGE_DIR, out_name), 'wb') as f:
        f.write(data)
    return out_name


SETTLEMENT_PROOF_DIR = os.path.join(app.root_path, 'static', 'uploads', 'settlement_proofs')


def _save_proof_photo(file_storage, shop, day):
    """দৈনিক হিসাব মেলানোর পেমেন্ট-প্রমাণের স্ক্রিনশট/স্লিপ ছবি — একই যাচাই নিয়ম প্রোডাক্ট ছবির মতোই।"""
    filename = secure_filename(file_storage.filename or '')
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext not in PRODUCT_IMAGE_EXTS:
        raise ValueError('শুধু jpg, jpeg, png বা webp ছবি আপলোড করা যাবে।')
    data = file_storage.read()
    if len(data) > PRODUCT_IMAGE_MAX_BYTES:
        raise ValueError('ছবির আকার ৫ মেগাবাইটের বেশি হতে পারবে না।')
    if len(data) == 0:
        raise ValueError('ছবি খালি/নষ্ট মনে হচ্ছে, আবার চেষ্টা করো।')
    os.makedirs(SETTLEMENT_PROOF_DIR, exist_ok=True)
    out_name = f'{shop}_{day}_{uuid.uuid4().hex[:6]}.{ext}'
    with open(os.path.join(SETTLEMENT_PROOF_DIR, out_name), 'wb') as f:
        f.write(data)
    return out_name


REVIEW_PHOTO_DIR = os.path.join(app.root_path, 'static', 'uploads', 'reviews')


def _save_review_photo(file_storage, rid):
    """রিভিউর সাথে ঐচ্ছিক ছবি — একই যাচাই নিয়ম প্রোডাক্ট ছবির মতোই।"""
    filename = secure_filename(file_storage.filename or '')
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext not in PRODUCT_IMAGE_EXTS:
        raise ValueError('শুধু jpg, jpeg, png বা webp ছবি আপলোড করা যাবে।')
    data = file_storage.read()
    if len(data) > PRODUCT_IMAGE_MAX_BYTES:
        raise ValueError('ছবির আকার ৫ মেগাবাইটের বেশি হতে পারবে না।')
    if len(data) == 0:
        raise ValueError('ছবি খালি/নষ্ট মনে হচ্ছে, আবার চেষ্টা করো।')
    os.makedirs(REVIEW_PHOTO_DIR, exist_ok=True)
    out_name = f'{rid}_{uuid.uuid4().hex[:6]}.{ext}'
    with open(os.path.join(REVIEW_PHOTO_DIR, out_name), 'wb') as f:
        f.write(data)
    return out_name

AD_PHOTO_DIR = os.path.join(app.root_path, 'static', 'uploads', 'ads')
AD_VIDEO_DIR = os.path.join(app.root_path, 'static', 'uploads', 'ad_videos')
AD_VIDEO_EXTS = {'mp4', 'webm', 'mov'}
AD_VIDEO_MAX_BYTES = 30 * 1024 * 1024  # ৩০ মেগাবাইট — ছোট প্রোমো ভিডিওর জন্য যথেষ্ট


def _save_ad_photo(file_storage, aid, i):
    """বিজ্ঞাপনের ছবি — প্রোডাক্ট-ছবির মতোই যাচাই নিয়ম।"""
    filename = secure_filename(file_storage.filename or '')
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext not in PRODUCT_IMAGE_EXTS:
        raise ValueError('শুধু jpg, jpeg, png বা webp ছবি আপলোড করা যাবে।')
    data = file_storage.read()
    if len(data) > PRODUCT_IMAGE_MAX_BYTES:
        raise ValueError('ছবির আকার ৫ মেগাবাইটের বেশি হতে পারবে না।')
    if len(data) == 0:
        raise ValueError('ছবি খালি/নষ্ট মনে হচ্ছে, আবার চেষ্টা করো।')
    os.makedirs(AD_PHOTO_DIR, exist_ok=True)
    out_name = f'{aid}_{i}.{ext}'
    with open(os.path.join(AD_PHOTO_DIR, out_name), 'wb') as f:
        f.write(data)
    return out_name


def _save_ad_video(file_storage, aid):
    """বিজ্ঞাপনের ঐচ্ছিক ছোট প্রোমো ভিডিও (mp4/webm/mov, সর্বোচ্চ ৩০ মেগাবাইট)।"""
    filename = secure_filename(file_storage.filename or '')
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext not in AD_VIDEO_EXTS:
        raise ValueError('শুধু mp4, webm বা mov ভিডিও আপলোড করা যাবে।')
    data = file_storage.read()
    if len(data) > AD_VIDEO_MAX_BYTES:
        raise ValueError('ভিডিওর আকার ৩০ মেগাবাইটের বেশি হতে পারবে না।')
    if len(data) == 0:
        raise ValueError('ভিডিও খালি/নষ্ট মনে হচ্ছে, আবার চেষ্টা করো।')
    os.makedirs(AD_VIDEO_DIR, exist_ok=True)
    out_name = f'{aid}.{ext}'
    with open(os.path.join(AD_VIDEO_DIR, out_name), 'wb') as f:
        f.write(data)
    return out_name


SHOP_PHOTO_DIR = os.path.join(app.root_path, 'static', 'uploads', 'shop_photos')
SHOP_VIDEO_DIR = os.path.join(app.root_path, 'static', 'uploads', 'shop_videos')


def _save_shop_photo(file_storage, sid):
    """দোকানের নিজের পরিচিতি-ছবি — প্রোডাক্ট-ছবির মতোই যাচাই নিয়ম।"""
    filename = secure_filename(file_storage.filename or '')
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext not in PRODUCT_IMAGE_EXTS:
        raise ValueError('শুধু jpg, jpeg, png বা webp ছবি আপলোড করা যাবে।')
    data = file_storage.read()
    if len(data) > PRODUCT_IMAGE_MAX_BYTES:
        raise ValueError('ছবির আকার ৫ মেগাবাইটের বেশি হতে পারবে না।')
    if len(data) == 0:
        raise ValueError('ছবি খালি/নষ্ট মনে হচ্ছে, আবার চেষ্টা করো।')
    os.makedirs(SHOP_PHOTO_DIR, exist_ok=True)
    out_name = f'{sid}_{uuid.uuid4().hex[:6]}.{ext}'
    with open(os.path.join(SHOP_PHOTO_DIR, out_name), 'wb') as f:
        f.write(data)
    return out_name


def _save_shop_video(file_storage, sid):
    """দোকানের নিজের পরিচিতি-ভিডিও — বিজ্ঞাপন-ভিডিওর মতোই যাচাই নিয়ম (mp4/webm/mov, সর্বোচ্চ ৩০ মেগাবাইট)।"""
    filename = secure_filename(file_storage.filename or '')
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext not in AD_VIDEO_EXTS:
        raise ValueError('শুধু mp4, webm বা mov ভিডিও আপলোড করা যাবে।')
    data = file_storage.read()
    if len(data) > AD_VIDEO_MAX_BYTES:
        raise ValueError('ভিডিওর আকার ৩০ মেগাবাইটের বেশি হতে পারবে না।')
    if len(data) == 0:
        raise ValueError('ভিডিও খালি/নষ্ট মনে হচ্ছে, আবার চেষ্টা করো।')
    os.makedirs(SHOP_VIDEO_DIR, exist_ok=True)
    out_name = f'{sid}_{uuid.uuid4().hex[:6]}.{ext}'
    with open(os.path.join(SHOP_VIDEO_DIR, out_name), 'wb') as f:
        f.write(data)
    return out_name


_service = None


def svc():
    global _service
    if _service is None:
        _service = get_service()
    return _service


def now():
    return datetime.now()


@app.context_processor
def _inject_notif_count():
    """বেল আইকনে কয়টা না-পড়া নোটিফিকেশন আছে তা প্রতিটা পাতায় দেখানোর জন্য — কাস্টমার ও দোকানদার দুটোই।"""
    ctx = dict(notif_unread_count=0, supplier_notif_unread_count=0, cart_count=0)
    mid = session.get('mid')
    if mid and mid != 'BABU':
        try:
            ctx['notif_unread_count'] = svc().notifications_unread_count(mid)
        except Exception:
            pass
        try:
            ctx['cart_count'] = svc().cart_count(mid)
        except Exception:
            pass
    sid = session.get('sid')
    if sid:
        try:
            ctx['supplier_notif_unread_count'] = svc().supplier_notifications_unread_count(sid)
        except Exception:
            pass
    ctx['admin_support_pending_count'] = 0
    if session.get('admin_verified'):
        try:
            ctx['admin_support_pending_count'] = svc().support_pending_reply_count()
        except Exception:
            pass
    # ১১ ডিসেম্বর: কমিশন % চূড়ান্ত করার মতো স্পর্শকাতর ফর্ম অ্যাডমিন-অনলি দেখানোর জন্য টেমপ্লেটে ফ্ল্যাগ
    ctx['is_full_admin'] = bool(session.get('mid') == ADMIN_MID and session.get('admin_verified'))
    return ctx


ADMIN_MID = 'BABU'  # টেস্ট মোডে: BABU আইডি দিয়ে লগইন করলে অ্যাডমিন হিসেবে গণ্য
ADMIN_TEST_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'admin123')  # ১২ ডিসেম্বর: কোডে লিখে রাখলে
# গিটহাবে (পাবলিক) ঝুঁকি থাকে, তাই আসল পাসওয়ার্ড রেন্ডারের এনভায়রনমেন্ট ভ্যারিয়েবলে (ADMIN_PASSWORD)
# রাখা হয়েছে, কোড শুধু ওখান থেকে পড়ে — না পেলে টেস্ট মোডের admin123 দিয়ে চলে
STAFF_OPEN_ENDPOINTS = {'staff_login', 'staff_verify_otp',
                         'staff_forgot_password', 'staff_forgot_password_verify'}  # ১২ ডিসেম্বর: পাসওয়ার্ড-ভুলে-গেলে রিসেট, লগইনের আগেই দরকার


def current_staff_actor():
    """১১ ডিসেম্বর: এই মুহূর্তে কে অ্যাডমিন/মডারেটর-পাতায় কাজ করছে তার আসল আইডি — অনুমোদন/পরিবর্তনের
    লগে সঠিক ব্যক্তির নাম রাখার জন্য। আগে সবসময় ভুলভাবে ADMIN_MID হার্ডকোড করা ছিল, মডারেটর করলেও।"""
    if session.get('mid') == ADMIN_MID and session.get('admin_verified'):
        return ADMIN_MID
    if session.get('stid') and session.get('staff_verified'):
        return session['stid']
    return ADMIN_MID  # নিরাপদ ফলব্যাক, বাস্তবে এই অবস্থায় পাতাতেই ঢোকা যেত না


def check_admin_password(pw):
    """১২ ডিসেম্বর: অ্যাডমিন নিজে অ্যাপ থেকে পাসওয়ার্ড বদলে থাকলে (s.admin_password_hash সেট থাকলে)
    সেটাই আসল পাসওয়ার্ড — না থাকলে রেন্ডারের ADMIN_PASSWORD এনভায়রনমেন্ট ভ্যারিয়েবল (বা টেস্ট মোডের
    admin123) দিয়ে চলে।"""
    s = svc()
    if s.admin_password_hash:
        return check_password_hash(s.admin_password_hash, pw)
    return pw == ADMIN_TEST_PASSWORD


def otp_flash(code, has_email):
    """১২ ডিসেম্বর: ইমেইল সেট থাকলে ওটিপি সত্যিই ইমেইলে চলে গেছে, তাই কোড স্ক্রিনে দেখানো হয় না।
    না থাকলে এখনো টেস্ট মোড (আসল SMS নেই), তাই কোড ফ্ল্যাশেই দেখানো হয়।"""
    if has_email:
        flash('তোমার ইমেইলে যাচাই কোড পাঠানো হয়েছে।', 'success')
    else:
        flash(f'টেস্ট মোড (আসল SMS নেই) — তোমার কোড: {code}', 'success')

# ১১ ডিসেম্বর: প্রতিটা অ্যাডমিন-পাতা কোন ডিপার্টমেন্টের আওতায় — মডারেটরের সেই ডিপার্টমেন্টের
# অ্যাক্সেস থাকলেই শুধু ঢুকতে পারবে। অ্যাডমিন (BABU) সবসময় সব ডিপার্টমেন্টের পূর্ণ অ্যাক্সেস পায়,
# এই ম্যাপ তার ক্ষেত্রে প্রযোজ্য না। 'admin_dashboard' ইচ্ছাকৃতভাবে এখানে নেই — শুধু অ্যাডমিনের জন্য,
# মডারেটর হিট করলে নিজের moderator_home-এ পাঠানো হয়।
ADMIN_DEPARTMENT_OF_ENDPOINT = {
    'admin_growth_report': 'members_reports',
    'admin_members': 'members_reports',
    'admin_tree': 'members_reports',
    'admin_member_report': 'members_reports',
    'admin_withdraw_pay': 'withdrawals',
    'admin_withdraw_reject': 'withdrawals',
    'admin_withdrawals_page': 'withdrawals',
    'admin_fraud_decide': 'support',
    'admin_support': 'support',
    'admin_support_thread': 'support',
    'admin_product_chats': 'support',
    'admin_product_chat_thread': 'support',
    'admin_suppliers': 'suppliers',
    'admin_supplier_mark_paid': 'suppliers',
    'admin_supplier_approve': 'suppliers',
    'admin_register_physical_shop': 'suppliers',
    'admin_margin_proposals': 'suppliers',
    'admin_commission_propose': 'suppliers',  # ১১ ডিসেম্বর: মডারেটর শুধু প্রস্তাব দিতে পারে
    # admin_commission_request_otp ও admin_commission_set ইচ্ছাকৃতভাবে এই তালিকায় নেই — শুধু
    # অ্যাডমিন (BABU) নিজে চূড়ান্তভাবে কমিশন % বসাতে পারবে, কোনো মডারেটর না (ঘুষ খেয়ে কম কমিশন
    # দেওয়ার সুযোগ ঠেকানোর সুরক্ষা — মডারেটর শুধু প্রস্তাব দেয়, অ্যাডমিন ওটিপি দিয়ে চূড়ান্ত করে)
    'admin_supplier_challan': 'suppliers',
    'admin_supplier_set_type': 'suppliers',
    'admin_supplier_set_referrer': 'suppliers',
    'admin_riders_page': 'riders_couriers',
    'admin_rider_approve': 'riders_couriers',
    'admin_rider_settlement': 'riders_couriers',
    'admin_rider_settlement_upload': 'riders_couriers',
    'admin_courier_approve': 'riders_couriers',
    'admin_courier_set_primary': 'riders_couriers',
    'admin_dispatch': 'riders_couriers',
    'admin_dispatch_delivered': 'riders_couriers',
    'admin_notify_page': 'notify',
    'admin_settlement': 'settlement',
    'admin_settlement_upload': 'settlement',
    'admin_partner_dues': 'settlement',
    'admin_partner_set_mode': 'settlement',
    'admin_partner_topup': 'settlement',
    'admin_partner_ledger': 'settlement',
    'admin_partner_mark_paid': 'settlement',
    'admin_product_approve': 'products',
    'admin_products': 'products',
    'admin_price_request_decide': 'products',
    'admin_product_price_update': 'products',
    'admin_product_cancel_policy': 'products',
    'admin_bookings': 'products',
    'admin_booking_confirm': 'products',
    'admin_reviews': 'reviews',
    'admin_review_approve': 'reviews',
    'admin_review_delete': 'reviews',
    'admin_reviews_bulk_delete': 'reviews',
    'admin_ad_create': 'suppliers',    # admin_suppliers.html পাতার মধ্যেই দেখানো হয়
    'admin_ad_verify': 'suppliers',    # admin_suppliers.html পাতার মধ্যেই দেখানো হয়
    'admin_ad_package_update': 'settings',   # admin_settings.html পাতার মধ্যেই দেখানো হয়
    'admin_settings': 'settings',
    'admin_setting_update': 'settings',
    'admin_setting_toggle': 'settings',
    'admin_category_update': 'settings',
}


@app.before_request
def _advance_clock():
    """৭২ ঘণ্টার কনফার্ম, লক/ব্লক ইত্যাদি সময়-ভিত্তিক পরিবর্তনগুলো বাস্তব সময়ের সাথে সাথে ঘটার জন্য,
    প্রতিটা রিকোয়েস্টের শুরুতে ইঞ্জিনকে বর্তমান সময় পর্যন্ত এগিয়ে দেওয়া হয়।"""
    if request.endpoint not in ('static',):
        svc().advance(now())


RIDER_OPEN_ENDPOINTS = {'rider_login', 'rider_apply'}
SUPPLIER_OPEN_ENDPOINTS = {'supplier_login', 'supplier_apply'}


TRAINING_OPEN_ENDPOINTS = {'training_page', 'training_lesson', 'training_lesson_done', 'training_quiz',
                            'training_quiz_answer', 'training_quiz_retry', 'logout'}


@app.before_request
def require_login():
    open_paths = {'login', 'static', 'share_landing', 'share_buy', 'shop_page', 'shop_buy', 'supplier_login',
                  'courier_apply', 'physical_shop_page', 'rider_apply', 'supplier_apply', 'terms_page',
                  'privacy_page', 'about_page', 'service_worker'} | STAFF_OPEN_ENDPOINTS
    if request.endpoint and request.endpoint.startswith('supplier_'):
        if request.endpoint not in SUPPLIER_OPEN_ENDPOINTS and 'sid' not in session:
            return redirect(url_for('supplier_login'))
        return
    if request.endpoint and request.endpoint.startswith('rider_'):
        if request.endpoint not in RIDER_OPEN_ENDPOINTS and 'rid' not in session:
            return redirect(url_for('rider_login'))
        return
    # ১১ ডিসেম্বর: অ্যাডমিন (BABU) ও মডারেটর — দুজনেরই লগইন সম্পূর্ণ আলাদা গোপন পথে (/staff/login),
    # সাধারণ মেম্বার-লগইন (mid) থেকে স্বাধীন। তাই 'mid' not in session চেক-এর আগেই এই শাখা শেষ করতে হবে,
    # নাহলে মডারেটর (যার session-এ 'mid' নেই) সরাসরি মেম্বার-লগইনে পাঠিয়ে দেওয়া হতো।
    if request.endpoint and request.endpoint.startswith('admin_'):
        if session.get('mid') == ADMIN_MID and session.get('admin_verified'):
            return   # অ্যাডমিন: সব ডিপার্টমেন্টে পূর্ণ অ্যাক্সেস
        if session.get('stid') and session.get('staff_verified'):
            if request.endpoint == 'admin_dashboard' or request.endpoint not in ADMIN_DEPARTMENT_OF_ENDPOINT:
                return redirect(url_for('moderator_home'))
            dept = ADMIN_DEPARTMENT_OF_ENDPOINT[request.endpoint]
            if svc().staff.has_permission(session['stid'], dept):
                return
            flash('এই অংশে তোমার অ্যাক্সেস নেই।', 'error')
            return redirect(url_for('moderator_home'))
        return redirect(url_for('staff_login'))
    if request.endpoint in ('moderator_home', 'staff_logout'):
        if session.get('stid') and session.get('staff_verified'):
            return
        return redirect(url_for('staff_login'))
    if request.endpoint not in open_paths and 'mid' not in session:
        return redirect(url_for('login'))
    # ৬ ডিসেম্বর: কুইজ-ভিত্তিক ট্রেনিং পাস না করা পর্যন্ত পূর্ণ ড্যাশবোর্ড/টাকা-তোলা বন্ধ, শুধু লেসন-কুইজের
    # পাতাই দেখা যাবে। অ্যাডমিন (BABU) ও যারা এখনো প্রথম পয়েন্ট-কেনাকাটাই করেনি (reg None) তাদের ক্ষেত্রে
    # প্রযোজ্য না।
    if (request.endpoint not in open_paths and request.endpoint not in TRAINING_OPEN_ENDPOINTS
            and 'mid' in session and session['mid'] != ADMIN_MID):
        mid = session['mid']
        e = svc()._eng()
        mem = e.m.get(mid)
        if mem is not None and not mem.is_company and mem.reg is not None and not mem.training_passed:
            return redirect(url_for('training_page'))


@app.route('/sw.js')
def service_worker():
    """৬ ডিসেম্বর: রুট পাথ (/sw.js) থেকে সার্ভ করা হয় যাতে সার্ভিস-ওয়ার্কারের স্কোপ পুরো সাইট জুড়ে হয়
    (/static/-এর ভেতর থেকে সার্ভ করলে স্কোপ শুধু ওখানেই আটকে থাকতো)। লগইন ছাড়াই যাতে পাওয়া যায়
    (require_login-এর open_paths-এ 'service_worker' যোগ করা আছে)।"""
    return send_from_directory(app.static_folder, 'sw.js', mimetype='application/javascript')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        mid = request.form.get('mid', '').strip()
        e = svc()._eng()
        if mid not in e.m:
            return render_template('login.html', error=f'"{mid}" নামে কোনো আইডি পাওয়া যায়নি। নমুনা আইডি: BABU, M1, M2...')
        session['mid'] = mid
        return redirect(url_for('main_page'))
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/')
def main_page():
    mid = session['mid']
    s = svc()
    v = s.member_view(mid, now())
    reg = s._eng().m[mid].reg
    name = reg['name'] if reg else mid
    notifs = s.notifications(mid)[:8]
    unread = sum(1 for n in notifs if not n['read'])
    return render_template('main.html', v=v, mid=mid, name=name, notifs=notifs, unread_count=unread,
                            show_nav=True, active='main')


# ---------- কুইজ-ভিত্তিক ট্রেনিং (৬ ডিসেম্বর) ----------
def _training_unlocked(mid):
    """session-এ এই সদস্যের জন্য কোন লেসন পর্যন্ত খোলা আছে তা রাখে (১, ২, বা ৩)।"""
    key = f'training_unlocked_{mid}'
    return session.get(key, 1)


def _set_training_unlocked(mid, n):
    session[f'training_unlocked_{mid}'] = n


@app.route('/training')
def training_page():
    mid = session['mid']
    unlocked = _training_unlocked(mid)
    lessons = [dict(l, locked=(l['n'] > unlocked), done=(l['n'] < unlocked)) for l in LESSONS]
    return render_template('training_page.html', lessons=lessons, show_nav=False)


@app.route('/training/lesson/<int:n>')
def training_lesson(n):
    mid = session['mid']
    if n < 1 or n > len(LESSONS) or n > _training_unlocked(mid):
        return redirect(url_for('training_page'))
    lesson = LESSONS[n - 1]
    return render_template('training_lesson.html', lesson=lesson, is_last=(n == len(LESSONS)), show_nav=False)


@app.route('/training/lesson/<int:n>/done', methods=['POST'])
def training_lesson_done(n):
    mid = session['mid']
    if n == _training_unlocked(mid) and n <= len(LESSONS):
        _set_training_unlocked(mid, min(len(LESSONS) + 1, n + 1))
    if n < len(LESSONS):
        return redirect(url_for('training_lesson', n=n + 1))
    return redirect(url_for('training_quiz'))


@app.route('/training/quiz')
def training_quiz():
    mid = session['mid']
    if _training_unlocked(mid) <= len(LESSONS):
        return redirect(url_for('training_page'))
    idx = session.get('training_quiz_idx', 0)
    if idx >= len(QUIZ):
        idx = 0
        session['training_quiz_idx'] = 0
    q = QUIZ[idx]
    wrong_ids = session.get('training_quiz_wrong')  # আগের চেষ্টায় ভুল হলে ফলাফল পাতায় দেখানো হয়
    return render_template('training_quiz.html', q=q, idx=idx, total=len(QUIZ), wrong_ids=wrong_ids,
                            show_nav=False)


@app.route('/training/quiz/answer', methods=['POST'])
def training_quiz_answer():
    mid = session['mid']
    idx = session.get('training_quiz_idx', 0)
    if idx >= len(QUIZ):
        return redirect(url_for('training_quiz'))
    q = QUIZ[idx]
    chosen = request.form.get('choice', '')
    answers = session.get('training_quiz_answers', {})
    answers[q['id']] = chosen
    session['training_quiz_answers'] = answers
    if idx + 1 < len(QUIZ):
        session['training_quiz_idx'] = idx + 1
        return redirect(url_for('training_quiz'))
    # শেষ প্রশ্ন — এখন মিলিয়ে দেখা হবে
    wrong = [item['id'] for item in QUIZ if answers.get(item['id']) != item['correct']]
    if not wrong:
        s = svc()
        s.pass_training(now(), mid)
        session.pop('training_quiz_idx', None)
        session.pop('training_quiz_answers', None)
        session.pop('training_quiz_wrong', None)
        return redirect(url_for('main_page'))
    session['training_quiz_wrong'] = wrong
    return render_template('training_result.html', wrong=wrong, quiz_by_id={item['id']: item for item in QUIZ},
                            show_nav=False)


@app.route('/training/quiz/retry', methods=['POST'])
def training_quiz_retry():
    session['training_quiz_idx'] = 0
    session.pop('training_quiz_answers', None)
    session.pop('training_quiz_wrong', None)
    return redirect(url_for('training_quiz'))


def new_id(prefix):
    return f'{prefix}{int(time.time()*1000)}{uuid.uuid4().hex[:4]}'


@app.route('/market')
def market_page():
    mid = session['mid']
    s = svc()
    m = s.market
    q = request.args.get('q', '').strip()
    category = request.args.get('category', '').strip()
    sort = request.args.get('sort', '').strip()
    min_price = request.args.get('min_price', '').strip()
    max_price = request.args.get('max_price', '').strip()
    try:
        min_price_val = D(min_price) if min_price else None
    except Exception:
        min_price_val = None
    try:
        max_price_val = D(max_price) if max_price else None
    except Exception:
        max_price_val = None
    my_favs = s.favorites_for(mid)
    products = []
    for p in m.products.values():
        if not p.active or not p.approved:
            continue
        if q and q.lower() not in p.name.lower():
            continue
        if category and p.category != category:
            continue
        if min_price_val is not None and p.price < min_price_val:
            continue
        if max_price_val is not None and p.price > max_price_val:
            continue
        sup = m.suppliers.get(p.supplier)
        pts, _ = s.settings.points_for(p.price, p.category)
        share = s.share_content(mid, p.id, base_url=request.host_url.rstrip('/'))
        preview = s.order_preview(p.id, qty=1, mid=mid, at=now())
        avg_stars, review_count = _avg_stars(s, p.id)
        products.append(dict(id=p.id, name=p.name, price=p.price, points=pts, image=p.image, tiers=p.tiers,
                              supplier_name=sup.name if sup else p.supplier, avg_stars=avg_stars, review_count=review_count,
                              share_link=share['link'], share_text=share['text'], max_coins=preview['max_coins'],
                              voucher_coins=preview['voucher_coins'], stock=p.stock, unit=p.unit,
                              is_favorite=(p.id in my_favs), category=p.category,
                              created_at=(p.created_at or datetime.min)))
    if sort == 'price_asc':
        products.sort(key=lambda r: r['price'])
    elif sort == 'price_desc':
        products.sort(key=lambda r: r['price'], reverse=True)
    elif sort == 'newest':
        products.sort(key=lambda r: r['created_at'], reverse=True)
    my_orders = []
    for oid, o in sorted(m.orders.items(), key=lambda kv: kv[1]['at'], reverse=True):
        if o['buyer'] != mid:
            continue
        eng_status = s._eng().orders.get(oid, {}).get('status', '')
        label = 'ফেরত দেওয়া হয়েছে' if o.get('refunded') else ('নিশ্চিত' if eng_status == 'confirmed' else 'পেন্ডিং (৭২ ঘণ্টা)')
        channel_bn = {'in_store': 'ফিজিক্যাল পার্টনার', 'rider': 'রাইডার-ডেলিভারি'}.get(o.get('channel'), 'অনলাইন অর্ডার')
        my_orders.append(dict(price=o['price'], points=o['points'], status=label, channel=channel_bn))
    sponsored = []
    for a in s.active_ads(now().date()):
        p = m.products.get(a['product'])
        if p is None or not p.active or not p.approved:
            continue
        sup = m.suppliers.get(p.supplier)
        sponsored.append(dict(id=p.id, name=p.name, price=p.price,
                               supplier_name=sup.name if sup else p.supplier,
                               images=a.get('images', []), video=a.get('video')))
    coin_balance = int((s.coin_balance(mid, now()) * 100).to_integral_value())
    is_member = s._eng().registration_status(mid) == 'active'
    recent = []
    for pid in s.recently_viewed_for(mid):
        p = m.products.get(pid)
        recent.append(dict(id=p.id, name=p.name, price=p.price, image=p.image))
    saved_addresses = s.addresses_for(mid)
    return render_template('market.html', products=products, my_orders=my_orders[:10], sponsored=sponsored,
                            recent=recent, coin_balance=coin_balance, is_member=is_member, q=q,
                            saved_addresses=saved_addresses, categories=s.settings.categories,
                            category=category, sort=sort, min_price=min_price, max_price=max_price,
                            show_nav=True, active='market', msg=request.args.get('msg'), err=request.args.get('err'))


@app.route('/dokan/<sid>')
def physical_shop_page(sid):
    """ফিজিক্যাল/ইন-পার্সন দোকানের নিজস্ব পাবলিক পেজ — QR কোড স্ক্যান করলে এখানে আসে।
    দোকানের সব সক্রিয়+অনুমোদিত প্রোডাক্ট এখানে একসাথে দেখা যায়।"""
    mid = session.get('mid')
    s = svc()
    m = s.market
    sup = m.suppliers.get(sid)
    if sup is None or not sup.approved or not sup.physical:
        return redirect(url_for('market_page') if mid else url_for('login'))
    products = []
    for p in m.products.values():
        if p.supplier != sid or not p.active or not p.approved:
            continue
        pts, _ = s.settings.points_for(p.price, p.category)
        products.append(dict(id=p.id, name=p.name, price=p.price, points=pts, image=p.image))
    products.sort(key=lambda r: r['name'])
    is_member = bool(mid) and s._eng().registration_status(mid) == 'active'
    supplier_avg_stars, supplier_review_count = s.supplier_rating(sid)
    return render_template('shop_page.html', sup=sup, products=products, show_nav=bool(mid), active='market',
                            is_member=is_member, can_rider_deliver=(sup.lat is not None and sup.lng is not None),
                            saved_addresses=(s.addresses_for(mid) if mid else []),
                            supplier_avg_stars=supplier_avg_stars, supplier_review_count=supplier_review_count,
                            msg=request.args.get('msg'), err=request.args.get('err'))


@app.route('/dokan/<sid>/order-delivery', methods=['POST'])
def physical_shop_order_delivery(sid):
    """অ্যাক্টিভ মেম্বার ফিজিক্যাল দোকান থেকে একাধিক প্রোডাক্ট একসাথে অর্ডার করে রাইডার দিয়ে বাসায় আনাতে পারে।
    দূরত্ব (km) বর্তমান GPS লোকেশন থেকে দোকানের লোকেশনের সাথে মিলিয়ে হিসাব করা হয়।"""
    mid = session['mid']
    s = svc()
    m = s.market
    sup = m.suppliers.get(sid)
    if sup is None or not sup.approved or not sup.physical:
        return redirect(url_for('market_page'))
    try:
        if s._eng().registration_status(mid) != 'active':
            raise ValueError('শুধু অ্যাক্টিভ মেম্বাররাই রাইডার-ডেলিভারি অর্ডার করতে পারবে')
        if sup.lat is None or sup.lng is None:
            raise ValueError('এই দোকানের লোকেশন এখনো সেট করা নেই, তাই দূরত্ব হিসাব করা যাচ্ছে না')
        lat, lng = _addr_latlng_from_form()
        if lat is None or lng is None:
            raise ValueError('তোমার বর্তমান লোকেশন দিতে হবে — "বর্তমান লোকেশন ব্যবহার করো" বাটনে চাপো')
        addr = _address_from_form()
        if not addr or not addr['full']:
            raise ValueError('ডেলিভারির ঠিকানা দিতে হবে')
        if not addr['thana']:
            raise ValueError('ডেলিভারির থানা দিতে হবে')
        items_in = []
        for p in m.products.values():
            if p.supplier != sid:
                continue
            qty_raw = request.form.get(f'qty_{p.id}', '').strip()
            if qty_raw and int(qty_raw) > 0:
                items_in.append((p.id, int(qty_raw)))
        if not items_in:
            raise ValueError('অন্তত একটা প্রোডাক্টের পরিমাণ দিতে হবে')
        km = _haversine_km(lat, lng, sup.lat, sup.lng)
        s.create_delivery_order(now(), new_id('DO'), sid, items_in, buyer_thana=addr['thana'],
                                 buyer_address=addr['full'], km=km, buyer=mid)
        _maybe_save_address_from_form(s, mid)
        return redirect(url_for('physical_shop_page', sid=sid, msg='অর্ডার হয়ে গেছে — দোকান প্রস্তুত করলে জানানো হবে।'))
    except Exception as e:
        return redirect(url_for('physical_shop_page', sid=sid, err=str(e)))


def _haversine_km(lat1, lng1, lat2, lng2):
    return haversine_km(lat1, lng1, lat2, lng2)


def _format_distance_km(km):
    if km < 1:
        return f'{round(km * 1000)} মিটার'
    return f'{km:.1f} কিমি'


@app.route('/kachher-dokan')
def nearby_shops():
    """কাছের দোকান খোঁজা — কাস্টমার নিজের এলাকার নাম লিখলে সেই এলাকার/কাছাকাছি ফিজিক্যাল দোকানগুলো দেখতে পাবে,
    যাতে সরাসরি দোকানে গিয়ে কিনতে পারে। এলাকার নাম না মিললেও দোকানের নামেও মেলানো হয়।
    ব্রাউজার GPS অনুমতি দিলে (lat/lng পাস হলে) দূরত্ব অনুযায়ী কাছেরটা আগে সাজানো হয়।"""
    mid = session['mid']
    s = svc()
    q = (request.args.get('q') or '').strip()
    my_lat = request.args.get('lat', type=float)
    my_lng = request.args.get('lng', type=float)
    shops = []
    for sup in s.market.suppliers.values():
        if not (sup.physical and sup.approved):
            continue
        if q and q.lower() not in (sup.area or '').lower() and q.lower() not in sup.name.lower():
            continue
        dist_km = None
        if my_lat is not None and my_lng is not None and sup.lat is not None and sup.lng is not None:
            dist_km = _haversine_km(my_lat, my_lng, sup.lat, sup.lng)
        shops.append(dict(id=sup.id, name=sup.name, area=sup.area, map_link=sup.map_link,
                           dist_km=dist_km, dist_label=_format_distance_km(dist_km) if dist_km is not None else None))
    if my_lat is not None and my_lng is not None:
        shops.sort(key=lambda r: (r['dist_km'] is None, r['dist_km'] if r['dist_km'] is not None else 0, r['name']))
    else:
        shops.sort(key=lambda r: (r['area'] or '', r['name']))
    return render_template('nearby_shops.html', shops=shops, q=q, has_gps=(my_lat is not None),
                            show_nav=True, active='market')


@app.route('/help', methods=['GET', 'POST'])
def help_page():
    """সাহায্য ও যোগাযোগ — মেসেঞ্জারের মতো চ্যাট, সদস্য আর অ্যাডমিনের মধ্যে একটাই চলমান থ্রেড।
    এই চ্যাট শুধু এই সদস্য আর অ্যাডমিনের মধ্যে — অন্য কেউ দেখতে পায় না।"""
    mid = session['mid']
    s = svc()
    if request.method == 'POST':
        text = request.form.get('text', '').strip()
        try:
            s.support_send_user_message(now(), 'member', mid, text)
        except Exception as e:
            flash(str(e), 'error')
        return redirect(url_for('help_page'))
    th = s.support_thread('member', mid)
    return render_template('help.html', thread=th, show_nav=False)


# ---------- কাস্টমার-সাপ্লায়ার সরাসরি চ্যাট (আলিবাবা-স্টাইল, ৩ ডিসেম্বর) ----------
@app.route('/market/product/<pid>/chat', methods=['GET', 'POST'])
def product_chat_page(pid):
    """প্রোডাক্ট পেজ থেকে "বিক্রেতাকে প্রশ্ন করো" — এই কাস্টমার আর ওই প্রোডাক্টের সরবরাহকারীর মধ্যে
    একটাই চলমান থ্রেড। অন্য কাস্টমার এটা দেখে না, অ্যাডমিন শুধু পড়তে পারে (নজরদারির জন্য)।"""
    mid = session['mid']
    s = svc()
    p = s.market.products.get(pid)
    if p is None:
        return redirect(url_for('market_page'))
    sid = p.supplier
    sup = s.market.suppliers.get(sid)
    if request.method == 'POST':
        text = request.form.get('text', '').strip()
        try:
            s.customer_message_supplier(now(), mid, sid, text)
        except Exception as e:
            flash(str(e), 'error')
        return redirect(url_for('product_chat_page', pid=pid))
    messages = s.chat_thread(mid, sid)
    return render_template('product_chat.html', messages=messages, pid=pid, p=p,
                            supplier_name=sup.name if sup else sid, show_nav=False)


def _address_from_form():
    phone = request.form.get('addr_phone', '').strip()
    full = request.form.get('addr_full', '').strip()
    thana = request.form.get('addr_thana', '').strip()
    district = request.form.get('addr_district', '').strip()
    if not (phone or full or thana or district):
        return None
    return dict(phone=phone, full=full, thana=thana, district=district)


def _addr_latlng_from_form():
    lat = request.form.get('addr_lat', type=float)
    lng = request.form.get('addr_lng', type=float)
    return lat, lng


def _maybe_save_address_from_form(s, mid):
    """"এই ঠিকানা সেভ করে রাখো" চেকবক্সে টিক দেওয়া থাকলে নতুন ঠিকানাটা কাস্টমারের সেভ করা তালিকায় যোগ
    করে — শুধু নতুন করে টাইপ করা ঠিকানার সাথেই এই চেকবক্স আসে (সেভ করা ঠিকানা আবার সেভ করার দরকার নেই)।"""
    if request.form.get('addr_save') != '1':
        return
    addr = _address_from_form()
    if not addr or not addr['phone'] or not addr['full']:
        return
    lat, lng = _addr_latlng_from_form()
    label = request.form.get('addr_label', '').strip()
    try:
        s.save_address(now(), mid, label, addr['phone'], addr['full'], addr['thana'], addr['district'], lat, lng)
    except Exception:
        pass   # ঠিকানা সেভ না হলেও মূল অর্ডার/বুকিং ঠিকই এগোবে, এটা শুধু সুবিধার্থে


@app.route('/cart/add/<pid>', methods=['POST'])
def add_to_cart_page(pid):
    """একাধিক প্রোডাক্ট (বিভিন্ন সাপ্লায়ারেরও হতে পারে) কার্টে রেখে পরে একবারে চেকআউট করার জন্য (৩ ডিসেম্বর)।"""
    mid = session['mid']
    s = svc()
    qty_raw = request.form.get('qty', '1').strip()
    try:
        qty = int(qty_raw) if qty_raw else 1
        s.add_to_cart(mid, pid, qty)
        return redirect(request.referrer or url_for('market_page'))
    except Exception as e:
        return redirect(url_for('market_page', err=str(e)))


@app.route('/cart')
def cart_page():
    mid = session['mid']
    s = svc()
    m = s.market
    rows = []
    total = D('0')
    for row in s.cart_for(mid):
        p = m.products.get(row['pid'])
        if p is None:
            continue
        sup = m.suppliers.get(p.supplier)
        unit_price = p.unit_price_for(row['qty'])
        subtotal = unit_price * row['qty']
        total += subtotal
        rows.append(dict(pid=p.id, name=p.name, image=p.image, qty=row['qty'], unit_price=unit_price,
                          subtotal=subtotal, supplier_name=sup.name if sup else p.supplier,
                          stock=p.stock, unit=p.unit))
    saved_addresses = s.addresses_for(mid)
    return render_template('cart.html', rows=rows, total=total, saved_addresses=saved_addresses,
                            show_nav=True, active='market', msg=request.args.get('msg'), err=request.args.get('err'))


@app.route('/cart/update/<pid>', methods=['POST'])
def update_cart_page(pid):
    mid = session['mid']
    s = svc()
    qty_raw = request.form.get('qty', '1').strip()
    try:
        qty = int(qty_raw) if qty_raw else 0
        s.update_cart_qty(mid, pid, qty)
    except Exception as e:
        return redirect(url_for('cart_page', err=str(e)))
    return redirect(url_for('cart_page'))


@app.route('/cart/remove/<pid>', methods=['POST'])
def remove_from_cart_page(pid):
    mid = session['mid']
    s = svc()
    s.remove_from_cart(mid, pid)
    return redirect(url_for('cart_page'))


@app.route('/cart/checkout', methods=['POST'])
def cart_checkout_page():
    """কার্টের প্রতিটা লাইনের জন্য আলাদা অর্ডার তৈরি হয় (এখনকার মতোই), শুধু ঠিকানা একবারই দেওয়া লাগে।
    কোনো লাইনে সমস্যা হলে (যেমন স্টক শেষ) সেটা কার্টে থেকে যায়, বাকিগুলো সফল হলে কার্ট থেকে সরে যায়,
    যাতে কাস্টমার শুধু সমস্যা-হওয়া প্রোডাক্টটা ঠিক করে আবার চেষ্টা করতে পারে।"""
    mid = session['mid']
    s = svc()
    address = _address_from_form()
    cart_rows = s.cart_for(mid)
    if not cart_rows:
        return redirect(url_for('cart_page', err='কার্ট খালি'))
    errors = []
    ok_count = 0
    for row in cart_rows:
        try:
            s.market_order(now(), new_id('o'), mid, row['pid'], qty=row['qty'], address=address)
            s.remove_from_cart(mid, row['pid'])
            ok_count += 1
        except Exception as e:
            p = s.market.products.get(row['pid'])
            errors.append(f"{p.name if p else row['pid']}: {e}")
    _maybe_save_address_from_form(s, mid)
    if errors and ok_count:
        return redirect(url_for('cart_page', msg=f'{ok_count} টা অর্ডার হয়েছে।', err=' | '.join(errors)))
    if errors:
        return redirect(url_for('cart_page', err=' | '.join(errors)))
    return redirect(url_for('market_page', msg='সব প্রোডাক্ট কেনা হয়েছে, পয়েন্ট শীঘ্রই যোগ হবে।'))


@app.route('/market/buy/<pid>', methods=['POST'])
def buy_product(pid):
    mid = session['mid']
    s = svc()
    qty_raw = request.form.get('qty', '1').strip()
    coins_raw = request.form.get('redeem_coins', '').strip()
    try:
        qty = int(qty_raw) if qty_raw else 1
        if qty < 1:
            raise ValueError('পরিমাণ অন্তত ১ হতে হবে')
        redeem_coins = (D(coins_raw) / D(100)) if coins_raw else 0
        s.market_order(now(), new_id('o'), mid, pid, qty=qty, address=_address_from_form(),
                        redeem_coins=redeem_coins)
        _maybe_save_address_from_form(s, mid)
        return redirect(url_for('market_page', msg='কেনা হয়েছে, পয়েন্ট শীঘ্রই যোগ হবে।'))
    except Exception as e:
        return redirect(url_for('market_page', err=str(e)))


# ---------- প্রোডাক্ট বিস্তারিত পেজ: রিভিউ/কমেন্ট + ব্রাউজ-কয়েন ----------
@app.route('/market/product/<pid>')
def product_detail(pid):
    mid = session['mid']
    s = svc()
    p = s.market.products.get(pid)
    if p is None or not p.active or not p.approved:
        return redirect(url_for('market_page'))
    sup = s.market.suppliers.get(p.supplier)
    all_reviews = sorted(s.product_reviews(pid, include_pending=True), key=lambda r: r['created_at'], reverse=True)
    approved_reviews = [r for r in all_reviews if r.get('approved', True)]
    my_review = next((r for r in all_reviews if r['mid'] == mid), None)
    avg_stars = round(sum(r['stars'] for r in approved_reviews) / len(approved_reviews), 1) if approved_reviews else None
    star_counts = {n: sum(1 for r in approved_reviews if r['stars'] == n) for n in range(5, 0, -1)}
    star_filter = request.args.get('stars', type=int)
    reviews = [r for r in approved_reviews if r['stars'] == star_filter] if star_filter in (1, 2, 3, 4, 5) else approved_reviews
    can_review = s.market._has_purchased(pid, mid)
    preview = s.order_preview(pid, qty=1, mid=mid, at=now())
    is_member = s._eng().registration_status(mid) == 'active'
    is_favorite = pid in s.favorites_for(mid)
    s.record_view(mid, pid)
    supplier_avg_stars, supplier_review_count = s.supplier_rating(p.supplier)
    return render_template('product_detail.html', p=p, supplier_name=sup.name if sup else p.supplier,
                            reviews=reviews, my_review=my_review, avg_stars=avg_stars,
                            review_count=len(approved_reviews), star_counts=star_counts, star_filter=star_filter,
                            can_review=can_review, is_favorite=is_favorite,
                            supplier_avg_stars=supplier_avg_stars, supplier_review_count=supplier_review_count,
                            max_coins=preview['max_coins'], voucher_coins=preview['voucher_coins'],
                            is_member=is_member, err=request.args.get('err'), msg=request.args.get('msg'),
                            show_nav=True, active='market')


@app.route('/market/compare')
def market_compare():
    """দুই-তিনটা প্রোডাক্ট পাশাপাশি তুলনা — দাম, পয়েন্ট, রেটিং, স্টক (৩ ডিসেম্বর)। কোনো ব্যাকএন্ড/ডেটাবেস
    পরিবর্তন লাগেনি, শুধু URL-এর ?ids=P1,P2 থেকে পড়ে দেখায়।"""
    s = svc()
    m = s.market
    ids = [pid.strip() for pid in request.args.get('ids', '').split(',') if pid.strip()][:3]
    products = []
    for pid in ids:
        p = m.products.get(pid)
        if p is None or not p.active or not p.approved:
            continue
        sup = m.suppliers.get(p.supplier)
        pts, _ = s.settings.points_for(p.price, p.category)
        avg_stars, review_count = _avg_stars(s, p.id)
        products.append(dict(id=p.id, name=p.name, price=p.price, points=pts, image=p.image,
                              supplier_name=sup.name if sup else p.supplier,
                              avg_stars=avg_stars, review_count=review_count, stock=p.stock, unit=p.unit))
    return render_template('market_compare.html', products=products, show_nav=True, active='market')


@app.route('/market/product/<pid>/favorite', methods=['POST'])
def toggle_product_favorite(pid):
    """হার্ট আইকনে ট্যাপ করলে প্রিয় তালিকায় যোগ/বাদ (৩ ডিসেম্বর)।"""
    mid = session['mid']
    s = svc()
    try:
        s.toggle_favorite(now(), mid, pid)
    except Exception as e:
        return redirect(request.referrer or url_for('market_page'), code=303)
    nxt = request.form.get('next') or request.referrer or url_for('market_page')
    return redirect(nxt, code=303)


@app.route('/profile/favorites')
def my_favorites_page():
    """মেম্বারের নিজের প্রিয় তালিকা — শুধু এখনো সক্রিয়+অনুমোদিত প্রোডাক্টগুলো দেখানো হয় (৩ ডিসেম্বর)।"""
    mid = session['mid']
    s = svc()
    m = s.market
    products = []
    for pid in s.favorites_for(mid):
        p = m.products.get(pid)
        if p is None or not p.active or not p.approved:
            continue
        sup = m.suppliers.get(p.supplier)
        pts, _ = s.settings.points_for(p.price, p.category)
        products.append(dict(id=p.id, name=p.name, price=p.price, points=pts, image=p.image,
                              supplier_name=sup.name if sup else p.supplier, stock=p.stock, unit=p.unit))
    products.sort(key=lambda r: r['name'])
    return render_template('my_favorites.html', products=products, show_nav=True, active='profile')


@app.route('/profile/addresses', methods=['GET', 'POST'])
def my_addresses_page():
    """একাধিক ডেলিভারি ঠিকানা সেভ করে রাখা — কেনার সময় প্রতিবার নতুন করে লিখতে না হয় (৩ ডিসেম্বর)।"""
    mid = session['mid']
    s = svc()
    if request.method == 'POST':
        try:
            s.save_address(now(), mid, request.form.get('label', '').strip(),
                            request.form.get('phone', '').strip(), request.form.get('full', '').strip(),
                            request.form.get('thana', '').strip(), request.form.get('district', '').strip())
        except Exception as e:
            flash(str(e), 'error')
        return redirect(url_for('my_addresses_page'))
    addresses = s.addresses_for(mid)
    return render_template('my_addresses.html', addresses=addresses, show_nav=True, active='profile')


@app.route('/profile/addresses/<aid>/delete', methods=['POST'])
def delete_address_page(aid):
    mid = session['mid']
    s = svc()
    try:
        s.delete_address(now(), mid, aid)
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('my_addresses_page'))


@app.route('/market/product/<pid>/review', methods=['POST'])
def submit_product_review(pid):
    mid = session['mid']
    s = svc()
    stars = request.form.get('stars', '').strip()
    comment = request.form.get('comment', '').strip()
    rid = request.form.get('rid', '').strip()   # থাকলে এডিট, না থাকলে নতুন রিভিউ
    try:
        is_new = not rid
        if is_new:
            rid = new_id('RV')
        photos = None
        files = [f for f in request.files.getlist('photos') if f and f.filename][:3]
        if files:
            photos = [_save_review_photo(f, f'{rid}_{i+1}') for i, f in enumerate(files)]
        if is_new:
            s.submit_review(now(), rid, pid, mid, int(stars), comment, photos=photos)
        else:
            s.edit_review(now(), rid, mid, int(stars), comment, photos=photos)
        return redirect(url_for('product_detail', pid=pid, msg='রিভিউ জমা হয়েছে।'))
    except Exception as e:
        return redirect(url_for('product_detail', pid=pid, err=str(e)))


@app.route('/market/product/<pid>/review/delete', methods=['POST'])
def delete_product_review(pid):
    mid = session['mid']
    s = svc()
    rid = request.form.get('rid', '').strip()
    try:
        s.delete_review(now(), rid, mid)   # নিজের রিভিউ (মালিকানা যাচাই হয় সার্ভিস স্তরেই)
        return redirect(url_for('product_detail', pid=pid, msg='রিভিউ মুছে ফেলা হয়েছে।'))
    except Exception as e:
        return redirect(url_for('product_detail', pid=pid, err=str(e)))


@app.route('/market/product/<pid>/browse-coin', methods=['POST'])
def browse_coin(pid):
    """প্রোডাক্ট পেজে জাভাস্ক্রিপ্ট টাইমার ন্যূনতম সময় পার হলে এটা কল করে — AJAX, নীরবে কয়েন দেয় বা দেয় না।"""
    mid = session.get('mid')
    if not mid:
        return jsonify(coins=0)
    s = svc()
    seconds = request.json.get('seconds', 0) if request.is_json else int(request.form.get('seconds', 0))
    try:
        s.browse_product(now(), pid, mid, int(seconds))
        bal = s.coin_balance(mid, now())
    except Exception:
        bal = None
    return jsonify(coins=int((bal * 100).to_integral_value()) if bal is not None else None)


def _avg_stars(s, pid):
    """তালিকা পাতায় (মার্কেট/হোটেল/কোর্স) দেখানোর জন্য গড় রেটিং ও রিভিউ-সংখ্যা, একটাও না থাকলে None।"""
    reviews = s.product_reviews(pid)
    if not reviews:
        return None, 0
    return round(sum(r['stars'] for r in reviews) / len(reviews), 1), len(reviews)


# ---------- হোটেল ও কোর্স (সময়-ভিত্তিক সেবা বুকিং) ----------
def _availability_calendar(s, pid, days=60):
    """আগামী days দিনের প্রতিটা তারিখ খালি আছে কিনা (ধারণক্ষমতা + সরবরাহকারীর ব্লক অনুযায়ী) — ক্যালেন্ডারে দেখানোর জন্য।"""
    p = s.market.products.get(pid)
    today = now().date()
    out = []
    for i in range(days):
        d = today + timedelta(days=i)
        blocked = d in p.blocked_dates
        d_start = datetime(d.year, d.month, d.day)
        d_end = d_start + timedelta(days=1)
        used = s.booked_qty_overlapping(pid, d_start, d_end)
        out.append(dict(date=d.isoformat(), available=(not blocked and (p.capacity is None or used < p.capacity)),
                         blocked=blocked))
    return out


def _parse_date(raw):
    return datetime.strptime(raw, '%Y-%m-%d')


@app.route('/wholesale')
def wholesale_page():
    """পাইকারি দামের প্রোডাক্ট — শুধু অ্যাডমিনের 'হোলসেলার' ট্যাগ করা সরবরাহকারীর পাইকারি-ধাপ বসানো প্রোডাক্ট দেখায়,
    যাতে সাধারণ রিটেইল সরবরাহকারীর ছোট ছাড়ের সাথে মিলিয়ে ভুল প্রত্যাশা তৈরি না হয়।"""
    s = svc()
    m = s.market
    products = []
    for p in m.products.values():
        if not (p.approved and p.active and p.tiers):
            continue
        sup = m.suppliers.get(p.supplier)
        if sup is None or sup.supplier_type != 'wholesale':
            continue
        products.append(dict(id=p.id, name=p.name, price=p.price, image=p.image, tiers=p.tiers,
                              supplier_name=sup.name))
    return render_template('wholesale.html', products=products, show_nav=True, active='market')


@app.route('/supplier/products/<pid>/blocked-dates', methods=['GET', 'POST'])
def supplier_blocked_dates(pid):
    """হোটেল/কোর্স সরবরাহকারী নিজের টাইমড প্রোডাক্টে ওয়াক-ইন/অন্য মাধ্যমের বুকিং সামলাতে নিজে তারিখ
    ব্লক/আনব্লক করতে পারে — আমাদের অ্যাপ সেই তারিখে নতুন বুকিং দেখাবে না।"""
    s = svc()
    sid = session['sid']
    p = s.market.products.get(pid)
    if p is None or p.supplier != sid or s.settings.kinds.get(p.category) != 'timed':
        return redirect(url_for('supplier_products'))
    if request.method == 'POST':
        action = request.form.get('action')
        d = _parse_date(request.form.get('date', '')).date()
        try:
            if action == 'block':
                s.block_service_date(now(), pid, sid, d)
            else:
                s.unblock_service_date(now(), pid, sid, d)
        except Exception as e:
            flash(str(e), 'error')
        return redirect(url_for('supplier_blocked_dates', pid=pid))
    today = now().date()
    days = []
    for i in range(60):
        d = today + timedelta(days=i)
        d_start = datetime(d.year, d.month, d.day)
        used = s.booked_qty_overlapping(pid, d_start, d_start + timedelta(days=1))
        full = p.capacity is not None and used >= p.capacity
        days.append(dict(date=d.isoformat(), blocked=(d in p.blocked_dates), full=full))
    return render_template('supplier_blocked_dates.html', p=p, days=days, show_nav=False)


@app.route('/supplier/products/<pid>/reviews', methods=['GET', 'POST'])
def supplier_product_reviews(pid):
    """সরবরাহকারী নিজের প্রোডাক্টের রিভিউ দেখে ও প্রতিটায় একটা পাবলিক রিপ্লাই দিতে/এডিট করতে পারে।"""
    s = svc()
    sid = session['sid']
    p = s.market.products.get(pid)
    if p is None or p.supplier != sid:
        return redirect(url_for('supplier_products'))
    if request.method == 'POST':
        rid = request.form.get('rid', '').strip()
        text = request.form.get('reply', '').strip()
        try:
            s.reply_review(now(), rid, sid, text)
        except Exception as e:
            flash(str(e), 'error')
        return redirect(url_for('supplier_product_reviews', pid=pid))
    reviews = sorted(s.product_reviews(pid), key=lambda r: r['created_at'], reverse=True)
    return render_template('supplier_product_reviews.html', p=p, reviews=reviews, show_nav=False)


@app.route('/hotels')
def hotels_page():
    s = svc()
    m = s.market
    hotels = []
    for p in m.products.values():
        if p.category == 'হোটেল' and p.approved and p.active:
            sup = m.suppliers.get(p.supplier)
            avg_stars, review_count = _avg_stars(s, p.id)
            hotels.append(dict(id=p.id, name=p.name, price=p.price, image=p.image,
                                supplier_name=sup.name if sup else p.supplier,
                                avg_stars=avg_stars, review_count=review_count))
    return render_template('hotels.html', hotels=hotels, show_nav=True, active='market')


@app.route('/hotels/<pid>')
def hotel_detail(pid):
    s = svc()
    p = s.market.products.get(pid)
    if p is None or p.category != 'হোটেল' or not p.approved or not p.active:
        return redirect(url_for('hotels_page'))
    sup = s.market.suppliers.get(p.supplier)
    return render_template('hotel_detail.html', p=p, supplier_name=sup.name if sup else p.supplier,
                            calendar=_availability_calendar(s, pid), err=request.args.get('err'),
                            show_nav=True, active='market')


@app.route('/hotels/<pid>/book', methods=['POST'])
def hotel_book(pid):
    mid = session['mid']
    s = svc()
    try:
        checkin = _parse_date(request.form.get('checkin', ''))
        checkout = _parse_date(request.form.get('checkout', ''))
        s.book_service(now(), new_id('hbk'), mid, pid, 1, start_at=checkin, end_at=checkout)
        return redirect(url_for('my_bookings_page', msg='হোটেল বুক হয়েছে।'))
    except Exception as e:
        return redirect(url_for('hotel_detail', pid=pid, err=str(e)))


@app.route('/courses')
def courses_page():
    s = svc()
    m = s.market
    courses = []
    for p in m.products.values():
        if p.category == 'কোর্স' and p.approved and p.active:
            sup = m.suppliers.get(p.supplier)
            avg_stars, review_count = _avg_stars(s, p.id)
            courses.append(dict(id=p.id, name=p.name, price=p.price, image=p.image,
                                 supplier_name=sup.name if sup else p.supplier,
                                 avg_stars=avg_stars, review_count=review_count))
    return render_template('courses.html', courses=courses, show_nav=True, active='market')


@app.route('/courses/<pid>')
def course_detail(pid):
    s = svc()
    p = s.market.products.get(pid)
    if p is None or p.category != 'কোর্স' or not p.approved or not p.active:
        return redirect(url_for('courses_page'))
    sup = s.market.suppliers.get(p.supplier)
    return render_template('course_detail.html', p=p, supplier_name=sup.name if sup else p.supplier,
                            calendar=_availability_calendar(s, pid), err=request.args.get('err'),
                            show_nav=True, active='market')


@app.route('/courses/<pid>/book', methods=['POST'])
def course_book(pid):
    mid = session['mid']
    s = svc()
    try:
        start = _parse_date(request.form.get('start_date', ''))
        s.book_service(now(), new_id('cbk'), mid, pid, 1, start_at=start)
        return redirect(url_for('my_bookings_page', msg='কোর্সে ভর্তি হয়েছে।'))
    except Exception as e:
        return redirect(url_for('course_detail', pid=pid, err=str(e)))


@app.route('/my-receipts')
def my_receipts_page():
    """কাস্টমারের নিজের দোকানে-কেনাকাটার রসিদের তালিকা — পয়েন্টের কথা নেই, সেটা সরাসরি অ্যাকাউন্টে যোগ হয়ে যায়।"""
    mid = session['mid']
    s = svc()
    rows = []
    for r in s.instore_receipts_for(mid):
        sup = s.market.suppliers.get(r.shop)
        rows.append(dict(id=r.id, shop_name=sup.name if sup else r.shop, total=r.total, at=r.at,
                          item_count=len(r.items)))
    return render_template('my_receipts.html', rows=rows, show_nav=True, active='profile')


@app.route('/my-receipts/<rid>')
def my_receipt_detail(rid):
    mid = session['mid']
    s = svc()
    r = s.instore_receipt_get(rid)
    if r is None or r.buyer != mid:
        return redirect(url_for('my_receipts_page'))
    sup = s.market.suppliers.get(r.shop)
    # ৬ ডিসেম্বর: কাস্টমারকে (শুধু কাস্টমারকেই, দোকানদারকে না) এই কেনাকাটায় মোট কত পয়েন্ট হয়েছে তা
    # দেখানো হয় — কমিশন %/টাকার অঙ্ক কোথাও দেখানো হয় না, শুধু পয়েন্ট-সংখ্যাটা।
    total_points = D(0)
    for it in r.items:
        p = s.market.products.get(it.get('product'))
        if p is None:
            continue
        pts, _ = s.settings.points_for(D(str(it['qty'])) * D(str(it['price'])), p.category)
        total_points += pts
    return render_template('receipt.html', r=r, shop_name=sup.name if sup else r.shop, shop_view=False,
                            total_points=total_points, show_nav=True, active='profile')


@app.route('/notifications')
def notifications_page():
    """কাস্টমারের নোটিফিকেশনের তালিকা — না-পড়াগুলো আলাদাভাবে দেখানো হয়, বেল আইকনের সংখ্যা এখান
    থেকেই আসে। একজনের নোটিফিকেশন অন্য কেউ দেখতে পায় না।"""
    mid = session['mid']
    s = svc()
    rows = s.notifications(mid)
    return render_template('notifications.html', rows=rows, show_nav=True, active='notifications')


@app.route('/notifications/<id>/open', methods=['POST'])
def notification_open(id):
    """নোটিফিকেশনটা পড়া হয়ে যায় (বেল আইকনের সংখ্যা এক কমে), তারপর তার লিংকে (যেমন রসিদ) নিয়ে যায়।"""
    mid = session['mid']
    s = svc()
    n = next((x for x in s.notifications(mid) if x['id'] == id), None)
    try:
        s.mark_notification_read(now(), id, mid)
    except Exception:
        pass
    if n and n.get('link'):
        return redirect(url_for('my_receipt_detail', rid=n['link']))
    return redirect(url_for('notifications_page'))


@app.route('/notifications/<id>/delete', methods=['POST'])
def notification_delete(id):
    mid = session['mid']
    s = svc()
    try:
        s.delete_notification(now(), id, mid)
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('notifications_page'))


@app.route('/notifications/clear', methods=['POST'])
def notifications_clear():
    mid = session['mid']
    s = svc()
    s.clear_notifications(now(), mid)
    return redirect(url_for('notifications_page'))


@app.route('/my-bookings')
def my_bookings_page():
    mid = session['mid']
    s = svc()
    cur = now()
    rows = []
    for oid, b in s.market.bookings.items():
        if b['buyer'] != mid:
            continue
        p = s.market.products.get(b['product'])
        preview = s.preview_cancel_refund(oid, cur) if b['status'] == 'booked' else None
        rows.append(dict(oid=oid, product_name=p.name if p else b['product'], category=b['category'],
                          start_at=b['start_at'], end_at=b['end_at'], status=b['status'], price=b['price'],
                          cancel_preview_pct=preview))
    rows.sort(key=lambda r: r['start_at'], reverse=True)
    return render_template('my_bookings.html', rows=rows, msg=request.args.get('msg'), err=request.args.get('err'),
                            show_nav=True, active='profile')


@app.route('/my-bookings/<oid>/cancel', methods=['POST'])
def my_booking_cancel(oid):
    s = svc()
    mid = session['mid']
    try:
        b = s.market.bookings.get(oid)
        if b is None or b['buyer'] != mid:
            raise ValueError('এই বুকিং তোমার নয়।')
        s.cancel_booking(now(), oid)
        return redirect(url_for('my_bookings_page', msg='বুকিং বাতিল হয়েছে।'))
    except Exception as e:
        return redirect(url_for('my_bookings_page', err=str(e)))


@app.route('/my-orders')
def my_orders_page():
    """মেম্বারের নিজের সব কেনাকাটা এক জায়গায় — অনলাইন/রাইডার-ডেলিভারি অর্ডার, দোকানে-গিয়ে-কেনা রসিদ, আর
    হোটেল/কোর্স বুকিং, তারিখ অনুযায়ী (নতুন আগে) একসাথে তালিকা (৩ ডিসেম্বর)। প্রতি লাইনে সেই লেনদেনের নিজের
    পয়েন্ট দেখানো হয় (এটা আগে থেকেই প্রোডাক্ট কার্ডে মেম্বার দেখে) — কিন্তু সব মিলিয়ে সারাজীবনের মোট পয়েন্ট
    (m.cum) কখনো দেখানো হয় না, এটা শুধু অ্যাডমিন-অনলি (আগের সিদ্ধান্ত)। এই পাতা শুধু কাস্টমার নিজে দেখে,
    দোকানদার কখনো দেখে না — তাই দোকানে-কেনা রসিদের পয়েন্টও এখানে দেখানো যায় (রসিদ-পাতার পুরনো নিয়ম, যেখানে
    দোকানদারও দেখতে পারে বলে পয়েন্ট দেখানো হয় না, সেটা অপরিবর্তিত থাকছে)।"""
    mid = session['mid']
    s = svc()
    rows = []

    DISPATCH_STEPS = [('pending', 'অর্ডার হয়েছে'), ('ready', 'প্রস্তুত হচ্ছে'),
                       ('picked_up', 'পাঠানো হয়েছে'), ('dispatched', 'ডেলিভারি হয়েছে')]
    DISPATCH_ORDER = {k: i for i, (k, _) in enumerate(DISPATCH_STEPS)}

    for oid, o in s.market.orders.items():
        if o['buyer'] != mid or o.get('channel') == 'in_store':
            continue   # ইন-স্টোর কেনাকাটা নিচে রসিদ হিসেবে আলাদাভাবে যোগ হবে
        p = s.market.products.get(o.get('product'))
        steps = None
        cancelable = False
        if not o.get('refunded') and o.get('channel') is None:
            # শুধু সাধারণ কুরিয়ার-ডেলিভারি অর্ডারের জন্য ধাপ-তালিকা (রাইডার-ডেলিভারি/বুকিং/দোকানে-কেনা আলাদা, এখানে নয়)
            dstatus = s.dispatch_status_for(oid)
            if dstatus is not None:
                reached = DISPATCH_ORDER.get(dstatus, 0)
                steps = [dict(label=lbl, done=(DISPATCH_ORDER[k] <= reached)) for k, lbl in DISPATCH_STEPS]
                # কাস্টমার নিজে বাতিল করতে পারবে শুধু 'অর্ডার হয়েছে' ধাপে থাকতে থাকতেই — দোকানদার প্রস্তুত
                # করা শুরু করে দিলে (ready/picked_up/dispatched) আর নিজে বাতিল করা যাবে না (৩ ডিসেম্বর)
                cancelable = (dstatus == 'pending')
        rows.append(dict(kind='order', label=(p.name if p else o.get('product') or '—'),
                          at=o['at'], price=o['price'], points=o['points'],
                          status=('ফেরত দেওয়া হয়েছে' if o.get('refunded') else 'নিশ্চিত হয়েছে'),
                          steps=steps, link=None, oid=oid, cancelable=cancelable))

    for r in s.instore_receipts_for(mid):
        sup = s.market.suppliers.get(r.shop)
        sids = {it['sid'] for it in r.items if it.get('sid')}
        pts = sum((s.instore.sales[sid].points for sid in sids if sid in s.instore.sales), D(0))
        rows.append(dict(kind='receipt', label=(sup.name if sup else r.shop), at=r.at, price=r.total,
                          points=(pts if sids else None), status=f'{len(r.items)}টা আইটেম',
                          link=url_for('my_receipt_detail', rid=r.id)))

    for oid, b in s.market.bookings.items():
        if b['buyer'] != mid:
            continue
        p = s.market.products.get(b['product'])
        rows.append(dict(kind='booking', label=(p.name if p else b['product']), at=b['booked_at'], price=b['price'],
                          points=b['points'], status=('বাতিল হয়েছে' if b['status'] == 'cancelled' else 'বুকড'),
                          link=url_for('my_bookings_page')))

    rows.sort(key=lambda r: r['at'], reverse=True)
    return render_template('my_orders.html', rows=rows, show_nav=True, active='profile',
                            msg=request.args.get('msg'), err=request.args.get('err'))


@app.route('/my-orders/<oid>/cancel', methods=['POST'])
def my_order_cancel(oid):
    """কাস্টমার নিজে অর্ডার বাতিল করে (৩ ডিসেম্বর) — শুধু দোকানদার প্রস্তুত করা শুরু করার আগে
    ('অর্ডার হয়েছে' ধাপ পর্যন্ত), দারাজের মতোই। দোকানদার 'রেডি' মার্ক করে দিলে আর নিজে বাতিল করা যায় না,
    তখন সাহায্য/সাপোর্টে যোগাযোগ করতে হবে।"""
    s = svc()
    mid = session['mid']
    try:
        o = s.market.orders.get(oid)
        if o is None or o['buyer'] != mid:
            raise ValueError('এই অর্ডার তোমার নয়।')
        if o.get('refunded'):
            raise ValueError('এই অর্ডার আগেই বাতিল হয়ে গেছে।')
        if o.get('channel') is not None:
            raise ValueError('এই অর্ডার এখান থেকে বাতিল করা যাবে না।')
        if s.dispatch_status_for(oid) != 'pending':
            raise ValueError('দোকানদার প্রোডাক্ট প্রস্তুত করা শুরু করে দিয়েছে, তাই এখন আর নিজে বাতিল করা যাবে না।')
        s.market_refund(now(), oid)
        return redirect(url_for('my_orders_page', msg='অর্ডার বাতিল হয়েছে।'))
    except Exception as e:
        return redirect(url_for('my_orders_page', err=str(e)))


def _company_mid(s):
    """পুরো গাছের মাথার (কোম্পানির নিজের) আইডি খুঁজে বের করে — রেফারার ছাড়া সরাসরি কেনা গ্রাহকদের এর নিচে বসানো হয়।"""
    return next(mid for mid, m in s._eng().m.items() if m.is_company)


def _complete_purchase(pid, ref, name, phone):
    """শেয়ার-লিংক বা সরাসরি দোকান-পাতা — দুই জায়গা থেকেই কেনার মূল লজিক একই।
    লগইন করা থাকলে নিজের আইডি দিয়েই কেনে (রেফারার অপরিবর্তিত); না থাকলে নাম+ফোন দিয়ে
    নতুন আইডি তৈরি হয়ে ref-এর (বা কোম্পানির) নিচে বসে যায়।"""
    s = svc()
    logged_in_mid = session.get('mid')
    is_new = logged_in_mid is None
    buyer = logged_in_mid or new_id('C')
    if is_new and not name:
        raise ValueError('নাম দিতে হবে।')
    if is_new and not phone:
        raise ValueError('ফোন নম্বর দিতে হবে।')
    s.shared_market_order(now(), new_id('o'), buyer, ref, pid, qty=1, address=_address_from_form())
    if is_new:
        s.preregister(now(), buyer, name, phone=phone)
        session['mid'] = buyer   # কেনার সাথে সাথেই নিজের নতুন আইডিতে লগইন হয়ে যায়
    return buyer, is_new


# ---------- শেয়ার-করা লিংক দিয়ে কেনা (পাবলিক পাতা, লগইন লাগে না) ----------
@app.route('/p/<pid>')
def share_landing(pid):
    s = svc()
    ref = request.args.get('ref', '').strip()
    p = s.market.products.get(pid)
    if p is None or not p.active or not p.approved:
        return render_template('share_landing.html', error='এই প্রোডাক্ট পাওয়া যায়নি বা এখন বিক্রির জন্য নেই।')
    if ref not in s._eng().m:
        return render_template('share_landing.html', error='এই শেয়ার-লিংকটা সঠিক নয়।')
    sup = s.market.suppliers.get(p.supplier)
    logged_in_mid = session.get('mid')
    return render_template('share_landing.html', p=p, ref=ref, supplier_name=sup.name if sup else p.supplier,
                            logged_in_mid=logged_in_mid, err=request.args.get('err'),
                            show_nav=bool(logged_in_mid), active='market')


@app.route('/p/<pid>/buy', methods=['POST'])
def share_buy(pid):
    ref = request.form.get('ref', '').strip()
    name = request.form.get('name', '').strip()
    phone = request.form.get('phone', '').strip()
    try:
        buyer, is_new = _complete_purchase(pid, ref, name, phone)
    except Exception as e:
        return redirect(url_for('share_landing', pid=pid, ref=ref, err=str(e)))
    s = svc()
    return render_template('share_thanks.html', is_new=is_new, mid=buyer,
                            status=s._eng().registration_status(buyer), show_nav=False)


@app.route('/share/activate-now', methods=['POST'])
def share_activate_now():
    mid = session['mid']
    s = svc()
    division = request.form.get('division', '').strip()
    district = request.form.get('district', '').strip()
    upazila = request.form.get('upazila', '').strip()
    thana = request.form.get('thana', '').strip()
    address = request.form.get('address', '').strip()
    nid = request.form.get('nid', '').strip()
    try:
        s.activate_registration(now(), mid, division=division, district=district, upazila=upazila,
                                 thana=thana, address=address, nid=nid)
        flash('তুমি এখন পূর্ণ সদস্য! নিজের ড্যাশবোর্ড থেকে এখন টিম-নেটওয়ার্কও দেখতে পারবে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('main_page'))


# ---------- পাবলিক দোকান পাতা (লগইন ছাড়াই সব প্রোডাক্ট, পয়েন্ট ছাড়া) ----------
@app.route('/shop')
def shop_page():
    s = svc()
    products = []
    for p in s.market.products.values():
        if not p.active or not p.approved:
            continue
        sup = s.market.suppliers.get(p.supplier)
        products.append(dict(id=p.id, name=p.name, price=p.price, category=p.category,
                              supplier_name=sup.name if sup else p.supplier))
    logged_in_mid = session.get('mid')
    return render_template('shop.html', products=products, logged_in_mid=logged_in_mid,
                            err=request.args.get('err'), show_nav=bool(logged_in_mid), active='market')


@app.route('/shop/buy/<pid>', methods=['POST'])
def shop_buy(pid):
    s = svc()
    name = request.form.get('name', '').strip()
    phone = request.form.get('phone', '').strip()
    try:
        ref = session.get('mid') or _company_mid(s)
        buyer, is_new = _complete_purchase(pid, ref, name, phone)
    except Exception as e:
        return redirect(url_for('shop_page', err=str(e)))
    return render_template('share_thanks.html', is_new=is_new, mid=buyer,
                            status=s._eng().registration_status(buyer), show_nav=False)


def _otp_pending(s, mid, purpose):
    """এই purpose-এ কোড পাঠানো হয়েছে, এখনো যাচাই/মেয়াদ শেষ হয়নি কিনা।"""
    rec = s.otp.get((mid, purpose))
    return bool(rec) and not rec['verified'] and now() <= rec['expires']


@app.route('/wallet')
def wallet_page():
    mid = session['mid']
    s = svc()
    v = s.member_view(mid, now())
    cash_office_enabled = bool(s.settings.val['cash_withdraw_office_enabled'])
    cash_shop_enabled = bool(s.settings.val['cash_withdraw_shop_enabled'])
    shop_list = []
    if cash_shop_enabled:
        # শুধু টপ-আপ মোডের দোকান — দৈনিক-বকেয়া মোডে owed কম/শূন্য থাকলে বাড়তি ক্রেডিট হারিয়ে যেত
        shop_list = sorted(({'id': x.id, 'name': x.name} for x in s.market.suppliers.values()
                            if x.physical and x.approved and x.settlement_mode == 'topup'), key=lambda d: d['name'])
    return render_template('wallet.html', v=v, show_nav=True, active='wallet',
                            otp_add_sent=_otp_pending(s, mid, 'add_account'),
                            otp_wd_sent=_otp_pending(s, mid, 'withdraw'),
                            cash_office_enabled=cash_office_enabled, cash_shop_enabled=cash_shop_enabled,
                            shop_list=shop_list)


@app.route('/wallet/account/otp', methods=['POST'])
def wallet_account_otp():
    mid = session['mid']
    s = svc()
    code = s.request_otp(now(), mid, 'add_account')
    reg = s._eng().m[mid].reg
    otp_flash(code, bool(reg and reg.get('email')))
    return redirect(url_for('wallet_page'))


@app.route('/wallet/account/add', methods=['POST'])
def wallet_account_add():
    mid = session['mid']
    s = svc()
    account = request.form.get('account', '').strip()
    otp = request.form.get('otp', '').strip()
    try:
        s.verify_otp(now(), mid, 'add_account', otp)
        s.add_account(now(), mid, account)
        flash('অ্যাকাউন্ট যোগ হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('wallet_page'))


@app.route('/reactivate/apply', methods=['POST'])
def reactivate_apply():
    mid = session['mid']
    s = svc()
    try:
        s.apply_reactivate(now(), mid)
        flash('আইডি আবার সচল হয়েছে, এখন থেকে তোলা যাবে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('main_page'))


@app.route('/wallet/withdraw/otp', methods=['POST'])
def wallet_withdraw_otp():
    mid = session['mid']
    s = svc()
    code = s.request_otp(now(), mid, 'withdraw')
    reg = s._eng().m[mid].reg
    otp_flash(code, bool(reg and reg.get('email')))
    return redirect(url_for('wallet_page'))


@app.route('/wallet/withdraw', methods=['POST'])
def wallet_withdraw():
    mid = session['mid']
    s = svc()
    method = request.form.get('method', 'account')
    account = request.form.get('account')
    shop = request.form.get('shop')
    amount_raw = request.form.get('amount', '').strip()
    otp = request.form.get('otp', '').strip()
    try:
        amount = D(amount_raw)
        s.verify_otp(now(), mid, 'withdraw', otp)
        if method == 'cash_shop':
            wid = s.withdraw(now(), mid, amount, method='cash_shop', shop=shop)
            pickup_otp = s._eng().withdrawals[wid]['pickup_otp']
            flash(f'তোলার আবেদন জমা হয়েছে — দোকানে গিয়ে এই কোডটা দেখাও: {pickup_otp}', 'success')
        elif method == 'cash_office':
            s.withdraw(now(), mid, amount, method='cash_office')
            flash('তোলার আবেদন জমা হয়েছে — অফিসে এসে NID দেখিয়ে ক্যাশ নিতে পারবে।', 'success')
        else:
            s.withdraw(now(), mid, amount, account)
            flash('তোলার আবেদন জমা হয়েছে।', 'success')
    except InvalidOperation:
        flash('টাকার অঙ্ক ঠিকমতো লেখা হয়নি।', 'error')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('wallet_page'))


@app.route('/team')
def team_page():
    mid = session['mid']
    s = svc()
    v = s.member_view(mid, now())
    e = s._eng()
    direct_count = sum(1 for mm in e.m.values() if mm.referrer == mid)
    # পুরো টিম (নিচের সব স্তর) গণনা — গাছ ছোট বলে সরাসরি BFS, বড় হলে পরে ক্যাশ করা যাবে
    team_count = 0
    frontier = list(e.m[mid].children)
    while frontier:
        team_count += len(frontier)
        nxt = []
        for cid in frontier:
            nxt.extend(e.m[cid].children)
        frontier = nxt
    referred_shops = []
    for sup in s.market.suppliers.values():
        if sup.referred_by == mid:
            rate = s.market.supplier_referral_rate(sup.id, now(), s.settings)
            referred_shops.append(dict(id=sup.id, name=sup.name, active=sup.referral_active,
                                        rate=str(rate) if rate else None))
    supplier_apply_link = f"{request.host_url.rstrip('/')}{url_for('supplier_apply', ref=mid)}"
    return render_template('team.html', v=v, mid=mid, direct_count=direct_count, team_count=team_count,
                            referred_shops=referred_shops, supplier_apply_link=supplier_apply_link,
                            show_nav=True, active='team')


@app.route('/profile')
def profile_page():
    mid = session['mid']
    s = svc()
    v = s.member_view(mid, now())
    e = s._eng()
    m = e.m[mid]
    reg = m.reg or {}
    name = reg.get('name') or mid
    joined = m.joined.strftime('%d %B, %Y') if m.joined else '—'
    social = dict(facebook=s.settings.val.get('social_facebook', ''), youtube=s.settings.val.get('social_youtube', ''),
                  instagram=s.settings.val.get('social_instagram', ''), whatsapp=s.settings.val.get('social_whatsapp', ''))
    coin = s.coin_wallet_summary(mid, now())
    checkin = s.coin_checkin_status(mid, now())
    is_member = e.registration_status(mid) == 'active'
    return render_template('profile.html', v=v, mid=mid, name=name, reg=reg, joined=joined, social=social,
                            coin=coin, checkin=checkin, is_member=is_member,
                            show_nav=True, active='profile', msg=request.args.get('msg'), err=request.args.get('err'))


@app.route('/profile/email', methods=['POST'])
def profile_set_email():
    """১২ ডিসেম্বর: সদস্য নিজের ইমেইল বসায়/বদলায় — থাকলে ওটিপি (অ্যাকাউন্ট যোগ/উত্তোলনের) এখানে যাবে,
    নাহলে ফোনে (টেস্ট মোড)।"""
    mid = session['mid']
    s = svc()
    email = request.form.get('email', '').strip() or None
    try:
        s.set_member_email(now(), mid, email)
        flash('ইমেইল সংরক্ষণ করা হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('profile_page'))


@app.route('/coin/checkin', methods=['POST'])
def coin_checkin():
    mid = session['mid']
    s = svc()
    try:
        amount = s.coin_visit_checkin(now(), mid)
        return redirect(url_for('profile_page', msg=f'আজকের ভিজিট-কয়েন পেয়েছ: {amount} কয়েন'))
    except Exception as e:
        return redirect(url_for('profile_page', err=str(e)))


@app.route('/coin/info')
def coin_info_page():
    s = svc()
    v = s.settings.val
    info = dict(
        visit_amount=int(v['coin_visit_amount']), visit_max_per_day=int(v['coin_visit_max_per_day']),
        daily_cap=int(v['coin_daily_cap']), visit_expiry_hours=int(v['coin_engagement_expiry_hours']),
        purchase_expiry_days=int(v['coin_purchase_expiry_days']),
        referrer_share_pct=v['coin_referrer_share_pct'],
    )
    return render_template('coin_info.html', info=info, show_nav=True, active='profile')


@app.route('/about')
def about_page():
    """আমাদের সম্পর্কে — লগইন ছাড়াই দেখা যায় (১১ ডিসেম্বর)।"""
    return render_template('about.html', show_nav=False)


@app.route('/terms')
def terms_page():
    """টার্মস অ্যান্ড কন্ডিশন্স — লগইন ছাড়াই দেখা যায় (রেজিস্ট্রেশন/আবেদনের সম্মতি-চেকবক্স থেকে লিংক করা, ৩ ডিসেম্বর)।"""
    return render_template('terms.html', show_nav=False)


@app.route('/privacy')
def privacy_page():
    """প্রাইভেসি পলিসি — লগইন ছাড়াই দেখা যায় (৩ ডিসেম্বর)।"""
    return render_template('privacy.html', show_nav=False)


def _team_count(e, mid):
    """পুরো টিম (নিচের সব স্তর) গণনা — ম্যাট্রিক্সের children দিয়ে BFS।"""
    count = 0
    frontier = list(e.m[mid].children)
    while frontier:
        count += len(frontier)
        nxt = []
        for cid in frontier:
            nxt.extend(e.m[cid].children)
        frontier = nxt
    return count


def _rank_no(e, mid):
    cfg = e.cfg
    m = e.m[mid]
    return max((r for r in range(1, cfg.max_rank + 1) if ('R', r) in m.done), default=0)


RANK_NAMES_FALLBACK = None  # service.py-র RANKS ব্যবহার করবো


@app.route('/staff/login', methods=['GET', 'POST'])
def staff_login():
    """১১ ডিসেম্বর: অ্যাডমিন ও মডারেটর — দুজনেরই একমাত্র ঢোকার পথ, সম্পূর্ণ গোপন (কাস্টমার/সাপ্লায়ার
    অ্যাপের কোথাও এর লিংক নেই)। অ্যাডমিনের আইডি নিজেই পাসওয়ার্ড চেক করে, মডারেটরের আইডি+পাসওয়ার্ড
    staff.py-এর মধ্যে যাচাই হয়। দুই ক্ষেত্রেই এরপর ফোনে ওটিপি পাঠানো হয়।"""
    if request.method == 'POST':
        sid = request.form.get('staff_id', '').strip()
        pw = request.form.get('password', '')
        s = svc()
        if sid == ADMIN_MID:
            if not check_admin_password(pw):
                return render_template('staff_login.html', error='আইডি বা পাসওয়ার্ড ঠিক নেই।')
            code = s.request_otp(now(), ADMIN_MID, 'staff_login')
            reg = s._eng().m[ADMIN_MID].reg
            session['staff_pending'] = ADMIN_MID
            otp_flash(code, bool(reg and reg.get('email')))
            return redirect(url_for('staff_verify_otp'))
        try:
            s.staff.check_login(sid, pw)
            code = s.request_staff_otp(now(), sid, 'staff_login')
            mo = s.staff.moderators.get(sid)
            session['staff_pending'] = sid
            otp_flash(code, bool(mo and mo.email))
            return redirect(url_for('staff_verify_otp'))
        except Exception as e:
            return render_template('staff_login.html', error=str(e))
    return render_template('staff_login.html')


@app.route('/staff/verify-otp', methods=['GET', 'POST'])
def staff_verify_otp():
    if request.method == 'POST':
        s = svc()
        otp = request.form.get('otp', '').strip()
        pending = session.get('staff_pending')
        if not pending:
            return redirect(url_for('staff_login'))
        try:
            if pending == ADMIN_MID:
                s.verify_otp(now(), ADMIN_MID, 'staff_login', otp)
                session['mid'] = ADMIN_MID
                session['admin_verified'] = True
                session.pop('staff_pending', None)
                return redirect(url_for('admin_dashboard'))
            else:
                s.verify_staff_otp(now(), pending, 'staff_login', otp)
                session['stid'] = pending
                session['staff_verified'] = True
                session.pop('staff_pending', None)
                return redirect(url_for('moderator_home'))
        except Exception as e:
            return render_template('staff_verify_otp.html', error=str(e))
    return render_template('staff_verify_otp.html')


@app.route('/staff/forgot-password', methods=['GET', 'POST'])
def staff_forgot_password():
    """১২ ডিসেম্বর: অ্যাডমিন পাসওয়ার্ড ভুলে গেলে — তার (member) reg.email সেট থাকলে সেখানে,
    নাহলে ফোনে (এখনো টেস্ট মোড) কোড পাঠানো হয়। শুধু অ্যাডমিনের (BABU) জন্য — মডারেটরের পাসওয়ার্ড
    ভুলে গেলে আপাতত অ্যাডমিনকেই বলে নতুন করে বসিয়ে দিতে হবে (মডারেটর-ম্যানেজমেন্ট পাতা থেকে)।"""
    if request.method == 'POST':
        sid = request.form.get('staff_id', '').strip()
        if sid != ADMIN_MID:
            return render_template('staff_forgot_password.html', error='এই আইডির জন্য এখান থেকে রিসেট করা যায় না।')
        s = svc()
        code = s.request_admin_otp(now(), ADMIN_MID, 'admin_pw_reset')
        reg = s._eng().m[ADMIN_MID].reg
        session['admin_reset_pending'] = True
        otp_flash(code, bool(reg and reg.get('email')))
        return redirect(url_for('staff_forgot_password_verify'))
    return render_template('staff_forgot_password.html')


@app.route('/staff/forgot-password/verify', methods=['GET', 'POST'])
def staff_forgot_password_verify():
    if not session.get('admin_reset_pending'):
        return redirect(url_for('staff_forgot_password'))
    if request.method == 'POST':
        s = svc()
        code = request.form.get('otp', '').strip()
        pw1 = request.form.get('password', '')
        pw2 = request.form.get('password2', '')
        if len(pw1) < 6:
            return render_template('staff_forgot_password_verify.html', error='পাসওয়ার্ড অন্তত ৬ অক্ষরের হতে হবে।')
        if pw1 != pw2:
            return render_template('staff_forgot_password_verify.html', error='দুই জায়গায় একই পাসওয়ার্ড দাও।')
        try:
            s.verify_admin_otp(now(), ADMIN_MID, 'admin_pw_reset', code)
            s.finalize_admin_password(now(), ADMIN_MID, generate_password_hash(pw1), 'admin_pw_reset', by=ADMIN_MID)
            session.pop('admin_reset_pending', None)
            flash('নতুন পাসওয়ার্ড বসানো হয়েছে — এখন লগইন করো।', 'success')
            return redirect(url_for('staff_login'))
        except Exception as e:
            return render_template('staff_forgot_password_verify.html', error=str(e))
    return render_template('staff_forgot_password_verify.html')


@app.route('/admin/security', methods=['GET'])
def admin_security():
    """১২ ডিসেম্বর: শুধু অ্যাডমিনের নিজের নিরাপত্তা পাতা — রিকভারি ইমেইল (reg.email) আর পাসওয়ার্ড
    এখান থেকে বদলানো যায়। সাধারণ সদস্যের ইমেইলের সাথে একই ফিল্ড — আলাদা কিছু না।"""
    s = svc()
    reg = s._eng().m[ADMIN_MID].reg
    email = reg.get('email') if reg else None
    masked_email = None
    if email:
        at_i = email.find('@')
        masked_email = (email[:2] + '***' + email[at_i:]) if at_i > 2 else '***' + email[at_i:]
    return render_template('admin_security.html', masked_email=masked_email, active='staff')


@app.route('/admin/security/email', methods=['POST'])
def admin_security_set_email():
    s = svc()
    email = request.form.get('email', '').strip()
    if email:
        s.set_member_email(now(), ADMIN_MID, email)
        flash('রিকভারি ইমেইল বসানো হয়েছে।', 'success')
    return redirect(url_for('admin_security'))


@app.route('/admin/security/password/otp', methods=['POST'])
def admin_security_password_otp():
    s = svc()
    code = s.request_admin_otp(now(), ADMIN_MID, 'admin_pw_change')
    reg = s._eng().m[ADMIN_MID].reg
    otp_flash(code, bool(reg and reg.get('email')))
    return redirect(url_for('admin_security'))


@app.route('/admin/security/password', methods=['POST'])
def admin_security_set_password():
    s = svc()
    code = request.form.get('otp', '').strip()
    pw1 = request.form.get('password', '')
    pw2 = request.form.get('password2', '')
    if len(pw1) < 6:
        flash('পাসওয়ার্ড অন্তত ৬ অক্ষরের হতে হবে।', 'error')
        return redirect(url_for('admin_security'))
    if pw1 != pw2:
        flash('দুই জায়গায় একই পাসওয়ার্ড দাও।', 'error')
        return redirect(url_for('admin_security'))
    try:
        s.verify_admin_otp(now(), ADMIN_MID, 'admin_pw_change', code)
        s.finalize_admin_password(now(), ADMIN_MID, generate_password_hash(pw1), 'admin_pw_change', by=current_staff_actor())
        flash('পাসওয়ার্ড বদলানো হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_security'))


@app.route('/admin')
def admin_dashboard():
    s = svc()
    e = s._eng()
    today = now().date()
    active_count = sum(1 for mid, m in e.m.items() if not m.is_company and e.status(mid, today) in ('green', 'yellow'))
    today_sales = sum((x['amount'] for x in e.ledger if x['day'] == today and x['amount'] > 0
                       and x['member'] not in ('RESERVE', 'FRAUD_LOG')), D(0))
    withdrawals = sorted((w for w in e.withdrawals.values() if w['status'] == 'pending'),
                         key=lambda w: w['day'])
    pending_withdraw_amount = sum((w['amount'] for w in withdrawals), D(0))
    pending_suppliers = [sup for sup in s.market.suppliers.values() if sup.consented and not sup.approved]
    fraud_alerts = s.fraud_alerts(now())
    reactivation_log = s.reactivation_log()[:5]
    awaiting_confirm_count = len(s.bookings_awaiting_confirm(now()))
    return render_template('admin_dashboard.html', admin_mid=ADMIN_MID, today=today.strftime('%d %B, %Y'),
                            today_sales=today_sales, active_count=active_count,
                            pending_withdraw_amount=pending_withdraw_amount, withdrawals=withdrawals,
                            pending_suppliers=pending_suppliers, fraud_alerts=fraud_alerts,
                            reactivation_log=reactivation_log,
                            awaiting_confirm_count=awaiting_confirm_count,
                            active='dashboard')


_GROWTH_PERIODS = ('day', 'week', 'month', 'year')


def _growth_period_start(period, today):
    """ক্যালেন্ডার-তারিখ ভিত্তিক শুরু — রোলিং উইন্ডো (শেষ ৭/৩০ দিন) না, সিস্টেমের বাকি সব জায়গার
    মতোই দিন-ক্লোজিং কনভেনশন অনুসরণ করে (৩ ডিসেম্বর)।"""
    if period == 'week':
        return today - timedelta(days=today.weekday())   # সোমবার থেকে
    if period == 'month':
        return today.replace(day=1)
    if period == 'year':
        return today.replace(month=1, day=1)
    return today   # 'day' — আজ মধ্যরাত থেকে


@app.route('/admin/growth-report')
def admin_growth_report():
    """অ্যাডমিন গ্রোথ রিপোর্ট — আজ/সপ্তাহ/মাস/বছর ট্যাব, প্রতিটায়: মেম্বার সংখ্যা, অনলাইন+ইন-স্টোর
    মিলিয়ে মোট বিক্রি (আগের সমান সময়ের সাথে তুলনা), টপ-সেলিং দোকান/প্রোডাক্ট, কোম্পানির কমিশন ইনকাম।
    ফেরত হওয়া বিক্রি/অর্ডার (market.orders-এর 'refunded' ফ্ল্যাগ — দুই চ্যানেলেই নির্ভুলভাবে বসে)
    সবখান থেকেই বাদ (৩ ডিসেম্বর)।"""
    s = svc()
    e = s._eng()
    period = request.args.get('period', 'day')
    if period not in _GROWTH_PERIODS:
        period = 'day'
    today = now().date()
    start = _growth_period_start(period, today)

    # ---- আগের সমান সময়কাল (ট্রেন্ড তুলনার জন্য) ----
    if period == 'day':
        prev_start, prev_end = start - timedelta(days=1), start
    elif period == 'week':
        prev_start, prev_end = start - timedelta(days=7), start
    elif period == 'month':
        prev_month_end = start - timedelta(days=1)
        prev_start, prev_end = prev_month_end.replace(day=1), start
    else:
        prev_start, prev_end = start.replace(year=start.year - 1), start

    # ---- মেম্বার সংখ্যা ----
    total_members = sum(1 for m in e.m.values() if not m.is_company)
    new_members = sum(1 for m in e.m.values()
                       if not m.is_company and m.joined is not None and m.joined >= start)

    # ---- বিক্রি, কমিশন, টপ-সেলার (অনলাইন + ইন-স্টোর একসাথে, market.orders থেকে) ----
    def totals_for(range_start, range_end=None):
        sales = D(0)
        commission = D(0)
        by_supplier = {}
        by_product = {}
        for o in s.market.orders.values():
            if o.get('refunded'):
                continue
            d = o['at'].date()
            if d < range_start or (range_end is not None and d >= range_end):
                continue
            sales += o['price']
            commission += o['commission']
            by_supplier[o['supplier']] = by_supplier.get(o['supplier'], D(0)) + o['price']
            if o.get('product'):
                by_product[o['product']] = by_product.get(o['product'], D(0)) + o['price']
        return sales, commission, by_supplier, by_product

    total_sales, commission_income, by_supplier, by_product = totals_for(start)
    prev_sales, _, _, _ = totals_for(prev_start, prev_end)
    if prev_sales > 0:
        trend_pct = ((total_sales - prev_sales) / prev_sales * D(100)).quantize(D('0.1'))
    else:
        trend_pct = None

    top_suppliers = [dict(name=(s.market.suppliers[sid].name if sid in s.market.suppliers else sid), amount=amt)
                     for sid, amt in sorted(by_supplier.items(), key=lambda x: -x[1])[:5]]
    top_products = [dict(name=(s.market.products[pid].name if pid in s.market.products else pid), amount=amt)
                     for pid, amt in sorted(by_product.items(), key=lambda x: -x[1])[:5]]

    period_labels = dict(day='আজ', week='এই সপ্তাহে', month='এই মাসে', year='এই বছরে')
    return render_template('admin_growth_report.html', period=period, period_label=period_labels[period],
                            total_members=total_members, new_members=new_members,
                            total_sales=total_sales, trend_pct=trend_pct,
                            commission_income=commission_income,
                            top_suppliers=top_suppliers, top_products=top_products,
                            active='dashboard')


def _after_withdraw_action_redirect():
    """মডারেটর (যার শুধু 'withdrawals' অ্যাক্সেস) একশনের পর নিজের পাতাতেই ফিরবে, অ্যাডমিন
    নিজের ড্যাশবোর্ডে — ১১ ডিসেম্বর।"""
    if session.get('stid'):
        return redirect(url_for('admin_withdrawals_page'))
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/withdraw/<wid>/pay', methods=['POST'])
def admin_withdraw_pay(wid):
    s = svc()
    try:
        s.pay_withdrawal(now(), wid, charge=D(0), by=current_staff_actor())
        flash('পরিশোধ হিসেবে চিহ্নিত করা হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return _after_withdraw_action_redirect()


@app.route('/admin/withdraw/<wid>/reject', methods=['POST'])
def admin_withdraw_reject(wid):
    s = svc()
    reason = request.form.get('reason', '')
    try:
        s.reject_withdrawal(now(), wid, reason, by=current_staff_actor())
        flash('আবেদন বাতিল করা হয়েছে, টাকা ফেরত জমা হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return _after_withdraw_action_redirect()


@app.route('/admin/withdrawals')
def admin_withdrawals_page():
    """মডারেটরদের জন্য টাকা-তোলার অনুরোধের আলাদা পাতা ('withdrawals' ডিপার্টমেন্ট) — একই তালিকা
    যা অ্যাডমিন ড্যাশবোর্ডেও দেখায়, কিন্তু এখানে সম্পূর্ণ তালিকা একসাথে (১১ ডিসেম্বর)।"""
    s = svc()
    e = s._eng()
    withdrawals = sorted((w for w in e.withdrawals.values() if w['status'] == 'pending'),
                         key=lambda w: w['day'])
    return render_template('admin_withdrawals.html', withdrawals=withdrawals, active='withdrawals')


@app.route('/admin/members')
def admin_members():
    s = svc()
    e = s._eng()
    today = now().date()
    q = (request.args.get('q') or '').strip().lower()
    f = request.args.get('f', 'all')
    rows = []
    counts = dict(all=0, green=0, yellow=0, blocked=0)
    for mid, m in e.m.items():
        if m.is_company:
            continue
        status = e.status(mid, today)
        reg = m.reg or {}
        name = reg.get('name') or mid
        counts['all'] += 1
        if status in ('green',):
            counts['green'] += 1
        elif status in ('yellow', 'red', 'inactive'):
            counts['yellow'] += 1
        if status == 'blocked':
            counts['blocked'] += 1
        if q and q not in mid.lower() and q not in name.lower() and q not in (reg.get('phone') or '').lower():
            continue
        if f == 'green' and status != 'green':
            continue
        if f == 'yellow' and status not in ('yellow', 'red', 'inactive'):
            continue
        if f == 'blocked' and status != 'blocked':
            continue
        rows.append(dict(id=mid, name=name, status=status, rank=_rank_no(e, mid),
                          joined=m.joined.strftime('%d %b, %Y') if m.joined else '—'))
    fraud_alerts = s.fraud_alerts(now())
    return render_template('admin_members.html', members=rows, counts=counts, f=f, q=request.args.get('q', ''),
                            fraud_alerts=fraud_alerts, active='members')


@app.route('/admin/fraud-decide', methods=['POST'])
def admin_fraud_decide():
    s = svc()
    target = request.form.get('target', '')
    decision = request.form.get('decision', '')
    s.record_fraud_decision(now(), target, decision, by=current_staff_actor())
    flash('সিদ্ধান্ত খাতায় লেখা হয়েছে।', 'success')
    return redirect(url_for('admin_members'))


@app.route('/admin/suppliers')
def admin_suppliers():
    s = svc()
    suppliers = list(s.market.suppliers.values())
    pending = [sup for sup in suppliers if sup.consented and not sup.approved]
    approved = [sup for sup in suppliers if sup.approved]
    today = now().date()
    payables = []
    for sup in approved:
        amt = s.supplier_payable(sup.id, today)
        if amt > D(0):
            payables.append(dict(id=sup.id, name=sup.name, amount=amt))
    pending_products = []
    for p in s.market.products.values():
        if p.approved:
            continue
        sup = s.market.suppliers.get(p.supplier)
        pending_products.append(dict(id=p.id, name=p.name, price=p.price, image=p.image,
                                      supplier_name=sup.name if sup else p.supplier))
    challan_rows = []
    for sup in approved:
        challan_rows.append(dict(id=sup.id, name=sup.name, ok=s.vat_challan_ok(sup.id, today)))

    pending_reviews = []
    for r in s.pending_reviews():
        rp = s.market.products.get(r['pid'])
        pending_reviews.append(dict(id=r['id'], mid=r['mid'], stars=r['stars'], comment=r['comment'],
                                     product_name=rp.name if rp else r['pid']))

    AD_STATUS_BN = {'pending_payment': 'পেমেন্ট-অপেক্ষায়', 'active': 'সক্রিয়', 'expired': 'মেয়াদ শেষ'}
    ads = []
    for a in s.market.ads.values():
        p = s.market.products.get(a['product'])
        sup = s.market.suppliers.get(a['supplier'])
        status = s.ad_status(a['id'], today)
        ads.append(dict(id=a['id'], product_name=p.name if p else a['product'],
                         supplier_name=sup.name if sup else a['supplier'], package=a['package'],
                         fee=a['fee'], status=status, status_label=AD_STATUS_BN.get(status, status),
                         expires_at=a['expires_at'], images=a.get('images', []), video=a.get('video')))
    ads.sort(key=lambda r: (r['status'] != 'pending_payment', r['id']))
    ad_products = []
    for p in s.market.products.values():
        if not p.active or not p.approved:
            continue
        sup = s.market.suppliers.get(p.supplier)
        ad_products.append(dict(id=p.id, name=p.name, supplier_name=sup.name if sup else p.supplier))
    ad_packages = [dict(size=sz, fee=s.settings.ad_fee.get(sz), days=s.settings.ad_days.get(sz))
                   for sz in s.settings.AD_PACKAGES]

    couriers = list(s.market.couriers.values())
    pending_couriers = [c for c in couriers if c.consented and not c.approved]
    approved_couriers = [c for c in couriers if c.approved]
    primary_courier = s.market.primary_courier

    referral_rates = {sup.id: s.market.supplier_referral_rate(sup.id, now(), s.settings) for sup in approved}

    return render_template('admin_suppliers.html', suppliers=suppliers, pending=pending, approved=approved,
                            categories=s.settings.categories, payables=payables,
                            pending_products=pending_products, challan_rows=challan_rows,
                            pending_reviews=pending_reviews,
                            ads=ads, ad_products=ad_products, ad_packages=ad_packages,
                            pending_couriers=pending_couriers, approved_couriers=approved_couriers,
                            primary_courier=primary_courier, referral_rates=referral_rates, active='suppliers')


@app.route('/admin/suppliers/<sid>/pay', methods=['POST'])
def admin_supplier_mark_paid(sid):
    s = svc()
    amount_raw = request.form.get('amount', '').strip()
    try:
        s.mark_supplier_paid(now(), sid, D(amount_raw), note='অ্যাডমিন সাপ্তাহিক পরিশোধ নিশ্চিত করেছেন')
        flash('পরিশোধ হিসেবে চিহ্নিত করা হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_suppliers'))


@app.route('/admin/suppliers/<sid>/approve', methods=['POST'])
def admin_supplier_approve(sid):
    s = svc()
    try:
        s.approve_supplier(now(), sid, by=current_staff_actor())
        flash('অনুমোদন করা হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_suppliers'))


@app.route('/admin/riders')
def admin_riders_page():
    s = svc()
    riders = list(s.riders().values())
    pending = [r for r in riders if not r.approved]
    approved = [r for r in riders if r.approved]
    return render_template('admin_riders.html', pending=pending, approved=approved, active='suppliers')


@app.route('/admin/riders/<rid>/approve', methods=['POST'])
def admin_rider_approve(rid):
    s = svc()
    reason = request.form.get('reason', '').strip()
    try:
        s.approve_rider(now(), rid, by=current_staff_actor(), reason=reason)
        flash('রাইডার অনুমোদন করা হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_riders_page'))


@app.route('/rider/apply', methods=['GET', 'POST'])
def rider_apply():
    s = svc()
    if request.method == 'POST':
        f = request.form
        rid = new_id('R')
        try:
            s.apply_rider(now(), rid,
                           name=f.get('name', '').strip(), phone=f.get('phone', '').strip(),
                           nid=f.get('nid', '').strip(), division=f.get('division', '').strip(),
                           district=f.get('district', '').strip(), upazila=f.get('upazila', '').strip(),
                           thana=f.get('thana', '').strip(), present_address=f.get('present_address', '').strip(),
                           account=f.get('account', '').strip(), guarantor_name=f.get('guarantor_name', '').strip(),
                           guarantor_nid=f.get('guarantor_nid', '').strip(), guarantor_phone=f.get('guarantor_phone', '').strip(),
                           shop_ref=f.get('shop_ref', '').strip(), top_matcher_ref=f.get('top_matcher_ref', '').strip(),
                           vehicle=f.get('vehicle', '').strip() or None, license_no=f.get('license_no', '').strip() or None,
                           agreement_accepted=bool(f.get('agreement_accepted')))
            return render_template('rider_apply.html', submitted=rid, show_nav=False)
        except Exception as e:
            flash(str(e), 'error')
    return render_template('rider_apply.html', submitted=None, show_nav=False)


DELIVERY_STATUS_BN = {'pending_shop': 'দোকান প্রস্তুত করছে', 'ready_for_pickup': 'পিকআপের অপেক্ষায়',
                       'picked_up': 'ডেলিভারির পথে', 'delivered': 'ডেলিভারি সম্পন্ন'}


# ---------- রাইডারের নিজের পাতা (বরাদ্দ অর্ডার দেখা, পিকআপ/ডেলিভারি কনফার্ম করা) ----------
@app.route('/rider/login', methods=['GET', 'POST'])
def rider_login():
    if request.method == 'POST':
        rid = request.form.get('rid', '').strip()
        phone = request.form.get('phone', '').strip()
        s = svc()
        r = s.riders().get(rid)
        if r is None:
            return render_template('rider_login.html', error=f'"{rid}" নামে কোনো রাইডার আইডি পাওয়া যায়নি।')
        if not r.approved:
            return render_template('rider_login.html', error='এই আইডি এখনো অ্যাডমিন অনুমোদন করেননি।')
        if r.phone != phone:
            return render_template('rider_login.html', error='আইডি অথবা ফোন নম্বর মিলছে না।')
        session['rid'] = rid
        return redirect(url_for('rider_dashboard'))
    return render_template('rider_login.html')


@app.route('/rider/logout')
def rider_logout():
    session.pop('rid', None)
    return redirect(url_for('rider_login'))


@app.route('/rider')
def rider_dashboard():
    s = svc()
    rid = session['rid']
    r = s.riders()[rid]
    rows = []
    for oid, o in sorted(s.delivery_orders().items(), key=lambda kv: kv[1].created_at, reverse=True):
        if o.rider != rid:
            continue
        shop = s.market.suppliers.get(o.shop)
        items_text = ', '.join(f"{it['name']} × {it['qty']}" for it in o.items)
        rows.append(dict(oid=oid, status=o.status, status_bn=DELIVERY_STATUS_BN.get(o.status, o.status),
                          shop_name=shop.name if shop else o.shop, items_text=items_text,
                          buyer_thana=o.buyer_thana, buyer_address=o.buyer_address,
                          delivery_rider_share=o.delivery_rider_share))
    return render_template('rider_dashboard.html', r=r, rows=rows[:30],
                            rider_notif_unread_count=s.rider_notifications_unread_count(rid), show_nav=False)


@app.route('/rider/duty', methods=['POST'])
def rider_toggle_duty():
    s = svc()
    rid = session['rid']
    on_duty = request.form.get('on_duty') == '1'
    try:
        s.set_rider_duty(now(), rid, on_duty)
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('rider_dashboard'))


@app.route('/rider/notifications')
def rider_notifications_page():
    rid = session['rid']
    s = svc()
    rows = s.rider_notifications(rid)
    return render_template('rider_notifications.html', rows=rows, show_nav=False)


@app.route('/rider/notifications/<id>/open', methods=['POST'])
def rider_notification_open(id):
    rid = session['rid']
    s = svc()
    try:
        s.mark_rider_notification_read(now(), id, rid)
    except Exception:
        pass
    return redirect(url_for('rider_notifications_page'))


@app.route('/rider/notifications/<id>/delete', methods=['POST'])
def rider_notification_delete(id):
    rid = session['rid']
    s = svc()
    try:
        s.delete_rider_notification(now(), id, rid)
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('rider_notifications_page'))


@app.route('/rider/notifications/clear', methods=['POST'])
def rider_notifications_clear():
    rid = session['rid']
    s = svc()
    s.clear_rider_notifications(now(), rid)
    return redirect(url_for('rider_notifications_page'))


@app.route('/rider/<oid>/pick-up', methods=['POST'])
def rider_mark_pick_up(oid):
    s = svc()
    try:
        s.rider_pick_up(now(), session['rid'], oid)
        flash('পিকআপ নিশ্চিত হয়েছে — এখন ডেলিভারি দিয়ে এসো।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('rider_dashboard'))


@app.route('/rider/<oid>/confirm-delivery', methods=['POST'])
def rider_confirm_delivery_order(oid):
    s = svc()
    otp_entered = request.form.get('otp', '').strip()
    try:
        s.confirm_delivery(now(), session['rid'], oid, otp_entered)
        flash('ডেলিভারি সম্পন্ন হয়েছে। ধন্যবাদ!', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('rider_dashboard'))


RIDER_SETTLEMENT_STATUS_BN = {'due': 'বাকি আছে', 'proof_submitted': 'প্রমাণ জমা হয়েছে — মিলিয়ে দেখার অপেক্ষায়',
                               'matched': 'মিলে গেছে, জমা নিশ্চিত', 'mismatch_amount': 'পরিমাণে গরমিল — আবার যোগাযোগ করো',
                               'mismatch_notfound': 'টাকা এখনো স্টেটমেন্টে পাওয়া যায়নি',
                               'duplicate': 'ডুপ্লিকেট দাবি — অ্যাডমিনের সাথে কথা বলো'}


@app.route('/rider/dues')
def rider_dues_page():
    """রাইডারের নিজের দৈনিক নগদ-জমার বকেয়া তালিকা — প্রতিদিনের ডেলিভারিতে কালেক্ট করা নগদের মধ্যে
    কোম্পানির ভাগ, আর সেটার প্রমাণ জমা দেওয়ার ফর্ম। দোকানদারের কমিশন-বকেয়ার (/supplier/dues) হুবহু একই নিয়ম।"""
    s = svc()
    rid = session['rid']
    dues = []
    for d in s.rider_settlement_due_list(rid):
        dues.append(dict(day=d.day, amount=d.amount, status=d.status,
                          status_bn=RIDER_SETTLEMENT_STATUS_BN.get(d.status, d.status),
                          proof_method=d.proof_method, proof_trxid=d.proof_trxid))
    dues.sort(key=lambda r: r['day'], reverse=True)
    return render_template('rider_dues.html', dues=dues, show_nav=False,
                            err=request.args.get('err'), msg=request.args.get('msg'))


@app.route('/rider/dues/<day>/submit-proof', methods=['POST'])
def rider_dues_submit_proof(day):
    s = svc()
    rid = session['rid']
    method = request.form.get('method', '').strip()
    amount = request.form.get('amount', '').strip()
    trxid = request.form.get('trxid', '').strip() or None
    photo_file = request.files.get('photo')
    try:
        photo_name = None
        if photo_file and photo_file.filename:
            photo_name = _save_proof_photo(photo_file, rid, day)
        s.rider_settlement_submit_proof(now(), rid, day, method, D(amount) if amount else amount,
                                         trxid=trxid, photo=photo_name)
        flash('প্রমাণ জমা হয়েছে — অ্যাডমিনের স্টেটমেন্টের সাথে মিলিয়ে দেখার অপেক্ষায়।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('rider_dues_page'))


# ---------- দোকানের ডেলিভারি অর্ডার (রাইডার-ডেলিভারির জন্য প্রস্তুত/রেডি মার্ক করা) ----------
@app.route('/supplier/deliveries')
def supplier_deliveries_page():
    s = svc()
    sid = session['sid']
    rows = []
    for oid, o in sorted(s.delivery_orders().items(), key=lambda kv: kv[1].created_at, reverse=True):
        if o.shop != sid:
            continue
        items_text = ', '.join(f"{it['name']} × {it['qty']}" for it in o.items)
        rows.append(dict(oid=oid, status=o.status, status_bn=DELIVERY_STATUS_BN.get(o.status, o.status),
                          items_text=items_text, product_total=o.product_total))
    return render_template('supplier_deliveries.html', rows=rows[:30], show_nav=False)


@app.route('/supplier/phone-order', methods=['GET', 'POST'])
def supplier_phone_order_page():
    """ফোনে কল করে অর্ডার করা কাস্টমারের জন্য দোকানদার নিজেই রাইডার-ডেলিভারি অর্ডার বানায় (৩ ডিসেম্বর) — শুধু
    আমাদের অ্যাক্টিভ মেম্বারদের জন্য (কাস্টমার নিজের আইডি ফোনে বলে দেয়); সাধারণ/বাইরের কাস্টমারের জন্য না,
    কারণ তাতে পয়েন্ট/কমিশনের মাধ্যমে কোম্পানির কোনো লাভ হয় না অথচ রাইডার-খরচ হয়ে যায় (বাবুর সিদ্ধান্ত)।
    দূরত্ব কাস্টমারের আগে-সেভ-করা (লোকেশনসহ) ঠিকানা থেকে হিসাব হয়, কারণ ফোনে লাইভ GPS নেওয়া সম্ভব না।"""
    s = svc()
    sid = session['sid']
    sup = s.market.suppliers.get(sid)
    if sup is None or not sup.physical:
        return redirect(url_for('supplier_dashboard'))

    mid = (request.values.get('mid') or '').strip()
    member = None
    addresses = []
    products = []
    err = request.args.get('err')
    if mid:
        eng = s._eng()
        if mid not in eng.m:
            err = f'"{mid}" আইডিতে কোনো সদস্য পাওয়া যায়নি।'
        elif eng.registration_status(mid) != 'active':
            err = 'এই আইডি এখনো অ্যাক্টিভ মেম্বার না — শুধু অ্যাক্টিভ মেম্বারের ফোন-অর্ডার নেওয়া যাবে।'
        elif sup.lat is None or sup.lng is None:
            err = 'তোমার দোকানের লোকেশন এখনো সেট করা নেই, তাই দূরত্ব হিসাব করা যাচ্ছে না।'
        else:
            name = (eng.m[mid].reg or {}).get('name') or mid
            member = dict(mid=mid, name=name)
            for a in s.addresses_for(mid):
                if a.get('lat') is not None and a.get('lng') is not None:
                    km = _haversine_km(sup.lat, sup.lng, a['lat'], a['lng'])
                    addresses.append(dict(a, km=km, km_text=_format_distance_km(km)))
            for p in s.market.products.values():
                if p.supplier != sid or not p.active or not p.approved:
                    continue
                products.append(dict(id=p.id, name=p.name, price=p.price))
            products.sort(key=lambda r: r['name'])

    if request.method == 'POST':
        try:
            if not member:
                raise ValueError('আগে কাস্টমারের আইডি দিয়ে খুঁজে বের করো।')
            aid = request.form.get('aid')
            chosen = next((a for a in addresses if a['id'] == aid), None)
            if chosen is None:
                raise ValueError('ডেলিভারির ঠিকানা বাছাই করো।')
            items_in = []
            for p in products:
                qty_raw = request.form.get(f'qty_{p["id"]}', '').strip()
                if qty_raw and int(qty_raw) > 0:
                    items_in.append((p['id'], int(qty_raw)))
            if not items_in:
                raise ValueError('অন্তত একটা প্রোডাক্টের পরিমাণ দিতে হবে।')
            s.create_delivery_order(now(), new_id('DO'), sid, items_in, buyer_thana=chosen['thana'],
                                     buyer_address=chosen['full'], km=chosen['km'], buyer=mid)
            return redirect(url_for('supplier_deliveries_page'))
        except Exception as e:
            return redirect(url_for('supplier_phone_order_page', mid=mid, err=str(e)))

    return render_template('supplier_phone_order.html', sup=sup, mid=mid, member=member,
                            addresses=addresses, products=products, err=err, show_nav=False)


@app.route('/supplier/deliveries/<oid>/ready', methods=['POST'])
def supplier_mark_delivery_ready(oid):
    s = svc()
    try:
        s.mark_ready_for_pickup(now(), oid)
        flash('অর্ডার প্রস্তুত হিসেবে চিহ্নিত হয়েছে — কাস্টমারকে ওটিপি পাঠানো হয়েছে, রাইডার এসে নিয়ে যাবে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('supplier_deliveries_page'))


@app.route('/admin/physical-shops/new', methods=['POST'])
def admin_register_physical_shop():
    """নতুন ফিজিক্যাল/ইন-পার্সন দোকান যোগ করা — ফোন নম্বর এখানেই এনআইডি/লাইসেন্সের সাথে লক হয়ে যায়,
    পরে বদলানোর কোনো পথ রাখা হয়নি।"""
    s = svc()
    name = request.form.get('name', '').strip()
    kind = request.form.get('kind', 'individual')
    nid = request.form.get('nid', '').strip() or None
    trade_licence = request.form.get('trade_licence', '').strip() or None
    tin = request.form.get('tin', '').strip() or None
    vat_reg = request.form.get('vat_reg', '').strip() or None
    account = request.form.get('account', '').strip() or None
    phone = request.form.get('phone', '').strip() or None
    area = request.form.get('area', '').strip() or None
    map_link = request.form.get('map_link', '').strip() or None
    commission_mode = request.form.get('commission_mode', '').strip() or None
    division = request.form.get('division', '').strip() or None
    district = request.form.get('district', '').strip() or None
    upazila = request.form.get('upazila', '').strip() or None
    thana = request.form.get('thana', '').strip() or None
    try:
        sid = new_id('PS')
        s.register_supplier(now(), sid, name, kind=kind, nid=nid, trade_licence=trade_licence,
                             tin=tin, vat_reg=vat_reg, account=account, phone=phone, physical=True,
                             commission_mode=commission_mode, area=area, map_link=map_link,
                             division=division, district=district, upazila=upazila, thana=thana)
        s.give_supplier_consent(now(), sid)
        s.approve_supplier(now(), sid, by=current_staff_actor(), reason='ফিজিক্যাল দোকান — কাগজ/পরিচয় সরাসরি যাচাই করে যোগ করা হয়েছে')
        flash(f'দোকান যোগ হয়েছে (আইডি: {sid})। '
              + ('এখন কমিশন % বসাতে নিচে থেকে কোড পাঠাও।' if commission_mode == 'fixed' else 'দোকান নিজের প্রোডাক্ট যোগ করলে আসল ক্যাটাগরির % হিসেবে কমিশন কাটবে।'),
              'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_suppliers'))


SETTLEMENT_STATUS_BN = {'due': 'বাকি আছে', 'proof_submitted': 'প্রমাণ জমা — মিলানোর অপেক্ষায়',
                         'matched': 'মিলে গেছে', 'mismatch_amount': 'পরিমাণে গরমিল',
                         'mismatch_notfound': 'আইডি মিলছে না / টাকা আসেনি', 'duplicate': 'ডুপ্লিকেট দাবি'}
SETTLEMENT_TAG_BN = {'matched': 'মিলে গেছে', 'mismatch_amount': 'পরিমাণে গরমিল',
                      'mismatch_notfound': 'আইডি মিলছে না / টাকা আসেনি', 'duplicate': 'ডুপ্লিকেট দাবি',
                      'unclaimed': 'দাবিহীন পেমেন্ট'}


def _parse_statement_text(text):
    """'trxid,amount' — এক লাইনে একটা লেনদেন (হেডার থাকলে বাদ যাবে, খালি লাইন উপেক্ষা)।"""
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.replace('\t', ',').split(',')]
        if len(parts) < 2:
            continue
        trxid, amount = parts[0], parts[1]
        if trxid.lower() in ('trxid', 'transaction', 'id') or amount.lower() in ('amount', 'টাকা'):
            continue
        try:
            D(amount)
        except Exception:
            continue
        rows.append({'trxid': trxid, 'amount': amount})
    return rows


def _support_sender_name(s, sender_type, sender_id):
    if sender_type == 'member':
        mem = s._eng().m.get(sender_id)
        return mem.reg['name'] if mem and mem.reg else sender_id
    sup = s.market.suppliers.get(sender_id)
    return sup.name if sup else sender_id


@app.route('/admin/support')
def admin_support():
    """সদস্য/দোকানদারের সাথে চ্যাট থ্রেডের তালিকা — যেগুলোতে শেষ বার্তা তাদের পাঠানো (উত্তরের অপেক্ষায়)
    সেগুলো আলাদা করে দেখানো হয়।"""
    s = svc()
    rows = []
    for th in s.support_all_threads():
        last = th.messages[-1]
        rows.append(dict(sender_type=th.sender_type, sender_id=th.sender_id,
                          sender_name=_support_sender_name(s, th.sender_type, th.sender_id),
                          last_text=last.text, last_at=last.at, pending=(last.sender == 'user'),
                          count=len(th.messages)))
    return render_template('admin_support.html', rows=rows, active='suppliers')


@app.route('/admin/support/<sender_type>/<sender_id>', methods=['GET', 'POST'])
def admin_support_thread(sender_type, sender_id):
    """একজন সদস্য/দোকানদারের সাথে পুরো চ্যাট থ্রেড — অ্যাডমিন এখান থেকেই উত্তর লেখে।"""
    s = svc()
    if request.method == 'POST':
        text = request.form.get('text', '').strip()
        try:
            s.support_send_admin_reply(now(), sender_type, sender_id, text)
        except Exception as e:
            flash(str(e), 'error')
        return redirect(url_for('admin_support_thread', sender_type=sender_type, sender_id=sender_id))
    th = s.support_thread(sender_type, sender_id)
    if th is None:
        return redirect(url_for('admin_support'))
    return render_template('admin_support_thread.html', thread=th, active='suppliers',
                            sender_name=_support_sender_name(s, sender_type, sender_id))


@app.route('/admin/product-chats')
def admin_product_chats():
    """কাস্টমার-সাপ্লায়ার সরাসরি চ্যাটের তালিকা — অ্যাডমিন শুধু নজরদারির জন্য পড়ে, নিজে লেখে না।"""
    s = svc()
    rows = []
    for t in s.all_product_chats():
        last = t['messages'][-1]
        sup = s.market.suppliers.get(t['sid'])
        rows.append(dict(mid=t['mid'], sid=t['sid'], supplier_name=sup.name if sup else t['sid'],
                          last_text=last['text'], last_at=t['last_at'], count=len(t['messages'])))
    return render_template('admin_product_chats.html', rows=rows, active='suppliers')


@app.route('/admin/product-chats/<mid>/<sid>')
def admin_product_chat_thread(mid, sid):
    """একটা নির্দিষ্ট কাস্টমার-সাপ্লায়ার কথোপকথন পড়ো (শুধু পড়ার জন্য, অ্যাডমিন রিপ্লাই দেয় না)।"""
    s = svc()
    messages = s.chat_thread(mid, sid)
    if not messages:
        return redirect(url_for('admin_product_chats'))
    sup = s.market.suppliers.get(sid)
    return render_template('admin_product_chat_thread.html', messages=messages, mid=mid, sid=sid,
                            supplier_name=sup.name if sup else sid, active='suppliers')


@app.route('/admin/notify', methods=['GET', 'POST'])
def admin_notify_page():
    """অ্যাডমিন থেকে কাস্টমার/দোকানদারের নোটিফিকেশন বারে সরাসরি ঘোষণা/বার্তা পাঠানো — টার্গেট অনুযায়ী
    শুধু সেই কাস্টমার/দোকানদারই দেখবে, অন্য কেউ না।"""
    s = svc()
    if request.method == 'POST':
        audience = request.form.get('audience', '').strip()
        target = request.form.get('target', '').strip() or None
        text = request.form.get('text', '').strip()
        try:
            if audience in ('member', 'supplier') and not target:
                raise ValueError('আইডি লিখতে হবে।')
            s.admin_notify(now(), audience, text, target=target)
            flash('পাঠানো হয়েছে।', 'success')
        except Exception as e:
            flash(str(e), 'error')
        return redirect(url_for('admin_notify_page'))
    return render_template('admin_notify.html', active='suppliers')


@app.route('/admin/settlement')
def admin_settlement():
    """সব ফিজিক্যাল দোকানের দৈনিক কমিশন-বকেয়া তালিকা, আর আসল বিকাশ/নগদ/ব্যাংক স্টেটমেন্ট আপলোড করে মিলিয়ে দেখার ফর্ম।"""
    s = svc()
    rows = []
    for d in s.settlement_all_due_list():
        sup = s.market.suppliers.get(d.shop)
        rows.append(dict(shop=d.shop, shop_name=sup.name if sup else d.shop, day=d.day, amount=d.amount,
                          status=d.status, status_bn=SETTLEMENT_STATUS_BN.get(d.status, d.status),
                          proof_method=d.proof_method, proof_trxid=d.proof_trxid, proof_photo=d.proof_photo))
    rows.sort(key=lambda r: (r['status'] != 'due', r['day']), reverse=False)
    last_results = []
    for r in s.settlement.last_results:
        last_results.append(dict(shop=r.get('shop'), day=r.get('day'), tag=r.get('tag'),
                                  tag_bn=SETTLEMENT_TAG_BN.get(r.get('tag'), r.get('tag')),
                                  trxid=r.get('trxid'), amount=r.get('amount')))
    return render_template('admin_settlement.html', rows=rows, last_results=last_results, active='suppliers',
                            err=request.args.get('err'), msg=request.args.get('msg'))


@app.route('/admin/settlement/upload', methods=['POST'])
def admin_settlement_upload():
    s = svc()
    text = request.form.get('statement_text', '')
    file = request.files.get('statement_file')
    try:
        rows = _parse_statement_text(text)
        if file and file.filename:
            rows += _parse_statement_text(file.read().decode('utf-8', errors='ignore'))
        if not rows:
            raise ValueError('কোনো লেনদেন পড়া যায়নি — অন্তত একটা লাইন (ট্রানজেকশন নম্বর, টাকা) দাও।')
        results = s.settlement_match_statement(now(), rows)
        counts = {}
        for r in results:
            counts[r['tag']] = counts.get(r['tag'], 0) + 1
        summary = ', '.join(f'{SETTLEMENT_TAG_BN.get(k, k)}: {v}' for k, v in counts.items())
        flash(f'স্টেটমেন্ট মিলানো হয়েছে — {summary}', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_settlement'))


@app.route('/admin/rider-settlement')
def admin_rider_settlement():
    """সব রাইডারের দৈনিক নগদ-বকেয়া তালিকা (ডেলিভারিতে কালেক্ট করা টাকার মধ্যে কোম্পানির ভাগ) — দোকানের
    /admin/settlement পাতার হুবহু একই নিয়ম, শুধু আলাদা Settlement instance (rider_settlement)।"""
    s = svc()
    rows = []
    for d in s.rider_settlement_all_due_list():
        r = s.riders().get(d.shop)
        rows.append(dict(rider=d.shop, rider_name=r.name if r else d.shop, day=d.day, amount=d.amount,
                          status=d.status, status_bn=RIDER_SETTLEMENT_STATUS_BN.get(d.status, d.status),
                          proof_method=d.proof_method, proof_trxid=d.proof_trxid, proof_photo=d.proof_photo))
    rows.sort(key=lambda r: (r['status'] != 'due', r['day']), reverse=False)
    last_results = []
    for r in s.rider_settlement.last_results:
        last_results.append(dict(rider=r.get('shop'), day=r.get('day'), tag=r.get('tag'),
                                  tag_bn=SETTLEMENT_TAG_BN.get(r.get('tag'), r.get('tag')),
                                  trxid=r.get('trxid'), amount=r.get('amount')))
    return render_template('admin_rider_settlement.html', rows=rows, last_results=last_results, active='suppliers',
                            err=request.args.get('err'), msg=request.args.get('msg'))


@app.route('/admin/rider-settlement/upload', methods=['POST'])
def admin_rider_settlement_upload():
    s = svc()
    text = request.form.get('statement_text', '')
    file = request.files.get('statement_file')
    try:
        rows = _parse_statement_text(text)
        if file and file.filename:
            rows += _parse_statement_text(file.read().decode('utf-8', errors='ignore'))
        if not rows:
            raise ValueError('কোনো লেনদেন পড়া যায়নি — অন্তত একটা লাইন (ট্রানজেকশন নম্বর, টাকা) দাও।')
        results = s.rider_settlement_match_statement(now(), rows)
        counts = {}
        for r in results:
            counts[r['tag']] = counts.get(r['tag'], 0) + 1
        summary = ', '.join(f'{SETTLEMENT_TAG_BN.get(k, k)}: {v}' for k, v in counts.items())
        flash(f'স্টেটমেন্ট মিলানো হয়েছে — {summary}', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_rider_settlement'))


@app.route('/admin/margin-proposals')
def admin_margin_proposals():
    """দোকানদারদের জমা দেওয়া মার্জিন-প্রস্তাব, ব্র্যান্ড অনুযায়ী গ্রুপ করে দেখানো — যাতে একই ব্র্যান্ডে
    ভিন্ন ভিন্ন দোকানের বলা মার্জিন মিলিয়ে দেখা যায় (কেউ মিথ্যা বললে সহজে ধরা পড়ে)।"""
    s = svc()
    groups = {}
    for mp in s.market.margin_proposals.values():
        sup = s.market.suppliers.get(mp.sid)
        p = s.market.products.get(mp.product)
        groups.setdefault(mp.brand, []).append(dict(
            id=mp.id, sid=mp.sid, shop_name=sup.name if sup else mp.sid,
            product_name=p.name if p else mp.product, margin_pct=mp.margin_pct,
            cost_price=mp.cost_price, sale_price=mp.sale_price, note=mp.note, submitted_at=mp.submitted_at))
    brand_rows = []
    for brand, rows in groups.items():
        rows.sort(key=lambda r: r['submitted_at'], reverse=True)
        brand_rows.append(dict(brand=brand, rows=rows))
    brand_rows.sort(key=lambda g: g['brand'])
    return render_template('admin_margin_proposals.html', brand_rows=brand_rows, active='suppliers')


@app.route('/admin/suppliers/<sid>/commission/propose', methods=['POST'])
def admin_commission_propose(sid):
    """১১ ডিসেম্বর: মডারেটরের জন্য — শুধু প্রস্তাব জমা দেয়, সরাসরি কমিশন % বসায় না। অ্যাডমিন নিজে
    নিচের request-otp/set রুট দিয়ে (যেগুলো মডারেটরের জন্য বন্ধ) চূড়ান্ত করবে।"""
    s = svc()
    pct_raw = request.form.get('pct', '').strip()
    reason = request.form.get('reason', '').strip()
    try:
        s.propose_commission_pct(now(), sid, D(pct_raw), by=current_staff_actor(), reason=reason)
        flash('প্রস্তাব জমা হয়েছে — অ্যাডমিন দেখে চূড়ান্ত করবে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_suppliers'))


@app.route('/admin/suppliers/<sid>/commission/request-otp', methods=['POST'])
def admin_commission_request_otp(sid):
    s = svc()
    try:
        code = s.request_supplier_otp(now(), sid, 'commission_pct')
        sup = s.market.suppliers[sid]
        if sup.email:
            flash('দোকানির ইমেইলে কোড পাঠানো হয়েছে — কোডটা তার থেকে জেনে এখানে % সহ বসাও।', 'success')
        else:
            # টেস্ট মোড (আসল SMS গেটওয়ে নেই) — admin_login-এর মতোই কোডটা ফ্ল্যাশেও দেখানো হলো, যাতে ডেমোতে
            # সত্যিকার ফোন ছাড়াই যাচাই করা যায়; আসল SMS চালু হলে এই লাইনটা সরিয়ে দিতে হবে।
            flash(f'দোকানির ফোনে কোড পাঠানো হয়েছে (টেস্ট মোড — কোড: {code}) — কোডটা শুনে এখানে % সহ বসাও।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_suppliers'))


@app.route('/admin/suppliers/<sid>/commission/set', methods=['POST'])
def admin_commission_set(sid):
    s = svc()
    code = request.form.get('code', '').strip()
    pct_raw = request.form.get('pct', '').strip()
    try:
        s.verify_supplier_otp(now(), sid, 'commission_pct', code)
        s.set_supplier_commission_pct(now(), sid, D(pct_raw), by=current_staff_actor(),
                                       reason='দোকানির সাথে কথা বলে, ওটিপি যাচাই করে কমিশন % ঠিক করা হয়েছে')
        flash('কমিশন % বসানো হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_suppliers'))


@app.route('/admin/products/<pid>/approve', methods=['POST'])
def admin_product_approve(pid):
    s = svc()
    reason = request.form.get('reason', '').strip()
    price_raw = request.form.get('price', '').strip()
    try:
        if price_raw:
            s.set_product_price(now(), pid, D(price_raw), by=current_staff_actor(), reason=reason or 'অনুমোদনের সময় দাম ঠিক করা হয়েছে')
        s.approve_product(now(), pid, by=current_staff_actor(), reason=reason)
        flash('প্রোডাক্ট অনুমোদন করা হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_suppliers'))


@app.route('/admin/reviews')
def admin_reviews():
    """সব (পাবলিক ও পেন্ডিং) রিভিউ এক পাতায় — অ্যাডমিন দরকার হলে যেকোনোটা মুছে ফেলতে পারে।"""
    s = svc()
    rows = []
    for r in s.all_reviews():
        p = s.market.products.get(r['pid'])
        rows.append(dict(id=r['id'], mid=r['mid'], stars=r['stars'], comment=r['comment'], photos=r.get('photos'),
                          reply=r.get('reply'), approved=r.get('approved', True), product_name=p.name if p else r['pid']))
    return render_template('admin_reviews.html', rows=rows, active='suppliers')


@app.route('/admin/reviews/<rid>/approve', methods=['POST'])
def admin_review_approve(rid):
    """review_approval_required সুইচ চালু থাকলে, অ্যাডমিন পেন্ডিং রিভিউ অনুমোদন করে পাবলিক করে।"""
    s = svc()
    try:
        s.approve_review(now(), rid)
        flash('রিভিউ অনুমোদন করা হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(request.referrer or url_for('admin_suppliers'))


@app.route('/admin/reviews/<rid>/delete', methods=['POST'])
def admin_review_delete(rid):
    """গালিগালাজ/মিথ্যা/ক্ষতিকর রিভিউ অ্যাডমিন যেকোনো সময় মুছতে পারে (পাবলিক হয়ে যাওয়ার পরও, অ্যাপ্রুভাল-সুইচ বন্ধ থাকলেও)।"""
    s = svc()
    try:
        s.delete_review(now(), rid)
        flash('রিভিউ মুছে ফেলা হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(request.referrer or url_for('admin_suppliers'))


@app.route('/admin/reviews/bulk-delete', methods=['POST'])
def admin_reviews_bulk_delete():
    """চেকবক্স দিয়ে বাছাই করা একাধিক রিভিউ একসাথে মুছে ফেলা (বা "সব বাছাই করো" দিয়ে সবগুলো)।"""
    s = svc()
    rids = request.form.getlist('rid')
    count = 0
    for rid in rids:
        try:
            s.delete_review(now(), rid)
            count += 1
        except Exception:
            pass
    flash(f'{count}টা রিভিউ মুছে ফেলা হয়েছে।' if count else 'কোনো রিভিউ বাছাই করা হয়নি।', 'success' if count else 'error')
    return redirect(url_for('admin_reviews'))


@app.route('/admin/products')
def admin_products():
    s = svc()
    m = s.market
    rows = []
    for p in m.products.values():
        sup = m.suppliers.get(p.supplier)
        rows.append(dict(id=p.id, name=p.name, price=p.price, category=p.category,
                          supplier_name=sup.name if sup else p.supplier,
                          approved=p.approved, active=p.active, image=p.image, tiers=p.tiers))
    rows.sort(key=lambda r: (not r['approved'], r['category'], r['name']))
    price_requests = []
    for r in s.price_requests_pending():
        p = m.products.get(r['pid'])
        sup = m.suppliers.get(p.supplier) if p else None
        price_requests.append(dict(id=r['id'], pid=r['pid'], product_name=p.name if p else r['pid'],
                                    supplier_name=sup.name if sup else (p.supplier if p else ''),
                                    old_price=p.price if p else None, new_price=r['new_price'],
                                    reason=r['reason']))
    return render_template('admin_products.html', rows=rows, price_requests=price_requests, active='products')


@app.route('/admin/price-requests/<rid>/decide', methods=['POST'])
def admin_price_request_decide(rid):
    s = svc()
    approve = request.form.get('decision') == 'approve'
    reason = request.form.get('reason', '').strip()
    try:
        s.decide_price_change(now(), rid, approve=approve, by=current_staff_actor(), reason=reason)
        flash('দাম বদলের অনুরোধ অনুমোদন করা হয়েছে।' if approve else 'দাম বদলের অনুরোধ বাতিল করা হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_products'))


@app.route('/admin/products/<pid>/price', methods=['POST'])
def admin_product_price_update(pid):
    s = svc()
    price_raw = request.form.get('price', '').strip()
    reason = request.form.get('reason', '').strip()
    try:
        s.set_product_price(now(), pid, D(price_raw), by=current_staff_actor(), reason=reason)
        flash('দাম বদলানো হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_products'))


@app.route('/admin/suppliers/<sid>/challan', methods=['POST'])
def admin_supplier_challan(sid):
    s = svc()
    note = request.form.get('note', '').strip()
    try:
        s.submit_vat_challan(now(), sid, note=note)
        flash('এই সপ্তাহের VAT চালান জমা হিসেবে চিহ্নিত করা হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_suppliers'))


@app.route('/admin/ads/create', methods=['POST'])
def admin_ad_create():
    s = svc()
    pid = request.form.get('pid', '').strip()
    package_raw = request.form.get('package', '').strip()
    fee_raw = request.form.get('fee', '').strip()
    note = request.form.get('note', '').strip()
    try:
        package = int(package_raw)
        fee = D(fee_raw)
        aid = new_id('AD')
        photo_files = [f for f in request.files.getlist('photos') if f and f.filename][:package]
        images = [_save_ad_photo(f, aid, i + 1) for i, f in enumerate(photo_files)]
        video_file = request.files.get('video')
        video = _save_ad_video(video_file, aid) if video_file and video_file.filename else None
        s.create_ad(now(), aid, pid, package, fee, note=note, images=images, video=video)
        flash('বিজ্ঞাপন তৈরি হয়েছে — পেমেন্ট যাচাই হলেই সক্রিয় হবে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_suppliers'))


@app.route('/admin/ads/<aid>/verify', methods=['POST'])
def admin_ad_verify(aid):
    s = svc()
    try:
        s.verify_ad_payment(now(), aid)
        flash('পেমেন্ট যাচাই হয়েছে — বিজ্ঞাপন সক্রিয় হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_suppliers'))


@app.route('/admin/ad-packages/<int:size>', methods=['POST'])
def admin_ad_package_update(size):
    s = svc()
    fee_raw = request.form.get('fee', '').strip()
    days_raw = request.form.get('days', '').strip()
    try:
        s.set_ad_package(now(), size, D(fee_raw), int(days_raw), by=current_staff_actor())
        flash('বিজ্ঞাপন প্যাকেজ বদলানো হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_settings'))


@app.route('/admin/partner-dues')
def admin_partner_dues():
    s = svc()
    m = s.market
    owed = s.instore_owed_list()
    owed_limit = s.settings.val['instore_owed_limit']
    rows = [dict(id=o['shop'], name=(m.suppliers[o['shop']].name if o['shop'] in m.suppliers else o['shop']),
                 owed=o['owed']) for o in owed]
    locked = [r for r in rows if r['owed'] > owed_limit]
    total_owed = sum((r['owed'] for r in rows), D(0))

    # ---------- সেটলমেন্ট মোড ও টপ-আপ (২৯ নভেম্বর) ----------
    topup_enabled = bool(s.settings.val['shop_topup_enabled'])
    gateway_enabled = bool(s.settings.val['gateway_payment_enabled'])
    fee_label = s.fee_label()
    MODE_BN = {'daily_due': 'দৈনিক বকেয়া', 'topup': f'{fee_label} (প্রিপেইড)', 'gateway': 'গেটওয়ে (এখনো সংযুক্ত না)'}
    partners = []
    for sup in sorted((x for x in m.suppliers.values() if x.physical and x.approved), key=lambda x: x.name):
        partners.append(dict(id=sup.id, name=sup.name, mode=sup.settlement_mode,
                              mode_bn=MODE_BN.get(sup.settlement_mode, sup.settlement_mode),
                              balance=sup.topup_balance))
    return render_template('admin_partner_dues.html', owed_list=rows, locked=locked, total_owed=total_owed,
                            owed_limit=owed_limit, partners=partners, topup_enabled=topup_enabled,
                            gateway_enabled=gateway_enabled, fee_label=fee_label, active='suppliers')


@app.route('/admin/partner-dues/<shop>/mode', methods=['POST'])
def admin_partner_set_mode(shop):
    s = svc()
    mode = request.form.get('mode', '').strip()
    try:
        s.set_settlement_mode(now(), shop, mode)
        flash('সেটলমেন্ট মোড বদলানো হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_partner_dues'))


@app.route('/admin/partner-dues/<shop>/topup', methods=['POST'])
def admin_partner_topup(shop):
    s = svc()
    amount_raw = request.form.get('amount', '').strip()
    note = request.form.get('note', '').strip()
    try:
        new_balance = s.topup_add(now(), shop, D(amount_raw), note=note or 'অ্যাডমিন যাচাই করে যোগ করেছেন')
        flash(f'৳{amount_raw} যোগ হয়েছে — নতুন ব্যালেন্স ৳{new_balance}।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_partner_dues'))


@app.route('/admin/partner-dues/<shop>/ledger')
def admin_partner_ledger(shop):
    """এই পার্টনারের টপ-আপ লেনদেনের পুরো বিস্তারিত ইতিহাস — ক্যাটাগরি, কমিশন %, ভ্যাটসহ (এখন দোকানদারের
    নিজের পাতাতেও একই বিস্তারিত দেখানো হয়, ২ ডিসেম্বর থেকে — এটা শুধু অ্যাডমিনের নিজস্ব সম্পূর্ণ ভিউ)।"""
    s = svc()
    sup = s.market.suppliers.get(shop)
    if sup is None:
        return redirect(url_for('admin_partner_dues'))
    KIND_BN = {'recharge': 'রিচার্জ', 'sale': 'বিক্রি-কর্তন', 'refund': 'ফেরত'}
    entries = [dict(e, kind_bn=KIND_BN.get(e['kind'], e['kind'])) for e in reversed(s.topup_ledger(shop))]
    return render_template('admin_partner_ledger.html', sup=sup, entries=entries, fee_label=s.fee_label(),
                            active='suppliers')


@app.route('/admin/partner-dues/<shop>/pay', methods=['POST'])
def admin_partner_mark_paid(shop):
    s = svc()
    amount_raw = request.form.get('amount', '').strip()
    try:
        s.instore_mark_paid(now(), shop, D(amount_raw), note='অ্যাডমিন নিশ্চিত করেছেন')
        flash('পরিশোধ হিসেবে চিহ্নিত করা হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_partner_dues'))


# ---------- অ্যাডমিন: ডেলিভারি/কুরিয়ার ট্র্যাকিং ----------
DISPATCH_STATUS_BN = {'pending': 'অর্ডার হয়েছে', 'ready': 'রেডি টু শিপ', 'picked_up': 'কুরিয়ার নিয়ে গেছে'}
WARNING_HOURS = 24   # এর বেশি সময় আটকে থাকলে হলুদ/কমলা — নজরে রাখো
OVERDUE_HOURS = 48   # এর বেশি সময় আটকে থাকলে লাল — জরুরি, এখনই ফোন করো


@app.route('/admin/dispatch')
def admin_dispatch():
    s = svc()
    m = s.market
    rows = []
    cur = now()
    for q in s.all_active_dispatch():
        manifest = s.courier_manifest(q['oid'])
        sup = m.suppliers.get(q['supplier'])
        hours_waiting = (cur - q['at']).total_seconds() / 3600
        alert = 'red' if hours_waiting > OVERDUE_HOURS else ('yellow' if hours_waiting > WARNING_HOURS else None)
        rows.append(dict(oid=q['oid'], status=q['status'], status_bn=DISPATCH_STATUS_BN.get(q['status'], q['status']),
                          supplier_name=sup.name if sup else q['supplier'], at=q['at'],
                          phone=manifest.get('phone'), full_address=manifest.get('full_address'),
                          thana=manifest.get('thana'), district=manifest.get('district'),
                          alert=alert))
    return render_template('admin_dispatch.html', rows=rows, warning_hours=WARNING_HOURS,
                            overdue_hours=OVERDUE_HOURS, active='dispatch')


@app.route('/admin/dispatch/<oid>/delivered', methods=['POST'])
def admin_dispatch_delivered(oid):
    s = svc()
    try:
        s.mark_dispatched(now(), oid)
        flash('ডেলিভারি সম্পন্ন হিসেবে চিহ্নিত করা হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_dispatch'))


# ---------- হোটেল/কোর্স বুকিং নিশ্চিতকরণ + প্রোডাক্টের বাতিল-নিয়ম ----------
@app.route('/admin/bookings')
def admin_bookings():
    s = svc()
    m = s.market
    cur = now()

    awaiting = []
    for b in s.bookings_awaiting_confirm(cur):
        p = m.products.get(b['product'])
        sup = m.suppliers.get(b['supplier'])
        awaiting.append(dict(oid=b['oid'], product_name=p.name if p else b['product'],
                              category=b['category'], supplier_name=sup.name if sup else b['supplier'],
                              buyer=b['buyer'], start_at=b['start_at'], end_at=b['end_at'], price=b['price']))

    timed_products = []
    for p in m.products.values():
        if s.settings.kinds.get(p.category) != 'timed' or not p.approved:
            continue
        sup = m.suppliers.get(p.supplier)
        default_steps = s.settings.cancel.get(p.category, [])
        timed_products.append(dict(id=p.id, name=p.name, category=p.category,
                                    supplier_name=sup.name if sup else p.supplier,
                                    default_steps=default_steps, override_steps=p.cancel_override))

    return render_template('admin_bookings.html', awaiting=awaiting, timed_products=timed_products,
                            active='bookings')


@app.route('/admin/bookings/<oid>/confirm', methods=['POST'])
def admin_booking_confirm(oid):
    s = svc()
    try:
        s.confirm_booking(now(), oid)
        flash('বুকিং নিশ্চিত করা হয়েছে, কমিশন/পয়েন্ট যোগ হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_bookings'))


@app.route('/admin/products/<pid>/cancel-policy', methods=['POST'])
def admin_product_cancel_policy(pid):
    s = svc()
    try:
        steps = []
        for i in range(1, 4):
            h = request.form.get(f'hours{i}', '').strip()
            pct = request.form.get(f'pct{i}', '').strip()
            if h and pct:
                steps.append((int(h), D(pct)))
        reason = request.form.get('reason', '').strip()
        s.set_product_cancel(now(), pid, steps, by=current_staff_actor(), reason=reason)
        if steps:
            flash('প্রোডাক্টের নিজস্ব বাতিল-নিয়ম বসানো হয়েছে।', 'success')
        else:
            flash('প্রোডাক্টের নিজস্ব নিয়ম মুছে ক্যাটাগরির ডিফল্টে ফিরিয়ে দেওয়া হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_bookings'))


COURIER_SERVICE_CATEGORY = 'কুরিয়ার সেবা'  # কাস্টমারকে সরাসরি পার্সেল-সেবা বিক্রির মার্কেটপ্লেস ক্যাটাগরি


# ---------- কুরিয়ার পার্টনার আবেদন (পাবলিক, লগইন লাগে না) ----------
@app.route('/courier-partner/apply', methods=['GET', 'POST'])
def courier_apply():
    if request.method == 'POST':
        s = svc()
        name = request.form.get('name', '').strip()
        trade_licence = request.form.get('trade_licence', '').strip()
        areas = request.form.get('areas', '').strip()
        rate_note = request.form.get('rate_note', '').strip()
        contact = request.form.get('contact', '').strip()
        account = request.form.get('account', '').strip()
        agreed = request.form.get('agreed') == 'on'
        sell_service = request.form.get('sell_service') == 'on'
        tin = request.form.get('tin', '').strip()
        vat_reg = request.form.get('vat_reg', '').strip()
        try:
            if not agreed:
                raise ValueError('শর্তাবলীতে সম্মতি টিক দিতে হবে।')
            if sell_service and not (tin and vat_reg):
                raise ValueError('কাস্টমারকে সরাসরি সেবা বিক্রি করতে চাইলে টিআইএন ও ভ্যাট নিবন্ধন নম্বর লাগবে।')
            cid = new_id('CR')
            s.register_courier(now(), cid, name, trade_licence=trade_licence, areas=areas,
                                rate_note=rate_note, contact=contact, account=account)
            s.give_courier_consent(now(), cid)
            if sell_service:
                s.register_supplier(now(), cid, name, kind='business', trade_licence=trade_licence,
                                     tin=tin, vat_reg=vat_reg, account=account)
                s.give_supplier_consent(now(), cid)
            return render_template('courier_apply.html', done=True, cid=cid, sell_service=sell_service)
        except Exception as e:
            return render_template('courier_apply.html', error=str(e), form=request.form)
    return render_template('courier_apply.html')


@app.route('/admin/couriers/<cid>/approve', methods=['POST'])
def admin_courier_approve(cid):
    s = svc()
    reason = request.form.get('reason', '').strip()
    try:
        s.approve_courier(now(), cid, by=current_staff_actor(), reason=reason)
        flash('কুরিয়ার পার্টনার অনুমোদন করা হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_suppliers'))


@app.route('/admin/couriers/<cid>/primary', methods=['POST'])
def admin_courier_set_primary(cid):
    s = svc()
    try:
        s.set_primary_courier(now(), cid)
        flash('প্রধান কুরিয়ার হিসেবে বসানো হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_suppliers'))


@app.route('/admin/suppliers/<sid>/type', methods=['POST'])
def admin_supplier_set_type(sid):
    s = svc()
    supplier_type = request.form.get('supplier_type', '').strip()
    try:
        s.set_supplier_type(now(), sid, supplier_type, by=current_staff_actor(), reason='কাগজ/ব্যবসার আকার দেখে যাচাই করা হয়েছে')
        flash('সরবরাহকারীর ধরন বদলানো হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_suppliers'))


@app.route('/admin/suppliers/<sid>/referrer', methods=['POST'])
def admin_supplier_set_referrer(sid):
    """টিম মেম্বার (mid) এলাকায় গিয়ে এই সাপ্লায়ারকে রেজিস্টার করিয়েছে — আজ থেকে
    "সাপ্লায়ার রেফারেল কমিশন" হিসাব শুরু হবে।"""
    s = svc()
    mid = request.form.get('mid', '').strip()
    try:
        if mid not in s._eng().m:
            raise ValueError('এই আইডির কোনো সদস্য নেই')
        s.set_supplier_referrer(now(), sid, mid)
        flash(f'{mid}-কে এই সাপ্লায়ারের রেফারেল কমিশনের জন্য বসানো হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_suppliers'))


@app.route('/supplier/apply', methods=['GET', 'POST'])
def supplier_apply():
    """নতুন সরবরাহকারী/দোকান নিজে আবেদন করে — লগইন ছাড়াই পাওয়া যায়, অ্যাডমিন যাচাই করে পরে অনুমোদন দেয়
    (admin_suppliers পাতায় 'নতুন আবেদন' তালিকায় দেখা যাবে)। কোনো টিম-মেম্বার তার নিজের রেফার-লিংক
    (এই পাতার ঠিকানার শেষে ?ref=<mid>) শেয়ার করলে, সেই মেম্বারের আইডি এখানে অটোমেটিক বসে যায় —
    দোকানদারকে কিছু টাইপ করতে হয় না।"""
    s = svc()
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        kind = request.form.get('kind', 'individual')
        nid = request.form.get('nid', '').strip() or None
        trade_licence = request.form.get('trade_licence', '').strip() or None
        tin = request.form.get('tin', '').strip() or None
        vat_reg = request.form.get('vat_reg', '').strip() or None
        account = request.form.get('account', '').strip() or None
        phone = request.form.get('phone', '').strip() or None
        division = request.form.get('division', '').strip() or None
        district = request.form.get('district', '').strip() or None
        upazila = request.form.get('upazila', '').strip() or None
        thana = request.form.get('thana', '').strip() or None
        area = request.form.get('area', '').strip() or None
        physical = request.form.get('physical') == 'on'
        commission_mode = request.form.get('commission_mode', '').strip() or None
        map_link = request.form.get('map_link', '').strip() or None
        referrer_mid = request.form.get('referrer_mid', '').strip() or None
        agreed = request.form.get('agreed') == 'on'
        try:
            if not agreed:
                raise ValueError('চুক্তিতে সম্মতি দিতে হবে')
            if referrer_mid and referrer_mid not in s._eng().m:
                raise ValueError('রেফারেন্স হিসেবে দেওয়া আইডিটির কোনো সদস্য খুঁজে পাওয়া যায়নি — আইডিটি আবার দেখে নাও')
            sid = new_id('SU')
            s.register_supplier(now(), sid, name, kind=kind, nid=nid, trade_licence=trade_licence,
                                 tin=tin, vat_reg=vat_reg, account=account, phone=phone, physical=physical,
                                 commission_mode=commission_mode, area=area, map_link=map_link,
                                 division=division, district=district, upazila=upazila, thana=thana)
            s.give_supplier_consent(now(), sid)
            if referrer_mid:
                s.set_supplier_referrer(now(), sid, referrer_mid)
            return render_template('supplier_apply.html', submitted=sid)
        except Exception as e:
            return render_template('supplier_apply.html', error=str(e), form=request.form,
                                    ref=referrer_mid if referrer_mid in s._eng().m else None)
    ref = request.args.get('ref', '').strip() or None
    if ref and ref not in s._eng().m:
        ref = None
    return render_template('supplier_apply.html', submitted=None, error=None, form=None, ref=ref)


# ---------- সরবরাহকারীর নিজের পাতা (নতুন বুকিং, রেডি/পিকআপ মার্ক করা) ----------
@app.route('/supplier/login', methods=['GET', 'POST'])
def supplier_login():
    if request.method == 'POST':
        sid = request.form.get('sid', '').strip()
        s = svc()
        sup = s.market.suppliers.get(sid)
        if sup is None:
            return render_template('supplier_login.html', error=f'"{sid}" নামে কোনো সরবরাহকারী আইডি পাওয়া যায়নি।')
        if not sup.approved:
            return render_template('supplier_login.html', error='এই আইডি এখনো অ্যাডমিন অনুমোদন করেননি।')
        session['sid'] = sid
        return redirect(url_for('supplier_dashboard'))
    return render_template('supplier_login.html')


@app.route('/supplier/logout')
def supplier_logout():
    session.pop('sid', None)
    return redirect(url_for('supplier_login'))


@app.route('/supplier')
def supplier_dashboard():
    s = svc()
    sid = session['sid']
    sup = s.market.suppliers.get(sid)
    rows = []
    for q in s.supplier_queue(sid):
        o = s.market.orders.get(q['oid'], {})
        label = s.label_for(q['oid'])
        rows.append(dict(oid=q['oid'], status=q['status'], status_bn=DISPATCH_STATUS_BN.get(q['status'], q['status']),
                          code=label['code'], thana=label['thana'], district=label['district'],
                          product=s.market.products.get(o.get('product')).name if o.get('product') in s.market.products else '',
                          qty=o.get('qty'), at=q['at']))
    cash_shop_enabled = bool(s.settings.val['cash_withdraw_shop_enabled'])
    return render_template('supplier_dashboard.html', sup=sup, rows=rows, show_nav=False,
                            cash_shop_enabled=cash_shop_enabled, fee_label=s.fee_label())


@app.route('/supplier/email', methods=['POST'])
def supplier_set_email():
    """১২ ডিসেম্বর: দোকানদার নিজের ইমেইল বসায়/বদলায় — থাকলে ওটিপি (যেমন কমিশন % সম্মতি) এখানে যাবে,
    নাহলে ফোনে (টেস্ট মোড)।"""
    s = svc()
    sid = session['sid']
    email = request.form.get('email', '').strip() or None
    s.set_supplier_email(now(), sid, email)
    flash('ইমেইল সংরক্ষণ করা হয়েছে।', 'success')
    return redirect(url_for('supplier_dashboard'))


@app.route('/supplier/help', methods=['GET', 'POST'])
def supplier_help_page():
    """দোকানদার/সরবরাহকারীর সাহায্য ও যোগাযোগ — অ্যাডমিনের সাথে চ্যাট, সদস্যের সাহায্য পাতার মতোই।"""
    sid = session['sid']
    s = svc()
    if request.method == 'POST':
        text = request.form.get('text', '').strip()
        try:
            s.support_send_user_message(now(), 'supplier', sid, text)
        except Exception as e:
            flash(str(e), 'error')
        return redirect(url_for('supplier_help_page'))
    th = s.support_thread('supplier', sid)
    return render_template('help.html', thread=th, show_nav=False, is_supplier=True)


@app.route('/supplier/chats')
def supplier_chats_page():
    """এই সরবরাহকারীর সাথে কাস্টমারদের সব সরাসরি কথোপকথনের তালিকা।"""
    sid = session['sid']
    s = svc()
    rows = []
    for t in s.supplier_chat_threads(sid):
        last = t['messages'][-1]
        rows.append(dict(mid=t['mid'], last_text=last['text'], last_at=t['last_at'],
                          pending=(last['sender'] == 'customer')))
    return render_template('supplier_chats.html', rows=rows, show_nav=False)


@app.route('/supplier/chats/<mid>', methods=['GET', 'POST'])
def supplier_chat_thread_page(mid):
    """একজন কাস্টমারের সাথে পুরো কথোপকথন — সরবরাহকারী এখান থেকেই উত্তর দেয়।"""
    sid = session['sid']
    s = svc()
    if request.method == 'POST':
        text = request.form.get('text', '').strip()
        try:
            s.supplier_reply_to_customer(now(), sid, mid, text)
        except Exception as e:
            flash(str(e), 'error')
        return redirect(url_for('supplier_chat_thread_page', mid=mid))
    messages = s.chat_thread(mid, sid)
    if not messages:
        return redirect(url_for('supplier_chats_page'))
    return render_template('supplier_chat_thread.html', messages=messages, mid=mid, show_nav=False)


@app.route('/supplier/notifications')
def supplier_notifications_page():
    """দোকানদারের নোটিফিকেশনের তালিকা (অ্যাডমিনের ঘোষণা ইত্যাদি) — একজনের অন্যজন দেখতে পায় না।"""
    sid = session['sid']
    s = svc()
    rows = s.supplier_notifications(sid)
    return render_template('supplier_notifications.html', rows=rows, show_nav=False)


@app.route('/supplier/notifications/<id>/open', methods=['POST'])
def supplier_notification_open(id):
    sid = session['sid']
    s = svc()
    n = next((x for x in s.supplier_notifications(sid) if x['id'] == id), None)
    try:
        s.mark_supplier_notification_read(now(), id, sid)
    except Exception:
        pass
    if n and n.get('link'):
        return redirect(url_for('supplier_pos_receipt', rid=n['link']))
    return redirect(url_for('supplier_notifications_page'))


@app.route('/supplier/notifications/<id>/delete', methods=['POST'])
def supplier_notification_delete(id):
    sid = session['sid']
    s = svc()
    try:
        s.delete_supplier_notification(now(), id, sid)
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('supplier_notifications_page'))


@app.route('/supplier/notifications/clear', methods=['POST'])
def supplier_notifications_clear():
    sid = session['sid']
    s = svc()
    s.clear_supplier_notifications(now(), sid)
    return redirect(url_for('supplier_notifications_page'))


@app.route('/supplier/<oid>/ready', methods=['POST'])
def supplier_mark_ready(oid):
    s = svc()
    try:
        s.mark_ready(now(), session['sid'], oid)
        flash('প্রোডাক্ট রেডি হিসেবে চিহ্নিত করা হয়েছে — কুরিয়ারের অপেক্ষায়।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('supplier_dashboard'))


@app.route('/supplier/<oid>/picked-up', methods=['POST'])
def supplier_mark_picked_up(oid):
    s = svc()
    try:
        s.mark_picked_up(now(), session['sid'], oid)
        flash('কুরিয়ার নিয়ে গেছে হিসেবে চিহ্নিত করা হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('supplier_dashboard'))


@app.route('/supplier/products')
def supplier_products():
    s = svc()
    sid = session['sid']
    pending_price_req_pid = {r['pid'] for r in s.market.price_requests.values()
                              if r['status'] == 'pending' and s.market.products.get(r['pid'], None)
                              and s.market.products[r['pid']].supplier == sid}
    rows = []
    for p in s.market.products.values():
        if p.supplier != sid:
            continue
        rows.append(dict(id=p.id, name=p.name, price=p.price, category=p.category,
                          approved=p.approved, active=p.active, image=p.image,
                          price_request_pending=p.id in pending_price_req_pid, tiers=p.tiers,
                          is_timed=(s.settings.kinds.get(p.category) == 'timed'), barcode=p.barcode,
                          cost_price=p.cost_price, stock=p.stock, unit=p.unit))
    rows.sort(key=lambda r: (r['approved'], r['name']))
    # যেসব ক্যাটাগরিতে প্রোডাক্ট যোগ করা যাবে — অন্য সরবরাহকারীর নিজস্ব pseudo-ক্যাটাগরি (ফিজিক্যাল পার্টনার কমিশন) বাদ দিয়ে;
    # তবে নিজে যদি "fixed" মোডের ফিজিক্যাল দোকান হয়, তাহলে নিজের pseudo-ক্যাটাগরিটা (নিজের sid) দেখাতে হবে —
    # এই দোকানের প্রোডাক্টে সেটাই বসবে, নিজস্ব % হিসেবে কমিশন কাটার জন্য।
    sup = s.market.suppliers.get(sid)
    categories = [name for name in s.settings.categories
                  if (name not in s.market.suppliers or name == sid) and s.settings.is_open(name)]
    timed_categories = [name for name in categories if s.settings.kinds.get(name) == 'timed']
    return render_template('supplier_products.html', rows=rows, categories=categories,
                            timed_categories=timed_categories, err=request.args.get('err'),
                            msg=request.args.get('msg'), show_nav=False, sup=sup)


@app.route('/supplier/product/<pid>/barcode')
def supplier_product_barcode(pid):
    """প্রোডাক্টের বারকোড-লেবেল — দোকানদার এই পাতা থেকে প্রিন্ট করে প্যাকেটের গায়ে লাগাতে পারবে
    (৩ ডিসেম্বর)। শুধু নিজের প্রোডাক্টেই দেখা/প্রিন্ট করা যাবে।"""
    s = svc()
    sid = session['sid']
    p = s.market.products.get(pid)
    if p is None or p.supplier != sid or not p.barcode:
        return redirect(url_for('supplier_products'))
    sup = s.market.suppliers.get(sid)
    bars = ean13_bars(p.barcode)
    return render_template('supplier_product_barcode.html', p=p, sup=sup, bars=bars, show_nav=False)


@app.route('/supplier/pos')
def supplier_pos():
    """ফিজিক্যাল দোকানের ইন-পার্সন বিক্রির পাতা — দোকানদার কাস্টমারের আইডি লিখে, নিজের প্রোডাক্ট
    তালিকা থেকে কী-কতটা বিক্রি হলো বেছে একসাথে 'বিল সাবমিট' করবে। (ক্যামেরা দিয়ে বারকোড/QR স্ক্যান
    পরে এর উপর যোগ করা হবে — আপাতত তালিকা থেকে ট্যাপ করেই একই কাজ হয়।)"""
    s = svc()
    sid = session['sid']
    sup = s.market.suppliers.get(sid)
    if sup is None or not sup.physical:
        return redirect(url_for('supplier_dashboard'))
    products = [dict(id=p.id, name=p.name, price=p.price, image=p.image) for p in s.market.products.values()
                if p.supplier == sid and p.active and p.approved]
    products.sort(key=lambda r: r['name'])
    owed = s.instore_owed(sid)
    locked = s.instore.is_locked(s.settings, sid, market=s.market) or s.settlement_locked(sid, now())
    return render_template('supplier_pos.html', sup=sup, products=products, owed=owed, locked=locked,
                            err=request.args.get('err'), msg=request.args.get('msg'), show_nav=False)


@app.route('/supplier/pos/submit', methods=['POST'])
def supplier_pos_submit():
    s = svc()
    sid = session['sid']
    customer = request.form.get('customer', '').strip()
    try:
        if customer not in s._eng().m:
            raise ValueError(f'"{customer}" নামে কোনো আইডি পাওয়া যায়নি — কাস্টমারকে তার আইডিটা আবার দেখাতে বলুন।')
        if s._eng().registration_status(customer) != 'active':
            raise ValueError('দোকানে সরাসরি কিনতে হলে অ্যাক্টিভ মেম্বার হতে হবে — এই আইডি এখনো অ্যাক্টিভ মেম্বার না।')
        cart = []
        for p in s.market.products.values():
            if p.supplier != sid or not p.active or not p.approved:
                continue
            qty_raw = request.form.get(f'qty_{p.id}', '0').strip()
            qty = int(qty_raw) if qty_raw.isdigit() else 0
            if qty > 0:
                cart.append((p, qty))
        if not cart:
            raise ValueError('অন্তত একটা প্রোডাক্টের পরিমাণ ১ বা তার বেশি লিখুন।')
        groups = {}   # category -> টাকার যোগফল
        for p, qty in cart:
            groups[p.category] = groups.get(p.category, D(0)) + D(str(p.price)) * qty
        if s.instore.is_locked(s.settings, sid, market=s.market):
            raise ValueError('বকেয়া সীমার বেশি হয়ে গেছে — আগে অ্যাডমিনকে দৈনিক পাওনা পরিশোধ করতে হবে, তারপর নতুন বিক্রি নেওয়া যাবে।')
        if s.settlement_locked(sid, now()):
            raise ValueError('দুপুর ১২টার মধ্যে আগের দিনের বকেয়ার প্রমাণ জমা দেওয়া হয়নি — আগে "আমার বকেয়া" পাতা থেকে প্রমাণ জমা দাও, তারপর নতুন বিক্রি নেওয়া যাবে।')
        # ৩ ডিসেম্বর: মজুদ-সংখ্যা বসানো থাকলে আগে যাচাই করে নেয় — কোনো একটাতেও না কুলালে পুরো বিক্রিই
        # বাতিল থাকবে, আংশিক বিক্রি/হিসাব হবে না।
        s.consume_stock(now(), [(p.id, qty) for p, qty in cart])
        total = D(0)
        cat_sid = {}   # ক্যাটাগরি -> instore sale-id, যাতে রসিদের প্রতিটা আইটেম পরে কোন বিক্রির সাথে
                        # যুক্ত সেটা জানা যায় (৩ ডিসেম্বর — "আমার হিসাব" পাতায় ফেরত-হওয়া বিক্রি বাদ দিতে লাগে)
        for category, amount in groups.items():
            sale_id = new_id('is')
            s.instore_submit(now(), sale_id, sid, customer, category, amount)
            s.instore_confirm(now(), sale_id)
            total += amount
            cat_sid[category] = sale_id
        items = [dict(product=p.id, name=p.name, qty=qty, price=D(str(p.price)), image=p.image,
                      sid=cat_sid[p.category]) for p, qty in cart]
        rid = new_id('RC')
        s.instore_record_receipt(now(), rid, sid, customer, items, total)
        return redirect(url_for('supplier_pos_receipt', rid=rid))
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('supplier_pos'))


@app.route('/supplier/pos/receipt/<rid>')
def supplier_pos_receipt(rid):
    """দোকানদারের স্ক্রিনে রসিদ — কাস্টমারকে দেখানোর জন্য। পয়েন্টের কথা এখানে নেই (সরাসরি অ্যাকাউন্টে যোগ হয়)।"""
    s = svc()
    sid = session['sid']
    r = s.instore_receipt_get(rid)
    if r is None or r.shop != sid:
        return redirect(url_for('supplier_pos'))
    sup = s.market.suppliers.get(sid)
    return render_template('receipt.html', r=r, shop_name=sup.name if sup else sid, shop_view=True, show_nav=False)


@app.route('/supplier/dues')
def supplier_dues():
    """দোকানদারের নিজের দৈনিক কমিশন-বকেয়া তালিকা — প্রতিটা দিনের পাওনা, অবস্থা (বাকি/প্রমাণ জমা/মিলে গেছে),
    আর বাকি থাকা দিনের জন্য পেমেন্ট-প্রমাণ জমা দেওয়ার ফর্ম।"""
    s = svc()
    sid = session['sid']
    sup = s.market.suppliers.get(sid)
    if sup is None or not sup.physical:
        return redirect(url_for('supplier_dashboard'))
    STATUS_BN = {'due': 'বাকি আছে', 'proof_submitted': 'প্রমাণ জমা হয়েছে — মিলিয়ে দেখার অপেক্ষায়',
                 'matched': 'মিলে গেছে, পরিশোধ সম্পন্ন', 'mismatch_amount': 'পরিমাণে গরমিল — আবার যোগাযোগ করো',
                 'mismatch_notfound': 'টাকা এখনো স্টেটমেন্টে পাওয়া যায়নি', 'duplicate': 'ডুপ্লিকেট দাবি — অ্যাডমিনের সাথে কথা বলো'}
    dues = []
    for d in s.settlement_due_list(sid):
        dues.append(dict(day=d.day, amount=d.amount, status=d.status, status_bn=STATUS_BN.get(d.status, d.status),
                          proof_method=d.proof_method, proof_trxid=d.proof_trxid))
    dues.sort(key=lambda r: r['day'], reverse=True)
    locked = s.instore.is_locked(s.settings, sid, market=s.market) or s.settlement_locked(sid, now())
    return render_template('supplier_dues.html', sup=sup, dues=dues, locked=locked,
                            err=request.args.get('err'), msg=request.args.get('msg'), show_nav=False)


@app.route('/supplier/dues/<day>/submit-proof', methods=['POST'])
def supplier_dues_submit_proof(day):
    s = svc()
    sid = session['sid']
    method = request.form.get('method', '').strip()
    amount = request.form.get('amount', '').strip()
    trxid = request.form.get('trxid', '').strip() or None
    photo_file = request.files.get('photo')
    try:
        photo_name = None
        if photo_file and photo_file.filename:
            photo_name = _save_proof_photo(photo_file, sid, day)
        s.settlement_submit_proof(now(), sid, day, method, D(amount) if amount else amount, trxid=trxid,
                                   photo=photo_name)
        flash('প্রমাণ জমা হয়েছে — অ্যাডমিনের স্টেটমেন্টের সাথে মিলিয়ে দেখার অপেক্ষায়।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('supplier_dues'))


@app.route('/supplier/sales-report')
def supplier_sales_report():
    """দোকানদারের নিজের বিক্রি-বিশ্লেষণ — কোন প্রোডাক্ট কতবার/কতটা বিক্রি হয়েছে, বেশি বিক্রি হওয়া প্রোডাক্ট
    উপরে (৩ ডিসেম্বর)। অনলাইন অর্ডার (market.orders, channel যাই হোক) আর হোটেল/কোর্স বুকিং — দুটোই একসাথে।
    কমিশন/লাভের হিসাব এখানে নেই — সেটা "আমার হিসাব" পাতায় আলাদাভাবে আছে, এখানে শুধু পরিমাণ ও নিজের
    বিক্রির টাকা (কমিশন-কাটার আগের, কাস্টমারকে যে দামে বিক্রি হয়েছে)।"""
    s = svc()
    sid = session['sid']
    sup = s.market.suppliers.get(sid)
    period = request.args.get('period', 'day')
    if period not in _GROWTH_PERIODS:
        period = 'day'
    today = now().date()
    start = _growth_period_start(period, today)

    agg = {}   # pid -> dict(qty=, orders=, revenue=)

    def _bump(pid, qty, revenue):
        row = agg.setdefault(pid, dict(qty=0, orders=0, revenue=D(0)))
        row['qty'] += qty
        row['orders'] += 1
        row['revenue'] += revenue

    for o in s.market.orders.values():
        if o.get('refunded') or o['supplier'] != sid or o['at'].date() < start:
            continue
        pid = o.get('product')
        if pid:
            _bump(pid, o['qty'], o['price'])

    for b in s.market.bookings.values():
        if b['supplier'] != sid or b['status'] == 'cancelled' or b['booked_at'].date() < start:
            continue
        pid = b.get('product')
        if pid:
            _bump(pid, b['qty'], b['price'])

    # দোকানে সরাসরি (POS) বিক্রি — market.orders-এ এটার 'product' আলাদা করে থাকে না (একই রসিদে একাধিক
    # প্রোডাক্ট মিশে থাকতে পারে), তাই রসিদের items থেকেই প্রতি-প্রোডাক্ট হিসাব বের করতে হয়।
    for r in s.instore.receipts.values():
        if r.shop != sid or r.at is None or r.at.date() < start:
            continue
        for it in r.items:
            sale = s.instore.sales.get(it.get('sid'))
            if sale is None or sale.status != 'confirmed':
                continue   # ফেরত/বাতিল/পেন্ডিং বাদ
            pid = it.get('product')
            if pid:
                qty = int(it['qty'])
                _bump(pid, qty, D(str(it['price'])) * qty)

    rows = [dict(name=(s.market.products[pid].name if pid in s.market.products else pid),
                 qty=data['qty'], orders=data['orders'], revenue=data['revenue'])
            for pid, data in agg.items()]
    rows.sort(key=lambda r: -r['qty'])
    total_qty = sum(r['qty'] for r in rows)
    total_revenue = sum((r['revenue'] for r in rows), D(0))

    period_labels = dict(day='আজ', week='এই সপ্তাহে', month='এই মাসে', year='এই বছরে')
    return render_template('supplier_sales_report.html', sup=sup, period=period, period_label=period_labels[period],
                            rows=rows, total_qty=total_qty, total_revenue=total_revenue, show_nav=False)


@app.route('/supplier/account-summary')
def supplier_account_summary():
    """দোকানদারের "আমার হিসাব" সারাংশ পাতা — মোট বিক্রি, কোম্পানির কমিশন কাটা, দোকানের নিজের গ্রস
    প্রফিট (ক্রয়মূল্য বসানো থাকলে), নিট লাভ, বর্তমান ব্যালেন্স/বকেয়া — একসাথে (৩ ডিসেম্বর)।
    ফেরত হওয়া বিক্রি রসিদ-আইটেমে সংরক্ষিত sid-এর status দেখে মোট বিক্রি ও গ্রস প্রফিট থেকে বাদ যায়;
    কোম্পানির কমিশন-কাটার হিসাব এমনিতেই (InStoreSale রেকর্ড থেকে) ফেরত বাদ দিয়ে আসে — দুটোই নির্ভুল।"""
    s = svc()
    sid = session['sid']
    sup = s.market.suppliers.get(sid)
    if sup is None:
        return redirect(url_for('supplier_dashboard'))

    total_sales = D(0)
    gross_profit = D(0)
    items_missing_cost = 0

    if sup.physical:
        # দোকানে সরাসরি (POS) বিক্রির হিসাব — রসিদের items থেকে
        for r in s.instore.receipts.values():
            if r.shop != sid:
                continue
            for it in r.items:
                sale = s.instore.sales.get(it.get('sid'))
                if sale is None or sale.status != 'confirmed':
                    continue   # ফেরত/বাতিল/পেন্ডিং — হিসাবে ধরা হবে না
                line_total = D(str(it['price'])) * int(it['qty'])
                total_sales += line_total
                p = s.market.products.get(it['product'])
                if p is not None and p.cost_price is not None:
                    gross_profit += (D(str(it['price'])) - p.cost_price) * int(it['qty'])
                else:
                    items_missing_cost += 1

        commission_cut = D(0)
        for sale in s.instore.sales.values():
            if sale.shop == sid and sale.status == 'confirmed':
                commission_cut += sale.commission + sale.vat_on_supplier

        if sup.settlement_mode == 'topup':
            balance_label = f'{s.fee_label()} ব্যালেন্স'
            balance = sup.topup_balance
        else:
            balance_label = 'আজকের বকেয়া'
            balance = s.instore_owed(sid)
        pos_only_note = True
    else:
        # অনলাইন অর্ডার/বুকিং থেকে হিসাব — কমিশন/ভ্যাট প্রতিটা অর্ডারেই আগে থেকে হিসাব করা থাকে (order['commission']/['net'])
        commission_cut = D(0)
        for o in s.market.orders.values():
            if o.get('refunded') or o['supplier'] != sid:
                continue
            total_sales += o['price']
            commission_cut += (o['price'] - o['net'])
            p = s.market.products.get(o.get('product'))
            if p is not None and p.cost_price is not None:
                gross_profit += (o['unit_price'] - p.cost_price) * o['qty']
            else:
                items_missing_cost += 1
        for b in s.market.bookings.values():
            if b['supplier'] != sid or b.get('status') == 'cancelled' or b.get('refunded'):
                continue
            total_sales += b['price']
            commission_cut += (b['price'] - b['net'])
            qty = b['qty'] or 1
            unit_price = b['price'] / qty
            p = s.market.products.get(b.get('product'))
            if p is not None and p.cost_price is not None:
                gross_profit += (unit_price - p.cost_price) * qty
            else:
                items_missing_cost += 1

        balance_label = 'মোট পাওনা (কোম্পানির কমিশন বাদে, এখন পর্যন্ত মোট)'
        balance = total_sales - commission_cut
        pos_only_note = False

    net_profit = gross_profit - commission_cut

    return render_template('supplier_account_summary.html', sup=sup, total_sales=total_sales,
                            commission_cut=commission_cut, gross_profit=gross_profit, net_profit=net_profit,
                            items_missing_cost=items_missing_cost, balance_label=balance_label, balance=balance,
                            pos_only_note=pos_only_note, show_nav=False)


@app.route('/supplier/topup')
def supplier_topup():
    """টপ-আপ মোডের পার্টনারের নিজের স্ক্রিন — বর্তমান টাকার ব্যালেন্স আর প্রতিটা লেনদেনের বিস্তারিত (প্রোডাক্ট-
    ক্যাটাগরি, বিক্রির টাকা, কমিশন %, কাটা টাকা, নতুন ব্যালেন্স)। আগে (২৯ নভেম্বর) এসব গোপন রাখা হতো, কিন্তু
    ২ ডিসেম্বর সিদ্ধান্তে খোলাখুলি দেখানো হচ্ছে — এতে শুধু প্রতি-ক্যাটাগরি কমিশন-রেট প্রকাশ পায়, ভেতরের
    MLM পয়েন্ট-বিভাজন (ম্যাচিং/লেভেল/র‍্যাংক/জিপিএসএম ইত্যাদি) না।"""
    s = svc()
    sid = session['sid']
    sup = s.market.suppliers.get(sid)
    if sup is None or not sup.physical or sup.settlement_mode != 'topup':
        return redirect(url_for('supplier_dashboard'))
    KIND_BN = {'recharge': 'রিচার্জ হয়েছে', 'sale': 'কাটা হয়েছে', 'refund': 'ফেরত হয়েছে'}
    entries = []
    for e in reversed(s.topup_ledger(sid)):
        entries.append(dict(kind_bn=KIND_BN.get(e['kind'], e['kind']), amount_taka=e['amount_taka'],
                             balance_after=e['balance_after'], at=e['at'], is_credit=e['kind'] in ('recharge', 'refund'),
                             category=e.get('category'), pct=e.get('pct'), commission=e.get('commission'), vat=e.get('vat')))
    return render_template('supplier_topup.html', sup=sup, balance=sup.topup_balance, entries=entries,
                            fee_label=s.fee_label(), show_nav=False)


@app.route('/supplier/cash-withdraw', methods=['GET', 'POST'])
def supplier_cash_withdraw():
    """পার্টনার দোকান থেকে মেম্বারের ক্যাশ-উইথড্র — মেম্বারের আইডি + সে দেখানো ৪-ডিজিট কোড মিলিয়ে ক্যাশ
    দেওয়ার পর এখানে নিশ্চিত করলে, সাথে সাথে দোকানদারের নিজের হিসাবে সমপরিমাণ + বোনাস ক্রেডিট হয়ে যায়।"""
    s = svc()
    sid = session['sid']
    sup = s.market.suppliers.get(sid)
    if sup is None or not sup.physical or not sup.approved:
        return redirect(url_for('supplier_dashboard'))
    cash_shop_enabled = bool(s.settings.val['cash_withdraw_shop_enabled'])
    if request.method == 'POST':
        mid = request.form.get('mid', '').strip()
        otp = request.form.get('otp', '').strip()
        try:
            amount = s.confirm_cash_shop_withdraw(now(), sid, mid, otp)
            flash(f'{amount} টাকা ক্যাশ দেওয়া নিশ্চিত হয়েছে — তোমার হিসাবে বোনাসসহ ক্রেডিট হয়ে গেছে।', 'success')
        except Exception as e:
            flash(str(e), 'error')
        return redirect(url_for('supplier_cash_withdraw'))
    return render_template('supplier_cash_withdraw.html', sup=sup, cash_shop_enabled=cash_shop_enabled, show_nav=False)


@app.route('/supplier/margin-proposal')
def supplier_margin_proposal():
    """দোকানদার/সার্ভিস-হোল্ডার এখানে প্রতিটা প্রোডাক্ট/ব্র্যান্ডে তার মার্জিন% জানিয়ে প্রস্তাব জমা দেয় —
    অ্যাডমিন এটা দেখে (অন্য দোকানের সাথে মিলিয়ে) কমিশন% ঠিক করার সময় কাজে লাগাবেন।"""
    s = svc()
    sid = session['sid']
    sup = s.market.suppliers.get(sid)
    if sup is None or not sup.physical:
        return redirect(url_for('supplier_dashboard'))
    products = [dict(id=p.id, name=p.name, price=p.price) for p in s.market.products.values()
                if p.supplier == sid and p.approved]
    products.sort(key=lambda r: r['name'])
    own = []
    for mp in s.market.margin_proposals.values():
        if mp.sid != sid:
            continue
        p = s.market.products.get(mp.product)
        own.append(dict(product_name=p.name if p else mp.product, brand=mp.brand, margin_pct=mp.margin_pct,
                         note=mp.note, submitted_at=mp.submitted_at))
    own.sort(key=lambda r: r['submitted_at'], reverse=True)
    return render_template('supplier_margin_proposal.html', sup=sup, products=products, own=own,
                            err=request.args.get('err'), msg=request.args.get('msg'), show_nav=False)


@app.route('/supplier/margin-proposal/submit', methods=['POST'])
def supplier_margin_proposal_submit():
    s = svc()
    sid = session['sid']
    product = request.form.get('product', '').strip()
    brand = request.form.get('brand', '').strip()
    margin_raw = request.form.get('margin_pct', '').strip()
    cost_raw = request.form.get('cost_price', '').strip()
    sale_raw = request.form.get('sale_price', '').strip()
    note = request.form.get('note', '').strip()
    try:
        mid = new_id('mp')
        s.submit_margin_proposal(now(), mid, sid, product, brand,
                                  margin_pct=D(margin_raw) if margin_raw else None,
                                  cost_price=D(cost_raw) if cost_raw else None,
                                  sale_price=D(sale_raw) if sale_raw else None, note=note)
        flash('প্রস্তাব জমা হয়েছে — অ্যাডমিন রিভিউ করে কমিশন % ঠিক করবেন।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('supplier_margin_proposal'))


@app.route('/supplier/products/new', methods=['POST'])
def supplier_product_new():
    s = svc()
    sid = session['sid']
    name = request.form.get('name', '').strip()
    category = request.form.get('category', '').strip()
    price = request.form.get('price', '').strip()
    capacity = request.form.get('capacity', '').strip()
    cost_price = request.form.get('cost_price', '').strip()
    barcode = request.form.get('barcode', '').strip()
    stock = request.form.get('stock', '').strip()
    unit = request.form.get('unit', '').strip()
    image_file = request.files.get('image')
    try:
        pid = new_id('P')
        image_name = None
        if image_file and image_file.filename:
            image_name = _save_product_image(image_file, pid)
        s.add_product(now(), pid, sid, category, name, D(price) if price else price,
                      capacity=int(capacity) if capacity else None, image=image_name,
                      cost_price=D(cost_price) if cost_price else None)
        if barcode:
            s.set_product_barcode(now(), pid, sid, barcode)
        if stock:
            s.set_product_stock(now(), pid, sid, int(stock), unit=unit)
        return redirect(url_for('supplier_products', msg='প্রোডাক্ট যোগ হয়েছে — অ্যাডমিনের অনুমোদনের অপেক্ষায়।'))
    except Exception as e:
        return redirect(url_for('supplier_products', err=str(e)))


@app.route('/supplier/products/<pid>/cost-price', methods=['POST'])
def supplier_product_cost_price(pid):
    """দোকানদার নিজের ক্রয়মূল্য বসায়/বদলায় — শুধু তার নিজের "আমার হিসাব" পাতার গ্রস-প্রফিট হিসাবের
    জন্য, অ্যাডমিন অনুমোদন লাগে না, বিক্রয়মূল্য/কমিশনে প্রভাব নেই (৩ ডিসেম্বর)।"""
    s = svc()
    sid = session['sid']
    cost_price = request.form.get('cost_price', '').strip()
    try:
        s.set_product_cost_price(now(), pid, sid, D(cost_price) if cost_price else None)
        return redirect(url_for('supplier_products', msg='ক্রয়মূল্য সংরক্ষণ করা হয়েছে।'))
    except Exception as e:
        return redirect(url_for('supplier_products', err=str(e)))


@app.route('/supplier/products/<pid>/barcode', methods=['POST'])
def supplier_product_barcode_set(pid):
    """কোম্পানির নিজস্ব বারকোড থাকা পণ্যে দোকানদার নিজে বারকোড-নম্বর বসায় (টাইপ করে বা ক্যামেরা-স্ক্যান
    করে, ফর্ম জমা একই) — পরে POS পাতায় স্ক্যান করে এই প্রোডাক্ট সরাসরি খুঁজে পাওয়া যাবে (৩ ডিসেম্বর)।"""
    s = svc()
    sid = session['sid']
    barcode = request.form.get('barcode', '').strip()
    try:
        s.set_product_barcode(now(), pid, sid, barcode if barcode else None)
        return redirect(url_for('supplier_products', msg='বারকোড সংরক্ষণ করা হয়েছে।'))
    except Exception as e:
        return redirect(url_for('supplier_products', err=str(e)))


@app.route('/supplier/products/<pid>/stock', methods=['POST'])
def supplier_product_stock_set(pid):
    """দোকানদার নিজের প্রোডাক্টে মজুদ-সংখ্যা বসায়/বদলায় — ঐচ্ছিক, খালি রাখলে সীমাহীন (৩ ডিসেম্বর)।"""
    s = svc()
    sid = session['sid']
    stock = request.form.get('stock', '').strip()
    unit = request.form.get('unit', '').strip()
    try:
        s.set_product_stock(now(), pid, sid, int(stock) if stock else None, unit=unit)
        return redirect(url_for('supplier_products', msg='মজুদ সংরক্ষণ করা হয়েছে।'))
    except Exception as e:
        return redirect(url_for('supplier_products', err=str(e)))


@app.route('/supplier/pos/scan')
def supplier_pos_scan():
    """POS পাতা থেকে ক্যামেরা-স্ক্যানের পর AJAX দিয়ে ডাকা হয় — এই দোকানের নিজের প্রোডাক্ট-তালিকায়
    বারকোড মিলিয়ে pid ফেরত দেয়, না পেলে found:false (৩ ডিসেম্বর)।"""
    s = svc()
    sid = session['sid']
    barcode = request.args.get('barcode', '').strip()
    p = s.find_product_by_barcode(sid, barcode)
    if p is None:
        return jsonify(found=False)
    return jsonify(found=True, pid=p.id, name=p.name)


@app.route('/supplier/products/<pid>/active', methods=['POST'])
def supplier_product_active(pid):
    s = svc()
    sid = session['sid']
    p = s.market.products.get(pid)
    if p is None or p.supplier != sid:
        return redirect(url_for('supplier_products', err='এই প্রোডাক্ট তোমার নয়।'))
    active = request.form.get('active') == '1'
    try:
        s.set_product_active(now(), pid, active, by=sid)
        msg = 'প্রোডাক্ট চালু করা হয়েছে।' if active else 'প্রোডাক্ট বন্ধ করা হয়েছে।'
        return redirect(url_for('supplier_products', msg=msg))
    except Exception as e:
        return redirect(url_for('supplier_products', err=str(e)))


@app.route('/supplier/products/<pid>/image', methods=['POST'])
def supplier_product_image(pid):
    s = svc()
    sid = session['sid']
    p = s.market.products.get(pid)
    if p is None or p.supplier != sid:
        return redirect(url_for('supplier_products', err='এই প্রোডাক্ট তোমার নয়।'))
    image_file = request.files.get('image')
    if not image_file or not image_file.filename:
        return redirect(url_for('supplier_products', err='ছবি বাছাই করোনি।'))
    try:
        image_name = _save_product_image(image_file, pid)
        s.set_product_image(now(), pid, image_name, by=sid)
        return redirect(url_for('supplier_products', msg='ছবি বদলানো হয়েছে।'))
    except Exception as e:
        return redirect(url_for('supplier_products', err=str(e)))


@app.route('/supplier/shop-media', methods=['GET', 'POST'])
def supplier_shop_media_page():
    """দোকানের নিজের পরিচিতি-ছবি/ভিডিও আপলোড (৩ ডিসেম্বর) — দোকানের QR পাতায় (/dokan/<sid>) উপরে দেখানো হয়।
    শুধু ফিজিক্যাল দোকানের জন্য, কারণ অনলাইন-শুধু সরবরাহকারীর নিজস্ব আলাদা পাবলিক পেজ নেই।"""
    s = svc()
    sid = session['sid']
    sup = s.market.suppliers.get(sid)
    if sup is None or not sup.physical:
        return redirect(url_for('supplier_dashboard'))
    if request.method == 'POST':
        try:
            photo_file = request.files.get('shop_photo')
            video_file = request.files.get('shop_video')
            if photo_file and photo_file.filename:
                photo_name = _save_shop_photo(photo_file, sid)
                s.set_shop_photo(now(), sid, photo_name, by=sid)
            if video_file and video_file.filename:
                video_name = _save_shop_video(video_file, sid)
                s.set_shop_video(now(), sid, video_name, by=sid)
            if not (photo_file and photo_file.filename) and not (video_file and video_file.filename):
                raise ValueError('ছবি বা ভিডিও অন্তত একটা বাছাই করো।')
            return redirect(url_for('supplier_shop_media_page', msg='দোকানের পাতা আপডেট হয়েছে।'))
        except Exception as e:
            return redirect(url_for('supplier_shop_media_page', err=str(e)))
    return render_template('supplier_shop_media.html', sup=sup, show_nav=False,
                            msg=request.args.get('msg'), err=request.args.get('err'))


@app.route('/supplier/products/<pid>/price-request', methods=['POST'])
def supplier_product_price_request(pid):
    s = svc()
    sid = session['sid']
    p = s.market.products.get(pid)
    if p is None or p.supplier != sid:
        return redirect(url_for('supplier_products', err='এই প্রোডাক্ট তোমার নয়।'))
    new_price = request.form.get('new_price', '').strip()
    reason = request.form.get('reason', '').strip()
    try:
        rid = new_id('PR')
        s.request_price_change(now(), rid, pid, D(new_price), by=sid, reason=reason)
        return redirect(url_for('supplier_products', msg='দাম বদলের অনুরোধ পাঠানো হয়েছে — অ্যাডমিনের অনুমোদনের অপেক্ষায়।'))
    except Exception as e:
        return redirect(url_for('supplier_products', err=str(e)))


@app.route('/supplier/products/<pid>/tiers', methods=['POST'])
def supplier_product_tiers(pid):
    s = svc()
    sid = session['sid']
    p = s.market.products.get(pid)
    if p is None or p.supplier != sid:
        return redirect(url_for('supplier_products', err='এই প্রোডাক্ট তোমার নয়।'))
    tiers = []
    for i in range(1, 5):
        q = request.form.get(f'tier_qty_{i}', '').strip()
        pr = request.form.get(f'tier_price_{i}', '').strip()
        if q and pr:
            tiers.append((int(q), D(pr)))
    try:
        s.set_price_tiers(now(), pid, tiers)
        msg = 'পাইকারি দামের ধাপ বসানো হয়েছে।' if tiers else 'পাইকারি দামের ধাপ মুছে ফেলা হয়েছে।'
        return redirect(url_for('supplier_products', msg=msg))
    except Exception as e:
        return redirect(url_for('supplier_products', err=str(e)))


@app.route('/admin/settings')
def admin_settings():
    s = svc()
    groups = {}
    for key, d in s.settings.defs.items():
        if key == 'mlm_active':
            continue  # জরুরি সুইচ: এই পাতায় দেখানো হয় না (আলাদা গোপন গেস্টার দিয়ে নিয়ন্ত্রিত)
        groups.setdefault(d.group, []).append(dict(key=key, label=d.label, kind=d.kind,
                                                     value=s.settings.val[key], legal=d.legal))
    ad_packages = [dict(size=sz, fee=s.settings.ad_fee.get(sz), days=s.settings.ad_days.get(sz))
                   for sz in s.settings.AD_PACKAGES]
    return render_template('admin_settings.html', groups=groups, categories=s.settings.categories,
                            partner_names={sid: sup.name for sid, sup in s.market.suppliers.items()
                                           if sid in s.settings.categories},
                            ad_packages=ad_packages,
                            mlm_active=s.is_mlm_active(), active='settings')


@app.route('/admin/settings/<key>', methods=['POST'])
def admin_setting_update(key):
    s = svc()
    d = s.settings.defs.get(key)
    if d is None:
        flash('এই সেটিং পাওয়া যায়নি।', 'error')
        return redirect(url_for('admin_settings'))
    raw = request.form.get('value', '').strip()
    try:
        if d.kind == 'money':
            value = D(raw)
        elif d.kind == 'money_or_none':
            value = D(raw) if raw else None
        elif d.kind == 'int':
            value = int(raw)
        else:
            value = raw
        s.set_setting(now(), key, value, by=current_staff_actor())
        flash('সেটিং বদলানো হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_settings'))


@app.route('/admin/settings/<key>/toggle', methods=['POST'])
def admin_setting_toggle(key):
    s = svc()
    d = s.settings.defs.get(key)
    if d is None or d.kind != 'bool':
        flash('এই সুইচ পাওয়া যায়নি।', 'error')
        return redirect(url_for('admin_settings'))
    reason = request.form.get('reason', '').strip()
    try:
        s.set_setting(now(), key, not s.settings.val[key], by=current_staff_actor(), reason=reason)
        flash('সুইচ বদলানো হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_settings'))


@app.route('/admin/settings/category/<name>', methods=['POST'])
def admin_category_update(name):
    s = svc()
    pct_raw = request.form.get('pct', '').strip()
    try:
        s.set_category(now(), name, D(pct_raw), by=current_staff_actor())
        flash('কমিশন % বদলানো হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_settings'))


@app.route('/admin/staff')
def admin_staff_page():
    """মডারেটর ব্যবস্থাপনা — শুধু অ্যাডমিনের জন্য (১১ ডিসেম্বর)। নতুন মডারেটর যোগ করা, প্রতিটার
    ডিপার্টমেন্ট-সুইচ বদলানো, সক্রিয়/নিষ্ক্রিয় করা — সবই এখান থেকে।"""
    s = svc()
    from staff import DEPARTMENTS
    mods = [dict(id=mo.id, name=mo.name, phone=mo.phone, email=mo.email, active=mo.active, permissions=sorted(mo.permissions))
            for mo in s.staff.moderators.values()]
    return render_template('admin_staff.html', moderators=mods, departments=DEPARTMENTS, active='staff')


@app.route('/admin/staff/log')
def admin_staff_log():
    """মডারেটরদের কাজের ইতিহাস — শুধু অ্যাডমিনের জন্য (১১ ডিসেম্বর), কোনো মডারেটর এটা দেখতে পারবে না।"""
    s = svc()
    rows = s.staff_action_log()
    mod_names = {mo.id: mo.name for mo in s.staff.moderators.values()}
    for r in rows:
        r['by_label'] = 'অ্যাডমিন (BABU)' if r['by'] == ADMIN_MID else mod_names.get(r['by'], r['by'])
    return render_template('admin_staff_log.html', rows=rows, active='staff')


@app.route('/admin/staff/add', methods=['POST'])
def admin_staff_add():
    s = svc()
    stid = request.form.get('stid', '').strip()
    name = request.form.get('name', '').strip()
    phone = request.form.get('phone', '').strip()
    email = request.form.get('email', '').strip() or None
    password = request.form.get('password', '').strip()
    perms = request.form.getlist('permissions')
    try:
        s.add_moderator(now(), stid, name, phone, password, permissions=perms, email=email)
        flash(f'মডারেটর "{stid}" যোগ করা হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_staff_page'))


@app.route('/admin/staff/<stid>/email', methods=['POST'])
def admin_staff_set_email(stid):
    s = svc()
    email = request.form.get('email', '').strip() or None
    try:
        s.set_moderator_email(now(), stid, email)
        flash('মডারেটরের ইমেইল হালনাগাদ হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_staff_page'))


@app.route('/admin/staff/<stid>/permissions', methods=['POST'])
def admin_staff_set_permissions(stid):
    s = svc()
    perms = request.form.getlist('permissions')
    try:
        s.set_moderator_permissions(now(), stid, perms)
        flash('অ্যাক্সেস হালনাগাদ হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_staff_page'))


@app.route('/admin/staff/<stid>/active', methods=['POST'])
def admin_staff_set_active(stid):
    s = svc()
    active = request.form.get('active') == '1'
    try:
        s.set_moderator_active(now(), stid, active)
        flash('মডারেটরের অবস্থা বদলানো হয়েছে।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin_staff_page'))


@app.route('/moderator')
def moderator_home():
    """মডারেটরের নিজস্ব হোম পাতা — অ্যাডমিন ড্যাশবোর্ডের বদলে, শুধু তার অ্যাক্সেস-থাকা
    ডিপার্টমেন্টগুলোর লিংক দেখায় (১১ ডিসেম্বর)।"""
    s = svc()
    stid = session.get('stid')
    mo = s.staff.moderators.get(stid)
    if mo is None:
        session.clear()
        return redirect(url_for('staff_login'))
    from staff import DEPARTMENTS
    # ডিপার্টমেন্ট -> সেই ডিপার্টমেন্টে ঢোকার জন্য একটা প্রতিনিধি-পাতা (যেখানে গেলেই কাজ শুরু করা যায়)
    dept_entry_endpoint = {
        'suppliers': 'admin_suppliers', 'products': 'admin_products',
        'riders_couriers': 'admin_riders_page', 'support': 'admin_support',
        'reviews': 'admin_reviews', 'withdrawals': 'admin_withdrawals_page',
        'settlement': 'admin_settlement',
        'members_reports': 'admin_members', 'notify': 'admin_notify_page',
        'settings': 'admin_settings',
    }
    sections = []
    for code in sorted(mo.permissions):
        ep = dept_entry_endpoint.get(code)
        if ep:
            sections.append(dict(code=code, label=DEPARTMENTS.get(code, code), url=url_for(ep)))
    return render_template('moderator_home.html', mo_name=mo.name, mo_id=mo.id, sections=sections)


@app.route('/staff/logout')
def staff_logout():
    session.clear()
    return redirect(url_for('staff_login'))


@app.route('/admin/tree')
def admin_tree():
    s = svc()
    e = s._eng()
    today = now().date()
    mid = request.args.get('mid') or ADMIN_MID
    if mid not in e.m:
        return render_template('admin_tree.html', mid=mid, node=None, breadcrumb=[], active='tree')

    def brief(cid):
        mm = e.m[cid]
        reg = mm.reg or {}
        return dict(id=cid, name=reg.get('name') or cid, status=e.status(cid, today), team_count=_team_count(e, cid))

    m = e.m[mid]
    reg = m.reg or {}
    rank_no = _rank_no(e, mid)
    legs = []
    for c in m.children:
        legs.append(brief(c))
    while len(legs) < 3:
        legs.append(None)
    parent_name = None
    if m.parent is not None and m.parent in e.m:
        preg = e.m[m.parent].reg or {}
        parent_name = preg.get('name') or m.parent

    from service import RANKS
    node = dict(id=mid, name=reg.get('name') or mid, status=e.status(mid, today), rank_no=rank_no,
                rank_name=RANKS[rank_no - 1] if rank_no else None, matched=m.matched,
                team_count=_team_count(e, mid), parent_name=parent_name, legs=legs,
                lifetime_points=m.cum.quantize(D('0.0001')))  # ২ ডিসেম্বর: শুধু অ্যাডমিনের জন্য, বিরোধ মেটানোর কাজে

    breadcrumb = []
    cur = mid
    chain = []
    seen = set()
    while cur is not None and cur in e.m and cur not in seen:
        seen.add(cur)
        creg = e.m[cur].reg or {}
        chain.append(dict(id=cur, name=creg.get('name') or cur))
        cur = e.m[cur].parent
    breadcrumb = list(reversed(chain))

    return render_template('admin_tree.html', mid=mid, node=node, breadcrumb=breadcrumb, active='tree')


@app.route('/admin/member-report')
def admin_member_report():
    """কোনো মেম্বারের লাইফটাইম মোট কেনাকাটা-পয়েন্ট — শুধু অ্যাডমিনের জন্য, বিরোধ মেটানোর সময়
    প্রিন্ট/কপি/শেয়ার করে দেখানোর জন্য (২ ডিসেম্বর)। এই সংখ্যা মেম্বারকে নিজে থেকে কোথাও দেখানো হয় না।"""
    s = svc()
    e = s._eng()
    mid = request.args.get('mid', '')
    if mid not in e.m:
        return redirect(url_for('admin_tree'))
    m = e.m[mid]
    reg = m.reg or {}
    rank_no = _rank_no(e, mid)
    from service import RANKS
    data = dict(id=mid, name=reg.get('name') or mid, phone=reg.get('phone') or '—',
                rank_name=RANKS[rank_no - 1] if rank_no else '—',
                lifetime_points=m.cum.quantize(D('0.0001')),
                generated_at=now().strftime('%d %B %Y, %I:%M %p'), generated_by=current_staff_actor())
    return render_template('admin_member_report.html', d=data)


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5055))
    # ৭ ডিসেম্বর: আসল হোস্টিংয়ে DEBUG=0 সেট করা থাকবে (Werkzeug debugger বন্ধ থাকবে, নিরাপত্তার জন্য
    # জরুরি) — এনভ ভ্যারিয়েবল সেট না থাকলে আগের মতোই debug চালু থাকবে, লোকাল টেস্টে কোনো পরিবর্তন নেই।
    debug_mode = os.environ.get('DEBUG', '1') != '0'
    # threaded=False: Service-এর sqlite3 কানেকশন এক থ্রেডের জন্য তৈরি, তাই টেস্ট সার্ভার একসাথে
    # একাধিক থ্রেডে রিকোয়েস্ট প্রসেস করলে "SQLite objects created in a thread..." এরর আসে।
    app.run(host='0.0.0.0', port=port, debug=debug_mode, threaded=False, use_reloader=False)
