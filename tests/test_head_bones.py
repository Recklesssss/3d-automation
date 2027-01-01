"""v19 bone-first head tests.

Bruk's correction: the face is not a front silhouette extruded
forward. Rectangular is the outline the bone structure produces:
cranium with shaved temporal planes, brow shelf, recessed eye
sockets, zygomatic cheekbone turn, maxilla muzzle barrel,
mandible jaw angle (back + out) with masseter plane, chin box,
jaw underside plane, nose wedge. These tests pin the depth/width
relationships an extruded outline cannot produce, and that
face_type moves BONES (jaw-angle height/width, cheek turn,
temple, chin), not just an outline scale.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from character_factory.head import (
    FACE_BONE_PARAMS, STATIONS, front_y_at, head_audit, head_planes)
from character_factory.measurements import measure
from character_factory.presets import list_presets, load_preset
from character_factory.wardrobe import glasses_layout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _board(face_type="square", **extra):
    spec = {"gender": 1.0, "age_years": 30, "height_m": 1.8,
            "style_mode": "board", "face_type": face_type}
    spec.update(extra)
    return measure(spec)


class BoneHeadTests(unittest.TestCase):
    def test_socket_recessed_behind_brow_shelf(self):
        for face in FACE_BONE_PARAMS:
            m = _board(face)
            lm = head_planes(m)["landmarks"]
            # Socket depth BEHIND brow depth (front is -Y).
            self.assertGreater(lm["socket"][1],
                               lm["brow_shelf"][1], face)
            self.assertGreater(head_audit(m)["socket_recess_m"],
                               0.006, face)
            # Brow shelf also stands forward of the forehead.
            self.assertLess(lm["brow_shelf"][1],
                            lm["forehead"][1], face)
            # Eyes seated on the profile inherit the recess:
            # eye plane behind brow plane.
            self.assertGreater(front_y_at(m, 0.53),
                               front_y_at(m, 0.605), face)

    def test_oval_cheekbone_wider_than_jaw_angle(self):
        audit = head_audit(_board("oval"))
        self.assertGreater(audit["cheekbone_half_width"],
                           audit["jaw_angle_half_width"])
        # Round: cheek turn dominates even more.
        audit = head_audit(_board("round"))
        self.assertGreater(audit["cheekbone_half_width"],
                           audit["jaw_angle_half_width"] * 1.3)

    def test_square_jaw_angle_wider_and_lower_than_oval(self):
        square = head_audit(_board("square"))
        oval = head_audit(_board("oval"))
        self.assertGreater(square["jaw_angle_half_width"],
                           oval["jaw_angle_half_width"])
        self.assertLess(square["jaw_angle_z_frac"],
                        oval["jaw_angle_z_frac"])
        # Square outline emerges from bones: jaw angle reaches
        # (nearly) cheekbone width, temple stays wide.
        self.assertGreaterEqual(square["jaw_angle_half_width"],
                                square["cheekbone_half_width"] * 0.98)
        self.assertGreater(square["temple_half_width"],
                           oval["temple_half_width"])

    def test_temple_plane_is_flat(self):
        for face in FACE_BONE_PARAMS:
            m = _board(face)
            self.assertEqual(
                head_audit(m)["temple_flat_spread_m"], 0.0, face)
            # Socket and brow rings share the temple x: one
            # continuous shaved cranium side (Loomis).
            rings = {r["name"]: r["points"]
                     for r in head_planes(m)["rings"]}
            for ring in ("socket", "brow_ridge"):
                xs = [rings[ring][i][0] for i in (4, 5, 6)]
                self.assertEqual(max(xs) - min(xs), 0.0,
                                 (face, ring))

    def test_chin_forward_of_jaw_underside_and_angle_posterior(self):
        for face in FACE_BONE_PARAMS:
            m = _board(face)
            lm = head_planes(m)["landmarks"]
            self.assertLess(lm["chin"][1],
                            lm["jaw_underside"][1], face)
            self.assertGreater(
                head_audit(m)["chin_forward_of_jaw_underside_m"],
                0.05, face)
            # Jaw angle sits BACK of the face column: its depth
            # is behind centre, while the front of its own ring
            # is the narrow chin column (width lives at the
            # angle, not across the front -- anti-extrusion).
            self.assertGreater(lm["jaw_angle"][1], 0.0, face)
            audit = head_audit(m)
            self.assertLess(audit["jaw_front_half_width"],
                            audit["jaw_angle_half_width"], face)

    def test_side_profile_landmarks_ordered(self):
        # Profile, forward (-Y) to back: nose tip, brow shelf,
        # muzzle/chin column, socket, forehead, jaw angle,
        # occiput. An extruded silhouette has one front depth.
        m = _board("square")
        lm = head_planes(m)["landmarks"]
        self.assertLess(lm["nose_tip"][1], lm["brow_shelf"][1])
        self.assertLess(lm["brow_shelf"][1], lm["muzzle"][1])
        self.assertLess(lm["muzzle"][1], lm["socket"][1] + 0.02)
        self.assertLess(lm["socket"][1], lm["jaw_angle"][1])
        self.assertLess(lm["jaw_angle"][1], lm["occiput"][1])
        # Nose wedge: bridge behind tip, base/sides between.
        self.assertGreater(lm["nose_bridge"][1],
                           lm["nose_tip"][1])
        self.assertGreater(lm["nose_side"][1], lm["nose_tip"][1])
        self.assertGreater(lm["nose_side"][0], 0.0)

    def test_face_type_moves_bones_not_just_outline(self):
        # Same measured head box, different skeletons: jaw-angle
        # height, cheek-turn depth and temple width all move.
        plans = {f: head_planes(_board(f)) for f in FACE_BONE_PARAMS}
        jaw_z = {f: p["landmarks"]["jaw_angle"][2]
                 for f, p in plans.items()}
        self.assertLess(jaw_z["square"], jaw_z["oval"])
        cheek_y = {f: p["landmarks"]["cheekbone"][1]
                   for f, p in plans.items()}
        # Oval/round cheekbone turns further forward than square.
        self.assertLess(cheek_y["oval"], cheek_y["square"])
        self.assertLess(cheek_y["round"], cheek_y["oval"])
        temple = {f: p["landmarks"]["temple_mid"][0]
                  for f, p in plans.items()}
        self.assertGreater(temple["square"], temple["long"])

    def test_ring_topology_and_bounds(self):
        for name in list_presets():
            m = measure(load_preset(name)["spec"])
            plan = head_planes(m)
            rings = plan["rings"]
            self.assertEqual(len(STATIONS), 18)
            zs = [r["z"] for r in rings]
            self.assertEqual(zs, sorted(zs), name)
            self.assertAlmostEqual(zs[0], m.z_chin, places=9)
            self.assertAlmostEqual(zs[-1], m.z_crown, places=9)
            for ring in rings:
                self.assertEqual(len(ring["points"]), 18, name)
                # Symmetric skeleton: mirror stations match.
                pts = ring["points"]
                for a, b in ((1, 17), (2, 16), (3, 15), (4, 14),
                             (5, 13), (6, 12), (7, 11), (8, 10)):
                    self.assertAlmostEqual(pts[a][0], -pts[b][0],
                                           places=12)
                    self.assertAlmostEqual(pts[a][1], pts[b][1],
                                           places=12)
                # Nothing escapes the measured head box by more
                # than the jaw cap the measurements already allow.
                for x, y, _z in pts:
                    self.assertLessEqual(
                        abs(x), m.head_width * 0.54 + 1e-9, name)
                    self.assertLessEqual(
                        abs(y), m.head_depth / 2 + 1e-9, name)

    def test_glasses_sit_on_socket_plane_in_board_mode(self):
        board = _board("square", accessory="glasses")
        lay = glasses_layout(board)
        self.assertAlmostEqual(lay["face_front_y"],
                               front_y_at(board, 0.53), places=12)
        # Frame forward of the recessed socket, not floating at
        # the legacy cylinder plane.
        self.assertLess(lay["eye_y"], lay["face_front_y"])
        smooth = measure({"gender": 1.0, "age_years": 30,
                          "height_m": 1.8, "accessory": "glasses"})
        self.assertNotAlmostEqual(
            glasses_layout(smooth)["face_front_y"],
            lay["face_front_y"], places=3)

    def test_v20_more_sides_diagonal_jaw_small_chin(self):
        # Bruk screenshots: 12x11 + flat = Lego slab chin /
        # vertical jaw wall / flat front wall.
        m = _board("square")
        plan = head_planes(m)
        self.assertEqual(len(plan["rings"]), 15)
        self.assertEqual(head_audit(m)["stations_per_ring"], 18)
        rings = {r["name"]: r["points"] for r in plan["rings"]}
        # Chin box narrow vs jaw angle (not a slab).
        chin_w = max(abs(x) for x, _y, _z in rings["chin_box"]
                     if abs(x) < m.head_width * 0.3)
        self.assertLess(chin_w,
                        head_audit(m)["jaw_angle_half_width"] * 0.75)
        self.assertLess(m.chin_half_width,
                        m.jaw_half_width * 0.62)
        # Jaw diagonal: angle higher + wider + further back
        # than chin; jaw_body sits between on the diagonal.
        lm = plan["landmarks"]
        self.assertGreater(lm["jaw_angle"][2], m.z_chin
                           + m.head_height * 0.12)
        body = rings["jaw_body"]
        self.assertLess(max(x for x, _y, _z in body),
                        lm["jaw_angle"][0])
        # Front wall broken: front_inner/edge/oblique step back
        # in stages at cheekbone height.
        cheek = rings["cheekbone"]
        self.assertLess(cheek[0][1], cheek[1][1])
        self.assertLess(cheek[1][1], cheek[2][1])
        self.assertLess(cheek[2][1], cheek[3][1])
        # Board feature proportions: mouth ~40% face width,
        # nose narrower, brows thinner than v9 bold ratios.
        self.assertAlmostEqual(m.mouth_width / m.head_width,
                               0.40, places=2)
        self.assertLess(m.nose_width / m.head_width, 0.22)
        self.assertLess(m.brow_thickness / m.head_height, 0.06)
        # Side profile steps: lips forward of chin, forehead
        # behind brow (slope), socket behind brow.
        self.assertLess(lm["muzzle"][1], lm["chin"][1])
        self.assertGreater(lm["forehead"][1], lm["brow_shelf"][1])

    def test_builder_wiring_and_smooth_legacy_kept(self):
        with open(os.path.join(ROOT, "character_factory",
                               "build_parts.py")) as f:
            parts = f.read()
        # Board head is bone-built; features seat on its profile.
        self.assertIn("def _board_head_mesh(ctx):", parts)
        self.assertIn("plan = head_planes(m)", parts)
        self.assertIn("return front_y_at(m, z_frac)", parts)
        self.assertIn('head_planes(m)["landmarks"]["temple_mid"]',
                      parts)
        # Smooth legacy section loft still present, unchanged
        # superellipse exponents.
        self.assertIn("_ex, _ey = (0.78, 0.85)", parts)
        self.assertIn('if m.style_mode == "board":\n'
                      '        return _board_head_mesh(ctx)', parts)


if __name__ == "__main__":
    unittest.main()
