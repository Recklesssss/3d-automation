"""v22 board head tests: faceted cage + proportional pulls.

Bruk on v20: "worse now, watch YouTube." The ring heads
(v18 sections, v19 bone rings, v20 more stations) all stack
horizontal rings, so the surface corners where rings turn.
v21 adopts Sebastian Lague's method literally: new cube,
Catmull-Clark subdiv applied twice (98-vert cage), mirror
symmetry, proportional-editing landmark drags (jaw, chin,
cheekbone, brow, socket, forehead, muzzle), one more subdiv
pass. v22: NO final subdiv -- Bruk v21 screenshot was a
smooth round blob, no facets; the 98v/96f cage IS the head,
flat-shaded. face_type bone params are pull strengths. Features
seat by sampling the deformed surface. These tests pin the
method (counts, symmetry, pulls), the board proportions,
and the profile relationships the pulls must produce.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from character_factory.head import (
    FACE_BONE_PARAMS, catmull_clark_subdivide, cube_cage,
    front_y_at, head_audit, head_mesh, head_planes, surface_y_at)
from character_factory.measurements import measure
from character_factory.presets import list_presets, load_preset
from character_factory.wardrobe import (
    glasses_layout, layer_clearance_audit)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _board(face_type="square", **extra):
    spec = {"gender": 1.0, "age_years": 30, "height_m": 1.8,
            "style_mode": "board", "face_type": face_type}
    spec.update(extra)
    return measure(spec)


class SubdividedCubeHeadTests(unittest.TestCase):
    def test_catmull_clark_counts(self):
        # Cube 8/6 -> subdiv1 26/24 -> subdiv2 98/96 cage.
        # v22: cage is the final head (facets), no extra pass.
        m = _board()
        cage_v, cage_f = cube_cage(m)
        self.assertEqual((len(cage_v), len(cage_f)), (98, 96))
        plan = head_mesh(m)
        self.assertEqual(plan["cage_vertex_count"], 98)
        self.assertEqual(plan["cage_face_count"], 96)
        self.assertEqual(plan["vertex_count"], 98)
        self.assertEqual(plan["face_count"], 96)
        self.assertTrue(all(len(f) == 4 for f in plan["faces"]))
        v, f = catmull_clark_subdivide(cage_v, cage_f)
        self.assertEqual((len(v), len(f)), (386, 384))

    def test_exact_mirror_symmetry(self):
        for name in list_presets():
            m = measure(load_preset(name)["spec"])
            plan = head_mesh(m)
            keys = {(round(p[0], 9), round(p[1], 9),
                     round(p[2], 9)) for p in plan["verts"]}
            for x, y, z in plan["verts"]:
                self.assertIn((round(-x, 9), round(y, 9),
                               round(z, 9)), keys, name)
            self.assertEqual(head_audit(m)["symmetry_error_m"],
                             0.0, name)

    def test_landmark_pulls_applied(self):
        plan = head_mesh(_board())
        for pull in ("chin_forward", "chin_narrow", "jaw_angle",
                     "masseter", "cheekbone", "temple", "cranium",
                     "brow_shelf", "socket", "forehead",
                     "philtrum", "muzzle", "occiput",
                     "jaw_underside", "crown", "side_taper"):
            self.assertIn(pull, plan["pulls"])

    def test_board_proportions(self):
        # Board man: 180cm, head 1/7, measured box restored
        # after subdiv shrink + pulls.
        m = measure(load_preset("board_man")["spec"])
        audit = head_audit(m)
        self.assertAlmostEqual(m.head_height, 1.8 / 7.0, places=6)
        self.assertAlmostEqual(audit["head_height_m"],
                               m.head_height, places=6)
        self.assertAlmostEqual(audit["head_depth_m"],
                               m.head_depth, places=6)
        # Cheekbone is the measured width; jaw may approach it
        # (square) but never escape the jaw cap.
        self.assertAlmostEqual(audit["cheekbone_half_width"],
                               m.cheek_half_width, places=6)
        self.assertLessEqual(audit["jaw_angle_half_width"],
                             m.head_width * 0.54)
        self.assertLessEqual(audit["head_width_m"],
                             m.head_width * 1.08)

    def test_chin_narrower_than_cheek_and_jaw(self):
        for face in FACE_BONE_PARAMS:
            audit = head_audit(_board(face))
            self.assertLess(audit["chin_half_width"],
                            audit["cheekbone_half_width"] * 0.45,
                            face)
            self.assertLess(audit["chin_half_width"],
                            audit["jaw_angle_half_width"], face)

    def test_face_type_is_pull_strength(self):
        square = head_audit(_board("square"))
        oval = head_audit(_board("oval"))
        round_ = head_audit(_board("round"))
        # Square jaw dragged wider + lower than oval/round;
        # oval/round cheekbone clearly widest.
        self.assertGreater(square["jaw_angle_half_width"],
                           oval["jaw_angle_half_width"])
        # (Ratio to cheek: round's measured cheek is wider.)
        self.assertGreater(
            oval["jaw_angle_half_width"]
            / oval["cheekbone_half_width"],
            round_["jaw_angle_half_width"]
            / round_["cheekbone_half_width"])
        self.assertLess(square["jaw_angle_z_frac"],
                        oval["jaw_angle_z_frac"])
        self.assertGreater(oval["cheekbone_half_width"],
                           oval["jaw_angle_half_width"] * 1.15)
        self.assertGreater(round_["cheekbone_half_width"],
                           round_["jaw_angle_half_width"] * 1.25)
        # Square jaw approaches cheek width (rectangular read
        # emerges from the drag, not an outline).
        # Cage landmark row (z~0.12) vs cheek row: 0.846.
        self.assertGreater(square["jaw_angle_half_width"],
                           square["cheekbone_half_width"] * 0.84)

    def test_side_profile_landmarks(self):
        m = _board("square")
        plan = head_mesh(m)
        lm = plan["landmarks"]
        # Brow shelf forward of the socket at the eye's own x,
        # and forward of the forehead slope above it.
        self.assertLess(lm["brow_shelf"][1], lm["socket"][1])
        self.assertGreater(head_audit(m)["socket_recess_m"], 0)
        self.assertLess(lm["brow_shelf"][1],
                        lm["forehead_side"][1])
        # Mouth/chin column forward, chin behind lips, jaw
        # angle back of the face column, occiput rearmost.
        self.assertLess(lm["muzzle"][1], lm["chin"][1] + 0.01)
        self.assertLess(lm["chin"][1], lm["jaw_underside"][1])
        self.assertGreater(lm["jaw_angle"][1], 0.0)
        self.assertLess(lm["jaw_angle"][1], lm["occiput"][1])
        # Nose wedge hangs forward of the brow shelf.
        self.assertLess(lm["nose_tip"][1], lm["brow_shelf"][1])
        self.assertGreater(lm["nose_bridge"][1],
                           lm["nose_tip"][1])
        # Crown/chin bounds exact.
        zs = [p[2] for p in plan["verts"]]
        self.assertAlmostEqual(min(zs), m.z_chin, places=9)
        self.assertAlmostEqual(max(zs), m.z_crown, places=9)

    def test_features_sample_deformed_surface(self):
        m = _board("square")
        plan = head_mesh(m)
        # front_y_at is the mesh surface at that x/z, not a
        # table: socket sample equals the socket landmark.
        self.assertAlmostEqual(
            front_y_at(m, 0.53, m.eye_center_x),
            plan["landmarks"]["socket"][1], places=9)
        self.assertAlmostEqual(
            surface_y_at(m, 0.0, m.mouth_z, plan),
            plan["landmarks"]["muzzle"][1], places=9)
        # Front profile sampled centreline: brow forward of
        # forehead, mouth forward of chin base curve.
        profile = dict(plan["front_profile"])
        self.assertLess(profile[0.605], profile[0.74])
        # Glasses seat on the sampled socket surface.
        board = _board("square", accessory="glasses")
        lay = glasses_layout(board)
        self.assertAlmostEqual(
            lay["face_front_y"],
            front_y_at(board, 0.53, board.eye_center_x),
            places=12)
        self.assertLess(lay["eye_y"], lay["face_front_y"])

    def test_jaw_weights_fade_up_the_cheek(self):
        plan = head_mesh(_board())
        self.assertEqual(len(plan["jaw_weights"]),
                         plan["vertex_count"])
        self.assertTrue(all(0.0 <= w <= 0.55
                            for w in plan["jaw_weights"]))
        m = _board()
        low = [w for p, w in zip(plan["verts"],
                                 plan["jaw_weights"])
               if (p[2] - m.z_chin) / m.head_height < 0.1
               and p[1] < 0]
        high = [w for p, w in zip(plan["verts"],
                                  plan["jaw_weights"])
                if (p[2] - m.z_chin) / m.head_height > 0.6]
        self.assertGreater(max(low), 0.3)
        self.assertEqual(max(high), 0.0)

    def test_all_presets_build_head(self):
        for name in list_presets():
            m = measure(load_preset(name)["spec"])
            plan = head_planes(m)  # compatibility entry point
            self.assertEqual(plan["vertex_count"], 98, name)
            audit = head_audit(m)
            self.assertLess(audit["chin_half_width"],
                            audit["cheekbone_half_width"], name)

    def test_builder_wiring_and_smooth_legacy_kept(self):
        with open(os.path.join(ROOT, "character_factory",
                               "build_parts.py")) as f:
            parts = f.read()
        # Board head is the subdiv-cube mesh; features sample it.
        self.assertIn("def _board_head_mesh(ctx):", parts)
        self.assertIn("plan = head_planes(m)", parts)
        self.assertIn('plan["verts"]', parts)
        self.assertIn('plan["jaw_weights"]', parts)
        self.assertIn("return front_y_at(m, z_frac, x)", parts)
        self.assertIn(
            "_face_front_y(m, 0.53, m.eye_center_x)", parts)
        self.assertIn(
            "_face_front_y(m, 0.605, m.eye_center_x)", parts)
        self.assertIn('head_planes(m)["landmarks"]["temple_mid"]',
                      parts)
        # Smooth legacy section loft still present, unchanged.
        self.assertIn("_ex, _ey = (0.78, 0.85)", parts)
        self.assertIn('if m.style_mode == "board":\n'
                      '        return _board_head_mesh(ctx)', parts)


class V22FacetAndLayerTests(unittest.TestCase):
    """Bruk v21: smooth blob, tiny mouth, wedge nose, helmet
    hair, white tee patches through outer shoulders."""

    def test_board_feature_ratios(self):
        m = _board("square")
        self.assertAlmostEqual(m.mouth_width / m.head_width,
                               0.40, delta=0.01)
        self.assertGreater(m.nose_width / m.head_width, 0.23)
        smooth = measure({"gender": 1.0, "age_years": 30,
                          "height_m": 1.8})
        self.assertGreater(m.brow_thickness,
                           smooth.brow_thickness * 0.9)

    def test_lip_corners_on_surface_not_buried(self):
        # Builder seats board lips at surface_y(own x)-1.5mm;
        # corner surface is well behind centre surface, which
        # is why centre-y seating buried them.
        m = _board("square")
        plan = head_mesh(m)
        centre = surface_y_at(m, 0.0, m.mouth_z, plan)
        corner = surface_y_at(m, m.mouth_width / 2,
                              m.mouth_z, plan)
        self.assertGreater(corner, centre + 0.005)
        with open(os.path.join(ROOT, "character_factory",
                               "build_parts.py")) as f:
            self.assertIn("_face_front_y(m, 0.21, x)", f.read())

    def test_layer_clearance_all_outer_tops(self):
        for top in ("jacket_tee", "hoodie", "cardigan",
                    "open_shirt", "flannel", "suit", "puffer"):
            m = _board("square", top_style=top)
            audit = layer_clearance_audit(m)
            self.assertTrue(audit["ok"], (top, audit))
            self.assertGreaterEqual(
                audit["sleeve_clearance_m"], 0.003, top)
            self.assertGreaterEqual(
                audit["torso_clearance_m"], 0.003 - 1e-9, top)
        tee = _board("square", top_style="tee")
        self.assertTrue(layer_clearance_audit(tee)["ok"])


if __name__ == "__main__":
    unittest.main()
