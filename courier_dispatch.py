"""কিনি সবাই: নতুন অর্ডার/বুকিং হলে সরবরাহকারী/কুরিয়ারকে জানানোর প্লাগযোগ্য ব্যবস্থা (sms.py-র ধাঁচেই)।
এখন MockCourierDispatch (শুধু queue-এ রাখে — সরবরাহকারী/কুরিয়ার নিজে প্যানেলে দেখে ম্যানুয়ালি কাজ করবে)।
পরে আসল কুরিয়ারের সাথে এপিআই চুক্তি হলে HttpCourierDispatch দিয়ে বদলালেই স্বয়ংক্রিয় হয়ে যাবে, বাকি কোড অপরিবর্তিত থাকবে।
"""


class MockCourierDispatch:
    def __init__(self):
        self.sent = []

    def notify(self, sid, payload):
        """সত্যিকারের কোনো এপিআই কল হয় না, শুধু রেকর্ড রাখা হয় (সরবরাহকারীর 'নতুন বুকিং' তালিকায় দেখা যাবে)।"""
        self.sent.append(dict(supplier=sid, **payload))
        return dict(ok=True, mode='manual')


class HttpCourierDispatch:
    """কুরিয়ার/সরবরাহকারীর নিজস্ব এপিআই-তে সরাসরি বুকিং পাঠানোর কাঠামো (চুক্তি ও চাবি (api_key) পেলে এটা বসালেই
    স্বয়ংক্রিয় হয়ে যাবে)। এই পরিবেশ থেকে বাইরের এপিআই-তে সরাসরি কল যাবে না — আসল হোস্টিংয়ে গেলে কাজ করবে।"""

    def __init__(self, api_url, api_key):
        self.api_url = api_url
        self.api_key = api_key

    def notify(self, sid, payload):
        import json
        import urllib.request
        data = json.dumps(dict(supplier=sid, **payload)).encode()
        req = urllib.request.Request(self.api_url, data=data, method='POST',
                                      headers={'Content-Type': 'application/json',
                                               'Authorization': f'Bearer {self.api_key}'})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return dict(ok=True, status=resp.status)
