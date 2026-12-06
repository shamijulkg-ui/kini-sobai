"""এসএমএস পাঠানোর ব্যবস্থা।
এখন ডিফল্ট হিসেবে MockSmsGateway ব্যবহার হয় — এটা আসলে কোথাও কিছু পাঠায় না,
শুধু কাকে কী পাঠানো হলো মনে রাখে, যাতে পরীক্ষা করা যায়।

যেদিন এসএমএস কোম্পানির (SSL Wireless / Alpha SMS / Elitbuzz ইত্যাদি) সাথে চুক্তি হয়ে
চাবি (API key) পাওয়া যাবে, সেদিন HttpSmsGateway ক্লাসে তাদের ঠিকানা (URL) আর চাবি বসিয়ে
service.py-তে শুধু এই লাইনটা বদলাতে হবে:
    self.sms = MockSmsGateway()               ->   self.sms = HttpSmsGateway(api_url=..., api_key=..., sender_id=...)
প্রতিটা কোম্পানির পাঠানোর নিয়ম (কোন নামে নম্বর, কী নামে চাবি) একটু আলাদা হয়, তাই তাদের
কাগজ (ডকুমেন্টেশন) হাতে এলে HttpSmsGateway.send()-এর ভেতরের payload-টা তাদের নিয়ম অনুযায়ী ঠিক করে নিতে হবে।
"""
import json as _json
import urllib.request


class MockSmsGateway:
    """পরীক্ষার জন্য: আসলে এসএমএস পাঠায় না, শুধু মনে রাখে। self.sent -> [{to, text}, ...]"""
    def __init__(self):
        self.sent = []

    def send(self, to, text):
        self.sent.append(dict(to=to, text=text))
        return dict(ok=True, provider_id=f'MOCK{len(self.sent)}')


class HttpSmsGateway:
    """আসল এসএমএস কোম্পানির সাথে সংযোগ (চুক্তি হওয়ার পর api_url/api_key/sender_id বসবে)।
    সতর্কতা: এই অনুশীলনের পরিবেশ থেকে বাইরের ইন্টারনেটে সরাসরি রিকোয়েস্ট যাবে না;
    এটা শুধু আসল সার্ভারে (লাইভ হোস্টিংয়ে) কাজ করবে।"""
    def __init__(self, api_url, api_key, sender_id):
        self.api_url, self.api_key, self.sender_id = api_url, api_key, sender_id

    def send(self, to, text):
        payload = _json.dumps(dict(api_key=self.api_key, sender_id=self.sender_id, to=to, message=text)).encode()
        req = urllib.request.Request(self.api_url, data=payload, headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=10) as r:
            return dict(ok=200 <= r.status < 300, raw=r.read().decode())
