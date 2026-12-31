"""Pure-Python tests for the measurement model, plan and wardrobe.

Run from the repo/build root:
    python3 -m unittest discover -s tests -v

No Blender required: these test the numbers the Blender builder will
consume, which is exactly the point of owning the measurement model.
"""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from character_factory.measurements import (ACCESSORIES, EXPRESSIONS,
                                            FACIAL_HAIR_STYLES, HAIR_STYLES,
                                            measure)
from character_factory.plan import PLAN, plan_as_text, validate_plan
from character_factory.wardrobe import wardrobe_for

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
        self.assertGreater(w.shirt.rings[1].half_width, m.waist_width / 2)
        self.assertGreater(w.shirt.rings[3].half_width, m.chest_width / 2)
        self.assertGreater(w.shirt.rings[3].half_depth, m.chest_depth / 2)
        self.assertGreater(w.shirt.sleeve_radius_top, m.upper_arm_radius)
        self.assertGreater(w.shirt.sleeve_radius_elbow, m.elbow_radius)
        self.assertGreater(w.shirt.sleeve_radius_cuff, m.wrist_radius)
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
        self.assertGreater(heavy.shirt.rings[1].half_width,
                           self.w.shirt.rings[1].half_width)
        self.assertGreater(heavy.pants.waist.half_width,
                           self.w.pants.waist.half_width)

    def test_child_wardrobe_scales(self):
        child_m = measure({"gender": 0.5, "age_years": 7})
        child_w = wardrobe_for(child_m)
        self.assertLess(child_w.shirt.rings[3].z, self.w.shirt.rings[3].z)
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
            "05_rig", "06_skin_weights", "07_shirt", "08_pants",
            "09_shoes", "10_hair", "11_materials", "12_validate",
            "13_save",
        ])

    def test_wardrobe_depends_on_measure_not_body_mesh(self):
        by_id = {s.id: s for s in PLAN}
        for step_id in ("07_shirt", "08_pants", "09_shoes"):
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
        self.assertGreater(self.w.shirt.sleeve_radius_top,
                           self.w.shirt.sleeve_radius_elbow)
        self.assertGreater(self.w.shirt.sleeve_radius_elbow,
                           self.w.shirt.sleeve_radius_cuff)

    def test_sleeve_ease_bounded(self):  # G5
        self.assertLessEqual(
            self.w.shirt.sleeve_radius_elbow - self.m.elbow_radius, 0.006)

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
        self.assertLessEqual(total / self.w.shoes.length, 0.24)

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
        self.assertLess(w.shirt.collar_radius, w.shirt.neckline_radius)
        self.assertGreater(w.shirt.collar_radius, m.neck_radius)
        self.assertGreater(w.shirt.collar_z, w.shirt.neckline_z)
        # Slope ring depth covers torso trapezius ring (1.55x neck).
        self.assertGreater(w.shirt.rings[5].half_depth, m.neck_radius * 1.55)

    def test_shoe_shape_ratios(self):  # G16
        for spec in self.SPECS:
            m = measure(spec)
            w = wardrobe_for(m)
            self.assertLessEqual(w.shoes.width / w.shoes.length, 0.38)
            total = w.shoes.height + w.shoes.sole_thickness
            self.assertLessEqual(total / w.shoes.length, 0.24)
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
        widths = [r.half_width for r in self.w.shirt.rings[1:4]]
        self.assertEqual(widths, sorted(widths))

    def test_hairline_front_lowered(self):  # G19
        m, w = self.m, self.w
        frac = (w.hair.hairline_z - m.z_chin) / m.head_height
        self.assertGreaterEqual(frac, 0.70)
        self.assertLessEqual(frac, 0.76)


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
        self.assertGreaterEqual(volumes["swept"], 0.16)  # v5 quiff
        self.assertEqual(volumes["bald"], 0.0)
        pony = wardrobe_for(measure({**ADULT, "hair_style": "ponytail"}))
        self.assertGreater(pony.hair.tail_length, 0.2)
        bun = wardrobe_for(measure({**ADULT, "hair_style": "bun"}))
        self.assertGreater(bun.hair.bun_radius, 0.03)

    def test_examples_load_and_measure(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ("example_spec", "example_female", "example_child",
                     "example_elder"):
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
        self.assertGreaterEqual(h.fringe_asymmetry / m.head_height, 0.08)
        # Quiff rises and pushes forward of the skull silhouette.
        self.assertGreaterEqual(h.quiff_height / m.head_height, 0.16)
        self.assertGreaterEqual(h.quiff_forward / m.head_depth, 0.12)
        self.assertGreater(h.cap_half_width, m.head_width / 2 + 0.006)
        self.assertGreater(h.side_taper, 0.3)
        self.assertGreater(h.sideburn_length, 0.015)
        self.assertGreater(h.back_drop, 0)
        # Every non-bald style shares the sculpted base parameters;
        # swept is the most dramatic, bald has none.
        for style in ("short", "ponytail", "bun"):
            w = wardrobe_for(measure({**ADULT, "hair_style": style}))
            self.assertGreater(w.hair.quiff_height, 0, style)
            self.assertGreater(w.hair.fringe_asymmetry, 0, style)
            self.assertLess(w.hair.fringe_asymmetry,
                            h.fringe_asymmetry, style)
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
        self.assertLessEqual(collar_h, 0.012)
        # Neckline low at neck base; most of the neck visible.
        self.assertLess(w.shirt.neckline_z,
                        m.z_neck_base + m.neck_length * 0.25)
        self.assertGreater(m.z_chin - w.shirt.collar_z,
                           m.neck_length * 0.6)
        # Crew opening wider than v4, collar rib inside it.
        self.assertGreaterEqual(w.shirt.neckline_radius - m.neck_radius,
                                0.013)
        self.assertLess(w.shirt.collar_radius, w.shirt.neckline_radius)
        self.assertGreater(w.shirt.collar_radius, m.neck_radius)

    def test_straight_hem_band(self):  # G35 pointed flap
        m, w = self.m, self.w
        self.assertGreaterEqual(w.shirt.hem_band_height, 0.02)
        # Reduced flare, still outside pants in width and depth.
        self.assertLess(w.shirt.rings[0].half_width - w.pants.hip.half_width,
                        0.010)
        self.assertGreater(w.shirt.rings[0].half_width,
                           w.pants.hip.half_width)
        self.assertGreater(w.shirt.rings[0].half_depth,
                           w.pants.hip.half_depth)
        # Overlap validation from v3 still holds.
        self.assertGreater(w.pants.waistband_top_z - w.shirt.hem_z, 0.05)


if __name__ == "__main__":
    unittest.main()
