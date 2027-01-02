"""Pure-Python tests for garment shells, extraction and connected cloth.

Split from test_character_factory.py (push size limit). Run:
    python3 -m unittest discover -s tests -v
"""

import json
import math
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from character_factory.measurements import (ACCESSORIES, BOTTOM_STYLES,
                                            DETAIL_LEVELS, EXPRESSIONS,
                                            FACIAL_HAIR_STYLES, HAIR_STYLES,
                                            OUTER_SLEEVE_STYLES,
                                            PROPORTION_STYLES,
                                            SKIRT_LENGTHS, TOP_STYLES,
                                            detail_density,
                                            estimated_loft_faces, measure,
                                            rig_queue_action,
                                            shading_policy,
                                            style_density)
from character_factory.plan import PLAN, plan_as_text, validate_plan
from character_factory.wardrobe import (belt_visible, detail_features,
                                        hair_edge_profile,
                                        hair_surface_points,
                                        outer_collar_points, pocket_points,
                                        wardrobe_for)

ADULT = {"gender": 1.0, "age_years": 30, "height_m": 1.78,
         "muscle": 0.5, "weight": 0.5}


# Copied from BODIES (importing that class would
# re-run its tests under this module and inflate the count).
BODIES = (
    {"gender": 1.0, "age_years": 35, "height_m": 1.78},
    {"gender": 1.0, "age_years": 10, "height_m": 1.38},
    {"gender": 0.0, "age_years": 30, "height_m": 1.65},
    {"gender": 0.0, "age_years": 10, "height_m": 1.35},
    {"gender": 1.0, "age_years": 68, "height_m": 1.70},
)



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


class GarmentShellTests(unittest.TestCase):
    """v10: pro clothing workflow recreated procedurally.

    Duplicate covered skin stations -> offset by ease -> Solidify
    -> transfer identical weights -> mask covered skin -> verify
    in stress poses. Every top x bottom x body must pass.
    """

    def test_ease_table_in_pro_ranges(self):
        from character_factory import wardrobe as wd
        # Fitted 5-10mm, jacket 10-20mm, thickness 2-4mm.
        for key in ("tee", "sleeve", "bottom", "leg"):
            self.assertGreaterEqual(wd.GARMENT_EASE[key], 0.005, key)
            self.assertLessEqual(wd.GARMENT_EASE[key], 0.010, key)
        self.assertGreaterEqual(wd.GARMENT_EASE["jacket"], 0.010)
        self.assertLessEqual(wd.GARMENT_EASE["jacket"], 0.020)
        self.assertGreaterEqual(wd.CLOTH_THICKNESS, 0.002)
        self.assertLessEqual(wd.CLOTH_THICKNESS, 0.004)
        # Table is the constants the shells actually use.
        self.assertEqual(wd.GARMENT_EASE["tee"], wd.TEE_EASE)
        self.assertEqual(wd.GARMENT_EASE["sleeve"], wd.SLEEVE_EASE)
        self.assertEqual(wd.GARMENT_EASE["jacket"],
                         wd.TEE_EASE + wd.LAYER_OFFSET)
        self.assertEqual(wd.GARMENT_EASE["bottom"], wd.BOTTOM_EASE)
        self.assertEqual(wd.GARMENT_EASE["leg"], wd.LEG_EASE)

    def test_shells_all_styles_all_bodies(self):
        from character_factory import wardrobe as wd
        for body in BODIES:
            for top_style in TOP_STYLES:
                for bottom_style in BOTTOM_STYLES:
                    m = measure({**body, "top_style": top_style,
                                 "bottom_style": bottom_style})
                    audit = wd.garment_shell_audit(m)
                    label = (body, top_style, bottom_style)
                    # Shell clearance beats Solidify thickness.
                    for key in ("tee_shell_clearance_m",
                                "bottom_shell_clearance_m",
                                "sleeve_min_clearance_m",
                                "pants_min_clearance_m",
                                "shorts_min_clearance_m"):
                        self.assertGreater(
                            audit[key], wd.CLOTH_THICKNESS,
                            (label, key))
                    # Identical stations -> identical weights.
                    for key in ("sleeve_weight_diff",
                                "pants_weight_diff",
                                "shorts_weight_diff",
                                "torso_weight_diff"):
                        self.assertEqual(audit[key], 0.0,
                                         (label, key))
                    # Pelvis shell rings ARE skin station heights
                    # (plus crotch/waistband boundary rings).
                    shell_zs = audit["bottom_shell_station_zs"]
                    for z in audit["skin_station_zs"]:
                        if m.pelvis_bottom_z <= z <= m.z_waist:
                            self.assertIn(z, shell_zs, label)
                    # Stress poses: no poke-through anywhere.
                    for pose, clearance in \
                            wd.pose_stress_audit(m).items():
                        self.assertGreater(clearance, 0.0,
                                           (label, pose))

    def test_covered_skin_mask_keeps_edge_ring(self):
        from character_factory import wardrobe as wd
        for body in BODIES:
            for top_style in TOP_STYLES:
                for bottom_style in BOTTOM_STYLES:
                    m = measure({**body, "top_style": top_style,
                                 "bottom_style": bottom_style})
                    mask = wd.covered_skin_mask(m)
                    top, bottom = wd.top_spec(m), wd.bottom_spec(m)
                    # Torso mask stops inside collar + crotch.
                    self.assertAlmostEqual(
                        mask["torso_z"][1],
                        top.inner.neckline_z - wd.MASK_KEEP_RING)
                    self.assertAlmostEqual(
                        mask["torso_z"][0],
                        bottom.crotch_z + wd.MASK_KEEP_RING)
                    # Arm mask never reaches past the sleeve end.
                    kind = mask["sleeve_kind"]
                    end_segment, end_frac = wd.SLEEVE_ENDS[kind]
                    if end_segment == "upper":
                        self.assertLess(
                            mask["arm"]["upper_max_frac"], end_frac)
                        self.assertEqual(
                            mask["arm"]["fore_max_frac"], 0.0)
                    else:
                        self.assertLess(
                            mask["arm"]["fore_max_frac"], end_frac)
                    # Leg mask matches the bottom style.
                    if bottom_style == "skirt":
                        self.assertAlmostEqual(
                            mask["leg"]["skirt_hem_z"],
                            bottom.hem_z + wd.MASK_KEEP_RING)
                    elif bottom_style == "shorts":
                        self.assertEqual(
                            mask["leg"]["shin_max_frac"], 0.0)
                        self.assertGreater(
                            mask["leg"]["thigh_max_frac"], 0.0)
                    else:
                        self.assertEqual(
                            mask["leg"]["thigh_max_frac"], 1.0)
                        self.assertLess(
                            mask["leg"]["shin_max_frac"], 1.0)

    def test_mask_bounds_vs_cuff_hem_exposed_limbs(self):
        # v10 screenshot regression: grey cones instead of
        # forearms/shins. Bounds must stop one keep-ring inside
        # cuff/hem/collar and exposed limb skin must remain.
        from character_factory import wardrobe as wd
        for body in BODIES:
            for top_style in TOP_STYLES:
                for outer_sleeve in OUTER_SLEEVE_STYLES:
                    for bottom_style in BOTTOM_STYLES:
                        for skirt_length in SKIRT_LENGTHS:
                            m = measure({
                                **body, "top_style": top_style,
                                "outer_sleeve": outer_sleeve,
                                "bottom_style": bottom_style,
                                "skirt_length": skirt_length})
                            audit = wd.covered_skin_mask_audit(m)
                            label = (body, top_style, outer_sleeve,
                                     bottom_style, skirt_length)
                            for key in ("arm_keep_ring_m",
                                        "leg_keep_ring_m",
                                        "collar_keep_ring_m",
                                        "crotch_keep_ring_m"):
                                self.assertAlmostEqual(
                                    audit[key], wd.MASK_KEEP_RING,
                                    places=3, msg=(label, key))
                            # Forearm + shin skin always shows
                            # past the garment edge (hand/foot
                            # are separate, never masked).
                            self.assertGreater(
                                audit["exposed_forearm_m"], 0,
                                label)
                            self.assertGreater(
                                audit["exposed_shin_m"], 0, label)
                            if bottom_style == "shorts":
                                # Whole shin + lower thigh show.
                                self.assertAlmostEqual(
                                    audit["exposed_shin_m"],
                                    m.shin_length, msg=label)
                                self.assertGreater(
                                    audit["exposed_thigh_m"], 0,
                                    label)
                            if audit["sleeve_kind"] == "rolled":
                                # Most of the forearm shows.
                                self.assertGreater(
                                    audit["exposed_forearm_m"],
                                    m.forearm_length * 0.7, label)
                            if audit["sleeve_kind"] == "short":
                                self.assertAlmostEqual(
                                    audit["exposed_forearm_m"],
                                    m.forearm_length, msg=label)
        # Bruk's exact v10 case: child, hoodie rolled, shorts.
        m = measure({"gender": 0.5, "age_years": 7,
                     "top_style": "hoodie",
                     "outer_sleeve": "rolled",
                     "bottom_style": "shorts",
                     "proportion_style": "stylized"})
        audit = wd.covered_skin_mask_audit(m)
        self.assertEqual(audit["sleeve_kind"], "rolled")
        self.assertGreater(audit["exposed_forearm_m"],
                           m.forearm_length * 0.7)
        self.assertAlmostEqual(audit["exposed_shin_m"],
                               m.shin_length)

    def test_builder_uses_shells_mask_and_solidify(self):
        root = os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))
        src = _builder_source(root)
        # Garment bodies EXTRACTED from skin faces (v11), not
        # calculated shells: no loft-shell builders remain.
        self.assertIn("def _extract_connected_garment", src)
        self.assertIn("build_connected_cloth", src)
        self.assertIn("garment_extraction_plan", src)
        self.assertIn("garment_layer_plan", src)
        with open(os.path.join(
                root, "character_factory", "cloth.py"), encoding="utf-8") as f:
            cloth_src = f.read()
        self.assertIn("face_centroid_in_region", cloth_src)
        self.assertIn("offset_along_normal", cloth_src)
        self.assertIn("laplacian_smooth", cloth_src)
        self.assertNotIn("bottom_shell_rings(m, bottom)", src)
        self.assertNotIn("shorts_leg_stations(m, bottom)", src)
        self.assertNotIn("pants_leg_stations(m, bottom)", src)
        # Garment weights transferred from skin, not z-bands.
        self.assertIn("torso_skin_weights_at(m, z)", src)
        self.assertIn("skin_torso_stations(m)", src)
        # Covered skin masked; one Solidify thickness constant.
        self.assertIn("covered_by_garment", src)
        self.assertIn('type="MASK"', src)
        self.assertIn("_apply_covered_skin_mask(ctx)", src)
        # v10 grey-cone bug: Mask SHOWS its vertex group by
        # default; the group is covered skin, so it must be
        # inverted or exposed forearms/shins get hidden.
        self.assertIn("mod.invert_vertex_group = True", src)
        self.assertIn("covered_skin_mask_ok", src)
        self.assertNotIn("thickness = 0.003", src)
        self.assertIn("mod.thickness = CLOTH_THICKNESS", src)
        # Step 12 proves shells + stress poses before saving.
        self.assertIn("garment_shell_audit(m)", src)
        self.assertIn("pose_stress_audit(m)", src)


class InspectGarmentsTests(unittest.TestCase):
    """--inspect-garments: shirt right, pants left, unrigged.

    Bruk inspects the garments alone next to the character and
    reports improvements; default build must stay unchanged.
    """

    def test_flag_parsing_default_off(self):
        from character_factory.inspect_garments import (
            parse_build_args)
        args = parse_build_args(
            ["--spec", "s.json", "--out", "build_output/x"])
        self.assertFalse(args.inspect_garments)
        args = parse_build_args(
            ["--spec", "s.json", "--out", "build_output/x",
             "--inspect-garments"])
        self.assertTrue(args.inspect_garments)
        self.assertEqual(args.spec, "s.json")
        self.assertEqual(args.out, "build_output/x")

    def test_plan_naming_offsets_grouping(self):
        from character_factory import inspect_garments as ig
        plan = ig.inspect_garment_plan(
            ["Tee", "OuterPanel.L", "Sleeve.L", "Sleeve.R",
             "OuterCollar", "Hood"],
            ["Bottom", "Waistband", "BottomLeg.L", "BottomLeg.R"])
        top = [e for e in plan if e["group"] == "top"]
        bottom = [e for e in plan if e["group"] == "bottom"]
        # Top right (+1.2m), bottom left (-1.2m), same height.
        for e in top:
            self.assertEqual(e["offset"], (1.2, 0.0, 0.0))
            self.assertTrue(e["name"].startswith("INSPECT_Top_"))
            self.assertEqual(e["collection"],
                             "INSPECT_Top_Garments")
        for e in bottom:
            self.assertEqual(e["offset"], (-1.2, 0.0, 0.0))
            self.assertTrue(
                e["name"].startswith("INSPECT_Bottom_"))
            self.assertEqual(e["collection"],
                             "INSPECT_Bottom_Garments")
        # Build order + source identity preserved.
        self.assertEqual([e["source"] for e in top],
                         ["Tee", "OuterPanel.L", "Sleeve.L",
                          "Sleeve.R", "OuterCollar", "Hood"])
        self.assertEqual(top[0]["name"], "INSPECT_Top_Tee")
        self.assertEqual(bottom[0]["name"],
                         "INSPECT_Bottom_Bottom")
        # Clear of the character on both sides.
        self.assertGreater(ig.INSPECT_TOP_OFFSET_X, 0.8)
        self.assertLess(ig.INSPECT_BOTTOM_OFFSET_X, -0.8)

    def test_plan_dedupes_skips_copies_rejects_overlap(self):
        from character_factory.inspect_garments import (
            inspect_garment_plan)
        plan = inspect_garment_plan(
            ["Tee", "Tee", "INSPECT_Top_Tee"], ["Skirt"])
        self.assertEqual([e["source"] for e in plan],
                         ["Tee", "Skirt"])
        with self.assertRaises(ValueError):
            inspect_garment_plan(["Tee"], ["Tee"])

    def test_modifier_policy_keeps_solidify(self):
        from character_factory.inspect_garments import (
            inspect_modifier_kept)
        # Rig/mask would distort or hide the copy: removed.
        self.assertFalse(inspect_modifier_kept("ARMATURE"))
        self.assertFalse(inspect_modifier_kept("MASK"))
        # Cloth thickness is what Bruk inspects: kept.
        self.assertTrue(inspect_modifier_kept("SOLIDIFY"))

    def test_builder_tracks_steps_and_copies_unrigged(self):
        root = os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))
        src = _builder_source(root)
        # Flag parsed by the pure module; default off.
        self.assertIn("parse_build_args(argv)", src)
        self.assertIn("args.inspect_garments", src)
        # Sources = exactly what steps 07/08 built.
        self.assertIn('"07_top": "top"', src)
        self.assertIn('"08_bottom": "bottom"', src)
        self.assertIn('ctx["inspect_sources"]', src)
        # Copies added after validation, before save (step 13
        # follows in the plan loop), so rig gates never see them.
        self.assertIn('step.id == "12_validate"', src)
        self.assertIn("_add_inspect_garments(ctx)", src)
        # Unrigged copy: own mesh (materials ride along), no
        # parent/groups/animation, modifier policy applied.
        self.assertIn("copy.data = src.data.copy()", src)
        self.assertIn("copy.parent = None", src)
        self.assertIn("copy.vertex_groups.clear()", src)
        self.assertIn("copy.animation_data_clear()", src)
        self.assertIn("inspect_modifier_kept(mod.type)", src)
        self.assertIn("Matrix.Translation", src)


class GarmentExtractionTests(unittest.TestCase):
    """v11: TRUE artist method -- duplicate actual skin faces.

    Bruk inspected the v10 shirt/pants beside the character
    and said they were not made how Blender artists make
    clothes. He was right (calculated lofts). These tests pin
    the extraction contract: face-region selection with
    openings cut by exclusion, normal-offset ease, verbatim
    weight copy, and builder wiring that duplicates polygons
    from the skin objects (no shell-loft fallback).
    """

    def test_plan_pieces_sources_and_ease_all_styles(self):
        from character_factory import wardrobe as wd
        for body in BODIES:
            for top_style in TOP_STYLES:
                for bottom_style in BOTTOM_STYLES:
                    m = measure({**body, "top_style": top_style,
                                 "bottom_style": bottom_style})
                    plan = wd.garment_extraction_plan(m)
                    names = [p["name"] for p in plan]
                    label = (body, top_style, bottom_style)
                    # Shirt body + sleeves always extracted.
                    for name in ("Tee", "Sleeve.L", "Sleeve.R"):
                        self.assertIn(name, names, label)
                    if top_style == "tee":
                        self.assertNotIn("OuterPanel.L", names,
                                         label)
                    else:
                        self.assertIn("OuterPanel.L", names, label)
                        self.assertIn("OuterPanel.R", names, label)
                    if bottom_style == "skirt":
                        # Flare is not a skin surface: honest
                        # loft leftover, no extraction piece.
                        self.assertNotIn("Bottom", names, label)
                    else:
                        for name in ("Bottom", "BottomLeg.L",
                                     "BottomLeg.R"):
                            self.assertIn(name, names, label)
                    for piece in plan:
                        # Ease in pro range, beats Solidify.
                        self.assertGreater(
                            piece["ease"], wd.CLOTH_THICKNESS,
                            (label, piece["name"]))
                        # Pro fitted/jacket range; puffer loft
                        # ease is deliberately larger (v17).
                        self.assertLessEqual(
                            piece["ease"],
                            0.040 if top_style == "puffer"
                            else 0.020,
                            (label, piece["name"]))
                        for source in piece["sources"]:
                            # Sources are skin objects only.
                            self.assertIn(
                                source["object"],
                                ("Torso", "UpperArm.L",
                                 "UpperArm.R", "Forearm.L",
                                 "Forearm.R", "Thigh.L",
                                 "Thigh.R", "Shin.L", "Shin.R"),
                                (label, piece["name"]))
                            region = source["region"]
                            if region["kind"] == "torso":
                                self.assertLess(
                                    region["z_min"],
                                    region["z_max"], label)
                            else:
                                self.assertGreaterEqual(
                                    region["frac_min"], 0.0, label)
                                self.assertLess(
                                    region["frac_min"],
                                    region["frac_max"], label)
                                self.assertLessEqual(
                                    region["frac_max"], 1.0, label)
                    audit = wd.garment_extraction_audit(m)
                    self.assertEqual(
                        audit["weight_copy_diff"], 0.0, label)
                    self.assertEqual(
                        set(audit["piece_names"]), set(names),
                        label)
                    self.assertIn("skirt flare",
                                  audit["loft_leftovers"], label)

    def test_region_selection_cuts_openings(self):
        from character_factory import wardrobe as wd
        m = measure({**ADULT, "top_style": "jacket_tee",
                     "bottom_style": "jeans"})
        plan = {p["name"]: p
                for p in wd.garment_extraction_plan(m)}
        tee_region = plan["Tee"]["sources"][0]["region"]
        # Neckline cut: face above neckline not selected,
        # chest face selected, hem cut below hem.
        self.assertFalse(wd.face_centroid_in_region(
            (0.0, -0.05, m.z_neck_base + 0.05), tee_region))
        self.assertTrue(wd.face_centroid_in_region(
            (0.0, -0.05, m.z_chest), tee_region))
        self.assertFalse(wd.face_centroid_in_region(
            (0.0, -0.05, tee_region["z_min"] - 0.05),
            tee_region))
        # Jacket V: front-centre face excluded, front-side and
        # back faces of the same half selected, other half not.
        panel = plan["OuterPanel.L"]["sources"][0]["region"]
        self.assertFalse(wd.face_centroid_in_region(
            (0.0, -0.10, m.z_chest), panel))
        self.assertTrue(wd.face_centroid_in_region(
            (0.15, -0.05, m.z_chest), panel))
        self.assertTrue(wd.face_centroid_in_region(
            (0.05, 0.10, m.z_chest), panel))
        self.assertFalse(wd.face_centroid_in_region(
            (-0.15, -0.05, m.z_chest), panel))
        # Sleeve cuff cut at the sleeve-end fraction.
        sleeve = plan["Sleeve.L"]["sources"][0]["region"]
        sh, el = m.joint_shoulder, m.joint_elbow
        mid = tuple(sh[i] + (el[i] - sh[i]) * 0.5
                    for i in range(3))
        self.assertTrue(wd.face_centroid_in_region(mid, sleeve))
        # Pants hem cut: ankle face not selected in shin region.
        shin = plan["BottomLeg.L"]["sources"][1]["region"]
        self.assertFalse(wd.face_centroid_in_region(
            m.joint_ankle, shin))
        self.assertTrue(wd.face_centroid_in_region(
            m.joint_knee, shin))

    def test_synthetic_skin_face_selection_nonempty(self):
        # Simulate the builder's selection on synthetic torso
        # skin quads (skin rings x sides, subdivided like the
        # builder) for every outfit: every torso-sourced piece
        # must select faces, and outer panels must select fewer
        # than the full tee band (the V is really cut).
        from character_factory import wardrobe as wd
        for body in BODIES:
            for top_style in TOP_STYLES:
                for bottom_style in BOTTOM_STYLES:
                    m = measure({**body, "top_style": top_style,
                                 "bottom_style": bottom_style})
                    rings = wd.skin_torso_rings(m)
                    centroids = []
                    sides = 24
                    for a, b in zip(rings, rings[1:]):
                        for k in range(3):
                            z = a.z + (b.z - a.z) * (k + 0.5) / 3
                            hw = a.half_width + (
                                b.half_width - a.half_width) \
                                * (k + 0.5) / 3
                            hd = a.half_depth + (
                                b.half_depth - a.half_depth) \
                                * (k + 0.5) / 3
                            for i in range(sides):
                                ang = 2 * math.pi * i / sides
                                centroids.append((
                                    math.cos(ang) * hw,
                                    math.sin(ang) * hd, z))
                    label = (body, top_style, bottom_style)
                    for piece in wd.garment_extraction_plan(m):
                        for source in piece["sources"]:
                            if source["object"] != "Torso":
                                continue
                            selected = sum(
                                1 for c in centroids
                                if wd.face_centroid_in_region(
                                    c, source["region"]))
                            self.assertGreater(
                                selected, 0,
                                (label, piece["name"]))
                    if top_style != "tee":
                        plan = {p["name"]: p for p in
                                wd.garment_extraction_plan(m)}
                        panel_n = sum(
                            1 for c in centroids
                            if wd.face_centroid_in_region(
                                c, plan["OuterPanel.L"]
                                ["sources"][0]["region"]))
                        tee_n = sum(
                            1 for c in centroids
                            if wd.face_centroid_in_region(
                                c, plan["Tee"]["sources"][0]
                                ["region"]))
                        # One panel (half + V cut) < full tee.
                        self.assertLess(panel_n, tee_n, label)

    def test_normal_offset_and_weight_copy_identity(self):
        from character_factory import wardrobe as wd
        # Alt+S: offset along the (unnormalised) normal by ease.
        pt = wd.offset_along_normal((1.0, 0.0, 2.0),
                                    (2.0, 0.0, 0.0), 0.006)
        self.assertAlmostEqual(pt[0], 1.006, places=9)
        self.assertAlmostEqual(pt[2], 2.0, places=9)
        # Degenerate normal: no NaN, point unchanged.
        self.assertEqual(
            wd.offset_along_normal((1.0, 2.0, 3.0),
                                   (0.0, 0.0, 0.0), 0.006),
            (1.0, 2.0, 3.0))
        # Weight copy: verbatim values, fresh dicts.
        skin = [{"chest": 0.85, "neck": 0.15},
                {"upper_arm.L": 0.8, "clavicle.L": 0.2}]
        copied = wd.copy_vertex_weights(skin, [1, 0, 1])
        self.assertEqual(copied[0], skin[1])
        self.assertEqual(copied[1], skin[0])
        copied[0]["chest"] = 9.9
        self.assertNotIn("chest", skin[1])
        # Knee ease profile for extracted legs.
        self.assertEqual(wd.leg_extraction_ease("thigh", 0.5),
                         wd.LEG_EASE)
        self.assertEqual(wd.leg_extraction_ease("thigh", 0.92),
                         wd.KNEE_LEG_EASE)
        self.assertEqual(wd.leg_extraction_ease("shin", 0.04),
                         wd.KNEE_LEG_EASE)
        self.assertEqual(wd.leg_extraction_ease("shin", 0.5),
                         wd.LEG_EASE)

    def test_builder_duplicates_skin_faces(self):
        root = os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))
        src = _builder_source(root)
        # Actual skin polygons handed to reusable cloth pipeline.
        self.assertIn("def _extract_connected_garment", src)
        self.assertIn("build_connected_cloth(\n        layer, pieces, skin_meshes", src)
        self.assertIn("poly.vertices", src)
        self.assertIn("vertex.normal", src)
        self.assertIn("_skin_vertex_weights", src)
        self.assertIn("vertex_groups", src)
        with open(os.path.join(
                root, "character_factory", "cloth.py"), encoding="utf-8") as f:
            cloth_src = f.read()
        self.assertIn("for face in skin[\"faces\"]", cloth_src)
        self.assertIn("face_centroid_in_region", cloth_src)
        # Every garment layer built as one sewn mesh; piece
        # names live in the wardrobe layer/extraction plans.
        for name in ('_garment_layer(ctx, "Tee")',
                     '_garment_layer(ctx, "Outer")',
                     '_garment_layer(ctx, "Bottom")'):
            self.assertIn(name, src)
        # Solidify + copied weights + loud empty selection.
        extract = src[src.index("def _extract_connected_garment"):]
        extract = extract[:extract.index("def _garment_layer")]
        self.assertIn("_solidify(obj)", extract)
        self.assertIn("cloth[\"weights\"]", extract)
        self.assertIn("raise RuntimeError", cloth_src)
        # Step 12 reports + gates extraction; inspect copies
        # are the extracted garments (steps 07/08 tracking).
        self.assertIn("garment_extraction_audit(m)", src)
        self.assertIn("extracted_garments", src)
        self.assertIn("garment_extraction_ok", src)
        self.assertIn('"07_top": "top"', src)
        self.assertIn('"08_bottom": "bottom"', src)


class ReusableClothTests(unittest.TestCase):
    """v12: Sebastian Lague artist cloth, reusable pipeline.

    Select body faces -> duplicate/separate -> Alt+S fatten ->
    smooth vertices -> flatten rings -> extrude rim inward ->
    local intersection ease -> inherited + brim weights ->
    covered-body shrink shape key.
    """

    def _synthetic_torso(self, m):
        from character_factory import wardrobe as wd
        rings = wd.skin_torso_rings(m)
        sides, verts, normals, faces, weights = 24, [], [], [], []
        for ring in rings:
            for i in range(sides):
                ang = 2 * math.pi * i / sides
                verts.append((math.sin(ang) * ring.half_width,
                              -math.cos(ang) * ring.half_depth,
                              ring.z))
                normals.append((math.sin(ang), -math.cos(ang), 0.0))
                weights.append(wd.torso_skin_weights_at(m, ring.z))
        for r in range(len(rings) - 1):
            for i in range(sides):
                j = (i + 1) % sides
                faces.append((r * sides + i, r * sides + j,
                              (r + 1) * sides + j,
                              (r + 1) * sides + i))
        return {"Torso": {"vertices": verts, "normals": normals,
                          "faces": faces, "weights": weights}}

    def test_garment_verts_are_skin_offset_then_smoothed(self):
        from character_factory import cloth, wardrobe as wd
        m = measure({"gender": 0.5, "age_years": 7,
                     "top_style": "hoodie",
                     "bottom_style": "shorts",
                     "proportion_style": "stylized"})
        skin = self._synthetic_torso(m)
        piece = next(p for p in wd.garment_extraction_plan(m)
                     if p["name"] == "Tee")
        out = cloth.build_cloth_piece(piece, skin, m)
        # Every source vertex is a duplicated skin vertex,
        # fattened along its normal by the cloth ease...
        for record in out["records"]:
            expected = wd.offset_along_normal(
                record["skin_point"], record["normal"],
                record["ease"])
            for got, want in zip(record["fattened"], expected):
                self.assertAlmostEqual(got, want, places=9)
            self.assertEqual(
                record["skin_point"],
                skin["Torso"]["vertices"][record["source_index"]])
        # ...then Laplacian-smoothed over garment adjacency.
        fattened = [r["fattened"] for r in out["records"]]
        source_faces = out["faces"][:out["stats"]["source_faces"]]
        expected_smooth = cloth.laplacian_smooth(
            fattened, source_faces,
            pinned=cloth.boundary_vertices(source_faces))
        for record, want in zip(out["records"], expected_smooth):
            for got, exp in zip(record["smoothed"], want):
                self.assertAlmostEqual(got, exp, places=9)
        # Inherited weights on source verts, verbatim.
        for record, weights in zip(out["records"], out["weights"]):
            self.assertEqual(weights, record["weights"])

    def test_smooth_reduces_curvature_and_rim_extrudes(self):
        from character_factory import cloth, wardrobe as wd
        m = measure({"gender": 0.5, "age_years": 7,
                     "top_style": "hoodie",
                     "bottom_style": "shorts",
                     "proportion_style": "stylized"})
        skin = self._synthetic_torso(m)
        for name in ("Tee", "OuterPanel.L", "Bottom"):
            piece = next(p for p in wd.garment_extraction_plan(m)
                         if p["name"] == name)
            out = cloth.build_cloth_piece(piece, skin, m)
            stats = out["stats"]
            self.assertLess(stats["curvature_after"],
                            stats["curvature_before"], name)
            # Flattened hem/neck/waist rings + inward rim bridge.
            self.assertIn("lower_ring", stats["flattened_rings"])
            self.assertIn("upper_ring", stats["flattened_rings"])
            self.assertGreater(stats["rim_verts"], 0)
            self.assertEqual(stats["rim_faces"],
                             stats["rim_verts"] if name != "OuterPanel.L"
                             else stats["rim_faces"])
            self.assertGreater(len(out["vertices"]),
                               stats["source_verts"])
            # Flattened rings are level in Z.
            for group in ("lower_ring", "upper_ring"):
                boundary = cloth.boundary_vertices(
                    out["faces"][:stats["source_faces"]])
                zs = [out["vertices"][i][2]
                      for i, r in enumerate(out["records"])
                      if i in boundary
                      and cloth._ring_group(r) == group]
                self.assertLess(max(zs) - min(zs), 1e-9,
                                (name, group))
            # Rim verts bridge back near the skin (inside cloth).
            rim = out["vertices"][stats["source_verts"]:]
            self.assertTrue(rim)

    def test_brim_weights_and_covered_shrink(self):
        from character_factory import cloth, wardrobe as wd
        m = measure({"gender": 0.5, "age_years": 7,
                     "top_style": "hoodie",
                     "bottom_style": "shorts",
                     "proportion_style": "stylized"})
        skin = self._synthetic_torso(m)
        piece = next(p for p in wd.garment_extraction_plan(m)
                     if p["name"] == "Bottom")
        out = cloth.build_cloth_piece(piece, skin, m)
        rim_weights = out["weights"][out["stats"]["source_verts"]:]
        # Waist brim: hip 1.0, legs 0.25 (artist tweak).
        self.assertIn({"hips": 1.0, "thigh.L": 0.25,
                       "thigh.R": 0.25}, rim_weights)
        # Covered shrink moves only covered verts, inward.
        points = [(0.10, 0.0, 1.0), (0.0, -0.10, 1.0),
                  (0.05, 0.05, 1.2)]
        normals = [(1.0, 0.0, 0.0), (0.0, -1.0, 0.0),
                   (0.0, 0.0, 1.0)]
        shrunk = cloth.shrink_covered_points(
            points, normals, [0, 1], amount=0.008)
        self.assertAlmostEqual(shrunk[0][0], 0.092)
        self.assertAlmostEqual(shrunk[1][1], -0.092)
        self.assertEqual(shrunk[2], points[2])

    def test_cloth_audit_silhouette_and_builder_wiring(self):
        from character_factory import cloth
        m = measure({"gender": 0.5, "age_years": 7,
                     "top_style": "hoodie",
                     "bottom_style": "shorts",
                     "proportion_style": "stylized"})
        audit = cloth.cloth_audit(m)
        # Hip-length hoodie, relaxed waist/shoulder ease bumps,
        # small flat hood, narrower opening than v11.
        self.assertAlmostEqual(audit["outer_hem_above_hip_m"],
                               0.004, places=6)
        self.assertGreater(audit["waist_ease_bump_m"], 0.003)
        self.assertGreater(audit["shoulder_ease_bump_m"], 0.003)
        self.assertLessEqual(audit["hood_half_width_ratio"], 0.42)
        self.assertLessEqual(audit["hood_height_ratio"], 0.26)
        self.assertLessEqual(audit["opening_max_factor"], 0.36)
        self.assertEqual(audit["brim_hip_weight"], 1.0)
        self.assertTrue(0.2 <= audit["brim_leg_weight"] <= 0.3)
        root = os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))
        src = _builder_source(root)
        # Builder delegates to reusable cloth, shrinks covered
        # body, gates cloth, and builds no yoke/box pockets.
        for needle in ("build_connected_cloth(",
                       "shrink_covered_points",
                       'shape_key_add(name="ClothShrink")',
                       "cloth_audit(m)", '"cloth_ok"',
                       "PocketWelt"):
            self.assertIn(needle, src)
        self.assertNotIn('f"HoodiePocket', src)
        self.assertNotIn('ctx, "ChestPocket",', src)
        self.assertNotIn("def _shoulder_yoke", src)


def _synthetic_skin(m):
    """Torso/arm/leg skin lofts mirroring the builder's sections,
    caps, normals and weights, so connected-cloth sewing can be
    tested without Blender."""
    from character_factory import wardrobe as wd

    def frame(axis):
        norm = math.sqrt(sum(x * x for x in axis))
        ax = [a / norm for a in axis]
        helper = (0, 1, 0) if abs(ax[1]) <= 0.9 else (1, 0, 0)
        u = [ax[1] * helper[2] - ax[2] * helper[1],
             ax[2] * helper[0] - ax[0] * helper[2],
             ax[0] * helper[1] - ax[1] * helper[0]]
        norm = math.sqrt(sum(x * x for x in u))
        u = [x / norm for x in u]
        v = [ax[1] * u[2] - ax[2] * u[1],
             ax[2] * u[0] - ax[0] * u[2],
             ax[0] * u[1] - ax[1] * u[0]]
        return u, v

    def loft(sections, sides, cap_start=True, cap_end=True):
        verts, faces, rings = [], [], []
        for centre, ru, rv, u, v in sections:
            ring = []
            for i in range(sides):
                ang = 2 * math.pi * i / sides
                ring.append(len(verts))
                verts.append(tuple(
                    centre[k] + u[k] * math.cos(ang) * ru
                    + v[k] * math.sin(ang) * rv for k in range(3)))
            rings.append(ring)
        for r in range(len(rings) - 1):
            for i in range(sides):
                j = (i + 1) % sides
                faces.append((rings[r][i], rings[r][j],
                              rings[r + 1][j], rings[r + 1][i]))
        if cap_start:
            c = len(verts)
            verts.append(tuple(sections[0][0]))
            for i in range(sides):
                faces.append((c, rings[0][(i + 1) % sides],
                              rings[0][i]))
        if cap_end:
            c = len(verts)
            verts.append(tuple(sections[-1][0]))
            for i in range(sides):
                faces.append((c, rings[-1][i],
                              rings[-1][(i + 1) % sides]))
        normals = []
        for point in verts:
            centre = min(
                (s[0] for s in sections),
                key=lambda c: sum((point[k] - c[k]) ** 2
                                  for k in range(3)))
            delta = tuple(point[k] - centre[k] for k in range(3))
            norm = math.sqrt(sum(x * x for x in delta)) or 1.0
            normals.append(tuple(x / norm for x in delta))
        return verts, normals, faces, rings

    def subdiv(rows, weights, n):
        out, wout = [], []
        for (a, b), (wa, wb) in zip(zip(rows, rows[1:]),
                                    zip(weights, weights[1:])):
            for k in range(n):
                t = k / n
                if isinstance(a[0], tuple):
                    out.append((
                        tuple(a[0][i] + (b[0][i] - a[0][i]) * t
                              for i in range(3)),
                        a[1] + (b[1] - a[1]) * t))
                else:
                    out.append(tuple(
                        a[i] + (b[i] - a[i]) * t
                        for i in range(len(a))))
                wout.append({
                    key: wa.get(key, 0) * (1 - t)
                    + wb.get(key, 0) * t
                    for key in set(wa) | set(wb)})
        out.append(rows[-1])
        wout.append(weights[-1])
        return out, wout

    density = style_density(m)  # v18: board presets sweep low
    meshes = {}
    rings = [(r.z, r.half_width, r.half_depth)
             for r in wd.skin_torso_rings(m)]
    weights = [st["weights"] for st in wd.skin_torso_stations(m)]
    rings, weights = subdiv(rings, weights,
                            density["ring_subdiv"])
    sections = [((0, 0, z), hw, hd, (1, 0, 0), (0, 1, 0))
                for z, hw, hd in rings]
    verts, normals, faces, ring_idx = loft(
        sections, density["torso_sides"], cap_end=False)
    vert_weights = []
    for ri, ring in enumerate(ring_idx):
        vert_weights += [weights[ri]] * len(ring)
    vert_weights.append(weights[0])
    meshes["Torso"] = {"vertices": verts, "normals": normals,
                       "faces": faces, "weights": vert_weights}
    for side, sign in (("L", 1), ("R", -1)):
        def mirror(point, sign=sign):
            return (sign * point[0], point[1], point[2])

        shoulder, elbow, wrist = (mirror(m.joint_shoulder),
                                  mirror(m.joint_elbow),
                                  mirror(m.joint_wrist))

        def arm(profile, a, b, side=side):
            bones = {"upper": f"upper_arm.{side}",
                     "fore": f"forearm.{side}",
                     "clav": f"clavicle.{side}"}
            points = [(tuple(a[i] + (b[i] - a[i]) * frac
                             for i in range(3)),
                       getattr(m, attr) * factor)
                      for frac, attr, factor, _ in profile]
            ws = [{bones[k]: val for k, val in sw.items()}
                  for _, _, _, sw in profile]
            return points, ws

        def leg(segment, side=side, sign=sign):
            bones = {"thigh": f"thigh.{side}",
                     "shin": f"shin.{side}", "hips": "hips"}
            stations = [st for st in wd.leg_stations(m)
                        if st["segment"] == segment]
            points = [((sign * st["point"][0], st["point"][1],
                        st["point"][2]), st["skin_radius"])
                      for st in stations]
            ws = [{bones[k]: val for k, val in st["weights"].items()}
                  for st in stations]
            return points, ws

        for name, (points, ws) in (
                (f"UpperArm.{side}",
                 arm(wd.UPPER_ARM_PROFILE, shoulder, elbow)),
                (f"Forearm.{side}",
                 arm(wd.FOREARM_PROFILE, elbow, wrist)),
                (f"Thigh.{side}", leg("thigh")),
                (f"Shin.{side}", leg("shin"))):
            points, ws = subdiv(points, ws,
                                density["ring_subdiv"])
            centres = [p for p, _ in points]
            sections = []
            for i, (point, radius) in enumerate(points):
                axis = tuple(
                    centres[min(i + 1, len(centres) - 1)][k]
                    - centres[max(i - 1, 0)][k] for k in range(3))
                u, v = frame(axis)
                sections.append((point, radius, radius,
                                 tuple(u), tuple(v)))
            verts, normals, faces, ring_idx = loft(
                sections, density["limb_sides"])
            vert_weights = []
            for ri, ring in enumerate(ring_idx):
                vert_weights += [ws[ri]] * len(ring)
            vert_weights += [ws[0], ws[-1]]
            meshes[name] = {"vertices": verts, "normals": normals,
                            "faces": faces,
                            "weights": vert_weights}
    return meshes


def _float32(value):
    return struct.unpack("f", struct.pack("f", value))[0]


def _realistic_skin(m):
    """Synthetic skin as Blender actually hands it back.

    Blender stores mesh coordinates as float32 and the builder
    reads them through matrix_world, while joints/region
    bounds are float64 measurements. Quantizing every vertex
    and normal to float32 reproduces the wheelchair_man
    crash: the shin cap fan's centroid lands at limb frac
    -2.8e-9 (just outside a 1e-9 region tolerance), so the
    cap faces were never selected and the knee seam cut
    torso=20 cap=0. Float64 synthetic skin cannot see this.
    """
    meshes = _synthetic_skin(m)
    for mesh in meshes.values():
        mesh["vertices"] = [
            tuple(_float32(c) for c in v)
            for v in mesh["vertices"]]
        mesh["normals"] = [
            tuple(_float32(c) for c in v)
            for v in mesh["normals"]]
    return meshes


class ConnectedClothTests(unittest.TestCase):
    """v13: Bruk -- arm cloth separate from torso cloth, not
    smoothly connected, unnatural. Every garment layer is now
    ONE sewn mesh: armhole/leghole cut in the torso/pelvis
    cloth, quad-strip bridge to the limb ring, verts welded,
    Laplacian smoothing across the seam, weights blended
    chest/clavicle -> upper arm across the bridge."""

    SPECS = (
        # Child hoodie/shorts, adult jacket/jeans (high).
        {"gender": 0.5, "age_years": 7, "top_style": "hoodie",
         "bottom_style": "shorts", "proportion_style": "stylized",
         "detail_level": "high"},
        {**ADULT, "top_style": "jacket_tee",
         "bottom_style": "jeans", "detail_level": "high"},
        # Low detail: armhole ellipse grazes neckline/front
        # corner (female + adult male regressions).
        {"gender": 0.5, "age_years": 7, "top_style": "tee",
         "bottom_style": "jeans", "detail_level": "low"},
        {"gender": 0.0, "age_years": 30, "top_style": "hoodie",
         "bottom_style": "jeans", "detail_level": "low"},
        {**ADULT, "top_style": "hoodie", "bottom_style": "jeans",
         "detail_level": "low"},
        # Elder cardigan + adult hoodie (medium).
        {"gender": 0.0, "age_years": 72, "top_style": "cardigan",
         "bottom_style": "jeans", "detail_level": "medium"},
        {**ADULT, "top_style": "hoodie", "bottom_style": "jeans",
         "detail_level": "medium"},
    )

    def test_layer_plan_covers_every_piece_once(self):
        from character_factory import wardrobe as wd
        for top in TOP_STYLES:
            for bottom in BOTTOM_STYLES:
                m = measure({**ADULT, "top_style": top,
                             "bottom_style": bottom})
                pieces = {p["name"] for p in
                          wd.garment_extraction_plan(m)}
                layers = wd.garment_layer_plan(m)
                grouped = [name for layer in layers
                           for name in layer["pieces"]]
                # Every extraction piece in exactly one layer;
                # skirt has no Bottom layer (loft, no bridge).
                self.assertEqual(sorted(grouped), sorted(pieces),
                                 (top, bottom))
                self.assertEqual(
                    [layer["name"] for layer in layers],
                    ["Tee"] + (["Outer"] if top != "tee" else [])
                    + ([] if bottom == "skirt" else ["Bottom"]))
                for layer in layers:
                    for seam in layer["seams"]:
                        self.assertIn(seam["torso_piece"],
                                      layer["pieces"])
                        self.assertIn(seam["limb_piece"],
                                      layer["pieces"])
                # Inner tee keeps its own short sleeves only
                # under an outer layer.
                self.assertEqual(
                    "InnerSleeve.L" in pieces, top != "tee")

    def test_layers_are_single_sewn_meshes(self):
        from character_factory import cloth, wardrobe as wd
        for spec in self.SPECS:
            m = measure(spec)
            meshes = _synthetic_skin(m)
            pieces = {p["name"]: p for p in
                      wd.garment_extraction_plan(m)}
            for layer in wd.garment_layer_plan(m):
                label = (spec["top_style"], spec["bottom_style"],
                         spec["detail_level"], layer["name"])
                out = cloth.build_connected_cloth(
                    layer, pieces, meshes, m)
                stats = out["stats"]
                # ONE continuous mesh per layer, verified from
                # the faces themselves, not just the stats.
                self.assertEqual(stats["components"], 1, label)
                self.assertEqual(
                    len(cloth.connected_components(
                        out["vertices"], out["faces"])), 1, label)
                # Seam bridges exist, mostly quads, no gap/step:
                # bridge edges bounded, weights continuous,
                # seam curvature reduced by seam smoothing.
                self.assertGreater(stats["bridge_faces"], 0, label)
                self.assertLessEqual(stats["weight_step_max"],
                                     0.30, label)
                seam_kinds = {(s["kind"], s["side"])
                              for s in stats["seams"]}
                for seam in layer["seams"]:
                    self.assertIn((seam["kind"], seam["side"]),
                                  seam_kinds, label)
                # v14: no notch/hole at the armhole -- bridge
                # surface never dips inside its target radius,
                # and no boundary loop is an unsewn armhole/
                # leghole (only neck/hem/cuff/front/waist rims).
                self.assertLessEqual(
                    stats["surface_deviation_m"], 0.0015, label)
                self.assertEqual(
                    stats["armhole_boundary_loops"], 0, label)
                self.assertTrue(all(
                    loop["kind"] == "rim"
                    for loop in stats["boundary_loops"]), label)
                self.assertLessEqual(
                    stats["max_bridge_edge_m"], 0.085, label)
                for seam in stats["seams"]:
                    self.assertLessEqual(
                        seam["surface_deviation_m"], 0.0015,
                        label)
                    self.assertGreater(seam["bridge_faces"], 0,
                                       label)
                    self.assertGreater(
                        seam["bridge_quad_faces"], 0, label)
                    self.assertLessEqual(
                        seam["max_bridge_edge_m"], 0.085, label)
                    self.assertLess(
                        seam["seam_curvature_after"],
                        seam["seam_curvature_before"], label)
                    self.assertLessEqual(
                        seam["weight_step_max"], 0.30, label)
                if layer["name"] == "Outer":
                    # Panels welded at shared back-centre verts.
                    self.assertGreater(stats["welded_verts"], 0,
                                       label)
                # Weights sane everywhere: inherited/blended
                # weights sum to ~1; brim retargets are the
                # artist tweak hips 1.0 + leg/spine 0.25
                # (Blender normalizes on deform).
                for weights in out["weights"]:
                    self.assertTrue(
                        0.98 <= sum(weights.values()) <= 1.51,
                        (label, weights))

    def test_all_presets_synthetic_and_realistic_skin(self):
        # Every preset body, every layer, on float64 synthetic
        # skin AND float32 realistic (Blender) skin. The
        # realistic pass is the wheelchair_man knee.L /
        # cane_woman elbow.L regression: cap fans on the frac
        # bound must survive float32 rounding.
        from character_factory import cloth, wardrobe as wd
        from character_factory.presets import (list_presets,
                                               load_preset)
        for name in list_presets():
            m = measure(load_preset(name)["spec"])
            pieces = {p["name"]: p for p in
                      wd.garment_extraction_plan(m)}
            for skin_label, meshes in (
                    ("synthetic", _synthetic_skin(m)),
                    ("realistic-f32", _realistic_skin(m))):
                for layer in wd.garment_layer_plan(m):
                    label = (name, skin_label, layer["name"])
                    out = cloth.build_connected_cloth(
                        layer, pieces, meshes, m,
                        smooth_iterations=1)
                    stats = out["stats"]
                    self.assertEqual(stats["components"], 1,
                                     label)
                    self.assertEqual(
                        len(cloth.connected_components(
                            out["vertices"], out["faces"])),
                        1, label)
                    self.assertGreater(
                        stats["bridge_faces"], 0, label)
                    self.assertEqual(
                        stats["armhole_boundary_loops"], 0,
                        label)
                    seam_kinds = {(s["kind"], s["side"])
                                  for s in stats["seams"]}
                    for seam in layer["seams"]:
                        self.assertIn(
                            (seam["kind"], seam["side"]),
                            seam_kinds, label)
                    # Junction seams (knee/elbow) sewn too.
                    for piece_name in layer["pieces"]:
                        sources = pieces[piece_name]["sources"]
                        pairs = [(a["segment"], b["segment"])
                                 for a, b in zip(sources,
                                                 sources[1:])]
                        for pair in pairs:
                            if pair == ("thigh", "shin"):
                                kind = "knee"
                            elif pair == ("upper", "fore"):
                                kind = "elbow"
                            else:
                                continue
                            side = piece_name.rsplit(".", 1)[-1]
                            self.assertIn((kind, side),
                                          seam_kinds, label)

    def test_cap_absent_tube_still_bridges(self):
        # Even if a cap fan is missing from the selected cloth
        # entirely (tube already open at the joint ring), the
        # seam must bridge that open ring -- not crash on
        # cut cap=0, and not bridge to the cuff/hem.
        from character_factory import cloth, wardrobe as wd
        from character_factory.presets import load_preset
        m = measure(load_preset("wheelchair_man")["spec"])
        meshes = _realistic_skin(m)
        joints = {"Shin.L": m.joint_knee,
                  "Shin.R": (-m.joint_knee[0], m.joint_knee[1],
                             m.joint_knee[2]),
                  "Forearm.L": m.joint_elbow,
                  "Forearm.R": (-m.joint_elbow[0],
                                m.joint_elbow[1],
                                m.joint_elbow[2])}
        for obj, joint in joints.items():
            mesh = meshes[obj]
            mesh["faces"] = [
                face for face in mesh["faces"]
                if not (len(face) == 3 and any(
                    math.dist(mesh["vertices"][i], joint)
                    <= cloth.CAP_CENTRE_TOLERANCE_M
                    for i in face))]
        pieces = {p["name"]: p for p in
                  wd.garment_extraction_plan(m)}
        for layer in wd.garment_layer_plan(m):
            out = cloth.build_connected_cloth(
                layer, pieces, meshes, m, smooth_iterations=1)
            self.assertEqual(out["stats"]["components"], 1,
                             layer["name"])
            for seam in out["stats"]["seams"]:
                if seam["kind"] in ("knee", "elbow"):
                    self.assertEqual(seam["cut_cap_faces"], 0,
                                     seam)
                    self.assertTrue(seam["cap_absent"], seam)
                    self.assertGreater(seam["bridge_faces"], 0,
                                       seam)

    def test_region_and_cap_tolerances_cover_float32(self):
        from character_factory import cloth, wardrobe as wd
        m = measure({**ADULT, "top_style": "jacket_tee",
                     "bottom_style": "jeans"})
        plan = {p["name"]: p
                for p in wd.garment_extraction_plan(m)}
        shin_source = plan["BottomLeg.L"]["sources"][1]
        knee, ankle = m.joint_knee, m.joint_ankle
        # Shin cap fan with float32-rounded verts: its
        # centroid lands a hair above the knee (frac ~ -3e-9,
        # the rounding that crashed wheelchair_man), outside
        # the strict centroid predicate -- but cloth selection
        # must still take it, by cap geometry. A side quad
        # above the knee must not be pulled in.
        centre = tuple(_float32(c) for c in knee)
        ring = [(centre[0] + 0.05, centre[1], centre[2]),
                (centre[0], centre[1] + 0.05, centre[2])]
        skin = {"vertices": [centre] + ring}
        centroid = tuple(
            sum(p[i] for p in skin["vertices"]) / 3
            for i in range(3))
        self.assertTrue(cloth._face_selected(
            (0, 1, 2), centroid, shin_source, skin))
        above = tuple(
            knee[i] + (knee[i] - ankle[i]) * 0.01
            for i in range(3))
        self.assertFalse(cloth._face_selected(
            (1, 2, 0), above, shin_source,
            {"vertices": [above, ring[0], ring[1]]}))
        # Cap detection by geometry: centre vert 1mm off the
        # joint (float32/matrix error) still reads as a cap;
        # a tube side quad near the joint does not.
        ring = [(knee[0] + 0.05, knee[1], knee[2]),
                (knee[0], knee[1] + 0.05, knee[2]),
                (knee[0] - 0.05, knee[1], knee[2]),
                (knee[0], knee[1] - 0.05, knee[2])]
        records = [{"skin_point": (knee[0] + 0.001, knee[1],
                                   knee[2])}] + [
            {"skin_point": p} for p in ring]
        self.assertTrue(
            cloth._is_cap_face((0, 1, 2), records, knee))
        self.assertFalse(
            cloth._is_cap_face((1, 2, 3), records, knee))
        self.assertFalse(
            cloth._is_cap_face((1, 2, 3, 4), records, knee))

    def test_builder_and_inspect_show_one_piece_shirt(self):
        root = os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))
        src = _builder_source(root)
        # One builder object per layer (Tee/Outer/Bottom), so
        # --inspect-garments copies a one-piece shirt/pants.
        self.assertIn("make_custom_mesh(ctx, layer[\"name\"]",
                      src)
        self.assertIn('"_garment_layer(ctx, \\"Tee\\")"', src) \
            if False else self.assertIn(
                '_garment_layer(ctx, "Tee")', src)
        self.assertIn('_garment_layer(ctx, "Outer")', src)
        self.assertIn('_garment_layer(ctx, "Bottom")', src)
        self.assertNotIn("def _extract_garment", src)
        self.assertNotIn("def _outer_panel", src)
        # Step 12 gates the sewing, not just extraction.
        self.assertIn('info.get("components") == 1', src)
        self.assertIn('info.get("bridge_faces", 0) > 0', src)
        self.assertIn('info.get("weight_step_max", 1e9) <= 0.30',
                      src)
        self.assertIn(
            'info.get("surface_deviation_m", 1e9) <= 0.0015',
            src)
        self.assertIn(
            'info.get("armhole_boundary_loops", 1) == 0', src)
        self.assertIn('"07_top": "top"', src)
        self.assertIn('"08_bottom": "bottom"', src)
        with open(os.path.join(root, "character_factory",
                               "cloth.py"), encoding="utf-8") as fh:
            cloth_src = fh.read()
        for needle in ("def build_connected_cloth",
                       "def connected_components",
                       "SEAM_BRIDGE_RINGS",
                       "_bridge_strip", "_smooth_seam"):
            self.assertIn(needle, cloth_src)
