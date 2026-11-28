import tempfile
import unittest
from pathlib import Path

from sara.cad.electrical import (
    ApprovalRequired, IntegrityError, NumberingEngine, Project, RuleEngine,
    UnsupportedSchema, UndoStack, ValidationError, bill_of_materials,
    build_connectivity, cross_reference_report, load_project, save_project,
    terminal_report, wire_list,
)


def make_project(unverified: bool = False):
    project = Project(project_id="p-1", name="تابلو تست")
    page = project.add_page("صفحه ۱")
    symbol = project.add_symbol(
        name="کنتاکتور", family="KM", manufacturer="Sample", part_number="KM-01",
        source="manufacturer catalogue", license="reviewed-free", verified=not unverified,
        pin_labels=("A1", "A2", "13", "14"),
    )
    component = project.add_component(page.page_id, symbol.symbol_id, "KM1", 10, 20)
    pins = project.pins_of(component.component_id)
    return project, page, component, pins, symbol


class ElectricalCadCoreTests(unittest.TestCase):
    def test_stable_ids_survive_graphic_move_and_roundtrip(self):
        project, page, component, pins, symbol = make_project()
        second = project.add_component(page.page_id, symbol.symbol_id, "KM2", 30, 20)
        second_pins = project.pins_of(second.component_id)
        wire = project.add_wire(page.page_id, pins[0].pin_id, second_pins[0].pin_id, "L1")
        before = (component.component_id, wire.wire_id, pins[0].pin_id)

        project.move_component(component.component_id, 999, 999, rotation=90)
        self.assertEqual(component.component_id, before[0])
        self.assertEqual(wire.from_pin_id, before[2])
        self.assertEqual(project.pages[page.page_id].components[component.component_id].rotation, 90)

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "project.json"
            meta = save_project(project, path)
            self.assertNotEqual(meta["sha256"], "")
            loaded, info = load_project(path, expected_sha256=meta["sha256"])
            self.assertEqual(loaded.pages[page.page_id].wires[wire.wire_id].to_pin_id,
                             second_pins[0].pin_id)
            self.assertEqual(info["schema_version"], 1)
            self.assertEqual(loaded.revision, project.revision)

    def test_backup_is_unique_and_checksum_is_enforced(self):
        project, *_ = make_project()
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "project.json"
            first = save_project(project, path)
            project.revision = 2
            second = save_project(project, path)
            self.assertNotEqual(first["sha256"], second["sha256"])
            self.assertIsNotNone(second["backup"])
            self.assertNotEqual(first["backup"], second["backup"])
            self.assertTrue(Path(second["backup"]).exists())
            with self.assertRaises(IntegrityError):
                load_project(path, expected_sha256=first["sha256"])
            path.write_text('{"schema_version": 99, "project": {}}', encoding="utf-8")
            with self.assertRaises(UnsupportedSchema):
                load_project(path)

    def test_duplicate_ids_and_invalid_wires_are_rejected(self):
        project, page, component, pins, _ = make_project()
        wire = project.add_wire(page.page_id, pins[0].pin_id, pins[1].pin_id)
        with self.assertRaises(ValidationError):
            project.add_wire(page.page_id, pins[1].pin_id, pins[0].pin_id)
        with self.assertRaises(ValidationError):
            project.add_wire(page.page_id, pins[0].pin_id, "unknown-pin")
        self.assertEqual(len(page.wires), 1)
        self.assertEqual(wire.potential, "")
        with self.assertRaises(ValidationError):
            project.add_component(page.page_id, "missing-symbol")
        raw = project.to_dict()
        raw["symbols"]["sym-1"] = dict(raw["symbols"][next(iter(raw["symbols"]))])
        with self.assertRaises(IntegrityError):
            Project.from_dict(raw)


class ElectricalTopologyTests(unittest.TestCase):
    def test_crossing_without_junction_is_ambiguous_not_a_connection(self):
        project = Project(project_id="p", name="n")
        page = project.add_page("p1")
        symbol = project.add_symbol(name="term", source="s", license="l", verified=True,
                                    pin_labels=("1", "2"))
        tags = []
        for index, coords in enumerate(((0, 0), (10, 0), (5, -5), (5, 5))):
            c = project.add_component(page.page_id, symbol.symbol_id, f"X{index}", *coords)
            tags.append(project.pins_of(c.component_id))
        first = project.add_wire(page.page_id, tags[0][0].pin_id, tags[1][0].pin_id,
                                 points=((0, 0), (10, 0)))
        second = project.add_wire(page.page_id, tags[2][0].pin_id, tags[3][0].pin_id,
                                  points=((5, -5), (5, 5)))
        conn = build_connectivity(project)
        self.assertIn((first.wire_id, second.wire_id), conn.ambiguous_crossings)
        self.assertNotEqual(conn.pin_to_group[tags[0][0].pin_id],
                            conn.pin_to_group[tags[2][0].pin_id])
        findings = RuleEngine().evaluate(project, conn)
        self.assertTrue(any(f.rule_id == "ambiguous_crossing" for f in findings))

        project.add_junction(page.page_id, 5, 0, (first.wire_id, second.wire_id))
        connected = build_connectivity(project)
        self.assertEqual(connected.ambiguous_crossings, ())
        self.assertEqual(connected.pin_to_group[tags[0][0].pin_id],
                         connected.pin_to_group[tags[2][0].pin_id])

    def test_dangling_pins_and_unverified_symbols_are_reported_with_evidence(self):
        project, page, _, _, symbol = make_project(unverified=True)
        findings = RuleEngine().evaluate(project)
        self.assertTrue(any(f.rule_id == "dangling_pin" for f in findings))
        unverified = [f for f in findings if f.rule_id == "unverified_symbol"]
        self.assertTrue(unverified)
        self.assertTrue(any("not verified" in f.message for f in unverified))
        self.assertTrue(all(f.assumptions and f.source and f.confidence_label for f in findings))
        self.assertTrue(all(symbol.symbol_id in f.inputs for f in unverified))
        limited = RuleEngine(rules=("dangling_pin",)).evaluate(project)
        self.assertTrue(all(f.rule_id == "dangling_pin" for f in limited))


class NumberingAndReportsTests(unittest.TestCase):
    def test_numbering_plan_requires_approval_for_bulk_and_supports_undo(self):
        project, page, component, _, symbol = make_project()
        for index in range(6):
            project.add_component(page.page_id, symbol.symbol_id, "", 40 + index)
        stack = UndoStack()
        stack.push(project)
        plan = NumberingEngine.plan(project)
        self.assertEqual(len(plan.operations), 6)
        self.assertTrue(plan.requires_approval)
        with self.assertRaises(ApprovalRequired):
            NumberingEngine.apply(project, plan, actor="tester")
        updated = NumberingEngine.apply(project, plan, actor="tester", approval_token="owner-token")
        self.assertEqual(updated.revision, project.revision + 1)
        self.assertTrue(all(c.designation for c in updated.pages[page.page_id].components.values()))
        restored = stack.undo(updated)
        self.assertIsNotNone(restored)
        restored_components = restored.pages[page.page_id].components
        self.assertEqual(restored_components[component.component_id].designation, "KM1")
        self.assertTrue(all(not c.designation for cid, c in restored_components.items()
                            if cid != component.component_id))
        self.assertIsNotNone(stack.redo(restored))

    def test_reports_are_derived_from_the_model(self):
        project, page, component, pins, symbol = make_project()
        second = project.add_component(page.page_id, symbol.symbol_id, "KM2")
        second_pins = project.pins_of(second.component_id)
        wire = project.add_wire(page.page_id, pins[0].pin_id, second_pins[0].pin_id, "L1")
        bom = bill_of_materials(project)
        self.assertEqual(bom[0]["quantity"], 2)
        self.assertEqual(bom[0]["designations"], ["KM1", "KM2"])
        rows = wire_list(project)
        self.assertEqual(rows[0]["wire_id"], wire.wire_id)
        self.assertEqual(rows[0]["potential"], "L1")
        self.assertEqual(len(cross_reference_report(project)), 2)
        self.assertEqual(terminal_report(project), [])


if __name__ == "__main__":
    unittest.main()
