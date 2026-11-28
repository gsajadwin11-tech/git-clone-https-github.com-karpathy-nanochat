import tempfile, unittest
from pathlib import Path
from sara.core.operation_ledger import OperationLedger
from sara.core.capability_registry import CapabilityRegistry
from sara.core.tool_gateway import ToolExecutionGateway, ToolSpec

class ToolGatewayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.ledger = OperationLedger(root / 'ops.sqlite3')
        self.registry = CapabilityRegistry(root / 'caps.json')
        self.gateway = ToolExecutionGateway(self.ledger, self.registry, root)
        self.calls = []
        self.gateway.register(ToolSpec('safe_echo', 'identity_memory', 'echo',
                                       lambda value: self.calls.append(value) or value,
                                       approval_required=False))
        self.gateway.register(ToolSpec('danger', 'identity_memory', 'danger',
                                       lambda: self.calls.append('danger') or 'done',
                                       approval_required=True, destructive=True))

    def tearDown(self):
        self.ledger.close(); self.tmp.cleanup()

    def test_registered_safe_tool_executes_once(self):
        result = self.gateway.execute('safe_echo', 'op-1', {'value': 'hello'})
        self.assertEqual(result.status, 'confirmed')
        self.assertEqual(self.calls, ['hello'])
        again = self.gateway.execute('safe_echo', 'op-1', {'value': 'hello'})
        self.assertEqual(again.status, 'already_completed')
        self.assertEqual(self.calls, ['hello'])

    def test_destructive_tool_waits_for_approval_then_runs(self):
        pending = self.gateway.execute('danger', 'op-2', {})
        self.assertEqual(pending.status, 'awaiting_approval')
        self.assertEqual(self.calls, [])
        done = self.gateway.execute('danger', 'op-2', {}, approved=True)
        self.assertEqual(done.status, 'confirmed')
        self.assertEqual(self.calls, ['danger'])

    def test_operation_key_cannot_be_reused_for_different_payload(self):
        self.gateway.execute('safe_echo', 'op-3', {'value': 'a'})
        with self.assertRaisesRegex(ValueError, 'conflict'):
            self.gateway.execute('safe_echo', 'op-3', {'value': 'b'})

    def test_callback_error_becomes_uncertain_not_retryable(self):
        def partial_then_error():
            self.calls.append('side-effect')
            raise RuntimeError('connection lost after request')
        self.gateway.register(ToolSpec('flaky', 'identity_memory', 'flaky',
                                       partial_then_error, approval_required=False))
        first = self.gateway.execute('flaky', 'op-4', {})
        self.assertEqual(first.status, 'uncertain')
        second = self.gateway.execute('flaky', 'op-4', {})
        self.assertEqual(second.status, 'reconciliation_required')
        self.assertEqual(self.calls, ['side-effect'])

    def test_target_must_remain_inside_workspace(self):
        self.gateway.register(ToolSpec('write_target', 'identity_memory', 'write',
                                       lambda path: path, approval_required=False,
                                       target_arg='path'))
        with self.assertRaisesRegex(PermissionError, 'escapes'):
            self.gateway.execute('write_target', 'op-7', {'path': str(Path(self.tmp.name).parent / 'outside.txt')})

    def test_unknown_or_disabled_capability_is_blocked(self):
        with self.assertRaises(KeyError):
            self.gateway.execute('missing', 'op-5', {})
        from sara.core.capability_registry import Capability
        self.registry.upsert(Capability('blocked_cap', 'Blocked', 'blocked'))
        self.gateway.register(ToolSpec('blocked_tool', 'blocked_cap', 'blocked', lambda: 1))
        with self.assertRaises(PermissionError):
            self.gateway.execute('blocked_tool', 'op-6', {})
