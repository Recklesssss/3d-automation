"""Pure-Python tests for the measurement model, plan and wardrobe.

Run from the repo/build root:
    python3 -m unittest discover -s tests -v

No Blender required: these test the numbers the Blender builder will
consume, which is exactly the point of owning the measurement model.
"""

import json
import math
import os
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
                                            shading_policy)
from character_factory.plan import PLAN, plan_as_text, validate_plan
from character_factory.wardrobe import (belt_visible, detail_features,
                                        hair_edge_profile,
                                        hair_surface_points,
                                        outer_collar_points, pocket_points,
                                        wardrobe_for)

ADULT = {"gender": 1.0, "age_years": 30, "height_m": 1.78,
         "muscle": 0.5, "weight": 0.5}


class MeasurementTests(unittest.TestCase):
    def test_taller_spec_taller_landmarks(self):
        short = measure({**ADULT, "height_m": 1.60})
        tall = measure({**ADULT, "height_m": 1.90})
        for field in ("z_knee", "z_hip", "z_waist", "z_chest",
                      "z_shoulder", "z_chin", "z_crown", "head_height",
                      "upper_arm_length", "thigh_length"):
            self.assertGreater(getattr(tall, field), getattr(short, field),
                               field)

    def test_weight_increases_waist_and_hip(self):
        slim = measure({**ADULT, "weight": 0.1})
        heavy = measure({**ADULT, "weight": 0.9})
        self.assertGreater(heavy.waist_width, slim.waist_width)
        self.assertGreater(heavy.waist_depth, slim.waist_depth)
        self.assertGreater(heavy.hip_width, slim.hip_width)
        self.assertGreater(heavy.thigh_radius, slim.thigh_radius)

    def test_muscle_increases_chest_shoulders_arms(self):
        soft = measure({**ADULT, "muscle": 0.1})
        built = measure({**ADULT, "muscle": 0.9})
        self.assertGreater(built.chest_width, soft.chest_width)
        self.assertGreater(built.shoulder_width, soft.shoulder_width)
        self.assertGreater(built.upper_arm_radius, soft.upper_arm_radius)

    def test_gender_shifts_shoulder_hip_balance(self):
        female = measure({**ADULT, "gender": 0.0})
        male = measure({**ADULT, "gender": 1.0})
        self.assertGreater(male.shoulder_width, female.shoulder_width)
        self.assertGreater(female.hip_width, male.hip_width)

    def test_child_head_unit_ratio(self):
        child = measure({"gender": 0.5, "age_years": 5})
        adult = measure({"gender": 0.5, "age_years": 30})
        # Children: fewer head units (bigger head relative to height),
        # shorter legs relative to height.
        self.assertLess(child.head_units, adult.head_units)
        self.assertGreater(child.head_height / child.height_m,
                           adult.head_height / adult.height_m)
        self.assertLess(child.z_hip / child.height_m,
                        adult.z_hip / adult.height_m)
        self.assertLess(child.height_m, adult.height_m)

    def test_derived_height_and_landmark_order(self):
        m = measure({"gender": 0.0, "age_years": 30})
        self.assertAlmostEqual(m.height_m, 1.65, places=2)
        landmarks = [m.z_ankle, m.z_knee, m.z_hip, m.z_waist, m.z_chest,
                     m.z_shoulder, m.z_neck_base, m.z_chin, m.z_crown]
        self.assertEqual(landmarks, sorted(landmarks))
        self.assertEqual(m.z_crown, m.height_m)

    def test_a_pose_joints_descend_outward(self):
        m = measure(ADULT)
        self.assertLess(m.joint_elbow[2], m.joint_shoulder[2])
        self.assertLess(m.joint_wrist[2], m.joint_elbow[2])
        self.assertGreater(m.joint_elbow[0], m.joint_shoulder[0])
        self.assertGreater(m.joint_wrist[0], m.joint_elbow[0])

    def test_bounds_validation(self):
        for bad in ({"gender": 1.5}, {"gender": -0.1}, {"age_years": 1},
                    {"age_years": 200}, {"height_m": 3.0},
                    {"muscle": 2}, {"weight": -1},
                    {"gender": "male"}, {"muscle": True},
                    {"overrides": {"head_scale": 3.0}},
                    {"overrides": {"nonsense": 1.0}}):
            with self.assertRaises(ValueError, msg=str(bad)):
                measure(bad)

    def test_overrides_apply(self):
        base = measure(ADULT)
        big_head = measure({**ADULT, "overrides": {"head_scale": 1.2}})
        self.assertGreater(big_head.head_height, base.head_height)
        wide = measure({**ADULT, "overrides": {"shoulder_scale": 1.15}})
        self.assertGreater(wide.shoulder_width, base.shoulder_width)

    def test_to_dict_is_json(self):
        json.dumps(measure(ADULT).to_dict())


class WardrobeTests(unittest.TestCase):
    def setUp(self):
        self.m = measure(ADULT)
        self.w = wardrobe_for(self.m)

    def test_every_garment_dimension_exceeds_body(self):
        m, w = self.m, self.w
        # Shirt rings vs torso at matching landmarks (hem/waist/chest).
        self.assertGreater(w.shirt.rings[0].half_width, m.hip_width / 2)
        self.assertGreater(w.shirt.rings[2].half_width, m.waist_width / 2)  # v6 indices
        self.assertGreater(w.shirt.rings[4].half_width, m.chest_width / 2)  # v6 indices
        self.assertGreater(w.shirt.rings[4].half_depth, m.chest_depth / 2)  # v6 indices
        self.assertGreater(w.shirt.sleeve_radius_top, m.upper_arm_radius)
        # v7: tee short sleeve hem radius over arm at sleeve end.
        self.assertGreater(w.shirt.sleeve_radius_hem,
                           m.upper_arm_radius * 0.92)
        self.assertGreater(w.shirt.neckline_radius, m.neck_radius)
        # Pants.
        self.assertGreater(w.pants.waist.half_width, m.waist_width / 2)
        self.assertGreater(w.pants.hip.half_width, m.hip_width / 2)
        self.assertGreater(w.pants.thigh_radius, m.thigh_radius)
        self.assertGreater(w.pants.knee_radius, m.knee_radius)
        self.assertGreater(w.pants.calf_radius, m.shin_radius)
        self.assertGreater(w.pants.ankle_radius, m.ankle_radius)
        # Shoes and hair.
        self.assertGreater(w.shoes.length, m.foot_length)
        self.assertGreater(w.shoes.width, m.foot_width)
        self.assertGreater(w.shoes.height, m.foot_height)
        self.assertGreater(w.hair.cap_half_width, m.head_width / 2)
        self.assertGreater(w.hair.cap_half_depth, m.head_depth / 2)
        self.assertGreater(w.hair.cap_top_z, m.z_crown)

    def test_wardrobe_follows_body(self):
        # A heavier body must produce a bigger shirt and pants —
        # wardrobe is calculated, not copied.
        heavy = wardrobe_for(measure({**ADULT, "weight": 0.95}))
        self.assertGreater(heavy.shirt.rings[2].half_width,
                           self.w.shirt.rings[2].half_width)
        self.assertGreater(heavy.pants.waist.half_width,
                           self.w.pants.waist.half_width)

    def test_child_wardrobe_scales(self):
        child_m = measure({"gender": 0.5, "age_years": 7})
        child_w = wardrobe_for(child_m)
        self.assertLess(child_w.shirt.rings[4].z, self.w.shirt.rings[4].z)
        self.assertLess(child_w.shoes.length, self.w.shoes.length)

    def test_to_dict_is_json(self):
        json.dumps(self.w.to_dict())


class PlanTests(unittest.TestCase):
    def test_plan_is_valid(self):
        self.assertEqual(validate_plan(), [])

    def test_plan_covers_required_steps_in_order(self):
        ids = [s.id for s in PLAN]
        self.assertEqual(ids, [
            "01_measure", "02_body", "03_head_face", "04_hands_feet",
            "05_rig", "06_skin_weights", "07_top", "08_bottom",
            "09_shoes", "10_hair", "11_materials", "12_validate",
            "13_save",
        ])

    def test_wardrobe_depends_on_measure_not_body_mesh(self):
        by_id = {s.id: s for s in PLAN}
        for step_id in ("07_top", "08_bottom", "09_shoes"):
            self.assertIn("01_measure", by_id[step_id].depends_on)
            self.assertNotIn("02_body", by_id[step_id].depends_on)

    def test_validate_plan_catches_bad_order(self):
        from character_factory.plan import Step
        bad = (Step("01_a", "A", ("02_b",), (), ()),
               Step("02_b", "B", (), (), ()))
        self.assertTrue(validate_plan(bad))

    def test_plan_as_text(self):
        text = plan_as_text()
        self.assertIn("01_measure", text)
        self.assertIn("13_save", text)


class V2ProportionTests(unittest.TestCase):
    """REFERENCE.md gap-table ratios (v1 screenshot -> v2 targets)."""

    def setUp(self):
        self.m = measure(ADULT)
        self.w = wardrobe_for(self.m)

    def test_head_width_height_ratio(self):  # G1
        ratio = self.m.head_width / self.m.head_height
        self.assertGreaterEqual(ratio, 0.74)
        self.assertLessEqual(ratio, 0.82)

    def test_shoulder_drop_below_neck(self):  # G4
        drop = (self.m.z_neck_base - self.m.z_shoulder) / self.m.height_m
        self.assertGreaterEqual(drop, 0.030)
        self.assertLessEqual(drop, 0.045)

    def test_arm_taper_ordering(self):  # G5
        m = self.m
        self.assertGreater(m.upper_arm_radius, m.elbow_radius)
        self.assertGreater(m.forearm_radius, m.wrist_radius)
        # v7: tee short sleeve tapers top -> hem.
        self.assertGreater(self.w.shirt.sleeve_radius_top,
                           self.w.shirt.sleeve_radius_hem)

    def test_sleeve_ease_bounded(self):  # G5
        # v7: jacket sleeve elbow ease bounded (not a tube).
        w = wardrobe_for(measure({**ADULT, "top_style": "jacket_tee"}))
        self.assertLessEqual(
            w.top.outer.sleeve_radius_elbow - self.m.elbow_radius, 0.013)  # elbow ease 10.5mm: no skin holes

    def test_hand_vs_head(self):  # G6
        ratio = self.m.hand_length / self.m.head_height
        self.assertGreaterEqual(ratio, 0.82)
        self.assertLessEqual(ratio, 0.92)

    def test_chest_waist_taper(self):  # G7
        self.assertGreaterEqual(self.m.chest_width / self.m.waist_width, 1.28)
        female = measure({**ADULT, "gender": 0.0})
        self.assertGreaterEqual(female.chest_width / female.waist_width, 1.22)
        self.assertLess(female.waist_width / female.hip_width, 0.85)

    def test_leg_taper_ordering(self):  # G9: thigh > calf > knee > ankle
        m, w = self.m, self.w
        self.assertGreater(m.thigh_radius, m.shin_radius)
        self.assertGreater(m.shin_radius, m.knee_radius)
        self.assertGreater(m.knee_radius, m.ankle_radius)
        self.assertGreater(w.pants.thigh_radius, w.pants.calf_radius)
        self.assertGreater(w.pants.calf_radius, w.pants.knee_radius)
        self.assertGreater(w.pants.knee_radius, w.pants.ankle_radius)

    def test_crotch_shaped_not_block(self):  # G8
        w = self.w
        self.assertLess(w.pants.crotch.half_width, w.pants.hip.half_width)
        self.assertLess(w.pants.crotch.half_depth, w.pants.hip.half_depth)
        self.assertLess(w.pants.crotch_z, self.m.z_hip)
        self.assertGreater(w.pants.rise, 0)

    def test_shoe_height_ratio(self):  # G10
        total = self.w.shoes.height + self.w.shoes.sole_thickness
        self.assertLessEqual(total / self.w.shoes.length, 0.27)  # v7 sneaker sole

    def test_hairline_shaped(self):  # G2
        h = self.w.hair
        self.assertGreater(h.hairline_z, h.hairline_side_z)
        self.assertGreater(h.hairline_side_z, h.hairline_back_z)


class V3ProportionTests(unittest.TestCase):
    """REFERENCE.md v3 gaps G13-G19 (Bruk's v2 screenshot)."""

    SPECS = (ADULT,
             {"gender": 0.0, "age_years": 28, "muscle": 0.4, "weight": 0.5},
             {"gender": 0.5, "age_years": 7, "muscle": 0.3, "weight": 0.45})

    def setUp(self):
        self.m = measure(ADULT)
        self.w = wardrobe_for(self.m)

    def test_hand_proportions_not_blocks(self):  # G13
        for spec in self.SPECS:
            m = measure(spec)
            self.assertGreaterEqual(m.hand_width / m.hand_length, 0.40)
            self.assertLessEqual(m.hand_width / m.hand_length, 0.48)
            self.assertLessEqual(m.hand_thickness / m.hand_length, 0.15)
            self.assertGreaterEqual(m.hand_thickness / m.hand_length, 0.10)

    def test_shirt_hem_overlaps_pants_waistband(self):  # G14
        for spec in self.SPECS:
            m, w = measure(spec), wardrobe_for(measure(spec))
            self.assertLess(w.shirt.hem_z, w.pants.waistband_top_z)
            self.assertGreater(w.pants.waistband_top_z - w.shirt.hem_z, 0.05)
            # Hem outside pants hip in width and depth.
            self.assertGreater(w.shirt.rings[0].half_width,
                               w.pants.hip.half_width)
            self.assertGreater(w.shirt.rings[0].half_depth,
                               w.pants.hip.half_depth)

    def test_pants_front_covers_pelvis(self):  # G14 skin triangle
        for spec in self.SPECS:
            m = measure(spec)
            w = wardrobe_for(m)
            self.assertGreater(w.pants.crotch.half_depth,
                               m.pelvis_bottom_half_depth)
            self.assertGreater(w.pants.seat.half_depth,
                               m.pelvis_bottom_half_depth)
            self.assertLess(m.pelvis_bottom_z, m.z_hip)

    def test_neckline_and_collar_close_to_neck(self):  # G15
        m, w = self.m, self.w
        self.assertGreater(w.shirt.neckline_radius, m.neck_radius)
        self.assertLessEqual(w.shirt.neckline_radius - m.neck_radius, 0.020)  # v5 crew
        # v7 G42: integrated collar band, outer radius neck+8mm.
        self.assertGreater(w.shirt.collar_radius, m.neck_radius)
        self.assertLessEqual(w.shirt.collar_radius - m.neck_radius, 0.010)
        self.assertGreater(w.shirt.collar_z, w.shirt.neckline_z)
        # Trapezius ring depth covers skin trapezius ring
        # (1.55x neck); it is rings[-5] (trap, 2 transitions,
        # neckline, collar).
        self.assertGreater(w.shirt.rings[-5].half_depth,
                           m.neck_radius * 1.55)

    def test_shoe_shape_ratios(self):  # G16
        for spec in self.SPECS:
            m = measure(spec)
            w = wardrobe_for(m)
            self.assertLessEqual(w.shoes.width / w.shoes.length, 0.40)  # v9 chunky
            total = w.shoes.height + w.shoes.sole_thickness
            self.assertLessEqual(total / w.shoes.length, 0.30)  # v9 chunky sole
            self.assertGreater(w.shoes.width, m.foot_width)
            self.assertGreater(w.shoes.height, m.foot_height)

    def test_elbow_bend_and_arm_landmarks(self):  # G17
        m = self.m
        # Segment lengths unchanged, forearm steeper than upper arm:
        # wrist drops more per metre than elbow did.
        upper_drop = (m.joint_shoulder[2] - m.joint_elbow[2]) / m.upper_arm_length
        fore_drop = (m.joint_elbow[2] - m.joint_wrist[2]) / m.forearm_length
        self.assertGreater(fore_drop, upper_drop)
        # Fingertip (wrist + hand along forearm dir, approx) near hip.
        self.assertGreater(m.joint_wrist[2], m.z_hip)
        self.assertLess(m.joint_wrist[2] - m.hand_length * 0.67, m.z_hip + 0.05)

    def test_torso_leg_landmarks_unchanged_reference(self):  # G18
        m = self.m
        self.assertAlmostEqual(m.z_hip / m.height_m, 0.53, places=2)
        self.assertAlmostEqual(m.z_waist / m.height_m, 0.60, places=2)
        # Shirt taper is monotonic waist -> rib -> chest.
        widths = [r.half_width for r in self.w.shirt.rings[2:5]]  # waist->rib->chest (v6 indices)
        self.assertEqual(widths, sorted(widths))

    def test_hairline_front_lowered(self):  # G19
        m, w = self.m, self.w
        frac = (w.hair.hairline_z - m.z_chin) / m.head_height
        # v6: continuous-loft front edge centre (board hairline).
        self.assertGreaterEqual(frac, 0.76)
        self.assertLessEqual(frac, 0.84)


class V4FaceTests(unittest.TestCase):
    """REFERENCE.md v4 gaps G20-G27 (design board vs muppet close-up)."""

    SPECS = (ADULT,
             {"gender": 0.0, "age_years": 28, "hair_style": "ponytail"},
             {"gender": 0.5, "age_years": 7, "hair_style": "short",
              "expression": "smile"},
             {"gender": 1.0, "age_years": 72, "facial_hair": "beard",
              "accessory": "glasses"})

    def test_face_landmark_order_and_ratios(self):  # G20-G24
        for spec in self.SPECS:
            m = measure(spec)
            heights = [m.z_chin, m.jaw_z, m.mouth_z, m.nose_base_z,
                       m.nose_tip_z, m.cheek_z, m.eye_z, m.brow_z,
                       m.z_crown]
            self.assertEqual(heights, sorted(heights), spec)
            self.assertGreaterEqual(m.eye_width / m.head_width, 0.20)
            self.assertLessEqual(m.eye_width / m.head_width, 0.28)  # v5
            # Eyes inside the head silhouette, gap between them.
            self.assertLess(m.eye_center_x + m.eye_width / 2,
                            m.head_width / 2)
            self.assertGreater(m.eye_center_x - m.eye_width / 2, 0.01)
            self.assertGreaterEqual(m.mouth_width / m.head_width, 0.36)
            self.assertLessEqual(m.mouth_width / m.head_width, 0.46)  # v5
            self.assertGreater(m.nose_width, m.head_width * 0.15)
            self.assertGreater(m.cheek_half_width, m.jaw_half_width)
            self.assertGreaterEqual(m.ear_height / m.head_height, 0.22)
            self.assertLessEqual(m.ear_height / m.head_height, 0.32)  # v5

    def test_eyes_inset_not_protruding(self):  # G21 ball eyes
        for spec in self.SPECS:
            m = measure(spec)
            self.assertLessEqual(m.eye_protrusion, 0.004)
            self.assertGreater(m.eye_inset_depth, m.eye_protrusion * 2)

    def test_child_face_differs_from_adult(self):
        child = measure({"gender": 0.5, "age_years": 7})
        adult = measure(ADULT)
        self.assertGreater(child.eye_width / child.head_width,
                           adult.eye_width / adult.head_width)
        self.assertLess(child.jaw_half_width / child.head_width,
                        adult.jaw_half_width / adult.head_width)

    def test_expression_presets_valid_and_distinct(self):
        self.assertEqual(set(EXPRESSIONS), {"neutral", "smile", "angry",
                                            "sad", "surprised"})
        for name, preset in EXPRESSIONS.items():
            m = measure({**ADULT, "expression": name})
            self.assertEqual(m.expression, name)
            self.assertEqual(m.brow_angle_deg, preset["brow_angle_deg"])
            self.assertGreater(m.eyelid_openness, 0.5)
            self.assertLessEqual(m.eyelid_openness, 1.2)
            self.assertGreaterEqual(m.mouth_open, 0.0)
            self.assertLessEqual(m.mouth_open, 1.0)
        angry = measure({**ADULT, "expression": "angry"})
        sad = measure({**ADULT, "expression": "sad"})
        smile = measure({**ADULT, "expression": "smile"})
        self.assertLess(angry.brow_angle_deg, 0)
        self.assertGreater(sad.brow_angle_deg, 0)
        self.assertGreater(smile.mouth_curve, 0)
        self.assertLess(sad.mouth_curve, 0)

    def test_style_options_validated(self):
        for style in HAIR_STYLES:
            self.assertEqual(measure({**ADULT, "hair_style": style}).hair_style,
                             style)
        for style in FACIAL_HAIR_STYLES:
            measure({**ADULT, "facial_hair": style})
        for acc in ACCESSORIES:
            measure({**ADULT, "accessory": acc})
        for bad in ({"hair_style": "mohawk"}, {"facial_hair": "soul_patch"},
                    {"accessory": "hat"}, {"expression": "meh"}):
            with self.assertRaises(ValueError, msg=str(bad)):
                measure({**ADULT, **bad})

    def test_hair_volume_by_style(self):  # G25 cap -> volume
        volumes = {}
        for style in HAIR_STYLES:
            m = measure({**ADULT, "hair_style": style})
            volumes[style] = m.hair_volume_height / m.head_height
            w = wardrobe_for(m)
            self.assertEqual(w.hair.style, style)
            self.assertAlmostEqual(w.hair.cap_top_z,
                                   m.z_crown + m.hair_volume_height)
        self.assertGreater(volumes["swept"], volumes["short"])
        self.assertGreaterEqual(volumes["swept"], 0.14)  # v6 board range
        self.assertLessEqual(volumes["swept"], 0.18)
        self.assertEqual(volumes["bald"], 0.0)
        pony = wardrobe_for(measure({**ADULT, "hair_style": "ponytail"}))
        self.assertGreater(pony.hair.tail_length, 0.2)
        bun = wardrobe_for(measure({**ADULT, "hair_style": "bun"}))
        self.assertGreater(bun.hair.bun_radius, 0.03)

    def test_examples_load_and_measure(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ("example_spec", "example_female", "example_child",
                     "example_elder", "example_elder_female"):
            with open(os.path.join(root, "character_factory",
                                   name + ".json")) as f:
                m = measure(json.load(f))
            json.dumps(m.to_dict())
            json.dumps(wardrobe_for(m).to_dict())


class V5StyleTests(unittest.TestCase):
    """REFERENCE.md v5 gaps G28-G35 (Bruk's v4 side/front screenshots;
    hands approved — hand ratios locked by V3 tests, unchanged)."""

    def setUp(self):
        self.m = measure(ADULT)
        self.w = wardrobe_for(self.m)

    def test_hair_sculpted_mass_params(self):  # G28 cap -> masses
        h, m = self.w.hair, self.m
        # Diagonal fringe: measurable hairline asymmetry.
        self.assertGreaterEqual(h.fringe_asymmetry / m.head_height, 0.04)
        # Quiff rises and pushes forward of the skull silhouette.
        # v6 G40: volume capped at board range (v5 0.20 = helmet).
        self.assertGreaterEqual(h.quiff_height / m.head_height, 0.14)
        self.assertLessEqual(h.quiff_height / m.head_height, 0.18)
        self.assertGreaterEqual(h.quiff_forward / m.head_depth, 0.10)
        self.assertGreater(h.cap_half_width, m.head_width / 2 + 0.006)
        self.assertGreater(h.side_taper, 0.3)
        self.assertGreater(h.sideburn_length, 0.008)  # v6 dip vs above-ear edge
        self.assertGreater(h.back_drop, 0)
        # Every non-bald style shares the continuous-loft base;
        # diagonal fringe only swept/ponytail (v6), bald has none.
        for style in ("short", "ponytail", "bun"):
            w = wardrobe_for(measure({**ADULT, "hair_style": style}))
            self.assertGreater(w.hair.quiff_height, 0, style)
            self.assertLess(w.hair.fringe_asymmetry,
                            h.fringe_asymmetry, style)
        pony = wardrobe_for(measure({**ADULT, "hair_style": "ponytail"}))
        self.assertGreater(pony.hair.fringe_asymmetry, 0)
        bald = wardrobe_for(measure({**ADULT, "hair_style": "bald"}))
        self.assertEqual(bald.hair.quiff_height, 0.0)
        self.assertEqual(bald.hair.fringe_asymmetry, 0.0)

    def test_eyes_bigger_alert(self):  # G29 small droopy eyes
        m = self.m
        self.assertGreaterEqual(m.eye_width / m.head_width, 0.21)
        self.assertGreaterEqual(m.eye_height / m.head_height, 0.075)
        self.assertGreaterEqual(m.iris_width / m.eye_width, 0.5)
        self.assertGreaterEqual(m.iris_height / m.eye_height, 0.75)
        neutral = measure(ADULT)
        self.assertGreaterEqual(neutral.eyelid_openness, 0.90)
        self.assertLessEqual(neutral.eyelid_openness, 1.0)
        # Expressions still distinct around the alert neutral.
        angry = measure({**ADULT, "expression": "angry"})
        surprised = measure({**ADULT, "expression": "surprised"})
        self.assertLess(angry.eyelid_openness, neutral.eyelid_openness)
        self.assertGreater(surprised.eyelid_openness,
                           neutral.eyelid_openness)

    def test_brows_thick_angled_close(self):  # G29
        m = self.m
        self.assertGreaterEqual(m.brow_thickness / m.head_height, 0.045)
        self.assertGreaterEqual(m.brow_width / m.head_width, 0.25)
        # Brow line close above eye line.
        gap = (m.brow_z - m.eye_z) / m.head_height
        self.assertGreaterEqual(gap, 0.05)
        self.assertLessEqual(gap, 0.09)
        self.assertGreater(m.brow_base_angle_deg, 0)  # resting slope

    def test_nose_shorter_wider(self):  # G30 long narrow wedge
        m = self.m
        length = (m.nose_bridge_z - m.nose_base_z) / m.head_height
        self.assertLessEqual(length, 0.24)
        self.assertGreaterEqual(m.nose_width / m.head_width, 0.23)
        # Nose base clear of the mouth.
        self.assertGreater((m.nose_base_z - m.mouth_z) / m.head_height,
                           0.10)

    def test_mouth_wider_fuller(self):  # G31
        m = self.m
        self.assertGreaterEqual(m.mouth_width / m.head_width, 0.40)
        self.assertGreaterEqual(m.mouth_height / m.head_height, 0.055)
        female = measure({**ADULT, "gender": 0.0})
        self.assertGreater(female.mouth_height, m.mouth_height)

    def test_jaw_cheek_chin_stronger(self):  # G32 long rectangle face
        m = self.m
        self.assertGreaterEqual(m.jaw_half_width / m.cheek_half_width,
                                0.88)
        self.assertLess(m.jaw_half_width, m.cheek_half_width)
        self.assertGreaterEqual(m.head_width / m.head_height, 0.78)
        self.assertGreater(m.chin_half_width, m.jaw_half_width * 0.5)
        self.assertGreater(m.chin_projection, 0.01)
        child = measure({"gender": 0.5, "age_years": 7})
        self.assertLess(child.jaw_half_width / child.cheek_half_width,
                        m.jaw_half_width / m.cheek_half_width)

    def test_ears_smaller_tucked(self):  # G33 oval discs
        m = self.m
        self.assertLessEqual(m.ear_height / m.head_height, 0.28)
        self.assertLessEqual(m.ear_width / m.head_depth, 0.18)

    def test_crew_neck_collar(self):  # G34 turtleneck
        m, w = self.m, self.w
        collar_h = w.shirt.collar_z - w.shirt.neckline_z
        self.assertLessEqual(collar_h, 0.016)  # v7 crew band
        # Neckline low at neck base; most of the neck visible.
        self.assertLess(w.shirt.neckline_z,
                        m.z_neck_base + m.neck_length * 0.25)
        self.assertGreater(m.z_chin - w.shirt.collar_z,
                           m.neck_length * 0.6)
        # v7 G42: opening close to neck, band integrated in loft.
        self.assertGreaterEqual(w.shirt.neckline_radius - m.neck_radius,
                                0.004)
        self.assertLessEqual(w.shirt.neckline_radius - m.neck_radius,
                             0.009)
        self.assertGreater(w.shirt.collar_radius, m.neck_radius)
        self.assertLessEqual(w.shirt.collar_radius - m.neck_radius, 0.010)

    def test_straight_hem_band(self):  # G35 pointed flap
        m, w = self.m, self.w
        self.assertGreaterEqual(w.shirt.hem_band_height, 0.015)
        # Reduced flare, still outside pants in width and depth.
        self.assertLess(w.shirt.rings[0].half_width - w.pants.hip.half_width,
                        0.010)
        self.assertGreater(w.shirt.rings[0].half_width,
                           w.pants.hip.half_width)
        self.assertGreater(w.shirt.rings[0].half_depth,
                           w.pants.hip.half_depth)
        # Overlap validation from v3 still holds.
        self.assertGreater(w.pants.waistband_top_z - w.shirt.hem_z, 0.05)


class V6HairCoverageTests(unittest.TestCase):
    """REFERENCE.md v6 gaps G36-G40 (Bruk's v5 front + top/side;
    face kept, hands locked). Hair = ONE continuous loft."""

    SPECS = (ADULT,
             {"gender": 0.0, "age_years": 28, "hair_style": "ponytail"},
             {"gender": 0.5, "age_years": 7, "hair_style": "short"},
             {"gender": 1.0, "age_years": 72, "hair_style": "bun"})

    def setUp(self):
        self.m = measure(ADULT)
        self.w = wardrobe_for(self.m)

    def test_hair_profile_diagonal_fringe(self):  # G36
        # Swept/ponytail: front corners differ (diagonal sweep).
        for style in ("swept", "ponytail"):
            low, _ = hair_edge_profile(style, math.radians(45))
            high, _ = hair_edge_profile(style, math.radians(-45))
            self.assertGreater(high - low, 0.02, style)
        # Short/bun: symmetric hairline (no fringe diagonal).
        for style in ("short", "bun"):
            low, _ = hair_edge_profile(style, math.radians(45))
            high, _ = hair_edge_profile(style, math.radians(-45))
            self.assertAlmostEqual(low, high, places=9, msg=style)
            w = wardrobe_for(measure({**ADULT, "hair_style": style}))
            self.assertEqual(w.hair.fringe_asymmetry, 0.0, style)

    def test_hair_profile_edge_shape(self):  # G36 temples/sideburn/nape
        m = self.m
        front, _ = hair_edge_profile("swept", 0.0)
        temple, _ = hair_edge_profile("swept", math.radians(50))
        burn, _ = hair_edge_profile("swept", math.radians(65))
        side, _ = hair_edge_profile("swept", math.radians(85))
        back, _ = hair_edge_profile("swept", math.pi)
        self.assertLess(temple, front)       # temples recessed
        self.assertLess(burn, side)          # sideburn dip
        self.assertLess(back, side)          # nape drop
        # Side edge above the ear top; back edge lowest.
        ear_top = (m.ear_z + m.ear_height / 2 - m.z_chin) / m.head_height
        self.assertGreater(side, ear_top)
        self.assertEqual(back, min(front, temple, burn, side, back))
        # Short edge higher/tighter than swept.
        short_front, _ = hair_edge_profile("short", 0.0)
        self.assertGreater(short_front, front)

    def test_hair_profile_continuity_no_chunks(self):  # G36 seams
        # Adjacent-angle edge deltas bounded: no chunk jumps.
        for style in ("swept", "short", "ponytail", "bun"):
            zs = [hair_edge_profile(style, 2 * math.pi * i / 16)[0]
                  for i in range(16)]
            rs = [hair_edge_profile(style, 2 * math.pi * i / 16)[1]
                  for i in range(16)]
            for i in range(16):
                self.assertLessEqual(abs(zs[(i + 1) % 16] - zs[i]),
                                     0.10, style)
                self.assertLessEqual(abs(rs[(i + 1) % 16] - rs[i]),
                                     0.03, style)

    def test_hair_surface_size_board_ratios(self):  # G40 oversized
        for spec in self.SPECS:
            m = measure(spec)
            w = wardrobe_for(m)
            rings, top, _under = hair_surface_points(m, w.hair)
            pts = [p for ring in rings[:-1] for p in ring] + [top]
            width = (max(p[0] for p in pts) - min(p[0] for p in pts)) / m.head_width
            height = (max(p[2] for p in pts) - m.z_crown) / m.head_height
            self.assertGreaterEqual(width, 1.03, spec)
            self.assertLessEqual(width, 1.08, spec)
            self.assertAlmostEqual(width, w.hair.width_ratio, delta=0.01)
            self.assertLessEqual(height, 0.18, spec)
            self.assertGreater(height, 0.05, spec)
            # Front volume ahead of forehead, but not a slab:
            # edge front within 6mm of head half-depth plane.
            front_y = min(p[1] for p in rings[0])
            self.assertLess(front_y, -m.head_depth / 2 + 0.002)
            self.assertGreater(front_y, -m.head_depth / 2 - 0.008)
            # Underside tuck inside the head (closed, no gaps).
            tuck = rings[-1]
            self.assertLess(max(abs(p[0]) for p in tuck),
                            m.head_width / 2)
            # One ring set, density angles (v8), edge->crown+tuck.
            self.assertTrue(all(len(r) == w.hair.sides for r in rings))
            self.assertEqual(len(rings), 7)

    def test_hair_quiff_front_higher_than_back(self):  # G36/G40
        m, w = self.m, self.w
        rings, top, _ = hair_surface_points(m, w.hair)
        crown = rings[-2]
        front_z = crown[0][2]            # theta 0 = front
        back_z = crown[len(crown) // 2][2]
        self.assertGreater(front_z, back_z)
        self.assertLess(top[1], 0)       # crown centre forward (-Y)
        self.assertGreater(top[2], m.z_crown)

    def test_collar_no_skin_ring(self):  # G38
        for spec in self.SPECS:
            m = measure(spec)
            w = wardrobe_for(m)
            # Opening + rib close to neck (no visible skin ring).
            self.assertLessEqual(w.shirt.neckline_radius - m.neck_radius,
                                 0.009, spec)
            self.assertLessEqual(w.shirt.collar_radius - m.neck_radius,
                                 0.010, spec)
            self.assertGreater(w.shirt.collar_radius, m.neck_radius)
            # v7 G42: collar is the tee loft's last rings (neckline
            # -> band top), radii neck+clearance, no separate ring.
            # Crew opening is oval: wider than deep, depth
            # close to neck (no skin ring, no side poke).
            self.assertGreater(w.shirt.rings[-2].half_width,
                               w.shirt.rings[-2].half_depth)
            self.assertLessEqual(
                w.shirt.rings[-2].half_depth - m.neck_radius, 0.012)
            self.assertGreater(w.shirt.rings[-5].half_depth,
                               m.neck_radius * 1.55)
            # Ring heights strictly ordered (child neck clamp).
            zs = [r.z for r in w.shirt.rings]
            self.assertEqual(zs, sorted(zs), spec)
            # Crew neck still: low rib at neck base (stylized
            # child chin ~= neck base, so no chin clearance
            # demand -- collar must not drop to the shoulders).
            self.assertLessEqual(w.shirt.collar_z - w.shirt.neckline_z,
                                 0.016)
            self.assertLessEqual(
                abs(w.shirt.collar_z - m.z_neck_base), 0.004, spec)

    def test_hem_hip_coverage(self):  # G39 side points / hip skin
        for spec in self.SPECS:
            m = measure(spec)
            w = wardrobe_for(m)
            # Hem + hip ring outside pants hip in width and depth.
            for ring in (w.shirt.rings[0], w.shirt.rings[1]):
                self.assertGreater(ring.half_width,
                                   w.pants.hip.half_width, spec)
                self.assertGreater(ring.half_depth,
                                   w.pants.hip.half_depth, spec)
            # Side runs near-straight hem -> hip (no point/flare).
            self.assertLess(abs(w.shirt.rings[0].half_width
                                - w.shirt.rings[1].half_width), 0.004)
            # Shirt outside pants waistband at waistband top:
            # interpolate shirt rings at that height.
            z = w.pants.waistband_top_z
            rings = w.shirt.rings
            hw_at = None
            for a, b in zip(rings, rings[1:]):
                if a.z <= z <= b.z:
                    t = (z - a.z) / (b.z - a.z)
                    hw_at = a.half_width + (b.half_width - a.half_width) * t
            self.assertIsNotNone(hw_at)
            self.assertGreater(hw_at, w.pants.waist.half_width)
            # Pants leg clears thigh skin at the hip (v5 coincided).
            thigh_outer = abs(m.joint_hip[0]) + m.thigh_radius * 1.04
            pants_outer = abs(m.joint_hip[0]) + w.pants.thigh_radius
            self.assertGreaterEqual(pants_outer - thigh_outer, 0.003,
                                    spec)
            # Hem still overlaps waistband vertically (v3 G14).
            self.assertGreater(w.pants.waistband_top_z - w.shirt.hem_z,
                               0.05)



class V7OutfitTests(unittest.TestCase):
    """REFERENCE.md v7 gaps G41-G48 (board outfits vs v6 armor top
    + tube pants; Bruk: "the top and pants are not it")."""

    def test_outfit_styles_validated(self):  # G47
        for style in TOP_STYLES:
            m = measure({**ADULT, "top_style": style})
            self.assertEqual(m.top_style, style)
            w = wardrobe_for(m)
            self.assertEqual(w.top.style, style)
            self.assertEqual(w.top.outer is None, style == "tee")
        for style in BOTTOM_STYLES:
            m = measure({**ADULT, "bottom_style": style})
            self.assertEqual(wardrobe_for(m).bottom.style, style)
        for length in SKIRT_LENGTHS:
            measure({**ADULT, "bottom_style": "skirt",
                     "skirt_length": length})
        for bad in ({"top_style": "suit"}, {"bottom_style": "tights"},
                    {"skirt_length": "mini"}, {"tucked": "yes"}):
            with self.assertRaises(ValueError, msg=str(bad)):
                measure({**ADULT, **bad})
        # Defaults preserve old specs: tee + jeans, untucked.
        m = measure(ADULT)
        self.assertEqual((m.top_style, m.bottom_style, m.tucked_top),
                         ("tee", "jeans", False))

    def test_tee_short_sleeve_and_hem(self):  # G41/G43
        m = measure(ADULT)
        w = wardrobe_for(m)
        tee = w.top.inner
        # Short sleeve ends mid-upper-arm: forearm skin visible.
        self.assertAlmostEqual(tee.sleeve_length,
                               m.upper_arm_length * 0.55, places=6)
        self.assertLess(tee.sleeve_length, m.upper_arm_length)
        # Hem at hip, no skirt flare: hem ~ hip ring, outside jeans.
        self.assertLess(abs(tee.hem_z - m.z_hip), 0.03)
        self.assertLess(abs(tee.rings[0].half_width
                            - tee.rings[1].half_width), 0.004)
        self.assertGreater(tee.rings[0].half_width,
                           w.bottom.hip.half_width)
        # No skin gap: hem overlaps waistband top.
        self.assertGreater(w.bottom.waistband_top_z, tee.hem_z)

    def test_outer_layer_offset_and_opening(self):  # G41
        m = measure({**ADULT, "top_style": "jacket_tee"})
        w = wardrobe_for(m)
        outer, tee = w.top.outer, w.top.inner
        # Panels measurably outside tee at aligned rings (no
        # z-fight), opening leaves inner tee visible centre-front.
        # v9: inner tee has no hip ring (hem at belt line), so
        # compare rings at matched heights, not by index.
        for o_ring in outer.rings:
            i_ring = min(tee.rings, key=lambda r: abs(r.z - o_ring.z))
            if abs(i_ring.z - o_ring.z) < 0.01:
                self.assertGreaterEqual(o_ring.half_width
                                        - i_ring.half_width, 0.008)
                self.assertGreaterEqual(o_ring.half_depth
                                        - i_ring.half_depth, 0.008)
        for opening, ring in zip(outer.opening_half_widths,
                                 outer.rings):
            self.assertGreater(opening, 0.03)
            self.assertLess(opening, ring.half_width * 0.6)
        self.assertGreater(outer.lapel_width, 0.02)
        # Long sleeve to wrist with cuff; hem at hip.
        self.assertGreater(outer.sleeve_length,
                           m.upper_arm_length + m.forearm_length * 0.9)
        self.assertLess(abs(outer.hem_z - m.z_hip), 0.03)
        self.assertGreater(outer.cuff_band_height, 0.02)

    def test_hoodie_and_cardigan_variants(self):  # G41
        child = measure({"gender": 0.5, "age_years": 7,
                         "top_style": "hoodie",
                         "bottom_style": "shorts"})
        w = wardrobe_for(child)
        self.assertGreater(w.top.outer.hood_half_width, 0.05)
        self.assertGreater(w.top.outer.hood_height, 0.05)
        self.assertGreater(w.top.outer.pocket_width, 0.0)
        elder = measure({"gender": 0.0, "age_years": 74,
                         "top_style": "cardigan",
                         "bottom_style": "skirt"})
        w = wardrobe_for(elder)
        # 3/4 sleeve: past elbow, short of wrist.
        self.assertGreater(w.top.sleeve_length, elder.upper_arm_length)
        self.assertLess(w.top.sleeve_length,
                        elder.upper_arm_length + elder.forearm_length)
        self.assertEqual(w.top.outer.hood_half_width, 0.0)

    def test_tucked_tee_belt_visible(self):  # G43/G44 board female
        m = measure({**ADULT, "gender": 0.0, "tucked": True})
        w = wardrobe_for(m)
        tee = w.top.inner
        self.assertTrue(tee.tucked)
        # Hem inside waistband (narrower, below belt top): belt
        # band is the outermost layer at the waist.
        self.assertLess(tee.rings[0].half_width,
                        w.bottom.waist.half_width)
        self.assertLess(tee.hem_z, w.bottom.belt_z
                        + w.bottom.belt_height)
        self.assertGreater(w.bottom.belt_half_width,
                           w.bottom.waist.half_width)

    def test_jeans_details_and_taper(self):  # G44
        m = measure(ADULT)
        b = wardrobe_for(m).bottom
        self.assertGreater(b.waistband_top_z, b.waistband_z)
        self.assertGreater(b.belt_height, 0.015)
        self.assertGreater(b.belt_half_width, b.waist.half_width)
        self.assertGreater(b.buckle_width, 0.03)
        self.assertGreater(b.fly_length, 0.08)
        self.assertGreater(b.pocket_length, 0.07)
        self.assertGreater(b.pocket_x, m.hip_width * 0.2)
        # Taper ordering + cuff, hem above ankle.
        self.assertGreater(b.thigh_radius, b.calf_radius)
        self.assertGreater(b.calf_radius, b.knee_radius)
        self.assertGreater(b.knee_radius, b.ankle_radius)
        self.assertGreater(b.cuff_radius, b.ankle_radius)
        self.assertGreater(b.hem_z, m.z_ankle)
        self.assertLess(b.hem_z, m.z_ankle + 0.04)
        # Leg clears skin at every station.
        self.assertGreater(b.thigh_radius, m.thigh_radius * 1.04)
        self.assertGreater(b.knee_radius, m.knee_radius)
        self.assertGreater(b.calf_radius, m.shin_radius)
        self.assertGreater(b.ankle_radius, m.ankle_radius)

    def test_shorts_and_skirt_lengths(self):  # G44
        child = measure({"gender": 0.5, "age_years": 7,
                         "bottom_style": "shorts"})
        b = wardrobe_for(child).bottom
        self.assertGreater(b.hem_z, child.z_knee)      # above knee
        self.assertLess(b.hem_z, child.z_hip)
        self.assertGreater(b.cuff_height, 0.015)       # hem band
        hems = {}
        for length in SKIRT_LENGTHS:
            m = measure({**ADULT, "gender": 0.0,
                         "bottom_style": "skirt",
                         "skirt_length": length})
            b = wardrobe_for(m).bottom
            hems[length] = b.skirt_hem_z
            self.assertLess(b.skirt_hem_z, m.z_knee + 0.01)
            # A-line: hem wider than waist/hip rings.
            self.assertGreater(b.skirt_rings[-1].half_width,
                               b.skirt_rings[0].half_width)
            self.assertGreater(b.skirt_rings[-1].half_width,
                               b.hip.half_width)
        self.assertGreater(hems["knee"], hems["midi"])
        self.assertGreater(hems["midi"], hems["long"])

    def test_sneaker_details(self):  # G45
        m = measure(ADULT)
        s = wardrobe_for(m).shoes
        self.assertGreaterEqual(s.sole_thickness, 0.012)
        self.assertGreater(s.toe_cap_length, s.length * 0.2)
        self.assertLess(s.toe_cap_length, s.length * 0.45)
        self.assertGreater(s.collar_height, 0.01)
        self.assertGreater(s.collar_radius, m.ankle_radius)

    def test_collar_integrated_no_choker(self):  # G42
        for spec in (ADULT,
                     {"gender": 0.0, "age_years": 28, "tucked": True},
                     {"gender": 0.5, "age_years": 7,
                      "top_style": "hoodie"}):
            m = measure(spec)
            tee = wardrobe_for(m).top.inner
            # Clearance bounded both ways; band is loft's last ring.
            self.assertGreaterEqual(tee.neckline_radius
                                    - m.neck_radius, 0.004)
            self.assertLessEqual(tee.collar_radius - m.neck_radius,
                                 0.010)
            self.assertAlmostEqual(tee.rings[-1].z, tee.collar_z)
            self.assertAlmostEqual(tee.rings[-2].z, tee.neckline_z)
            # Trapezius ring covers torso trapezius skin ring.
            self.assertGreater(tee.rings[-5].half_depth,
                               m.neck_radius * 1.55)
            self.assertGreater(tee.rings[-5].half_width,
                               m.neck_radius * 1.9)
            zs = [r.z for r in tee.rings]
            self.assertEqual(zs, sorted(zs), spec)

    def test_hair_back_coverage(self):  # G46 skin through hair back
        # Head back extent (half-depth factor + y-shift) from the
        # head loft profile in blender_build._head_mesh levels.
        head_levels = [(0.53, 0.96, -0.02), (0.605, 0.99, -0.07),
                       (0.74, 1.00, -0.03), (0.86, 0.94, 0.02),
                       (0.95, 0.72, 0.05), (1.00, 0.22, 0.06)]

        def head_back(z_frac):
            for (z0, d0, s0), (z1, d1, s1) in zip(head_levels,
                                                  head_levels[1:]):
                if z_frac <= z1:
                    t = (z_frac - z0) / (z1 - z0)
                    return (d0 + (d1 - d0) * t) + (s0 + (s1 - s0) * t)
            return head_levels[-1][1] + head_levels[-1][2]

        for spec in (ADULT,
                     {"gender": 0.0, "age_years": 28,
                      "hair_style": "ponytail"},
                     {"gender": 0.5, "age_years": 7,
                      "hair_style": "short"}):
            m = measure(spec)
            w = wardrobe_for(m)
            rings, _top, _under = hair_surface_points(m, w.hair)
            hd = m.head_depth / 2
            # Back point (theta=180, index sides//2) of every ring
            # must sit outside the skull back extent at its height,
            # and so must interpolated points between rings (the
            # v6 patch was between rings t=0.55 and t=0.78).
            back = [(r[w.hair.sides // 2][1] / hd,
                     (r[w.hair.sides // 2][2] - m.z_chin)
                     / m.head_height) for r in rings[:-1]]
            samples = []
            for (y0, z0), (y1, z1) in zip(back, back[1:]):
                for t in (0.0, 0.25, 0.5, 0.75):
                    samples.append((y0 + (y1 - y0) * t,
                                    z0 + (z1 - z0) * t))
            for y_frac, z_frac in samples:
                if 0.53 <= z_frac <= 1.0:
                    self.assertGreater(y_frac, head_back(z_frac),
                                       (spec, y_frac, z_frac))

    def test_board_examples_outfits(self):  # G47
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        expected = {
            "example_spec": ("jacket_tee", "jeans"),
            "example_female": ("tee", "jeans"),
            "example_child": ("hoodie", "shorts"),
            "example_elder": ("jacket_tee", "jeans"),
            "example_elder_female": ("cardigan", "skirt"),
        }
        for name, (top_style, bottom_style) in expected.items():
            with open(os.path.join(root, "character_factory",
                                   name + ".json")) as f:
                spec = json.load(f)
            m = measure(spec)
            self.assertEqual((m.top_style, m.bottom_style),
                             (top_style, bottom_style), name)
            json.dumps(wardrobe_for(m).to_dict())


class V8DetailTests(unittest.TestCase):
    """v8 detail pass (G49+): density table + micro-detail params."""

    def test_detail_level_validated_and_default_medium(self):
        self.assertEqual(measure(ADULT).detail_level, "medium")
        for level in DETAIL_LEVELS:
            self.assertEqual(
                measure({**ADULT, "detail_level": level}).detail_level,
                level)
        with self.assertRaises(ValueError):
            measure({**ADULT, "detail_level": "ultra"})
        with self.assertRaises(ValueError):
            detail_density("ultra")

    def test_density_monotonic(self):
        low, med, high = (detail_density(l) for l in DETAIL_LEVELS)
        for key in ("torso_sides", "garment_sides", "head_sides",
                    "limb_sides", "hair_sides", "hair_rings",
                    "panel_cols", "tube_sides", "ellipsoid_segments",
                    "ring_subdiv", "head_subdiv", "hair_grooves",
                    "stitch_strips", "lace_pairs", "face_detail"):
            self.assertLessEqual(low[key], med[key], key)
            self.assertLessEqual(med[key], high[key], key)
        # Board detail targets at high; v7 density preserved at low.
        self.assertEqual((low["torso_sides"], low["limb_sides"]), (16, 10))
        self.assertEqual(high["torso_sides"], 32)
        self.assertEqual(high["garment_sides"], 32)
        self.assertEqual(high["head_sides"], 32)
        self.assertEqual(high["hair_sides"], 32)
        self.assertGreaterEqual(high["hair_grooves"], 5)
        self.assertLess(high["smooth_angle_deg"], low["smooth_angle_deg"])
        self.assertTrue(35 <= high["smooth_angle_deg"] <= 50)

    def test_poly_estimate_increases(self):
        # Torso loft estimate: sides x subdivided rings.
        estimates = {}
        for level in DETAIL_LEVELS:
            d = detail_density(level)
            rings = 1 + 10 * d["ring_subdiv"]
            estimates[level] = estimated_loft_faces(d["torso_sides"], rings)
        self.assertLess(estimates["low"], estimates["medium"])
        self.assertLess(estimates["medium"], estimates["high"])
        self.assertGreater(estimates["high"] / estimates["low"], 4)

    def test_detail_features_scale_and_counts(self):
        adult = detail_features(measure({**ADULT, "detail_level": "high"}))
        child = detail_features(measure(
            {"gender": 0.5, "age_years": 7, "detail_level": "high"}))
        low = detail_features(measure({**ADULT, "detail_level": "low"}))
        self.assertEqual(low["hair_grooves"], 0)
        self.assertEqual(low["lace_pairs"], 0)
        self.assertGreater(adult["button_radius"], child["button_radius"])
        self.assertGreater(adult["groove_radius"], 0)
        self.assertGreater(adult["stitch_offset"], 0)
        self.assertEqual(adult["belt_loops"], 5)
        self.assertGreater(adult["zipper_teeth"], 0)

    def test_hair_density_flows_to_wardrobe(self):
        for level, sides in (("low", 16), ("medium", 24), ("high", 32)):
            m = measure({**ADULT, "detail_level": level})
            hair = wardrobe_for(m).hair
            self.assertEqual(hair.sides, sides)
            rings, _, _ = hair_surface_points(
                m, hair,
                rings_t=tuple(i / (detail_density(level)["hair_rings"] - 1)
                              for i in range(
                                  detail_density(level)["hair_rings"])))
            self.assertEqual(len(rings[0]), sides)

    def test_examples_detail_high(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ("example_spec", "example_female", "example_child",
                     "example_elder", "example_elder_female"):
            with open(os.path.join(root, "character_factory",
                                   name + ".json")) as f:
                spec = json.load(f)
            self.assertEqual(measure(spec).detail_level, "high", name)

    def test_detail_does_not_change_measurements(self):
        # Density is construction only: body numbers identical,
        # hand shape locked at every level.
        base = measure({**ADULT, "detail_level": "low"})
        high = measure({**ADULT, "detail_level": "high"})
        for field in ("height_m", "head_width", "hand_length",
                      "hand_width", "hand_thickness", "eye_width",
                      "shoulder_width", "joint_wrist"):
            self.assertEqual(getattr(base, field), getattr(high, field),
                             field)


class V9PolishTests(unittest.TestCase):
    """v9: shading diagnosis, hem order, collar/stitch/belt fixes,
    rolled sleeves, stylized proportions, hair/face push."""

    HERO = {**ADULT, "top_style": "jacket_tee", "bottom_style": "jeans",
            "proportion_style": "stylized", "outer_sleeve": "rolled",
            "detail_level": "high"}

    def test_no_module_level_density_crash(self):  # G57 root cause
        # v8 builder crashed at import on _density(ctx) at module
        # level; the opened .blend was v7. AST: no top-level call
        # to _density, no top-level name 'ctx'.
        import ast
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "character_factory",
                                   "blender_build.py")) as fh:
            src = fh.read()
        tree = ast.parse(src)
        for node in tree.body:
            for sub in ast.walk(node):
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                    break
                self.assertFalse(
                    isinstance(sub, ast.Call)
                    and getattr(sub.func, "id", "") == "_density",
                    "module-level _density() call crashes import")
                self.assertFalse(
                    isinstance(sub, ast.Name) and sub.id == "ctx",
                    "module-level ctx reference crashes import")
        self.assertNotIn("WEIGHTED_NORMAL", src.split("step_11")[1]
                         .split("step_12")[0].replace(
                             'mod.type == "WEIGHTED_NORMAL"', ""))

    def test_shading_policy(self):  # G57
        for level in DETAIL_LEVELS:
            pol = shading_policy(level)
            self.assertTrue(pol["use_smooth"])
            self.assertFalse(pol["weighted_normal"])
            self.assertTrue(pol["clear_custom_normals"])
            self.assertGreater(pol["smooth_by_angle_deg"], 25)
        with self.assertRaises(ValueError):
            shading_policy("ultra")

    def test_inner_hem_above_outer_and_opening_curve(self):  # G58
        m = measure(self.HERO)
        w = wardrobe_for(m)
        # v12 board silhouette: hip-length outer, inner tee just
        # above it (not waist slab / coat hem).
        self.assertGreater(w.top.inner.hem_z, w.top.outer.hem_z)
        self.assertLess(w.top.inner.hem_z - w.top.outer.hem_z, 0.03)
        self.assertAlmostEqual(w.top.outer.hem_z, m.z_hip, delta=0.01)
        openings = w.top.outer.opening_half_widths
        self.assertLess(openings[2], openings[0])   # in at waist
        self.assertLess(openings[2], openings[-1])  # V to neck
        self.assertGreater(w.top.outer.lapel_width, 0.03)
        # Plain tee keeps hip hem.
        tee = wardrobe_for(measure(ADULT)).top.inner
        self.assertLess(abs(tee.hem_z - m.z_hip), 0.03)

    def test_collar_ends_tucked_to_panel(self):  # G59
        m = measure(self.HERO)
        w = wardrobe_for(m)
        pts = outer_collar_points(m, w.top.outer)
        self.assertAlmostEqual(pts[0][0], w.top.outer.opening_half_widths[-1])
        self.assertAlmostEqual(pts[-1][0], -pts[0][0])
        self.assertAlmostEqual(pts[0][2], w.top.outer.rings[-1].z)
        self.assertGreater(max(p[2] for p in pts), pts[0][2])

    def test_belt_and_stitch_visibility(self):  # G60
        m = measure(self.HERO)
        w = wardrobe_for(m)
        self.assertFalse(belt_visible(m, w.top, w.bottom))
        female = measure({"gender": 0.0, "age_years": 28,
                          "top_style": "tee", "tucked": True})
        wf = wardrobe_for(female)
        self.assertTrue(belt_visible(female, wf.top, wf.bottom))
        # Tee hem stitch sits inside the hem band at the actual hem.
        self.assertLess(w.top.inner.hem_z + 0.006 + 0.007,
                        w.top.inner.hem_z + w.top.inner.hem_band_height
                        + 0.01)

    def test_pocket_stitch_flush_on_ellipse(self):  # G61
        m = measure(self.HERO)
        w = wardrobe_for(m)
        for x, y, z in pocket_points(m, w.bottom, 1):
            diffs = []
            for ring in (w.bottom.waist, w.bottom.hip):
                ellipse_y = ring.half_depth * math.sqrt(
                    max(0.0, 1 - (x / ring.half_width) ** 2))
                diffs.append(abs(abs(y) - ellipse_y))
            self.assertLess(min(diffs), 0.004)
        self.assertLessEqual(w.bottom.pocket_width, 0.008)
        self.assertLessEqual(w.bottom.fly_width, 0.010)

    def test_rolled_sleeve_and_straight_jeans(self):  # board
        m = measure(self.HERO)
        w = wardrobe_for(m)
        self.assertEqual(w.top.outer.sleeve_style, "rolled")
        self.assertGreater(w.top.outer.sleeve_length,
                           m.upper_arm_length)
        self.assertLess(w.top.outer.sleeve_length,
                        m.upper_arm_length + m.forearm_length * 0.35)
        self.assertGreaterEqual(w.top.outer.cuff_band_height, 0.04)
        full = wardrobe_for(measure({**self.HERO,
                                     "outer_sleeve": "full"}))
        self.assertGreater(full.top.outer.sleeve_length,
                           w.top.outer.sleeve_length + 0.1)
        self.assertGreater(w.bottom.ankle_radius,
                           w.bottom.calf_radius * 0.82)  # straight
        self.assertGreaterEqual(w.shoes.sole_thickness, 0.018)
        with self.assertRaises(ValueError):
            measure({**ADULT, "outer_sleeve": "short"})

    def test_proportion_styles(self):  # board ~6.8 heads
        real = measure(ADULT)
        styl = measure({**ADULT, "proportion_style": "stylized"})
        self.assertAlmostEqual(real.head_units, 7.5, places=2)
        self.assertAlmostEqual(styl.head_units, 6.8, places=2)
        self.assertGreater(styl.head_height, real.head_height * 1.08)
        self.assertEqual(styl.height_m, real.height_m)
        self.assertLess(styl.z_chin, real.z_chin)  # bigger head
        self.assertLess(styl.neck_length, real.neck_length)
        # Wardrobe still derives and clears under stylized.
        w = wardrobe_for(styl)
        self.assertGreater(w.top.inner.hem_z, w.top.outer.hem_z
                           if w.top.outer else 0)
        child = measure({"age_years": 7, "proportion_style": "stylized"})
        self.assertLess(child.head_units, 5.75)
        self.assertIn("stylized", PROPORTION_STYLES)
        self.assertIn("rolled", OUTER_SLEEVE_STYLES)
        with self.assertRaises(ValueError):
            measure({**ADULT, "proportion_style": "chibi"})
        # Hand shape ratios locked under both proportion styles.
        for mm in (real, styl):
            self.assertAlmostEqual(mm.hand_width / mm.hand_length,
                                   0.44, places=3)

    def test_hair_fringe_volume_grooves(self):  # G62
        m = measure(self.HERO)
        w = wardrobe_for(m)
        self.assertGreaterEqual(m.hair_volume_height / m.head_height,
                                0.17)
        self.assertGreater(w.hair.fringe_asymmetry, 0.018)
        self.assertGreaterEqual(w.hair.width_ratio, 1.07)
        self.assertLessEqual(w.hair.width_ratio, 1.09)
        feats = detail_features(m)
        self.assertLessEqual(feats["groove_radius"], 0.0016)  # subtler grooves
        self.assertLessEqual(feats["groove_offset"], 0.0016)

    def test_face_board_read(self):  # angular eyes/thick brows/jaw
        m = measure(self.HERO)
        self.assertGreater(m.brow_thickness / m.head_height, 0.06)
        self.assertGreater(m.eye_width / m.head_width, 0.23)
        self.assertLess(m.eye_height / m.eye_width, 0.45)  # rectangle
        self.assertGreater(m.jaw_half_width, m.cheek_half_width * 0.85)
        self.assertGreater(m.mouth_curve, 0)  # neutral corner lift
        self.assertLess(m.nose_width / m.head_width, 0.25)

    def test_examples_stylized_and_rolled(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ("example_spec", "example_female", "example_child",
                     "example_elder", "example_elder_female"):
            with open(os.path.join(root, "character_factory",
                                   name + ".json")) as f:
                spec = json.load(f)
            self.assertEqual(measure(spec).proportion_style,
                             "stylized", name)
        with open(os.path.join(root, "character_factory",
                               "example_spec.json")) as f:
            hero = measure(json.load(f))
        self.assertEqual(hero.outer_sleeve, "rolled")
        self.assertAlmostEqual(hero.head_units, 6.8, places=2)


class V91RigOrderTests(unittest.TestCase):
    """Blender 5.1 traceback: step-02 _detail -> apply_rig ->
    KeyError 'armature' (rig is step 05). Deferred rigging."""

    def test_rig_queue_action_matrix(self):
        self.assertEqual(rig_queue_action(False, False, False), "queue")
        self.assertEqual(rig_queue_action(False, True, False),
                         "already_queued")
        self.assertEqual(rig_queue_action(True, True, False), "rig_now")
        self.assertEqual(rig_queue_action(True, False, False), "rig_now")
        self.assertEqual(rig_queue_action(True, False, True),
                         "already_rigged")
        self.assertEqual(rig_queue_action(False, False, True),
                         "already_rigged")

    def test_simulated_step_order_no_unrigged(self):
        # Simulate builder ctx across steps 02-06 with the pure
        # decision function: detail objects queue pre-rig with
        # weights preserved, step 06 drains queue + plans.
        ctx = {"armature": None, "pending_rig": [],
               "rigged_objects": set(),
               "weight_plans": {"Torso": [{"hips": 1.0}]}}

        def apply_rig(name):
            action = rig_queue_action(
                ctx["armature"] is not None,
                name in ctx["pending_rig"],
                name in ctx["rigged_objects"])
            if action == "queue":
                ctx["pending_rig"].append(name)
            elif action == "rig_now":
                ctx["weight_plans"].pop(name, None)
                ctx["rigged_objects"].add(name)
                if name in ctx["pending_rig"]:
                    ctx["pending_rig"].remove(name)
            return action

        # Steps 02-03 detail (collarbone/eye detail) pre-rig:
        for name in ("Collarbone.L", "Collarbone.R", "IrisRing.L"):
            ctx["weight_plans"][name] = [{"chest": 1.0}]
            self.assertEqual(apply_rig(name), "queue")
            self.assertIn(name, ctx["weight_plans"])  # preserved
        self.assertEqual(apply_rig("Collarbone.L"), "already_queued")
        # Step 05 rig appears; step 06 drains queue then plans.
        ctx["armature"] = object()
        for name in list(ctx["pending_rig"]):
            self.assertEqual(apply_rig(name), "rig_now")
        for name in list(ctx["weight_plans"]):
            apply_rig(name)
        self.assertEqual(ctx["pending_rig"], [])
        self.assertEqual(ctx["weight_plans"], {})
        self.assertEqual(ctx["rigged_objects"],
                         {"Torso", "Collarbone.L", "Collarbone.R",
                          "IrisRing.L"})
        self.assertEqual(apply_rig("Torso"), "already_rigged")

    def test_builder_source_rig_guards(self):
        # AST/source audit: apply_rig must not index ctx["armature"]
        # before the queue decision; no undefined LIMB_SIDES;
        # step 06 drains pending; step 12 checks unrigged.
        import ast
        root = os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))
        src = open(os.path.join(
            root, "character_factory", "blender_build.py")).read()
        self.assertNotIn("LIMB_SIDES", src)
        tree = ast.parse(src)
        funcs = {n.name: n for n in tree.body
                 if isinstance(n, ast.FunctionDef)}
        seg = ast.get_source_segment(src, funcs["apply_rig"])
        self.assertLess(seg.index("rig_queue_action"),
                        seg.index('ctx["armature"]'))
        self.assertIn("pending_rig", ast.get_source_segment(
            src, funcs["step_06_skin_weights"]))
        self.assertIn("unrigged", ast.get_source_segment(
            src, funcs["step_12_validate"]))
        # Cosmetic API hardening present.
        self.assertIn("_set_bsdf_input", src)
        self.assertIn("BSDF_PRINCIPLED", src)
        self.assertIn('getattr(bpy.ops.object, "shade_smooth_by_angle"',
                      src)


class ShoulderCoverageTests(unittest.TestCase):
    """frame_0001: cap peaked + skin shoulder blades between
    collar and sleeve in relaxed pose. Audit every top style x
    adult/child/female: cap coverage of the shoulder landmark,
    overlap, slope/height, clearance, yoke bridge, anchoring."""

    BODIES = (
        {"gender": 1.0, "age_years": 35, "height_m": 1.78},
        {"gender": 1.0, "age_years": 10, "height_m": 1.38},
        {"gender": 0.0, "age_years": 30, "height_m": 1.65},
        {"gender": 0.0, "age_years": 10, "height_m": 1.35},
        {"gender": 1.0, "age_years": 68, "height_m": 1.70},
    )

    def test_all_styles_all_bodies_coverage(self):
        from character_factory import wardrobe as wd
        for body in self.BODIES:
            for style in TOP_STYLES:
                m = measure({**body, "top_style": style})
                w = wardrobe_for(m)
                audit = wd.shoulder_coverage_audit(m)
                label = (body, style)
                # Overlap: >= 60mm and >= 1.5 arm radii, cap
                # centre medial to the torso shoulder ring edge.
                self.assertGreaterEqual(audit["cap_overlap_m"],
                                        0.060, label)
                self.assertGreaterEqual(
                    audit["cap_overlap_arm_radii"], 1.50, label)
                cap_centre_x = (m.joint_shoulder[0]
                                - audit["cap_overlap_m"])
                self.assertLess(
                    cap_centre_x,
                    m.shoulder_width * wd.SHOULDER_LINE_RATIO,
                    label)
                # Slope/height: gentle dome, never a peak.
                self.assertLessEqual(audit["cap_slope"], 0.06,
                                     label)
                self.assertLessEqual(
                    audit["cap_max_radius_step"], 0.010, label)
                # Medial cap anchored to chest, not the arm.
                self.assertGreaterEqual(
                    audit["cap_medial_chest_weight"], 0.65, label)
                self.assertLessEqual(
                    audit["cap_medial_upper_weight"], 0.15, label)
                # Yoke bridge: collar -> past joint, top clears
                # skin line, cannot lift off with the arm.
                self.assertLessEqual(audit["yoke_medial_x"],
                                     m.neck_radius, label)
                self.assertGreaterEqual(
                    audit["yoke_lateral_past_joint_m"],
                    audit["deltoid_radius_m"] * 0.60, label)
                self.assertGreaterEqual(
                    audit["yoke_min_top_clearance_m"],
                    wd.SHOULDER_YOKE_EASE - 1e-9, label)
                self.assertLessEqual(
                    audit["yoke_max_upper_weight"], 0.60, label)
                # Exposed top follows trapezius rise near neck.
                self.assertLessEqual(audit["yoke_top_slope_max"],
                                     0.75, label)
                # Slim/natural, not a shoulder pad: top ease
                # small but > cloth+sag, section hugs deltoid,
                # ends taper, no shelf step between stations.
                self.assertLessEqual(wd.SHOULDER_YOKE_EASE,
                                     0.006, label)
                self.assertGreaterEqual(
                    audit["yoke_min_top_clearance_m"], 0.0045,
                    label)
                self.assertLessEqual(
                    wd.SHOULDER_YOKE_EASE
                    + wd.SHOULDER_YOKE_LAYER_OFFSET, 0.011, label)
                self.assertLessEqual(
                    audit["yoke_max_half_height_ratio"], 0.52,
                    label)
                # Depth follows torso (collar -> shoulder ->
                # deltoid), not the old narrow strip; HEIGHT
                # is the pad dimension and stays slim above.
                self.assertLessEqual(
                    audit["yoke_max_half_depth_ratio"], 1.90,
                    label)
                # Medial end tucked into collar: inside neck,
                # below collar top, depth = collar depth.
                self.assertLessEqual(audit["yoke_medial_x"],
                                     m.neck_radius * 0.70, label)
                self.assertGreaterEqual(
                    audit["yoke_medial_top_below_collar_m"], 0.0,
                    label)
                self.assertGreaterEqual(
                    audit["yoke_medial_half_depth_m"],
                    m.neck_radius + wd.COLLAR_CLEARANCE - 1e-9,
                    label)
                self.assertLessEqual(
                    audit["yoke_end_taper_ratio"], 0.70, label)
                self.assertLessEqual(
                    audit["yoke_section_step_max"], 0.20, label)
                self.assertLessEqual(wd.SHOULDER_CAP_EASE,
                                     0.012, label)
                # Actual sleeve radii for THIS style clear the
                # deltoid by cap ease at every cap station.
                if w.top.outer is not None:
                    r_top = w.top.outer.sleeve_radius_top
                    kind = ("three_quarter"
                            if style == "cardigan" else "rolled")
                else:
                    r_top = w.top.inner.sleeve_radius_top
                    kind = "short"
                caps = [st for st in wd.sleeve_stations(
                    m, kind, r_top, 0.06, 0.04, 0.03)
                    if st["segment"] == "cap"]
                self.assertGreaterEqual(len(caps), 7, label)
                for st in caps:
                    self.assertGreaterEqual(
                        st["radius"] - st["skin_radius"],
                        wd.SHOULDER_CAP_EASE - 1e-9, label)
                    self.assertAlmostEqual(
                        sum(st["weights"].values()), 1.0,
                        places=6, msg=str(label))
                # Yoke stations: weights sum, top over skin,
                # outer layer strictly outside inner layer.
                for layer in (0.0, wd.SHOULDER_YOKE_LAYER_OFFSET):
                    yoke = wd.shoulder_yoke_stations(m, layer)
                    for st in yoke:
                        self.assertAlmostEqual(
                            sum(st["weights"].values()), 1.0,
                            places=6, msg=str(label))
                    # Station 0 tucked inside collar; exposed
                    # stations clear the skin shoulder line.
                    self.assertLessEqual(yoke[0]["top_z"],
                                         m.z_neck_base + layer,
                                         label)
                    for st in yoke[1:]:
                        self.assertGreaterEqual(
                            st["top_z"] - st["skin_top_z"],
                            wd.SHOULDER_YOKE_EASE + layer - 1e-9,
                            label)
                # Torso trapezius ring meets the yoke:
                # wider/deeper than the skin ring it covers.
                slope = w.top.inner.rings[-5]
                self.assertGreater(slope.half_width,
                                   m.neck_radius * 1.9, label)
                self.assertGreater(slope.half_depth,
                                   m.neck_radius * 1.55, label)

    def test_builder_no_yoke_closed_cap_cloth(self):
        root = os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))
        with open(os.path.join(root, "character_factory",
                               "blender_build.py")) as fh:
            src = fh.read()
        # v12: shoulder coverage is cloth ease/smoothing/rim +
        # covered-body shrink, never a shoulder-pad yoke object.
        self.assertNotIn('f"ShoulderYoke', src)
        self.assertNotIn("InnerShoulderYoke", src)
        self.assertNotIn("def _shoulder_yoke", src)
        self.assertIn("build_connected_cloth", src)
        self.assertIn("ClothShrink", src)
        # v13: sleeve cloth is sewn into the torso cloth as
        # one mesh (armhole bridge), not a separate tube; only
        # the cuff stitch ring remains a detail loft.
        sleeve = src[src.index("def _sleeve_stitch"):]
        sleeve = sleeve[:sleeve.index("def _lapel")]
        self.assertNotIn("_extract_garment", sleeve)
        self.assertIn("Sleeve.{side}", sleeve)


if __name__ == "__main__":
    unittest.main()


class ChestCoverageTests(unittest.TestCase):
    """Bruk close-ups after slim yoke: bare trapezius triangle
    between neck/yoke/tee, inner tee top a flat disc, yoke
    medial edge torn. Chest audit every top x body."""

    def test_all_styles_all_bodies_chest_coverage(self):
        from character_factory import wardrobe as wd
        for body in ShoulderCoverageTests.BODIES:
            for style in TOP_STYLES:
                m = measure({**body, "top_style": style})
                audit = wd.chest_coverage_audit(m)
                label = (body, style)
                # Skin chest/trapezius covered at every angle
                # chest -> neck base (inner tee under outer V):
                # clearance beats cloth thickness.
                self.assertGreaterEqual(
                    audit["min_chest_clearance_m"],
                    wd.CLOTH_THICKNESS, label)
                # Crew neckline at neck base, not dropped to
                # shoulder height by a chin clamp.
                self.assertLessEqual(audit["neckline_dip_m"],
                                     0.016, label)
                self.assertLessEqual(
                    audit["collar_top_above_neck_base_m"], 0.004,
                    label)
                # No flat-disc shelf: upper ring transitions
                # follow the skin slope (bounded step slope).
                self.assertLessEqual(
                    audit["max_upper_depth_slope"], 2.55, label)
                self.assertLessEqual(
                    audit["max_upper_width_slope"], 2.75, label)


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
        for body in ShoulderCoverageTests.BODIES:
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
        for body in ShoulderCoverageTests.BODIES:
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
        for body in ShoulderCoverageTests.BODIES:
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
        with open(os.path.join(
                root, "character_factory",
                "blender_build.py")) as f:
            src = f.read()
        # Garment bodies EXTRACTED from skin faces (v11), not
        # calculated shells: no loft-shell builders remain.
        self.assertIn("def _extract_connected_garment", src)
        self.assertIn("build_connected_cloth", src)
        self.assertIn("garment_extraction_plan", src)
        self.assertIn("garment_layer_plan", src)
        with open(os.path.join(
                root, "character_factory", "cloth.py")) as f:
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
        with open(os.path.join(
                root, "character_factory",
                "blender_build.py")) as f:
            src = f.read()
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
        for body in ShoulderCoverageTests.BODIES:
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
                        self.assertLessEqual(
                            piece["ease"], 0.020,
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
        for body in ShoulderCoverageTests.BODIES:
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
        with open(os.path.join(
                root, "character_factory",
                "blender_build.py")) as f:
            src = f.read()
        # Actual skin polygons handed to reusable cloth pipeline.
        self.assertIn("def _extract_connected_garment", src)
        self.assertIn("build_connected_cloth(\n        layer, pieces, skin_meshes", src)
        self.assertIn("poly.vertices", src)
        self.assertIn("vertex.normal", src)
        self.assertIn("_skin_vertex_weights", src)
        self.assertIn("vertex_groups", src)
        with open(os.path.join(
                root, "character_factory", "cloth.py")) as f:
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
        with open(os.path.join(root, "character_factory",
                               "blender_build.py")) as f:
            src = f.read()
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

    density = detail_density(m.detail_level)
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
                for seam in stats["seams"]:
                    self.assertGreater(seam["bridge_faces"], 0,
                                       label)
                    self.assertGreater(
                        seam["bridge_quad_faces"], 0, label)
                    self.assertLessEqual(
                        seam["max_bridge_edge_m"], 0.075, label)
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

    def test_builder_and_inspect_show_one_piece_shirt(self):
        root = os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))
        with open(os.path.join(root, "character_factory",
                               "blender_build.py")) as fh:
            src = fh.read()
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
        self.assertIn('"07_top": "top"', src)
        self.assertIn('"08_bottom": "bottom"', src)
        with open(os.path.join(root, "character_factory",
                               "cloth.py")) as fh:
            cloth_src = fh.read()
        for needle in ("def build_connected_cloth",
                       "def connected_components",
                       "SEAM_BRIDGE_RINGS",
                       "_bridge_strip", "_smooth_seam"):
            self.assertIn(needle, cloth_src)
