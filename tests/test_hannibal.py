"""Pure-Python tests for the Hannibal production package.

No bpy: validates shot_plan timing/coverage/continuity, proven
smooth style, verbatim script, and build_scenes structure
(AST: camera per shot, gait locked, BUILD OK). Blender is not
available on this machine; Bruk's stills are the visual gate.
shot_plan is loaded by path under a unique module name so it
cannot collide with trinity_killer/shot_plan.py in one run.
"""

import ast
import importlib.util
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HB = os.path.join(ROOT, "production", "hannibal")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

_spec = importlib.util.spec_from_file_location(
    "hannibal_shot_plan", os.path.join(HB, "shot_plan.py"))
sp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sp)

from character_factory.measurements import measure  # noqa: E402

APPROVED_HOOK = "You have been invited to dinner, and you already said yes."


class ShotPlanTests(unittest.TestCase):
    def test_plan_valid(self):
        self.assertEqual(sp.validate(), [])

    def test_script_verbatim_hook_and_loop(self):
        self.assertEqual(sp.VOICE_OVER[1], APPROVED_HOOK)
        self.assertEqual(sp.VOICE_OVER[8], APPROVED_HOOK)
        self.assertIn("your mother", sp.VOICE_OVER[2])
        self.assertIn("Small things.", sp.VOICE_OVER[3])
        self.assertIn("empty now", sp.VOICE_OVER[4])
        self.assertIn("knife being sharpened. Slow. Patient.",
                      sp.VOICE_OVER[5])
        self.assertIn("covered dish", sp.VOICE_OVER[6])
        self.assertIn("were you always this rude", sp.VOICE_OVER[7])
        # SCRIPT.md recording copy carries the same hook twice.
        with open(os.path.join(HB, "SCRIPT.md"), encoding="utf-8") as fh:
            script = fh.read()
        self.assertGreaterEqual(script.count(APPROVED_HOOK), 2)

    def test_vo_words_and_runtime_placeholder(self):
        total = sum(sp.vo_word_count(s) for s in range(1, 9))
        self.assertEqual(total, 160)
        for scene in range(1, 9):
            words = sum(s["vo_words"] for s in sp.SHOTS
                        if s["scene"] == scene)
            self.assertEqual(words, sp.vo_word_count(scene), scene)
        self.assertTrue(55 <= sp.total_runtime_s() <= 62)
        self.assertTrue(24 <= len(sp.SHOTS) <= 30)
        durations = [sp.shot_duration_s(s) for s in sp.SHOTS]
        self.assertLessEqual(max(durations), 4.5)
        self.assertLessEqual(durations[0], 2.5)

    def test_timeline_contiguous(self):
        timeline = sp.timeline()
        self.assertEqual(timeline[0]["start_frame"], 1)
        for prev, nxt in zip(timeline, timeline[1:]):
            self.assertEqual(nxt["start_frame"], prev["end_frame"] + 1)
        self.assertEqual(timeline[-1]["end_frame"],
                         round(sp.total_runtime_s() * sp.FPS))
        self.assertEqual(sp.RESOLUTION_VERTICAL, (1080, 1920))

    def test_eight_scenes_in_order(self):
        self.assertEqual([sp.SCENE_TITLES[s] for s in range(1, 9)],
                         ["THE INVITATION", "YOUR MOTHER",
                          "SMALL THINGS", "EMPTY CHAIRS",
                          "THE KITCHEN", "THE COVERED DISH",
                          "RUDE", "YES"])
        scenes = [s["scene"] for s in sp.SHOTS]
        self.assertEqual(scenes, sorted(scenes))
        self.assertEqual(set(scenes), set(range(1, 9)))
        stills = sp.scene_still_frames()
        self.assertEqual([s["scene"] for s in stills],
                         list(range(1, 9)))

    def test_proven_smooth_style_and_specs_measure(self):
        for key, spec in sp.CHARACTERS.items():
            self.assertEqual(spec["style_mode"], "smooth", key)
            m = measure(spec)
            self.assertEqual(m.style_mode, "smooth", key)
            self.assertGreater(m.height_m, 1.2, key)
        for spec in sp.BG_CAST:
            self.assertEqual(spec["style_mode"], "smooth")
            measure(spec)
        self.assertEqual(sp.CHARACTERS["hannibal"]["top_style"], "suit")
        self.assertEqual(sp.CHARACTERS["hannibal"]["bottom_style"],
                         "trousers")

    def test_framing_bands(self):
        for entry in sp.timeline():
            lo, hi = sp.FILL_BANDS[entry["shot_size"]]
            self.assertTrue(lo <= entry["fill"] <= hi, entry["index"])
            self.assertGreater(entry["camera_distance_m"], 0.3)


class BuilderStructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(HB, "build_scenes.py"), encoding="utf-8") as fh:
            cls.source = fh.read()
        cls.tree = ast.parse(cls.source)

    def test_camera_for_every_shot(self):
        for node in ast.walk(self.tree):
            if (isinstance(node, ast.Assign)
                    and getattr(node.targets[0], "id", "") == "CAMERAS"):
                keys = {k.value for k in node.value.keys}
                self.assertEqual(keys, set(range(1, len(sp.SHOTS) + 1)))
                return
        self.fail("CAMERAS dict not found")

    def test_gait_and_hands_locked(self):
        self.assertIn("GAIT_LOCKED = True", self.source)
        # Locked gait is the proven Trinity implementation.
        with open(os.path.join(
                ROOT, "production", "trinity_killer",
                "build_scenes.py"), encoding="utf-8") as fh:
            trinity = fh.read()

        def seg(src):
            return src[src.index("def gait_phase"):
                       src.index("def _rot_pb")]
        self.assertEqual(seg(self.source), seg(trinity))

    def test_smooth_asserted_and_no_board(self):
        self.assertIn('spec.get("style_mode") == "smooth"',
                      self.source)
        self.assertNotIn('"style_mode": "board"', self.source)
        self.assertNotIn("'style_mode': 'board'", self.source)

    def test_set_and_props_present(self):
        for token in ("build_dining", "CoveredDish", "DishDome",
                      "KnifePivot", "KitchenOpening", "Invitation",
                      "SaltCellar", "WineBottle", "GuestCoat",
                      "CandleKey", "ColdRim", "apply_walk",
                      "candle_flicker", "BUILD OK", "hannibal.blend",
                      "--preview", "--stills", "RENDER CHECK"
                      if False else "render_check"):
            self.assertIn(token, self.source, token)

    def test_readme_commands(self):
        with open(os.path.join(HB, "README.md"), encoding="utf-8") as fh:
            readme = fh.read()
        for token in ("production/hannibal/build_scenes.py",
                      "--preview --stills", "vo.wav", "loudnorm",
                      "19:00"):
            self.assertIn(token, readme, token)


if __name__ == "__main__":
    unittest.main()
