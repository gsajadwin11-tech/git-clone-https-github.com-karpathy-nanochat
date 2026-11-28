import tempfile
import unittest
from pathlib import Path
from sara.core.resilience import ResilienceEngine

class ResilienceEngineTests(unittest.TestCase):
    def test_breaker_opens_and_persists_across_restart(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'resilience.sqlite3'
            engine = ResilienceEngine(path, failure_threshold=2, recovery_timeout_seconds=3600)
            self.assertTrue(engine.allow_request('model-a'))
            engine.record_failure('model-a', 'timeout')
            self.assertEqual(engine.state('model-a').state, 'closed')
            engine.record_failure('model-a', 'timeout')
            self.assertEqual(engine.state('model-a').state, 'open')
            self.assertFalse(engine.allow_request('model-a'))
            engine.close()
            reopened = ResilienceEngine(path, failure_threshold=2, recovery_timeout_seconds=3600)
            self.assertEqual(reopened.state('model-a').state, 'open')
            self.assertEqual(len(reopened.incidents('model-a')), 2)
            reopened.close()

    def test_success_resets_breaker(self):
        with tempfile.TemporaryDirectory() as d:
            engine = ResilienceEngine(Path(d) / 'r.db', failure_threshold=1)
            engine.record_failure('web', '503')
            self.assertEqual(engine.state('web').state, 'open')
            self.assertEqual(engine.record_success('web').state, 'closed')
            self.assertEqual(engine.state('web').failures, 0)
            engine.close()

    def test_retry_gate_blocks_non_idempotent_without_key(self):
        decision = ResilienceEngine.retry_decision(operation='submit_bid', attempt=1,
            max_attempts=3, transient=True, idempotent=False)
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, 'non_idempotent_operation_requires_idempotency_key_or_human_review')

    def test_retry_gate_allows_bounded_idempotent_retry(self):
        decision = ResilienceEngine.retry_decision(operation='read_page', attempt=1,
            max_attempts=3, transient=True, idempotent=True)
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.attempt, 2)

    def test_retry_gate_stops_non_transient_and_exhausted(self):
        self.assertFalse(ResilienceEngine.retry_decision(operation='x', attempt=1,
            max_attempts=3, transient=False, idempotent=True).allowed)
        self.assertFalse(ResilienceEngine.retry_decision(operation='x', attempt=3,
            max_attempts=3, transient=True, idempotent=True).allowed)

if __name__ == '__main__':
    unittest.main()
