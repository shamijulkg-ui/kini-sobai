"""সাহায্য ও যোগাযোগ — মেসেঞ্জারের মতো দুই-মুখী চ্যাট। প্রতিটা সদস্য/দোকানদারের জন্য অ্যাডমিনের সাথে
একটাই চলমান থ্রেড — সে বার্তা পাঠাতে পারে, অ্যাডমিন সেই থ্রেডেই উত্তর দেয়, আবার সে উত্তর দিতে পারে।
প্রতিটা থ্রেড একদম আলাদা — একজনের চ্যাট অন্যজন (অন্য কাস্টমার/দোকানদার) দেখতে পায় না, শুধু অ্যাডমিন সব দেখে।
"""
from dataclasses import dataclass, field


@dataclass
class ChatMessage:
    sender: str    # 'user' | 'admin'
    text: str
    at: object = None


@dataclass
class SupportThread:
    id: str
    sender_type: str   # 'member' | 'supplier'
    sender_id: str
    messages: list = field(default_factory=list)


class Support:
    def __init__(self):
        self.threads = {}

    def _thread_id(self, sender_type, sender_id):
        return f'{sender_type}:{sender_id}'

    def _get_or_create(self, sender_type, sender_id):
        if sender_type not in ('member', 'supplier'):
            raise ValueError('sender_type member অথবা supplier হতে হবে')
        if not sender_id:
            raise ValueError('পাঠানোর আইডি লাগবে')
        tid = self._thread_id(sender_type, sender_id)
        if tid not in self.threads:
            self.threads[tid] = SupportThread(id=tid, sender_type=sender_type, sender_id=sender_id)
        return self.threads[tid]

    @staticmethod
    def _clean_text(text):
        text = (text or '').strip()
        if not text:
            raise ValueError('বার্তা লিখতে হবে')
        if len(text) > 2000:
            raise ValueError('বার্তা অনেক বড়, একটু ছোট করো')
        return text

    def send_user_message(self, sender_type, sender_id, text, now):
        text = self._clean_text(text)
        th = self._get_or_create(sender_type, sender_id)
        th.messages.append(ChatMessage(sender='user', text=text, at=now))

    def send_admin_reply(self, sender_type, sender_id, text, now):
        text = self._clean_text(text)
        tid = self._thread_id(sender_type, sender_id)
        if tid not in self.threads:
            raise ValueError('এই থ্রেড পাওয়া যায়নি')
        self.threads[tid].messages.append(ChatMessage(sender='admin', text=text, at=now))

    def thread_for(self, sender_type, sender_id):
        return self.threads.get(self._thread_id(sender_type, sender_id))

    def all_threads(self):
        """সর্বশেষ বার্তা অনুযায়ী সাজানো — নতুন বার্তা উপরে।"""
        return sorted(self.threads.values(), key=lambda t: t.messages[-1].at, reverse=True)

    def pending_reply_count(self):
        """যেসব থ্রেডে সর্বশেষ বার্তাটা ব্যবহারকারীর পাঠানো (অ্যাডমিনের উত্তরের অপেক্ষায়)।"""
        return sum(1 for t in self.threads.values() if t.messages and t.messages[-1].sender == 'user')
