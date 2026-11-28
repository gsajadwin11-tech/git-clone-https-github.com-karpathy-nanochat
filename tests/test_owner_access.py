import sqlite3
import unittest
from sara.core.owner_access import OwnerAccessPolicy, GUEST_CONTEXT
from sara.core.persona import SaraKnowledgeBank
from sara.core.chat import LocalChatService

class FakeRuntime:
    def __init__(self): self.calls=[]
    def generate(self, prompt, system=''):
        self.calls.append((prompt, system))
        return 'پاسخ آزمایشی'

class OwnerAccessTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:', check_same_thread=False)
        self.policy=OwnerAccessPolicy(self.db)
        self.bank=SaraKnowledgeBank(self.db)
    def tearDown(self): self.db.close()

    def test_default_is_guest_and_voice_does_not_authenticate(self):
        self.assertEqual(self.policy.context, GUEST_CONTEXT)
        self.assertFalse(self.policy.authenticate('123456'))
        self.assertFalse(self.policy.context.is_owner)

    def test_pin_setup_and_authentication(self):
        self.policy.configure_owner_pin('735192','735192')
        self.assertTrue(self.policy.context.is_owner)
        self.policy.logout()
        self.assertFalse(self.policy.context.is_owner)
        self.assertFalse(self.policy.authenticate('000000'))
        self.assertTrue(self.policy.authenticate('735192'))
        self.assertTrue(self.policy.authorize_owner(self.policy.context))

    def test_pin_requires_confirmation_and_minimum_length(self):
        with self.assertRaises(ValueError): self.policy.configure_owner_pin('1234','1234')
        with self.assertRaises(ValueError): self.policy.configure_owner_pin('123456','654321')

    def test_guest_does_not_receive_owner_memory_or_history(self):
        self.bank.add_fact('private','یادداشت محرمانه صاحب اصلی',source='user',approved=True)
        runtime=FakeRuntime(); chat=LocalChatService(runtime,knowledge=self.bank,session_id='main',access_policy=self.policy)
        chat.respond('یادداشت محرمانه')
        self.assertNotIn('یادداشت محرمانه صاحب اصلی',runtime.calls[-1][0])
        self.assertNotIn('حافظهٔ خصوصی صاحب اصلی',runtime.calls[-1][1])
        self.assertIn('مهمان',runtime.calls[-1][1])

    def test_owner_memory_is_available_only_after_authenticated_context(self):
        self.bank.add_fact('private','یادداشت محرمانه صاحب اصلی',source='user',approved=True)
        runtime=FakeRuntime(); chat=LocalChatService(runtime,knowledge=self.bank,session_id='main',access_policy=self.policy)
        self.policy.configure_owner_pin('735192','735192')
        chat.respond('یادداشت محرمانه',access_context=self.policy.context)
        self.assertIn('یادداشت محرمانه صاحب اصلی',runtime.calls[-1][0])
        self.assertIn('صاحب اصلی احراز هویت شده',runtime.calls[-1][1])


    def test_history_reload_switches_between_private_and_guest_partitions(self):
        runtime=FakeRuntime(); chat=LocalChatService(runtime,knowledge=self.bank,session_id='main',access_policy=self.policy)
        chat.respond('فقط مهمان')
        self.policy.configure_owner_pin('735192','735192')
        chat.respond('فقط صاحب اصلی',access_context=self.policy.context)
        chat.load_history(self.policy.context)
        self.assertIn('فقط صاحب اصلی',[m.content for m in chat.history])
        self.assertNotIn('فقط مهمان',[m.content for m in chat.history])
        self.policy.logout()
        chat.load_history(self.policy.context)
        self.assertIn('فقط مهمان',[m.content for m in chat.history])
        self.assertNotIn('فقط صاحب اصلی',[m.content for m in chat.history])

    def test_guest_and_owner_histories_are_separate(self):
        runtime=FakeRuntime(); chat=LocalChatService(runtime,knowledge=self.bank,session_id='main',access_policy=self.policy)
        chat.respond('پیام خصوصی')
        self.policy.configure_owner_pin('735192','735192')
        chat.respond('پیام صاحب اصلی',access_context=self.policy.context)
        self.policy.logout()
        chat.respond('پیام مهمان')
        guest_text=' '.join(x[1] for x in self.bank.recent_messages('main:guest'))
        owner_text=' '.join(x[1] for x in self.bank.recent_messages('main'))
        self.assertIn('پیام خصوصی',guest_text); self.assertIn('پیام مهمان',guest_text)
        self.assertNotIn('پیام صاحب اصلی',guest_text)
        self.assertIn('پیام صاحب اصلی',owner_text)

if __name__=='__main__': unittest.main()
