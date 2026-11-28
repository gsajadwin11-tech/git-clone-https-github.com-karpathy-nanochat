import tempfile
import unittest
from pathlib import Path

from sara.core.sandbox import SandboxGate, SandboxUnavailable
from sara.core.store import MemoryStore


class SandboxGateTests(unittest.TestCase):
    def test_default_is_fail_closed(self):
        gate = SandboxGate()
        report = gate.assess()
        self.assertFalse(report["verified"])
        self.assertEqual(report["status"], "unverified")
        with self.assertRaises(SandboxUnavailable):
            gate.require({"action": "delete_batch"}, risk="high")
        with self.assertRaises(SandboxUnavailable):
            gate.require({"action": "system_change"}, risk="critical")
        self.assertEqual(gate.require({"action": "read_file"}, risk="low")["decision"], "allowed")

    def test_injected_verified_probe_allows_high_risk(self):
        probe = lambda: {"verified": True, "status": "verified",
                         "mechanism": "windows_sandbox", "detail": "test probe"}
        decision = SandboxGate(probe).require({"action": "run_unknown_binary"}, risk="high")
        self.assertEqual(decision["sandbox"]["mechanism"], "windows_sandbox")
        self.assertEqual(decision["decision"], "allowed")

    def test_invalid_probe_and_inputs(self):
        gate = SandboxGate(probe=lambda: "not-a-dict")
        self.assertFalse(gate.assess()["verified"])
        with self.assertRaises(ValueError):
            gate.require({}, risk="low")
        with self.assertRaises(ValueError):
            gate.require({"action": "x"}, risk="magic")

    def test_wired_into_store_without_claiming_sandbox(self):
        with tempfile.TemporaryDirectory() as d:
            store = MemoryStore(Path(d) / "db.sqlite3")
            self.assertFalse(store.sandbox_gate.assess()["verified"])
            store.close()


if __name__ == "__main__":
    unittest.main()
