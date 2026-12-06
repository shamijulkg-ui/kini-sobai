from datetime import datetime
from service import Service


def base():
    T0 = datetime.now()
    s = Service()
    s.join(T0, 'C', company=True)
    s.join(T0, 'BABU', 'C')
    s.set_category(T0, 'মুদি', 10, 'বাবু')
    s.register_supplier(T0, 'SUP1', 'ভালো দোকান', kind='individual',
                         nid='1234567890123', account='বিকাশ-017XXXXXXXX', physical=True, phone='01799999999',
                         commission_mode='fixed', map_link='https://maps.google.com/?q=23.75,90.39',
                         division='ঢাকা', district='ঢাকা', upazila='এলাকা', thana='থানা', area='এলাকা-বিস্তারিত')
    s.give_supplier_consent(T0, 'SUP1')
    s.approve_supplier(T0, 'SUP1', 'বাবু')
    return T0, s


def test_set_shop_photo():
    T0, s = base()
    s.set_shop_photo(T0, 'SUP1', 'shop1.jpg', by='SUP1')
    assert s.market.suppliers['SUP1'].shop_photo == 'shop1.jpg'


def test_set_shop_video():
    T0, s = base()
    s.set_shop_video(T0, 'SUP1', 'shop1.mp4', by='SUP1')
    assert s.market.suppliers['SUP1'].shop_video == 'shop1.mp4'


def test_update_shop_photo_overwrites():
    T0, s = base()
    s.set_shop_photo(T0, 'SUP1', 'shop1.jpg', by='SUP1')
    s.set_shop_photo(T0, 'SUP1', 'shop2.jpg', by='SUP1')
    assert s.market.suppliers['SUP1'].shop_photo == 'shop2.jpg'


def test_unknown_supplier_raises():
    T0, s = base()
    try:
        s.set_shop_photo(T0, 'NOPE', 'x.jpg', by='NOPE')
        assert False
    except KeyError:
        pass


def test_default_no_media():
    T0, s = base()
    assert s.market.suppliers['SUP1'].shop_photo is None
    assert s.market.suppliers['SUP1'].shop_video is None
