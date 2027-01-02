"""Modular preset system tests (pure Python, no Blender)."""

import json
import os
import tempfile
import unittest

from character_factory.measurements import measure
from character_factory.presets import (
    MODULES, compose_spec, deep_merge, list_modules, list_presets,
    load_preset)

FIRST_PRESETS = ("square_jawed_man", "round_face_woman",
                 "elder_man", "child_hoodie")



def _builder_source(root):
    """Whole builder source: blender_build.py + build_parts.py
    (split for push size). Source-audit tests cover both;
    build_parts' __future__ import is dropped so the
    concatenation still parses as one module for AST audits."""
    parts = []
    for name in ("blender_build.py", "build_parts.py"):
        with open(os.path.join(root, "character_factory", name), encoding="utf-8") as fh:
            parts.append(fh.read())
    parts[1] = parts[1].replace(
        "from __future__ import annotations\n", "", 1)
    return "\n".join(parts)


class PresetRegistryTests(unittest.TestCase):
    def test_first_presets_registered_and_load(self):
        names = list_presets()
        for name in FIRST_PRESETS:
            self.assertIn(name, names)
            doc = load_preset(name)
            self.assertEqual(doc["name"], name)
            self.assertTrue(doc["description"])
            self.assertIn("head", doc["modules"])
            # Composed spec measures cleanly.
            m = measure(doc["spec"])
            self.assertGreater(m.height_m, 0.5)

    def test_registry_is_sorted_and_modules_known(self):
        self.assertEqual(list(list_presets()),
                         sorted(list_presets()))
        for name in list_presets():
            for module_id in load_preset(name)["modules"].values():
                self.assertIn(module_id, MODULES)
        self.assertIn("head/square", list_modules("head"))
        self.assertIn("top/hoodie", list_modules("top"))
        self.assertTrue(all(
            MODULES[mid]["kind"] == "head"
            for mid in list_modules("head")))

    def test_unknown_preset_error_lists_available(self):
        with self.assertRaises(ValueError) as ctx:
            load_preset("hannibal")
        self.assertIn("square_jawed_man", str(ctx.exception))
        with self.assertRaises(ValueError):
            load_preset("../example_spec")  # no path traversal


class CompositionTests(unittest.TestCase):
    def test_override_deep_merge(self):
        spec = compose_spec("square_jawed_man", {
            "expression": "angry",
            "head": {"jaw": 1.25},
            "colors": {"top": "#101010"},
        })
        self.assertEqual(spec["expression"], "angry")
        self.assertEqual(spec["head"]["jaw"], 1.25)
        # Untouched preset values survive the merge.
        self.assertEqual(spec["head"]["chin"], 1.15)
        self.assertEqual(spec["colors"]["top"], "#101010")
        self.assertEqual(spec["colors"]["bottom"], "#33527e")
        self.assertEqual(spec["top_style"], "jacket_tee")

    def test_compose_does_not_mutate_preset(self):
        before = load_preset("child_hoodie")["spec"]
        compose_spec("child_hoodie", {"head": {"jaw": 0.7},
                                      "colors": {"top": "#000000"}})
        self.assertEqual(load_preset("child_hoodie")["spec"], before)
        merged = deep_merge({"a": {"b": 1}}, {"a": {"c": 2}})
        self.assertEqual(merged, {"a": {"b": 1, "c": 2}})

    def test_bad_override_fails_in_pure_python(self):
        with self.assertRaises(ValueError):
            compose_spec("elder_man", {"head": {"jaw": 3.0}})
        with self.assertRaises(ValueError):
            compose_spec("elder_man", {"top_style": "tuxedo"})

    def test_extends_merges_parent_under_child(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = {"name": "base_man", "description": "base",
                      "modules": {"head": "head/square",
                                  "top": "top/tee"},
                      "spec": {"name": "base_man", "gender": 1.0,
                               "top_style": "tee",
                               "head": {"jaw": 1.1, "brow": 1.2}}}
            child = {"name": "angry_man", "extends": "base_man",
                     "description": "child",
                     "modules": {"expression": "expression/angry"},
                     "spec": {"name": "angry_man",
                              "expression": "angry",
                              "head": {"jaw": 1.2}}}
            for doc in (parent, child):
                with open(os.path.join(
                        tmp, doc["name"] + ".json"), "w", encoding="utf-8") as f:
                    json.dump(doc, f)
            spec = compose_spec("angry_man", preset_dir=tmp)
            self.assertEqual(spec["head"], {"jaw": 1.2, "brow": 1.2})
            self.assertEqual(spec["expression"], "angry")
            self.assertEqual(spec["top_style"], "tee")
            doc = load_preset("angry_man", preset_dir=tmp)
            self.assertEqual(doc["modules"]["head"], "head/square")


class HeadShapeTests(unittest.TestCase):
    def test_square_jaw_wider_than_round(self):
        square = measure(compose_spec("square_jawed_man"))
        round_ = measure(compose_spec("round_face_woman"))
        # Normalised by head width (different bodies/heights).
        self.assertGreater(
            square.jaw_half_width / square.head_width,
            round_.jaw_half_width / round_.head_width)
        self.assertGreater(square.head_jaw_scale, 1.0)
        self.assertLess(round_.head_jaw_scale, 1.0)
        self.assertGreater(
            square.chin_half_width / square.head_width,
            round_.chin_half_width / round_.head_width)
        self.assertGreater(
            round_.cheek_half_width / round_.head_width,
            square.cheek_half_width / square.head_width)

    def test_head_params_bounded_and_default_neutral(self):
        base = measure({})
        self.assertEqual(
            (base.head_jaw_scale, base.head_chin_scale,
             base.head_cheek_scale, base.head_brow_scale),
            (1.0, 1.0, 1.0, 1.0))
        wide = measure({"head": {"jaw": 1.25, "brow": 1.6}})
        self.assertGreater(wide.jaw_half_width, base.jaw_half_width)
        self.assertLessEqual(wide.jaw_half_width,
                             wide.head_width * 0.52 + 1e-9)
        self.assertGreater(wide.brow_thickness, base.brow_thickness)
        for bad in ({"jaw": 1.3}, {"chin": 0.5}, {"cheek": 1.3},
                    {"brow": 2.0}, {"nose": 1.1}, {"jaw": "wide"}):
            with self.assertRaises(ValueError):
                measure({"head": bad})


class PresetCliTests(unittest.TestCase):
    def test_preset_flag_parsing(self):
        from character_factory.inspect_garments import parse_build_args
        args = parse_build_args(
            ["--preset", "square_jawed_man", "--out", "build_output/x"])
        self.assertEqual(args.preset, "square_jawed_man")
        self.assertIsNone(args.spec)
        args = parse_build_args(
            ["--preset", "elder_man", "--spec", "o.json",
             "--out", "build_output/x", "--inspect-garments"])
        self.assertEqual(args.spec, "o.json")
        self.assertTrue(args.inspect_garments)
        with self.assertRaises(SystemExit):
            parse_build_args(["--out", "build_output/x"])

    def test_builder_composes_preset(self):
        root = os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))
        src = _builder_source(root)
        self.assertIn("compose_spec(args.preset, overrides)", src)


if __name__ == "__main__":
    unittest.main()


class MobilityTests(unittest.TestCase):
    def test_new_presets_registered(self):
        for name in ("elder_woman", "wheelchair_man", "cane_woman"):
            self.assertIn(name, list_presets())
            doc = load_preset(name)
            self.assertIn(doc["modules"]["mobility"],
                          list_modules("mobility"))
        self.assertEqual(
            set(list_modules("mobility")),
            {"mobility/none", "mobility/wheelchair",
             "mobility/cane"})

    def test_elder_woman_board_outfit(self):
        m = measure(compose_spec("elder_woman"))
        self.assertEqual((m.hair_style, m.accessory, m.top_style,
                          m.bottom_style, m.skirt_length, m.mobility),
                         ("bun", "glasses", "cardigan", "skirt",
                          "long", "none"))
        self.assertGreater(m.age_years, 65)
        self.assertLess(m.gender, 0.5)

    def test_mobility_default_and_bounded(self):
        self.assertEqual(measure({}).mobility, "none")
        with self.assertRaises(ValueError):
            measure({"mobility": "jetpack"})
        with self.assertRaises(ValueError):
            compose_spec("cane_woman", {"mobility": "hover"})

    def test_wheelchair_seated_plan(self):
        from character_factory.mobility import (
            mobility_audit, mobility_plan)
        m = measure(compose_spec("wheelchair_man"))
        plan = mobility_plan(m)
        self.assertTrue(mobility_audit(m)["ok"])
        leg = plan["joints"]["leg.L"]
        # Thigh horizontal forward, shin vertical, feet raised.
        self.assertAlmostEqual(leg["hip"][2], leg["knee"][2])
        self.assertLess(leg["knee"][1], -0.3)
        self.assertAlmostEqual(leg["knee"][1], leg["ankle"][1])
        self.assertGreater(leg["ankle"][2], plan["footrest"]["z"])
        # Seat under pelvis, wheels/casters touch the ground.
        self.assertLess(plan["seat"]["top_z"], leg["hip"][2])
        self.assertAlmostEqual(plan["wheel"]["center_z"],
                               plan["wheel"]["radius"])
        self.assertGreater(plan["hip_drop_m"], 0.25)
        # Hands on push rims: wrist near wheel top, outboard.
        wrist = plan["joints"]["arm.L"]["wrist"]
        self.assertAlmostEqual(abs(wrist[0]), plan["wheel"]["x"])
        self.assertGreater(wrist[2], plan["wheel"]["radius"])

    def test_cane_plan(self):
        from character_factory.mobility import (
            mobility_audit, mobility_plan)
        m = measure(compose_spec("cane_woman"))
        plan = mobility_plan(m)
        self.assertTrue(mobility_audit(m)["ok"])
        cane = plan["cane"]
        self.assertEqual(cane["tip"][2], 0.0)       # tip on ground
        self.assertLess(cane["top"][0], 0)          # right hand
        self.assertGreater(cane["top"][2], m.z_hip)
        self.assertEqual(plan["joints"]["arm.R"]["wrist"],
                         cane["top"])               # hand on handle
        self.assertGreater(plan["lean_deg"], 0)     # slight lean
        self.assertEqual(plan["hip_drop_m"], 0.0)   # standing

    def test_mobility_override_composes(self):
        spec = compose_spec("square_jawed_man",
                            {"mobility": "wheelchair"})
        self.assertEqual(measure(spec).mobility, "wheelchair")

    def test_builder_mobility_wiring(self):
        root = os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))
        src = _builder_source(root)
        for needle in ("def _mobility(ctx):", "_build_wheelchair",
                       "_build_cane", "mobility_audit(m)",
                       "prop_objects"):
            self.assertIn(needle, src)
