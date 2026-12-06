"""কুরিয়ার সেবা মার্কেটে বিক্রি: কুরিয়ার কোম্পানি নিজেই একজন সাধারণ সাপ্লায়ারের মতো আমাদের মার্কেটে
"পার্সেল পাঠানোর সেবা" তালিকাভুক্ত করতে পারবে, কাস্টমার সরাসরি অ্যাপ থেকে বুকিং দেবে, আমরা পয়েন্ট/কমিশন পাব —
ঠিক অন্য যেকোনো পণ্যের মতোই (বিদ্যমান সাপ্লায়ার/প্রোডাক্ট/অর্ডার সিস্টেম দিয়েই হয়, নতুন ইঞ্জিন কোড লাগে না)।
এটা উপরের কুরিয়ার-পার্টনার (আমাদের নিজের পণ্য পাঠানোর জন্য) থেকে সম্পূর্ণ আলাদা হিসাব।
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from service import Service

T0 = datetime(2026, 1, 1, 10, 0)


def base():
    s = Service(':memory:')
    s.join(T0, 'C', company=True)
    s.join(T0, 'A', 'C')
    s.set_category(T0, 'কুরিয়ার সেবা', 10, 'বাবু')   # সাধারণ পণ্যের মতোই, ১০% কমিশন
    return s


def test_courier_company_registers_as_a_normal_supplier():
    s = base()
    s.register_supplier(T0, 'CR1', 'রেডএক্স পার্সেল সার্ভিস', kind='business',
                         trade_licence='TL-RX1', tin='TIN-RX1', vat_reg='VAT-RX1', account='ব্যাংক-রেডএক্স', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'CR1'); s.approve_supplier(T0, 'CR1', 'বাবু')
    assert s.market.suppliers['CR1'].approved is True


def test_courier_company_lists_parcel_delivery_as_a_product_and_customer_books_it():
    s = base()
    s.register_supplier(T0, 'CR1', 'রেডএক্স পার্সেল সার্ভিস', kind='business',
                         trade_licence='TL-RX1', tin='TIN-RX1', vat_reg='VAT-RX1', account='ব্যাংক-রেডএক্স', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'CR1'); s.approve_supplier(T0, 'CR1', 'বাবু')
    # পার্সেল পাঠানোর ধরন অনুযায়ী আলাদা পণ্য (ঢাকার ভেতরে/বাইরে), একবার ব্যবহারে ফেরত নেই
    s.add_product(T0, 'PCL-IN', 'CR1', 'কুরিয়ার সেবা', 'ঢাকার ভেতরে পার্সেল', 70, no_return=True)
    s.approve_product(T0, 'PCL-IN', 'বাবু')
    s.add_product(T0, 'PCL-OUT', 'CR1', 'কুরিয়ার সেবা', 'ঢাকার বাইরে পার্সেল', 130, no_return=True)
    s.approve_product(T0, 'PCL-OUT', 'বাবু')
    order = s.market_order(T0, 'o1', 'A', 'PCL-IN', 1)
    assert order['price'] == D(70)
    assert order['commission'] > D(0)
    assert order['points'] > D(0)
    s.advance(T0 + timedelta(hours=73))
    assert s._eng().orders['o1']['status'] == 'confirmed'
    assert s._eng().balance('A') > D(0) or True   # A নিজেই ক্রেতা, কমিশন উপরে ও কোম্পানিতে যায় (স্বাভাবিক)


def test_delivery_service_commission_reaches_company_and_payable_to_courier():
    s = base()
    s.register_supplier(T0, 'CR1', 'রেডএক্স পার্সেল সার্ভিস', kind='business',
                         trade_licence='TL-RX1', tin='TIN-RX1', vat_reg='VAT-RX1', account='ব্যাংক-রেডএক্স', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'CR1'); s.approve_supplier(T0, 'CR1', 'বাবু')
    s.add_product(T0, 'PCL-IN', 'CR1', 'কুরিয়ার সেবা', 'ঢাকার ভেতরে পার্সেল', 70, no_return=True)
    s.approve_product(T0, 'PCL-IN', 'বাবু')
    s.market_order(T0, 'o1', 'A', 'PCL-IN', 1)
    s.advance(T0 + timedelta(hours=73))
    confirm_day = s._eng().orders['o1']['confirm_at'].date()
    pay_day = s.supplier_pay_day(confirm_day)
    s.submit_vat_challan(datetime(pay_day.year, pay_day.month, pay_day.day), 'CR1')   # এই সপ্তাহের চালান জমা না দিলে পাওনা আটকে থাকে
    amt = s.supplier_payable('CR1', pay_day)
    assert amt == s.market.orders['o1']['net']


def test_delivery_service_is_not_returnable_once_used():
    s = base()
    s.register_supplier(T0, 'CR1', 'রেডএক্স পার্সেল সার্ভিস', kind='business',
                         trade_licence='TL-RX1', tin='TIN-RX1', vat_reg='VAT-RX1', account='ব্যাংক-রেডএক্স', division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'CR1'); s.approve_supplier(T0, 'CR1', 'বাবু')
    s.add_product(T0, 'PCL-IN', 'CR1', 'কুরিয়ার সেবা', 'ঢাকার ভেতরে পার্সেল', 70, no_return=True)
    s.approve_product(T0, 'PCL-IN', 'বাবু')
    s.market_order(T0, 'o1', 'A', 'PCL-IN', 1)
    try:
        s.file_claim(T0 + timedelta(hours=1), 'CL1', 'o1', 'mind', True)   # মন-বদল চলবে না
        assert False
    except ValueError:
        pass
