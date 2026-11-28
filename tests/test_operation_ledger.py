import tempfile
import unittest
from pathlib import Path
from sara.core.operation_ledger import OperationLedger

class OperationLedgerTests(unittest.TestCase):
    def test_requires_approval_before_start(self):
        with tempfile.TemporaryDirectory() as d:
            ledger = OperationLedger(Path(d) / 'ops.db')
            ledger.prepare('k1', 'submit_quote', 'hash1', approval_required=True)
            with self.assertRaises(PermissionError):
                ledger.start('k1')
            ledger.approve('k1')
            self.assertEqual(ledger.start('k1').status, 'executing')
            self.assertEqual(ledger.finish('k1', 'confirmed', 'receipt-1').status, 'confirmed')
            ledger.close()

    def test_same_key_is_idempotent_but_payload_conflict_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            ledger = OperationLedger(Path(d) / 'ops.db')
            first = ledger.prepare('k1', 'upload_document', 'sha256-a')
            again = ledger.prepare('k1', 'upload_document', 'sha256-a')
            self.assertEqual(first.operation_key, again.operation_key)
            with self.assertRaises(ValueError):
                ledger.prepare('k1', 'upload_document', 'sha256-b')
            ledger.close()

    def test_uncertain_operations_are_never_silently_restarted(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'ops.db'
            ledger = OperationLedger(path)
            ledger.prepare('k1', 'submit_bid', 'payload', approval_required=False)
            ledger.start('k1')
            ledger.finish('k1', 'uncertain', 'connection dropped after submit')
            self.assertEqual(ledger.list_pending_reconciliation()[0].status, 'uncertain')
            with self.assertRaises(RuntimeError):
                ledger.start('k1')
            ledger.reconcile('k1', 'confirmed', 'verified on destination')
            self.assertEqual(ledger.get('k1').status, 'confirmed')
            ledger.close()
            reopened = OperationLedger(path)
            self.assertEqual(reopened.get('k1').status, 'confirmed')
            reopened.close()

    def test_requires_existing_operation_and_valid_transition(self):
        with tempfile.TemporaryDirectory() as d:
            ledger = OperationLedger(Path(d) / 'ops.db')
            with self.assertRaises(KeyError):
                ledger.start('missing')
            ledger.prepare('k1', 'read_page', 'hash', approval_required=False)
            ledger.start('k1')
            with self.assertRaises(ValueError):
                ledger.finish('k1', 'prepared')
            ledger.close()

    def test_awaiting_approval_list_and_explicit_rejection(self):
        with tempfile.TemporaryDirectory() as d:
            ledger = OperationLedger(Path(d) / 'ops.db')
            ledger.prepare('wait-1', 'submit_tender', 'hash-a', approval_required=True)
            ledger.prepare('no-approval', 'read_page', 'hash-b', approval_required=False)
            ledger.prepare('already', 'award_contract', 'hash-c', approval_required=True)
            ledger.approve('already')
            waiting = [op.operation_key for op in ledger.list_awaiting_approval()]
            self.assertEqual(waiting, ['wait-1'])
            with self.assertRaises(ValueError):
                ledger.reject('wait-1', '')
            self.assertEqual(ledger.reject('wait-1', 'رد صریح مالک').status, 'failed')
            self.assertEqual(ledger.list_awaiting_approval(), [])
            with self.assertRaises(RuntimeError):
                ledger.reject('wait-1', 'رد دوباره')
            with self.assertRaises(RuntimeError):
                ledger.start('wait-1')
            ledger.close()

if __name__ == '__main__':
    unittest.main()
