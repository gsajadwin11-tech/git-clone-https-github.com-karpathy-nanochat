import json, tempfile, unittest
from pathlib import Path
from sara.core.training_manager import TrainingManager, QLoRAConfig

class TrainingManagerTests(unittest.TestCase):
    def test_config_validation(self):
        with self.assertRaises(ValueError): QLoRAConfig(max_steps=0).validate()
        with self.assertRaises(ValueError): QLoRAConfig(batch_size=2).validate()

    def test_dataset_validation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'data.jsonl'
            p.write_text(json.dumps({'prompt':'question','completion':'answer'})+'\n',encoding='utf-8')
            result=TrainingManager.validate_dataset(p)
            self.assertTrue(result['valid']); self.assertEqual(result['rows'],1)
            p.write_text('{broken}\n',encoding='utf-8')
            self.assertFalse(TrainingManager.validate_dataset(p)['valid'])

    def test_plan_never_starts_training_and_saves(self):
        with tempfile.TemporaryDirectory() as d:
            manager=TrainingManager(d)
            plan=manager.create_plan()
            self.assertFalse(plan['training_started'])
            self.assertFalse(plan['can_start'])
            saved=manager.save_plan(plan)
            self.assertTrue(saved.exists())

    def test_training_requires_explicit_confirmation(self):
        with tempfile.TemporaryDirectory() as d:
            manager=TrainingManager(d)
            p=Path(d)/'config.json'; p.write_text(json.dumps({'base_model':'x'}),encoding='utf-8')
            with self.assertRaises(PermissionError): manager.run_training(p)

if __name__=='__main__': unittest.main()
