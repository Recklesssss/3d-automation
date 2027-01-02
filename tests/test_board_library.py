"""v17 Customization Board library tests (pure Python).

Bruk's board panels must all exist as modular library
entries: face x4, nose x6, brow x4, eye x6, hair x7,
facial hair x8, accessories x5, expressions x8, body x4,
clothing x6, palette, materials, studio lighting x4.
"""

import os
import unittest

from character_factory.library import (
    SKIN_TONES, board_library_audit, lighting_plan,
    material_preset_data, palette_colors)
from character_factory.measurements import (
    ACCESSORIES, BODY_TYPES, BROW_TYPES, EXPRESSIONS,
    EYE_TYPES, FACE_TYPES, FACIAL_HAIR_STYLES, HAIR_STYLES,
    LIGHTING_PRESETS, MATERIAL_PRESETS, NOSE_TYPES,
    PALETTE_NAMES, TOP_STYLES, measure)
from character_factory.presets import (
    MODULES, compose_spec, list_modules, list_presets,
    load_preset)
from character_factory.wardrobe import (
    covered_skin_mask_audit, garment_layer_plan, wardrobe_for)

ADULT = {"gender": 1.0, "age_years": 30, "height_m": 1.80}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _builder_source():
    parts = []
    for name in ("blender_build.py", "build_parts.py"):
        with open(os.path.join(ROOT, "character_factory",
                               name), encoding="utf-8") as fh:
            parts.append(fh.read())
    parts[1] = parts[1].replace(
        "from __future__ import annotations\n", "", 1)
    return "\n".join(parts)


class BoardPanelTests(unittest.TestCase):
    def test_every_board_panel_registered(self):
        audit = board_library_audit()
        self.assertTrue(audit["complete"], audit)
        for panel, counts in audit["panels"].items():
            if counts["board"] is not None:
                self.assertGreaterEqual(
                    counts["library"], counts["board"], panel)

    def test_panel_counts(self):
        self.assertEqual(len(FACE_TYPES) - 1, 4)   # +standard
        self.assertEqual(len(NOSE_TYPES), 6)
        self.assertEqual(len(BROW_TYPES), 4)
        self.assertEqual(len(EYE_TYPES), 6)
        board_hair = {"swept", "quiff", "curly", "wavy",
                      "side_part", "slick", "long"}
        self.assertTrue(board_hair <= set(HAIR_STYLES))
        self.assertEqual(len(FACIAL_HAIR_STYLES) - 1, 8)  # +beard
        self.assertEqual(len(ACCESSORIES) - 1, 5)         # +none
        self.assertEqual(len(EXPRESSIONS), 8)
        self.assertEqual(len(BODY_TYPES) - 1, 4)  # +custom
        board_clothing = {"open_shirt", "hoodie", "flannel",
                          "suit", "puffer", "tee"}
        self.assertTrue(board_clothing <= set(TOP_STYLES))
        self.assertEqual(len(SKIN_TONES), 6)
        self.assertEqual(len(MATERIAL_PRESETS), 4)
        self.assertEqual(len(LIGHTING_PRESETS) - 1, 4)

    def test_registry_covers_every_style(self):
        for kind, styles in (
                ("face", FACE_TYPES), ("nose", NOSE_TYPES),
                ("brow", BROW_TYPES), ("eye", EYE_TYPES),
                ("hair", HAIR_STYLES),
                ("facial_hair", FACIAL_HAIR_STYLES),
                ("accessory", ACCESSORIES),
                ("expression", EXPRESSIONS),
                ("body", BODY_TYPES), ("top", TOP_STYLES),
                ("palette", PALETTE_NAMES),
                ("material", MATERIAL_PRESETS),
                ("lighting", LIGHTING_PRESETS)):
            self.assertEqual(
                set(list_modules(kind)),
                {f"{kind}/{s}" for s in styles}, kind)
            for style in styles:
                mod = MODULES[f"{kind}/{style}"]
                self.assertEqual(mod["kind"], kind)


class FaceLibraryTests(unittest.TestCase):
    def test_face_types_shape_the_head(self):
        square = measure({**ADULT, "face_type": "square"})
        round_ = measure({**ADULT, "face_type": "round"})
        long_ = measure({**ADULT, "face_type": "long"})
        self.assertGreater(square.jaw_half_width,
                           round_.jaw_half_width)
        self.assertGreater(round_.cheek_half_width,
                           square.cheek_half_width)
        self.assertLess(long_.cheek_half_width,
                        round_.cheek_half_width)
        # Explicit head params override face_type per-key.
        custom = measure({**ADULT, "face_type": "square",
                          "head": {"jaw": 0.7}})
        self.assertEqual(custom.head_jaw_scale, 0.7)
        self.assertGreater(custom.head_chin_scale, 1.0)
        # Default unchanged from pre-v17.
        base = measure(ADULT)
        self.assertEqual(base.face_type, "standard")
        self.assertEqual(base.head_jaw_scale, 1.0)

    def test_nose_brow_eye_types_move_measurements(self):
        broad = measure({**ADULT, "nose_type": "broad"})
        narrow = measure({**ADULT, "nose_type": "narrow"})
        aquiline = measure({**ADULT, "nose_type": "aquiline"})
        button = measure({**ADULT, "nose_type": "button"})
        self.assertGreater(broad.nose_width, narrow.nose_width)
        self.assertGreater(aquiline.nose_projection,
                           button.nose_projection)
        self.assertGreater(button.nose_tip_z,
                           aquiline.nose_tip_z)
        arched = measure({**ADULT, "brow_type": "arched"})
        angled = measure({**ADULT, "brow_type": "angled"})
        self.assertGreater(arched.brow_arch, 0.0)
        self.assertLess(angled.brow_base_angle_deg,
                        arched.brow_base_angle_deg)
        round_eye = measure({**ADULT, "eye_type": "round"})
        narrow_eye = measure({**ADULT, "eye_type": "narrow"})
        deep = measure({**ADULT, "eye_type": "deep_set"})
        self.assertGreater(round_eye.eye_height,
                           narrow_eye.eye_height)
        self.assertGreater(deep.eye_inset_depth,
                           round_eye.eye_inset_depth)
        for bad in ({"face_type": "diamond"},
                    {"nose_type": "pointy"},
                    {"brow_type": "unibrow"},
                    {"eye_type": "sleepy"}):
            with self.assertRaises(ValueError, msg=str(bad)):
                measure({**ADULT, **bad})

    def test_new_expressions_distinct(self):
        fear = measure({**ADULT, "expression": "fear"})
        disgust = measure({**ADULT, "expression": "disgust"})
        determined = measure(
            {**ADULT, "expression": "determined"})
        smile = measure({**ADULT, "expression": "smile"})
        self.assertGreater(fear.eyelid_openness, 1.0)
        self.assertEqual(disgust.nose_wrinkle, 1.0)
        self.assertLess(determined.brow_angle_deg, 0)
        self.assertEqual(determined.mouth_open, 0.0)
        self.assertEqual(smile.teeth_show, 1.0)


class BodyClothingTests(unittest.TestCase):
    def test_body_types_derive_build(self):
        slim = measure({**ADULT, "body_type": "slim"})
        athletic = measure({**ADULT, "body_type": "athletic"})
        heavy = measure({**ADULT, "body_type": "heavy"})
        self.assertLess(slim.waist_width, heavy.waist_width)
        self.assertGreater(athletic.shoulder_width,
                           slim.shoulder_width)
        # Explicit muscle/weight win over body_type defaults.
        explicit = measure({**ADULT, "body_type": "heavy",
                            "weight": 0.2})
        self.assertEqual(explicit.weight, 0.2)
        self.assertEqual(measure(ADULT).body_type, "custom")
        with self.assertRaises(ValueError):
            measure({**ADULT, "body_type": "huge"})

    def test_board_clothing_outer_layers(self):
        for style in ("open_shirt", "flannel", "suit",
                      "puffer"):
            m = measure({**ADULT, "top_style": style,
                         "bottom_style": "trousers",
                         "outer_sleeve": "rolled"})
            w = wardrobe_for(m)
            self.assertIsNotNone(w.top.outer, style)
            layers = garment_layer_plan(m)
            self.assertEqual(
                [layer["name"] for layer in layers],
                ["Tee", "Outer", "Bottom"], style)
            audit = covered_skin_mask_audit(m)
            self.assertGreater(audit["exposed_shin_m"], 0)
        puffer = wardrobe_for(measure(
            {**ADULT, "top_style": "puffer"})).top.outer
        shirt = wardrobe_for(measure(
            {**ADULT, "top_style": "open_shirt"})).top.outer
        suit = wardrobe_for(measure(
            {**ADULT, "top_style": "suit"})).top.outer
        self.assertGreater(puffer.ease, shirt.ease + 0.01)
        self.assertEqual(puffer.quilt_rows, 4)
        self.assertLess(suit.opening_half_widths[0],
                        shirt.opening_half_widths[0])
        self.assertLess(suit.hem_z, shirt.hem_z)

    def test_trousers_are_belted_no_cuff(self):
        m = measure({**ADULT, "bottom_style": "trousers",
                     "tucked": True})
        bottom = wardrobe_for(m).bottom
        self.assertGreater(bottom.belt_height, 0)
        self.assertEqual(bottom.cuff_height, 0.0)
        self.assertEqual(bottom.pocket_length, 0.0)


class PaletteMaterialLightingTests(unittest.TestCase):
    def test_palettes_and_materials(self):
        blue = palette_colors("board_blue")
        self.assertEqual(blue["top"], "#4a6b96")
        self.assertEqual(palette_colors("none"), {})
        with self.assertRaises(ValueError):
            palette_colors("neon")
        glossy = material_preset_data("glossy")
        matte = material_preset_data("board_matte")
        self.assertLess(glossy["roughness_scale"],
                        matte["roughness_scale"])
        self.assertGreater(
            material_preset_data("metallic")["metallic"], 0.5)
        for bad in ({"palette": "neon"},
                    {"material_preset": "chrome"},
                    {"lighting_preset": "disco"}):
            with self.assertRaises(ValueError, msg=str(bad)):
                measure({**ADULT, **bad})

    def test_lighting_plans(self):
        self.assertEqual(
            lighting_plan(measure(ADULT))["lights"], ())
        for preset in ("warm_key", "blue_rim", "dramatic",
                       "golden"):
            m = measure({**ADULT, "lighting_preset": preset})
            plan = lighting_plan(m)
            self.assertEqual(len(plan["lights"]), 3, preset)
            self.assertIsNotNone(plan["camera"])
            self.assertIsNotNone(plan["world"])
            for light in plan["lights"]:
                self.assertGreater(light["energy"], 0)
        blue = lighting_plan(measure(
            {**ADULT, "lighting_preset": "blue_rim"}))
        rim = [l for l in blue["lights"]
               if l["name"] == "StudioRim"][0]
        self.assertEqual(rim["color"], "#4a7dff")
        self.assertGreater(rim["location"][1], 0)  # behind


class BoardManPresetTests(unittest.TestCase):
    def test_board_man_matches_board(self):
        self.assertIn("board_man", list_presets())
        doc = load_preset("board_man")
        # Every board slot named as a module.
        for slot in ("face", "nose", "brow", "eye", "hair",
                     "facial_hair", "accessory", "expression",
                     "body", "top", "bottom", "palette",
                     "material", "lighting"):
            self.assertIn(slot, doc["modules"], slot)
        m = measure(compose_spec("board_man"))
        self.assertEqual(m.height_m, 1.80)
        self.assertEqual(
            (m.face_type, m.hair_style, m.top_style,
             m.bottom_style, m.outer_sleeve, m.palette,
             m.lighting_preset),
            ("square", "swept", "open_shirt", "trousers",
             "rolled", "board_blue", "warm_key"))
        spec = compose_spec("board_man")
        self.assertEqual(spec["colors"]["top"], "#4a6b96")
        self.assertEqual(spec["colors"]["bottom"], "#232428")
        self.assertEqual(spec["colors"]["shoes"], "#f4f2ec")

    def test_builder_wires_board_geometry(self):
        src = _builder_source()
        for needle in ("_hair_extras", "HairCurl", "HairQuiff",
                       "HairLongBack", "SunglassLens",
                       "HeadphoneCup", "BeanieBand",
                       "_FACIAL_HAIR_PARAMS", "Teeth",
                       "NoseWrinkle", "ShirtButton",
                       "PlaidV", "TieBlade", "PufferQuilt",
                       "_add_studio_lighting",
                       "palette_colors(ctx[\"m\"].palette)",
                       "material_preset_data"):
            self.assertIn(needle, src, needle)

    def test_wardrobe_split_files_under_limit(self):
        for name in os.listdir(os.path.join(
                ROOT, "character_factory")):
            if name.endswith(".py"):
                size = os.path.getsize(os.path.join(
                    ROOT, "character_factory", name))
                self.assertLess(size, 90000, name)


if __name__ == "__main__":
    unittest.main()
