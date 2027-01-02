"""v18 STYLE_PLAN tests: board look = low segments + flat facets.

Bruk resent the board: v17 adopted its panels but kept dense
smooth-shaded tubes, so no style change happened. These tests
pin the recipe: board density overrides detail_level, flat
shading policy, reduced cloth smoothing, board proportions
(head ~1/7), presets opt in, builder wiring.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from character_factory.measurements import (
    BOARD_DENSITY, STYLE_MODES, cloth_smooth_iterations,
    detail_density, measure, style_density, style_shading_policy)
from character_factory.presets import list_modules, list_presets, load_preset
from character_factory.wardrobe import detail_features, wardrobe_for

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOARD_MAN = {"gender": 1.0, "age_years": 30, "height_m": 1.8,
             "style_mode": "board", "detail_level": "high",
             "top_style": "open_shirt", "bottom_style": "trousers"}


def _src(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class StyleModeTests(unittest.TestCase):
    def test_default_is_smooth_legacy(self):
        m = measure({"age_years": 30, "height_m": 1.8})
        self.assertEqual(m.style_mode, "smooth")
        self.assertEqual(style_density(m),
                         detail_density(m.detail_level))
        pol = style_shading_policy(m)
        self.assertTrue(pol["use_smooth"])
        self.assertFalse(pol["flat"])
        self.assertEqual(cloth_smooth_iterations(m),
                         {"piece": 3, "seam": 6})

    def test_board_density_overrides_detail_level(self):
        # detail_level=high must NOT resurrect 32-side tubes.
        m = measure(BOARD_MAN)
        d = style_density(m)
        self.assertEqual(d, BOARD_DENSITY)
        # v20: a little more sides (Bruk: too blocky), still
        # far below smooth-high 32-side tubes.
        self.assertEqual(d["torso_sides"], 18)
        self.assertEqual(d["garment_sides"], 18)
        self.assertEqual(d["head_sides"], 18)
        self.assertEqual(d["limb_sides"], 12)
        # v27 hair 24 sides flat-shaded: 15deg steps land
        # on the temple (45deg) and sideburn (75deg)
        # hairline controls. v33 topology guide: only 5
        # ring levels = 4 large triangulated bands, and
        # groove strips off (facet flow, not drawn strands).
        self.assertEqual(d["hair_sides"], 20)  # v35 back grid
        self.assertEqual(d["hair_rings"], 5)
        self.assertEqual(d["ring_subdiv"], 1)
        self.assertEqual(d["head_subdiv"], 1)
        self.assertEqual(d["hair_grooves"], 0)
        self.assertEqual(d["stitch_strips"], 1)
        self.assertEqual(d["lace_pairs"], 2)
        # Wardrobe consumers see board density too.
        feats = detail_features(m)
        self.assertEqual(feats["hair_grooves"], 0)
        self.assertEqual(feats["stitch_rows"], 1)
        self.assertEqual(wardrobe_for(m).hair.sides,
                         BOARD_DENSITY["hair_sides"])

    def test_board_shading_and_cloth_counts(self):
        # v20: small facets, soft value steps -- smooth-by-
        # angle ~55deg, not flat Lego, not smooth tubes.
        m = measure(BOARD_MAN)
        pol = style_shading_policy(m)
        self.assertTrue(pol["use_smooth"])
        self.assertFalse(pol["flat"])
        self.assertTrue(pol["board"])
        self.assertTrue(50 <= pol["smooth_by_angle_deg"] <= 60)
        self.assertFalse(pol["weighted_normal"])
        # v22 head/hair flat facets only.
        self.assertIn("Head", pol["flat_objects"])
        self.assertIn("Hair", pol["flat_objects"])
        self.assertEqual(cloth_smooth_iterations(m),
                         {"piece": 2, "seam": 3})
        from character_factory.cloth import cloth_audit
        audit = cloth_audit(m)
        self.assertEqual(audit["smooth_iterations"], 2)
        self.assertEqual(audit["seam_smooth_iterations"], 3)

    def test_board_proportions_head_one_seventh(self):
        m = measure(BOARD_MAN)
        self.assertAlmostEqual(m.head_units, 7.0, places=6)
        self.assertAlmostEqual(m.head_height, 1.8 / 7.0, places=6)
        self.assertAlmostEqual(m.z_crown, 1.8, places=6)
        child = measure({**BOARD_MAN, "age_years": 8,
                         "height_m": 1.3})
        self.assertLess(child.head_units, 7.0)
        self.assertGreater(child.head_units, 5.0)

    def test_bad_style_mode_is_loud(self):
        with self.assertRaises(ValueError):
            measure({"style_mode": "faceted-ish"})

    def test_all_presets_are_board_style(self):
        self.assertEqual(list_modules("style"),
                         ("style/board", "style/smooth"))
        self.assertEqual(set(STYLE_MODES), {"board", "smooth"})
        for name in list_presets():
            doc = load_preset(name)
            self.assertEqual(doc["modules"].get("style"),
                             "style/board", name)
            m = measure(doc["spec"])
            self.assertEqual(m.style_mode, "board", name)
            self.assertEqual(style_density(m)["torso_sides"],
                             18, name)
        board = measure(load_preset("board_man")["spec"])
        self.assertAlmostEqual(board.height_m, 1.8, places=6)
        self.assertAlmostEqual(board.head_units, 7.0, places=6)

    def test_builder_wiring(self):
        build = _src("character_factory", "blender_build.py")
        parts = _src("character_factory", "build_parts.py")
        # Density + shading + matte + crease in the builder.
        self.assertIn('ctx["density"] = style_density(ctx["m"])',
                      parts)
        self.assertIn("style_shading_policy(ctx[\"m\"])", build)
        self.assertIn('poly.use_smooth = policy["use_smooth"]',
                      build)
        self.assertIn('if policy.get("board"):', build)
        self.assertIn("head/hair FLAT facets", build)
        self.assertIn("flat_objects", build)
        self.assertIn("TrouserCrease", build)
        self.assertIn('"style_mode": m.style_mode', build)
        # v21: board head is a subdivided cube dragged by
        # proportional pulls (head.py), not ring-lofted;
        # see tests/test_head_bones.py.
        self.assertIn("def _board_head_mesh(ctx):", parts)
        self.assertIn("plan = head_planes(m)", parts)


if __name__ == "__main__":
    unittest.main()
