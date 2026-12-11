"""ইমেইল পাঠানোর ব্যবস্থা — sms.py-এর ঠিক একই প্যাটার্নে।
এখন ডিফল্ট হিসেবে MockEmailGateway ব্যবহার হয় — এটা আসলে কোথাও কিছু পাঠায় না,
শুধু কাকে কী পাঠানো হলো মনে রাখে, যাতে পরীক্ষা করা যায়।

আসল ইমেইল পাঠাতে হলে (Gmail অ্যাকাউন্ট দিয়ে, সম্পূর্ণ ফ্রি):
১. বাবুর নিজের নামে একটা Gmail অ্যাকাউন্ট (বা আগে থেকে থাকা একটা) ব্যবহার করে
   Google অ্যাকাউন্টে "App Passwords" (অ্যাপ পাসওয়ার্ড) চালু করে একটা ১৬-অক্ষরের কোড নিতে হবে
   (সাধারণ Gmail পাসওয়ার্ড দিয়ে এটা কাজ করবে না, নিরাপত্তার জন্য আলাদা অ্যাপ-পাসওয়ার্ড লাগে)।
২. সেই ইমেইল ঠিকানা আর ১৬-অক্ষরের অ্যাপ-পাসওয়ার্ডটা রেন্ডারের এনভায়রনমেন্ট ভ্যারিয়েবলে বসাতে হবে
   (ADMIN_PASSWORD যেভাবে বসানো হয়েছে, ঠিক একইভাবে)।
৩. service.py-তে শুধু এই লাইনটা বদলাতে হবে:
     self.email = MockEmailGateway()   ->   self.email = SmtpEmailGateway(address=..., app_password=...)
"""
import smtplib
from email.mime.text import MIMEText


class MockEmailGateway:
    """পরীক্ষার জন্য: আসলে ইমেইল পাঠায় না, শুধু মনে রাখে। self.sent -> [{to, subject, text}, ...]"""
    def __init__(self):
        self.sent = []

    def send(self, to, subject, text):
        self.sent.append(dict(to=to, subject=subject, text=text))
        return dict(ok=True, provider_id=f'MOCKMAIL{len(self.sent)}')


class SmtpEmailGateway:
    """আসল Gmail (বা অন্য যেকোনো SMTP) দিয়ে ইমেইল পাঠানো।
    সতর্কতা: এই অনুশীলনের পরিবেশ থেকে বাইরের ইন্টারনেটে সরাসরি সংযোগ যাবে না;
    এটা শুধু আসল সার্ভারে (লাইভ হোস্টিংয়ে) কাজ করবে।"""
    def __init__(self, address, app_password, host='smtp.gmail.com', port=465):
        self.address, self.app_password, self.host, self.port = address, app_password, host, port

    def send(self, to, subject, text):
        msg = MIMEText(text, 'plain', 'utf-8')
        msg['Subject'] = subject
        msg['From'] = self.address
        msg['To'] = to
        with smtplib.SMTP_SSL(self.host, self.port, timeout=10) as s:
            s.login(self.address, self.app_password)
            s.sendmail(self.address, [to], msg.as_string())
        return dict(ok=True)
