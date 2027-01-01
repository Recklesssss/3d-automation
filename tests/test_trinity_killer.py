"""Pure-Python tests for the Trinity Killer production package.

No bpy: validates shot_plan timing/coverage/continuity and that
build_scenes.py is structurally sound (AST: cameras for every
shot, defensive compositor, BUILD OK) since Blender is not
available on this machine.
"""

import ast
import re
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TK = os.path.join(ROOT, "production", "trinity_killer")
for path in (ROOT, TK):
    if path not in sys.path:
        sys.path.insert(0, path)

import shot_plan as sp  # noqa: E402
from character_factory.measurements import measure  # noqa: E402
from character_factory.wardrobe import wardrobe_for  # noqa: E402


class ShotPlanTests(unittest.TestCase):
    def test_plan_valid(self):
        self.assertEqual(sp.validate(), [])

    def test_vo_exact_scene_coverage_and_words(self):
        self.assertEqual(set(sp.VOICE_OVER), set(range(1, 9)))
        total = sum(sp.vo_word_count(s) for s in range(1, 9))
        self.assertEqual(total, 151)
        for scene in range(1, 9):
            words = sum(s["vo_words"] for s in sp.SHOTS
                        if s["scene"] == scene)
            self.assertEqual(words, sp.vo_word_count(scene))

    def test_runtime_and_pacing(self):
        runtime = sp.total_runtime_s()
        self.assertTrue(65 <= runtime <= 80, runtime)
        self.assertTrue(24 <= len(sp.SHOTS) <= 30)
        # New view at least every ~4.5 s; average ~2.6 s.
        durations = [sp.shot_duration_s(s) for s in sp.SHOTS]
        self.assertLessEqual(max(durations), 4.5)
        self.assertLess(sum(durations) / len(durations), 3.0)
        # Hook: first shot lands inside 2.5 s.
        self.assertLessEqual(durations[0], 2.5)

    def test_timeline_contiguous(self):
        timeline = sp.timeline()
        self.assertEqual(timeline[0]["start_frame"], 1)
        for prev, nxt in zip(timeline, timeline[1:]):
            self.assertEqual(nxt["start_frame"], prev["end_frame"] + 1)
        self.assertEqual(timeline[-1]["end_frame"],
                         round(sp.total_runtime_s() * sp.FPS))

    def test_lenses_and_transitions(self):
        self.assertTrue({s["lens_mm"] for s in sp.SHOTS}
                        <= set(sp.LENSES_MM))
        # Script-mandated lenses: 85 ECU open, 24 arcade wide,
        # 50 table conversation.
        self.assertEqual(sp.SHOTS[0]["lens_mm"], 85)
        self.assertEqual(sp.SHOTS[2]["lens_mm"], 24)
        self.assertTrue(all(s["transition"] for s in sp.SHOTS))
        self.assertIn("fade", sp.SHOTS[-1]["transition"])

    def test_character_specs_measure(self):
        for key, spec in sp.CHARACTERS.items():
            m = measure(spec)
            self.assertGreater(m.height_m, 0.8, key)
        for spec in sp.BG_CAST:
            measure(spec)
        # Continuity: same boy/Arthur identity across outfits.
        self.assertEqual(sp.CHARACTERS["boy_arcade"]["age_years"], 10)
        self.assertEqual(sp.CHARACTERS["boy_pajamas"]["age_years"], 10)
        self.assertEqual(
            sp.CHARACTERS["boy_arcade"]["colors"]["skin"],
            sp.CHARACTERS["boy_pajamas"]["colors"]["skin"])
        self.assertEqual(sp.CHARACTERS["arthur"]["accessory"], "glasses")

    def test_sets_separated(self):
        origins = sorted(sp.SET_ORIGINS.values())
        gaps = [b - a for a, b in zip(origins, origins[1:])]
        self.assertTrue(all(g >= 30 for g in gaps))


class BuilderStructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(TK, "build_scenes.py")) as f:
            cls.source = f.read()
        cls.tree = ast.parse(cls.source)

    def test_camera_for_every_shot(self):
        # CAMERAS dict literal keys must cover 1..len(SHOTS).
        for node in ast.walk(self.tree):
            if (isinstance(node, ast.Assign)
                    and getattr(node.targets[0], "id", "") == "CAMERAS"):
                keys = {k.value for k in node.value.keys}
                self.assertEqual(keys, set(range(1, len(sp.SHOTS) + 1)))
                return
        self.fail("CAMERAS dict not found")

    def test_builder_contract(self):
        self.assertIn("BUILD OK", self.source)
        self.assertIn("timeline_markers", self.source)
        self.assertIn("marker.camera", self.source)
        # Real character factory reuse, steps 01-11.
        self.assertIn("cf.STEP_FUNCTIONS", self.source)
        # Defensive compositor / view transform.
        self.assertIn("compositor glare skipped", self.source)
        # No sun light (sets must not light each other).
        self.assertNotIn('"SUN"', self.source)


class ScreenshotPolishTests(unittest.TestCase):
    """Bruk screenshot 2027-01-01: bone spikes, stiff arms,
    hood lumps, grey tee/shorts tab."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(TK, "build_scenes.py")) as f:
            cls.source = f.read()

    def test_armatures_and_helpers_hidden(self):
        # Every armature hidden at spawn + final sweep before save.
        self.assertIn("hide_helper(armature)", self.source)
        self.assertIn("hide_all_helpers()", self.source)
        self.assertIn('obj.type in ("ARMATURE", "EMPTY", "CAMERA", "LIGHT")',
                      self.source)
        self.assertIn("obj.hide_viewport = True", self.source)
        self.assertIn("obj.show_in_front = False", self.source)
        self.assertNotIn("show_in_front = True", self.source)
        # Sweep runs before the .blend is saved.
        self.assertLess(self.source.index("hide_all_helpers()"),
                        self.source.index("save_as_mainfile"))

    def test_stand_pose_elbow_bend_and_relaxed_hands(self):
        def const(name):
            m = re.search(rf"^{name} = ([0-9.]+)", self.source, re.M)
            self.assertIsNotNone(m, name)
            return float(m.group(1))
        elbow = const("POSE_ELBOW_BEND_DEG")
        hand = const("POSE_HAND_RELAX_DEG")
        self.assertTrue(8 <= elbow <= 20, elbow)   # slight, not play pose
        self.assertTrue(4 <= hand <= 15, hand)
        self.assertIn('"forearm.L", "X", -POSE_ELBOW_BEND_DEG', self.source)
        self.assertIn('"forearm.R", "X", -POSE_ELBOW_BEND_DEG', self.source)
        self.assertIn('"hand.L", "X", -POSE_HAND_RELAX_DEG', self.source)
        self.assertIn('"hand.R", "X", -POSE_HAND_RELAX_DEG', self.source)

    def test_hood_reduced_and_tee_shorts_overlap(self):
        m = measure(sp.CHARACTERS["boy_arcade"])
        w = wardrobe_for(m)
        outer = w.top.outer
        # Hood no longer wider than the head / tall neck lumps.
        self.assertLessEqual(outer.hood_half_width, m.head_width * 0.52)
        self.assertLessEqual(outer.hood_height, m.head_height * 0.36)
        # Inner tee hem overlaps shorts waistband top (no skin/grey
        # gap) yet stays above the hoodie hem.
        self.assertLess(w.top.inner.hem_z, w.bottom.waistband_top_z)
        self.assertGreater(w.bottom.waistband_top_z - w.top.inner.hem_z,
                           0.02)
        self.assertGreater(w.top.inner.hem_z, outer.hem_z)
        # Lower jacket opening wide enough that shorts front reads
        # connected to the legs, not a narrow grey tab.
        self.assertGreater(outer.opening_half_widths[0],
                           m.chest_width * 0.16)


class EmptyRenderFixTests(unittest.TestCase):
    """Bruk screenshot 2027-01-01: Render Result was an empty
    transparent checkerboard, Output Media Type=Video, Color=BW.
    Causes: hide_render on cameras/lights + unpinned render
    settings (+ a half-built compositor tree left enabled)."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(TK, "build_scenes.py")) as f:
            cls.source = f.read()
        cls.tree = ast.parse(cls.source)
        with open(os.path.join(TK, "README.md")) as f:
            cls.readme = f.read()

    def _func_source(self, name):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.FunctionDef) and node.name == name:
                return ast.get_source_segment(self.source, node)
        self.fail(f"{name} not found")

    def test_camera_light_never_hide_render(self):
        src = self._func_source("hide_helper")
        # CAMERA/LIGHT branch: hide_render=False, never True.
        cam_branch = src.split('if obj.type in ("CAMERA", "LIGHT"):')[1]
        cam_branch = cam_branch.split("else:")[0]
        self.assertIn("obj.hide_render = False", cam_branch)
        self.assertNotIn("obj.hide_render = True", cam_branch)
        # ARMATURE/EMPTY branch still hides in render.
        else_branch = src.split("else:")[1]
        self.assertIn("obj.hide_render = True", else_branch)
        # Viewport display hidden for all helpers.
        self.assertIn("obj.hide_viewport = True", src)
        # Nowhere else may hide_render=True be assigned to a
        # camera/light: only hide_helper's else-branch has it.
        self.assertEqual(self.source.count("hide_render = True"), 1)

    def test_render_settings_pinned(self):
        src = self._func_source("configure_render")
        self.assertIn("scene.frame_start = 1", src)
        self.assertIn("scene.frame_end = TOTAL_FRAMES", src)
        self.assertIn("scene.render.fps = sp.FPS", src)
        self.assertIn("scene.render.film_transparent = False", src)
        self.assertNotIn("film_transparent = True", self.source)
        self.assertIn('settings.file_format = "PNG"', src)
        self.assertIn('settings.color_mode = "RGB"', src)
        self.assertNotIn('"BW"', self.source)
        self.assertIn('settings.media_type = "IMAGE"', src)
        self.assertIn("scene.render.filepath = RENDER_FILEPATH", src)
        # Portable relative output next to the .blend.
        self.assertIn('RENDER_FILEPATH = "//frames/frame_"', self.source)
        self.assertIn("use_sequencer = False", src)

    def test_render_check_asserts_and_prints(self):
        src = self._func_source("render_check")
        self.assertIn("RENDER CHECK meshes=", src)
        self.assertIn("active_camera=", src)
        self.assertIn("lights_renderable=", src)
        self.assertIn("cameras_renderable=", src)
        self.assertIn("assert scene.camera is not None", src)
        self.assertIn("assert not scene.camera.hide_render", src)
        self.assertIn("assert lights_on", src)
        self.assertIn("assert not hidden_meshes", src)
        # Check runs after the sweep, before save.
        self.assertLess(self.source.index("hide_all_helpers()"),
                        self.source.index("render_check(scene)"))
        self.assertLess(self.source.index("render_check(scene)"),
                        self.source.index("save_as_mainfile"))

    def test_geometry_and_collections_forced_renderable(self):
        src = self._func_source("hide_all_helpers")
        self.assertIn("obj.hide_render = False", src)
        self.assertIn("coll.hide_render = False", src)
        self.assertIn("layer_coll.exclude = False", src)

    def test_compositor_failure_cannot_empty_render(self):
        # Glare failure -> passthrough; passthrough failure ->
        # compositing disabled. Never a half-built enabled tree.
        self.assertIn("_compositor(with_glare=False)", self.source)
        self.assertIn("use_compositing = False", self.source)

    def test_stills_flag_and_proof_frames(self):
        self.assertIn('"--stills", "--render-stills"', self.source)
        self.assertIn("STILL_FRAMES = (1,", self.source)
        src = self._func_source("render_stills")
        self.assertIn("bpy.ops.render.render(write_still=True)", src)
        self.assertIn("STILL frame", src)
        self.assertIn('"stills"', src)
        # Stills frame 2 is inside the arcade-wide shot (scene 2).
        timeline = sp.timeline()
        arcade = timeline[2]
        self.assertEqual(arcade["scene"], 2)
        self.assertTrue(arcade["start_frame"] <= arcade["start_frame"] + 30
                        <= arcade["end_frame"])

    def test_readme_produce_video_steps(self):
        for needle in ("git pull", "--stills", "RENDER CHECK",
                       "still_0001.png", "still_0172.png",
                       "Material Preview", "Ctrl+F12", "--render-anim",
                       "frame_%04d.png", "vo.wav", "libx264",
                       "yuv420p", "-c:a aac", "captions.srt",
                       "Troubleshooting"):
            self.assertIn(needle, self.readme)


if __name__ == "__main__":
    unittest.main()
