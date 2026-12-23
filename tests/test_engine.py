"""Unit and end-to-end Blender 5.1 tests for the v1.1 AI-to-3D Translation Engine."""

from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.approval import create_approval_record, verify_approval_record
from engine.middle import MiddleLayerEngine, topological_sort_objects
from engine.placement import resolve_world_transforms


class TestEngineUnit(unittest.TestCase):
    def setUp(self):
        self.engine = MiddleLayerEngine(ROOT)
        with open(ROOT / "examples" / "room_with_hinged_door.json", encoding="utf-8") as f:
            self.example = json.load(f)

    def test_approval_prevents_missing_or_tampered_proposal(self):
        res_missing = self.engine.run_build(self.example, None, tempfile.mkdtemp())
        self.assertEqual(res_missing["report"]["overall_status"], "failed")
        self.assertEqual(res_missing["report"]["diagnostics"][0]["owner"], "user")
        self.assertEqual(res_missing["report"]["diagnostics"][0]["execution_state"], "prevented")

        approval = create_approval_record(self.example, approved_by="brook")
        ok, _ = verify_approval_record(self.example, approval)
        self.assertTrue(ok)

        tampered = copy.deepcopy(self.example)
        tampered["objects"][0]["dimensions"]["width"] = 9.0
        ok, msg = verify_approval_record(tampered, approval)
        self.assertFalse(ok)
        self.assertIn("hash mismatch", msg)

    def test_cycle_detection(self):
        objs = [
            {"id": "a", "type": "box", "relative_placement": {"reference_object_id": "b", "relation": "offset_from"}},
            {"id": "b", "type": "box", "relative_placement": {"reference_object_id": "a", "relation": "offset_from"}},
        ]
        with self.assertRaises(ValueError):
            topological_sort_objects(objs, [])

    def test_relative_placement_hinge_origin(self):
        resolved = resolve_world_transforms(self.example["objects"])
        # Floor top is Z=0.0; door hinge_edge_left bottom_left placed at offset [-0.45, 0, 0]
        self.assertEqual(resolved["floor_01"]["position"], [0.0, 0.0, -0.2])
        self.assertEqual(resolved["wall_01"]["position"], [0.0, 0.0, 0.0])
        self.assertEqual(resolved["door_01"]["position"], [-0.45, 0.0, 0.0])
        self.assertEqual(resolved["table_01"]["position"], [0.0, 1.4, 0.0])

    def test_capability_compatibility_check(self):
        ok, _ = self.engine.registry.check_executable("mesh.create_box", "5.1.0")
        self.assertTrue(ok)
        ok, msg = self.engine.registry.check_executable("mesh.create_box", "3.6.0")
        self.assertFalse(ok)
        self.assertIn("requires Blender >=", msg)

    def test_pose_animation_verification_checks_bone_rotations(self):
        construction = {
            "project": {
                "project_id": "pose_test",
                "proposal_id": "pose_test_proposal",
                "proposal_version": 1,
                "conventions": {"euler_order": "XYZ"},
            },
            "objects": [
                {
                    "id": "char_a",
                    "type": "stylized_character",
                    "transform": {
                        "position": [0.0, 0.0, 0.0],
                        "rotation_deg": [0.0, 0.0, 0.0],
                    },
                }
            ],
            "animations": [
                {
                    "id": "wave_test",
                    "target_id": "char_a",
                    "properties": {"mode": "pose"},
                    "keyframes": [
                        {
                            "frame": 10,
                            "bones": {
                                "upper_arm_R": {
                                    "rotation_deg": [-90.0, 0.0, 20.0]
                                }
                            },
                        }
                    ],
                }
            ],
        }
        resolved = resolve_world_transforms(
            construction["objects"], default_euler_order="XYZ"
        )
        execution_result = {
            "batch_id": "pose_test_batch",
            "scene_telemetry": [
                {
                    "engine_id": "char_a",
                    "blender_name": "CharacterA",
                    "world_position": [0.0, 0.0, 0.0],
                    "rotation_euler_deg": [0.0, 0.0, 0.0],
                    "properties": {
                        "bone_count": 19,
                        "sampled_frames": {
                            "10": {
                                "world_position": [0.0, 0.0, 0.0],
                                "rotation_euler_deg": [0.0, 0.0, 0.0],
                                "pose_bones_deg": {
                                    "upper_arm_R": [-90.0, 0.0, 20.0]
                                },
                            }
                        },
                    },
                }
            ],
        }

        report = self.engine._verify_result(
            construction, resolved, execution_result
        )
        bone_check = next(
            check for check in report["checks"]
            if "bone 'upper_arm_R' rotation at frame 10" in check["requirement"]
        )
        self.assertEqual(bone_check["status"], "passed")

        execution_result["scene_telemetry"][0]["properties"][
            "sampled_frames"
        ]["10"]["pose_bones_deg"]["upper_arm_R"] = [0.0, 0.0, 0.0]
        failed_report = self.engine._verify_result(
            construction, resolved, execution_result
        )
        failed_bone_check = next(
            check for check in failed_report["checks"]
            if "bone 'upper_arm_R' rotation at frame 10" in check["requirement"]
        )
        self.assertEqual(failed_bone_check["status"], "failed")


class TestBlenderEndToEnd(unittest.TestCase):
    def test_build_room_with_hinged_door_in_blender(self):
        engine = MiddleLayerEngine(ROOT)
        with open(ROOT / "examples" / "room_with_hinged_door.json", encoding="utf-8") as f:
            construction = json.load(f)

        approval = create_approval_record(construction, approved_by="brook")
        out_dir = ROOT / "build_output"
        result = engine.run_build(construction, approval, out_dir)

        report = result["report"]
        exec_res = result["execution_result"]

        self.assertIsNotNone(exec_res, msg=json.dumps(report, indent=2))
        self.assertEqual(exec_res["overall_status"], "succeeded", msg=json.dumps(exec_res, indent=2))
        self.assertEqual(report["overall_status"], "passed", msg=json.dumps(report, indent=2))
        self.assertTrue((out_dir / "room_with_hinged_door.blend").exists())

        # Confirm wall has more than 8 verts because the boolean doorway was cut
        tel_by_id = {t["engine_id"]: t for t in exec_res["scene_telemetry"]}
        self.assertGreater(tel_by_id["wall_01"]["properties"]["vertex_count"], 8)
        self.assertNotIn("door_cutter_01", tel_by_id)

        # Confirm door hinge animation sampled frame 1 (0 deg) and frame 60 (90 deg)
        samples = tel_by_id["door_01"]["properties"]["sampled_frames"]
        self.assertAlmostEqual(samples["1"]["rotation_euler_deg"][2], 0.0, delta=0.5)
        self.assertAlmostEqual(samples["60"]["rotation_euler_deg"][2], 90.0, delta=0.5)
        # Confirm hinge edge stayed anchored at (-0.45, 0, 0) during rotation
        self.assertAlmostEqual(samples["60"]["world_position"][0], -0.45, delta=0.005)
        self.assertAlmostEqual(samples["60"]["world_position"][1], 0.0, delta=0.005)


if __name__ == "__main__":
    unittest.main(verbosity=2)
