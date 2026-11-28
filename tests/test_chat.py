import unittest
from sara.core.chat import LocalChatService, SARA_FRIENDLY_SYSTEM
from sara.core.owner_access import OwnerAccessPolicy

class FakeRuntime:
    def __init__(self): self.calls=[]
    def generate(self, prompt, system=''):
        self.calls.append((prompt, system))
        return 'جانم، پاسخ آزمایشی سارا.'

class ChatTests(unittest.TestCase):
    def test_guest_uses_formal_persona_by_default(self):
        runtime=FakeRuntime(); chat=LocalChatService(runtime)
        answer=chat.respond('سلام سارا')
        self.assertIn('سارا', answer)
        self.assertIn('مهمان', runtime.calls[0][1])
        self.assertIn('رسمی', runtime.calls[0][1])

    def test_history_is_passed_to_next_turn(self):
        runtime=FakeRuntime(); chat=LocalChatService(runtime)
        chat.respond('من اسم پروژه را سارا گذاشتم')
        chat.respond('اسم پروژه چه بود؟')
        self.assertIn('من اسم پروژه را سارا گذاشتم', runtime.calls[1][0])

    def test_empty_message_rejected(self):
        chat=LocalChatService(FakeRuntime())
        with self.assertRaises(ValueError): chat.respond('   ')

    def test_persona_can_change_without_changing_model(self):
        runtime=FakeRuntime(); chat=LocalChatService(runtime)
        chat.set_persona('تو یک مهندس ارشد هستی')
        chat.respond('تحلیل کن')
        self.assertIn('تو سارا هستی', runtime.calls[0][1])
        self.assertIn('حالت تخصصی موقت: تو یک مهندس ارشد هستی', runtime.calls[0][1])

    def test_history_reset(self):
        runtime=FakeRuntime(); chat=LocalChatService(runtime)
        chat.respond('سلام'); chat.reset(); chat.respond('دوباره سلام')
        self.assertEqual(runtime.calls[1][0], 'کاربر: دوباره سلام\nسارا:')

if __name__ == '__main__': unittest.main()

class KnowledgeMessageReplacementTests(unittest.TestCase):
    def test_replace_messages_rebuilds_only_selected_session(self):
        import sqlite3
        from sara.core.persona import SaraKnowledgeBank
        db = sqlite3.connect(":memory:")
        bank = SaraKnowledgeBank(db)
        bank.save_message("owner", "user", "متن قدیمی")
        bank.save_message("guest", "user", "پیام مهمان")
        bank.replace_messages("owner", [("user", "متن ویرایش‌شده"), ("assistant", "پاسخ تازه")])
        self.assertEqual(bank.recent_messages("owner", 10), [("user", "متن ویرایش‌شده"), ("assistant", "پاسخ تازه")])
        self.assertEqual(bank.recent_messages("guest", 10), [("user", "پیام مهمان")])
        db.close()
