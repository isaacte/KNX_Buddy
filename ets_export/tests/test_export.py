import csv
import io
import unittest
from pathlib import Path

from ets_export.csv_export import (
    HEADER_1_1,
    HEADER_3_1,
    ets_dpt,
    export_group_addresses_csv,
    to_bytes,
)
from ets_export.domain import (
    ActionType as A,
    ButtonActionIn,
    FloorIn,
    Function as F,
    LoadIn,
    LoadKind as K,
    PressType as P,
    ProjectIn,
)
from ets_export.generator import GAScheme, GroupAddressError, generate_group_addresses

FF = GAScheme.FLOOR_FUNCTION
from ets_export.report import build_report_context

from .fixtures import sample_project


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        self.project = sample_project()
        self.plan = generate_group_addresses(self.project, FF)

    def test_addresses_are_unique_and_in_range(self):
        addrs = [g.address for g in self.plan.addresses]
        self.assertEqual(len(addrs), len(set(addrs)))
        for g in self.plan.addresses:
            self.assertTrue(0 <= g.main <= 31 and 0 <= g.middle <= 7 and 1 <= g.sub <= 255)

    def test_floor_is_main_group_and_function_is_middle(self):
        self.assertEqual(self.plan.main_names[1], "Planta baja")
        self.assertEqual(self.plan.main_names[2], "Planta 1")
        sal_switch = self.plan.for_load(100, F.SWITCH)
        sal_dim = self.plan.for_load(100, F.DIM_RELATIVE)
        blind = self.plan.for_load(202, F.BLIND_MOVE)
        self.assertEqual((sal_switch.main, sal_switch.middle), (1, 0))
        self.assertEqual((sal_dim.main, sal_dim.middle, sal_dim.dpt), (1, 1, "3.007"))
        self.assertEqual((blind.main, blind.middle, blind.dpt), (2, 2, "1.008"))

    def test_room_name_in_ga_name_and_rooms_grouped(self):
        ga = self.plan.for_load(102, F.SWITCH)
        self.assertEqual(ga.name, "Cocina - Luz techo - Conmutar")
        # Cocina sorts before Salón, so its objects come first on floor 1
        self.assertEqual(ga.address, "1/0/1")
        self.assertEqual(self.plan.for_load(102, F.SWITCH_STATUS).address, "1/0/2")

    def test_object_counts_per_kind(self):
        def count(load_id):
            return sum(1 for (lid, _f) in self.plan.load_gas if lid == load_id)

        self.assertEqual(count(101), 2)  # switch light
        self.assertEqual(count(100), 5)  # dimmer
        self.assertEqual(count(103), 4)  # blind

    def test_single_load_action_uses_the_load_ga(self):
        b = self.plan.binding(1)
        self.assertFalse(b.is_central)
        self.assertIs(b.group_address, self.plan.for_load(100, F.SWITCH))
        self.assertEqual(self.plan.binding(2).group_address, self.plan.for_load(100, F.DIM_RELATIVE))
        self.assertEqual(self.plan.binding(5).group_address, self.plan.for_load(103, F.BLIND_MOVE))
        self.assertEqual(self.plan.binding(5).value, "1 (bajar)")

    def test_apagar_todo_creates_one_central_ga_for_all_lights(self):
        b = self.plan.binding(7)
        self.assertTrue(b.is_central)
        ga = b.group_address
        self.assertEqual(ga.address, "0/0/1")
        self.assertEqual(ga.dpt, "1.001")
        self.assertEqual(ga.function, F.CENTRAL_SWITCH)
        self.assertEqual(set(ga.load_ids), {100, 101, 102, 200, 201})
        self.assertEqual(b.value, "0")
        self.assertIn("L-HAB1-02", ga.description)

    def test_same_load_set_from_other_switch_reuses_central(self):
        self.assertIs(self.plan.binding(8).group_address, self.plan.binding(7).group_address)
        self.assertEqual(self.plan.binding(7).group_address.action_ids, [7, 8])

    def test_central_for_blinds(self):
        ga = self.plan.binding(10).group_address
        self.assertEqual((ga.address, ga.dpt, ga.function), ("0/0/2", "1.008", F.CENTRAL_BLIND_MOVE))

    def test_scenes_share_one_ga_with_numbers(self):
        self.assertEqual(self.plan.scene_numbers, {1: 1, 2: 5})
        b_cine, b_noche = self.plan.binding(6), self.plan.binding(9)
        self.assertIs(b_cine.group_address, b_noche.group_address)
        self.assertEqual(b_cine.group_address.address, "0/1/1")
        self.assertEqual(b_cine.group_address.dpt, "17.001")
        self.assertEqual((b_cine.value, b_noche.value), ("5", "1"))

    def test_off_on_blind_is_filtered_with_warning(self):
        p = sample_project()
        p.actions = [ButtonActionIn(1, "P", 1, P.SHORT, A.OFF, (100, 101, 103))]
        plan = generate_group_addresses(p, FF)
        self.assertEqual(set(plan.binding(1).load_ids), {100, 101})
        self.assertTrue(any("B-SAL-01" in w for w in plan.warnings))

    def test_sub_overflow_raises(self):
        loads = [LoadIn(i, f"L{i}", "x", K.LIGHT_SWITCH, 1) for i in range(128)]
        with self.assertRaises(GroupAddressError):
            generate_group_addresses(ProjectIn("x", floors=[FloorIn(1, "PB")], loads=loads), FF)

    def test_generation_is_deterministic(self):
        again = generate_group_addresses(sample_project(), FF)
        self.assertEqual(
            [(g.address, g.name) for g in again.addresses],
            [(g.address, g.name) for g in self.plan.addresses],
        )


class FunctionFloorSchemeTests(unittest.TestCase):
    """Default scheme from PLAN.md: main = function, middle = floor."""

    def setUp(self):
        self.plan = generate_group_addresses(sample_project())

    def test_layout(self):
        self.assertEqual(self.plan.for_load(102, F.SWITCH).address, "0/0/1")
        self.assertEqual(self.plan.for_load(200, F.SWITCH).address, "0/1/1")
        self.assertEqual(self.plan.for_load(100, F.DIM_RELATIVE).address, "1/0/1")
        self.assertEqual(self.plan.for_load(202, F.BLIND_MOVE).address, "2/1/1")
        self.assertEqual(self.plan.binding(6).group_address.address, "3/0/1")
        self.assertEqual(self.plan.binding(7).group_address.address, "4/0/1")
        self.assertEqual(self.plan.main_names[0], "Iluminación")
        self.assertEqual(self.plan.middle_names[(0, 1)], "Planta 1")
        self.assertEqual(self.plan.main_names[4], "Centrales")

    def test_csv_ranges(self):
        rows = list(csv.reader(io.StringIO(export_group_addresses_csv(self.plan))))
        self.assertEqual(rows[1], ["Iluminación", "", "", "0/-/-", "", "", "", "", ""])
        self.assertEqual(rows[2], ["", "Planta baja", "", "0/0/-", "", "", "", "", ""])

    def test_more_than_8_floors_rejected(self):
        p = ProjectIn("x", floors=[FloorIn(i, f"P{i}", i) for i in range(9)])
        with self.assertRaises(GroupAddressError):
            generate_group_addresses(p)
        generate_group_addresses(p, FF)  # fine with floor-first


class CsvTests(unittest.TestCase):
    def setUp(self):
        self.plan = generate_group_addresses(sample_project(), FF)

    def parse(self, text, delimiter=","):
        return list(csv.reader(io.StringIO(text), delimiter=delimiter))

    def test_dpt_conversion(self):
        self.assertEqual(ets_dpt("1.001"), "DPST-1-1")
        self.assertEqual(ets_dpt("5.001"), "DPST-5-1")
        self.assertEqual(ets_dpt("17.001"), "DPST-17-1")
        self.assertEqual(ets_dpt("9"), "DPT-9")
        self.assertEqual(ets_dpt(""), "")

    def test_3_1_layout(self):
        text = export_group_addresses_csv(self.plan)
        self.assertTrue(text.startswith('"Main","Middle","Sub","Address"'))
        self.assertIn("\r\n", text)
        rows = self.parse(text)
        self.assertEqual(rows[0], HEADER_3_1)
        self.assertEqual(rows[1], ["General", "", "", "0/-/-", "", "", "", "", ""])
        self.assertEqual(rows[2], ["", "Centrales", "", "0/0/-", "", "", "", "", ""])
        self.assertEqual(rows[3][3], "0/0/1")
        self.assertEqual(rows[3][7], "DPST-1-1")
        self.assertEqual(rows[3][8], "Auto")
        self.assertTrue(all(len(r) == 9 for r in rows))
        gas = [r for r in rows[1:] if not r[3].endswith("-")]
        self.assertEqual(len(gas), len(self.plan.addresses))
        self.assertIn(["Planta 1", "", "", "2/-/-", "", "", "", "", ""], rows)

    def test_ranges_only_for_used_middles(self):
        rows = self.parse(export_group_addresses_csv(self.plan))
        ranges = [r[3] for r in rows[1:] if r[3].endswith("/-")]
        # floor 2 has no dimmers -> no 2/1/- range
        self.assertNotIn("2/1/-", ranges)
        self.assertIn("1/1/-", ranges)

    def test_1_1_layout_and_separator(self):
        text = export_group_addresses_csv(self.plan, layout="1/1", separator=";")
        rows = self.parse(text, ";")
        self.assertEqual(rows[0], HEADER_1_1)
        self.assertEqual(rows[1][:2], ["General", "0/-/-"])
        self.assertTrue(all(len(r) == 7 for r in rows))

    def test_bytes_have_bom_and_keep_accents(self):
        data = to_bytes(export_group_addresses_csv(self.plan))
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        self.assertIn("Salón".encode(), data)

    def test_quotes_in_names_are_escaped(self):
        p = sample_project()
        p.loads[1] = LoadIn(101, "L-SAL-02", 'Tira "LED"', K.LIGHT_SWITCH, 1, 10)
        rows = self.parse(export_group_addresses_csv(generate_group_addresses(p, FF)))
        self.assertIn('Salón - Tira "LED" - Conmutar', [r[2] for r in rows])


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.project = sample_project()
        self.plan = generate_group_addresses(self.project, FF)
        self.ctx = build_report_context(self.project, self.plan)

    def test_key_mapping_rows(self):
        sal = next(s for s in self.ctx["switches"] if s["code"] == "P-SAL-6T")
        self.assertEqual([r["button"] for r in sal["rows"]], [1, 1, 2, 3, 4, 5, 6])
        self.assertEqual(sal["rows"][0]["press"], "corta")
        self.assertEqual(sal["rows"][1]["press"], "larga")
        apagar = sal["rows"][-1]
        self.assertEqual(apagar["address"], "0/0/1")
        self.assertTrue(apagar["central"])
        self.assertEqual(apagar["targets"], "L-SAL-01, L-SAL-02, L-COC-01, L-HAB1-01, L-HAB1-02")
        self.assertEqual(sal["rows"][5]["targets"], "Escena 5: Cine")

    def test_terminals_and_unassigned(self):
        t = self.ctx["terminals"]
        self.assertEqual([x["load_code"] for x in t], ["L-SAL-01", "L-SAL-02", "L-COC-01", "B-SAL-01"])
        self.assertEqual(t[0]["room"], "Salón")
        self.assertEqual(t[3]["address"], self.plan.for_load(103, F.BLIND_MOVE).address)
        self.assertEqual(
            {u["code"] for u in self.ctx["unassigned"]}, {"L-HAB1-01", "L-HAB1-02", "B-HAB1-01"}
        )

    def test_template_renders(self):
        try:
            from django.template import Context, Engine
        except ImportError:  # pragma: no cover
            self.skipTest("Django not installed")
        from django.conf import settings

        if not settings.configured:  # running with plain pytest, outside the project
            settings.configure(USE_I18N=False)
        tpl_dir = Path(__file__).resolve().parent.parent / "templates"
        engine = Engine(dirs=[str(tpl_dir)])
        html = engine.get_template("ets_export/report.html").render(Context(self.ctx))
        self.assertIn("P-SAL-6T", html)
        self.assertIn("0/0/1", html)
        self.assertIn("Cargas sin asignar (3)", html)
        self.assertIn("GVS 16ch (A2)", html)
