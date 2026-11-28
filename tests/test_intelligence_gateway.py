import tempfile, unittest
from pathlib import Path
from sara.core.intelligence_gateway import IntelligenceGateway, ProviderSpec

class Fake:
    def generate(self, prompt, system=''): return f'{system}:{prompt}'

class GatewayTests(unittest.TestCase):
    def test_api_free_defaults_and_manual_teacher(self):
        with tempfile.TemporaryDirectory() as d:
            g=IntelligenceGateway.default_api_free(Path(d)/'gateway.json')
            self.assertIn('chatgpt_teacher_bridge',g.providers)
            self.assertFalse(g.providers['chatgpt_teacher_bridge'].requires_api_key)
            g.route('teaching','chatgpt_teacher_bridge')
            with self.assertRaisesRegex(RuntimeError,'adapter is not attached'):
                g.generate('teaching','teach me')

    def test_injected_local_adapter(self):
        with tempfile.TemporaryDirectory() as d:
            g=IntelligenceGateway(Path(d)/'gateway.json')
            g.register_provider(ProviderSpec('local','Local','local_runtime',roles=('chat',)),Fake())
            g.route('chat','local')
            self.assertEqual(g.generate('chat','hello','system'),'system:hello')

    def test_key_required_provider_blocked_in_api_free_mode(self):
        with tempfile.TemporaryDirectory() as d:
            g=IntelligenceGateway(Path(d)/'gateway.json')
            g.register_provider(ProviderSpec('paid','Paid','external_adapter',requires_api_key=True),Fake())
            g.route('chat','paid')
            with self.assertRaisesRegex(RuntimeError,'requires credentials'):
                g.generate('chat','hello')

    def test_role_restriction(self):
        with tempfile.TemporaryDirectory() as d:
            g=IntelligenceGateway(Path(d)/'gateway.json')
            g.register_provider(ProviderSpec('p','P','local_runtime',roles=('coding',)))
            with self.assertRaises(ValueError): g.route('chat','p')

if __name__=='__main__': unittest.main()
