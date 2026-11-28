import json, tempfile, unittest
from pathlib import Path
from sara.core.capability_registry import Capability, CapabilityRegistry

class CapabilityRegistryTests(unittest.TestCase):
    def test_seed_and_summary_are_persisted(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'capabilities.json'
            first = CapabilityRegistry(path)
            self.assertGreaterEqual(first.summary()['total'], 8)
            self.assertEqual(first.get('multi_agent_orchestrator').state, 'partial')
            second = CapabilityRegistry(path)
            self.assertEqual(second.summary(), first.summary())

    def test_law_baseline_capabilities_are_seeded_and_existing_states_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'capabilities.json'
            registry = CapabilityRegistry(path)
            self.assertEqual(registry.get('tender_management').state, 'partial')
            self.assertEqual(registry.get('visual_qa').state, 'partial')
            self.assertEqual(registry.get('sara_teacher').state, 'partial')
            registry.upsert(Capability('sara_teacher', 'معلم سارا', 'implemented', evidence=('owner accepted test',)))
            reloaded = CapabilityRegistry(path)
            self.assertEqual(reloaded.get('sara_teacher').state, 'implemented')
            self.assertEqual(reloaded.get('tender_management').state, 'partial')

    def test_planned_workflow_baseline_upgrades_without_overriding_custom_state(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'capabilities.json'
            registry = CapabilityRegistry(path)
            for cid in ('tender_management', 'rfq_procurement', 'command_center'):
                self.assertEqual(registry.get(cid).state, 'partial')
                self.assertTrue(registry.get(cid).evidence)
                self.assertTrue(registry.get(cid).limitations)
            # A pristine planned baseline from an older registry is upgraded once.
            from sara.core.capability_registry import _WORKFLOW_MIGRATION
            old = _WORKFLOW_MIGRATION['rfq_procurement']['old_description']
            registry.upsert(Capability('rfq_procurement', 'استعلام و تأمین', 'planned', old))
            self.assertEqual(CapabilityRegistry(path).get('rfq_procurement').state, 'partial')
            # An owner-customized entry is never rewritten by the migration.
            registry.upsert(Capability('rfq_procurement', 'استعلام و تأمین', 'planned', old,
                                       evidence=('owner note',)))
            self.assertEqual(CapabilityRegistry(path).get('rfq_procurement').state, 'planned')

    def test_command_center_ui_migration_upgrades_untouched_baseline(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'capabilities.json'
            registry = CapabilityRegistry(path)
            item = registry.get('command_center')
            self.assertIn('MainWindow command center tab', item.integration_points)
            self.assertIn('command center UI contract tests', item.evidence)
            from sara.core.capability_registry import _COMMAND_CENTER_UI_MIGRATION
            spec = _COMMAND_CENTER_UI_MIGRATION
            registry.upsert(Capability('command_center', item.name, 'partial',
                                       spec['old_description'],
                                       evidence=spec['old_evidence'],
                                       limitations=item.limitations))
            reloaded = CapabilityRegistry(path).get('command_center')
            self.assertEqual(reloaded.description, item.description)
            self.assertIn('command center UI contract tests', reloaded.evidence)

    def test_law_status_vocabulary_is_supported(self):
        with tempfile.TemporaryDirectory() as d:
            registry = CapabilityRegistry(Path(d) / 'capabilities.json')
            for state in ('missing', 'unverified', 'verified'):
                registry.upsert(Capability(f'law_{state}', state, state))
                self.assertEqual(registry.get(f'law_{state}').state, state)

    def test_law_1_4_cad_capabilities_are_seeded_with_honest_states(self):
        with tempfile.TemporaryDirectory() as d:
            registry = CapabilityRegistry(Path(d) / 'capabilities.json')
            expected = {
                'electrical_cad_core': 'implemented',
                'electrical_topology_engine': 'implemented',
                'electrical_rules_reporting': 'partial',
                'electrical_cad_editor': 'designed',
                'electrical_file_exchange': 'blocked',
                'crane_engineering_calculations': 'partial',
                'crane_cad_file_reading': 'partial',
                'crane_cad_application_link': 'blocked',
                'image_to_cad': 'partial',
            }
            for capability_id, state in expected.items():
                self.assertEqual(registry.get(capability_id).state, state)
                self.assertTrue(registry.get(capability_id).limitations)
            self.assertEqual(CapabilityRegistry(Path(d) / 'capabilities.json').summary(),
                             registry.summary())

    def test_upsert_validates_state_and_persists(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'capabilities.json'
            registry = CapabilityRegistry(path)
            registry.upsert(Capability('custom', 'Custom', 'tested', evidence=('unit test',)))
            self.assertEqual(CapabilityRegistry(path).get('custom').state, 'tested')
            with self.assertRaises(ValueError):
                registry.upsert(Capability('bad', 'Bad', 'magic'))

    def test_corrupt_file_is_not_overwritten_during_load(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'capabilities.json'
            path.write_text('{bad', encoding='utf-8')
            registry = CapabilityRegistry(path)
            self.assertEqual(registry.list(), [])
            self.assertEqual(path.read_text(encoding='utf-8'), '{bad')
