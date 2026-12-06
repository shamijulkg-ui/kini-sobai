import sys; sys.path.insert(0, '.')
from chatfilter import mask, MASK, price_talk, Chat

def hit(t): return mask(t)[1] > 0

def test_plain_numbers():
    assert hit('আমার নম্বর 01712345678') and hit('০১৭১২৩৪৫৬৭৮ এ ফোন দিন')
    assert MASK in mask('call 01712-345-678 now')[0] and '345' not in mask('call 01712-345-678 now')[0]

def test_split_and_spaced_numbers():
    assert hit('০১৭ ১২৩ ৪৫৬ ৭৮') and hit('01 7 1 2 3 4 5 6 7 8') and hit('+880 1712 345678')

def test_spelled_numbers():
    assert hit('শূন্য এক সাত এক দুই তিন চার পাঁচ ছয় সাত আট')
    assert hit('zero one seven one two three four five six')

def test_email_link_handle_apps():
    assert hit('mail me: abc@gmail.com') and hit('abc এট gmail ডট com') and hit('দেখুন www.myshop.com')
    assert hit('@arif_fashion এ আসুন') and hit('হোয়াটসঅ্যাপে কথা বলি') and hit('ইনবক্স করুন')

def test_normal_talk_passes():
    for t in ['শার্টটা কি এল সাইজ আছে?', 'দাম ১২০০ টাকা, ২ দিনে ডেলিভারি', 'আমি ৩টা নিতে চাই', 'পণ্য ৫ কেজি, ১ বছর ওয়ারেন্টি',
              'অর্ডার নম্বর ১২৩ এর কী খবর?', 'জি, ধন্যবাদ।']:
        assert mask(t) == (t, 0), t

def test_masks_only_the_secret_part():
    m, n = mask('ঠিক আছে, আমার নম্বর ০১৭১২৩৪৫৬৭৮, আজ দিন')
    assert n == 1 and m.startswith('ঠিক আছে, আমার নম্বর ') and m.endswith(', আজ দিন') and '১২৩' not in m

def test_price_talk_detection():
    for s in ['আমি দাম কমিয়ে দেব', 'ডিসকাউন্ট দেব', 'বাইরে কম দামে দেব', 'সরাসরি দিলে সস্তা']: assert price_talk(s), s
    for s in ['এই শার্টের দাম ১২০০ টাকা', 'কোনো সমস্যা ছাড়া পাঠানো হবে', 'ধন্যবাদ']: assert not price_talk(s), s

def test_supplier_cannot_start_chat():
    c = Chat(); t, note = c.send('s', 'কেমন আছেন?'); assert t is None and note and not c.msgs
    c.send('c', 'শার্টটা কি এল সাইজ আছে?'); t, note = c.send('s', 'জি, আছে।'); assert t == 'জি, আছে।' and note == ''

def test_supplier_price_talk_fully_hidden_and_counted():
    c = Chat(); c.send('c', 'দাম কমবে?'); t, note = c.send('s', 'বাইরে কম দামে দেব')
    assert t == MASK and 'দাম' in note and c.strikes['s'] == 1 and c.strikes['c'] == 0     # ক্রেতার প্রশ্নে শাস্তি নেই

def test_three_contact_tries_flag_admin():
    c = Chat(); c.send('c', 'হ্যালো')
    for _ in range(3): c.send('s', 'আমার নম্বর ০১৭১২৩৪৫৬৭৮')
    assert c.flagged() == ['s'] and 'c' not in c.flagged()
    assert all('১২৩৪৫' not in m['t'] for m in c.msgs)

if __name__ == '__main__':
    ok = fail = 0
    for n, f in sorted(globals().items()):
        if n.startswith('test_'):
            try: f(); ok += 1; print('পাস  ', n)
            except Exception as ex: fail += 1; print('ফেল  ', n, repr(ex)[:200])
    print(f'\nমোট পাস {ok}, ফেল {fail}'); sys.exit(1 if fail else 0)
