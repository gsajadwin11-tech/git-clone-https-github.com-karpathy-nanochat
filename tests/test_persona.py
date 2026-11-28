import sqlite3
import unittest
from sara.core.persona import SaraKnowledgeBank, SARA_IDENTITY
from sara.core.chat import LocalChatService
from sara.core.owner_access import AccessContext, OwnerAccessPolicy

class FakeRuntime:
    def __init__(self): self.calls=[]
    def generate(self, prompt, system=''):
        self.calls.append((prompt, system))
        return 'جانم، من سارا هستم.'

class SaraPersonaTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:', check_same_thread=False)
        self.bank=SaraKnowledgeBank(self.db)
    def tearDown(self): self.db.close()
    def test_identity_is_stable_and_explicit(self):
        prompt=self.bank.identity_prompt()
        self.assertIn('تو سارا هستی', prompt)
        self.assertEqual(SARA_IDENTITY['name'], 'سارا')
    def test_unapproved_fact_is_not_retrieved(self):
        self.bank.add_fact('preference','پاسخ فارسی باشد',source='user',approved=False)
        self.assertEqual(self.bank.search('فارسی'), [])
    def test_approved_fact_is_retrieved(self):
        self.bank.add_fact('preference','پاسخ فارسی و صمیمی باشد',source='user explicit',approved=True)
        self.assertEqual(len(self.bank.search('فارسی')),1)
    def test_project_scoped_fact_not_leaked(self):
        self.bank.add_fact('project','ساختار ماژول الف',source='user',approved=True,project='P1')
        self.assertEqual(self.bank.search('ماژول',project='P2'), [])
        self.assertEqual(len(self.bank.search('ماژول',project='P1')),1)
    def test_chat_history_survives_service_restart(self):
        runtime=FakeRuntime()
        policy=OwnerAccessPolicy(self.db); policy.configure_owner_pin("735192","735192")
        owner=policy.context
        first=LocalChatService(runtime,knowledge=self.bank,session_id='s1',access_policy=policy)
        first.respond('سلام', access_context=owner)
        second=LocalChatService(runtime,knowledge=self.bank,session_id='s1',access_policy=policy)
        self.assertEqual(len(second.history),0)  # owner history is never preloaded into guest UI
        second.respond('ادامه بده', access_context=owner)
        self.assertIn('سلام',runtime.calls[-1][0])
    def test_model_receives_stable_identity_and_relevant_knowledge(self):
        self.bank.add_fact('preference','کاربر پاسخ فارسی را ترجیح می‌دهد',source='explicit user statement',approved=True)
        policy=OwnerAccessPolicy(self.db); policy.configure_owner_pin("735192","735192")
        runtime=FakeRuntime(); chat=LocalChatService(runtime,knowledge=self.bank,access_policy=policy)
        chat.respond('فارسی جواب بده', access_context=policy.context)
        self.assertIn('تو سارا هستی',runtime.calls[0][1])
        self.assertIn('کاربر پاسخ فارسی',runtime.calls[0][0])

if __name__ == '__main__': unittest.main()
