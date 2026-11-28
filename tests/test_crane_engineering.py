import unittest

from sara.cad.crane import (
    CalculationInputError, CalculationRecord, CraneAnalysis, CraneEngineer,
    Quantity, q,
)


class QuantityTests(unittest.TestCase):
    def test_unit_conversion_and_validation(self):
        self.assertAlmostEqual(q(1, "t", "mass").base_value(), 1000.0)
        self.assertAlmostEqual(q(2500, "mm^4", "inertia").base_value(), 2.5e-9)
        self.assertAlmostEqual(q(1, "m/min", "speed").base_value(), 1 / 60)
        with self.assertRaises(CalculationInputError):
            q(1, "kg", "length").base_value()
        with self.assertRaises(CalculationInputError):
            q(-1, "kg", "mass").require(positive=True)
        with self.assertRaises(CalculationInputError):
            q(float("nan"), "kg", "mass").require()


class CraneCalculationTests(unittest.TestCase):
    def assert_record_shape(self, record):
        self.assertIsInstance(record, CalculationRecord)
        self.assertTrue(record.equations)
        self.assertTrue(record.assumptions)
        self.assertTrue(record.units)
        self.assertTrue(record.sources)
        self.assertIn("passed", record.independent_check)
        self.assertEqual(record.status, "preliminary_calculation")
        self.assertTrue(record.limitations)

    def test_wheel_loads_positive_checks_and_static_equilibrium(self):
        record = CraneEngineer.wheel_loads(
            payload_kg=10000, trolley_mass_kg=3000, bridge_mass_kg=20000,
            span_m=20, trolley_position_m=10, wheels_per_side=2, dynamic_factor=1.1,
            sources=("project load schedule rev. A",),
        )
        self.assert_record_shape(record)
        self.assertTrue(record.independent_check["passed"])
        self.assertAlmostEqual(record.result["reaction_left_N"]["value"],
                               record.result["reaction_right_N"]["value"], places=3)
        self.assertAlmostEqual(record.result["wheel_load_left_N"]["value"] * 2,
                               record.result["reaction_left_N"]["value"])
        with self.assertRaises(CalculationInputError):
            CraneEngineer.wheel_loads(payload_kg=1000, trolley_mass_kg=0, bridge_mass_kg=0,
                                      span_m=10, trolley_position_m=11, wheels_per_side=2,
                                      dynamic_factor=1.0)
        with self.assertRaises(CalculationInputError):
            CraneEngineer.wheel_loads(payload_kg=1000, trolley_mass_kg=0, bridge_mass_kg=0,
                                      span_m=10, trolley_position_m=5, wheels_per_side=2,
                                      dynamic_factor=0.9)

    def test_girder_deflection_dimensions_and_limit(self):
        record = CraneEngineer.girder_deflection(point_load_N=100000, span_m=10,
                                                 E_MPa=210000, I_mm4=4e8)
        self.assert_record_shape(record)
        self.assertTrue(record.independent_check["passed"])
        self.assertAlmostEqual(record.result["deflection_m"]["value"], 100000 * 1000 /
                               (48 * 210000e6 * 4e8 * 1e-12), places=8)
        limited = CraneEngineer.girder_deflection(point_load_N=100000, span_m=10,
                                                  E_MPa=210000, I_mm4=4e8, limit_ratio=500)
        self.assertFalse(limited.independent_check["limit_passed"])
        self.assertAlmostEqual(limited.result["limit_mm"]["value"], 20.0)
        with self.assertRaises(CalculationInputError):
            CraneEngineer.girder_deflection(point_load_N=-1, span_m=10, E_MPa=210000, I_mm4=4e8)

    def test_hoist_and_travel_calculations(self):
        rope = CraneEngineer.rope_tension(payload_N=100000, reeving_parts=4, efficiency=0.95)
        self.assertAlmostEqual(rope.result["rope_tension_N"]["value"], 100000 / (4 * 0.95))
        self.assertTrue(rope.independent_check["passed"])
        torque = CraneEngineer.drum_torque(rope_tension_N=10000, drum_diameter_m=0.4, efficiency=0.95)
        self.assertAlmostEqual(torque.result["drum_torque_Nm"]["value"], 10000 * 0.4 / (2 * 0.95))
        power = CraneEngineer.hoist_power(rope_tension_N=10000, rope_speed_mps=0.5, efficiency=0.9)
        self.assertAlmostEqual(power.result["hoist_power_W"]["value"], 10000 * 0.5 / 0.9)
        travel = CraneEngineer.travel_power(total_mass_kg=50000, rolling_resistance=0.02,
                                            speed_mps=1, efficiency=0.9)
        self.assertAlmostEqual(travel.result["travel_force_N"]["value"], 50000 * 9.80665 * 0.02)
        self.assertTrue(travel.independent_check["passed"])

    def test_safety_factor_and_fatigue_do_not_infer_standards(self):
        missing = CraneEngineer.rope_safety_factor(min_breaking_force_N=600000, tension_N=100000)
        self.assertEqual(missing.status, "insufficient_standard_source")
        self.assertEqual(missing.confidence_label, "none")
        checked = CraneEngineer.rope_safety_factor(min_breaking_force_N=600000, tension_N=100000,
                                                   required_factor=5, sources=("project spec",))
        self.assertTrue(checked.independent_check["required_factor_passed"])
        fatigue = CraneEngineer.fatigue_duty(cycles=1_000_000, class_label="A5")
        self.assertEqual(fatigue.status, "insufficient_standard_source")
        sourced = CraneEngineer.fatigue_duty(cycles=1_000_000, class_label="A5",
                                             sources=("project duty spec rev B",))
        self.assertEqual(sourced.result["classification"]["value"], "A5")


class CraneAnalysisTests(unittest.TestCase):
    def test_report_is_auditable_and_never_grants_final_approval(self):
        analysis = CraneAnalysis(project_name="جرثقیل ۱۰ تن")
        analysis.add(CraneEngineer.wheel_loads(
            payload_kg=10000, trolley_mass_kg=3000, bridge_mass_kg=20000,
            span_m=20, trolley_position_m=10, wheels_per_side=2, dynamic_factor=1.1))
        analysis.add(CraneEngineer.rope_safety_factor(min_breaking_force_N=600000, tension_N=100000))
        report = analysis.report()
        self.assertEqual(report["design_stage"], "preliminary_calculation")
        self.assertEqual(report["status"], "requires_engineer_review")
        self.assertEqual(report["record_count"], 2)
        self.assertEqual(report["checks_passed"], 2)
        self.assertTrue(any(r["status"] == "insufficient_standard_source"
                            for r in report["records"]))
        self.assertTrue(report["open_questions"])
        with self.assertRaises(PermissionError):
            analysis.final_approval()
        with self.assertRaises(CalculationInputError):
            analysis.add({"name": "not a record"})


if __name__ == "__main__":
    unittest.main()
