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

from character_factory.measurements import measure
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
        self.assertGreater(w.shirt.rings[2].half_width, m.chest_width / 2)
        self.assertGreater(w.shirt.rings[2].half_depth, m.chest_depth / 2)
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
        self.assertLess(child_w.shirt.rings[2].z, self.w.shirt.rings[2].z)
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


if __name__ == "__main__":
    unittest.main()
