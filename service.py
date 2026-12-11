"""কিনি সবাই: স্থায়ী সংরক্ষণ (SQLite) ও সদস্যের দৃশ্য (সংস্করণ ০.১)।
পদ্ধতি: প্রতিটি ঘটনা (যোগ, কেনা, ফেরত, দিন এগোনো, উত্তোলন, সেটিং বদল) একটা খাতায় যোগ হয়, কিছু মোছা হয় না।
সার্ভার বন্ধ হয়ে আবার চালু হলে খাতা থেকে ঘটনাগুলো পুনরায় চালিয়ে ইঞ্জিনের অবস্থা ফেরানো হয়, একই ফল আসে।
"""
import sqlite3, json, random
from datetime import datetime, date, timedelta
from decimal import Decimal as D
from engine import Engine
from settings import Settings
from sms import MockSmsGateway
from email_gateway import MockEmailGateway
from market import Market
from instore import InStore
from settlement import Settlement
from support import Support
from staff import Staff

RANKS = ['যাত্রা', 'পথিক', 'সন্ধানী', 'অভিযাত্রী', 'সাহসী', 'পথপ্রদর্শক', 'দিশারী', 'শিখরযাত্রী', 'আলোকিত', 'সূর্যোদয়']
KIND_BN = {'matching': 'টার্গেট কমিশন', 'reward': 'রিওয়ার্ড', 'referral': 'রেফার কমিশন', 'refer_matching': 'রেফার টার্গেট কমিশন',
           'straight': 'স্ট্রেট লাইন', 'gpsm': 'জিপিএসএম', 'level_gift': 'লেভেল উপহার', 'rank_gift': 'র‍্যাংক উপহার',
           'flush': 'দৈনিক সীমার বাড়তি', 'withdraw': 'উত্তোলন', 'supplier_referral': 'সাপ্লায়ার রেফারেল কমিশন'}

def _enc(v):
    if isinstance(v, D): return {'t': 'd', 'v': str(v)}
    return {'t': 'p', 'v': v}
def _dec(o): return D(o['v']) if o['t'] == 'd' else o['v']

class Service:
    def __init__(self, path=':memory:'):
        self.db = sqlite3.connect(path)
        self.db.execute('create table if not exists events(id integer primary key autoincrement, at text, kind text, data text)')
        self.settings = Settings()
        self.engine = None
        self.otp = {}                     # (mid, উদ্দেশ্য) -> {code, expires, verified}
        self.sms = MockSmsGateway()        # চুক্তি হলে sms.HttpSmsGateway(...) দিয়ে বদলাতে হবে
        self.email = MockEmailGateway()    # Gmail অ্যাপ-পাসওয়ার্ড পেলে email_gateway.SmtpEmailGateway(...) দিয়ে বদলাতে হবে
        self.admin_password_hash = None    # সেট থাকলে কোড/এনভায়রনমেন্টের ADMIN_PASSWORD-এর বদলে এটাই আসল পাসওয়ার্ড হিসেবে ব্যবহার হয়
        self.market = Market()
        self.instore = InStore()
        self.settlement = Settlement()
        self.rider_settlement = Settlement()   # দোকানের থেকে আলাদা, একই Settlement ক্লাস পুনর্ব্যবহার — রাইডারের দৈনিক নগদ-জমা
        self.support = Support()
        self.staff = Staff()       # মডারেটর/স্টাফ ব্যবস্থাপনা (১১ ডিসেম্বর)
        self.replaying = False
        for at, kind, data in self.db.execute('select at, kind, data from events order by id').fetchall():
            self.replaying = True
            self._apply(kind, json.loads(data))
        self.replaying = False

    def _eng(self):
        if self.engine is None:
            self.engine = Engine(self.settings.to_config())
        return self.engine

    def _apply(self, kind, d):
        e = self._eng()
        if kind == 'setting':
            now = datetime.fromisoformat(d['now'])
            if d['what'] == 'category': self.settings.set_category(d['key'], d['value'], d['by'], now, d.get('reason', ''))
            elif d['what'] == 'noreturn': self.settings.set_return_policy(d['key'], d['value'] == '1', d['by'], now, d.get('reason', ''))
            elif d['what'] == 'kind': self.settings.set_kind(d['key'], d['value'], d['by'], now, d.get('reason', ''))
            elif d['what'] == 'cancel': self.settings.set_cancel(d['key'], json.loads(d['value']), d['by'], now, d.get('reason', ''))
            elif d['what'] == 'lfee': self.settings.set_listing_fee(d['key'], d['value'], d['by'], now, d.get('reason', ''))
            elif d['what'] == 'adpkg':
                fee, days = json.loads(d['value'])
                self.settings.set_ad_package(int(d['key']), fee, days, d['by'], now, d.get('reason', ''))
            elif d['what'] == 'enabled': self.settings.set_enabled(d['key'], d['value'] == '1', d['by'], now, d.get('reason', ''))
            elif d['what'] == 'delivery_tiers':
                self.settings.set_delivery_tiers(json.loads(d['value']), d['by'], now, d.get('reason', ''))
            else: self.settings.set(d['key'], _dec(d['value']), d['by'], now, d.get('reason', ''))
            e.cfg = self.settings.to_config()
        elif kind == 'launch': self.settings.launch(datetime.fromisoformat(d['now']), d['by'])
        elif kind == 'join': e.join(d['mid'], d.get('referrer'), d.get('company', False),
                                     now=(datetime.fromisoformat(d['now']) if d.get('now') else None),
                                     din=d.get('din'), nid=d.get('nid'))
        elif kind == 'buy': e.buy(d['oid'], d['mid'], d['points'], datetime.fromisoformat(d['when']))
        elif kind == 'refund': e.refund(d['oid'], datetime.fromisoformat(d['now']))
        elif kind == 'advance':
            now = datetime.fromisoformat(d['now'])
            e.advance(now)
            self.market.expire_listings(now.date())
            self.market.expire_ads(now.date())
            self.instore.expire_overdue(self.settings, now)
            self.market.check_supplier_referral_progress(e, self.settings, now)
            self.settlement.close_days_before(self.instore.daily_commission, now.date())
            self.rider_settlement.close_days_before(self.market.daily_rider_due, now.date())
            self.market.reassign_overdue_deliveries(self.settings, now)
        elif kind == 'set_rider_duty':
            self.market.set_rider_duty(d['rid'], d['on_duty'])
        elif kind == 'settlement_submit_proof':
            self.settlement.submit_proof(d['shop'], d['day'], d['method'], d['amount'], d.get('trxid'),
                                          d.get('photo'), datetime.fromisoformat(d['now']))
        elif kind == 'settlement_match_statement':
            rows = json.loads(d['rows'])
            note = d.get('note') or 'স্বয়ংক্রিয় স্টেটমেন্ট মিলিয়ে পরিশোধ নিশ্চিত'
            self.settlement.match_statement(rows, lambda shop, amount, day: self.instore.mark_paid(
                shop, amount, date.fromisoformat(day), note=note))
        elif kind == 'rider_settlement_submit_proof':
            self.rider_settlement.submit_proof(d['rid'], d['day'], d['method'], d['amount'], d.get('trxid'),
                                                d.get('photo'), datetime.fromisoformat(d['now']))
        elif kind == 'rider_settlement_match_statement':
            rows = json.loads(d['rows'])

            def _rider_paid(rid, amount, day):
                self.market.notify_rider(rid, 'cash_settled',
                                          f'✅ নিশ্চিত হয়েছে — {day} তারিখের ৳{amount} জমা হিসাব মিলে গেছে।',
                                          date.fromisoformat(day))
            self.rider_settlement.match_statement(rows, _rider_paid)
        elif kind == 'support_user_msg':
            self.support.send_user_message(d['sender_type'], d['sender_id'], d['text'],
                                            datetime.fromisoformat(d['now']))
        elif kind == 'support_admin_msg':
            at = datetime.fromisoformat(d['now'])
            self.support.send_admin_reply(d['sender_type'], d['sender_id'], d['text'], at)
            # ২৯ নভেম্বর: অ্যাডমিন উত্তর দিলে সংশ্লিষ্ট সদস্য/দোকানদারের বেল-নোটিফিকেশনে জানানো হয় —
            # আগে এটা হতো না, নিজে থেকে চ্যাট পাতায় না গেলে বোঝার উপায় ছিল না।
            if d['sender_type'] == 'member':
                e.notify(d['sender_id'], 'support_reply', 'সাহায্য ও যোগাযোগে অ্যাডমিন তোমার বার্তার উত্তর দিয়েছে', at.date())
            elif d['sender_type'] == 'supplier':
                self.market.notify_supplier(d['sender_id'], 'support_reply', 'সাহায্য ও যোগাযোগে অ্যাডমিন তোমার বার্তার উত্তর দিয়েছে', at.date())
        elif kind == 'product_chat_customer_msg':
            at = datetime.fromisoformat(d['now'])
            self.market.customer_message_supplier(d['mid'], d['sid'], d['text'], at)
            self.market.notify_supplier(d['sid'], 'product_chat', 'একজন কাস্টমার তোমাকে প্রশ্ন পাঠিয়েছে', at.date())
        elif kind == 'product_chat_supplier_msg':
            at = datetime.fromisoformat(d['now'])
            self.market.supplier_reply_to_customer(d['sid'], d['mid'], d['text'], at)
            e.notify(d['mid'], 'product_chat', 'সরবরাহকারী তোমার প্রশ্নের উত্তর দিয়েছে', at.date())
        elif kind == 'instore_receipt':
            items = [dict(it, price=D(it['price'])) for it in json.loads(d['items'])]
            at = datetime.fromisoformat(d['now'])
            self.instore.record_receipt(d['id'], d['shop'], d['buyer'], items, d['total'], at)
            sup = self.market.suppliers.get(d['shop'])
            shop_name = sup.name if sup else d['shop']
            e.notify(d['buyer'], 'instore_receipt',
                     f'{shop_name}-এ কেনাকাটার নতুন রসিদ এসেছে — মোট ৳{d["total"]}', at.date(), link=d['id'])
        elif kind == 'delete_notification':
            e.delete_notification(d['nid'], d['mid'])
        elif kind == 'clear_notifications':
            e.clear_notifications(d['mid'])
        elif kind == 'save_address':
            e.save_address(d['mid'], d.get('label'), d.get('phone'), d.get('full'),
                            d.get('thana', ''), d.get('district', ''), d.get('lat'), d.get('lng'))
        elif kind == 'delete_address':
            e.delete_address(d['mid'], d['aid'])
        elif kind == 'mark_supplier_notification_read':
            self.market.mark_supplier_notification_read(d['nid'], d.get('sid'))
        elif kind == 'delete_supplier_notification':
            self.market.delete_supplier_notification(d['nid'], d['sid'])
        elif kind == 'clear_supplier_notifications':
            self.market.clear_supplier_notifications(d['sid'])
        elif kind == 'mark_rider_notification_read':
            self.market.mark_rider_notification_read(d['nid'], d.get('rid'))
        elif kind == 'delete_rider_notification':
            self.market.delete_rider_notification(d['nid'], d['rid'])
        elif kind == 'clear_rider_notifications':
            self.market.clear_rider_notifications(d['rid'])
        elif kind == 'create_delivery_order':
            self.market.create_delivery_order(e, self.settings, d['oid'], d['sid'], json.loads(d['items']),
                                               d['buyer_thana'], d['buyer_address'], D(d['km']),
                                               datetime.fromisoformat(d['now']), d.get('buyer'),
                                               d.get('buyer_name'), d.get('buyer_phone'))
        elif kind == 'mark_ready_for_pickup':
            self.market.mark_ready_for_pickup(e, d['oid'], d['otp'], datetime.fromisoformat(d['now']))
        elif kind == 'rider_pick_up':
            self.market.rider_pick_up(d['rid'], d['oid'], datetime.fromisoformat(d['now']))
        elif kind == 'confirm_delivery':
            self.market.confirm_delivery(d['rid'], d['oid'], d['otp_entered'], datetime.fromisoformat(d['now']))
        elif kind == 'admin_notify':
            at = datetime.fromisoformat(d['now'])
            audience, target = d['audience'], d.get('target')
            text = (d['text'] or '').strip()
            if not text:
                raise ValueError('বার্তা লিখতে হবে')
            if audience == 'all_members':
                for mid in list(e.m.keys()):
                    e.notify(mid, 'admin_broadcast', text, at.date())
            elif audience == 'all_suppliers':
                for sid in list(self.market.suppliers.keys()):
                    self.market.notify_supplier(sid, 'admin_broadcast', text, at.date())
            elif audience == 'member':
                if target not in e.m:
                    raise ValueError(f'"{target}" নামে কোনো সদস্য পাওয়া যায়নি')
                e.notify(target, 'admin_broadcast', text, at.date())
            elif audience == 'supplier':
                if target not in self.market.suppliers:
                    raise ValueError(f'"{target}" নামে কোনো দোকানদার পাওয়া যায়নি')
                self.market.notify_supplier(target, 'admin_broadcast', text, at.date())
            else:
                raise ValueError('audience ভুল — all_members/all_suppliers/member/supplier হতে হবে')
        elif kind == 'tin': e.set_tin(d['mid'], d['tin'])
        elif kind == 'add_account': e.add_account(d['mid'], d['account'], datetime.fromisoformat(d['now']))
        elif kind == 'withdraw': e.withdraw(d['mid'], d['amount'], date.fromisoformat(d['day']), d.get('account'), datetime.fromisoformat(d['now']) if d.get('now') else None, method=d.get('method', 'account'), shop=d.get('shop'), pickup_otp=d.get('pickup_otp'))
        elif kind == 'withdraw_paid': e.mark_paid(d['wid'], d['charge'], date.fromisoformat(d['day']))
        elif kind == 'withdraw_reject': e.reject_withdrawal(d['wid'], date.fromisoformat(d['day']), d.get('reason', ''))
        elif kind == 'withdraw_cash_shop_confirm':
            now_dt = datetime.fromisoformat(d['now'])
            sup = self.market.suppliers.get(d['shop'])
            if sup is None or sup.settlement_mode != 'topup':
                # দোকানটা মাঝখানে টপ-আপ মোড থেকে সরে গেলে — daily_due-এর owed ফ্লোরে বাড়তি ক্রেডিট হারিয়ে
                # যাবে, তাই নিরাপত্তার জন্য এখানেই আটকে দেওয়া (withdraw()-এও একই নিয়ম আছে অনুরোধের সময়)
                raise ValueError('এই দোকান এখন টপ-আপ মোডে নেই, ক্যাশ উইথড্র নিশ্চিত করা যাবে না')
            amount = e.confirm_cash_pickup(d['wid'], d['shop'], d['otp'], now_dt.date())
            bonus_pct = D(str(self.settings.val['cash_withdraw_shop_bonus_pct']))
            total_credit = (amount + (amount * bonus_pct / D(100))).quantize(D('0.01'))
            note = f'ক্যাশ উইথড্র সমন্বয় ({d["wid"]})'
            self.market.topup_add(d['shop'], total_credit, now_dt, note=note)
        elif kind == 'reactivate': e.reactivate(d['mid'], date.fromisoformat(d['day']))
        elif kind == 'preregister': e.preregister(d['mid'], d['name'], d.get('phone'), d.get('email'))
        elif kind == 'set_email': e.set_email(d['mid'], d.get('email'))
        elif kind == 'activate_registration': e.activate_registration(d['mid'], d['division'], d['district'], d['upazila'], d['thana'], d['address'], d.get('education'), d.get('nid'))
        elif kind == 'pass_training': e.pass_training(d['mid'])
        elif kind == 'request_otp':
            self.otp[(d['mid'], d['purpose'])] = dict(code=d['code'], expires=datetime.fromisoformat(d['expires']), verified=False)
        elif kind == 'verify_otp':
            rec = self.otp.get((d['mid'], d['purpose']))
            now = datetime.fromisoformat(d['now'])
            if rec is None or now > rec['expires'] or rec['code'] != d['code']:
                raise ValueError('ওটিপি মিলছে না বা মেয়াদ শেষ হয়ে গেছে')
            rec['verified'] = True
        elif kind == 'consume_otp':
            self.otp.pop((d['mid'], d['purpose']), None)
        elif kind == 'fraud_decision':
            e.record_fraud_decision(d['target'], d['decision'], d['by'], datetime.fromisoformat(d['now']), d.get('reason', ''))
        elif kind == 'moderator_add':
            self.staff.add(d['stid'], d['name'], d['phone'], d['password'], d.get('permissions'), email=d.get('email'))
        elif kind == 'moderator_set_email':
            self.staff.set_email(d['stid'], d.get('email'))
        elif kind == 'supplier_email_set':
            self.market.set_supplier_email(d['sid'], d.get('email'))
        elif kind == 'moderator_set_perms':
            self.staff.set_permissions(d['stid'], d.get('permissions'))
        elif kind == 'moderator_set_active':
            self.staff.set_active(d['stid'], d['active'])
        elif kind == 'register_supplier':
            self.market.register_supplier(d['sid'], d['name'], d.get('skind', 'individual'), d.get('nid'),
                                           d.get('trade_licence'), d.get('tin'), d.get('vat_reg'), d.get('account'),
                                           d.get('phone'), d.get('physical', False), d.get('commission_mode'),
                                           d.get('area'), d.get('map_link'),
                                           d.get('division'), d.get('district'), d.get('upazila'), d.get('thana'))
        elif kind == 'supplier_consent': self.market.give_consent(d['sid'])
        elif kind == 'approve_supplier': self.market.approve_supplier(d['sid'], d['by'], d.get('reason', ''))
        elif kind == 'apply_rider':
            self.market.apply_rider(e, d['rid'], d['name'], d['phone'], d['nid'], d['division'], d['district'],
                                     d['upazila'], d['thana'], d['present_address'], d['account'],
                                     d['guarantor_name'], d['guarantor_nid'], d['guarantor_phone'],
                                     d['shop_ref'], d['top_matcher_ref'], d.get('vehicle'), d.get('license_no'),
                                     d.get('nid_photo'), d.get('selfie_photo'), d.get('agreement_accepted', False))
        elif kind == 'approve_rider':
            self.market.approve_rider(d['rid'], d['by'], datetime.fromisoformat(d['now']).date(), d.get('reason', ''))
        elif kind == 'add_product':
            self.market.add_product(d['pid'], d['sid'], d['category'], d['name'], d['price'], self.settings,
                                     d.get('no_return'), d.get('capacity'), d.get('image'),
                                     d.get('weight_kg'), d.get('size', 'small'), d.get('cost_price'),
                                     created_at=(datetime.fromisoformat(d['now']) if d.get('now') else None))
        elif kind == 'set_product_cost_price':
            self.market.set_product_cost_price(d['pid'], d['sid'], d.get('cost_price'))
        elif kind == 'set_product_barcode':
            self.market.set_product_barcode(d['pid'], d['sid'], d.get('barcode'))
        elif kind == 'set_product_stock':
            self.market.set_product_stock(d['pid'], d['sid'], d.get('stock'), d.get('unit'),
                                           day=datetime.fromisoformat(d['now']).date() if d.get('now') else None)
        elif kind == 'consume_stock':
            self.market.consume_stock(json.loads(d['items']),
                                       day=datetime.fromisoformat(d['now']).date() if d.get('now') else None)
        elif kind == 'toggle_favorite':
            self.market.toggle_favorite(d['mid'], d['pid'])
        elif kind == 'set_product_cancel': self.market.set_product_cancel(d['pid'], json.loads(d['steps']), d['by'], d.get('reason', ''))
        elif kind == 'approve_product':
            self.market.approve_product(d['pid'], d['by'], d.get('reason', ''))
            # ৩ ডিসেম্বর: অনুমোদনের খবর দোকানদারের নোটিফিকেশন-ইনবক্সে — বারবার গিয়ে চেক করতে হবে না।
            p = self.market.products.get(d['pid'])
            if p is not None:
                at = datetime.fromisoformat(d['now'])
                self.market.notify_supplier(p.supplier, 'product_approved',
                                             f'তোমার "{p.name}" প্রোডাক্ট অনুমোদন হয়েছে — এখন কাস্টমাররা কিনতে পারবে।',
                                             at.date(), link=d['pid'])
        elif kind == 'set_product_price': self.market.set_price(d['pid'], d['price'], d['by'], d.get('reason', ''))
        elif kind == 'set_product_active': self.market.set_product_active(d['pid'], d['active'], d['by'], d.get('reason', ''))
        elif kind == 'set_supplier_type': self.market.set_supplier_type(d['sid'], d['supplier_type'], d['by'], d.get('reason', ''))
        elif kind == 'block_service_date': self.market.block_service_date(d['pid'], d['sid'], date.fromisoformat(d['date']))
        elif kind == 'unblock_service_date': self.market.unblock_service_date(d['pid'], d['sid'], date.fromisoformat(d['date']))
        elif kind == 'set_supplier_referrer': self.market.set_supplier_referrer(d['sid'], d['mid'], datetime.fromisoformat(d['now']))
        elif kind == 'set_product_image': self.market.set_product_image(d['pid'], d['image'], d['by'])
        elif kind == 'set_shop_photo': self.market.set_shop_photo(d['sid'], d['photo'], d['by'])
        elif kind == 'set_shop_video': self.market.set_shop_video(d['sid'], d['video'], d['by'])
        elif kind == 'request_price_change': self.market.request_price_change(d['rid'], d['pid'], d['new_price'], d['by'], d.get('reason', ''))
        elif kind == 'decide_price_change':
            self.market.decide_price_change(d['rid'], d['approve'], d['by'], d.get('reason', ''))
            # ৩ ডিসেম্বর: সিদ্ধান্তের খবর দোকানদারের নোটিফিকেশন-ইনবক্সে।
            req = self.market.price_requests.get(d['rid'])
            p = self.market.products.get(req['pid']) if req else None
            if p is not None:
                at = datetime.fromisoformat(d['now'])
                if d['approve']:
                    text = f'তোমার "{p.name}"-এর দাম বদলের অনুরোধ অনুমোদন হয়েছে — নতুন দাম ৳{p.price}।'
                else:
                    text = f'তোমার "{p.name}"-এর দাম বদলের অনুরোধ বাতিল হয়েছে।'
                    if req.get('decided_reason'):
                        text += f' কারণ: {req["decided_reason"]}'
                self.market.notify_supplier(p.supplier, 'price_request_decided', text, at.date(), link=req['pid'])
        elif kind == 'vat_challan': self.market.submit_vat_challan(d['sid'], date.fromisoformat(d['day']), d.get('note', ''))
        elif kind == 'set_price_tiers': self.market.set_price_tiers(d['pid'], [(t[0], t[1]) for t in d['tiers']])
        elif kind == 'margin_proposal_submit':
            self.market.submit_margin_proposal(d['id'], d['sid'], d['product'], d['brand'], d.get('margin_pct'),
                                                d.get('cost_price'), d.get('sale_price'), d.get('note', ''),
                                                now=datetime.fromisoformat(d['now']))
        elif kind == 'commission_proposal_submit':
            self.market.propose_commission_pct(d['sid'], d['pct'], d['by'], d.get('reason', ''),
                                                now=datetime.fromisoformat(d['now']))
        elif kind == 'commission_proposal_clear':
            self.market.clear_commission_proposal(d['sid'])
        elif kind == 'admin_password_set':
            self.admin_password_hash = d['password_hash']
        elif kind == 'admin_recovery_email_set':
            pass  # ১২ ডিসেম্বর: পুরনো ইভেন্ট-নাম, এখন set_email ব্যবহার হয় — পুরনো খাতা replay-এর জন্য রাখা হলো
        elif kind == 'market_order':
            self.market.place_order(e, self.settings, d['oid'], d['buyer'], d['pid'], d['qty'],
                                     datetime.fromisoformat(d['when']), d.get('address'),
                                     redeem_coins=d.get('redeem_coins'), sharer=d.get('sharer'))
            # ৩ ডিসেম্বর: নতুন অনলাইন অর্ডারের খবর দোকানদারের নোটিফিকেশন-ইনবক্সে (টাকা/কমিশনের হিসাব ছাড়া,
            # শুধু কী ঘটলো সেটুকু — টাকার হিসাব আলাদা "আমার হিসাব" পাতাতেই থাকে)।
            p = self.market.products.get(d['pid'])
            if p is not None:
                at = datetime.fromisoformat(d['when'])
                self.market.notify_supplier(p.supplier, 'order_new',
                                             f'নতুন অর্ডার এসেছে — {p.name}, পরিমাণ {d["qty"]}। প্রস্তুত করো।',
                                             at.date(), link=d['oid'])
        elif kind == 'coin_visit': self.market.visit_checkin(d['mid'], self.settings, datetime.fromisoformat(d['when']), e)
        elif kind == 'submit_review':
            self.market.submit_review(d['rid'], d['pid'], d['mid'], d['stars'], d.get('comment', ''), datetime.fromisoformat(d['now']), e, self.settings, photos=d.get('photos'))
        elif kind == 'edit_review':
            self.market.edit_review(d['rid'], d['mid'], d['stars'], d.get('comment', ''), datetime.fromisoformat(d['now']), photos=d.get('photos'))
        elif kind == 'delete_review':
            self.market.delete_review(d['rid'], d.get('mid'))
        elif kind == 'approve_review':
            self.market.approve_review(d['rid'])
        elif kind == 'reply_review':
            self.market.reply_review(d['rid'], d['sid'], d.get('text', ''), datetime.fromisoformat(d['now']))
        elif kind == 'browse_product':
            self.market.browse_product(d['pid'], d['mid'], d['seconds'], datetime.fromisoformat(d['now']), e, self.settings)
        elif kind == 'set_pickup_method': self.market.set_pickup_method(d['sid'], d['method'])
        elif kind == 'register_courier':
            self.market.register_courier(d['cid'], d['name'], d.get('trade_licence'), d.get('areas', ''),
                                          d.get('rate_note', ''), d.get('contact'), d.get('account'))
        elif kind == 'courier_consent': self.market.give_courier_consent(d['cid'])
        elif kind == 'approve_courier': self.market.approve_courier(d['cid'], d['by'], d.get('reason', ''))
        elif kind == 'set_primary_courier': self.market.set_primary_courier(d.get('cid'))
        elif kind == 'assign_courier': self.market.assign_courier(d['oid'], d.get('cid'))
        elif kind == 'mark_dispatched': self.market.mark_dispatched(d['oid'])
        elif kind == 'mark_ready': self.market.mark_ready(d['sid'], d['oid'])
        elif kind == 'mark_picked_up': self.market.mark_picked_up(d['sid'], d['oid'])
        elif kind == 'create_listing':
            self.market.create_listing(self.settings, d['lid'], d['category'], d['owner'], d['title'], d['fee'], datetime.fromisoformat(d['now']))
        elif kind == 'renew_listing':
            self.market.renew_listing(self.settings, d['lid'], d['fee'], datetime.fromisoformat(d['now']))
        elif kind == 'create_ad':
            self.market.create_ad(self.settings, d['aid'], d['pid'], d['package'], d['fee'],
                                   datetime.fromisoformat(d['now']), d.get('note', ''),
                                   images=d.get('images'), video=d.get('video'))
        elif kind == 'verify_ad_payment':
            self.market.verify_ad_payment(self.settings, d['aid'], datetime.fromisoformat(d['now']))
        elif kind == 'renew_ad':
            self.market.renew_ad(self.settings, d['aid'], d['fee'], datetime.fromisoformat(d['now']))
        elif kind == 'verify_ad_renewal':
            self.market.verify_ad_renewal(self.settings, d['aid'], datetime.fromisoformat(d['now']))
        elif kind == 'book_service':
            self.market.book_service(self.settings, d['oid'], d['buyer'], d['pid'], d['qty'], datetime.fromisoformat(d['when']),
                                      datetime.fromisoformat(d['start_at']), datetime.fromisoformat(d['end_at']) if d.get('end_at') else None)
            # ৩ ডিসেম্বর: নতুন বুকিংয়ের খবর দোকানদারের নোটিফিকেশন-ইনবক্সে।
            p = self.market.products.get(d['pid'])
            if p is not None:
                start_at = datetime.fromisoformat(d['start_at'])
                at = datetime.fromisoformat(d['when'])
                self.market.notify_supplier(p.supplier, 'booking_new',
                                             f'নতুন বুকিং এসেছে — {p.name}, তারিখ {start_at.strftime("%d %B, %Y")}।',
                                             at.date(), link=d['oid'])
        elif kind == 'cancel_booking':
            self.market.cancel_booking(d['oid'], self.settings, datetime.fromisoformat(d['now']))
        elif kind == 'confirm_booking':
            self.market.confirm_booking(e, self.settings, d['oid'], datetime.fromisoformat(d['now']))
        elif kind == 'market_refund':
            e.refund(d['oid'], datetime.fromisoformat(d['now']))
            self.market.on_refund(d['oid'])
        elif kind == 'supplier_paid':
            self.market.mark_supplier_paid(d['sid'], D(d['amount']), date.fromisoformat(d['day']), d.get('note', ''))
        elif kind == 'file_claim':
            self.market.file_claim(e, self.settings, d['cid'], d['oid'], d['reason'], d['photos'], datetime.fromisoformat(d['now']))
        elif kind == 'supplier_respond':
            self.market.supplier_respond(e, d['cid'], d['approve'], d.get('note', ''), datetime.fromisoformat(d['now']))
        elif kind == 'auto_approve_claim':
            self.market.auto_approve_if_overdue(e, self.settings, d['cid'], datetime.fromisoformat(d['now']))
        elif kind == 'appeal_claim':
            self.market.appeal(d['cid'], datetime.fromisoformat(d['now']))
        elif kind == 'admin_decide_claim':
            self.market.admin_decide(e, d['cid'], d['approve'], d.get('note', ''), d['by'], datetime.fromisoformat(d['now']))
        elif kind == 'finalize_claim':
            self.market.finalize_if_not_appealed(e, self.settings, d['cid'], datetime.fromisoformat(d['now']))
        elif kind == 'mark_notification_read':
            e.mark_notification_read(d['nid'], d.get('mid'))
        elif kind == 'instore_submit':
            self.instore.submit(e, self.settings, d['sid'], d['shop'], d['buyer'], d['category'], d['amount'],
                                 datetime.fromisoformat(d['now']), market=self.market)
        elif kind == 'instore_confirm':
            self.instore.confirm(self.market, e, self.settings, d['sid'], datetime.fromisoformat(d['now']))
        elif kind == 'instore_refund':
            self.instore.refund(e, self.market, d['sid'], datetime.fromisoformat(d['now']))
        elif kind == 'instore_paid':
            self.instore.mark_paid(d['shop'], D(d['amount']), date.fromisoformat(d['day']), d.get('note', ''))
        elif kind == 'set_settlement_mode':
            self.market.set_settlement_mode(d['sid'], d['mode'], self.settings)
        elif kind == 'topup_add':
            self.market.topup_add(d['sid'], D(d['amount']), datetime.fromisoformat(d['now']), d.get('note', ''))
        else: raise ValueError(kind)

    def do(self, kind, at, **d):
        """প্রথমে চালিয়ে দেখে; ভুল হলে খাতায় কিছু লেখা হয় না।"""
        self._apply(kind, d)
        if not self.replaying:
            self.db.execute('insert into events(at, kind, data) values(?,?,?)', (at.isoformat(), kind, json.dumps(d, default=str)))
            self.db.commit()

    # সুবিধাজনক নাম
    def join(self, at, mid, referrer=None, company=False, din=None, nid=None):
        self.do('join', at, mid=mid, referrer=referrer, company=company, now=at.isoformat(), din=din, nid=nid)
    def buy(self, at, oid, mid, points): self.do('buy', at, oid=oid, mid=mid, points=points, when=at.isoformat())
    def refund(self, at, oid): self.do('refund', at, oid=oid, now=at.isoformat())
    def advance(self, at): self.do('advance', at, now=at.isoformat())
    def set_tin(self, at, mid, tin): self.do('tin', at, mid=mid, tin=tin)
    def set_member_email(self, at, mid, email): self.do('set_email', at, mid=mid, email=email)
    # ---------- ওটিপি (বাস্তবে এসএমএস/ইমেইল পাঠানো এর বাইরে, ডেভেলপারের সংযোগ লাগবে) ----------
    def request_otp(self, at, mid, purpose):
        """purpose: 'withdraw' বা 'add_account'। কোড তৈরি করে পাঠায় — ইমেইল সেট থাকলে ইমেইলে,
        নাহলে ফোনে (এখন নকল/mock, টেস্ট মোড)।"""
        code = f'{random.randint(0, 999999):06d}'
        mins = int(self.settings.val.get('otp_expiry_minutes', 5))
        expires = (at + timedelta(minutes=mins)).isoformat()
        self.do('request_otp', at, mid=mid, purpose=purpose, code=code, expires=expires)
        reg = self._eng().m[mid].reg
        email = reg.get('email') if reg else None
        phone = reg.get('phone') if reg else None
        if email:
            self.email.send(email, 'কিনি সবাই: যাচাই কোড', f'আপনার যাচাই কোড {code} ({mins} মিনিট পর্যন্ত কার্যকর)')
        elif phone:
            self.sms.send(phone, f'কিনি সবাই: আপনার যাচাই কোড {code} ({mins} মিনিট পর্যন্ত কার্যকর)')
        return code
    def verify_otp(self, at, mid, purpose, code):
        self.do('verify_otp', at, mid=mid, purpose=purpose, code=code, now=at.isoformat())

    def request_supplier_otp(self, at, sid, purpose):
        """সরবরাহকারী/দোকানের ফোনে ওটিপি পাঠায় (যেমন কমিশন % বসানোর আগে সম্মতি যাচাই)। একই ওটিপি-খাতা
        ব্যবহার করে, শুধু চাবি হিসেবে mid-এর জায়গায় sid বসে — তাই request_otp/verify_otp-এর সাথে একই প্যাটার্ন।"""
        code = f'{random.randint(0, 999999):06d}'
        mins = int(self.settings.val.get('otp_expiry_minutes', 5))
        expires = (at + timedelta(minutes=mins)).isoformat()
        self.do('request_otp', at, mid=sid, purpose=purpose, code=code, expires=expires)
        sup = self.market.suppliers[sid]
        if sup.email:
            self.email.send(sup.email, 'কিনি সবাই: যাচাই কোড', f'আপনার যাচাই কোড {code} ({mins} মিনিট পর্যন্ত কার্যকর)')
        elif sup.phone:
            self.sms.send(sup.phone, f'কিনি সবাই: আপনার যাচাই কোড {code} ({mins} মিনিট পর্যন্ত কার্যকর)')
        return code

    def verify_supplier_otp(self, at, sid, purpose, code):
        self.do('verify_otp', at, mid=sid, purpose=purpose, code=code, now=at.isoformat())

    def set_supplier_email(self, at, sid, email):
        self.do('supplier_email_set', at, sid=sid, email=email)

    # ---------- মডারেটর/স্টাফ ব্যবস্থাপনা (১১ ডিসেম্বর) ----------
    def add_moderator(self, at, stid, name, phone, password, permissions=None, email=None):
        """শুধু অ্যাডমিন নতুন মডারেটর যোগ করতে পারে, নির্দিষ্ট ডিপার্টমেন্টের অ্যাক্সেস-সহ।"""
        self.do('moderator_add', at, stid=stid, name=name, phone=phone, password=password,
                 permissions=sorted(permissions) if permissions else None, email=email)

    def set_moderator_email(self, at, stid, email):
        self.do('moderator_set_email', at, stid=stid, email=email)

    def set_moderator_permissions(self, at, stid, permissions):
        self.do('moderator_set_perms', at, stid=stid, permissions=sorted(permissions) if permissions else None)

    def set_moderator_active(self, at, stid, active):
        self.do('moderator_set_active', at, stid=stid, active=bool(active))

    def request_staff_otp(self, at, stid, purpose):
        """মডারেটরের ফোনে লগইন-ওটিপি পাঠায় — request_supplier_otp-এর মতোই প্যাটার্ন, শুধু
        চাবি হিসেবে stid বসে, একই otp-খাতা ব্যবহার করে।"""
        mo = self.staff.moderators.get(stid)
        if mo is None:
            raise ValueError('এই স্টাফ আইডি পাওয়া যায়নি')
        code = f'{random.randint(0, 999999):06d}'
        mins = int(self.settings.val.get('otp_expiry_minutes', 5))
        expires = (at + timedelta(minutes=mins)).isoformat()
        self.do('request_otp', at, mid=stid, purpose=purpose, code=code, expires=expires)
        if mo.email:
            self.email.send(mo.email, 'কিনি সবাই: স্টাফ লগইন যাচাই কোড',
                             f'আপনার স্টাফ লগইন যাচাই কোড {code} ({mins} মিনিট পর্যন্ত কার্যকর)')
        elif mo.phone:
            self.sms.send(mo.phone, f'কিনি সবাই: আপনার স্টাফ লগইন যাচাই কোড {code} ({mins} মিনিট পর্যন্ত কার্যকর)')
        return code

    def verify_staff_otp(self, at, stid, purpose, code):
        self.do('verify_otp', at, mid=stid, purpose=purpose, code=code, now=at.isoformat())

    # ---------- অ্যাডমিনের নিজের পাসওয়ার্ড (১২ ডিসেম্বর) ----------
    # রিকভারি-ইমেইল আলাদা কিছু না — অ্যাডমিন (BABU)-ও একজন member, তাই তার reg.email-ই ব্যবহার হয়,
    # সাধারণ সদস্যের মতোই (request_otp/set_member_email পুনর্ব্যবহার করে)।
    def set_admin_password(self, at, password_hash, by):
        self.do('admin_password_set', at, password_hash=password_hash, by=by)

    def request_admin_otp(self, at, admin_mid, purpose):
        """অ্যাডমিনের নিজের (পাসওয়ার্ড বদল/ভুলে গেলে রিসেট) ওটিপি — request_otp-ই পুনর্ব্যবহার করে,
        তাই BABU-র reg.email সেট থাকলে সেখানে, নাহলে ফোনে (টেস্ট মোড) যায়।"""
        return self.request_otp(at, admin_mid, purpose)

    def verify_admin_otp(self, at, admin_mid, purpose, code):
        self.verify_otp(at, admin_mid, purpose, code)

    def finalize_admin_password(self, at, admin_mid, password_hash, purpose, by):
        """ওটিপি যাচাই হয়ে থাকলেই (verify_admin_otp আগে সফল হলে) নতুন পাসওয়ার্ড-হ্যাশ বসে, নাহলে আটকায়।"""
        if not self._otp_cleared(at, admin_mid, purpose):
            raise ValueError('ওটিপি যাচাই ছাড়া পাসওয়ার্ড বদলানো যাবে না')
        self.set_admin_password(at, password_hash, by)
        self.do('consume_otp', at, mid=admin_mid, purpose=purpose)

    def set_supplier_commission_pct(self, at, sid, pct, by, reason=''):
        """ফিজিক্যাল/ইন-পার্সন দোকানের নিজস্ব কমিশন % — আগে request_supplier_otp('commission_pct') দিয়ে
        কোড পাঠিয়ে, দোকানি কোডটা ফোনে পড়ে শোনানোর পর verify_supplier_otp দিয়ে যাচাই করা থাকতে হবে,
        তবেই % বসবে (দোকানির সম্মতির প্রমাণ)।"""
        if not self._otp_cleared(at, sid, 'commission_pct'):
            raise ValueError('কমিশন % বসানোর আগে দোকানির ফোনে পাঠানো ওটিপি যাচাই করতে হবে')
        self.set_category(at, sid, pct, by, reason)
        self.do('consume_otp', at, mid=sid, purpose='commission_pct')
        self.do('commission_proposal_clear', at, sid=sid)

    def propose_commission_pct(self, at, sid, pct, by, reason=''):
        """১১ ডিসেম্বর: মডারেটর শুধু প্রস্তাব জমা দিতে পারে, সরাসরি % বসাতে পারে না — অ্যাডমিন নিজে
        ওটিপি দিয়ে set_supplier_commission_pct দিয়ে চূড়ান্ত করলেই আসলে কার্যকর হয়।"""
        self.do('commission_proposal_submit', at, sid=sid, pct=str(pct), by=by, reason=reason, now=at.isoformat())

    def submit_margin_proposal(self, at, id, sid, product, brand, margin_pct=None, cost_price=None,
                                sale_price=None, note=''):
        """দোকানদার/সার্ভিস-হোল্ডার জানায় এই প্রোডাক্ট/ব্র্যান্ডে তার মার্জিন কত% (সরাসরি অথবা
        ক্রয়মূল্য+বিক্রয়মূল্য দিয়ে, সিস্টেম নিজেই হিসাব করে)। শুধু তথ্য — সরাসরি কোনো কমিশন বসায় না।"""
        self.do('margin_proposal_submit', at, id=id, sid=sid, product=product, brand=brand,
                 margin_pct=str(margin_pct) if margin_pct is not None else None,
                 cost_price=str(cost_price) if cost_price is not None else None,
                 sale_price=str(sale_price) if sale_price is not None else None,
                 note=note, now=at.isoformat())

    def settlement_submit_proof(self, at, shop, day, method, amount, trxid=None, photo=None):
        """দোকানদার আগের দিনের বকেয়া কমিশন বিকাশ/নগদ/ব্যাংকে পাঠিয়ে প্রমাণ (ট্রানজেকশন নম্বর ও/অথবা
        স্ক্রিনশট) জমা দেয়। অ্যাডমিনের আসল স্টেটমেন্টের সাথে না মেলা পর্যন্ত এটা 'proof_submitted' থাকে।"""
        self.do('settlement_submit_proof', at, shop=shop, day=day, method=method, amount=str(amount),
                 trxid=trxid, photo=photo, now=at.isoformat())

    def settlement_match_statement(self, at, rows, note=''):
        """অ্যাডমিন আসল দিনের বিকাশ/নগদ/ব্যাংক স্টেটমেন্ট (rows: [{'trxid','amount'}, ...]) আপলোড করলে,
        প্রতিটা জমা দেওয়া প্রমাণের সাথে স্বয়ংক্রিয়ভাবে মিলিয়ে দেখে — মিললে instore.mark_paid() ডাকা হয়।"""
        self.do('settlement_match_statement', at, rows=json.dumps(rows, default=str), note=note)
        return self.settlement.last_results

    # ---------- রাইডারের দৈনিক নগদ-জমার হিসাব মেলানো (শপের মতোই Settlement পুনর্ব্যবহার, আলাদা instance) ----------
    def rider_settlement_submit_proof(self, at, rid, day, method, amount, trxid=None, photo=None):
        """রাইডার আগের দিন ডেলিভারিতে কালেক্ট করা নগদের মধ্যে কোম্পানির ভাগ বিকাশ/নগদ/ব্যাংকে পাঠিয়ে
        প্রমাণ জমা দেয় — শপের settlement_submit_proof()-এর হুবহু একই নিয়ম।"""
        self.do('rider_settlement_submit_proof', at, rid=rid, day=day, method=method, amount=str(amount),
                 trxid=trxid, photo=photo, now=at.isoformat())

    def rider_settlement_match_statement(self, at, rows, note=''):
        """অ্যাডমিন আসল স্টেটমেন্ট আপলোড করলে রাইডারদের প্রমাণের সাথে মিলিয়ে দেখে — মিললে রাইডারকে
        '✅ নিশ্চিত হয়েছে' নোটিফিকেশন যায়।"""
        self.do('rider_settlement_match_statement', at, rows=json.dumps(rows, default=str), note=note)
        return self.rider_settlement.last_results

    def rider_settlement_due_list(self, rid):
        return self.rider_settlement.due_list(rid)

    def rider_settlement_all_due_list(self):
        return self.rider_settlement.all_due_list()

    def support_send_user_message(self, at, sender_type, sender_id, text):
        """সদস্য/কাস্টমার (sender_type='member') বা দোকানদার (sender_type='supplier') অ্যাডমিনকে চ্যাটে বার্তা পাঠায়।"""
        self.do('support_user_msg', at, sender_type=sender_type, sender_id=sender_id, text=text, now=at.isoformat())

    def support_send_admin_reply(self, at, sender_type, sender_id, text):
        self.do('support_admin_msg', at, sender_type=sender_type, sender_id=sender_id, text=text, now=at.isoformat())

    # --- কাস্টমার-সাপ্লায়ার সরাসরি চ্যাট (৩ ডিসেম্বর) ---
    def customer_message_supplier(self, at, mid, sid, text):
        self.do('product_chat_customer_msg', at, mid=mid, sid=sid, text=text, now=at.isoformat())

    def supplier_reply_to_customer(self, at, sid, mid, text):
        self.do('product_chat_supplier_msg', at, mid=mid, sid=sid, text=text, now=at.isoformat())

    def chat_thread(self, mid, sid):
        return self.market.chat_thread(mid, sid)

    def supplier_chat_threads(self, sid):
        return self.market.supplier_chat_threads(sid)

    def customer_chat_threads(self, mid):
        return self.market.customer_chat_threads(mid)

    def all_product_chats(self):
        return self.market.all_product_chats()

    def instore_record_receipt(self, at, id, shop, buyer, items, total):
        """দোকানে বিক্রির পুরো ঝুড়ির রসিদ — items: [{'product','name','qty','price'}, ...]।
        কাস্টমারের জন্য একটা নোটিফিকেশনও তৈরি হয় (নতুন রসিদ এসেছে, বেল আইকনে দেখাবে)।"""
        self.do('instore_receipt', at, id=id, shop=shop, buyer=buyer,
                 items=json.dumps(items, default=str), total=str(total), now=at.isoformat())

    def instore_receipts_for(self, buyer):
        return self.instore.receipts_for(buyer)

    def instore_receipt_get(self, id):
        return self.instore.receipt_get(id)

    def notifications_unread_count(self, mid):
        return len(self._eng().notifications_for(mid, unread_only=True))

    def delete_notification(self, at, nid, mid):
        self.do('delete_notification', at, nid=nid, mid=mid)

    def clear_notifications(self, at, mid):
        self.do('clear_notifications', at, mid=mid)

    # --- সেভ করা ডেলিভারি ঠিকানা (৩ ডিসেম্বর) ---
    def save_address(self, at, mid, label, phone, full, thana='', district='', lat=None, lng=None):
        self.do('save_address', at, mid=mid, label=label, phone=phone, full=full,
                 thana=thana, district=district, lat=lat, lng=lng)

    def addresses_for(self, mid):
        return self._eng().addresses_for(mid)

    def delete_address(self, at, mid, aid):
        self.do('delete_address', at, mid=mid, aid=aid)

    # --- দোকানদারের নোটিফিকেশন ---
    def supplier_notifications(self, sid, unread_only=False):
        return self.market.supplier_notifications_for(sid, unread_only=unread_only)

    def supplier_notifications_unread_count(self, sid):
        return len(self.market.supplier_notifications_for(sid, unread_only=True))

    def mark_supplier_notification_read(self, at, nid, sid=None):
        self.do('mark_supplier_notification_read', at, nid=nid, sid=sid)

    def delete_supplier_notification(self, at, nid, sid):
        self.do('delete_supplier_notification', at, nid=nid, sid=sid)

    def clear_supplier_notifications(self, at, sid):
        self.do('clear_supplier_notifications', at, sid=sid)

    # --- অ্যাডমিনের ঘোষণা/নোটিশ (কাস্টমার/সাপ্লায়ারের নোটিফিকেশন বারে পাঠানো) ---
    def admin_notify(self, at, audience, text, target=None):
        """audience: 'all_members' | 'all_suppliers' | 'member' | 'supplier' (পরেরটা দুটোর জন্য target আইডি লাগবে)।"""
        self.do('admin_notify', at, audience=audience, text=text, target=target, now=at.isoformat())

    def support_thread(self, sender_type, sender_id):
        return self.support.thread_for(sender_type, sender_id)

    def support_all_threads(self):
        return self.support.all_threads()

    def support_pending_reply_count(self):
        """যেসব থ্রেডে শেষ বার্তাটা ব্যবহারকারীর — অ্যাডমিনের উত্তরের অপেক্ষায়, এখনো উত্তর দেওয়া হয়নি।"""
        return self.support.pending_reply_count()

    def support_pending_reply_count(self):
        return self.support.pending_reply_count()

    def _otp_cleared(self, at, mid, purpose):
        rec = self.otp.get((mid, purpose))
        return rec is not None and rec['verified'] and at <= rec['expires']

    def add_account(self, at, mid, account):
        if self.settings.val.get('new_account_otp'):
            if not self._otp_cleared(at, mid, 'add_account'):
                raise ValueError('নতুন হিসাব যোগ করার আগে ওটিপি যাচাই লাগবে')
        self.do('add_account', at, mid=mid, account=account, now=at.isoformat())
        if self.settings.val.get('new_account_otp'):
            self.do('consume_otp', at, mid=mid, purpose='add_account')   # একবার ব্যবহারের পর ওটিপি শেষ (পুনরায় খুললেও একই থাকে)
    def withdraw(self, at, mid, amount, account=None, method='account', shop=None):
        """method: 'account' (বিকাশ/ব্যাংক) | 'cash_office' | 'cash_shop' (shop=sid লাগবে)।
        cash_shop হলে একটা পিকআপ-ওটিপি তৈরি হয়ে withdrawals[wid]['pickup_otp']-এ থাকে — মেম্বারকে সেটা দেখাতে হবে,
        দোকানে গিয়ে দেখালে দোকানদার confirm_cash_shop_withdraw() দিয়ে যাচাই করে ক্যাশ দেবে।
        cash_shop শুধু 'topup' মোডের দোকানের জন্য — কারণ সেখানেই পয়েন্ট-ক্রেডিট কোনো টাকা না হারিয়ে পুরোপুরি
        জমা হয়; 'daily_due' দোকানের বকেয়া শূন্য/কম থাকলে mark_paid()-এর ফ্লোরে বাড়তি ক্রেডিট হারিয়ে যেত।"""
        if method == 'cash_shop':
            sup = self.market.suppliers.get(shop)
            if sup is None or sup.settlement_mode != 'topup':
                raise ValueError('এই দোকান থেকে এখন ক্যাশ উইথড্র করা যাবে না (শুধু টপ-আপ মোডের দোকান থেকে যায়)')
        if self.settings.val.get('withdraw_otp'):
            if not self._otp_cleared(at, mid, 'withdraw'):
                raise ValueError('তোলার আগে ওটিপি যাচাই লাগবে')
        pickup_otp = f'{random.randint(0, 9999):04d}' if method == 'cash_shop' else None
        self.do('withdraw', at, mid=mid, amount=str(amount), day=at.date().isoformat(), account=account,
                now=at.isoformat(), method=method, shop=shop, pickup_otp=pickup_otp)
        if self.settings.val.get('withdraw_otp'):
            self.do('consume_otp', at, mid=mid, purpose='withdraw')      # একবার ব্যবহারের পর ওটিপি শেষ (পুনরায় খুললেও একই থাকে)
        return f'W{len(self._eng().withdrawals)}'
    def pay_withdrawal(self, at, wid, charge, by=None):
        self.do('withdraw_paid', at, wid=wid, charge=str(charge), day=at.date().isoformat(), by=by)
    def reject_withdrawal(self, at, wid, reason='', by=None):
        self.do('withdraw_reject', at, wid=wid, reason=reason, day=at.date().isoformat(), by=by)
    def confirm_cash_shop_withdraw(self, at, shop, mid, otp_entered):
        """দোকানদার মেম্বারের আইডি + সে দেখানো ওটিপি দিয়ে — তার দোকানের নামে থাকা পেন্ডিং ক্যাশ-উইথড্র খুঁজে পরিশোধ করে।"""
        e = self._eng()
        match = next((w for w in e.withdrawals.values() if w['method'] == 'cash_shop' and w['shop'] == shop
                      and w['member'] == mid and w['status'] == 'pending' and w['pickup_otp'] == otp_entered), None)
        if match is None:
            raise ValueError('মেলেনি — মেম্বার আইডি বা ওটিপি ঠিক আছে কিনা দেখো')
        self.do('withdraw_cash_shop_confirm', at, wid=match['id'], shop=shop, otp=otp_entered, now=at.isoformat())
        return match['amount']
    def apply_reactivate(self, at, mid):
        """ব্লকড আইডি পুনরায় চালু করার আবেদন — ব্লক হওয়ার পর থেকে ক্যাচ-আপ-ক্যাপ পয়েন্ট (cfg.catchup_cap())
        কেনা-কনফার্ম না থাকলে আবেদন গ্রহণ হবে না, ঠিক কত পয়েন্ট কম আছে সেটা জানিয়ে দেয়।"""
        e = self._eng()
        today = at.date()
        if e.status(mid, today) != 'blocked':
            raise ValueError('তোমার আইডি এখন ব্লকড নয়, আবেদনের দরকার নেই')
        wp = e.week_progress(mid, today)
        if wp is not None and wp['gap'] > 0:
            raise ValueError(f"এখনো {wp['gap']} পয়েন্টের কেনাকাটা কম আছে (দরকার {wp['required']} পয়েন্টের, করা হয়েছে {wp['bought']} পয়েন্টের) — আগে কেনাকাটা করে নাও")
        self.do('reactivate', at, mid=mid, day=today.isoformat())
    # ---------- সরবরাহকারী ও মার্কেটপ্লেস ----------
    def register_supplier(self, at, sid, name, kind='individual', nid=None, trade_licence=None,
                           tin=None, vat_reg=None, account=None, phone=None, physical=False,
                           commission_mode=None, area=None, map_link=None,
                           division=None, district=None, upazila=None, thana=None):
        self.do('register_supplier', at, sid=sid, name=name, skind=kind, nid=nid,
                 trade_licence=trade_licence, tin=tin, vat_reg=vat_reg, account=account, phone=phone,
                 physical=physical, commission_mode=commission_mode, area=area, map_link=map_link,
                 division=division, district=district, upazila=upazila, thana=thana)

    def give_supplier_consent(self, at, sid): self.do('supplier_consent', at, sid=sid)

    def approve_supplier(self, at, sid, by, reason=''):
        self.do('approve_supplier', at, sid=sid, by=by, reason=reason)

    # ---------- স্থানীয় ডেলিভারি রাইডার ----------
    def apply_rider(self, at, rid, name, phone, nid, division, district, upazila, thana, present_address,
                     account, guarantor_name, guarantor_nid, guarantor_phone, shop_ref, top_matcher_ref,
                     vehicle=None, license_no=None, nid_photo=None, selfie_photo=None, agreement_accepted=False):
        self.do('apply_rider', at, rid=rid, name=name, phone=phone, nid=nid, division=division, district=district,
                 upazila=upazila, thana=thana, present_address=present_address, account=account,
                 guarantor_name=guarantor_name, guarantor_nid=guarantor_nid, guarantor_phone=guarantor_phone,
                 shop_ref=shop_ref, top_matcher_ref=top_matcher_ref, vehicle=vehicle, license_no=license_no,
                 nid_photo=nid_photo, selfie_photo=selfie_photo, agreement_accepted=agreement_accepted)

    def approve_rider(self, at, rid, by, reason=''):
        self.do('approve_rider', at, rid=rid, by=by, reason=reason, now=at.isoformat())

    def set_rider_duty(self, at, rid, on_duty):
        self.do('set_rider_duty', at, rid=rid, on_duty=bool(on_duty))

    def riders(self): return self.market.riders

    def rider_notifications(self, rid, unread_only=False):
        return self.market.rider_notifications_for(rid, unread_only=unread_only)

    def rider_notifications_unread_count(self, rid):
        return len(self.market.rider_notifications_for(rid, unread_only=True))

    def mark_rider_notification_read(self, at, nid, rid=None):
        self.do('mark_rider_notification_read', at, nid=nid, rid=rid)

    def delete_rider_notification(self, at, nid, rid):
        self.do('delete_rider_notification', at, nid=nid, rid=rid)

    def clear_rider_notifications(self, at, rid):
        self.do('clear_rider_notifications', at, rid=rid)

    def add_product(self, at, pid, sid, category, name, price, no_return=None, capacity=None, image=None,
                     weight_kg=None, size='small', cost_price=None):
        self.do('add_product', at, pid=pid, sid=sid, category=category, name=name, price=str(price),
                 no_return=no_return, capacity=capacity, image=image,
                 weight_kg=(str(weight_kg) if weight_kg is not None else None), size=size,
                 cost_price=(str(cost_price) if cost_price not in (None, '') else None), now=at.isoformat())

    def set_product_cost_price(self, at, pid, sid, cost_price):
        self.do('set_product_cost_price', at, pid=pid, sid=sid,
                 cost_price=(str(cost_price) if cost_price not in (None, '') else None))

    def set_product_barcode(self, at, pid, sid, barcode):
        self.do('set_product_barcode', at, pid=pid, sid=sid, barcode=(barcode or None))

    def find_product_by_barcode(self, sid, barcode):
        return self.market.find_product_by_barcode(sid, barcode)

    def set_product_stock(self, at, pid, sid, stock, unit=None):
        self.do('set_product_stock', at, pid=pid, sid=sid,
                 stock=(str(stock) if stock not in (None, '') else None), unit=unit, now=at.isoformat())

    def consume_stock(self, at, items):
        """items: [(pid, qty), ...]"""
        self.do('consume_stock', at, items=json.dumps(list(items)), now=at.isoformat())

    def toggle_favorite(self, at, mid, pid):
        self.do('toggle_favorite', at, mid=mid, pid=pid)
        return pid in self.market.favorites.get(mid, set())

    def favorites_for(self, mid):
        return self.market.favorites_for(mid)

    def record_view(self, mid, pid):
        """সাম্প্রতিক-দেখা প্রোডাক্ট তালিকায় যোগ — ইভেন্ট-সোর্স করা হয় না (ইচ্ছাকৃতভাবে, ৩ ডিসেম্বর)।"""
        self.market.record_view(mid, pid)

    def recently_viewed_for(self, mid):
        return self.market.recently_viewed_for(mid)

    # ---------- কার্ট — ইভেন্ট-সোর্স করা হয় না (ইচ্ছাকৃতভাবে, ৩ ডিসেম্বর) ----------
    def add_to_cart(self, mid, pid, qty=1):
        self.market.add_to_cart(mid, pid, qty)

    def update_cart_qty(self, mid, pid, qty):
        self.market.update_cart_qty(mid, pid, qty)

    def remove_from_cart(self, mid, pid):
        self.market.remove_from_cart(mid, pid)

    def clear_cart(self, mid):
        self.market.clear_cart(mid)

    def cart_for(self, mid):
        return self.market.cart_for(mid)

    def cart_count(self, mid):
        return self.market.cart_count(mid)

    def set_product_cancel(self, at, pid, steps, by, reason=''):
        self.do('set_product_cancel', at, pid=pid, steps=json.dumps([[int(h), str(p)] for h, p in steps]),
                 by=by, reason=reason)

    def booked_qty_overlapping(self, pid, start_at, end_at, exclude_oid=None):
        return self.market.booked_qty_overlapping(pid, start_at, end_at, exclude_oid=exclude_oid)

    def block_service_date(self, at, pid, sid, d):
        """সরবরাহকারী (হোটেল/কোর্স) নিজের d তারিখটা ব্লক করে — ওয়াক-ইন/অন্য চ্যানেলে ভরে গেলে।"""
        self.do('block_service_date', at, pid=pid, sid=sid, date=d.isoformat())

    def unblock_service_date(self, at, pid, sid, d):
        self.do('unblock_service_date', at, pid=pid, sid=sid, date=d.isoformat())

    def bookings_for_product(self, pid):
        return self.market.bookings_for_product(pid)

    def approve_product(self, at, pid, by, reason=''):
        """নতুন প্রোডাক্ট পেন্ডিং অবস্থায় থাকে — এই অনুমোদনের আগে কেউ কিনতে পারে না। বাধ্যতামূলক, কোনো সুইচ নেই।"""
        self.do('approve_product', at, pid=pid, by=by, reason=reason, now=at.isoformat())

    def set_product_price(self, at, pid, price, by, reason=''):
        """অ্যাডমিন সরাসরি প্রোডাক্টের দাম বসায়/বদলায় (যেমন সরবরাহকারীর সাথে আলাদা রেট চুক্তি হলে)।"""
        self.do('set_product_price', at, pid=pid, price=str(price), by=by, reason=reason)

    def set_product_active(self, at, pid, active, by, reason=''):
        """প্রোডাক্ট বিক্রির জন্য খোলা/বন্ধ করা — সরবরাহকারী নিজেই করতে পারে, অ্যাডমিন অনুমোদন লাগে না।"""
        self.do('set_product_active', at, pid=pid, active=bool(active), by=by, reason=reason)

    def set_supplier_type(self, at, sid, supplier_type, by, reason=''):
        """অ্যাডমিন সরবরাহকারীকে 'রিটেইল' বা 'হোলসেলার' ঠিক করে দেয় (কাগজ/ব্যবসার আকার দেখে)।"""
        self.do('set_supplier_type', at, sid=sid, supplier_type=supplier_type, by=by, reason=reason)

    def set_supplier_referrer(self, at, sid, mid):
        """টিম মেম্বার (mid) এলাকায় গিয়ে এই সাপ্লায়ারকে (sid) রেজিস্টার করিয়েছে — আজ থেকে
        "সাপ্লায়ার রেফারেল কমিশন" হিসাব শুরু হবে।"""
        self.do('set_supplier_referrer', at, sid=sid, mid=mid, now=at.isoformat())

    def set_product_image(self, at, pid, image, by):
        """প্রোডাক্টের ছবি বসানো/বদলানো — সরবরাহকারী নিজেই যেকোনো সময় করতে পারে।"""
        self.do('set_product_image', at, pid=pid, image=image, by=by)

    def set_shop_photo(self, at, sid, photo, by):
        """দোকানের নিজের পরিচিতি-ছবি বসানো/বদলানো — সরবরাহকারী নিজেই যেকোনো সময় করতে পারে।"""
        self.do('set_shop_photo', at, sid=sid, photo=photo, by=by)

    def set_shop_video(self, at, sid, video, by):
        """দোকানের নিজের পরিচিতি-ভিডিও বসানো/বদলানো — সরবরাহকারী নিজেই যেকোনো সময় করতে পারে।"""
        self.do('set_shop_video', at, sid=sid, video=video, by=by)

    def request_price_change(self, at, rid, pid, new_price, by, reason=''):
        """সরবরাহকারী দাম বদলের অনুরোধ পাঠায় — অ্যাডমিন অনুমোদন না দেওয়া পর্যন্ত আসল দাম বদলায় না।"""
        self.do('request_price_change', at, rid=rid, pid=pid, new_price=str(new_price), by=by, reason=reason)

    def decide_price_change(self, at, rid, approve, by, reason=''):
        """অ্যাডমিন দাম বদলের অনুরোধ অনুমোদন/বাতিল করে।"""
        self.do('decide_price_change', at, rid=rid, approve=bool(approve), by=by, reason=reason, now=at.isoformat())

    def price_requests_pending(self):
        return [r for r in self.market.price_requests.values() if r['status'] == 'pending']

    def submit_vat_challan(self, at, sid, note=''):
        """সাপ্লায়ার এই সপ্তাহের VAT চালান জমা দিলে ডাকবেন। hold_payout_without_challan সুইচ চালু থাকলে,
        না দিলে ওই সপ্তাহের পুরো পাওনা আটকে থাকে।"""
        self.do('vat_challan', at, sid=sid, day=at.date().isoformat(), note=note)

    def vat_challan_ok(self, sid, as_of_day):
        return self.market.challan_ok(sid, as_of_day)

    def set_price_tiers(self, at, pid, tiers):
        """tiers: [(ন্যূনতম পরিমাণ, প্রতি পিস দাম), ...] — পাইকারি দামের ধাপ।"""
        self.do('set_price_tiers', at, pid=pid, tiers=[[q, str(pr)] for q, pr in tiers])

    def market_order(self, at, oid, buyer, pid, qty=1, address=None, redeem_coins=0, sharer=None):
        """redeem_coins (ঐচ্ছিক, টাকায়): এই অর্ডারে কয়েন দিয়ে কত টাকা মেটাতে চায়।"""
        self.do('market_order', at, oid=oid, buyer=buyer, pid=pid, qty=qty, when=at.isoformat(), address=address,
                 redeem_coins=str(redeem_coins) if redeem_coins else None, sharer=sharer)
        return self.market.orders[oid]

    # ---------- কাস্টমার কয়েন (দারাজ-স্টাইল লয়্যালটি) ----------
    def coin_balance(self, mid, at=None):
        """কাস্টমারের এই মুহূর্তে ব্যবহারযোগ্য (মেয়াদ-না-ফুরানো) মোট কয়েন (টাকায়)।"""
        return self.market.coin_balance(mid, at or datetime.now())

    def coin_visit_checkin(self, at, mid):
        """কাস্টমার অ্যাপে এসে ভিজিট-কয়েন নেয় (দিনে সীমিত বার, সেটিংসে ঠিক করা)। সফল হলে কয়েনের পরিমাণ ফেরত দেয়।"""
        self.do('coin_visit', at, mid=mid, when=at.isoformat())
        return int(self.settings.val['coin_visit_amount'])

    def coin_wallet_summary(self, mid, at=None):
        """প্রোফাইল পাতায় দেখানোর জন্য: মোট ব্যালেন্স (কয়েনে) আর সবচেয়ে আগে মেয়াদ শেষ হওয়া ব্যাচ।"""
        return self.market.coin_wallet_summary(mid, at or datetime.now())

    def coin_checkin_status(self, mid, at=None):
        """আজকে কতবার ভিজিট-কয়েন নেওয়া হয়েছে, আর আরেকবার নেওয়া এখনো সম্ভব কিনা।"""
        return self.market.coin_checkin_status(mid, self.settings, at or datetime.now())

    def order_preview(self, pid, qty=1, mid=None, at=None):
        """চেকআউটে পরিমাণ/পয়েন্ট/সর্বোচ্চ কয়েন-ছাড়/ভাউচার দেখানোর জন্য (সাইড ইফেক্ট নেই)।"""
        return self.market.order_preview(self.settings, pid, qty, mid=mid, at=at or datetime.now())

    def market_refund(self, at, oid):
        self.do('market_refund', at, oid=oid, now=at.isoformat())

    # ---------- রিভিউ/কমেন্ট (শুধু যে প্রোডাক্টটা কিনেছে সেই দিতে পারবে) ----------
    def submit_review(self, at, rid, pid, mid, stars, comment='', photos=None):
        """সফল হলে রিভিউ-টা ফেরত দেয় — rid webapp-এ new_id('RV') দিয়ে বানানো।"""
        self.do('submit_review', at, rid=rid, pid=pid, mid=mid, stars=stars, comment=comment, now=at.isoformat(), photos=photos)
        return self.market.reviews[rid]

    def edit_review(self, at, rid, mid, stars, comment='', photos=None):
        self.do('edit_review', at, rid=rid, mid=mid, stars=stars, comment=comment, now=at.isoformat(), photos=photos)
        return self.market.reviews[rid]

    def delete_review(self, at, rid, mid=None):
        """mid দিলে নিজের রিভিউ মোছা (মালিকানা যাচাই); mid=None হলে অ্যাডমিনের মোছা।"""
        self.do('delete_review', at, rid=rid, mid=mid)

    def approve_review(self, at, rid):
        """review_approval_required সুইচ চালু থাকলে, অ্যাডমিন একটা পেন্ডিং রিভিউ অনুমোদন করে পাবলিক করে।"""
        self.do('approve_review', at, rid=rid)

    def reply_review(self, at, rid, sid, text):
        """সাপ্লায়ার নিজের প্রোডাক্টের রিভিউতে পাবলিক রিপ্লাই দেয় (আবার কল করলে এডিট হয়ে যায়)।"""
        self.do('reply_review', at, rid=rid, sid=sid, text=text, now=at.isoformat())
        return self.market.reviews[rid]

    def product_reviews(self, pid, include_pending=False):
        return self.market.product_reviews(pid, include_pending=include_pending)

    def supplier_rating(self, sid):
        return self.market.supplier_rating(sid)

    def pending_reviews(self):
        return self.market.pending_reviews()

    def all_reviews(self):
        return self.market.all_reviews()

    def browse_product(self, at, pid, mid, seconds):
        """প্রোডাক্ট পেজে ন্যূনতম সময় থাকলে ছোট কয়েন (চুপচাপ ০ ফেরত দেয় যদি শর্ত না মেলে)।"""
        self.do('browse_product', at, pid=pid, mid=mid, seconds=seconds, now=at.isoformat())

    # ---------- ফিজিক্যাল পার্টনারের ইন-পার্সন বিক্রি (কাস্টমার আইডি/QR স্ক্যান করে বিল জমা) ----------
    def instore_submit(self, at, sid, shop, buyer, category, amount):
        """কাস্টমার পার্টনারের QR স্ক্যান করে বিল জমা দেয় — এখনো পেন্ডিং, পার্টনারের কনফার্ম লাগবে।"""
        self.do('instore_submit', at, sid=sid, shop=shop, buyer=buyer, category=category, amount=str(amount),
                 now=at.isoformat())
        return self.instore.sales[sid]

    def instore_confirm(self, at, sid):
        """পার্টনার মিলিয়ে দেখে কনফার্ম করে — তখনই বিক্রি পাকা, পয়েন্ট/কমিশন সাধারণ অর্ডারের মতোই ঢোকে।"""
        self.do('instore_confirm', at, sid=sid, now=at.isoformat())
        return self.instore.sales[sid]

    def instore_refund(self, at, sid):
        """বিরল: কাস্টমার-পার্টনার সরাসরি রাজি হয়ে ফেরত করলে। পার্টনারের বকেয়া থেকে কমিশন বাদ যায়,
        নগদে ফেরত দেওয়া হয় না — পরের দিনের বিল থেকে সমন্বয় হয়।"""
        self.do('instore_refund', at, sid=sid, now=at.isoformat())

    def instore_mark_paid(self, at, shop, amount, note=''):
        """পার্টনার বিকাশ/ব্যাংকে কমিশনের টাকা পাঠালে, অ্যাডমিন মিলিয়ে দেখে এটা ডাকবেন।"""
        self.do('instore_paid', at, shop=shop, amount=str(amount), day=at.date().isoformat(), note=note)

    def instore_owed(self, shop):
        return self.instore.daily_owed(shop)

    def instore_owed_list(self):
        return self.instore.owed_list()

    # ---------- ফিজিক্যাল পার্টনারের সেটলমেন্ট মোড ও টপ-আপ (প্রিপেইড ব্যালেন্স) ----------
    def set_settlement_mode(self, at, sid, mode):
        """অ্যাডমিন ঠিক করে দেয় পার্টনার কোন মোডে কমিশন মেটাবে: daily_due | topup | gateway।"""
        self.do('set_settlement_mode', at, sid=sid, mode=mode)

    def topup_add(self, at, sid, amount, note=''):
        """পার্টনার বিকাশ/ব্যাংকে রিচার্জের টাকা পাঠালে, অ্যাডমিন যাচাই করে এটা ডাকবেন। amount = টাকা
        (অ্যাডমিন যত পেয়েছেন) — সরাসরি পার্টনারের টপ-আপ ব্যালেন্সে টাকায়ই যোগ হয় (২ ডিসেম্বর)।"""
        self.do('topup_add', at, sid=sid, amount=str(amount), now=at.isoformat(), note=note)
        return self.market.topup_balance_of(sid)

    def topup_balance(self, sid):
        return self.market.topup_balance_of(sid)

    def topup_log(self):
        return self.market.topup_log

    def topup_ledger(self, sid):
        """এই পার্টনারের টপ-আপ লেনদেনের ইতিহাস — রিচার্জ/বিক্রি-কর্তন/ফেরত, সময়ক্রম অনুযায়ী।"""
        return self.market.topup_ledger(sid)

    # ---------- দৈনিক নগদ হিসাব মেলানো ----------
    def settlement_due_list(self, shop):
        return self.settlement.due_list(shop)

    def settlement_all_due_list(self):
        return self.settlement.all_due_list()

    def settlement_locked(self, shop, now):
        return self.settlement.is_locked(shop, now)

    # ---------- শেয়ার-অ্যাফিলিয়েট (সদস্য প্রোডাক্ট শেয়ার করলে কেনায় স্বয়ংক্রিয় যুক্ত হওয়া) ----------
    def share_content(self, mid, pid, base_url='https://kinisobai.com'):
        """সদস্য কোনো প্রোডাক্ট শেয়ার করতে চাইলে রেডি লিংক+লেখা দেয় (শুধু তথ্য, কোনো ইভেন্ট/খাতা-এন্ট্রি তৈরি করে না)।
        লিংকে সদস্যের আইডি (ref) লুকানো থাকে — কাস্টমার কিছু বুঝতে বা করতে হয় না।"""
        p = self.market.products[pid]
        link = f'{base_url}/p/{pid}?ref={mid}'
        return dict(link=link, text=f'{p.name} — মাত্র {p.price} টাকা! এই লিংক দিয়ে কিনুন: {link}',
                    product=p.name, price=str(p.price))

    def shared_market_order(self, at, oid, buyer, sharer, pid, qty=1, address=None, redeem_coins=0):
        """শেয়ার-করা লিংক দিয়ে কেনা। কাস্টমার আগে থেকে সদস্য না হলে সাথে সাথে sharer-এর অধীনে
        রেজিস্টার হয়ে যায় (join), তারপর স্বাভাবিক market_order()-ই চলে — আলাদা কোনো নতুন কমিশন
        নিয়ম লাগে না, join() + রেফার-কমিশন ইতিমধ্যেই engine-এ আছে। আগে থেকে সদস্য হলে তার
        পুরনো অবস্থান/রেফারার অপরিবর্তিত থাকে, শুধু অর্ডারটাই হয়। sharer-কে পাঠানো হয় যাতে ক্রেতার
        জীবনের প্রথম অর্ডার হলে (আগে কখনো কেনেনি) সে একবারই কয়েন-তহবিলের একটা অংশ কয়েন হিসেবে পায়।"""
        if sharer not in self._eng().m:
            raise ValueError('শেয়ারকারী আইডি খুঁজে পাওয়া যায়নি')
        if buyer not in self._eng().m:
            self.join(at, buyer, referrer=sharer)
        return self.market_order(at, oid, buyer, pid, qty, address, redeem_coins=redeem_coins, sharer=sharer)

    def set_pickup_method(self, at, sid, method):
        self.do('set_pickup_method', at, sid=sid, method=method)

    # ---------- কুরিয়ার পার্টনার (ডেলিভারির জন্য) ----------
    def register_courier(self, at, cid, name, trade_licence=None, areas='', rate_note='', contact=None, account=None):
        self.do('register_courier', at, cid=cid, name=name, trade_licence=trade_licence, areas=areas,
                 rate_note=rate_note, contact=contact, account=account)

    def give_courier_consent(self, at, cid):
        self.do('courier_consent', at, cid=cid)

    def approve_courier(self, at, cid, by, reason=''):
        self.do('approve_courier', at, cid=cid, by=by, reason=reason)

    def set_primary_courier(self, at, cid=None):
        self.do('set_primary_courier', at, cid=cid)

    def assign_courier(self, at, oid, cid=None):
        self.do('assign_courier', at, oid=oid, cid=cid)

    # ---------- সরবরাহকারী/কুরিয়ারের 'নতুন বুকিং' তালিকা (সহজ/ম্যানুয়াল উপায়) ----------
    def supplier_queue(self, sid, pending_only=True):
        return self.market.supplier_queue(sid, pending_only=pending_only)

    def all_active_dispatch(self):
        return self.market.all_active_dispatch()

    def dispatch_status_for(self, oid):
        return self.market.dispatch_status_for(oid)

    def mark_ready(self, at, sid, oid):
        self.do('mark_ready', at, sid=sid, oid=oid)

    def mark_picked_up(self, at, sid, oid):
        self.do('mark_picked_up', at, sid=sid, oid=oid)

    def mark_dispatched(self, at, oid):
        self.do('mark_dispatched', at, oid=oid)

    def label_for(self, oid):
        return self.market.label_for(oid)

    def courier_manifest(self, oid):
        return self.market.courier_manifest(oid)

    # ---------- লিস্টিং-ফি ক্যাটাগরি ----------
    def create_listing(self, at, lid, category, owner, title, fee):
        self.do('create_listing', at, lid=lid, category=category, owner=owner, title=title, fee=str(fee), now=at.isoformat())
        return self.market.listings[lid]

    def renew_listing(self, at, lid, fee):
        self.do('renew_listing', at, lid=lid, fee=str(fee), now=at.isoformat())
        return self.market.listings[lid]

    def listing_status(self, lid, today):
        return self.market.listing_status(lid, today)

    # ---------- সাপ্লায়ারের প্রোডাক্ট-বিজ্ঞাপন (১/৩/৭/১০ ছবির প্যাকেজ) ----------
    def set_ad_package(self, at, size, fee, days, by, reason=''):
        self.do('setting', at, what='adpkg', key=str(size), value=json.dumps([str(fee), int(days)]),
                 by=by, reason=reason, now=at.isoformat())

    def set_delivery_tiers(self, at, tiers, by, reason=''):
        """tiers: [(সর্বোচ্চ কিমি, মোট চার্জ, রাইডারের ভাগ)]।"""
        value = json.dumps([[str(km), str(total), str(rider)] for km, total, rider in tiers])
        self.do('setting', at, what='delivery_tiers', key='delivery_tiers', value=value, by=by, reason=reason,
                 now=at.isoformat())

    def delivery_charge_for(self, km):
        return self.settings.delivery_charge_for(km)

    def rider_delivery_charge(self, km, items):
        return self.market.rider_delivery_charge(self.settings, km, items)

    # ---------- রাইডার-ডেলিভারি অর্ডার ----------
    def create_delivery_order(self, at, oid, sid, items, buyer_thana, buyer_address, km,
                               buyer=None, buyer_name=None, buyer_phone=None):
        """items: [(pid, qty), ...]।"""
        self.do('create_delivery_order', at, oid=oid, sid=sid,
                 items=json.dumps([[pid, int(qty)] for pid, qty in items]),
                 buyer_thana=buyer_thana, buyer_address=buyer_address, km=str(km),
                 buyer=buyer, buyer_name=buyer_name, buyer_phone=buyer_phone, now=at.isoformat())
        return self.market.delivery_orders[oid]

    def mark_ready_for_pickup(self, at, oid):
        """ওটিপি এখানেই (service.py-তে) জেনারেট হয়, ইভেন্টে ফিক্সড ডাটা হিসেবে যায় — তাই replay-তে
        একই ওটিপি আবার তৈরি হয়, র‍্যান্ডম পুনরায় চলে না।"""
        otp = f'{random.randint(0, 9999):04d}'
        self.do('mark_ready_for_pickup', at, oid=oid, otp=otp, now=at.isoformat())
        return otp

    def rider_pick_up(self, at, rid, oid):
        self.do('rider_pick_up', at, rid=rid, oid=oid, now=at.isoformat())

    def confirm_delivery(self, at, rid, oid, otp_entered):
        self.do('confirm_delivery', at, rid=rid, oid=oid, otp_entered=otp_entered, now=at.isoformat())

    def delivery_orders(self):
        return self.market.delivery_orders

    def create_ad(self, at, aid, pid, package, fee, note='', images=None, video=None):
        self.do('create_ad', at, aid=aid, pid=pid, package=package, fee=str(fee), note=note,
                 images=list(images or []), video=video, now=at.isoformat())
        return self.market.ads[aid]

    def verify_ad_payment(self, at, aid):
        """ম্যানুয়াল মোডে: অ্যাডমিন বিকাশ/নগদে টাকা পেয়েছে নিশ্চিত হলে এটা ডাকবে, তখন বিজ্ঞাপন সক্রিয় হবে।"""
        self.do('verify_ad_payment', at, aid=aid, now=at.isoformat())
        return self.market.ads[aid]

    def renew_ad(self, at, aid, fee):
        self.do('renew_ad', at, aid=aid, fee=str(fee), now=at.isoformat())
        return self.market.ads[aid]

    def verify_ad_renewal(self, at, aid):
        self.do('verify_ad_renewal', at, aid=aid, now=at.isoformat())
        return self.market.ads[aid]

    def ad_status(self, aid, today):
        return self.market.ad_status(aid, today)

    def active_ads(self, today):
        return self.market.active_ads(today)

    # ---------- সময়-ভিত্তিক সেবা বুকিং (হোটেল, কোর্স) ----------
    def book_service(self, at, oid, buyer, pid, qty, start_at, end_at=None):
        self.do('book_service', at, oid=oid, buyer=buyer, pid=pid, qty=qty, when=at.isoformat(),
                 start_at=start_at.isoformat(), end_at=end_at.isoformat() if end_at else None)
        return self.market.bookings[oid]

    def cancel_booking(self, at, oid):
        self.do('cancel_booking', at, oid=oid, now=at.isoformat())
        return self.market.bookings[oid]

    def confirm_booking(self, at, oid):
        self.do('confirm_booking', at, oid=oid, now=at.isoformat())
        return self.market.bookings[oid]

    def preview_cancel_refund(self, oid, now):
        return self.market.preview_cancel_refund(oid, self.settings, now)

    def bookings_awaiting_confirm(self, now):
        """সেবা শেষের service_confirm_hours পার হয়ে গেছে এমন সব 'booked' বুকিং — অ্যাডমিনের নিশ্চিত করার তালিকার জন্য।"""
        gate_hours = int(self.settings.val['service_confirm_hours'])
        out = []
        for oid, b in self.market.bookings.items():
            if b['status'] == 'booked' and now >= b['end_at'] + timedelta(hours=gate_hours):
                out.append(dict(oid=oid, **b))
        return sorted(out, key=lambda b: b['end_at'])

    def mark_supplier_paid(self, at, sid, amount, note=''):
        self.do('supplier_paid', at, sid=sid, amount=str(amount), day=at.date().isoformat(), note=note)

    def supplier_payable(self, sid, as_of_day):
        return self.market.payable(self._eng(), sid, as_of_day,
                                    payout_weekday=int(self.settings.val['supplier_payout_weekday']),
                                    settings=self.settings)

    def supplier_pay_day(self, confirm_date):
        return self.market.pay_day(confirm_date, payout_weekday=int(self.settings.val['supplier_payout_weekday']))

    def vat_report(self, year, month):
        return self.market.vat_report(year, month)

    def fraud_alerts(self, now):
        """অ্যাডমিন প্যানেলের জন্য: এখনকার সন্দেহজনক প্যাটার্নের তালিকা (সেটিংয়ে ঠিক করা সীমা অনুযায়ী)।"""
        alerts = self._eng().fraud_alerts(now.date(), return_flag_count=int(self.settings.val['return_flag_count']),
                                           return_flag_days=int(self.settings.val['return_flag_days']))
        alerts += self.market.supplier_reject_flags(self.settings)
        alerts += self.market.review_negative_flags(self.settings)
        return alerts

    # ---------- ফেরত/ক্লেইম প্রক্রিয়া ----------
    def file_claim(self, at, cid, oid, reason, photos):
        self.do('file_claim', at, cid=cid, oid=oid, reason=reason, photos=photos, now=at.isoformat())
        return self.market.claims[cid]

    def supplier_respond(self, at, cid, approve, note=''):
        self.do('supplier_respond', at, cid=cid, approve=approve, note=note, now=at.isoformat())
        return self.market.claims[cid]

    def auto_approve_claim(self, at, cid):
        self.do('auto_approve_claim', at, cid=cid, now=at.isoformat())
        return self.market.claims[cid]

    def appeal_claim(self, at, cid):
        self.do('appeal_claim', at, cid=cid, now=at.isoformat())
        return self.market.claims[cid]

    def admin_decide_claim(self, at, cid, approve, by, note=''):
        self.do('admin_decide_claim', at, cid=cid, approve=approve, note=note, by=by, now=at.isoformat())
        return self.market.claims[cid]

    def finalize_claim(self, at, cid):
        self.do('finalize_claim', at, cid=cid, now=at.isoformat())
        return self.market.claims[cid]

    # ---------- নোটিফিকেশন বার ----------
    def notifications(self, mid, unread_only=False):
        return self._eng().notifications_for(mid, unread_only=unread_only)

    def mark_notification_read(self, at, nid, mid=None):
        self.do('mark_notification_read', at, nid=nid, mid=mid)

    def record_fraud_decision(self, at, target, decision, by, reason=''):
        self.do('fraud_decision', at, target=target, decision=decision, by=by, reason=reason, now=at.isoformat())

    def fraud_log(self):
        return self._eng().fraud_log()

    def reactivation_log(self):
        return [dict(mid=r['mid'], day=r['day'].isoformat()) for r in self._eng().reactivation_log()]

    # ---------- স্টাফ (অ্যাডমিন+মডারেটর) কাজের লগ — ১১ ডিসেম্বর ----------
    # প্রতিটা সারির মানে বানানোর ছোট ফাংশন (kind -> label, বিবরণ)
    _STAFF_LOG_LABELS = {
        'approve_supplier': 'সাপ্লায়ার/দোকান অনুমোদন',
        'approve_rider': 'রাইডার অনুমোদন',
        'approve_product': 'প্রোডাক্ট অনুমোদন',
        'approve_courier': 'কুরিয়ার অনুমোদন',
        'fraud_decision': 'ফ্রড সিদ্ধান্ত',
        'commission_proposal_submit': 'কমিশন % প্রস্তাব জমা',
        'setting': 'সেটিংস/কমিশন পরিবর্তন',
        'withdraw_paid': 'উত্তোলন পরিশোধ',
        'withdraw_reject': 'উত্তোলন বাতিল',
        'decide_price_change': 'দাম-পরিবর্তনের অনুরোধ সিদ্ধান্ত',
        'admin_password_set': 'অ্যাডমিন পাসওয়ার্ড বদল',
    }

    def staff_action_log(self, limit=200):
        """অ্যাডমিন-অনলি পাতার জন্য — কে (অ্যাডমিন/মডারেটর) কবে কী কাজ করলো তার ইতিহাস, নতুন আগে।"""
        rows = self.db.execute(
            'select at, kind, data from events where kind in (%s) order by id desc limit ?' %
            ','.join('?' * len(self._STAFF_LOG_LABELS)),
            (*self._STAFF_LOG_LABELS.keys(), limit)
        ).fetchall()
        out = []
        for at, kind, data in rows:
            d = json.loads(data)
            by = d.get('by')
            if not by:
                continue
            detail = ''
            if kind == 'approve_supplier': detail = d.get('sid', '')
            elif kind == 'approve_rider': detail = d.get('rid', '')
            elif kind == 'approve_product': detail = d.get('pid', '')
            elif kind == 'approve_courier': detail = d.get('cid', '')
            elif kind == 'fraud_decision': detail = f"{d.get('target','')} — {d.get('decision','')}"
            elif kind == 'commission_proposal_submit': detail = f"দোকান {d.get('sid','')} — প্রস্তাব {d.get('pct','')}%"
            elif kind == 'setting': detail = f"{d.get('what','')}: {d.get('key','')} = {d.get('value','')}"
            elif kind == 'withdraw_paid': detail = d.get('wid', '')
            elif kind == 'withdraw_reject': detail = d.get('wid', '')
            elif kind == 'decide_price_change':
                detail = f"{d.get('rid','')} — {'অনুমোদন' if d.get('approve') else 'বাতিল'}"
            out.append(dict(at=at, kind=kind, label=self._STAFF_LOG_LABELS.get(kind, kind), by=by,
                             detail=detail, reason=d.get('reason', '')))
        return out

    def preregister(self, at, mid, name, phone=None, email=None):
        self.do('preregister', at, mid=mid, name=name, phone=phone, email=email)
    def activate_registration(self, at, mid, division, district, upazila, thana, address, education=None, nid=None):
        self.do('activate_registration', at, mid=mid, division=division, district=district, upazila=upazila,
                 thana=thana, address=address, education=education, nid=nid)
    def pass_training(self, at, mid):
        self.do('pass_training', at, mid=mid)
    def set_setting(self, at, key, value, by, reason=''):
        self.do('setting', at, what='key', key=key, value=_enc(value), by=by, reason=reason, now=at.isoformat())

    # ---------- জরুরি সুইচ: MLM কার্যকলাপ বন্ধ/চালু ----------
    # গোপন গেস্টার (অ্যাডমিন হেডারের নিজের রঙের ব্যাজে): ৩-টাচ = তাৎক্ষণিক বন্ধ, ৩০-টাচ = তাৎক্ষণিক চালু।
    # দুটোই কোনো OTP বা টাইপ-করা কারণ ছাড়াই সাথে সাথে কার্যকর হয় (কারণ নিজে থেকেই লেখা থাকে খাতায়),
    # ৩০ সংখ্যাটা বড় রাখা হয়েছে যাতে ভুলবশত/দৈবক্রমে চালু হয়ে না যায়।
    def emergency_mlm_stop(self, at, by, reason='জরুরি সুইচ: ৩-টাচ ইঙ্গিতে বন্ধ করা হয়েছে'):
        """সাধারণ ই-কমার্স/সাপ্লায়ার পেমেন্ট চলতেই থাকে, শুধু MLM হিসাব (ম্যাচিং/রেফার/স্ট্রেইট/জিপিএসএম/র‍্যাংক) থেমে যায়।"""
        self.set_setting(at, 'mlm_active', False, by, reason)

    def gesture_restore_mlm(self, at, by, reason='জরুরি সুইচ: ৩০-টাচ ইঙ্গিতে আবার চালু করা হয়েছে'):
        """৩০-টাচ গেস্টার থেকে ডাকার কথা: তাৎক্ষণিক চালু, কিছু টাইপ করতে হয় না।"""
        self.set_setting(at, 'mlm_active', True, by, reason)

    def restore_mlm(self, at, by, reason):
        """সেটিংস প্যানেল থেকে ইচ্ছাকৃতভাবে চালু করলে কারণ লেখা বাধ্যতামূলক (গেস্টার-পথের বাইরের সাধারণ পথ)।"""
        if not reason:
            raise ValueError('আবার চালু করতে কারণ লিখতে হবে')
        self.set_setting(at, 'mlm_active', True, by, reason)

    def is_mlm_active(self):
        return bool(self.settings.val['mlm_active'])

    def fee_label(self):
        """৩ ডিসেম্বর: দোকানদারের ব্যালেন্স/কমিশন বোঝাতে "প্ল্যাটফর্ম ফি" না "টপ-আপ" — কোন শব্দ দেখানো হবে,
        অ্যাডমিন-সেটিংসে এক ক্লিকে বদলানো যায় (platform_fee_wording সুইচ)।"""
        return 'প্ল্যাটফর্ম ফি' if self.settings.val['platform_fee_wording'] else 'টপ-আপ'
    def set_category(self, at, name, pct, by, reason=''):
        self.do('setting', at, what='category', key=name, value=str(pct), by=by, reason=reason, now=at.isoformat())

    def set_return_policy(self, at, name, no_return, by, reason=''):
        self.do('setting', at, what='noreturn', key=name, value='1' if no_return else '0', by=by, reason=reason, now=at.isoformat())

    def set_kind(self, at, name, kind, by, reason=''):
        self.do('setting', at, what='kind', key=name, value=kind, by=by, reason=reason, now=at.isoformat())
    def set_cancel(self, at, name, steps, by, reason=''):
        self.do('setting', at, what='cancel', key=name, value=json.dumps([[h, str(p)] for h, p in steps]), by=by, reason=reason, now=at.isoformat())
    def set_listing_fee(self, at, name, fee, by, reason=''):
        self.do('setting', at, what='lfee', key=name, value=str(fee), by=by, reason=reason, now=at.isoformat())
    def set_enabled(self, at, name, on, by, reason=''):
        self.do('setting', at, what='enabled', key=name, value='1' if on else '0', by=by, reason=reason, now=at.isoformat())

    # ---------- সদস্যের দৃশ্য ----------
    def member_view(self, mid, now):
        e = self._eng(); m = e.m[mid]; cfg = e.cfg; today = now.date()
        status = e.status(mid, today)
        bal = e.balance(mid)
        pend_pts = sum((o['points'] for o in e.orders.values() if o['member'] == mid and o['status'] == 'pending'), D(0))
        day_sum = sum((x['amount'] for x in e.ledger if x['member'] == mid and x['day'] == today and x['amount'] > 0), D(0))
        legs = list(m.legs)
        nxt = m.matched + 1
        need = [max(0, nxt - v) for v in legs]
        levels = []
        for d in range(1, cfg.depth + 1):
            have, total = m.lvl.get(d, 0), 3 ** d
            levels.append(dict(level=d, have=min(have, total), total=total, pct=min(100, int(have * 100 / total)),
                               gift=str(cfg.gift_levels[d]) if d in cfg.gift_levels else None,
                               done=('L', d) in m.done))
        rank = max((r for r in range(1, cfg.max_rank + 1) if ('R', r) in m.done), default=0)
        nr = min(rank + 1, cfg.max_rank)
        need_n = (3 ** (nr + 1) - 1) // 2
        have_n = m.tmc.get(nr, 0)
        wk_lo = today - timedelta(days=cfg.week_days - 1)
        wk_pts = sum((p for d, p in m.pts_log if wk_lo <= d <= today), D(0))
        part = m.cum - int(m.cum)
        points = dict(total=str(m.cum), in_tree=m.rel, part=str(part), to_next=str(D(1) - part), week=str(wk_pts))
        wp = e.week_progress(mid, today)
        week_progress = None if wp is None else dict(required=str(wp['required']), bought=str(wp['bought']), gap=str(wp['gap']))
        days_left = None if m.active_until is None else (m.active_until - today).days
        agg = {}
        flush = {}
        for x in e.ledger:                      # সীমার বাড়তি সদস্যকে দেখানো হয় না
            if x['member'] == mid and x['kind'] == 'flush':
                flush[x['day']] = flush.get(x['day'], D(0)) - x['amount']
        for x in e.ledger:                      # একই দিনের একই ধরনের হিসাব এক লাইনে
            if x['member'] != mid: continue
            if x['kind'] == 'flush': continue
            if x['kind'] in ('withdraw', 'withdraw_return'): continue
            k = (x['day'], x['kind'])
            a = agg.setdefault(k, dict(day=x['day'].isoformat(), kind=KIND_BN.get(x['kind'], x['kind']),
                                       code=x['kind'], amount=D(0), n=0))
            a['amount'] += x['amount']; a['n'] += 1
        ws = [w for w in e.withdrawals.values() if w['member'] == mid]
        wd = [dict(id=w['id'], day=w['day'].isoformat(), amount=str(w['amount']), charge=str(w['charge']), tds=str(w['tds']),
                   net=None if w['net'] is None else str(w['net']), account=w['account'], status=w['status'],
                   method=w.get('method', 'account'), shop=w.get('shop'),
                   pickup_otp=(w.get('pickup_otp') if w.get('method') == 'cash_shop' and w['status'] == 'pending' else None))
              for w in sorted(ws, key=lambda w: int(w['id'][1:]), reverse=True)]
        taken = sum((w['amount'] for w in ws if w['status'] != 'rejected'), D(0))
        total_income = bal + taken
        today_income = sum((x['amount'] for x in e.ledger if x['member'] == mid and x['day'] == today
                            and x['kind'] not in ('withdraw', 'withdraw_return')), D(0))
        accts = [dict(account=a, usable=(now >= t), usable_from=t.isoformat())
                 for a, t in e.accounts.get(mid, {}).items()]
        for day, f in flush.items():            # বাড়তিটা টার্গেট কমিশন থেকে, তারপর রিওয়ার্ড থেকে বাদ দেখানো
            for code in ('matching', 'reward'):
                a = agg.get((day, code))
                if a and f > 0:
                    cut = min(f, a['amount']); a['amount'] -= cut; f -= cut
        recent = sorted((a for a in agg.values() if a['amount'] != 0), key=lambda a: a['day'], reverse=True)[:12]
        for a in recent: a['amount'] = str(a['amount'])
        return dict(id=mid, status=status, active=m.active, confirmed=str(bal), pending_points=str(pend_pts), points=points, today=str(today_income), total_income=str(total_income), total_withdrawn=str(taken), accounts=accts,
                    days_left=days_left, withdrawable=str(e.withdrawable(mid, today)), tin_status=e.tin_status(mid, today),
                    week_progress=week_progress,
                    target=dict(legs=legs, matched=m.matched, need=need), levels=levels,
                    rank=dict(no=rank, name=RANKS[rank - 1] if rank else None, next_no=nr, next_name=RANKS[nr - 1],
                              have=have_n, need=need_n, pct=min(100, int(have_n * 100 / need_n))),
                    top_matcher=('TM' in m.done), recent=recent, withdrawals=wd[:8],
                    notifications=[dict(id=n['id'], kind=n['kind'], text=n['text'], day=n['day'].isoformat(), read=n['read'])
                                   for n in e.notifications_for(mid)[:10]],
                    unread_notifications=len(e.notifications_for(mid, unread_only=True)))
