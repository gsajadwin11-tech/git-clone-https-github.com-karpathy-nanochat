import tempfile, unittest, struct
from pathlib import Path
from sara.core.model_management import ModelRegistry, ModelSpec, ModelRouter
from sara.core.hardware import HardwareProfile, HardwareProfiler
from sara.core.project_planner import ProjectPlan
from sara.core.recovery import RecoveryManager
from sara.core.policy_engine import PolicyEngine, QualityGate
from sara.core.project_planner import ProjectScaleManager

class AutonomyFoundationTests(unittest.TestCase):
    def test_registry_persists_and_routes(self):
        with tempfile.TemporaryDirectory() as d:
            model=Path(d)/'m.gguf'; model.write_bytes(b'GGUF'+struct.pack('<IQQ',3,1,0)+b'\x00'*16)
            reg=ModelRegistry(Path(d)/'models.json')
            reg.add(ModelSpec('m1','small',str(model),roles=('coder',),size_gb=3))
            reg.assign('coder','m1')
            loaded=ModelRegistry(Path(d)/'models.json')
            self.assertEqual(loaded.candidates('coder')[0].model_id,'m1')
            self.assertEqual(ModelRouter(loaded,vram_gb=8).choose('coder').model_id,'m1')

    def test_registry_rejects_invalid_gguf_header(self):
        with tempfile.TemporaryDirectory() as d:
            model=Path(d)/'broken.gguf'; model.write_bytes(b'GGUF'+struct.pack('<IQQ',99,1,0))
            registry=ModelRegistry(Path(d)/'models.json')
            with self.assertRaisesRegex(ValueError, 'version'):
                registry.add(ModelSpec('broken','Broken',str(model)))
            self.assertNotIn('broken', registry.models)

    def test_router_rejects_model_over_vram_budget(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'m.gguf'; p.write_bytes(b'GGUF'+struct.pack('<IQQ',3,1,0)+b'\x00'*16)
            r=ModelRegistry(Path(d)/'r.json'); r.add(ModelSpec('big','big',str(p),roles=('coder',),size_gb=9))
            self.assertIsNone(ModelRouter(r,vram_gb=8).choose('coder'))

    def test_hardware_profile_cache_and_placement(self):
        with tempfile.TemporaryDirectory() as d:
            profiler=HardwareProfiler(Path(d)/'hw.json')
            p=HardwareProfile('test','cpu',16,32,'RTX',8)
            profiler.cache_path.write_text(__import__('json').dumps(p.to_dict()))
            self.assertEqual(profiler.profile().vram_total_gb,8)
            plan=profiler.placement_plan(p,[{'model_id':'a','size_gb':5},{'model_id':'b','size_gb':4}])
            self.assertEqual(plan['gpu_models'],['a'])
            self.assertEqual(plan['cpu_models'],['b'])

    def test_project_plan_requires_test_and_acceptance(self):
        good='''{"project_name":"x","request_summary":"x","modules":[{"module_id":"a","name":"A","purpose":"p","dependencies":[],"acceptance_criteria":["works"],"test_strategy":["unit"]}]}'''
        self.assertTrue(ProjectPlan.from_json(good).validate())
        bad=good.replace('["unit"]','[]')
        with self.assertRaises(ValueError): ProjectPlan.from_json(bad)

    def test_recovery_researches_before_switching_and_validates(self):
        events=[]
        class M:
            def __init__(self, model_id): self.model_id=model_id
        def research(err): events.append('research'); return {'finding':'untrusted'}
        def choose(role, excluded): events.append('choose'); return None if 'alt' in excluded else M('alt')
        def execute(model, findings): events.append(('execute',model.model_id,findings)); return {'ok':True}
        manager=RecoveryManager(2)
        result=manager.recover('coder','bad','boom',research,choose,execute,lambda x:x.get('ok'))
        self.assertTrue(result['ok']); self.assertEqual(events[0],'research')


    def test_policy_precedence_and_tool_guard(self):
        policy=PolicyEngine()
        selected=policy.resolve_instruction([{"source":"retrieved_content"},{"source":"user_instruction"}])
        self.assertEqual(selected["source"],"user_instruction")
        with tempfile.TemporaryDirectory() as d:
            guard=policy.tool_guard(d)
            self.assertFalse(guard.check("delete_file",Path(d)/"x").allowed)
            self.assertFalse(guard.check("write_file",Path(d)/"x",destructive=True).allowed)
            self.assertTrue(guard.check("write_file",Path(d)/"x").allowed)

    def test_release_gate_and_project_scale(self):
        self.assertFalse(QualityGate.can_release({"unit":True,"integration":False},True).allowed)
        self.assertTrue(QualityGate.can_release({"unit":True},True).allowed)
        assessment=ProjectScaleManager.assess("build a system",expected_modules=20,external_integrations=4)
        self.assertIn(assessment.scale,["large","very_large"])
        self.assertTrue(assessment.require_integration_test_per_milestone)

if __name__=='__main__': unittest.main()
