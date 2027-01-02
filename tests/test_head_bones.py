"""v24 board head tests: distinct anatomical volumes.

Root cause of v21/v22 (see HEAD_CORRECTION.md): _flatten_planes
pulled the face to one front plane and the 98-vert cage could
not separate brow/socket/cheekbone/jaw. v24 builds named
anatomical columns x rings, each vertex with its own x/y.
These tests pin anatomical relationships (socket recess,
cheekbone vs hollow, jaw angle posterior + diagonal, nose
underside, mouth curvature), symmetry and board proportions.
They do NOT prove the head matches the board -- that verdict
needs Bruk's front/profile/three-quarter review renders.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from character_factory.head import (
    FACE_BONE_PARAMS, catmull_clark_subdivide, cube_cage,
    ear_mesh,
    front_y_at, head_audit, head_mesh, head_planes, surface_y_at)
from character_factory.measurements import measure
from character_factory.presets import list_presets, load_preset
from character_factory.wardrobe import (
    glasses_layout, hair_coverage_audit,
    layer_clearance_audit)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _board(face_type="square", **extra):
    spec = {"gender": 1.0, "age_years": 30, "height_m": 1.8,
            "style_mode": "board", "face_type": face_type}
    spec.update(extra)
    return measure(spec)


class AnatomicalVolumeHeadTests(unittest.TestCase):
    def test_catmull_clark_counts(self):
        # Cube 8/6 -> subdiv1 26/24 -> subdiv2 98/96 cage.
        # v22: cage is the final head (facets), no extra pass.
        m = _board()
        cage_v, cage_f = cube_cage(m)
        self.assertEqual((len(cage_v), len(cage_f)), (98, 96))
        plan = head_mesh(m)
        # v35: 20 stations x 14 rings + 2 caps, all
        # v36 large quad planes (260 quads + 40 cap tris).
        self.assertEqual(plan["vertex_count"], 282)
        self.assertEqual(plan["face_count"], 300)  # v36 quads
        self.assertEqual(len(plan["stations"]), 11)
        self.assertEqual(len(plan["ring_names"]), 14)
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

    def test_anatomical_volumes_present(self):
        plan = head_mesh(_board())
        for volume in ("skull", "brow_shelf", "eye_socket",
                       "cheekbone", "upper_jaw_muzzle",
                       "mandible", "chin_box", "nose"):
            self.assertIn(volume, plan["volumes"])
        for ring in ("chin_box", "jaw_crease",
                     "cheekbone", "eye_socket",
                     "brow_shelf", "cranium"):
            self.assertIn(ring, plan["ring_names"])
        for station in ("eye_socket", "cheekbone",
                        "temple_front", "side_mid"):
            self.assertIn(station, plan["stations"])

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
                           oval["jaw_angle_half_width"] * 1.10)
        self.assertGreater(round_["cheekbone_half_width"],
                           round_["jaw_angle_half_width"] * 1.25)
        # v25: square jaw approaches but stays INSIDE cheek
        # width (v24 jaw~=cheek read as a front slab); taper
        # chin<jaw<cheek is the rectangular read.
        self.assertGreater(square["jaw_angle_half_width"],
                           square["cheekbone_half_width"] * 0.88)
        self.assertLess(square["jaw_angle_half_width"],
                        square["cheekbone_half_width"] * 0.97)  # v34 square jaw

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
            self.assertEqual(plan["vertex_count"], 282, name)  # v35
            audit = head_audit(m)
            self.assertLess(audit["chin_half_width"],
                            audit["cheekbone_half_width"], name)

    def test_builder_wiring_and_smooth_legacy_kept(self):
        with open(os.path.join(ROOT, "character_factory",
                               "build_parts.py"), encoding="utf-8") as f:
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


class AnatomicalRelationshipTests(unittest.TestCase):
    """Socket/cheekbone/jaw/nose/mouth volume relationships."""

    def test_socket_recessed_behind_brow(self):
        for face in FACE_BONE_PARAMS:
            audit = head_audit(_board(face))
            self.assertGreater(audit["socket_recess_m"], 0.008, face)
            self.assertGreater(
                audit["brow_forward_of_forehead_m"], 0.004, face)

    def test_cheekbone_projects_over_hollow(self):
        for face in FACE_BONE_PARAMS:
            audit = head_audit(_board(face))
            self.assertGreater(audit["cheekbone_half_width"],
                               audit["cheek_hollow_half_width"]
                               * 1.02, face)
            self.assertGreater(audit["cheekbone_projection_m"],
                               0.004, face)

    def test_jaw_angle_posterior_diagonal_to_chin(self):
        m = _board("square")
        audit = head_audit(m)
        lm = head_mesh(m)["landmarks"]
        # Angle near ear column: posterior (y>0), above chin,
        # jaw body between angle and chin in height.
        self.assertGreater(lm["jaw_angle"][1], 0.02)
        self.assertGreater(audit["jaw_diagonal_rise_m"], 0.01)
        self.assertGreater(audit["jaw_diagonal_run_m"], 0.08)
        self.assertLess(lm["chin"][2], lm["jaw_body"][2])
        self.assertLess(lm["jaw_body"][2], lm["jaw_angle"][2])
        self.assertLess(lm["chin"][0] + audit["chin_half_width"],
                        lm["jaw_angle"][0])

    def test_nose_underside_and_wings(self):
        from character_factory.head import nose_mesh
        m = _board("square")
        audit = head_audit(m)
        nose = nose_mesh(m)
        self.assertGreater(audit["nose_underside_recess_m"], 0.015)
        self.assertLess(nose["landmarks"]["underside"][2],
                        nose["landmarks"]["tip"][2])
        # Wings are the widest nose points.
        wing_x = nose["landmarks"]["wing"][0]
        self.assertAlmostEqual(
            wing_x, max(abs(p[0]) for p in nose["verts"]), places=9)
        self.assertGreater(audit["nose_tip_forward_of_brow_m"],
                           0.015)

    def test_mouth_wraps_muzzle_barrel(self):
        for face in FACE_BONE_PARAMS:
            audit = head_audit(_board(face))
            self.assertGreater(audit["mouth_curvature_m"],
                               0.004, face)  # v34 narrower mouth

    def test_no_common_front_plane(self):
        # Brow/socket/cheek/muzzle/chin front depths all differ:
        # the anti-flattening regression test.
        m = _board("square")
        lm = head_mesh(m)["landmarks"]
        depths = [lm[k][1] for k in
                  ("brow_shelf", "socket", "infraorbital",
                   "muzzle", "chin")]
        for a, b in zip(depths, depths[1:]):
            self.assertGreater(abs(a - b), 0.003)


class V22FacetAndLayerTests(unittest.TestCase):
    """Bruk v21: smooth blob, tiny mouth, wedge nose, helmet
    hair, white tee patches through outer shoulders."""

    def test_board_feature_ratios(self):
        m = _board("square")
        self.assertAlmostEqual(m.mouth_width / m.head_width,
                               0.353, delta=0.01)  # v34 thin mouth
        self.assertGreater(m.nose_width / m.head_width, 0.20)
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
                               "build_parts.py"), encoding="utf-8") as f:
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


class V25ShapeTaperTests(unittest.TestCase):
    """Bruk v24 review PNGs: jaw/chin slab, flat side wall,
    horizontal jaw underside, cap hair + back skin gap, iris
    at outer corners, brow slabs, pink mouth slab, nose cone,
    washed pale skin."""

    def test_jaw_taper_front_and_profile(self):
        for face in FACE_BONE_PARAMS:
            a = head_audit(_board(face))
            self.assertLess(a["chin_jaw_ratio"], 0.44, face)  # v34 flat chin
            self.assertLess(a["jaw_cheek_ratio"], 0.97, face)  # v34 square
            self.assertGreater(a["jaw_diagonal_rise_m"], 0.025, face)
            self.assertGreater(a["underside_slope"], 0.18, face)
            w = a["side_mid_widths"]
            self.assertLessEqual(w["chin_box"], w["jaw_body"], face)  # v29 collapsed
            self.assertLess(w["jaw_body"], w["jaw_angle"], face)
            self.assertLess(w["cheek_hollow"], w["cheekbone"], face)
            self.assertLess(w["jaw_angle"], w["forehead"] + 0.002, face)  # v34 square jaw ~temple
            # Lower occiput rounds in, not a vertical back wall.
            self.assertLess(a["lower_occiput_y"],
                            a["occiput_y"] - 0.015, face)

    def test_feature_fixes_wired(self):
        with open(os.path.join(ROOT, "character_factory",
                               "build_parts.py"), encoding="utf-8") as f:
            parts = f.read()
        # Iris seats on forward inner-edge surface (centred).
        self.assertIn("ex - sign * m.iris_width / 2", parts)
        self.assertIn("_bt = 0.78", parts)          # v34 thick straight brows
        self.assertIn("mouth_w *= 0.72", parts)     # v34 thin mouth
        self.assertIn("ear_cx = min(temple_x", parts)
        with open(os.path.join(ROOT, "character_factory",
                               "wardrobe_extract.py"), encoding="utf-8") as f:
            self.assertIn("_board_hair_edge", f.read())
        with open(os.path.join(ROOT, "character_factory",
                               "review_head.py"), encoding="utf-8") as f:
            review = f.read()
        self.assertIn('"AgX"', review)
        self.assertIn("exposure = -0.55", review)  # v36

    def test_board_colours_dark_hair_tan_skin(self):
        from character_factory.library import palette_colors
        blue = palette_colors("board_blue")
        self.assertEqual(blue["hair"], "#120a06")
        self.assertEqual(blue["skin"], "#935735")  # v36 darker tan
        self.assertEqual(blue["lips"], "#6e3f30")

    def test_nose_tip_narrower_than_wings(self):
        from character_factory.head import nose_mesh
        nose = nose_mesh(_board("square"))
        tip_half = max(abs(p[0]) for p in nose["verts"]
                       if abs(p[2] - nose["landmarks"]["tip"][2]) < 1e-9)
        self.assertLess(tip_half, nose["landmarks"]["wing"][0] * 0.75)


class V26JawlineHairTests(unittest.TestCase):
    """Bruk v25: almost there -- jaw line not defined,
    hair line isn't normal, skin patch through hair at
    back-top, hair looks like a ridiculous wig."""

    def test_jawline_crease_plane_break(self):
        for face in FACE_BONE_PARAMS:
            a = head_audit(_board(face))
            w = a["side_mid_widths"]
            # Crease proud, underside tucked below it,
            # masseter tucked above the angle corner.
            self.assertGreater(a["jaw_underside_tuck_m"],
                               0.008, face)
            self.assertLess(w["jaw_body"], w["jaw_crease"],
                            face)
            # v30: cheek plane top tucks near jawline width
            self.assertLess(abs(a["jaw_corner_drop_m"]),
                            0.02, face)
            self.assertLessEqual(w["chin_box"],
                                 w["jaw_body"], face)
            # Hard facet break across the crease, not one
            # smooth side wall.
            self.assertGreater(a["jaw_plane_break_deg"],
                               1.5, face)  # v30 silhouette edge

    def test_hairline_shaped_not_cap_edge(self):
        a = hair_coverage_audit(_board("square"))
        # Temple recessed above the front hairline,
        # sideburn point below the above-ear side, nape
        # lowest; front edge close to the skull (thin).
        self.assertGreater(a["edge_temple_z"],
                           a["edge_front_z"] + 0.01)
        self.assertLess(a["edge_sideburn_z"],
                        a["edge_side_z"] - 0.02)
        self.assertLess(a["edge_nape_z"],
                        a["edge_sideburn_z"])
        self.assertLess(a["edge_front_z"], 0.84)

    def test_no_skin_through_hair_any_preset_or_style(self):
        for name in list_presets():
            m = measure(load_preset(name)["spec"])
            a = hair_coverage_audit(m)
            self.assertTrue(a["ok"], (name, a))
            self.assertEqual(a["outside"], 0, name)
            self.assertGreater(a["min_clearance_m"], 0.001,
                               name)
        for style in ("swept", "quiff", "curly", "wavy",
                      "side_part", "slick", "long", "short",
                      "ponytail", "bun"):
            a = hair_coverage_audit(
                _board("square", hair_style=style))
            self.assertTrue(a["ok"], (style, a))
            self.assertGreater(a["min_clearance_m"], 0.001,
                               style)

    def test_hair_not_wig_wiring(self):
        with open(os.path.join(ROOT, "character_factory",
                               "wardrobe_extract.py"),
                  encoding="utf-8") as f:
            src = f.read()
        self.assertIn("_BOARD_HAIR_EDGE", src)
        self.assertIn("tuck_scale, tuck_drop = 0.95, 0.020",
                      src)  # thin edge, no wig rim band
        self.assertIn("abs(sx) ** 0.72", src)  # superellipse
        with open(os.path.join(ROOT, "character_factory",
                               "measurements.py"),
                  encoding="utf-8") as f:
            self.assertIn("hair_sides=20, hair_rings=5",  # v35 back grid
                          f.read())

    def test_review_clears_stale_pngs_and_reports_fresh(self):
        # Bruk: Blender looked stuck on the previous photo
        # because fresh renders reuse the same filenames.
        with open(os.path.join(ROOT, "character_factory",
                               "review_head.py"),
                  encoding="utf-8") as f:
            src = f.read()
        self.assertIn("_clear_old_pngs(out_dir)", src)
        self.assertIn('glob.glob(os.path.join(out_dir, "*.png"))',
                      src)
        self.assertIn("use_file_extension = True", src)
        self.assertIn('target = os.path.join(out_dir, name + ".png")',
                      src)
        self.assertIn("size={stat.st_size} bytes", src)
        self.assertIn("modified={stamp}", src)
        self.assertIn("_report_fresh(target)", src)


class V27DiagonalJawlineHairTests(unittest.TestCase):
    """Bruk v26: still not satisfied -- jawline was only
    an underside shadow stripe, hairline a straight cap
    edge, hair a wig volume sitting on the head."""

    def test_jawline_diagonal_silhouette_edge(self):
        for face in FACE_BONE_PARAMS:
            a = head_audit(_board(face))
            # Crease edge rises ear-ward (diagonal line,
            # not a horizontal band) ...
            self.assertGreater(a["jawline_rise_m"], 0.018,
                               face)
            self.assertGreater(a["jaw_crease_side_z_frac"],
                               a["jaw_crease_front_z_frac"]
                               + 0.06, face)
            # ... stands proud of the masseter above it
            # (silhouette edge front+profile) ...
            self.assertGreater(a["jawline_silhouette_m"],
                               -0.02, face)  # v30 cheek plane
            # ... with a deep tucked underside below, so
            # facet tone breaks across the line.
            self.assertGreater(a["jaw_underside_tuck_m"],
                               0.015, face)
            self.assertGreater(a["jaw_plane_break_deg"],
                               1.5, face)

    def test_hairline_real_shape_sampled(self):
        a = hair_coverage_audit(_board("square"))
        # Centre low, temple recessed well above it,
        # sideburn point well below the above-ear side.
        self.assertGreater(a["edge_temple_z"],
                           a["edge_front_z"] + 0.05)
        self.assertLess(a["edge_sideburn_z"],
                        a["edge_side_z"] - 0.05)  # v30 narrow
        self.assertLess(a["edge_front_z"], 0.81)
        # v35: 20 sides, larger back-grid columns.
        self.assertEqual(a["hair_sides"], 20)

    def test_hair_hugs_skull_not_wig(self):
        a = hair_coverage_audit(_board("square"))
        # Side shell close to skull (v26 bulge ~1.08),
        # coverage still zero outside.
        self.assertLess(a["side_max_radius"], 1.055)
        self.assertEqual(a["outside"], 0)
        self.assertGreater(a["min_clearance_m"], 0.001)


class V28RedOutlineTests(unittest.TestCase):
    """Bruk red outline on v27: hair wraps sides/back
    around the ear (sideburn front of ear, low behind
    ear to nape, no bare side wall), jawline diagonal
    chin->ear with cheek plane above, no front spikes."""

    def test_hair_wraps_around_ear(self):
        a = hair_coverage_audit(_board("square"))
        # Sideburn + behind-ear + back + nape all low
        # (v27: 0.60/0.65/0.56/0.50 bare wall), arch over
        # the ear between them, temple recess kept.
        self.assertLess(a["edge_sideburn_z"], 0.60)  # v30 point
        self.assertLess(a["edge_behind_ear_z"], 0.56)
        self.assertLess(a["edge_back_z"], 0.48)
        self.assertLess(a["edge_nape_z"], 0.44)
        self.assertGreater(a["edge_side_z"],
                           a["edge_sideburn_z"] + 0.05)
        self.assertGreater(a["edge_side_z"],
                           a["edge_behind_ear_z"] + 0.08)
        self.assertGreater(a["edge_temple_z"],
                           a["edge_front_z"] + 0.05)
        self.assertEqual(a["outside"], 0)
        self.assertGreater(a["min_clearance_m"], 0.001)

    def test_jawline_diagonal_no_spikes(self):
        for face in FACE_BONE_PARAMS:
            a = head_audit(_board(face))
            # Diagonal chin->ear edge kept ...
            self.assertGreater(a["jawline_rise_m"], 0.018,
                               face)
            self.assertGreater(a["jawline_silhouette_m"],
                               -0.02, face)
            self.assertGreater(a["jaw_plane_break_deg"],
                               1.5, face)
            # ... but crease no longer spikes proud of
            # the ring above at side/temple columns.
            self.assertLess(a["jaw_crease_spike_m"],
                            0.004, face)  # v34 square jaw flush
            self.assertLess(a["jaw_temple_spike_m"],
                            0.002, face)



class V29GuidePlanesTests(unittest.TestCase):
    """Bruk guide: large lower-face planes, no horizontal
    bands, angular cheek, solid neck, hair arch above ear."""

    def test_no_horizontal_bands_below_cheekbone(self):
        plan = head_mesh(_board("square"))
        for gone in ("cheek_hollow", "upper_jaw", "jaw_body"):
            self.assertNotIn(gone, plan["ring_names"])
        self.assertLessEqual(len(plan["ring_names"]), 14)  # v35 levels

    def test_hair_arch_above_ear_sideburn_point(self):
        a = hair_coverage_audit(_board("square"))
        self.assertGreater(a["edge_side_z"], 0.62)  # above ear top
        self.assertLess(a["edge_sideburn_z"],
                        a["edge_side_z"] - 0.05)
        self.assertEqual(a["outside"], 0)

    def test_neck_solid_board_wiring(self):
        with open(os.path.join(ROOT, "character_factory",
                               "build_parts.py"),
                  encoding="utf-8") as f:
            src = f.read()
        self.assertIn("solid neck-head connection", src)


class V30GuideSilhouetteTests(unittest.TestCase):
    """Bruk v29 vs guide: didn't change -- sideburn
    triangle spike, jaw underside slab, neck step ring,
    cheek bands, profile not the red/green outline."""

    def test_profile_silhouette_points(self):
        a = head_audit(_board("square"))
        # Jaw angle under the ear (ear 0.36-0.62 HH),
        # nape junction above it, throat back well above
        # chin height (no slab overhanging the neck).
        self.assertGreater(a["jaw_angle_side_z_frac"], 0.30)
        self.assertLess(a["jaw_angle_side_z_frac"], 0.38)
        self.assertGreater(a["nape_z_frac"],
                           a["jaw_angle_side_z_frac"])
        self.assertGreater(a["throat_back_z_frac"], 0.10)
        self.assertLess(a["lower_occiput_y"],
                        a["occiput_y"] - 0.02)
        # Diagonal jawline chin -> jaw angle.
        self.assertGreater(a["jawline_rise_m"], 0.04)
        self.assertGreater(a["jaw_plane_break_deg"], 20.0)

    def test_one_cheek_plane_no_bands(self):
        plan = head_mesh(_board("square"))
        for gone in ("jaw_angle", "mouth_muzzle",
                     "nose_base_maxilla", "cheek_hollow",
                     "upper_jaw", "jaw_body"):
            self.assertNotIn(gone, plan["ring_names"])
        names = plan["ring_names"]
        # v35 wireframe: mouth/nose-base levels split
        # the cheek plane into 3 large-quad bands.
        self.assertEqual(names.index("cheekbone")
                         - names.index("jaw_crease"), 3)
        self.assertEqual(head_audit(_board("square"))
                         ["cheek_plane_bands"], 3)

    def test_hair_green_outline_no_spike(self):
        a = hair_coverage_audit(_board("square"))
        # Gradual diagonal, narrow sideburn point in
        # front of ear top-third, arch over ear, down
        # behind ear to nape; coverage still zero.
        self.assertLess(a["edge_max_step"], 0.26)  # v34 ear notch
        self.assertGreater(a["edge_sideburn_z"], 0.40)  # v34 sideburn ear-mid
        self.assertLess(a["edge_sideburn_z"], 0.50)
        self.assertGreater(a["edge_side_z"],
                           a["edge_sideburn_z"])
        self.assertLess(a["edge_behind_ear_z"],
                        a["edge_side_z"])
        self.assertLess(a["edge_nape_z"],
                        a["edge_behind_ear_z"])
        self.assertEqual(a["outside"], 0)
        self.assertGreater(a["min_clearance_m"], 0.001)

    def test_neck_no_step_ring_wiring(self):
        with open(os.path.join(ROOT, "character_factory",
                               "build_parts.py"),
                  encoding="utf-8") as f:
            src = f.read()
        self.assertIn("NO step", src)
        self.assertIn("neck_radius * 1.18", src)  # v34 trapezius flare
        # v34 trapezius flare is 1.18 at base only


class V31CloseFixTests(unittest.TestCase):
    """Bruk v30: indeed little close -- nape back spike,
    chin narrow/pointed + steep diagonal, neck wide
    smooth cylinder + flat throat, sideburn triangle."""

    def test_nape_taper_no_back_spike(self):
        a = head_audit(_board("square"))
        # Jaw angle under the ear, not pointed back;
        # nape tapered well inside the occiput.
        self.assertLess(a["jaw_angle_depth"], 0.040)
        self.assertGreater(a["nape_taper_m"], 0.035)
        self.assertLess(a["lower_occiput_y"], 0.080)
        self.assertGreater(a["nape_z_frac"],
                           a["jaw_angle_side_z_frac"])

    def test_chin_wider_jaw_squarer_less_steep(self):
        a = head_audit(_board("square"))
        self.assertGreater(a["chin_half_width"], 0.032)
        self.assertGreater(a["chin_jaw_ratio"], 0.33)
        self.assertLess(a["chin_jaw_ratio"], 0.40)
        self.assertGreater(a["jaw_cheek_ratio"], 0.92)
        self.assertLess(a["jaw_cheek_ratio"], 0.97)  # v34 square
        self.assertLess(a["jawline_rise_m"], 0.056)
        self.assertGreater(a["mouth_curvature_m"], 0.004)

    def test_neck_narrower_angular_throat_diagonal(self):
        with open(os.path.join(ROOT, "character_factory",
                               "build_parts.py"),
                  encoding="utf-8") as f:
            src = f.read()
        self.assertIn("neck_radius * 0.95", src)
        self.assertIn("neck_radius * 0.20", src)  # throat shift
        self.assertIn('vertical_sections(neck_rings), 8)', src)  # v36 neck quads
        self.assertNotIn("neck_radius * 1.10", src)

    def test_sideburn_softened_arch_clean(self):
        a = hair_coverage_audit(_board("square"))
        self.assertGreater(a["edge_sideburn_z"], 0.40)  # v34
        self.assertLess(a["edge_sideburn_z"], 0.50)
        self.assertLess(a["edge_max_step"], 0.26)  # ear notch
        self.assertGreater(a["edge_side_z"],
                           a["edge_sideburn_z"] + 0.05)
        self.assertEqual(a["outside"], 0)


class V32UndersideWedgeTests(unittest.TestCase):
    """Bruk v31 red marks: jaw underside band strip,
    back wedge point behind jaw. Guide: clean diagonal
    silhouette chin->angle under ear, underside/throat
    hidden behind, neck back vertical inset, no wedge."""

    def test_underside_tucked_inside_silhouette(self):
        for ft in FACE_BONE_PARAMS:
            a = head_audit(_board(ft))
            # Band deeply inboard of jawline, short, and
            # throat recessed behind the back column.
            self.assertGreater(a["underside_band_tuck_m"], 0.016)  # v34
            self.assertLess(a["underside_band_height_m"], 0.015)  # band collapsed
            self.assertGreater(a["throat_recess_m"], 0.012)
            self.assertGreater(a["jaw_plane_break_deg"], 10.0)

    def test_back_wedge_removed_nape_inset(self):
        a = head_audit(_board("square"))
        # Nape inset from neck back (not proud wedge),
        # tapered well inside occiput, junction just
        # under hair nape edge (0.40 HH).
        self.assertGreater(a["nape_inset_from_neck_back_m"], 0.003)
        self.assertGreater(a["nape_taper_m"], 0.045)
        self.assertLess(a["lower_occiput_y"], 0.068)
        self.assertGreater(a["nape_z_frac"], 0.36)
        self.assertLess(a["nape_z_frac"], 0.40)
        self.assertGreater(a["throat_back_z_frac"], 0.18)

    def test_jaw_angle_corner_cheek_plane_kept(self):
        a = head_audit(_board("square"))
        self.assertGreater(a["jaw_angle_side_z_frac"], 0.30)
        self.assertLess(a["jaw_angle_side_z_frac"], 0.38)
        self.assertLess(a["jaw_angle_depth"], 0.040)
        self.assertEqual(a["cheek_plane_bands"], 3)  # v35 levels
        self.assertGreater(a["jaw_plane_break_deg"], 40.0)
        self.assertGreater(a["mouth_curvature_m"], 0.004)
        h = hair_coverage_audit(_board("square"))
        self.assertEqual(h["outside"], 0)
        self.assertLess(h["edge_nape_z"], a["nape_z_frac"])  # v34 low nape covers junction


class V33HairTopologyTests(unittest.TestCase):
    """Bruk hair topology guide: large deliberate
    triangulated planes, swept quiff, defined hairline,
    short tapered sides arch over ear, back large planes
    to nape, no soft curves, clear silhouette."""

    def test_large_triangulated_bands_not_loft(self):
        a = hair_coverage_audit(_board("square"))
        self.assertEqual(a["hair_bands"], 4)
        self.assertEqual(a["hair_rings"], 5)
        self.assertEqual(a["hair_diagonal_triangles"],
                         88)  # v36 back/top only
        self.assertEqual(a["hair_plane_groups"], 10)
        # Large planes: mean visible facet edge is a
        # substantial fraction of head height.
        self.assertGreater(a["hair_mean_facet_edge_m"],
                           0.028)
        self.assertEqual(a["outside"], 0)
        self.assertGreater(a["min_clearance_m"], 0.001)
        self.assertLess(a["side_max_radius"], 1.055)

    def test_hairline_silhouette_kept(self):
        a = hair_coverage_audit(_board("square"))
        # Temple recess, sideburn point, arch over ear,
        # back down to nape taper (v30-v32 outline kept).
        self.assertGreater(a["edge_temple_z"],
                           a["edge_front_z"] + 0.05)
        self.assertLess(a["edge_sideburn_z"],
                        a["edge_side_z"] - 0.05)
        self.assertGreater(a["edge_side_z"], 0.62)
        self.assertLess(a["edge_nape_z"], 0.44)
        self.assertLess(a["edge_max_step"], 0.26)  # v34 ear notch

    def test_all_styles_coverage_on_triangulation(self):
        for style in ("swept", "quiff", "curly", "wavy",
                      "side_part", "slick", "long",
                      "short", "ponytail", "bun"):
            a = hair_coverage_audit(
                _board("square", hair_style=style))
            self.assertEqual(a["outside"], 0, style)
            self.assertGreater(a["min_clearance_m"],
                               0.001, style)
            self.assertEqual(a["hair_bands"], 4, style)

    def test_builder_shares_triangulation_no_grooves(self):
        with open(os.path.join(ROOT, "character_factory",
                               "build_parts.py"),
                  encoding="utf-8") as f:
            src = f.read()
        self.assertIn("hair_mesh_faces(m, rings, top_idx,",
                      src)
        self.assertIn("hair_rings_t(m)", src)
        self.assertIn('style == "quiff" and '
                      'm.style_mode != "board"', src)
        with open(os.path.join(ROOT, "character_factory",
                               "measurements.py"),
                  encoding="utf-8") as f:
            self.assertIn("hair_grooves=0", f.read())


class V34ReferenceMatchTests(unittest.TestCase):
    """Bruk v33: nowhere close vs new reference (tan planes,
    near-black faceted hair wrapping ear to nape, prominent
    ear, thick straight brows, small deep eyes, thin mouth,
    square jaw, no dark underside band, thick neck)."""

    def test_palette_tan_dark(self):
        from character_factory.library import palette_colors
        from character_factory.presets import compose_spec
        blue = palette_colors("board_blue")
        self.assertEqual(blue["skin"], "#935735")  # v36 darker tan
        self.assertEqual(blue["hair"], "#120a06")
        self.assertEqual(blue["lips"], "#6e3f30")
        colors = compose_spec("board_man", {})["colors"]
        self.assertEqual(colors["skin"], "#935735")  # v36
        self.assertEqual(colors["hair"], "#120a06")

    def test_hair_wraps_ear_to_low_nape(self):
        a = hair_coverage_audit(_board("square"))
        self.assertLess(a["edge_sideburn_z"], 0.50)
        self.assertGreater(a["edge_side_z"], 0.60)  # ear notch
        self.assertLess(a["edge_behind_ear_z"], 0.44)
        self.assertLess(a["edge_nape_z"], 0.32)
        self.assertEqual(a["outside"], 0)
        self.assertGreater(a["min_clearance_m"], 0.001)

    def test_features_smaller_thicker_straighter(self):
        m = _board("square")
        smooth = measure({"gender": 1.0, "age_years": 30,
                          "height_m": 1.8})
        self.assertLess(m.eye_width, smooth.eye_width * 0.85)
        self.assertLess(m.eye_height, smooth.eye_height)
        self.assertGreater(m.brow_thickness,
                           smooth.brow_thickness)
        self.assertLess(abs(m.brow_base_angle_deg), 2.0)
        self.assertLess(m.mouth_width, smooth.mouth_width * 0.9)
        self.assertGreater(m.ear_height, smooth.ear_height * 1.15)
        self.assertGreater(m.ear_width, smooth.ear_width * 1.2)
        self.assertGreater(m.neck_radius, smooth.neck_radius)
        with open(os.path.join(ROOT, "character_factory",
                               "build_parts.py"),
                  encoding="utf-8") as f:
            src = f.read()
        self.assertIn("_lip_f = 0.38", src)       # thin lips
        self.assertIn("inner_dz = 0.0", src)      # straight brow
        self.assertIn("temple_x + 0.002", src)    # proud ear

    def test_square_jaw_no_underside_band(self):
        a = head_audit(_board("square"))
        self.assertGreater(a["jaw_cheek_ratio"], 0.94)
        self.assertGreater(a["chin_jaw_ratio"], 0.34)
        self.assertLess(a["underside_band_height_m"], 0.015)
        self.assertGreater(a["jaw_plane_break_deg"], 40.0)


class V35WireframeTopologyTests(unittest.TestCase):
    """Bruk wireframe turnaround (very close): face grid
    columns x levels, one underside diagonal, hair back
    grid to flat nape, planar ear cavity, neck columns.
    v34 palette/features kept."""

    def test_face_grid_columns_levels_quad_planes(self):  # v36
        a = head_audit(_board("square"))
        self.assertEqual(a["face_columns"],
                         ["front_center", "front_inner",
                          "cheekbone", "temple_front"])
        self.assertEqual(a["face_levels"],
                         ["chin_box", "mouth_level",
                          "nose_base_level", "eye_socket",
                          "brow_shelf"])
        z = a["face_level_z_fracs"]
        self.assertEqual(z, sorted(z))
        self.assertAlmostEqual(z[1], 0.21, delta=0.01)
        self.assertAlmostEqual(z[2], 0.36, delta=0.01)
        x = a["face_column_x"]
        self.assertEqual(x, sorted(x))  # centre->temple
        self.assertFalse(a["all_faces_triangles"])  # v36 quads
        self.assertEqual(a["quad_face_count"], 260)

    def test_one_underside_diagonal_plane(self):
        plan = head_mesh(_board("square"))
        self.assertNotIn("chin_underside",
                         plan["ring_names"])
        self.assertEqual(plan["ring_names"][:2],
                         ["chin_box", "jaw_crease"])
        a = head_audit(_board("square"))
        self.assertEqual(a["underside_bands"], 1)
        self.assertLess(a["underside_band_height_m"], 0.015)
        self.assertGreater(a["jaw_plane_break_deg"], 40.0)

    def test_hair_back_grid_flat_nape_radial_top(self):
        a = hair_coverage_audit(_board("square"))
        self.assertEqual(a["hair_back_columns"], 5)
        self.assertEqual(a["hair_back_rows"], 4)
        self.assertEqual(a["hair_top_radial_facets"], 20)
        self.assertLess(a["hair_nape_flat"], 0.001)
        self.assertLess(a["edge_nape_z"], 0.32)  # v34 low
        self.assertEqual(a["outside"], 0)
        self.assertGreater(a["min_clearance_m"], 0.001)
        self.assertGreater(a["hair_mean_facet_edge_m"],
                           0.040)  # larger planes

    def test_ear_cavity_planes_neck_columns_wiring(self):
        m = _board("square")
        ear = ear_mesh(m, 1, 0.08)
        self.assertEqual(ear["loop_count"], 3)  # v36 simple oval
        self.assertEqual(ear["quad_face_count"], 20)  # v36
        self.assertGreater(ear["rim_x"] - ear["cavity_x"],
                           0.004)  # v36 gentle inner recess
        with open(os.path.join(ROOT, "character_factory",
                               "build_parts.py"),
                  encoding="utf-8") as f:
            src = f.read()
        self.assertIn("ear_mesh(m, sign, ear_cx)", src)
        self.assertIn("# v36 neck quad columns", src)
        self.assertIn("neck back exactly vertical", src)


class V36ScreenshotFixTests(unittest.TestCase):
    """Bruk v35 screenshot worse: face triangulated
    crumpled, pale skin, hair huge, ear folded, jaw
    brown box. v34 features kept."""

    def test_face_large_quads_no_diagonals(self):
        plan = head_mesh(_board("square"))
        self.assertFalse(plan["triangulated"])
        self.assertEqual(plan["quad_face_count"], 260)
        self.assertEqual(plan["cap_triangle_count"], 40)
        a = head_audit(_board("square"))
        self.assertFalse(a["face_triangulated"])

    def test_hair_diagonals_back_top_only_smaller(self):
        a = hair_coverage_audit(_board("square"))
        self.assertEqual(a["hair_diagonal_triangles"], 88)
        self.assertLess(a["hair_top_z_frac"], 1.13)  # v35 1.188
        self.assertLess(a["hair_width_ratio"], 1.06)
        self.assertEqual(a["outside"], 0)
        self.assertGreater(a["min_clearance_m"], 0.001)
        m = _board("square", hair_style="swept")
        self.assertLess(m.hair_volume_height / m.head_height,
                        0.12)

    def test_skin_tan_review_single_rig(self):
        from character_factory.library import palette_colors
        from character_factory.presets import compose_spec
        self.assertEqual(palette_colors("board_blue")["skin"],
                         "#935735")
        self.assertEqual(
            compose_spec("board_man", {})["colors"]["skin"],
            "#935735")
        with open(os.path.join(ROOT, "character_factory",
                               "review_head.py"),
                  encoding="utf-8") as f:
            review = f.read()
        # Built studio rig disabled; review lights only.
        self.assertIn("obj.hide_render = True", review)
        self.assertIn("exposure = -0.55", review)
        self.assertIn('("ReviewKey"', review)

    def test_ear_simple_oval_inner(self):
        ear = ear_mesh(_board("square"), 1, 0.08)
        self.assertEqual(ear["loop_count"], 3)
        self.assertEqual(ear["quad_face_count"], 20)
        self.assertGreater(ear["rim_x"], ear["inner_x"])
        self.assertGreater(ear["inner_x"], ear["cavity_x"])

    def test_jaw_cap_tucked_no_brown_box(self):
        a = head_audit(_board("square"))
        self.assertGreaterEqual(a["underside_cap_z_frac"],
                                0.15)
        self.assertGreater(a["underside_cap_y"], 0.0)
        self.assertLess(a["underside_band_height_m"], 0.010)
        self.assertGreater(a["underside_band_tuck_m"], 0.020)


if __name__ == "__main__":
    unittest.main()
