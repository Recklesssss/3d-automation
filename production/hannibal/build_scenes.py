"""HANNIBAL — Blender scene builder (runs INSIDE Blender 5.1).

HUNTED episode 2, Bruk-approved script (SCRIPT.md verbatim).
PROVEN smooth style only (style_mode="smooth" in every spec,
asserted at spawn) — the Trinity look, not the board experiment.
Gait and hand/finger geometry LOCKED; helpers/pose/gait code is
the proven Trinity implementation, unchanged.

Usage (repo root):
    blender --background --factory-startup --python \
        production/hannibal/build_scenes.py -- \
        --out build_output/hannibal --preview --stills
    ... add --horizontal for 1920x1080 instead of 1080x1920.
    --stills renders ONE still per scene (8 stills) to stills/.
    --preview = 540x960 fast check; default --final = 1080x1920.

Design: ONE .blend, ONE timeline, 8 dining-room sets side by
side along +X (40 m apart, local lights only). 26 cameras bound
to timeline markers. Timing is a placeholder estimate until
Bruk's VO take exists; re-fit to actual audio before final.
"""

from __future__ import annotations


import argparse
import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(os.path.dirname(_HERE))
for _p in (_REPO_ROOT, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import bpy  # noqa: E402
from mathutils import Euler, Matrix, Quaternion, Vector  # noqa: E402

import shot_plan as sp  # noqa: E402
from character_factory import blender_build as cf  # noqa: E402

# Pose polish (Bruk screenshot 2027-01-01): a perfectly straight
# arm reads stiff/mannequin. Stand pose keeps a slight elbow bend
# and relaxed wrists; values are named so tests can audit them.
POSE_ELBOW_BEND_DEG = 12.0
POSE_HAND_RELAX_DEG = 8.0
POSE_ARM_DOWN_DEG = 44.0
# Relaxed finger curl (frame_0597: boy's fingers splayed stiff-
# straight in the walk). Pose-bone rotation ONLY -- hand/finger
# SHAPE stays locked. Curl about armature Y (tips toward the
# thigh/palm side: +Y for L, -Y for R) increasing index->pinky,
# plus a small adduction about X closing the splay gaps.
POSE_FINGER_CURL_DEG = (10.0, 14.0, 16.0, 20.0)  # index..pinky
POSE_THUMB_CURL_DEG = 8.0
POSE_FINGER_ADDUCT_DEG = 3.0  # per step from the middle finger

# Walk cycle (Bruk 2027-01-01: characters float/glide, no walking
# animation). Bones the gait drives, parents first. Hand/finger
# SHAPE is LOCKED and fingers are never keyed by the gait; the
# static relaxed curl from pose() persists through the walk.
GAIT_BONES = ("hips", "chest", "thigh.L", "thigh.R", "shin.L", "shin.R",
              "foot.L", "foot.R", "upper_arm.L", "upper_arm.R",
              "forearm.L", "forearm.R")
# Cadence clamp: 0.55-1.15 full cycles/s = 66-138 steps/min.
# GAIT LOCKED (Bruk 2027-01-01: "how they walk is perfect now
# so lock it in"). Do NOT change gait_phase, stride/cadence,
# swing amplitudes, bob, arm swing or key interpolation without
# Bruk's explicit approval. Facing/blocking fixes only.
GAIT_LOCKED = True
GAIT_MIN_CYCLE_HZ = 0.55
GAIT_MAX_CYCLE_HZ = 1.15
GAIT_KEY_STEP_FRAMES = 3

TIMELINE = sp.timeline()
SHOT = {e["index"]: e for e in TIMELINE}
TOTAL_FRAMES = TIMELINE[-1]["end_frame"]
# Proof stills: ONE per scene, mid-shot frame (8 stills).
# Bruk's first two stills caught ECU framing/DOF, arcade scale
# and hand spikes -- gating only scenes 1-2 would have hidden
# the same class of bug in scenes 3-8 until after full render.
STILLS = sp.scene_still_frames()
# Relative to the saved .blend (// = blend folder) so the output
# path stays portable when the folder moves.
RENDER_FILEPATH = "//frames/frame_"

# Render speed presets (Bruk 2027-01-01: full render too slow,
# ~frame 150). PREVIEW is for checking motion/cuts/timing fast:
# half resolution (540x960 vertical = 1/4 the pixels), 16 Eevee
# samples, no raytracing/fast-GI, small shadow maps, no
# compositor glare, simplified subdivisions, DOF kept but stopped
# down to f/8 (cheaper + sharper). FINAL is delivery quality but
# still sane Eevee: 100%, 64 samples max, raytracing on, 1024
# shadow maps, glare on. Preview frames go to frames_preview/ so
# they can NEVER mix into / overwrite the final PNG sequence --
# final frames already rendered stay valid and resumable.
RENDER_PRESETS = {
    "preview": {
        "resolution_percentage": 50,
        "taa_render_samples": 16,
        "use_raytracing": False,
        "use_fast_gi": False,
        "shadow_ray_count": 1,
        "shadow_cube_size": "512",
        "shadow_cascade_size": "512",
        "compositor_glare": False,
        "use_simplify": True,
        "simplify_subdivision": 0,
        "min_aperture_fstop": 8.0,
        "filepath": "//frames_preview/frame_",
    },
    "final": {
        "resolution_percentage": 100,
        "taa_render_samples": 64,
        "use_raytracing": True,
        "use_fast_gi": True,
        "shadow_ray_count": 2,
        "shadow_cube_size": "1024",
        "shadow_cascade_size": "1024",
        "compositor_glare": True,
        "use_simplify": False,
        "simplify_subdivision": 6,
        "min_aperture_fstop": 0.0,
        "filepath": "//frames/frame_",  # == RENDER_FILEPATH
    },
}

# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
_MATS = {}


def mat(name, hex_color, roughness=0.85, emission=None, emission_strength=0.0):
    if name in _MATS:
        return _MATS[name]
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    bsdf = None
    if m.node_tree:
        for node in m.node_tree.nodes:
            if node.type == "BSDF_PRINCIPLED":
                bsdf = node
                break
    rgb = cf._hex_to_linear(hex_color)
    if bsdf:
        cf._set_bsdf_input(bsdf, ("Base Color",), rgb)
        cf._set_bsdf_input(bsdf, ("Roughness",), roughness)
        if emission:
            cf._set_bsdf_input(bsdf, ("Emission Color", "Emission"),
                               cf._hex_to_linear(emission))
            cf._set_bsdf_input(bsdf, ("Emission Strength",),
                               emission_strength)
    m.diffuse_color = rgb
    _MATS[name] = m
    return m


def _shade(hex_color, factor):
    """Darken/lighten a #rrggbb colour (pure; for side-panel art
    gradients and tinted bases derived from a cabinet hue)."""
    h = hex_color.lstrip("#")
    rgb = [max(0, min(255, round(int(h[i:i + 2], 16) * factor)))
           for i in (0, 2, 4)]
    return "#%02x%02x%02x" % tuple(rgb)


def _link(obj, collection):
    for coll in list(obj.users_collection):
        coll.objects.unlink(obj)
    collection.objects.link(obj)
    return obj


def box(collection, name, loc, size, material, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.dimensions = size
    obj.rotation_euler = Euler(rot)
    bpy.ops.object.transform_apply(location=False, rotation=False,
                                   scale=True)
    if material:
        obj.data.materials.append(material)
    return _link(obj, collection)


def cyl(collection, name, loc, radius, depth, material, rot=(0, 0, 0),
        vertices=12):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=vertices, radius=radius, depth=depth, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.rotation_euler = Euler(rot)
    if material:
        obj.data.materials.append(material)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    return _link(obj, collection)


def cone(collection, name, loc, radius1, radius2, depth, material,
         rot=(0, 0, 0), vertices=16):
    bpy.ops.mesh.primitive_cone_add(
        vertices=vertices, radius1=radius1, radius2=radius2,
        depth=depth, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.rotation_euler = Euler(rot)
    if material:
        obj.data.materials.append(material)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    return _link(obj, collection)


def plane(collection, name, loc, size, material, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_plane_add(location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.dimensions = (size[0], size[1], 0)
    obj.rotation_euler = Euler(rot)
    bpy.ops.object.transform_apply(location=False, rotation=False,
                                   scale=True)
    if material:
        obj.data.materials.append(material)
    return _link(obj, collection)


def empty(collection, name, loc):
    obj = bpy.data.objects.new(name, None)
    obj.location = loc
    collection.objects.link(obj)
    return obj


def hide_helper(obj):
    """Hide helper display WITHOUT disabling render evaluation.

    Bruk's screenshots: (1) octahedral bone spikes + camera
    frustum lines cluttered the viewport; (2) after hiding
    everything in render too, the Render Result was an empty
    transparent checkerboard. Root cause of (2): hide_render on
    LIGHT objects disables the lights, and it must never be set
    on the CAMERA either. So:
      ARMATURE/EMPTY -> hide_viewport + hide_render (no geometry)
      CAMERA/LIGHT   -> hide_viewport ONLY, hide_render=False
                        (they must evaluate in the render)
    """
    obj.hide_viewport = True
    obj.show_in_front = False
    if obj.type in ("CAMERA", "LIGHT"):
        obj.hide_render = False
    else:
        obj.hide_render = True
    return obj


# Object types that carry visible geometry: always renderable.
RENDERABLE_TYPES = ("MESH", "CURVE", "SURFACE", "FONT", "META",
                    "VOLUME", "POINTCLOUD", "GREASEPENCIL")


def hide_all_helpers():
    """Final sweep before save.

    Geometry forced renderable, rigs/empties hidden everywhere,
    cameras/lights hidden in viewport only (never hide_render).
    Collections/layer-collections forced renderable too, so a
    stray collection toggle cannot empty the render.
    """
    hidden = 0
    for obj in bpy.data.objects:
        if obj.type in ("ARMATURE", "EMPTY", "CAMERA", "LIGHT"):
            hide_helper(obj)
            hidden += 1
        elif obj.type in RENDERABLE_TYPES:
            obj.hide_render = False
            obj.hide_viewport = False
    for coll in bpy.data.collections:
        coll.hide_render = False
        coll.hide_viewport = False

    def _walk_layer(layer_coll):
        layer_coll.exclude = False
        layer_coll.hide_viewport = False
        for child in layer_coll.children:
            _walk_layer(child)

    _walk_layer(bpy.context.view_layer.layer_collection)
    print(f"    helpers display-hidden (rigs/empties/cameras/"
          f"lights): {hidden}; geometry forced renderable")
    return hidden


def _set_guarded(obj, attr, value):
    """Set attr if it exists on this Blender version; never crash
    the build over a cosmetic/performance property (5.1 API)."""
    if obj is not None and hasattr(obj, attr):
        try:
            setattr(obj, attr, value)
            return True
        except Exception:
            return False
    return False


def apply_render_preset(scene, res, preset="final"):
    """Apply Eevee speed/quality preset; print RENDER PRESET proof.

    Every property is hasattr-guarded: Eevee Next (4.2+/5.1)
    renamed/removed several shadow/GI knobs vs legacy Eevee.
    """
    cfg = RENDER_PRESETS[preset]
    for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            scene.render.engine = engine
            break
        except Exception:
            continue
    eevee = getattr(scene, "eevee", None)
    for attr in ("taa_render_samples", "use_raytracing",
                 "use_fast_gi", "shadow_ray_count",
                 "shadow_cube_size", "shadow_cascade_size"):
        _set_guarded(eevee, attr, cfg[attr])
    _set_guarded(eevee, "taa_samples", cfg["taa_render_samples"])
    _set_guarded(eevee, "use_shadow", True)
    _set_guarded(eevee, "use_volumetric_lights", False)
    _set_guarded(eevee, "gi_diffuse_bounces",
                 1 if preset == "preview" else 3)
    # Nested raytracing options object on Eevee Next, if present.
    rt = getattr(eevee, "ray_tracing_options", None)
    _set_guarded(rt, "resolution_scale",
                 "1/4" if preset == "preview" else "1/2")
    # Persistent data: keep geometry/textures between frames
    # instead of reloading every frame (big win on sequences).
    _set_guarded(scene.render, "use_persistent_data", True)
    # Motion blur was never part of the look; Eevee MB is costly.
    _set_guarded(scene.render, "use_motion_blur", False)
    _set_guarded(scene.render, "use_save_buffers", False)
    _set_guarded(scene.render, "use_simplify", cfg["use_simplify"])
    _set_guarded(scene.render, "simplify_subdivision",
                 cfg["simplify_subdivision"])
    # Preview: keep DOF (framing/focus check stays honest) but
    # stop down to f/8 -- cheaper and everything reads sharp.
    if cfg["min_aperture_fstop"]:
        for obj in bpy.data.objects:
            if obj.type == "CAMERA":
                dof = getattr(obj.data, "dof", None)
                if dof is not None and hasattr(dof, "aperture_fstop"):
                    dof.aperture_fstop = max(
                        dof.aperture_fstop, cfg["min_aperture_fstop"])
    pct = cfg["resolution_percentage"]
    print(f"    RENDER PRESET {preset} "
          f"resolution={res[0] * pct // 100}x{res[1] * pct // 100} "
          f"({pct}%) samples={cfg['taa_render_samples']} "
          f"raytracing={cfg['use_raytracing']} "
          f"glare={cfg['compositor_glare']} "
          f"persistent_data=True output={cfg['filepath']}")
    return cfg


def configure_render(scene, res, preset="final"):
    """Pin every render setting that can empty/grey the output.

    Bruk's screenshot showed Media Type=Video, Color=BW and a
    transparent checkerboard: none of that was set explicitly,
    so factory/GUI defaults leaked in. Set them all, loudly.
    Frames are a PNG sequence; the mp4 is assembled with ffmpeg
    afterwards (see README), never Blender video output.
    """
    scene.frame_start = 1
    scene.frame_end = TOTAL_FRAMES
    scene.render.fps = sp.FPS
    cfg = RENDER_PRESETS[preset]
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.resolution_percentage = cfg["resolution_percentage"]
    scene.render.film_transparent = False
    scene.render.filepath = cfg["filepath"]
    _set_guarded(scene.render, "use_persistent_data", True)
    scene.render.use_file_extension = True
    settings = scene.render.image_settings
    settings.file_format = "PNG"
    settings.color_mode = "RGB"
    settings.color_depth = "8"
    # Blender 4.x+/5.x: media_type VIDEO would override the PNG
    # sequence; pin IMAGE where the property exists.
    if hasattr(settings, "media_type"):
        try:
            settings.media_type = "IMAGE"
        except Exception:
            pass
    # An empty Video Sequencer strip must never override the
    # scene render; compositing stays on only if the glare tree
    # built cleanly (see build()).
    if hasattr(scene.render, "use_sequencer"):
        scene.render.use_sequencer = False


def render_check(scene):
    """Assert the render cannot come out empty; print proof.

    Runs after hide_all_helpers(), before save. Any failure is a
    loud build error, not a silent transparent checkerboard.
    """
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    lights_on = [o for o in bpy.data.objects
                 if o.type == "LIGHT" and not o.hide_render]
    cameras_on = [o for o in bpy.data.objects
                  if o.type == "CAMERA" and not o.hide_render]
    hidden_meshes = [o.name for o in meshes if o.hide_render]
    assert meshes, "RENDER CHECK: no meshes in scene"
    assert not hidden_meshes, (
        f"RENDER CHECK: meshes hidden in render: {hidden_meshes[:5]}")
    assert scene.camera is not None, "RENDER CHECK: no active camera"
    assert not scene.camera.hide_render, (
        f"RENDER CHECK: active camera {scene.camera.name} "
        "hide_render=True")
    assert lights_on, "RENDER CHECK: every light hide_render=True"
    assert cameras_on, "RENDER CHECK: every camera hide_render=True"
    assert scene.render.film_transparent is False, (
        "RENDER CHECK: film_transparent must be False")
    assert scene.render.image_settings.color_mode == "RGB", (
        "RENDER CHECK: color_mode must be RGB (not BW)")
    assert scene.render.image_settings.file_format == "PNG", (
        "RENDER CHECK: file_format must be PNG")
    print(f"    RENDER CHECK meshes={len(meshes)} "
          f"lights_renderable={len(lights_on)} "
          f"cameras_renderable={len(cameras_on)} "
          f"active_camera={scene.camera.name} "
          f"frames={scene.frame_start}-{scene.frame_end} "
          f"resolution={scene.render.resolution_x}x"
          f"{scene.render.resolution_y}"
          f"@{scene.render.resolution_percentage}% "
          f"fps={scene.render.fps} "
          f"film_transparent={scene.render.film_transparent} "
          f"format={scene.render.image_settings.file_format}/"
          f"{scene.render.image_settings.color_mode} "
          f"output={scene.render.filepath}")
    return True


def render_stills(scene, out_dir):
    """Render proof stills (one per scene, 8 total) to stills/.

    Gives Bruk immediate proof without opening the GUI. Camera is
    set explicitly from the timeline markers (not left to frame
    change side effects). Restores frame/filepath/camera after,
    so the saved .blend still points at the frame sequence.
    """
    import traceback
    stills_dir = os.path.join(os.path.abspath(out_dir), "stills")
    os.makedirs(stills_dir, exist_ok=True)
    os.makedirs(os.path.join(os.path.abspath(out_dir), "frames"),
                exist_ok=True)
    saved = (scene.frame_current, scene.render.filepath,
             scene.camera)
    failures = []
    try:
        for still in STILLS:
            frame = still["frame"]
            markers = [m for m in scene.timeline_markers
                       if m.camera is not None and m.frame <= frame]
            if markers:
                scene.camera = max(markers, key=lambda m: m.frame).camera
            scene.frame_set(frame)
            scene.render.filepath = os.path.join(
                stills_dir,
                f"still_s{still['scene']}_{frame:04d}")
            try:
                bpy.ops.render.render(write_still=True)
                print(f"    STILL scene={still['scene']} "
                      f"shot={still['shot']} frame {frame} camera="
                      f"{scene.camera.name if scene.camera else None} "
                      f"-> {scene.render.filepath}.png")
            except Exception:
                failures.append(frame)
                print(f"    STILL FAILED frame {frame}:")
                traceback.print_exc()
    finally:
        scene.frame_set(saved[0])
        scene.render.filepath = saved[1]
        scene.camera = saved[2]
    if failures:
        raise RuntimeError(
            f"proof stills failed for frames {failures} "
            "(blend was saved; see traceback above)")
    return stills_dir


def look_at(obj, target):
    direction = Vector(target) - Vector(obj.location)
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def light(collection, name, kind, loc, energy, color, target=None,
          size=1.0, spot_deg=40.0):
    data = bpy.data.lights.new(name, kind)
    data.energy = energy
    data.color = color
    if kind == "AREA":
        data.shape = "RECTANGLE"
        data.size = size
        data.size_y = size
    if kind == "SPOT":
        data.spot_size = math.radians(spot_deg)
        data.spot_blend = 0.35
    obj = bpy.data.objects.new(name, data)
    obj.location = loc
    collection.objects.link(obj)
    if target:
        look_at(obj, target)
    return obj


def key_loc_rot(obj, frame, loc=None, rot_z=None):
    if loc is not None:
        obj.location = loc
        obj.keyframe_insert("location", frame=frame)
    if rot_z is not None:
        obj.rotation_euler.z = rot_z
        obj.keyframe_insert("rotation_euler", frame=frame)


def set_linear(obj):
    """Linear interpolation on all fcurves (Blender 4.4+/5.x safe)."""
    anim = obj.animation_data
    if not anim or not anim.action:
        return
    fcurves = []
    action = anim.action
    if hasattr(action, "fcurves"):
        fcurves = list(action.fcurves)
    else:  # layered actions (4.4+)
        try:
            for layer in action.layers:
                for strip in layer.strips:
                    channelbag = getattr(strip, "channelbag", None)
                    if channelbag:
                        fcurves.extend(channelbag.fcurves)
        except Exception:
            pass
    for fc in fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


# ---------------------------------------------------------------------------
# Characters via the real character_factory builder (steps 01-11)
# ---------------------------------------------------------------------------
def spawn_character(spec, prefix, collection):
    ctx = {"spec": dict(spec), "out_dir": "", "collection": collection,
           "objects": {}, "weight_plans": {}, "material_of": {},
           "pending_rig": [], "rigged_objects": set()}
    for step_id in ("01_measure", "02_body", "03_head_face",
                    "04_hands_feet", "05_rig", "06_skin_weights",
                    "07_top", "08_bottom", "09_shoes", "10_hair",
                    "11_materials"):
        cf.STEP_FUNCTIONS[step_id](ctx)
    armature = ctx["armature"]
    for obj in list(ctx["objects"].values()) + [armature]:
        obj.name = f"{prefix}_{obj.name}"
    armature.name = f"{prefix}_Rig"
    try:
        armature.data.display_type = "STICK"
    except Exception:
        pass
    hide_helper(armature)  # no bone spikes in viewport/render
    return {"armature": armature, "m": ctx["m"], "objects": ctx["objects"],
            "prefix": prefix}


def rotate_pose_bone(char, bone_name, axis, deg):
    """Rotate a pose bone about an armature-space axis through its
    head. Using pb.matrix keeps this independent of bone roll."""
    arm = char["armature"]
    pb = arm.pose.bones.get(bone_name)
    if pb is None:
        return
    bpy.context.view_layer.update()
    head = Vector(pb.head)
    rot = Matrix.Rotation(math.radians(deg), 4, axis)
    pb.matrix = (Matrix.Translation(head) @ rot
                 @ Matrix.Translation(-head) @ pb.matrix)
    bpy.context.view_layer.update()


def pose(char, kind, seat_h=0.45):
    """Standing / sitting / arcade-playing poses. Pose-bone
    rotations only — geometry (incl. locked hands) untouched."""
    # Arms down from A-pose (board characters stand naturally),
    # with a slight elbow bend + relaxed wrists so the stand pose
    # does not read stiff (screenshot polish). Hand SHAPE locked:
    # wrist/finger pose-bone rotation only, geometry untouched.
    rotate_pose_bone(char, "upper_arm.L", "Y", POSE_ARM_DOWN_DEG)
    rotate_pose_bone(char, "upper_arm.R", "Y", -POSE_ARM_DOWN_DEG)
    # Relaxed finger curl + adduction (frame_0597 splayed stiff
    # fingers in the walk). Static pose: fingers are not in
    # GAIT_BONES, so the curl persists through walk/stand keys
    # without being keyed. Gesture hand curls less (open hand).
    curl_scale = 0.5 if kind == "gesture" else 1.0
    for side, sign in (("L", 1.0), ("R", -1.0)):
        for i, curl in enumerate(POSE_FINGER_CURL_DEG):
            bone = f"finger{i + 1}.{side}"
            rotate_pose_bone(char, bone, "Y",
                             sign * curl * curl_scale)
            rotate_pose_bone(char, bone, "X",
                             (1.5 - i) * POSE_FINGER_ADDUCT_DEG
                             * curl_scale)
        rotate_pose_bone(char, f"thumb.{side}", "Y",
                         sign * POSE_THUMB_CURL_DEG * curl_scale)
    if kind == "stand":
        rotate_pose_bone(char, "forearm.L", "X", -POSE_ELBOW_BEND_DEG)
        rotate_pose_bone(char, "forearm.R", "X", -POSE_ELBOW_BEND_DEG)
        rotate_pose_bone(char, "hand.L", "X", -POSE_HAND_RELAX_DEG)
        rotate_pose_bone(char, "hand.R", "X", -POSE_HAND_RELAX_DEG)
    if kind == "play":       # forearms forward onto cabinet controls
        rotate_pose_bone(char, "upper_arm.L", "X", -18)
        rotate_pose_bone(char, "upper_arm.R", "X", -18)
        rotate_pose_bone(char, "forearm.L", "X", -38)
        rotate_pose_bone(char, "forearm.R", "X", -38)
    elif kind == "sit":
        rotate_pose_bone(char, "thigh.L", "X", -82)
        rotate_pose_bone(char, "thigh.R", "X", -82)
        rotate_pose_bone(char, "shin.L", "X", 82)
        rotate_pose_bone(char, "shin.R", "X", 82)
        rotate_pose_bone(char, "forearm.L", "X", -30)
        rotate_pose_bone(char, "forearm.R", "X", -30)
        # Drop the whole rig so hips sit at seat height.
        char["seat_drop"] = seat_h - char["m"].z_hip
    elif kind == "gesture":  # Arthur: one open hand toward exit
        rotate_pose_bone(char, "upper_arm.R", "X", -32)
        rotate_pose_bone(char, "forearm.R", "X", -12)
    char.setdefault("seat_drop", 0.0)
    # Capture base pose for breathing/head/gait keyframes. The
    # gait resets to these armature-space matrices before applying
    # each key's rotations, so it always layers on the posed base
    # (stand/gesture/play arms) instead of the rest pose.
    arm = char["armature"]
    bpy.context.view_layer.update()
    char["base_pose"] = {}
    char["base_matrix"] = {}
    for bone_name in ("chest", "head", "neck") + GAIT_BONES + (
            "hand.L", "hand.R"):
        pb = arm.pose.bones.get(bone_name)
        if pb:
            pb.rotation_mode = "QUATERNION"
            char["base_pose"][bone_name] = pb.rotation_quaternion.copy()
            char["base_matrix"][bone_name] = pb.matrix.copy()


def place(char, loc, rot_z_deg=0.0):
    arm = char["armature"]
    arm.location = (loc[0], loc[1], loc[2] + char.get("seat_drop", 0.0))
    arm.rotation_euler = Euler((0, 0, math.radians(rot_z_deg)))


def breathe(char, frame_from, frame_to, amp_deg=0.7):
    """Subtle chest breathing + head micro-drift. Global rule:
    no unnecessary movement — this is the ceiling, not the floor."""
    arm = char["armature"]
    chest = arm.pose.bones.get("chest")
    if chest is None or "chest" not in char.get("base_pose", {}):
        return
    base = char["base_pose"]["chest"]
    frame = frame_from
    phase = 0
    while frame <= frame_to:
        angle = math.radians(amp_deg) * (1 if phase % 2 == 0 else -1)
        from mathutils import Quaternion
        chest.rotation_quaternion = base @ Quaternion((1, 0, 0), angle)
        chest.keyframe_insert("rotation_quaternion", frame=frame)
        frame += 45  # 1.5 s half-breath at 30 fps
        phase += 1
    chest.rotation_quaternion = base


def head_key(char, frame, pitch_deg=0.0, yaw_deg=0.0):
    from mathutils import Quaternion
    arm = char["armature"]
    head = arm.pose.bones.get("head")
    if head is None or "head" not in char.get("base_pose", {}):
        return
    head.rotation_quaternion = (
        char["base_pose"]["head"]
        @ Quaternion((1, 0, 0), math.radians(pitch_deg))
        @ Quaternion((0, 0, 1), math.radians(yaw_deg)))
    head.keyframe_insert("rotation_quaternion", frame=frame)


# ---------------------------------------------------------------------------
# Walk cycle: pure-python gait math + Blender keyframing.
# Sign conventions match pose(): rotation about armature +X with a
# NEGATIVE angle swings a limb forward (sit thigh -82, play
# forearm -38); knee bend is POSITIVE (sit shin +82).
# ---------------------------------------------------------------------------
# --- Axis-correct swing math (pure python, unit-tested) ----------
# Character rest facing is -Y (toes/jaw point -Y in the factory
# rig), up is +Z, so the lateral (hip/shoulder hinge) axis in
# ARMATURE space is up x facing = +X. Limb swing MUST rotate
# about that lateral axis: negative angle = limb forward (toward
# -Y), positive = backward; knee flexion is positive (shin tip
# travels backward, never forward). Rotating about any other
# axis adducts/twists the limb across the body.
# Frame_0429 root causes: (1) walk facing angles (armature
# rotation_z) were sign-flipped vs the travel direction, so
# Arthur walked sideways and correct forward leg swing read as
# legs crossing; (2) gait reset pose-bone matrices parent+child
# with no depsgraph update between, so each child's local
# rotation decomposed against its parent's STALE matrix and the
# error compounded down the chain. Both fixed below; the swing
# axis itself is now derived, not assumed.
REST_FACING = (0.0, -1.0, 0.0)
REST_UP = (0.0, 0.0, 1.0)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _normalized(v):
    n = math.sqrt(_dot(v, v)) or 1.0
    return tuple(c / n for c in v)


def lateral_axis(facing=REST_FACING, up=REST_UP):
    """Hinge axis for limb swing: up x facing (+X at rest)."""
    return _normalized(_cross(up, facing))


def facing_vector(rot_z_deg):
    """World facing for an armature rotation_z (rest facing -Y)."""
    t = math.radians(rot_z_deg)
    return (math.sin(t), -math.cos(t), 0.0)


def facing_deg_for_direction(dx, dy):
    """rotation_z that faces travel direction (dx, dy).

    facing_vector(deg) == normalized (dx, dy): east = +90,
    north = 180, south = 0, west = -90. (The old walk angles
    used the negated convention -- east was -90 -- which is why
    characters travelled sideways/backward.)"""
    return math.degrees(math.atan2(dx, -dy))


def quat_axis_angle(axis, deg):
    """Quaternion (w, x, y, z) for a rotation about `axis`."""
    a = _normalized(axis)
    half = math.radians(deg) / 2.0
    s = math.sin(half)
    return (math.cos(half), a[0] * s, a[1] * s, a[2] * s)


def quat_mul(q1, q2):
    w1, x1, y1, z1 = q1
    w2, x2, y2, z2 = q2
    return (w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
            w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
            w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
            w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2)


def quat_conjugate(q):
    return (q[0], -q[1], -q[2], -q[3])


def quat_rotate_vector(q, v):
    r = quat_mul(quat_mul(q, (0.0, v[0], v[1], v[2])),
                 quat_conjugate(q))
    return (r[1], r[2], r[3])


def basis_apply(rest_basis, v):
    """rest_basis: bone local X/Y/Z axes as armature-space column
    vectors. Maps a bone-local vector to armature space."""
    return tuple(sum(rest_basis[col][row] * v[col]
                     for col in range(3)) for row in range(3))


def local_axis_for_armature_axis(rest_basis, axis):
    """Armature-space axis expressed in bone-local coordinates:
    local = R_rest^T @ axis, so R_rest @ local == axis exactly
    for any bone roll/rest orientation."""
    return _normalized(tuple(_dot(col, axis) for col in rest_basis))


def swing_quaternion(rest_basis, deg, facing=REST_FACING):
    """Bone-LOCAL quaternion equivalent to swinging `deg` about
    the armature lateral axis, for a bone with the given rest
    basis (matrix_local columns). Negative deg = forward."""
    local = local_axis_for_armature_axis(
        rest_basis, lateral_axis(facing))
    return quat_axis_angle(local, deg)


def armature_swing_quaternion(deg, facing=REST_FACING):
    """Armature-space swing quaternion about the lateral axis."""
    return quat_axis_angle(lateral_axis(facing), deg)


def gait_phase(phase, amplitude=1.0, thigh_amp_deg=22.0,
               knee_amp_deg=38.0, arm_amp_deg=16.0, bob_amp_m=0.022,
               sway_amp_deg=3.0):
    """One gait sample. Pure python (no bpy) so parent tests can
    audit it. phase 0 = left heel strike / right toe-off, 0.5 =
    right heel strike; legs are half a cycle apart, arms swing
    opposite their same-side leg. amplitude 0..1 is the blend
    envelope (0 = exact base pose, so walk start/end never pop).

    Returns degrees (bob_m in metres, <= 0: pelvis dips at double
    support and returns to base height mid-stance, never lifting
    the planted foot above its base-pose height -- no IK here).
    """
    p = phase % 1.0
    amp = max(0.0, min(1.0, amplitude))

    def knee(q):
        # q: this leg's local phase, 0 heel strike, 0-0.5 stance,
        # 0.5-1.0 swing. Knee bends mainly in swing (peak q=0.75,
        # foot clearance) plus a small stance-absorption bend.
        swing = max(0.0, math.sin(2 * math.pi * (q - 0.5))) ** 1.5
        stance = 0.16 * max(0.0, math.sin(2 * math.pi * q)) ** 2 \
            if q < 0.5 else 0.0
        return knee_amp_deg * (swing + stance)

    def ankle(q, thigh_deg, knee_deg):
        # Keep the foot roughly level against thigh+knee, plus a
        # toe-off push (plantarflexion) just before swing, q~0.45.
        d = min(abs(q - 0.45), 1.0 - abs(q - 0.45))
        push = 16.0 * math.exp(-((d / 0.07) ** 2))
        return -0.45 * (thigh_deg + knee_deg) + push

    thigh_l = -thigh_amp_deg * math.cos(2 * math.pi * p)
    thigh_r = -thigh_amp_deg * math.cos(2 * math.pi * (p + 0.5))
    knee_l = knee(p)
    knee_r = knee((p + 0.5) % 1.0)
    # Arms opposite same-side leg; elbow bends a little more as
    # that arm swings forward.
    arm_l = -arm_amp_deg * math.cos(2 * math.pi * (p + 0.5))
    arm_r = -arm_amp_deg * math.cos(2 * math.pi * p)
    # Elbow stays bent through the swing (frame_0429 arms read
    # stiff-straight): ~12deg base, opening to ~26deg as the arm
    # comes forward, on top of the stand-pose elbow bend.
    fore_l = -(12.0 + 14.0 * max(0.0, -arm_l / max(arm_amp_deg, 1e-6)))
    fore_r = -(12.0 + 14.0 * max(0.0, -arm_r / max(arm_amp_deg, 1e-6)))
    return {
        "thigh_l": thigh_l * amp, "thigh_r": thigh_r * amp,
        "knee_l": knee_l * amp, "knee_r": knee_r * amp,
        "ankle_l": ankle(p, thigh_l, knee_l) * amp,
        "ankle_r": ankle((p + 0.5) % 1.0, thigh_r, knee_r) * amp,
        "arm_l": arm_l * amp, "arm_r": arm_r * amp,
        "forearm_l": fore_l * amp, "forearm_r": fore_r * amp,
        # Bob at 2x stride frequency: dip at each double support
        # (p 0 and 0.5), base height at each mid-stance.
        "bob_m": -bob_amp_m * amp * (0.5 + 0.5 * math.cos(4 * math.pi * p)),
        # Hip roll toward the stance leg + slight hip/shoulder
        # counter-yaw. Subtle: controlled, never cartoonish.
        "sway_deg": sway_amp_deg * amp * math.sin(2 * math.pi * p),
        "hip_yaw_deg": 4.0 * amp * math.sin(2 * math.pi * p),
        # Shoulder counter-yaw/roll against the hips (natural
        # walk; without it the torso rides like a plank).
        "chest_yaw_deg": -2.8 * amp * math.sin(2 * math.pi * p),
        "chest_roll_deg": 1.8 * amp * math.sin(2 * math.pi * p),
    }


def walk_cycle_params(distance_m, duration_s, leg_length_m):
    """Stride/cadence matched to the actual translation. Pure.

    speed = distance / duration
    natural stride (full cycle, both steps) ~= 1.35 * leg length
    cycle_time = stride_length / speed, cadence then clamped to
      GAIT_MIN/MAX_CYCLE_HZ so steps never look frantic or frozen
    actual stride_length = speed * cycle_time  (re-derived after
      the clamp, so foot travel still matches ground travel)
    per-leg step = stride_length / 2
    thigh swing amplitude from step geometry: the foot travels
      2 * leg_length * sin(thigh_amp) relative to the hip over a
      step, so thigh_amp = asin(step / (2 * leg_length)).
    Slow moves therefore get small, creeping steps at a sane
    cadence instead of full strides sliding over the floor.
    """
    duration_s = max(duration_s, 1e-6)
    leg = max(leg_length_m, 0.2)
    speed = distance_m / duration_s
    natural_stride = max(0.6, min(1.6, 1.35 * leg))
    if speed > 1e-6:
        cycle_time = natural_stride / speed
    else:
        cycle_time = 1.0 / GAIT_MIN_CYCLE_HZ
    cycle_time = max(1.0 / GAIT_MAX_CYCLE_HZ,
                     min(1.0 / GAIT_MIN_CYCLE_HZ, cycle_time))
    stride = speed * cycle_time
    step = stride / 2.0
    thigh_amp = math.degrees(math.asin(
        max(0.0, min(0.85, step / (2.0 * leg)))))
    thigh_amp = max(5.0, min(30.0, thigh_amp))
    return {
        "speed_m_s": speed, "cycle_time_s": cycle_time,
        "cadence_steps_min": 120.0 / cycle_time,
        "stride_length_m": stride, "step_length_m": step,
        "cycles": duration_s / cycle_time,
        "thigh_amp_deg": thigh_amp,
        "knee_amp_deg": max(14.0, min(46.0, 1.7 * thigh_amp)),
        "arm_amp_deg": max(7.0, min(22.0, 0.85 * thigh_amp)),
        "bob_amp_m": max(0.010, min(0.030, 0.0009 * thigh_amp)),
    }


def _rot_pb(arm, bone_name, axis, deg):
    """Rotate pose bone about an armature-space axis through its
    CURRENT head. Axis may be "X"/"Y"/"Z" or a vector; limb swing
    passes lateral_axis() explicitly. The rotation quaternion is
    built by the pure helpers above (bone-local equivalent via
    swing_quaternion/rest basis is unit-tested); applying it as an
    armature-space matrix rotation about the head is exact for
    any bone roll. Depsgraph updates BEFORE (fresh head/parent)
    and AFTER (children follow) -- skipping these was half the
    frame_0429 twist: child matrices decomposed against stale
    parent matrices."""
    pb = arm.pose.bones.get(bone_name)
    if pb is None or abs(deg) < 1e-9:
        return
    bpy.context.view_layer.update()
    axis_vec = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0),
                "Z": (0.0, 0.0, 1.0)}.get(axis, axis)
    head = Vector(pb.head)
    rot = Quaternion(quat_axis_angle(axis_vec, deg)) \
        .to_matrix().to_4x4()
    pb.matrix = (Matrix.Translation(head) @ rot
                 @ Matrix.Translation(-head) @ pb.matrix)
    bpy.context.view_layer.update()


def _reset_pose_bones(char, bone_names):
    """Reset bones to captured base matrices, parents first, with
    a depsgraph update after EACH bone. Setting a child's matrix
    while its parent's pose is stale decomposes the child against
    the wrong parent transform (frame_0429 leg twist)."""
    arm = char["armature"]
    base = char["base_matrix"]
    for bone_name in bone_names:
        pb = arm.pose.bones.get(bone_name)
        if pb is not None and bone_name in base:
            pb.matrix = base[bone_name].copy()
            bpy.context.view_layer.update()


def _smoothstep(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def apply_walk(char, frame_from, frame_to, loc_from, loc_to,
               rot_from_deg, rot_to_deg, arm_scale=1.0,
               arm_scale_r=None, phase0=0.0, label=""):
    """Keyframe a translating move WITH gait: armature location/
    facing (linear, bob on Z) + pose-bone rotations sampled from
    gait_phase every GAIT_KEY_STEP_FRAMES. Amplitude envelope
    eases in/out over ~0.3 s so the first/last keys are the exact
    base pose (no pop, no frozen glide). Caller adds hold keys
    before/after if the character must wait in place."""
    arm = char["armature"]
    if arm_scale_r is None:
        arm_scale_r = arm_scale
    distance = math.hypot(loc_to[0] - loc_from[0],
                          loc_to[1] - loc_from[1])
    duration_s = (frame_to - frame_from) / float(sp.FPS)
    m = char["m"]
    leg = max(0.35, m.z_hip - getattr(m, "z_ankle", 0.08))
    par = walk_cycle_params(distance, duration_s, leg)
    # Shortest facing turn (180 -> -100 is +80, not -280).
    rot_delta = (rot_to_deg - rot_from_deg + 180.0) % 360.0 - 180.0
    ramp = min(0.35 * sp.FPS, max(4.0, 0.18 * (frame_to - frame_from)))
    frames = list(range(frame_from, frame_to + 1, GAIT_KEY_STEP_FRAMES))
    if frames[-1] != frame_to:
        frames.append(frame_to)
    base = char["base_matrix"]
    for frame in frames:
        u = (frame - frame_from) / max(1, frame_to - frame_from)
        env = _smoothstep(min((frame - frame_from) / ramp,
                              (frame_to - frame) / ramp, 1.0))
        phase = phase0 + (frame - frame_from) / float(sp.FPS) \
            / par["cycle_time_s"]
        g = gait_phase(phase, amplitude=env,
                       thigh_amp_deg=par["thigh_amp_deg"],
                       knee_amp_deg=par["knee_amp_deg"],
                       arm_amp_deg=par["arm_amp_deg"],
                       bob_amp_m=par["bob_amp_m"])
        # Reset to posed base, then FK levels: hips, thighs/arms,
        # shins/forearms, feet (update between levels so child
        # heads follow their parents).
        _reset_pose_bones(char, GAIT_BONES)
        swing = lateral_axis()  # armature-space hinge (+X)
        _rot_pb(arm, "hips", "Y", g["sway_deg"])
        _rot_pb(arm, "hips", "Z", g["hip_yaw_deg"])
        _rot_pb(arm, "chest", "Y", g["chest_roll_deg"])
        _rot_pb(arm, "chest", "Z", g["chest_yaw_deg"])
        _rot_pb(arm, "thigh.L", swing, g["thigh_l"])
        _rot_pb(arm, "thigh.R", swing, g["thigh_r"])
        _rot_pb(arm, "upper_arm.L", swing, g["arm_l"] * arm_scale)
        _rot_pb(arm, "upper_arm.R", swing, g["arm_r"] * arm_scale_r)
        _rot_pb(arm, "shin.L", swing, g["knee_l"])
        _rot_pb(arm, "shin.R", swing, g["knee_r"])
        _rot_pb(arm, "forearm.L", swing, g["forearm_l"] * arm_scale)
        _rot_pb(arm, "forearm.R", swing, g["forearm_r"] * arm_scale_r)
        _rot_pb(arm, "foot.L", swing, g["ankle_l"])
        _rot_pb(arm, "foot.R", swing, g["ankle_r"])
        for bone_name in GAIT_BONES:
            pb = arm.pose.bones.get(bone_name)
            if pb is not None:
                pb.keyframe_insert("rotation_quaternion", frame=frame)
                pb.keyframe_insert("location", frame=frame)
        arm.location = (
            loc_from[0] + (loc_to[0] - loc_from[0]) * u,
            loc_from[1] + (loc_to[1] - loc_from[1]) * u,
            loc_from[2] + (loc_to[2] - loc_from[2]) * u + g["bob_m"])
        arm.rotation_euler = Euler(
            (0, 0, math.radians(rot_from_deg + rot_delta * u)))
        arm.keyframe_insert("location", frame=frame)
        arm.keyframe_insert("rotation_euler", frame=frame)
    # Leave the rig at the destination in base pose for whatever
    # the builder does next (keys already hold the animation).
    _reset_pose_bones(char, GAIT_BONES)
    arm.location = loc_to
    arm.rotation_euler = Euler((0, 0, math.radians(rot_to_deg)))
    bpy.context.view_layer.update()
    print(f"    WALK {label or char['prefix']} frames "
          f"{frame_from}-{frame_to} dist={distance:.2f}m "
          f"speed={par['speed_m_s']:.2f}m/s "
          f"cadence={par['cadence_steps_min']:.0f}spm "
          f"step={par['step_length_m']:.2f}m "
          f"thigh_amp={par['thigh_amp_deg']:.0f}deg")
    return par


def blend_arms_to_stand(char, frame_from, frame_to):
    """Play pose -> stand arms over a few frames (boy leaving the
    cabinet): undo play's upper-arm -18 / forearm -38 down to the
    stand elbow bend, add the relaxed wrist. Updates the captured
    base so a following apply_walk swings from stand, not from
    zombie-forward play arms. Hand shape untouched (wrist only)."""
    arm = char["armature"]
    deltas = {"upper_arm.L": 18.0, "upper_arm.R": 18.0,
              "forearm.L": 38.0 - POSE_ELBOW_BEND_DEG,
              "forearm.R": 38.0 - POSE_ELBOW_BEND_DEG,
              "hand.L": -POSE_HAND_RELAX_DEG,
              "hand.R": -POSE_HAND_RELAX_DEG}
    bones = tuple(deltas)
    _reset_pose_bones(char, bones)  # key play base, build target
    for bone_name in bones:
        pb = arm.pose.bones.get(bone_name)
        if pb is not None:
            pb.keyframe_insert("rotation_quaternion", frame=frame_from)
            pb.keyframe_insert("location", frame=frame_from)
    for bone_name in ("upper_arm.L", "upper_arm.R"):
        _rot_pb(arm, bone_name, lateral_axis(), deltas[bone_name])
    bpy.context.view_layer.update()
    for bone_name in ("forearm.L", "forearm.R"):
        _rot_pb(arm, bone_name, lateral_axis(), deltas[bone_name])
    bpy.context.view_layer.update()
    for bone_name in ("hand.L", "hand.R"):
        _rot_pb(arm, bone_name, lateral_axis(), deltas[bone_name])
    bpy.context.view_layer.update()
    for bone_name in bones:
        pb = arm.pose.bones.get(bone_name)
        if pb is not None:
            pb.keyframe_insert("rotation_quaternion", frame=frame_to)
            pb.keyframe_insert("location", frame=frame_to)
            char["base_matrix"][bone_name] = pb.matrix.copy()
            char["base_pose"][bone_name] = \
                pb.rotation_quaternion.copy()
    bpy.context.view_layer.update()



# ---------------------------------------------------------------------------
# Sets: one dining room, redressed per scene (same room = continuity;
# what changes is who is still in it). Warm candle key + cold rim
# in every set; local lights only, sets 40 m apart.
# Table long axis = Y. Hannibal seated (0, 1.55) facing -Y,
# guest seated (0, -1.55) facing +Y. Kitchen doorway back-right,
# entry back-left. Table top z=0.74, seated eyes z~1.22.
# ---------------------------------------------------------------------------
def room_shell(coll, ox, w, d, h, wall_hex, floor_hex, name):
    wall = mat(f"{name}_wall", wall_hex, 0.95)
    floor = mat(f"{name}_floor", floor_hex, 0.6)
    plane(coll, f"{name}_Floor", (ox, 0, 0), (w, d), floor)
    box(coll, f"{name}_BackWall", (ox, d / 2, h / 2), (w, 0.15, h), wall)
    box(coll, f"{name}_LeftWall", (ox - w / 2, 0, h / 2), (0.15, d, h), wall)
    box(coll, f"{name}_RightWall", (ox + w / 2, 0, h / 2), (0.15, d, h), wall)
    box(coll, f"{name}_Ceiling", (ox, 0, h), (w, d, 0.15), wall)


def _chair(coll, ox, x, y, rot_z, wood):
    seat = box(coll, "ChairSeat", (ox + x, y, 0.46), (0.48, 0.46, 0.06), wood)
    back = box(coll, "ChairBack", (ox, 0, 0), (0.48, 0.06, 0.85), wood)
    # Place back behind seat relative to facing (rot_z deg, rest -Y).
    a = math.radians(rot_z)
    bx, by = x + 0.26 * math.sin(a), y + 0.26 * math.cos(a)
    back.location = (ox + bx, by, 0.82)
    back.rotation_euler.z = a
    seat.rotation_euler.z = a
    return seat


def build_dining(coll, ox, variant="dinner"):
    """variant: invitation/coat/dinner/empty/kitchen/dish/rude/loop."""
    room_shell(coll, ox, 7.0, 5.6, 3.0, "#3d322a", "#2c2118", "Dining")
    wood = mat("dining_wood", "#6e4f30", 0.65)
    dark_wood = mat("dining_dark_wood", "#3a2a1c", 0.7)
    # Rug + paintings + sideboard: lived-in, expensive, quiet.
    box(coll, "Rug", (ox, 0, 0.012), (3.4, 4.4, 0.024),
        mat("rug", "#5a2e2e", 0.95))
    for i, (px, pw) in enumerate(((-1.6, 1.1), (0.2, 1.4))):
        box(coll, f"Painting{i}", (ox + px, 2.70, 1.85), (pw, 0.06, 1.0),
            mat("painting_frame", "#8a6a34", 0.5))
        box(coll, f"PaintingArt{i}", (ox + px, 2.66, 1.85),
            (pw - 0.16, 0.04, 0.84),
            mat(f"painting_art{i}", ["#2e3a4a", "#4a3428"][i], 0.9))
    box(coll, "Sideboard", (ox - 2.9, 0.4, 0.55), (0.55, 2.2, 1.1), dark_wood)
    # Entry door (back-left) + kitchen doorway (back-right, dark).
    box(coll, "EntryDoor", (ox - 2.2, 2.72, 1.05), (0.95, 0.10, 2.1),
        dark_wood)
    cyl(coll, "EntryKnob", (ox - 1.85, 2.64, 1.02), 0.035, 0.06,
        mat("brass", "#b08a3e", 0.35), rot=(math.radians(90), 0, 0))
    box(coll, "KitchenOpening", (ox + 2.05, 2.74, 1.10), (1.05, 0.12, 2.2),
        mat("kitchen_dark", "#07080a", 1.0))
    box(coll, "KitchenFrame", (ox + 2.05, 2.68, 2.24), (1.2, 0.10, 0.10),
        dark_wood)
    # Cold spill from kitchen, stronger when the knife is heard.
    cold = 260 if variant == "kitchen" else 120
    light(coll, "KitchenCold", "SPOT", (ox + 2.05, 2.55, 2.0), cold,
          (0.62, 0.76, 1.0), target=(ox + 0.6, 0.4, 0.9), spot_deg=50)
    # Coat stand by the entry.
    cyl(coll, "CoatStand", (ox - 2.75, 2.15, 0.9), 0.035, 1.8, dark_wood)
    for i in range(4):
        a = i * math.pi / 2 + 0.4
        cyl(coll, f"CoatHook{i}",
            (ox - 2.75 + 0.14 * math.cos(a), 2.15 + 0.14 * math.sin(a), 1.68),
            0.018, 0.30, dark_wood,
            rot=(math.radians(65) * math.sin(a),
                 math.radians(65) * math.cos(a), 0))
    if variant in ("coat", "dinner", "empty", "kitchen", "dish",
                   "rude", "loop"):
        # Guest's coat on the stand (he took it himself).
        box(coll, "GuestCoat", (ox - 2.62, 2.15, 1.18), (0.34, 0.16, 0.95),
            mat("guest_coat", "#4a4238", 0.95))
    # Long table + runner.
    box(coll, "TableTop", (ox, 0, 0.74), (1.15, 2.7, 0.07), wood)
    box(coll, "TableRunner", (ox, 0, 0.782), (0.55, 2.45, 0.012),
        mat("runner", "#c9b18a", 0.95))
    for dx, dy in ((-0.48, -1.22), (0.48, -1.22), (-0.48, 1.22),
                   (0.48, 1.22)):
        box(coll, "TableLeg", (ox + dx, dy, 0.36), (0.08, 0.08, 0.72), wood)
    # Chairs: Hannibal head, guest foot, two each side.
    _chair(coll, ox, 0, 1.55, 0, wood)
    _chair(coll, ox, 0, -1.55, 180, wood)
    for sx in (-0.88, 0.88):
        for sy in (-0.62, 0.62):
            _chair(coll, ox, sx, sy, 90 if sx < 0 else -90, wood)
    # Place settings: plates, glasses, cutlery hints.
    plate_m = mat("plate", "#e8e2d4", 0.35)
    glass_m = mat("wine_glass", "#7a1f24", 0.15)
    places = [(0, 1.08), (0, -1.08), (-0.38, -0.62), (-0.38, 0.62),
              (0.38, -0.62), (0.38, 0.62)]
    cleared = variant in ("empty", "kitchen", "dish", "rude", "loop")
    for i, (px, py) in enumerate(places):
        if cleared and i >= 2:
            continue  # other places cleared: they are gone
        cyl(coll, f"Plate{i}", (ox + px, py, 0.79), 0.14, 0.025, plate_m,
            vertices=20)
        cyl(coll, f"Glass{i}", (ox + px + 0.20, py + 0.10, 0.86),
            0.038, 0.13, glass_m, vertices=12)
        box(coll, f"Cutlery{i}", (ox + px - 0.20, py, 0.79),
            (0.025, 0.20, 0.012), mat("silver", "#b9bcc2", 0.3))
    # Candles: the warm key source, visible in frame.
    candle_m = mat("candle", "#efe6d2", 0.6)
    flame_m = mat("flame", "#2a1503", 0.4, emission="#ffb45e",
                  emission_strength=5.0)
    for i, cy in enumerate((-0.55, 0.0, 0.55)):
        cyl(coll, f"Candle{i}", (ox, cy, 0.88), 0.028, 0.20, candle_m)
        cone(coll, f"Flame{i}", (ox, cy, 1.015), 0.016, 0.002, 0.07,
             flame_m, vertices=10)
    candle_light = light(coll, "CandleKey", "POINT", (ox, 0, 1.45),
                         150, (1.0, 0.68, 0.38))
    light(coll, "WarmKey", "SPOT", (ox + 1.7, -1.4, 2.6), 420,
          (1.0, 0.78, 0.52), target=(ox, 0.5, 1.05), spot_deg=48)
    light(coll, "ColdRim", "SPOT", (ox - 2.3, 2.5, 2.5), 320,
          (0.62, 0.76, 1.0), target=(ox, 0.8, 1.15), spot_deg=42)
    light(coll, "Fill", "POINT", (ox - 2.0, -2.1, 1.9), 26,
          (0.85, 0.82, 0.95))
    # Wine bottle + salt cellar (story props).
    bottle = cyl(coll, "WineBottle", (ox + 0.30, 0.78, 0.93), 0.045, 0.30,
                 mat("bottle", "#14261a", 0.25), vertices=14)
    cyl(coll, "BottleNeck", (ox + 0.30, 0.78, 1.12), 0.016, 0.10,
        mat("bottle", "#14261a", 0.25), vertices=10)
    cyl(coll, "SaltCellar", (ox + 0.25, 0.72, 0.81), 0.035, 0.06,
        mat("salt", "#e8e6e0", 0.5), vertices=12)
    props = {"candle_light": candle_light, "bottle": bottle}
    if variant == "invitation":
        card = box(coll, "Invitation", (ox, -0.15, 0.795),
                   (0.34, 0.24, 0.012), mat("invitation", "#efe6d2", 0.85),
                   rot=(0, 0, math.radians(-12)))
        for i in range(3):
            box(coll, f"InvitationLine{i}",
                (ox - 0.02, -0.20 + i * 0.055, 0.803),
                (0.22 - i * 0.04, 0.016, 0.004),
                mat("ink", "#2a2019", 0.8), rot=(0, 0, math.radians(-12)))
        props["invitation"] = card
    if variant in ("dish", "rude", "loop"):
        # Covered dish before the guest. Never opened on camera.
        dish = empty(coll, "CoveredDish", (ox, -1.02, 0.79))
        base = cyl(coll, "DishBase", (0, 0, 0.02), 0.21, 0.035,
                   mat("silver", "#b9bcc2", 0.28), vertices=24)
        dome = cone(coll, "DishDome", (0, 0, 0.13), 0.20, 0.055, 0.20,
                    mat("silver_dome", "#c6c9cf", 0.22), vertices=24)
        handle = cyl(coll, "DishHandle", (0, 0, 0.26), 0.028, 0.045,
                     mat("silver", "#b9bcc2", 0.28), vertices=12)
        for part in (base, dome, handle):
            part.parent = dish
        props["dish"] = dish
    if variant == "kitchen":
        # Knife + steel in the doorway, hands implied, cold glint.
        knife = empty(coll, "KnifePivot", (ox + 2.05, 2.45, 1.25))
        blade = box(coll, "KnifeBlade", (0, 0, 0), (0.035, 0.30, 0.055),
                    mat("blade", "#d4d7dc", 0.18),
                    rot=(math.radians(18), 0, math.radians(24)))
        steel = cyl(coll, "SharpeningSteel", (0.10, 0.02, -0.06),
                    0.014, 0.34, mat("steel", "#9a9da4", 0.25),
                    rot=(math.radians(72), 0, math.radians(-14)))
        for part in (blade, steel):
            part.parent = knife
        props["knife"] = knife
    return props


def candle_flicker(light_obj, frame_from, frame_to, base=150):
    """Subtle candle breathing; deterministic, never strobing."""
    frame, i = frame_from, 0
    while frame <= frame_to:
        light_obj.data.energy = base * (1.0 + 0.10 * math.sin(i * 1.7)
                                        + 0.05 * math.sin(i * 4.3))
        light_obj.data.keyframe_insert("energy", frame=frame)
        frame += 6
        i += 1
    light_obj.data.energy = base


# ---------------------------------------------------------------------------
# Cameras: one per shot, distance derived from shot_plan framing.
# (scene, target_a, dir_a, target_b, dir_b, fstop, end_factor)
# Hannibal seated face ~(0,1.50,1.22); guest ~(0,-1.50,1.22).
# ---------------------------------------------------------------------------
def _cam(scene, ta, dir_a, tb, dir_b, fstop=4.0, end_factor=1.0):
    assert fstop >= 4.0, "f-stop below 4 blurs faces"
    return {"scene": scene, "ta": ta, "dir_a": dir_a, "tb": tb,
            "dir_b": dir_b, "fstop": fstop, "end_factor": end_factor}


CAMERAS = {
    1: _cam(1, (0, -0.15, 0.80), (0.25, -1, 0.55),
            (0, -0.15, 0.80), (0.20, -1, 0.50), 4.5, 0.88),
    2: _cam(1, (0, 1.48, 1.24), (0.18, -1, 0.10),
            (0, 1.48, 1.24), (0.12, -1, 0.08), 5.6, 0.90),
    3: _cam(2, (-0.6, 0.9, 1.10), (-0.55, -1, 0.25),
            (-0.3, 0.9, 1.10), (-0.48, -1, 0.22), 5.6, 1.0),
    4: _cam(2, (-2.15, 2.05, 1.30), (0.55, -1, 0.15),
            (-2.15, 2.05, 1.30), (0.48, -1, 0.13), 4.0, 0.94),
    5: _cam(2, (0, 1.45, 1.18), (0.30, -1, 0.22),
            (0, 1.45, 1.18), (0.26, -1, 0.20), 4.0, 0.94),
    6: _cam(2, (0, 1.48, 1.24), (0.14, -1, 0.08),
            (0, 1.48, 1.24), (0.10, -1, 0.07), 5.6, 0.92),
    7: _cam(2, (0, -1.48, 1.22), (-0.30, 1, 0.12),
            (0, -1.48, 1.22), (-0.26, 1, 0.10), 4.5, 0.94),
    8: _cam(3, (0, -1.35, 1.12), (0.65, -0.75, 0.18),
            (0, -1.35, 1.12), (0.58, -0.82, 0.16), 4.0, 0.96),
    9: _cam(3, (0.25, 0.72, 0.82), (0.55, -1, 0.55),
            (0.25, 0.72, 0.82), (0.48, -1, 0.50), 4.5, 0.90),
    10: _cam(3, (0, 1.48, 1.26), (0.10, -1, 0.05),
             (0, 1.48, 1.26), (0.08, -1, 0.04), 5.6, 0.94),
    11: _cam(3, (0.28, -1.05, 0.88), (0.45, -1, 0.42),
             (0.28, -1.05, 0.88), (0.40, -1, 0.38), 4.5, 0.92),
    12: _cam(4, (0.35, -1.12, 0.80), (0.35, -1, 0.55),
             (0.35, -1.12, 0.80), (0.30, -1, 0.50), 4.5, 0.92),
    13: _cam(4, (0, -1.48, 1.15), (0.42, -1, 0.14),
             (0, -1.48, 1.15), (0.38, -1, 0.12), 4.0, 0.94),
    14: _cam(4, (0, -0.35, 1.00), (0.30, -1, 0.30),
             (0, -0.35, 1.00), (0.26, -1, 0.27), 5.6, 1.08),
    15: _cam(5, (2.05, 2.55, 1.25), (-0.35, -1, 0.12),
             (2.05, 2.55, 1.25), (-0.30, -1, 0.10), 4.0, 0.86),
    16: _cam(5, (2.05, 2.45, 1.25), (0.30, -1, 0.18),
             (2.05, 2.45, 1.25), (0.26, -1, 0.16), 5.6, 0.92),
    17: _cam(6, (1.35, 1.85, 1.15), (-0.45, -1, 0.16),
             (0.45, 1.45, 1.10), (-0.45, -1, 0.16), 4.0, 1.0),
    18: _cam(6, (0, -1.02, 0.88), (0.40, -1, 0.48),
             (0, -1.02, 0.88), (0.35, -1, 0.44), 4.5, 0.92),
    19: _cam(6, (0, 0.55, 1.08), (0.55, -1, 0.22),
             (0, 0.55, 1.08), (0.50, -1, 0.20), 4.5, 0.95),
    20: _cam(6, (0, 1.10, 1.10), (0.12, -1, 0.30),
             (0, 1.10, 1.10), (0.10, -1, 0.28), 4.0, 0.90),
    21: _cam(6, (0, 1.48, 1.24), (0.12, -1, 0.08),
             (0, 1.48, 1.24), (0.09, -1, 0.07), 5.6, 0.92),
    22: _cam(7, (0, 1.48, 1.24), (0.10, -1, 0.06),
             (0, 1.48, 1.24), (0.08, -1, 0.05), 5.6, 0.94),
    23: _cam(7, (0, 1.48, 1.24), (0.07, -1, 0.05),
             (0, 1.48, 1.24), (0.05, -1, 0.04), 5.6, 0.94),
    24: _cam(7, (0, 1.48, 1.24), (0.04, -1, 0.04),
             (0, 1.48, 1.24), (0.02, -1, 0.03), 5.6, 0.95),
    25: _cam(8, (0, -1.02, 0.90), (0.35, -1, 0.45),
             (0, -1.02, 0.90), (0.30, -1, 0.42), 4.5, 0.90),
    26: _cam(8, (0, 1.48, 1.24), (0.08, -1, 0.06),
             (0, 1.48, 1.24), (0.05, -1, 0.05), 5.6, 0.96),
}


def build_cameras(coll, focus_empty, horizontal=False):
    scene = bpy.context.scene
    for entry in TIMELINE:
        spec = CAMERAS[entry["index"]]
        ox = sp.SET_ORIGINS[spec["scene"]]
        data = bpy.data.cameras.new(f"Cam{entry['index']:02d}")
        data.lens = entry["lens_mm"]
        data.sensor_width = sp.SENSOR_WIDTH_MM
        data.sensor_height = sp.SENSOR_HEIGHT_MM
        try:
            data.sensor_fit = "HORIZONTAL" if horizontal else "VERTICAL"
        except Exception:
            pass
        data.clip_start = 0.05
        data.clip_end = 120
        try:
            data.dof.use_dof = True
            data.dof.aperture_fstop = spec["fstop"]
            data.dof.focus_object = focus_empty
        except Exception:
            pass
        cam = bpy.data.objects.new(f"Cam{entry['index']:02d}", data)
        coll.objects.link(cam)
        dist_a = entry["camera_distance_m"]
        dist_b = dist_a * spec["end_factor"]
        for frame, tgt_key, dir_key, dist in (
                (entry["start_frame"], "ta", "dir_a", dist_a),
                (entry["end_frame"], "tb", "dir_b", dist_b)):
            tgt = spec[tgt_key]
            direction = Vector(spec[dir_key]).normalized()
            loc = Vector(tgt) + direction * dist
            cam.location = (ox + loc.x, loc.y, loc.z)
            look_at(cam, (ox + tgt[0], tgt[1], tgt[2]))
            cam.keyframe_insert("location", frame=frame)
            cam.keyframe_insert("rotation_euler", frame=frame)
            focus_empty.location = (ox + tgt[0], tgt[1], tgt[2])
            focus_empty.keyframe_insert("location", frame=frame)
        marker = scene.timeline_markers.new(
            f"S{entry['scene']}_{entry['index']:02d}",
            frame=entry["start_frame"])
        marker.camera = cam
    print(f"    CAMERA CHECK {len(TIMELINE)} cameras, distances "
          f"{min(e['camera_distance_m'] for e in TIMELINE):.2f}-"
          f"{max(e['camera_distance_m'] for e in TIMELINE):.2f} m, "
          f"fills {min(e['fill'] for e in TIMELINE):.2f}-"
          f"{max(e['fill'] for e in TIMELINE):.2f} of frame height, "
          f"f-stop >= {min(c['fstop'] for c in CAMERAS.values()):.1f}")


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------
def build(out_dir, horizontal=False, stills=False, preset="final"):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    scene = bpy.context.scene
    root = bpy.data.collections.new("HANNIBAL")
    scene.collection.children.link(root)
    collections = {}
    for s in range(1, 9):
        coll = bpy.data.collections.new(
            f"S{s:02d}_{sp.SCENE_TITLES[s].replace(' ', '_')}")
        root.children.link(coll)
        collections[s] = coll
    cam_coll = bpy.data.collections.new("Cameras")
    root.children.link(cam_coll)
    focus = empty(cam_coll, "FocusTarget", (0, 0, 1.2))

    def spawn(key, spec_key, scene_no, pose_kind, loc, rot_z=0.0,
              seat_h=0.49):
        print(f"  character {key} ({spec_key}) scene {scene_no}")
        spec = (sp.CHARACTERS[spec_key] if spec_key in sp.CHARACTERS
                else sp.BG_CAST[int(spec_key[2:])])
        assert spec.get("style_mode") == "smooth", \
            "Hannibal episode is proven smooth style only"
        char = spawn_character(spec, key, collections[scene_no])
        pose(char, pose_kind, seat_h=seat_h)
        ox = sp.SET_ORIGINS[scene_no]
        place(char, (ox + loc[0], loc[1], loc[2]), rot_z)
        return char

    variants = {1: "invitation", 2: "coat", 3: "dinner", 4: "empty",
                5: "kitchen", 6: "dish", 7: "rude", 8: "loop"}
    props = {}
    for s in range(1, 9):
        print(f"SET {s} {sp.SCENE_TITLES[s]}")
        props[s] = build_dining(collections[s], sp.SET_ORIGINS[s],
                                variant=variants[s])
        first = min(e["index"] for e in TIMELINE if e["scene"] == s)
        last = max(e["index"] for e in TIMELINE if e["scene"] == s)
        candle_flicker(props[s]["candle_light"],
                       SHOT[first]["start_frame"],
                       SHOT[last]["end_frame"])

    # S1 invitation: Hannibal seated, guest not yet arrived in frame.
    han1 = spawn("S1Hannibal", "hannibal", 1, "sit", (0, 1.55, 0), 0)
    head_key(han1, SHOT[1]["start_frame"], pitch_deg=10)
    head_key(han1, SHOT[2]["start_frame"] + 10, pitch_deg=0)
    head_key(han1, SHOT[2]["end_frame"], pitch_deg=0)
    breathe(han1, SHOT[1]["start_frame"], SHOT[2]["end_frame"], 0.4)

    # S2 coat/mother: entry beat standing, then seated listening.
    han2a = spawn("S2HannibalEntry", "hannibal", 2, "gesture",
                  (-2.15, 2.05, 0), -35)
    guest2a = spawn("S2GuestEntry", "guest", 2, "stand",
                    (-1.55, 1.65, 0), 145)
    han2 = spawn("S2Hannibal", "hannibal", 2, "sit", (0, 1.55, 0), 0)
    guest2 = spawn("S2Guest", "guest", 2, "sit", (0, -1.55, 0), 180)
    # Entry pair drops below floor at the table cut (shot 5).
    for char in (han2a, guest2a):
        arm = char["armature"]
        arm.keyframe_insert("location", frame=SHOT[4]["end_frame"])
        arm.location.z -= 3.0
        arm.keyframe_insert("location", frame=SHOT[5]["start_frame"])
        set_linear(arm)
    head_key(han2, SHOT[5]["start_frame"], pitch_deg=4, yaw_deg=5)
    head_key(han2, SHOT[6]["start_frame"], pitch_deg=2, yaw_deg=0)
    head_key(han2, SHOT[6]["end_frame"], pitch_deg=2, yaw_deg=0)
    head_key(guest2, SHOT[7]["start_frame"], pitch_deg=8)
    head_key(guest2, SHOT[7]["end_frame"], pitch_deg=2)
    breathe(han2, SHOT[5]["start_frame"], SHOT[7]["end_frame"], 0.4)
    breathe(guest2, SHOT[5]["start_frame"], SHOT[7]["end_frame"], 0.7)

    # S3 small things: other guests present, laugh, salt, refill.
    han3 = spawn("S3Hannibal", "hannibal", 3, "sit", (0, 1.55, 0), 0)
    guest3 = spawn("S3Guest", "guest", 3, "sit", (0, -1.55, 0), 180)
    bg3a = spawn("S3Bg0", "bg0", 3, "sit", (-0.88, 0.62, 0), 90)
    bg3b = spawn("S3Bg1", "bg1", 3, "sit", (0.88, -0.62, 0), -90)
    head_key(guest3, SHOT[8]["start_frame"], pitch_deg=-8)
    head_key(guest3, SHOT[8]["start_frame"] + 18, pitch_deg=6)
    head_key(guest3, SHOT[8]["end_frame"], pitch_deg=10)  # reaching
    head_key(han3, SHOT[10]["start_frame"], pitch_deg=0, yaw_deg=0)
    head_key(han3, SHOT[11]["start_frame"], pitch_deg=6)
    bottle = props[3]["bottle"]
    bottle.rotation_euler.x = 0.0
    bottle.keyframe_insert("rotation_euler", frame=SHOT[11]["start_frame"])
    bottle.rotation_euler.x = math.radians(38)
    bottle.keyframe_insert("rotation_euler",
                           frame=SHOT[11]["start_frame"] + 24)
    bottle.rotation_euler.x = 0.0
    bottle.keyframe_insert("rotation_euler", frame=SHOT[11]["end_frame"])
    set_linear(bottle)
    for char in (han3, guest3, bg3a, bg3b):
        breathe(char, SHOT[8]["start_frame"], SHOT[11]["end_frame"], 0.6)

    # S4 empty chairs: guest alone; Hannibal absent (kitchen).
    guest4 = spawn("S4Guest", "guest", 4, "sit", (0, -1.55, 0), 180)
    head_key(guest4, SHOT[12]["start_frame"], pitch_deg=14, yaw_deg=10)
    head_key(guest4, SHOT[13]["start_frame"], pitch_deg=10, yaw_deg=-14)
    head_key(guest4, SHOT[14]["start_frame"], pitch_deg=2, yaw_deg=18)
    head_key(guest4, SHOT[14]["end_frame"], pitch_deg=2, yaw_deg=-18)
    breathe(guest4, SHOT[12]["start_frame"], SHOT[14]["end_frame"], 0.9)

    # S5 kitchen: guest waits at table edge of frame; knife moves.
    guest5 = spawn("S5Guest", "guest", 5, "sit", (0, -1.55, 0), 180)
    head_key(guest5, SHOT[15]["start_frame"], pitch_deg=2, yaw_deg=22)
    head_key(guest5, SHOT[16]["end_frame"], pitch_deg=4, yaw_deg=22)
    breathe(guest5, SHOT[15]["start_frame"], SHOT[16]["end_frame"], 0.8)
    knife = props[5]["knife"]
    ox5 = sp.SET_ORIGINS[5]
    for i, frame in enumerate(range(SHOT[15]["start_frame"] + 12,
                                    SHOT[16]["end_frame"] + 1, 18)):
        knife.location = (ox5 + 2.05 + (0.05 if i % 2 else -0.05),
                          2.45, 1.25)
        knife.keyframe_insert("location", frame=frame)
    set_linear(knife)

    # S6 covered dish: carrier walks (locked gait), seated Hannibal
    # takes over at shot 19; dish travels with the carrier, then
    # rests before the guest. Carrier/seated swap via floor drop.
    guest6 = spawn("S6Guest", "guest", 6, "sit", (0, -1.55, 0), 180)
    carrier = spawn("S6Carrier", "hannibal", 6, "stand",
                    (1.85, 2.25, 0), 0)
    han6 = spawn("S6Hannibal", "hannibal", 6, "sit", (0, 1.55, -3.0), 0)
    ox6 = sp.SET_ORIGINS[6]
    apply_walk(carrier, SHOT[17]["start_frame"], SHOT[18]["start_frame"],
               (ox6 + 1.85, 2.25, 0), (ox6 + 0.55, 1.30, 0),
               facing_deg_for_direction(-1.30, -0.95),
               facing_deg_for_direction(-1.30, -0.95),
               label="S6Hannibal carries dish")
    set_linear(carrier["armature"])
    dish = props[6]["dish"]
    dish.location = (ox6 + 1.55, 1.95, 1.02)
    dish.keyframe_insert("location", frame=SHOT[17]["start_frame"])
    dish.location = (ox6 + 0.25, 0.95, 1.00)
    dish.keyframe_insert("location", frame=SHOT[18]["start_frame"])
    dish.location = (ox6, -1.02, 0.79)
    dish.keyframe_insert("location", frame=SHOT[18]["end_frame"])
    dish.keyframe_insert("location", frame=SHOT[21]["end_frame"])
    set_linear(dish)
    arm_c = carrier["armature"]
    arm_c.keyframe_insert("location", frame=SHOT[18]["end_frame"])
    arm_c.location.z -= 3.0
    arm_c.keyframe_insert("location", frame=SHOT[19]["start_frame"])
    arm_h = han6["armature"]
    arm_h.keyframe_insert("location", frame=SHOT[18]["end_frame"])
    arm_h.location.z += 3.0
    arm_h.keyframe_insert("location", frame=SHOT[19]["start_frame"])
    set_linear(arm_c)
    set_linear(arm_h)
    head_key(guest6, SHOT[18]["start_frame"], pitch_deg=12)
    head_key(guest6, SHOT[20]["start_frame"], pitch_deg=4)
    head_key(han6, SHOT[21]["start_frame"], pitch_deg=3)
    breathe(guest6, SHOT[17]["start_frame"], SHOT[21]["end_frame"], 0.8)
    breathe(han6, SHOT[19]["start_frame"], SHOT[21]["end_frame"], 0.4)

    # S7 rude ECU + S8 loop: seated pair, almost no movement.
    for scene_no, first, last in ((7, 22, 24), (8, 25, 26)):
        han = spawn(f"S{scene_no}Hannibal", "hannibal", scene_no,
                    "sit", (0, 1.55, 0), 0)
        guest = spawn(f"S{scene_no}Guest", "guest", scene_no,
                      "sit", (0, -1.55, 0), 180)
        head_key(han, SHOT[first]["start_frame"], pitch_deg=5, yaw_deg=3)
        head_key(han, SHOT[last]["start_frame"], pitch_deg=3, yaw_deg=0)
        head_key(han, SHOT[last]["end_frame"], pitch_deg=3, yaw_deg=0)
        head_key(guest, SHOT[first]["start_frame"], pitch_deg=8)
        breathe(han, SHOT[first]["start_frame"],
                SHOT[last]["end_frame"], 0.35)
        breathe(guest, SHOT[first]["start_frame"],
                SHOT[last]["end_frame"], 0.8)

    # -- Cameras, timeline, render ------------------------------------
    print("CAMERAS + TIMELINE")
    build_cameras(cam_coll, focus, horizontal=horizontal)
    res = (sp.RESOLUTION_HORIZONTAL if horizontal
           else sp.RESOLUTION_VERTICAL)
    configure_render(scene, res, preset)
    preset_cfg = apply_render_preset(scene, res, preset)
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "Medium High Contrast"
    except Exception:
        pass
    vs = scene.view_settings
    vs.exposure = 0.0
    vs.keyframe_insert("exposure", frame=1)
    vs.keyframe_insert("exposure",
                       frame=SHOT[len(TIMELINE)]["start_frame"] + 30)
    vs.exposure = -7.0
    vs.keyframe_insert("exposure", frame=SHOT[len(TIMELINE)]["end_frame"])
    vs.exposure = 0.0
    world = bpy.data.worlds.new("HannibalWorld")
    scene.world = world
    try:
        world.use_nodes = True
        bg = next(n for n in world.node_tree.nodes
                  if n.type == "BACKGROUND")
        bg.inputs[0].default_value = (0.004, 0.003, 0.004, 1.0)
        bg.inputs[1].default_value = 1.0
    except Exception:
        pass

    def _compositor(with_glare):
        scene.use_nodes = True
        tree = scene.node_tree
        tree.nodes.clear()
        rl = tree.nodes.new("CompositorNodeRLayers")
        comp = tree.nodes.new("CompositorNodeComposite")
        if with_glare:
            glare = tree.nodes.new("CompositorNodeGlare")
            for attr, value in (("glare_type", "BLOOM"),
                                ("quality", "HIGH"),
                                ("threshold", 0.85), ("mix", -0.55)):
                if hasattr(glare, attr):
                    try:
                        setattr(glare, attr, value)
                    except Exception:
                        pass
            tree.links.new(rl.outputs["Image"], glare.inputs["Image"])
            tree.links.new(glare.outputs["Image"], comp.inputs["Image"])
        else:
            tree.links.new(rl.outputs["Image"], comp.inputs["Image"])
        if hasattr(scene.render, "use_compositing"):
            scene.render.use_compositing = True

    if not preset_cfg["compositor_glare"]:
        _set_guarded(scene.render, "use_compositing", False)
        print("  compositor glare OFF (preview preset)")
    else:
        try:
            _compositor(with_glare=True)
        except Exception as exc:
            print(f"  compositor glare skipped ({exc}); passthrough")
            try:
                _compositor(with_glare=False)
            except Exception as exc2:
                print(f"  compositor disabled ({exc2})")
                if hasattr(scene.render, "use_compositing"):
                    scene.render.use_compositing = False
    configure_render(scene, res, preset)
    scene.frame_set(1)
    if scene.timeline_markers:
        scene.camera = scene.timeline_markers[0].camera
    hide_all_helpers()
    render_check(scene)
    os.makedirs(out_dir, exist_ok=True)
    frames_dir = ("frames_preview" if preset == "preview" else "frames")
    os.makedirs(os.path.join(os.path.abspath(out_dir), frames_dir),
                exist_ok=True)
    blend_path = os.path.join(os.path.abspath(out_dir), "hannibal.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"    saved {blend_path}")
    if stills:
        render_stills(scene, out_dir)
        configure_render(scene, res, preset)
        scene.frame_set(1)
        if scene.timeline_markers:
            scene.camera = scene.timeline_markers[0].camera
        hide_all_helpers()
        render_check(scene)
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)
        print(f"    re-saved {blend_path} after stills")
    print(f"    {len(TIMELINE)} shots, {TOTAL_FRAMES} frames, "
          f"{sp.total_runtime_s():.1f}s @ {sp.FPS}fps, {res[0]}x{res[1]}")
    print("BUILD OK")


def main(argv):
    parser = argparse.ArgumentParser(description="Hannibal builder")
    parser.add_argument("--out", required=True)
    parser.add_argument("--horizontal", action="store_true")
    parser.add_argument("--stills", "--render-stills",
                        dest="stills", action="store_true",
                        help="also render proof stills (one per "
                             "scene, 8 total) to <out>/stills/")
    speed = parser.add_mutually_exclusive_group()
    speed.add_argument("--preview", dest="preset",
                       action="store_const", const="preview",
                       help="fast check render: 50%% res, 16 "
                            "samples, no raytracing/glare, "
                            "frames_preview/ output")
    speed.add_argument("--final", dest="preset",
                       action="store_const", const="final",
                       help="delivery render (default): 100%% "
                            "res, 64 samples, frames/ output")
    parser.set_defaults(preset="final")
    args = parser.parse_args(argv)
    problems = sp.validate()
    if problems:
        raise RuntimeError(f"shot plan invalid: {problems}")
    build(args.out, horizontal=args.horizontal,
          stills=args.stills, preset=args.preset)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
