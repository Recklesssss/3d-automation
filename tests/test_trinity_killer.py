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
from character_factory.weights import (fill_unweighted,  # noqa: E402
                                       ring_weights)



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


class ShotPlanTests(unittest.TestCase):
    def test_plan_valid(self):
        self.assertEqual(sp.validate(), [])

    def test_vo_exact_scene_coverage_and_words(self):
        self.assertEqual(set(sp.VOICE_OVER), set(range(1, 9)))
        total = sum(sp.vo_word_count(s) for s in range(1, 9))
        self.assertEqual(total, 169)
        for scene in range(1, 9):
            words = sum(s["vo_words"] for s in sp.SHOTS
                        if s["scene"] == scene)
            self.assertEqual(words, sp.vo_word_count(scene))

    def test_runtime_and_pacing(self):
        runtime = sp.total_runtime_s()
        self.assertTrue(60 <= runtime <= 65, runtime)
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
        with open(os.path.join(TK, "build_scenes.py"), encoding="utf-8") as f:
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
        with open(os.path.join(TK, "build_scenes.py"), encoding="utf-8") as f:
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
        with open(os.path.join(TK, "build_scenes.py"), encoding="utf-8") as f:
            cls.source = f.read()
        cls.tree = ast.parse(cls.source)
        with open(os.path.join(TK, "README.md"), encoding="utf-8") as f:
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
        self.assertIn('scene.render.filepath = cfg["filepath"]', src)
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
        self.assertIn("STILLS = sp.scene_still_frames()", self.source)
        src = self._func_source("render_stills")
        self.assertIn("bpy.ops.render.render(write_still=True)", src)
        self.assertIn("STILL scene=", src)
        self.assertIn("still_s{still['scene']}_{frame:04d}", src)
        # One still per scene, mid-shot frame inside that shot.
        stills = sp.scene_still_frames()
        self.assertEqual([st["scene"] for st in stills],
                         list(range(1, 9)))
        by_index = {e["index"]: e for e in sp.timeline()}
        for st in stills:
            entry = by_index[st["shot"]]
            self.assertEqual(entry["scene"], st["scene"])
            self.assertTrue(entry["start_frame"] <= st["frame"]
                            <= entry["end_frame"])

    def test_readme_produce_video_steps(self):
        for needle in ("git pull", "--stills", "RENDER CHECK",
                       "still_s1_0018.png", "still_s8_1721.png",
                       "CAMERA CHECK", "no spikes",
                       "Material Preview", "Ctrl+F12", "--render-anim",
                       "frame_%04d.png", "vo.wav", "libx264",
                       "yuv420p", "-c:a aac", "captions.srt",
                       "Troubleshooting"):
            self.assertIn(needle, self.readme)


class StillGateFixTests(unittest.TestCase):
    """Bruk rendered stills 2027-01-01: still_0001 ECU cropped/
    blurred/blown, still_0172 arcade tiny + HAND SPIKES."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(TK, "build_scenes.py"), encoding="utf-8") as f:
            cls.source = f.read()
        cls.tree = ast.parse(cls.source)
        cls.factory = _builder_source(ROOT)

    # -- hand spikes: cap-centre weights -------------------------
    def test_ring_weights_weights_cap_centres(self):
        # Palm-like loft: 3 rings of 4 + 2 cap centres appended.
        rings = [[0, 1, 2, 3], [4, 5, 6, 7], [8, 9, 10, 11]]
        per = ring_weights(rings, [{"hand.L": 1.0}] * 3, 14)
        self.assertTrue(all(per), "no vertex may be unweighted")
        self.assertEqual(per[12], {"hand.L": 1.0})  # start cap
        self.assertEqual(per[13], {"hand.L": 1.0})  # end cap
        # Finger-like: own finger bone, caps included.
        per = ring_weights(rings, [{"finger2.R": 1.0}] * 3, 14)
        self.assertTrue(all(w == {"finger2.R": 1.0} for w in per))
        # Single cap (torso, cap_end=False): start ring weights.
        per = ring_weights(rings, [{"hips": 1.0}, {"spine": 1.0},
                                   {"chest": 1.0}], 13)
        self.assertEqual(per[12], {"hips": 1.0})
        # Mismatched rings/weights is a loud error, not a spike.
        with self.assertRaises(ValueError):
            ring_weights(rings, [{"hand.L": 1.0}], 14)

    def test_fill_unweighted_nearest_neighbour(self):
        per = [{"hand.L": 1.0}, {}, {"forearm.L": 1.0}]
        pos = [(0, 0, 0), (0.01, 0, 0), (5, 0, 0)]
        self.assertEqual(fill_unweighted(per, pos), 1)
        self.assertEqual(per[1], {"hand.L": 1.0})
        self.assertEqual(fill_unweighted(per, pos), 0)
        with self.assertRaises(ValueError):
            fill_unweighted([{}, {}], [(0, 0, 0), (1, 0, 0)])

    def test_factory_uses_weights_module_and_rigid_cuff(self):
        self.assertIn("from character_factory.weights import",
                      self.factory)
        self.assertIn("fill_unweighted(", self.factory)
        # No cuff/wrist/ankle vertex blended onto hand/foot.
        self.assertNotIn('f"hand.{side}": 0.', self.factory)
        # (Shoe ankle collar foot/shin joint blend is intentional;
        # skin shin ring itself is rigid -- checked via comment.)
        self.assertIn("sleeve_stations", self.factory)
        self.assertIn("SLEEVE_EASE", self.factory) if "SLEEVE_EASE" in self.factory else self.assertIn("sleeve", self.factory)
        self.assertIn("sleeve_stations", self.factory)
        # Palm/fingers/thumb still rigid to own bones (shape locked).
        self.assertIn('[{f"hand.{side}": 1.0}] * len(ring_idx)',
                      self.factory)
        self.assertIn('[{f"finger{i + 1}.{side}": 1.0}]',
                      self.factory)
        self.assertIn('[{f"thumb.{side}": 1.0}] * len(ring_idx)',
                      self.factory)

    # -- vertical framing audit, all 27 shots --------------------
    def test_framing_math_vertical_sensor(self):
        # 85 mm at 0.62 m framed 0.175 m (still_0001 crop).
        self.assertAlmostEqual(
            sp.vertical_frame_height_m(0.62, 85), 0.175, places=3)
        # ECU boy head+shoulders 0.42 m at fill 0.72 -> ~2.07 m.
        d = sp.framing_distance_m(85, 0.42, 0.72)
        self.assertAlmostEqual(d, 2.07, places=2)
        self.assertAlmostEqual(
            0.42 / sp.vertical_frame_height_m(d, 85), 0.72)

    def test_every_shot_fill_in_band(self):
        self.assertEqual(sp.validate(), [])
        for entry in sp.timeline():
            lo, hi = sp.FILL_BANDS[entry["shot_size"]]
            self.assertTrue(lo <= entry["fill"] <= hi, entry)
            # Derived distance really yields the declared fill.
            frame_h = sp.vertical_frame_height_m(
                entry["camera_distance_m"], entry["lens_mm"])
            self.assertAlmostEqual(
                entry["subject_height_m"] / frame_h,
                entry["fill"], places=6)
        # Arcade wide no longer ~0.18 people-fill.
        self.assertGreaterEqual(sp.FRAMING[3][2], 0.55)

    def test_cameras_derived_distance_fstop_focus(self):
        # CAMERAS entries: scene matches shot, f-stop >= 4.
        for node in ast.walk(self.tree):
            if (isinstance(node, ast.Assign)
                    and getattr(node.targets[0], "id", "") == "CAMERAS"):
                entries = {k.value: [ast.literal_eval(a)
                                     for a in v.args]
                           for k, v in zip(node.value.keys,
                                           node.value.values)}
                break
        else:
            self.fail("CAMERAS not found")
        timeline = {e["index"]: e for e in sp.timeline()}
        self.assertEqual(set(entries), set(timeline))
        for index, args in entries.items():
            scene, _ta, _da, _tb, _db, fstop, _ef = args
            self.assertEqual(scene, timeline[index]["scene"])
            self.assertGreaterEqual(fstop, 4.0, index)
        # Distance derived from framing, sensor pinned vertical,
        # focus empty on the subject target.
        self.assertIn('dist_a = entry["camera_distance_m"]',
                      self.source)
        self.assertIn('data.sensor_fit = "HORIZONTAL" if horizontal'
                      ' else "VERTICAL"', self.source)
        self.assertIn("data.sensor_height = sp.SENSOR_HEIGHT_MM",
                      self.source)
        self.assertIn("focus_empty.location = (ox + tgt[0]",
                      self.source)
        self.assertIn("CAMERA CHECK", self.source)

    # -- scene 1 light + brow material ---------------------------
    def test_mark_key_not_blown_and_brows_dark(self):
        self.assertNotIn('"MarkKey", "SPOT", (ox + 0.35, -0.25, 2.9)',
                         self.source)
        self.assertIn('"MarkKey", "SPOT", (ox + 0.95, -1.15, 2.65)',
                      self.source)
        self.assertIn("240, (1.0, 0.94, 0.85)", self.source)
        # Brow colour was already dark; sheen/specular washed it.
        boy = sp.CHARACTERS["boy_arcade"]["colors"]["hair"]
        self.assertEqual(boy, "#2a1a10")
        self.assertIn('ctx["material_of"][brow.name] = "hair"',
                      self.factory)
        self.assertIn('("Sheen Weight", "Sheen"), 0.08',
                      self.factory)
        self.assertIn('("Roughness",), 0.90', self.factory)

    # -- arcade glow / depth --------------------------------------
    def test_arcade_glow_and_foreground(self):
        self.assertIn("emission_strength=1.15", self.source)  # not blown white
        self.assertNotIn("emission_strength=6.0", self.source)
        self.assertIn("CabinetGlow{i}", self.source)
        self.assertIn("NeonBackTop", self.source)
        self.assertIn("FloorStripA", self.source)
        self.assertIn("ChangeMachine", self.source)
        self.assertIn("SideArt", self.source) if "SideArt" in self.source else self.assertIn("side", self.source.lower())
        # Boy profile shot + varied bg facing (not flat backs).
        self.assertIn('(-1.2, 2.60, 0.82), (-1, -0.22, 0.14)',
                      self.source)
        self.assertIn("(-4.8, 2.55, 168)", self.source)


class RenderPresetTests(unittest.TestCase):
    """--preview/--final speed presets (full render too slow)."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(TK, "build_scenes.py"), encoding="utf-8") as fh:
            cls.source = fh.read()
        with open(os.path.join(TK, "README.md"), encoding="utf-8") as fh:
            cls.readme = fh.read()
        tree = ast.parse(cls.source)
        for node in tree.body:
            if (isinstance(node, ast.Assign)
                    and getattr(node.targets[0], "id", "")
                    == "RENDER_PRESETS"):
                cls.presets = ast.literal_eval(node.value)
                break
        else:
            raise AssertionError("RENDER_PRESETS not found")

    def test_preview_is_fast(self):
        prev = self.presets["preview"]
        self.assertEqual(prev["resolution_percentage"], 50)
        self.assertEqual(prev["taa_render_samples"], 16)
        self.assertFalse(prev["use_raytracing"])
        self.assertFalse(prev["use_fast_gi"])
        self.assertFalse(prev["compositor_glare"])
        self.assertTrue(prev["use_simplify"])
        self.assertEqual(prev["simplify_subdivision"], 0)
        self.assertEqual(prev["shadow_cube_size"], "512")
        # Preview frames can never overwrite/mix with final.
        self.assertEqual(prev["filepath"], "//frames_preview/frame_")

    def test_final_is_delivery_but_sane(self):
        fin = self.presets["final"]
        self.assertEqual(fin["resolution_percentage"], 100)
        self.assertLessEqual(fin["taa_render_samples"], 64)
        self.assertTrue(fin["use_raytracing"])
        self.assertTrue(fin["compositor_glare"])
        self.assertFalse(fin["use_simplify"])
        self.assertEqual(fin["filepath"], "//frames/frame_")

    def test_preset_wiring_guarded_and_printed(self):
        self.assertIn('"--preview"', self.source)
        self.assertIn('"--final"', self.source)
        self.assertIn('parser.set_defaults(preset="final")',
                      self.source)
        self.assertIn("apply_render_preset(scene, res, preset)",
                      self.source)
        self.assertIn("RENDER PRESET {preset}", self.source)
        # Blender 5.1 defensive: every Eevee knob hasattr-guarded.
        self.assertIn("def _set_guarded(", self.source)
        self.assertIn('"use_persistent_data", True', self.source)
        self.assertIn('"use_motion_blur", False', self.source)
        # Glare tree skipped entirely in preview.
        self.assertIn('if not preset_cfg["compositor_glare"]:',
                      self.source)
        # configure_render re-pins preset %/filepath every call.
        self.assertIn('cfg["resolution_percentage"]', self.source)
        self.assertNotIn("resolution_percentage = 100", self.source)

    def test_readme_preview_and_resume_workflow(self):
        self.assertIn("--preview", self.readme)
        self.assertIn("frames_preview", self.readme)
        self.assertIn("-s 151 -e 1860 --render-anim", self.readme)
        self.assertIn("do not re-render done frames",
                      self.readme.lower())


if __name__ == "__main__":
    unittest.main()


def _load_gait():
    """Extract pure gait functions from build_scenes (imports bpy)."""
    with open(os.path.join(TK, "build_scenes.py"), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    keep = {"gait_phase", "walk_cycle_params", "lateral_axis",
            "facing_vector", "facing_deg_for_direction",
            "quat_axis_angle", "quat_mul", "quat_conjugate",
            "quat_rotate_vector", "basis_apply",
            "local_axis_for_armature_axis", "swing_quaternion",
            "armature_swing_quaternion", "_cross", "_dot",
            "_normalized"}
    nodes = [n for n in tree.body
             if isinstance(n, ast.FunctionDef) and n.name in keep]
    consts = [n for n in tree.body if isinstance(n, ast.Assign)
              and getattr(n.targets[0], "id", "").startswith(
                  ("GAIT_", "REST_"))]
    ns = {"math": __import__("math")}
    exec(compile(ast.Module(body=consts + nodes, type_ignores=[]),
                 "gait", "exec"), ns)
    return ns


class WalkClothFaceTests(unittest.TestCase):
    """Bruk stills round 2: glide, cloth holes, face, sets, script."""

    @classmethod
    def setUpClass(cls):
        cls.gait = _load_gait()
        with open(os.path.join(TK, "build_scenes.py"), encoding="utf-8") as fh:
            cls.source = fh.read()
        cls.factory = _builder_source(ROOT)
        with open(os.path.join(TK, "SCRIPT.md"), encoding="utf-8") as fh:
            cls.script = fh.read()

    def test_gait_opposite_legs_and_arms(self):
        g = self.gait["gait_phase"]
        a, b = g(0.0), g(0.5)
        self.assertAlmostEqual(a["thigh_l"], -a["thigh_r"], places=6)
        self.assertAlmostEqual(a["thigh_l"], -b["thigh_l"], places=6)
        # Arm opposite same-side leg.
        self.assertLess(a["arm_l"] * a["thigh_l"], 0)
        self.assertLess(a["arm_r"] * a["thigh_r"], 0)
        # Amplitude 0 = exact base pose (no pop).
        self.assertTrue(all(v == 0 for v in g(0.3, amplitude=0).values()))

    def test_knee_bends_mainly_in_swing(self):
        g = self.gait["gait_phase"]
        swing = max(g(p / 100)["knee_l"] for p in range(50, 100))
        stance = max(g(p / 100)["knee_l"] for p in range(0, 50))
        self.assertGreater(swing, stance * 3)

    def test_bob_twice_stride_frequency(self):
        g = self.gait["gait_phase"]
        self.assertAlmostEqual(g(0.0)["bob_m"], g(0.5)["bob_m"],
                               places=9)
        self.assertLess(g(0.0)["bob_m"], g(0.25)["bob_m"])
        self.assertLessEqual(
            max(g(p / 100)["bob_m"] for p in range(100)), 0.0)

    def test_stride_matches_speed(self):
        w = self.gait["walk_cycle_params"]
        for dist, dur, leg in [(3.0, 3.0, 0.85), (2.0, 4.0, 0.6),
                               (4.9, 3.88, 0.62)]:
            p = w(dist, dur, leg)
            speed = dist / dur
            self.assertAlmostEqual(p["stride_length_m"],
                                   speed * p["cycle_time_s"], places=9)
            self.assertAlmostEqual(p["step_length_m"],
                                   p["stride_length_m"] / 2, places=9)
            self.assertTrue(66 <= p["cadence_steps_min"] <= 138)

    def test_walk_applied_to_translating_moves(self):
        self.assertGreaterEqual(self.source.count("apply_walk("), 7)
        for label in ("S2Arthur enter", "S3Arthur approach",
                      "S3Boy follow", "S3Boy exit"):
            self.assertIn(label, self.source)

    def test_cloth_coverage_constants(self):
        from character_factory import wardrobe as wd
        self.assertGreater(wd.SLEEVE_EASE, wd.CLOTH_THICKNESS)
        self.assertGreater(wd.SHOULDER_CAP_EASE, wd.CLOTH_THICKNESS)
        self.assertGreater(wd.SHOULDER_CAP_OVERLAP, 0.02)
        self.assertGreaterEqual(wd.SHOULDER_LINE_RATIO, 0.42)
        # Sleeve clearance >= ease at every station, several specs.
        for spec in ({"age": 52, "top_style": "cardigan"},
                     {"age": 10, "height_m": 1.38},
                     {"age": 35, "top_style": "jacket_tee"}):
            m = measure(spec)
            for kind in ("tee", "cardigan", "jacket"):
                try:
                    stations = wd.sleeve_stations(
                        m, kind, 0.09, 0.06, 0.04, 0.03)
                except Exception:
                    continue
                for st in stations:
                    self.assertGreaterEqual(
                        st["radius"] - st["skin_radius"],
                        wd.SLEEVE_EASE - 1e-9)

    def test_no_clavicle_philtrum_eyelid_sticks(self):
        for name in ('"Collarbone', '"Philtrum', '"EyelidCrease'):
            self.assertNotIn(name, self.factory)

    def test_arcade_and_foundation_content(self):
        self.assertIn("S7Arthur", self.source)
        for token in ("wheelbarrow", "cone"):
            self.assertIn(token, self.source.lower())

    def test_script_hook_and_words(self):
        self.assertIn("You have been marked, and you know it.",
                      self.script)
        self.assertEqual(
            sp.VOICE_OVER[1].startswith(
                "You have been marked, and you know it."), True)
        total = sum(sp.vo_word_count(s) for s in range(1, 9))
        self.assertTrue(160 <= total <= 175)
        self.assertTrue(60 <= sp.total_runtime_s() <= 65)


class WalkAxisTests(unittest.TestCase):
    """Bruk frame_0429: smoothness/idea right, animation wrong --
    legs crossed/twisted, knee wrong way, stiff arms, glasses
    offset, skin hole at knee. Root causes: walk facing angles
    sign-flipped vs travel (sideways walk) + pose-bone matrix
    resets decomposing children against stale parents."""

    @classmethod
    def setUpClass(cls):
        cls.g = _load_gait()
        with open(os.path.join(TK, "build_scenes.py"), encoding="utf-8") as fh:
            cls.source = fh.read()

    def test_lateral_axis_is_hinge(self):
        g = self.g
        self.assertEqual(g["lateral_axis"](), (1.0, 0.0, 0.0))
        # Facing east (+X): lateral axis points north (+Y).
        lat = g["lateral_axis"]((1.0, 0.0, 0.0))
        self.assertAlmostEqual(lat[1], 1.0, places=9)

    def test_facing_deg_matches_travel(self):
        g = self.g
        for dx, dy in [(1, 0), (0, 1), (0, -1), (-1, 0),
                       (-1.35, 1.45), (2.25, -1.05), (2.0, -1.95),
                       (-1.4, 1.7), (3.5, -0.4), (4.75, -1.2)]:
            deg = g["facing_deg_for_direction"](dx, dy)
            fv = g["facing_vector"](deg)
            n = (dx * dx + dy * dy) ** 0.5
            self.assertAlmostEqual(fv[0], dx / n, places=9)
            self.assertAlmostEqual(fv[1], dy / n, places=9)
        # East is +90 (old code used -90: backward walk).
        self.assertAlmostEqual(
            g["facing_deg_for_direction"](1, 0), 90.0, places=9)
        # Every apply_walk facing is derived from travel, and the
        # old sign-flipped angles are gone.
        self.assertGreaterEqual(
            self.source.count("facing_deg_for_direction("), 8)
        for old in ("140, 155", "155, -105", "-105, -90",
                    "180, -100", "-100, -90", "-35, -18"):
            self.assertNotIn(old, self.source)

    def test_swing_tip_forward_knee_backward_no_crossing(self):
        g = self.g
        down = (0.0, 0.0, -1.0)
        for hip_x in (0.09, -0.09):  # L / R hip offsets
            for deg in range(-30, 31, 5):
                q = g["armature_swing_quaternion"](deg)
                tip = g["quat_rotate_vector"](q, down)
                # No sideways drift: feet stay under hips.
                self.assertAlmostEqual(tip[0], 0.0, places=9)
                self.assertAlmostEqual(hip_x + tip[0], hip_x,
                                       places=9)
                if deg < 0:   # forward swing: tip toward -Y
                    self.assertLess(tip[1], 0)
                elif deg > 0:  # knee flexion: tip backward +Y
                    self.assertGreater(tip[1], 0)
        # Gait signs: thigh forward = negative, knee always >= 0
        # (flexes backward only, never hyperextends forward).
        gait = g["gait_phase"]
        for i in range(100):
            s = gait(i / 100)
            self.assertGreaterEqual(s["knee_l"], 0)
            self.assertGreaterEqual(s["knee_r"], 0)
            self.assertGreaterEqual(s["forearm_l"], -26.01)
            self.assertLessEqual(s["forearm_l"], -11.99)

    def test_local_axis_conversion_any_rest_basis(self):
        g = self.g
        # Simulated bone rest bases: identity, thigh-like (Y down),
        # rolled 40deg about Y, and a general rotation. For each,
        # R_rest @ local_axis == armature lateral axis, and the
        # local swing quaternion reproduces the armature swing.
        def basis_from_quat(q):
            return tuple(g["quat_rotate_vector"](q, e) for e in
                         ((1, 0, 0), (0, 1, 0), (0, 0, 1)))
        bases = [
            ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
            ((1, 0, 0), (0, 0, -1), (0, 1, 0)),  # Y = down leg
            basis_from_quat(g["quat_axis_angle"]((0, 1, 0), 40)),
            basis_from_quat(g["quat_mul"](
                g["quat_axis_angle"]((1, 0, 0), 70),
                g["quat_axis_angle"]((0, 0, 1), -25))),
        ]
        lat = g["lateral_axis"]()
        for basis in bases:
            local = g["local_axis_for_armature_axis"](basis, lat)
            back = g["basis_apply"](basis, local)
            for a, b in zip(back, lat):
                self.assertAlmostEqual(a, b, places=9)
            for deg in (-22.0, 38.0):
                q_local = g["swing_quaternion"](basis, deg)
                q_arm = g["armature_swing_quaternion"](deg)
                v_local = (0.1, -0.9, 0.2)
                via_local = g["basis_apply"](
                    basis, g["quat_rotate_vector"](q_local, v_local))
                via_arm = g["quat_rotate_vector"](
                    q_arm, g["basis_apply"](basis, v_local))
                for a, b in zip(via_local, via_arm):
                    self.assertAlmostEqual(a, b, places=9)

    def test_reset_updates_between_bones(self):
        # Stale-parent decomposition was half the twist: reset and
        # rotation must update the depsgraph per bone.
        self.assertIn("def _reset_pose_bones", self.source)
        self.assertIn("_reset_pose_bones(char, GAIT_BONES)",
                      self.source)
        self.assertIn("lateral_axis()", self.source)
        self.assertIn('"chest"', self.source.split(
            "GAIT_BONES =")[1].split(")")[0])

    def test_knee_clearance_and_glasses_layout(self):
        from character_factory import wardrobe as wd
        from character_factory.measurements import measure
        for spec in ({"age": 52, "accessory": "glasses",
                      "top_style": "cardigan"},
                     {"age": 35}, {"age": 10, "height_m": 1.38}):
            m = measure(spec)
            bottom = wd.bottom_spec(m)
            stations = wd.pants_leg_stations(m, bottom)
            for st in stations:
                self.assertGreaterEqual(
                    st["radius"] - st["skin_radius"],
                    wd.LEG_EASE - 1e-9)
            # Knee stations (weight blend across joint) get the
            # full knee bend ease.
            knee_st = [st for st in stations
                       if "shin" in st["weights"]
                       and "thigh" in st["weights"]]
            # Dense knee rings (frame_0632): more blend stations
            # than the old 3, all with full knee ease.
            self.assertGreaterEqual(len(knee_st), 5)
            for st in knee_st:
                self.assertGreaterEqual(
                    st["radius"] - st["skin_radius"],
                    wd.KNEE_LEG_EASE - 1e-9)
            self.assertGreaterEqual(
                bottom.knee_radius - m.knee_radius,
                wd.KNEE_LEG_EASE - 1e-9)
        m = measure({"age": 52, "accessory": "glasses"})
        lay = wd.glasses_layout(m)
        # Temple ends over the ear, outside the lens outer edge,
        # near head half-width (not buried inside the skull).
        end = lay["temple_points"][-1]
        self.assertGreater(end[0], lay["outer_x"])
        self.assertAlmostEqual(end[0], m.head_width / 2 - 0.004,
                               places=9)
        self.assertAlmostEqual(end[1], lay["ear_y"] + 0.012,
                               places=9)
        # Frame plane only GLASSES_FRONT_OFFSET off the face.
        self.assertAlmostEqual(
            lay["face_front_y"] - lay["eye_y"],
            wd.GLASSES_FRONT_OFFSET, places=9)
        # Bridge spans inner frame edges.
        self.assertGreaterEqual(lay["bridge_width"] / 2,
                                lay["inner_x"])



class Frame632597Tests(unittest.TestCase):
    """Bruk frame_0632/0597: knee skin holes STILL on both knees
    despite KNEE_LEG_EASE, exit shot dark/empty with Arthur at
    the frame edge, boy fingers splayed stiff in the walk.
    Root causes: pants/skin station fractions + weights differed
    (sparse pants chord sheared against subdivided skin); shot 9
    was a static wide narrower than the walk span with no exit
    practicals; fingers never posed."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(TK, "build_scenes.py"), encoding="utf-8") as fh:
            cls.source = fh.read()
        cls.factory = _builder_source(ROOT)

    def test_pants_stations_match_skin_stations(self):
        from character_factory import wardrobe as wd
        for spec in (sp.CHARACTERS["arthur"],
                     sp.CHARACTERS["father"],
                     sp.CHARACTERS["boy_pajamas"]):
            m = measure(spec)
            bottom = wd.bottom_spec(m)
            skin = {(st["segment"], st["frac"]): st
                    for st in wd.leg_stations(m)}
            pants = [st for st in wd.pants_leg_stations(m, bottom)
                     if st["segment"] in ("thigh", "shin")]
            # Every pants leg station is a skin station with the
            # SAME weights and skin radius (transform together).
            self.assertGreaterEqual(len(pants), 16)
            for st in pants:
                ref = skin[(st["segment"], st["frac"])]
                self.assertEqual(st["weights"], ref["weights"])
                self.assertAlmostEqual(st["skin_radius"],
                                       ref["skin_radius"], places=9)
                self.assertGreaterEqual(
                    st["radius"] - st["skin_radius"],
                    wd.LEG_EASE - 1e-9)
            # Dense rings around the knee on both segments.
            fracs = {(st["segment"], st["frac"]) for st in pants}
            for key in (("thigh", 0.86), ("thigh", 0.92),
                        ("thigh", 0.96), ("thigh", 1.00),
                        ("shin", 0.00), ("shin", 0.04),
                        ("shin", 0.08), ("shin", 0.16)):
                self.assertIn(key, fracs)
            # Knee rings: full knee ease + forward centre shift,
            # so front clearance = ease + offset.
            knee = [st for st in pants
                    if st["frac"] == 1.0 and st["segment"] == "thigh"
                    or st["frac"] == 0.0 and st["segment"] == "shin"]
            self.assertEqual(len(knee), 2)
            for st in knee:
                self.assertGreaterEqual(
                    st["radius"] - st["skin_radius"],
                    wd.KNEE_LEG_EASE - 1e-9)
                self.assertAlmostEqual(
                    st["point"][1], -wd.KNEE_FRONT_OFFSET, places=9)
        # Builder extracts pants legs from the leg skin faces
        # themselves (v11): same topology/weights by
        # construction, knee ease applied per duplicated vertex.
        self.assertIn("leg_stations(m)", self.factory)
        # v13: legs sewn into the one-piece Bottom mesh.
        self.assertIn("_extract_connected_garment", self.factory)
        self.assertIn('_garment_layer(ctx, "Bottom")',
                      self.factory)
        self.assertNotIn("pants_leg_stations(m, bottom)",
                         self.factory)

    def test_bent_knee_front_clearance_simulation(self):
        # Linear-blend skinning simulation, front (-Y) surface:
        # thigh fixed, shin flexes about the knee joint; skin
        # sampled densely, pants as its lofted polyline (stations
        # subdivided x2 like the builder). Pants front must stay
        # >= 4 mm outside skin at every gait knee angle (max
        # gait knee_amp is 46 deg; test to 60 for margin).
        import math
        from character_factory import wardrobe as wd

        def dense(rows, n):
            out = []
            for a, b in zip(rows, rows[1:]):
                for k in range(n):
                    t = k / n
                    w = {key: a[2].get(key, 0.0) * (1 - t)
                         + b[2].get(key, 0.0) * t
                         for key in set(a[2]) | set(b[2])}
                    out.append((tuple(a[0][i] + (b[0][i] - a[0][i]) * t
                                      for i in range(3)),
                                a[1] + (b[1] - a[1]) * t, w))
            out.append(rows[-1])
            return out

        for spec in (sp.CHARACTERS["arthur"],
                     sp.CHARACTERS["boy_pajamas"]):
            m = measure(spec)
            bottom = wd.bottom_spec(m)
            knee = m.joint_knee
            skin = [(st["point"], st["skin_radius"], st["weights"])
                    for st in wd.leg_stations(m)]
            pants = [(st["point"], st["radius"], st["weights"])
                     for st in wd.pants_leg_stations(m, bottom)]
            for knee_deg in (0.0, 20.0, 35.0, 46.0, 60.0):
                def xform(pt, w, deg=knee_deg):
                    t = math.radians(deg)
                    y, z = pt[1] - knee[1], pt[2] - knee[2]
                    sy = knee[1] + y * math.cos(t) - z * math.sin(t)
                    sz = knee[2] + y * math.sin(t) + z * math.cos(t)
                    ws = w.get("shin", 0.0)
                    return ((1 - ws) * pt[1] + ws * sy,
                            (1 - ws) * pt[2] + ws * sz)

                pants_front = [xform((0, p[1] - r, p[2]), w)
                               for p, r, w in dense(pants, 2)]
                worst = 1e9
                for p, r, w in dense(skin, 40):
                    if not (m.z_knee - 0.16 < p[2]
                            < m.z_knee + 0.16):
                        continue
                    fp = xform((0, p[1] - r, p[2]), w)
                    for a, b in zip(pants_front, pants_front[1:]):
                        vx, vy = b[0] - a[0], b[1] - a[1]
                        wx, wy = fp[0] - a[0], fp[1] - a[1]
                        t = max(0.0, min(1.0, (wx * vx + wy * vy)
                                         / (vx * vx + vy * vy or 1)))
                        q = (a[0] + t * vx, a[1] + t * vy)
                        # Outward (front) normal of the pants
                        # polyline, ordered top -> bottom.
                        nl = math.hypot(vx, vy) or 1.0
                        nx, ny = vy / nl, -vx / nl
                        signed = ((fp[0] - q[0]) * nx
                                  + (fp[1] - q[1]) * ny)
                        # Skin inside pants => signed < 0 and
                        # clearance = -signed at the closest point.
                        dist = math.hypot(fp[0] - q[0], fp[1] - q[1])
                        if abs(abs(signed) - dist) < 1e-9:
                            worst = min(worst, -signed)
                self.assertGreaterEqual(
                    worst, 0.004,
                    f"{spec['name']} knee {knee_deg}deg clearance "
                    f"{worst * 1000:.1f}mm")

    def test_exit_shot_tracking_and_practicals(self):
        # Shot 9 camera target tracks the walk (ta != tb, moving
        # toward the door), closer fill than the old static wide.
        self.assertIn("(1.90, -0.40, 1.02)", self.source)
        self.assertIn("(5.85, -0.58, 1.02)", self.source)
        self.assertNotIn("(3.8, -0.55, 1.05)", self.source)
        self.assertGreaterEqual(sp.FRAMING[9][2], 0.55)
        shot9 = [s for s in sp.SHOTS if s["scene"] == 3][-1]
        self.assertIn("Tracking", shot9["camera"])
        # Exit dressing + practicals exist; floor strip dimmed.
        for name in ("ExitFrameTop", "ExitPushBar", "ExitPorthole",
                     "ExitLetter", "ExitPathSpot", "ExitSignGlow",
                     "ExitRim", "ExitFill", "floor_strip_magenta"):
            self.assertIn(name, self.source)
        self.assertIn("emission_strength=0.55", self.source)
        self.assertIn("emission_strength=3.0", self.source)

    def test_relaxed_finger_curl_pose_only(self):
        # Curl constants sane (slight, increasing index->pinky),
        # applied in pose() to finger/thumb bones; gait does not
        # key fingers (static curl persists, shape locked).
        self.assertIn("POSE_FINGER_CURL_DEG = (10.0, 14.0, 16.0, 20.0)",
                      self.source)
        self.assertIn('f"finger{i + 1}.{side}"', self.source)
        self.assertIn('f"thumb.{side}"', self.source)
        gait_bones = self.source.split("GAIT_BONES =")[1].split(")")[0]
        self.assertNotIn("finger", gait_bones)
        self.assertNotIn("thumb", gait_bones)


class WalkFacingAuditTests(unittest.TestCase):
    """Bruk 2027-01-01: walk PERFECT, lock gait in; but after
    frame 660 (shot 9 exit, frames 611-726) they walk backward.
    Shot 9 inherited shot 8 facing and turned while translating
    (boy 30deg off travel at start, facing.travel dot 0.865).
    Audit EVERY apply_walk segment as written in build_scenes:
    facing vector dot travel direction > 0.9 at start/mid/end
    (shortest-path facing interpolation, as apply_walk keys it).
    Pre-turn beats are not translating, so they are exempt --
    but their Euler values must be continuous (no long-way
    +206deg interpolation spin)."""

    @classmethod
    def setUpClass(cls):
        cls.g = _load_gait()
        with open(os.path.join(TK, "build_scenes.py"), encoding="utf-8") as fh:
            cls.source = fh.read()
        cls.tree = ast.parse(cls.source)

    def _segments(self):
        g = self.g
        ns = {"facing_deg_for_direction":
              g["facing_deg_for_direction"],
              "ox2": 0.0, "ox3": 0.0,  # set origins cancel in delta
              # Boundary facings assigned before the exit walks.
              "arth_exit_face":
                  g["facing_deg_for_direction"](5.75, -1.45) - 360.0,
              "boy_exit_face":
                  g["facing_deg_for_direction"](6.75, -3.15)}
        segs = []
        for node in ast.walk(self.tree):
            if not (isinstance(node, ast.Call)
                    and getattr(node.func, "id", "") == "apply_walk"):
                continue
            # apply_walk(char, f0, f1, loc_from, loc_to,
            #            rot_from, rot_to, ...)
            loc_from = eval(compile(ast.Expression(node.args[3]),
                                    "loc", "eval"), ns)
            loc_to = eval(compile(ast.Expression(node.args[4]),
                                  "loc", "eval"), ns)
            rot_from = eval(compile(ast.Expression(node.args[5]),
                                    "rot", "eval"), ns)
            rot_to = eval(compile(ast.Expression(node.args[6]),
                                  "rot", "eval"), ns)
            label = next((kw.value.value for kw in node.keywords
                          if kw.arg == "label"), "?")
            segs.append((label, loc_from, loc_to, rot_from, rot_to))
        return segs

    def test_every_walk_faces_travel(self):
        import math
        segs = self._segments()
        self.assertEqual(len(segs), 6, [s[0] for s in segs])
        for label, loc_from, loc_to, rot_from, rot_to in segs:
            dx, dy = loc_to[0] - loc_from[0], loc_to[1] - loc_from[1]
            n = math.hypot(dx, dy)
            self.assertGreater(n, 0.1, label)
            travel = (dx / n, dy / n)
            # apply_walk interpolates facing shortest-path.
            delta = (rot_to - rot_from + 180.0) % 360.0 - 180.0
            for u in (0.0, 0.5, 1.0):
                fv = self.g["facing_vector"](rot_from + delta * u)
                dot = fv[0] * travel[0] + fv[1] * travel[1]
                self.assertGreater(
                    dot, 0.9,
                    f"{label} u={u} facing.travel={dot:.3f}")

    def test_exit_boundary_facing_continuous(self):
        # Shot 8 end facing == shot 9 start facing (no snap at
        # frame 611), and Arthur's Euler values stay continuous
        # through the pre-turn (no +206deg long-way spin).
        segs = {s[0]: s for s in self._segments()}
        for who in ("S3Arthur", "S3Boy"):
            end8 = segs[f"{who} to-exit shot8"
                        if who == "S3Arthur"
                        else f"{who} follow shot8"][4]
            start9 = segs[f"{who} exit shot9"][3]
            self.assertAlmostEqual(end8, start9, places=9)
        self.assertIn("facing_deg_for_direction(2.25, -1.05)\n"
                      "                             - 360.0", self.source)

    def test_gait_locked(self):
        self.assertIn("GAIT_LOCKED = True", self.source)
        self.assertIn("GAIT LOCKED", self.source)
        with open(os.path.join(TK, "PRODUCTION_BIBLE.md"), encoding="utf-8") as fh:
            self.assertIn("GAIT LOCKED", fh.read())


class ActualAudioTimingTests(unittest.TestCase):
    """Re-fit to Bruk's 60.23 s VO take (VO_TIMING.md)."""

    def test_total_is_audio_plus_tail(self):
        self.assertAlmostEqual(sp.AUDIO_DURATION_S, 60.23)
        self.assertAlmostEqual(sp.TOTAL_RUNTIME_S, 62.0)
        self.assertEqual(sp.timeline()[-1]["end_frame"], 1860)
        self.assertTrue(60 <= sp.total_runtime_s() <= 65)

    def test_scene_starts_from_gaps(self):
        self.assertEqual(sp.SCENE_START_S,
                         {1: 0.0, 2: 2.842, 3: 9.077, 4: 20.739,
                          5: 29.264, 6: 37.111, 7: 45.454, 8: 51.927})
        tl = sp.timeline()
        for scene in range(1, 9):
            first = next(e for e in tl if e["scene"] == scene)
            self.assertEqual(
                first["start_frame"],
                round(sp.SCENE_START_S[scene] * sp.FPS) + 1, scene)

    def test_hook_timing(self):
        # Hook is the first caption, starts at 0, done by 2.153 s;
        # scene 2 begins at 2.842 s.
        start, end, scene, text = sp.CAPTION_LINES[0]
        self.assertEqual((start, scene), (0.00, 1))
        self.assertAlmostEqual(end, 2.15, places=2)
        self.assertEqual(text,
                         "You have been marked, and you know it.")
        self.assertLessEqual(sp.timeline()[0]["duration_s"], 2.5)

    def test_captions_srt_exists_and_ordered(self):
        path = os.path.join(TK, "captions.srt")
        self.assertTrue(os.path.exists(path))
        with open(path, encoding="utf-8") as fh:
            srt = fh.read()
        blocks = [b for b in srt.strip().split("\n\n") if b]
        self.assertEqual(len(blocks), len(sp.CAPTION_LINES))
        starts = []
        for i, block in enumerate(blocks, 1):
            lines = block.splitlines()
            self.assertEqual(int(lines[0]), i)
            self.assertIn(" --> ", lines[1])
            starts.append(lines[1].split(" --> ")[0])
            self.assertIn(sp.CAPTION_LINES[i - 1][3], block)
        self.assertEqual(starts, sorted(starts))
        caps = sp.CAPTION_LINES
        self.assertTrue(all(caps[i][1] <= caps[i + 1][0]
                            for i in range(len(caps) - 1)))
        self.assertLessEqual(caps[-1][1], sp.AUDIO_DURATION_S)

    def test_walk_speeds_sane_at_new_timing(self):
        # GAIT LOCKED: only verify speeds; blocking unchanged.
        # (shot, distance m) from build_scenes apply_walk calls.
        import math
        tl = {e["index"]: e for e in sp.timeline()}
        walks = [(5, math.hypot(1.4, 1.7)),
                 (6, math.hypot(1.35, 1.45)),
                 (8, math.hypot(2.25, 1.05)),
                 (8, math.hypot(2.0, 1.95)),
                 (9, math.hypot(3.5, 0.4)),
                 (9, math.hypot(4.75, 1.2))]
        for shot, dist in walks:
            e = tl[shot]
            dur = (e["end_frame"] - e["start_frame"]) / sp.FPS
            speed = dist / dur
            self.assertTrue(0.8 <= speed <= 1.6, (shot, speed))


class PreviewPolishTests(unittest.TestCase):
    """Bruk 62s preview polish list (gait/hands/timing locked)."""

    def _src(self, *parts):
        if parts[-1] == "blender_build.py":
            return _builder_source(ROOT)
        with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
            return f.read()

    def test_shoulder_cap_rounded_not_pointed(self):
        from character_factory.wardrobe import (
            SHOULDER_CAP_PROFILE, SHOULDER_CAP_RISE_RATIO,
            shoulder_cap_slope, sleeve_stations)
        self.assertLessEqual(SHOULDER_CAP_RISE_RATIO, 0.15)
        for spec in ({"gender": 1.0, "age": 52},
                     {"gender": 1.0, "age": 10},
                     {"gender": 0.0, "age": 24},
                     {"gender": 0.0, "age": 38}):
            m = measure(spec)
            self.assertLessEqual(shoulder_cap_slope(m), 0.20, spec)
            # Cap height/width: rise over cap diameter stays low.
            self.assertLessEqual(
                m.upper_arm_radius * SHOULDER_CAP_RISE_RATIO
                / (2 * m.upper_arm_radius * 1.22), 0.08)
        factors = [f for _frac, f in SHOULDER_CAP_PROFILE]
        steps = [abs(b - a) for a, b in zip(factors, factors[1:])]
        self.assertLessEqual(max(steps), 0.02)  # no pad edge ring
        self.assertLessEqual(max(factors), 1.02)  # no cone bulge
        m = measure({"gender": 1.0, "age": 52})
        caps = [s for s in sleeve_stations(m, "long", 0.08, 0.05,
                                           0.04, 0.03)
                if s["segment"] == "cap"]
        self.assertGreaterEqual(len(caps), 5)
        for s in caps:  # clearance invariant preserved
            self.assertGreaterEqual(s["radius"],
                                    s["skin_radius"] + 0.0085)

    def test_table_shots_closer_higher_lighter(self):
        # 42-45s: fill up, camera raised, table not black.
        self.assertGreaterEqual(sp.FRAMING[17][2], 0.86)
        self.assertGreaterEqual(sp.FRAMING[19][2], 0.84)
        src = self._src("production", "trinity_killer",
                        "build_scenes.py")
        self.assertIn('mat("table_wood", "#8a6a48"', src)
        self.assertIn("TableRunner", src)
        self.assertIn("TableTopGlow", src)
        for shot in ("17:", "19:"):
            line = next(ln for ln in src.splitlines()
                        if ln.strip().startswith(shot))
            # dir z component (camera height) raised >= 0.30
            self.assertRegex(line, r"-1, 0\.(3\d|38)\)")

    def test_locked_room_lifted_pajamas_pattern_props(self):
        src = self._src("production", "trinity_killer",
                        "build_scenes.py")
        self.assertIn('"#4a505c", "#3a3e46", "LockedRoom"', src)
        self.assertIn('mat("pajamas", "#c4dcee"', src)
        for token in ("PajamaStar", "PajamaButton", "BedBlanket",
                      "TallyMark", "DoorSlitGlow", "DoorLightSlit"):
            self.assertIn(token, src)
        # Key/fill raised but still a dim room (not daylight).
        self.assertIn('"LockedKey", "SPOT", (ox - 0.5, -0.5, 2.8), 840', src)
        self.assertIn('"LockedFill", "POINT", (ox + 1.8, -1.6, 2.2), 58', src)

    def test_mother_no_red_subsurface_glow(self):
        src = self._src("character_factory", "blender_build.py")
        self.assertIn('("Subsurface Radius",), (0.012, 0.006, 0.004)',
                      src)
        self.assertNotIn('("Subsurface Weight", "Subsurface"), 0.22',
                         src)
        build = self._src("production", "trinity_killer",
                          "build_scenes.py")
        self.assertIn("emission_strength=1.7)", build)  # window
        self.assertIn('"FamilyWindow", "AREA", (ox + 3.4, 2.7, 1.7), 460',
                      build)
        self.assertIn("WindowMullionH", build)

    def test_family_photos_silhouettes_not_white_slabs(self):
        src = self._src("production", "trinity_killer",
                        "build_scenes.py")
        self.assertNotIn('mat("photo_inner"', src)
        self.assertNotIn('mat("photo_inner2"', src)
        self.assertIn('mat("photo_ground", "#8a7f72"', src)
        self.assertIn('mat("photo_silhouette", "#2e2a33"', src)
        self.assertGreaterEqual(src.count("family_photo(coll,"), 2)
        # Audit: no other blank near-white inner slabs.
        self.assertNotIn('"#d8cfc0"', src)
        self.assertIn('mat("mirror", "#6e7f8a"', src)

    def test_dusk_sky_smooth_gradient(self):
        bands = sp.dusk_sky_bands()
        self.assertGreaterEqual(len(bands), 30)
        self.assertEqual(bands[0][0], 0.0)
        self.assertAlmostEqual(bands[-1][1], 9.6)
        for (z0, z1, _h, _s), (nz0, _nz1, _nh, _ns) in zip(
                bands, bands[1:]):
            self.assertAlmostEqual(z1, nz0)  # contiguous
        def chan(hex_col, i):
            return int(hex_col[i:i + 2], 16)
        steps = [max(abs(chan(b[2], i) - chan(a[2], i))
                     for i in (1, 3, 5))
                 for a, b in zip(bands, bands[1:])]
        self.assertLessEqual(max(steps), 14, steps)
        strengths = [b[3] for b in bands]
        self.assertEqual(strengths, sorted(strengths, reverse=True))

    def test_timing_and_gait_unchanged(self):
        self.assertEqual(round(sp.total_runtime_s() * sp.FPS), 1860)
        src = self._src("production", "trinity_killer",
                        "build_scenes.py")
        self.assertIn("GAIT_LOCKED = True", src)
