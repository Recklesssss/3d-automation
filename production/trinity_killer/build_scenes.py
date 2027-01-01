"""TRINITY KILLER — Blender scene builder (runs INSIDE Blender 5.1).

Usage (repo root):
    blender --background --factory-startup --python \
        production/trinity_killer/build_scenes.py -- \
        --out build_output/trinity_killer --stills
    ... add --horizontal for 1920x1080 instead of 1080x1920.
    --stills also renders ONE still per scene (8 stills, mid-shot
    frame each, shot_plan.scene_still_frames) to stills/ so all
    scenes are gated at once before the 1860-frame render.

Design: ONE .blend, ONE timeline. The 8 sets are built side by
side along +X (40 m apart, local lights only — no sun, so sets do
not light each other). 27 cameras, one per shot in shot_plan.py,
bound to timeline markers; render the timeline and the edit cuts
itself. Characters are spawned with the real character_factory
builder steps 01-11 (same specs = same character every set;
hands/finger shape untouched — posing is pose-bone rotation only).

Defensive Blender 5.x API: cosmetic features (compositor glare,
view transform names, Eevee settings) are getattr/try guarded so
they can never crash the build; geometry/rig failures stay loud.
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
# Sets
# ---------------------------------------------------------------------------
def room_shell(coll, ox, w, d, h, wall_hex, floor_hex, name):
    wall = mat(f"{name}_wall", wall_hex, 0.95)
    floor = mat(f"{name}_floor", floor_hex, 0.6)
    plane(coll, f"{name}_Floor", (ox, 0, 0), (w, d), floor)
    box(coll, f"{name}_BackWall", (ox, d / 2, h / 2), (w, 0.15, h), wall)
    box(coll, f"{name}_LeftWall", (ox - w / 2, 0, h / 2), (0.15, d, h), wall)
    box(coll, f"{name}_RightWall", (ox + w / 2, 0, h / 2), (0.15, d, h), wall)
    box(coll, f"{name}_Ceiling", (ox, 0, h), (w, d, 0.15), wall)


def arcade_machine(coll, name, loc, rot_z, screen_hex, body_hex="#2e3040",
                   variant=0):
    # Screenshot 2027-01-01 103358: screens blown white blank,
    # side panel a white slab, coin door white. Cause: screen
    # emission 6.0 + inner trim 3.2 (both near-white after AgX +
    # glare) and full-height emissive side panels. Fix: dark
    # playfield at low emission with actual game content (sprites/
    # platforms/stars in varied hues), bezel + scanlines, side art
    # as shaded stacked bands + diagonal stripes + disc logo, and
    # a dark metal coin door. Emission stays <= ~1.6 so colour
    # survives tonemapping; per-cabinet practicals do the lighting.
    body = mat("arcade_body", body_hex, 0.55)
    bezel_m = mat("arcade_bezel", "#0c0d12", 0.4)
    screen = mat(f"screen_{screen_hex}", _shade(screen_hex, 0.16), 0.25,
                 emission=screen_hex, emission_strength=1.15)
    trim = mat(f"trim_{screen_hex}", _shade(screen_hex, 0.5), 0.4,
               emission=screen_hex, emission_strength=1.0)
    marquee = mat(f"marquee_{screen_hex}", _shade(screen_hex, 0.3), 0.4,
                  emission=screen_hex, emission_strength=1.35)
    grp = empty(coll, name, loc)
    grp.rotation_euler.z = rot_z
    parts = [
        box(coll, f"{name}_Body", (0, 0, 0.925), (0.74, 0.82, 1.85), body),
        # Bezel frame proud of the body, screen recessed inside it.
        box(coll, f"{name}_Bezel", (0, -0.395, 1.26), (0.68, 0.07, 0.82),
            bezel_m, rot=(math.radians(-10), 0, 0)),
        box(coll, f"{name}_Screen", (0, -0.415, 1.26), (0.56, 0.04, 0.66),
            screen, rot=(math.radians(-10), 0, 0)),
        box(coll, f"{name}_Marquee", (0, -0.37, 1.74), (0.70, 0.07, 0.28),
            marquee),
        box(coll, f"{name}_Deck", (0, -0.52, 0.84), (0.70, 0.34, 0.07), body,
            rot=(math.radians(10), 0, 0)),
        box(coll, f"{name}_DeckGlow", (0, -0.66, 0.80), (0.62, 0.04, 0.05),
            trim),
    ]
    # Marquee letter-bars: dark gaps read as title text at distance.
    for i, dx in enumerate((-0.22, -0.07, 0.09, 0.23)):
        parts.append(box(coll, f"{name}_MarqueeBar{i}",
                         (dx, -0.415, 1.74), (0.09, 0.02, 0.15), bezel_m))
    # --- Screen content, placed on the tilted screen plane. ---
    # Screen centre C, tilt -10 deg about X: right=(1,0,0),
    # up=(0,sin10,cos10), front normal=(0,-cos10,sin10).
    tilt = math.radians(-10)
    up = (0.0, -math.sin(tilt), math.cos(tilt))
    normal = (0.0, -math.cos(tilt), -math.sin(tilt))
    centre = (0.0, -0.415, 1.26)

    def on_screen(dx, dz, lift=0.032):
        return (centre[0] + dx,
                centre[1] + up[1] * dz + normal[1] * lift,
                centre[2] + up[2] * dz + normal[2] * lift)

    sprite_hexes = ["#fbbf24", "#fb7185", "#34d399", "#22d3ee",
                    "#e879f9", "#f8fafc"]
    sprite_mats = [mat(f"sprite_{h}", _shade(h, 0.55), 0.4,
                       emission=h, emission_strength=1.25)
                   for h in sprite_hexes]
    # Deterministic per-cabinet layout (variant seed): cabinets
    # show different games, build stays reproducible.
    seed = variant * 37 + 11

    def rnd(n):
        return ((seed * (n + 3) * 2654435761) % 1000) / 1000.0

    # Ground/platform strips + score dots along the top.
    for i, (dz, w) in enumerate(((-0.27, 0.52), (-0.10, 0.30),
                                 (0.08, 0.36))):
        parts.append(box(
            coll, f"{name}_Platform{i}",
            on_screen((rnd(i) - 0.5) * 0.14, dz), (w, 0.015, 0.035),
            sprite_mats[(variant + i) % len(sprite_mats)],
            rot=(tilt, 0, 0)))
    for i in range(5):
        parts.append(box(coll, f"{name}_ScoreDot{i}",
                         on_screen(-0.20 + i * 0.10, 0.28),
                         (0.045, 0.015, 0.045),
                         sprite_mats[(variant + 2) % len(sprite_mats)],
                         rot=(tilt, 0, 0)))
    # Player sprite: body + head blocks on the ground strip.
    px = -0.16 + rnd(7) * 0.30
    parts.append(box(coll, f"{name}_Player", on_screen(px, -0.19),
                     (0.07, 0.02, 0.11),
                     sprite_mats[(variant + 1) % len(sprite_mats)],
                     rot=(tilt, 0, 0)))
    parts.append(box(coll, f"{name}_PlayerHead", on_screen(px, -0.105),
                     (0.055, 0.02, 0.055), sprite_mats[5], rot=(tilt, 0, 0)))
    # Enemy discs + star dots scattered in the playfield.
    for i in range(3):
        parts.append(cyl(
            coll, f"{name}_Enemy{i}",
            on_screen(-0.20 + rnd(10 + i) * 0.40,
                      -0.02 + rnd(20 + i) * 0.22),
            0.035, 0.018, sprite_mats[(variant + 3 + i) % len(sprite_mats)],
            rot=(math.radians(80), 0, 0), vertices=12))
    for i in range(6):
        parts.append(box(
            coll, f"{name}_Star{i}",
            on_screen(-0.24 + rnd(30 + i) * 0.48,
                      -0.24 + rnd(40 + i) * 0.50, lift=0.028),
            (0.018, 0.012, 0.018), sprite_mats[5], rot=(tilt, 0, 0)))
    # Scanlines: thin dark strips over the content.
    for i in range(5):
        parts.append(box(coll, f"{name}_Scanline{i}",
                         on_screen(0, -0.24 + i * 0.12, lift=0.045),
                         (0.54, 0.008, 0.014), bezel_m, rot=(tilt, 0, 0)))
    # --- Side art: shaded gradient bands + diagonal stripes. ---
    for side, sx in (("L", -0.385), ("R", 0.385)):
        for i, (zc, factor) in enumerate(((0.42, 0.22), (0.92, 0.42),
                                          (1.42, 0.68))):
            band = mat(f"sideart_{screen_hex}_{i}",
                       _shade(screen_hex, factor), 0.55,
                       emission=screen_hex,
                       emission_strength=0.10 + 0.10 * i)
            parts.append(box(coll, f"{name}_Side{side}Band{i}",
                             (sx, -0.08, zc), (0.03, 0.58, 0.50), band))
        for i, zc in enumerate((0.62, 1.02, 1.42)):
            parts.append(box(coll, f"{name}_Side{side}Stripe{i}",
                             (sx, -0.08, zc), (0.035, 0.72, 0.11),
                             trim if i % 2 == 0 else bezel_m,
                             rot=(math.radians(26), 0, 0)))
        parts.append(cyl(coll, f"{name}_Side{side}Logo",
                         (sx, -0.08, 1.58), 0.15, 0.04, trim,
                         rot=(0, math.radians(90), 0), vertices=20))
    # --- Coin door: dark metal, amber slots, dark return. ---
    coin_m = mat("coin_door", "#23242c", 0.45)
    slot_m = mat("coin_slot", "#3a2408", 0.4, emission="#fbbf24",
                 emission_strength=1.1)
    parts.append(box(coll, f"{name}_CoinDoor", (0, -0.425, 0.42),
                     (0.34, 0.04, 0.44), coin_m))
    for i, dx in enumerate((-0.08, 0.08)):
        parts.append(box(coll, f"{name}_CoinSlot{i}", (dx, -0.45, 0.52),
                         (0.05, 0.02, 0.10), slot_m))
    parts.append(box(coll, f"{name}_CoinReturn", (0, -0.45, 0.30),
                     (0.16, 0.02, 0.09), bezel_m))
    # --- Controls: joystick + coloured buttons on the deck. ---
    parts.append(cyl(coll, f"{name}_Stick", (-0.16, -0.56, 0.93),
                     0.012, 0.11, bezel_m, rot=(math.radians(10), 0, 0),
                     vertices=8))
    parts.append(cyl(coll, f"{name}_StickBall", (-0.16, -0.57, 1.00),
                     0.032, 0.06, sprite_mats[1], vertices=12))
    for i, dx in enumerate((0.02, 0.13, 0.24)):
        parts.append(cyl(coll, f"{name}_Button{i}", (dx, -0.57, 0.885),
                         0.028, 0.025,
                         sprite_mats[(variant + i) % len(sprite_mats)],
                         rot=(math.radians(10), 0, 0), vertices=12))
    for part in parts:
        part.parent = grp
    return screen


def build_arcade(coll, ox, cold=False):
    room_shell(coll, ox, 13, 9, 3.4, "#1c1e26", "#14151c", "Arcade")
    screens = []
    palette = ["#22d3ee", "#e879f9", "#fbbf24", "#34d399", "#818cf8",
               "#fb7185"]
    for i, x in enumerate((-4.8, -3.6, -2.4, -1.2, 0.0, 1.2, 2.4, 3.6)):
        hex_col = palette[i % len(palette)]
        screens.append(arcade_machine(
            coll, f"Cabinet{i}", (ox + x, 3.4, 0), 0, hex_col,
            variant=i))
        # Coloured practical per machine: screen glow on the
        # player's hands/face/deck (still_0172 had none).
        light(coll, f"CabinetGlow{i}", "POINT",
              (ox + x, 2.78, 1.32), 9,
              cf._hex_to_linear(hex_col)[:3])
    for i, y in enumerate((1.6, 0.2, -1.2)):
        screens.append(arcade_machine(
            coll, f"CabinetSide{i}", (ox - 5.6, y, 0),
            math.radians(90), palette[(i + 2) % len(palette)],
            variant=i + 3))
    # Exit door on the right wall + sign. Frame_0632: the exit
    # end of the arcade was a black void -- door/sign barely
    # read, no light on the walk path (all practicals sit at the
    # cabinet row, y=2.6). Dress the exit: lighter door with
    # frame trim + push bar + porthole glow, brighter sign with
    # dark letter bars, and dedicated exit practicals below.
    door_mat = mat("exit_door", "#454b57", 0.65)
    door = box(coll, "ExitDoor", (ox + 6.35, -0.6, 1.05),
               (0.1, 1.05, 2.1), door_mat)
    trim_m = mat("exit_trim", "#6b7280", 0.5, emission="#34d399",
                 emission_strength=0.35)
    for name, loc, size in (
            ("ExitFrameTop", (ox + 6.28, -0.6, 2.14), (0.08, 1.21, 0.09)),
            ("ExitFrameL", (ox + 6.28, -1.16, 1.05), (0.08, 0.09, 2.18)),
            ("ExitFrameR", (ox + 6.28, -0.04, 1.05), (0.08, 0.09, 2.18))):
        box(coll, name, loc, size, trim_m)
    box(coll, "ExitPushBar", (ox + 6.26, -0.6, 1.02),
        (0.06, 0.82, 0.07), mat("exit_bar", "#9aa1ad", 0.35))
    porthole = mat("exit_porthole", "#1a1408", 0.4,
                   emission="#ffd9a0", emission_strength=1.6)
    box(coll, "ExitPorthole", (ox + 6.29, -0.6, 1.62),
        (0.05, 0.30, 0.42), porthole)
    sign = mat("exit_sign", "#0b2e22", 0.4, emission="#34d399",
               emission_strength=3.0)
    box(coll, "ExitSign", (ox + 6.3, -0.6, 2.32), (0.08, 0.7, 0.22), sign)
    # Dark letter bars on the sign face so it reads EXIT, not a
    # blank green slab (frame_0632 top-right).
    letter_m = mat("exit_letters", "#06110c", 0.6)
    for i, dy in enumerate((-0.24, -0.08, 0.08, 0.24)):
        box(coll, f"ExitLetter{i}", (ox + 6.25, -0.6 + dy, 2.32),
            (0.03, 0.09, 0.14), letter_m)
    # Neon wall strips + floor guide strips: colour depth so the
    # wide shot is not a dark band between empty floor/ceiling.
    neon_m = mat("neon_magenta", "#140812", 0.4, emission="#e879f9",
                 emission_strength=1.7)
    neon_c = mat("neon_cyan", "#081214", 0.4, emission="#22d3ee",
                 emission_strength=1.7)
    box(coll, "NeonBackTop", (ox, 4.4, 2.85), (8.4, 0.06, 0.16), neon_m)
    box(coll, "NeonBackLow", (ox, 4.4, 2.55), (8.4, 0.06, 0.08), neon_c)
    # Floor strips dimmer + thinner than wall neon: at full
    # strength the magenta strip dominated frame_0632's exit
    # shot as a glowing diagonal across a black floor.
    floor_m = mat("floor_strip_magenta", "#140812", 0.5,
                  emission="#e879f9", emission_strength=0.55)
    floor_c = mat("floor_strip_cyan", "#081214", 0.5,
                  emission="#22d3ee", emission_strength=0.55)
    box(coll, "FloorStripA", (ox, 1.85, 0.012), (9.5, 0.045, 0.024),
        floor_c)
    box(coll, "FloorStripB", (ox, -0.7, 0.012), (9.5, 0.045, 0.024),
        floor_m)
    # Foreground change machine: depth edge for the wide/track
    # shots (global rule: foreground depth, never flat backs).
    box(coll, "ChangeMachine", (ox - 2.3, 1.05, 0.58), (0.55, 0.45, 1.16),
        mat("change_body", "#33364a", 0.55))
    box(coll, "ChangeGlow", (ox - 2.3, 0.81, 0.95), (0.42, 0.04, 0.3),
        neon_c)
    # Practicals: coloured points + dim ceiling areas. Row glow
    # reduced (still_0172 floor was a blown purple wash while
    # people stayed dark); per-cabinet practicals do the work.
    cols = [(0.2, 0.8, 1.0), (1.0, 0.3, 0.9), (1.0, 0.7, 0.25)]
    for i, x in enumerate((-3.5, 0.0, 3.5)):
        light(coll, f"ArcadeGlow{i}", "POINT", (ox + x, 2.6, 2.0),
              130 if not cold else 85, cols[i])
    light(coll, "ArcadeCeiling", "AREA", (ox, -1, 3.3), 110,
          (0.75, 0.82, 1.0) if cold else (0.9, 0.9, 1.0),
          target=(ox, -1, 0), size=5)
    light(coll, "ArcadeRim", "SPOT", (ox + 4.5, 4.0, 2.8), 380,
          (0.6, 0.75, 1.0), target=(ox, 0, 1.2), spot_deg=50)
    # Exit practicals (frame_0632 black void): a cold spot over
    # the exit walk path, a green sign-glow point at the door,
    # and a rim from the door so Arthur/boy silhouettes read
    # against the dark as they cross to it. Colder than the
    # cabinet row, per script (light cools toward exit).
    light(coll, "ExitPathSpot", "SPOT", (ox + 4.2, -1.9, 3.1), 520,
          (0.72, 0.84, 1.0), target=(ox + 4.0, -0.5, 0.9),
          spot_deg=55)
    light(coll, "ExitSignGlow", "POINT", (ox + 5.85, -0.6, 2.3), 26,
          (0.25, 0.95, 0.62))
    light(coll, "ExitRim", "SPOT", (ox + 6.1, -0.6, 2.55), 420,
          (0.65, 0.9, 0.85), target=(ox + 3.4, -0.45, 1.1),
          spot_deg=48)
    light(coll, "ExitFill", "POINT", (ox + 2.6, -2.6, 1.7), 30,
          (0.7, 0.8, 1.0))
    return screens, door


def flicker(screen_mats, frame_from, frame_to):
    for i, m in enumerate(screen_mats):
        if not m.node_tree:
            continue
        bsdf = next((n for n in m.node_tree.nodes
                     if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None or "Emission Strength" not in bsdf.inputs:
            continue
        sock = bsdf.inputs["Emission Strength"]
        frame = frame_from + (i % 7)
        while frame <= frame_to:
            sock.default_value = 1.0 + 0.5 * ((frame // 9 + i) % 3) / 2
            sock.keyframe_insert("default_value", frame=frame)
            frame += 9



def family_photo(coll, name, x, y, z, w, h, figures=2,
                 tilt_deg=0.0, yaw_deg=0.0):
    """Framed photo: muted backdrop + dark silhouette figures.

    Preview polish: inners were blank #d8cfc0 slabs reading as
    white rectangles. Silhouettes (head disc + shoulders) on a
    desaturated ground read as a family photo at video scale.
    Figures face -Y (toward camera); tilt/yaw for the staged
    table photo. Silhouette parts are offset -Y from backdrop.
    """
    rot = (math.radians(tilt_deg), 0, math.radians(yaw_deg))
    box(coll, name, (x, y, z), (w, 0.03, h),
        mat("photo_ground", "#8a7f72", 0.95), rot=rot)
    sil = mat("photo_silhouette", "#2e2a33", 0.95)
    # Local offsets rotated by yaw around Z (tilt is small).
    cy, sy = math.cos(math.radians(yaw_deg)), math.sin(
        math.radians(yaw_deg))

    def place(dx, dy, dz):
        return (x + dx * cy - dy * sy, y + dx * sy + dy * cy, z + dz)

    spread = w * 0.52
    for i in range(figures):
        fx = 0.0 if figures == 1 else -spread / 2 + spread * i / (
            figures - 1)
        fh = h * (0.62 if i % 2 == 0 else 0.52)  # adult / child
        head_r = w * 0.11
        cyl(coll, f"{name}Head{i}",
            place(fx, -0.028, -h / 2 + fh - head_r),
            head_r, 0.02, sil,
            rot=(math.radians(90 + tilt_deg), 0,
                 math.radians(yaw_deg)), vertices=14)
        box(coll, f"{name}Body{i}",
            place(fx, -0.028, -h / 2 + (fh - head_r * 1.6) / 2),
            (w * 0.30, 0.02, fh - head_r * 1.6), sil, rot=rot)


def build_locked_room(coll, ox):
    room_shell(coll, ox, 5.5, 5, 2.9, "#4a505c", "#3a3e46", "LockedRoom")  # polish: lifted, still cold
    bed_m = mat("bed_frame", "#4a4238", 0.8)
    sheet = mat("sheet", "#b8bcc2", 0.95)
    box(coll, "BedFrame", (ox - 1.6, 1.2, 0.28), (1.1, 2.3, 0.35), bed_m)
    box(coll, "Mattress", (ox - 1.6, 1.2, 0.52), (1.02, 2.2, 0.16), sheet)
    box(coll, "Pillow", (ox - 1.6, 2.05, 0.64), (0.62, 0.42, 0.13),
        mat("pillow", "#d8dbe0", 0.95))
    # Locked door with light slit beneath.
    box(coll, "LockedDoor", (ox + 2.0, 2.42, 1.05), (1.0, 0.1, 2.1),
        mat("locked_door", "#54483c", 0.8))
    cyl(coll, "DoorHandle", (ox + 1.62, 2.32, 1.02), 0.028, 0.16,
        mat("handle_metal", "#9a9da4", 0.35), rot=(math.radians(90), 0, 0))
    slit = mat("door_slit", "#101014", 0.4, emission="#ffd9a0",
               emission_strength=3.0)
    box(coll, "DoorLightSlit", (ox + 2.0, 2.36, 0.025), (0.96, 0.05, 0.05),
        slit)
    # Cowboy pajamas folded neat on a chair — the held insert.
    box(coll, "ChairSeat", (ox + 0.9, 0.4, 0.46), (0.46, 0.46, 0.06), bed_m)
    for dx, dy in ((-0.19, -0.19), (0.19, -0.19), (-0.19, 0.19),
                   (0.19, 0.19)):
        box(coll, "ChairLeg", (ox + 0.9 + dx, 0.4 + dy, 0.23),
            (0.05, 0.05, 0.46), bed_m)
    pj = mat("pajamas", "#c4dcee", 0.95)  # polish: pale, reads in dim room
    pj_trim = mat("pajama_trim", "#a85a3a", 0.9)
    box(coll, "PajamasFolded", (ox + 0.9, 0.4, 0.545), (0.38, 0.34, 0.11), pj)
    box(coll, "PajamasFoldTop", (ox + 0.9, 0.4, 0.615), (0.34, 0.3, 0.04), pj)
    box(coll, "PajamaTrim", (ox + 0.9, 0.225, 0.58), (0.38, 0.02, 0.05),
        pj_trim)
    # Cowboy pattern: trim diamonds + buttons on the top fold,
    # so the insert reads "cowboy pajamas", not a dark box.
    for i, dx in enumerate((-0.11, 0.0, 0.11)):
        for dy in (-0.08, 0.05):
            box(coll, f"PajamaStar{i}", (ox + 0.9 + dx, 0.4 + dy, 0.638),
                (0.045, 0.045, 0.008), pj_trim,
                rot=(0, 0, math.radians(45)))
    for i, dy in enumerate((-0.11, -0.04, 0.03, 0.10)):
        cyl(coll, f"PajamaButton{i}", (ox + 0.9, 0.4 + dy, 0.64),
            0.012, 0.01, pj_trim, vertices=10)
    # Sparse lived-in props: folded blanket at bed foot, rug,
    # tally marks scratched by the door (someone counted days).
    box(coll, "BedBlanket", (ox - 1.6, 0.42, 0.64), (1.0, 0.55, 0.09),
        mat("blanket", "#6e5a6e", 1.0))
    box(coll, "LockedRug", (ox - 0.2, 0.2, 0.02), (2.2, 1.6, 0.03),
        mat("locked_rug", "#54424a", 1.0))
    tally = mat("tally_marks", "#22242a", 0.95)
    for i in range(9):
        box(coll, f"TallyMark{i}", (ox + 1.15 + (i % 5) * 0.07,
                                    2.44, 1.55 - (i // 5) * 0.22),
            (0.018, 0.02, 0.16), tally,
            rot=(0, 0, math.radians(38 if i % 5 == 4 else 4)))
    light(coll, "LockedKey", "SPOT", (ox - 0.5, -0.5, 2.8), 840,
          (0.82, 0.88, 1.0), target=(ox - 0.8, 0.8, 0.6), spot_deg=55)
    light(coll, "LockedFill", "POINT", (ox + 1.8, -1.6, 2.2), 58,
          (0.7, 0.78, 1.0))
    # Warm spill from the door slit across the floor.
    light(coll, "DoorSlitGlow", "POINT", (ox + 2.0, 2.05, 0.18), 14,
          (1.0, 0.80, 0.52))
    light(coll, "LockedRim", "SPOT", (ox + 2.2, 2.2, 2.4), 260,
          (1.0, 0.85, 0.6), target=(ox - 1.4, 1.4, 0.9), spot_deg=40)


def build_table_room(coll, ox, staged=False):
    room_shell(coll, ox, 6, 5.5, 2.9, "#443c34", "#33291f", "TableRoom")
    wood = mat("table_wood", "#8a6a48", 0.75)  # polish: was near-black in frame
    box(coll, "TableTop", (ox, 0, 0.74), (2.3, 1.35, 0.07), wood)
    # Pale runner down the middle: tabletop catches the practical
    # and reads as a surface, not a black slab (42-45s polish).
    box(coll, "TableRunner", (ox, 0, 0.782), (1.9, 0.62, 0.012),
        mat("table_runner", "#c9b18a", 0.95))
    for dx, dy in ((-1.05, -0.58), (1.05, -0.58), (-1.05, 0.58),
                   (1.05, 0.58)):
        box(coll, "TableLeg", (ox + dx, dy, 0.36), (0.08, 0.08, 0.72), wood)
    for side in (-1, 1):
        box(coll, "ChairSeat", (ox, side * 1.05, 0.46), (0.48, 0.46, 0.06),
            wood)
        box(coll, "ChairBack", (ox, side * 1.28, 0.82), (0.48, 0.06, 0.78),
            wood)
    # Circular toy-train track: torus rails + ties.
    rail = mat("track_rail", "#8a8d94", 0.35)
    for radius in (0.52, 0.60):
        bpy.ops.mesh.primitive_torus_add(
            major_radius=radius, minor_radius=0.012,
            major_segments=48, minor_segments=6,
            location=(ox, 0, 0.80))
        _link(bpy.context.active_object, coll).name = "TrackRail"
        bpy.context.active_object.data.materials.append(rail)
    tie_m = mat("track_tie", "#4a3421", 0.9)
    for i in range(24):
        a = 2 * math.pi * i / 24
        box(coll, f"TrackTie{i}",
            (ox + 0.56 * math.cos(a), 0.56 * math.sin(a), 0.79),
            (0.16, 0.045, 0.018), tie_m, rot=(0, 0, a))
    # Train on a rotating parent: loco + cab + two cars.
    train = empty(coll, "TrainPivot", (ox, 0, 0.80))
    loco_m = mat("train_red", "#8a2f2f", 0.55)
    car_m = mat("train_blue", "#33527e", 0.55)
    parts = [
        box(coll, "LocoBody", (0.56, 0, 0.07), (0.09, 0.24, 0.09), loco_m),
        box(coll, "LocoCab", (0.56, -0.07, 0.14), (0.1, 0.1, 0.09), loco_m),
        cyl(coll, "LocoStack", (0.56, 0.09, 0.14), 0.022, 0.07,
            mat("train_black", "#1c1c22", 0.5)),
        box(coll, "Car1", (0.50, -0.24, 0.06), (0.09, 0.18, 0.08), car_m),
        box(coll, "Car2", (0.40, -0.40, 0.06), (0.09, 0.18, 0.08), car_m),
    ]
    for part in parts:
        part.parent = train
    if staged:
        # Staged-family objects Arthur arranges (scene 6).
        box(coll, "ToyHouse", (ox - 0.85, 0.25, 0.86), (0.34, 0.3, 0.2),
            mat("toy_house", "#c9b18a", 0.9))
        box(coll, "ToyRoof", (ox - 0.85, 0.25, 1.0), (0.4, 0.36, 0.07),
            mat("toy_roof", "#8a4a3a", 0.9))
        frame = box(coll, "PhotoFrame", (ox + 0.85, 0.3, 0.9),
                    (0.3, 0.03, 0.38), mat("photo_frame", "#2a2019", 0.6),
                    rot=(math.radians(-10), 0, math.radians(-18)))
        family_photo(coll, "StagedPhoto", ox + 0.85, 0.285, 0.9,
                     0.24, 0.31, figures=2, tilt_deg=-10, yaw_deg=-18)
        for i, dx in enumerate((-0.3, 0.0, 0.3)):
            cyl(coll, f"ToyFigure{i}", (ox + dx, -0.42, 0.85), 0.035, 0.16,
                mat(f"toy_fig{i}", ["#b53a3a", "#33527e", "#4e7a52"][i],
                    0.8))
    # Warm practical island above table + cold rim.
    cyl(coll, "LampShade", (ox, 0, 2.05), 0.34, 0.3,
        mat("lamp_shade", "#5a4a3a", 0.7), vertices=16)
    bulb = mat("bulb", "#201408", 0.3, emission="#ffb45e",
               emission_strength=4.0)
    cyl(coll, "LampBulb", (ox, 0, 1.92), 0.07, 0.1, bulb)
    light(coll, "TableKey", "POINT", (ox, 0, 1.85), 320, (1.0, 0.72, 0.42))
    # Low practical bounce onto the tabletop/runner itself.
    light(coll, "TableTopGlow", "POINT", (ox, -0.2, 1.35), 85,
          (1.0, 0.78, 0.52))
    light(coll, "TableRim", "SPOT", (ox - 2.4, 2.4, 2.5), 300,
          (0.65, 0.78, 1.0), target=(ox, 0.6, 1.0), spot_deg=45)
    light(coll, "TableFill", "POINT", (ox + 2.2, -2.0, 2.0), 22,
          (0.8, 0.85, 1.0))
    return train


def concrete_material():
    """Darker grey concrete with procedural noise (screenshot
    2027-01-01 103933: slab read flat white). Node wiring is
    guarded -- any API surprise falls back to the flat material,
    never a crashed build."""
    m = mat("concrete", "#6f7276", 0.95)
    try:
        tree = m.node_tree
        bsdf = next(n for n in tree.nodes
                    if n.type == "BSDF_PRINCIPLED")
        noise = tree.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 5.0
        noise.inputs["Detail"].default_value = 4.0
        noise.inputs["Roughness"].default_value = 0.8
        ramp = tree.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.25
        ramp.color_ramp.elements[0].color = (0.16, 0.165, 0.175, 1.0)
        ramp.color_ramp.elements[1].position = 0.8
        ramp.color_ramp.elements[1].color = (0.34, 0.35, 0.37, 1.0)
        tree.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        tree.links.new(ramp.outputs["Color"],
                       bsdf.inputs["Base Color"])
        bump = tree.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.25
        bump.inputs["Distance"].default_value = 0.02
        tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    except Exception as exc:
        print(f"  concrete noise skipped ({exc}); flat material")
    return m


def build_foundation(coll, ox):
    # Screenshot 103933: empty slab, black sky, white concrete,
    # floating rebar sticks. Fix: dusk backdrop bands (world stays
    # near-black for the interiors, so the sky is a local set
    # piece), darker noise concrete, a proper rebar grid lying in
    # a trench strip + tied starter bars, site props for scale,
    # and a low warm key for long shadows. Arthur himself is
    # spawned in build() at the slab edge (same spec as elsewhere).
    ground = mat("site_ground", "#554a40", 1.0)
    plane(coll, "SiteGround", (ox, 0, 0), (30, 22), ground)
    # Dusk sky: stacked emissive bands, orange horizon to deep
    # blue. Low emission so it reads as sky, not a lightbox.
    # 36 interpolated bands (shot_plan.dusk_sky_bands): adjacent
    # colour steps <= ~12/255, no hard stripes (preview polish).
    for i, (z0, z1, hex_col, strength) in enumerate(
            sp.dusk_sky_bands()):
        band = mat(f"dusk_sky_{i}", _shade(hex_col, 0.6), 1.0,
                   emission=hex_col, emission_strength=strength)
        box(coll, f"DuskSky{i}", (ox, 11.0, (z0 + z1) / 2),
            (36, 0.2, (z1 - z0) + 0.02), band)
    concrete = concrete_material()
    wood = mat("formwork", "#8a6e4a", 0.9)
    # Foundation slab + formwork + dark space beneath the edge.
    box(coll, "FoundationSlab", (ox, 0.6, 0.55), (7.5, 5.5, 0.35), concrete)
    box(coll, "UnderSlabDark", (ox, -2.05, 0.2), (7.5, 0.25, 0.4),
        mat("under_dark", "#0c0c0e", 1.0))
    for x in (-3.75, 3.75):
        box(coll, "FormworkSide", (ox + x, 0.6, 0.45), (0.12, 5.6, 0.9), wood)
    box(coll, "FormworkFront", (ox, -2.2, 0.45), (7.6, 0.12, 0.9), wood)
    # Rebar grid in a dark trench strip on the slab (right of
    # Arthur's spot at the left edge): longitudinal bars under
    # cross bars, all lying flat -- no floating sticks.
    rebar = mat("rebar", "#5a4a42", 0.55)
    box(coll, "RebarTrench", (ox + 1.15, -1.55, 0.735), (4.7, 1.05, 0.03),
        mat("trench_dark", "#2e2a26", 1.0))
    for i in range(5):
        cyl(coll, f"RebarLong{i}", (ox + 1.15, -1.95 + i * 0.2, 0.765),
            0.016, 4.55, rebar, rot=(0, math.radians(90), 0), vertices=8)
    for i in range(12):
        cyl(coll, f"RebarCross{i}", (ox - 0.95 + i * 0.39, -1.55, 0.79),
            0.016, 0.95, rebar, rot=(math.radians(90), 0, 0), vertices=8)
    # Wall starter bars along the back edge, bases in the slab,
    # tied by a horizontal bar so they read as construction.
    for i in range(7):
        cyl(coll, f"StarterBar{i}", (ox - 3.0 + i * 1.0, 2.95, 1.0),
            0.016, 0.56, rebar, vertices=8)
    cyl(coll, "StarterTie", (ox, 2.95, 1.24), 0.014, 6.2, rebar,
        rot=(0, math.radians(90), 0), vertices=8)
    # House frame skeleton behind + side return + diagonal brace.
    stud = mat("stud_wood", "#a8845c", 0.9)
    for i in range(7):
        box(coll, f"Stud{i}", (ox - 3.3 + i * 1.1, 3.1, 1.9),
            (0.09, 0.09, 2.6), stud)
    box(coll, "TopPlate", (ox, 3.1, 3.22), (7.0, 0.1, 0.12), stud)
    box(coll, "BottomPlate", (ox, 3.1, 0.78), (7.0, 0.1, 0.12), stud)
    for i in range(4):
        box(coll, f"SideStud{i}", (ox - 3.3, 0.9 + i * 0.73, 1.9),
            (0.09, 0.09, 2.6), stud)
    box(coll, "SideTopPlate", (ox - 3.3, 2.0, 3.22), (0.1, 2.4, 0.12), stud)
    box(coll, "DiagonalBrace", (ox - 2.2, 3.1, 1.9), (0.07, 0.07, 3.1),
        stud, rot=(0, math.radians(38), 0))
    # --- Props for scale/story ---
    cone(coll, "GravelPile", (ox - 5.2, -1.6, 0.38), 1.15, 0.08, 0.76,
         mat("gravel", "#6e6a64", 1.0), vertices=20)
    cone(coll, "SandPile", (ox + 5.6, 1.8, 0.3), 0.95, 0.06, 0.6,
         mat("sand", "#a08a68", 1.0), vertices=20)
    # Cement mixer silhouette: tilted drum + mouth + frame + wheels.
    mixer_m = mat("mixer", "#9a5a28", 0.65)
    dark_m = mat("site_dark_metal", "#2c2c30", 0.6)
    cyl(coll, "MixerDrum", (ox + 4.9, -1.1, 0.95), 0.44, 0.85, mixer_m,
        rot=(math.radians(48), 0, 0), vertices=18)
    cyl(coll, "MixerMouth", (ox + 4.9, -1.48, 1.32), 0.26, 0.3, dark_m,
        rot=(math.radians(48), 0, 0), vertices=18)
    for dx in (-0.38, 0.38):
        box(coll, "MixerLeg", (ox + 4.9 + dx, -0.95, 0.35),
            (0.07, 0.07, 0.7), dark_m)
        cyl(coll, "MixerWheel", (ox + 4.9 + dx, -1.35, 0.24), 0.24, 0.09,
            dark_m, rot=(0, math.radians(90), 0), vertices=16)
    box(coll, "MixerFrame", (ox + 4.9, -1.1, 0.55), (0.9, 0.7, 0.08),
        dark_m)
    # Wheelbarrow: tray, wheel, legs, handles, load of gravel.
    barrow_m = mat("wheelbarrow", "#4a5a52", 0.6)
    bx, by = ox - 4.35, -2.75
    box(coll, "BarrowTray", (bx, by, 0.52), (0.62, 1.05, 0.3), barrow_m,
        rot=(math.radians(-6), 0, math.radians(18)))
    cone(coll, "BarrowLoad", (bx, by, 0.66), 0.34, 0.05, 0.24,
         mat("gravel", "#6e6a64", 1.0), vertices=14)
    cyl(coll, "BarrowWheel", (bx + 0.16, by - 0.52, 0.19), 0.19, 0.08,
        dark_m, rot=(0, math.radians(90), math.radians(18)), vertices=16)
    for dx in (-0.22, 0.22):
        box(coll, "BarrowLeg", (bx + dx, by + 0.38, 0.2),
            (0.05, 0.05, 0.4), dark_m)
        cyl(coll, "BarrowHandle", (bx + dx, by + 0.62, 0.48), 0.022,
            0.55, wood, rot=(math.radians(78), 0, 0), vertices=8)
    # Planks stack + leaning planks against the formwork.
    for i in range(5):
        box(coll, f"Plank{i}", (ox + 4.55 + (i % 2) * 0.05,
                                0.55 + (i % 3) * 0.03, 0.09 + i * 0.055),
            (0.28, 2.6, 0.045), stud, rot=(0, 0, math.radians(i * 1.5)))
    for i in range(3):
        box(coll, f"LeanPlank{i}", (ox + 2.9 + i * 0.34, -2.55, 0.55),
            (0.26, 0.045, 1.5), stud, rot=(math.radians(24), 0, 0))
    # Traffic cones with white bands.
    cone_m = mat("traffic_cone", "#c65a28", 0.7)
    band_m = mat("cone_band", "#d8d5cc", 0.7)
    for i, (cx, cy) in enumerate(((-3.4, -3.3), (3.6, -3.15),
                                  (5.9, -2.4))):
        cone(coll, f"TrafficCone{i}", (ox + cx, cy, 0.27), 0.17, 0.035,
             0.54, cone_m, vertices=16)
        cone(coll, f"TrafficConeBand{i}", (ox + cx, cy, 0.30), 0.115,
             0.09, 0.11, band_m, vertices=16)
        box(coll, f"TrafficConeBase{i}", (ox + cx, cy, 0.02),
            (0.36, 0.36, 0.04), cone_m)
    # Buckets + shovel stuck in the gravel.
    for i, (cx, cy) in enumerate(((-4.7, -3.4), (-4.35, -3.55))):
        cyl(coll, f"Bucket{i}", (ox + cx, cy, 0.17), 0.16, 0.34, dark_m,
            vertices=14)
    cyl(coll, "ShovelHandle", (ox - 5.0, -1.85, 0.75), 0.02, 0.95, wood,
        rot=(math.radians(28), 0, math.radians(10)), vertices=8)
    box(coll, "ShovelBlade", (ox - 5.12, -2.05, 0.32), (0.2, 0.03, 0.3),
        dark_m, rot=(math.radians(28), 0, math.radians(10)))
    # Wet cement plane that rises to cover (shot 22).
    cement = box(coll, "WetCement", (ox, -2.6, 0.12), (8.2, 1.6, 0.24),
                 mat("wet_cement", "#5f646a", 0.45))
    # Dusk: low warm key (long shadows toward camera), cool fill,
    # orange back/rim so Arthur + frame silhouette against sky.
    light(coll, "SiteKey", "AREA", (ox - 9, -2.5, 4.2), 1900,
          (1.0, 0.80, 0.58), target=(ox, 0.6, 0.4), size=7)
    light(coll, "SiteFill", "AREA", (ox + 8, -4, 6), 380,
          (0.62, 0.72, 0.95), target=(ox, 0, 0.5), size=8)
    light(coll, "SiteRim", "SPOT", (ox - 4.5, 7.5, 5.0), 1600,
          (1.0, 0.55, 0.30), target=(ox - 1.2, -0.8, 0.8), spot_deg=55)
    return cement


def build_family_room(coll, ox):
    room_shell(coll, ox, 8.5, 6, 3.1, "#5a4c40", "#4a3a2c", "FamilyRoom")
    sofa_m = mat("sofa", "#6e5a4a", 0.95)
    box(coll, "SofaBase", (ox + 0.4, 2.2, 0.42), (2.6, 0.95, 0.55), sofa_m)
    box(coll, "SofaBack", (ox + 0.4, 2.62, 0.85), (2.6, 0.28, 0.95), sofa_m)
    box(coll, "Rug", (ox + 0.2, 0.4, 0.02), (3.6, 2.6, 0.035),
        mat("rug", "#7a4a42", 1.0))
    # Symbols, tasteful: bathtub (woman), tall window (mother),
    # hammer resting on side table (father). Nothing graphic.
    tub = mat("bathtub", "#c2c7ce", 0.35)
    box(coll, "Bathtub", (ox - 3.1, 1.4, 0.42), (0.85, 1.9, 0.62), tub)
    box(coll, "BathtubInner", (ox - 3.1, 1.4, 0.68), (0.68, 1.7, 0.1),
        mat("bath_water", "#9ab8c4", 0.15))
    box(coll, "Mirror", (ox - 3.95, 1.4, 1.7), (0.06, 0.9, 1.3),
        mat("mirror", "#6e7f8a", 0.15))  # polish: not a white slab
    window = mat("window_glow", "#202830", 0.3, emission="#ffe9c4",
                 emission_strength=1.7)  # polish: softer backlight (mother red glow)
    box(coll, "TallWindow", (ox + 3.4, 2.9, 1.65), (1.25, 0.08, 2.5), window)
    box(coll, "WindowFrameV", (ox + 3.4, 2.86, 1.65), (0.07, 0.1, 2.5),
        mat("window_frame", "#3a322a", 0.8))
    for dz in (-0.62, 0.0, 0.62):  # mullions break the glow slab
        box(coll, "WindowMullionH", (ox + 3.4, 2.85, 1.65 + dz),
            (1.25, 0.1, 0.06), mat("window_frame", "#3a322a", 0.8))
    for dx in (-0.42, 0.42):
        box(coll, "WindowMullionV", (ox + 3.4 + dx, 2.85, 1.65),
            (0.06, 0.1, 2.5), mat("window_frame", "#3a322a", 0.8))
    box(coll, "SideTable", (ox + 2.5, 0.9, 0.36), (0.65, 0.65, 0.72),
        mat("side_table", "#5a4230", 0.8))
    cyl(coll, "HammerHandle", (ox + 2.5, 0.9, 0.76), 0.02, 0.34,
        mat("hammer_wood", "#a8845c", 0.85),
        rot=(math.radians(90), 0, math.radians(24)), vertices=8)
    box(coll, "HammerHead", (ox + 2.43, 1.05, 0.77), (0.13, 0.045, 0.045),
        mat("hammer_steel", "#8a8d94", 0.35),
        rot=(0, 0, math.radians(24)))
    # Framed family photos, lamp practical.
    for i, x in enumerate((-1.2, -0.4, 0.4, 1.2)):
        box(coll, f"FamilyPhoto{i}", (ox + x, 2.9, 2.0), (0.55, 0.05, 0.7),
            mat("photo_frame2", "#2a2019", 0.6))
        family_photo(coll, f"FamilyPhotoIn{i}", ox + x, 2.87, 2.0,
                     0.45, 0.6, figures=2 if i % 2 else 3)
    cyl(coll, "FloorLampShade", (ox - 2.2, 2.3, 1.62), 0.26, 0.34,
        mat("lamp_shade2", "#e8d9b8", 0.9, emission="#ffb45e",
            emission_strength=0.9), vertices=16)
    cyl(coll, "FloorLampPole", (ox - 2.2, 2.3, 0.8), 0.025, 1.6,
        mat("lamp_pole", "#2a2019", 0.6))
    light(coll, "FamilyKey", "POINT", (ox - 2.2, 2.0, 1.7), 300,
          (1.0, 0.74, 0.45))
    light(coll, "FamilyWindow", "AREA", (ox + 3.4, 2.7, 1.7), 460,
          (1.0, 0.9, 0.72), target=(ox + 1.5, 0, 1.0), size=1.6)
    light(coll, "FamilyFill", "POINT", (ox, -2.4, 2.4), 60,
          (0.9, 0.85, 0.78))
    light(coll, "FamilyRim", "SPOT", (ox - 3.6, 2.6, 2.7), 380,
          (1.0, 0.82, 0.58), target=(ox - 2.6, 0.8, 1.1), spot_deg=45)


# ---------------------------------------------------------------------------
# Cameras: one per shot. DISTANCE IS DERIVED, NEVER EYEBALLED.
# Bruk stills: still_0001 ECU at 0.62 m framed 0.175 m tall
# (face cropped, DOF blur, blown nose); still_0172 arcade wide
# at ~7.5 m framed people at ~18% of frame height. Cause:
# vertical 1080x1920 sensor fit is VERTICAL (24 mm sensor height
# = frame height), so distances must come from
# shot_plan.framing_distance_m(lens, subject_height, fill).
# Each entry gives only target + direction; build_cameras places
# the camera at target + dir.normalized * derived distance.
# end_factor <1 dollies in, >1 pulls back (shot 11 room reveal,
# shot 27 dolly-out). Focus empty sits ON the target (eyes for
# ECU/CU), f-stop >= 4 everywhere so faces stay sharp and only
# backgrounds blur.
# (scene, target_a, dir_a, target_b, dir_b, fstop, end_factor)
# Targets/dirs in set-local coords; set origin added at build.
# ---------------------------------------------------------------------------
def _cam(scene, ta, dir_a, tb, dir_b, fstop=4.0, end_factor=1.0):
    assert fstop >= 4.0, "f-stop below 4 blurs faces (still_0001)"
    return {"scene": scene, "ta": ta, "dir_a": dir_a, "tb": tb,
            "dir_b": dir_b, "fstop": fstop, "end_factor": end_factor}


CAMERAS = {
    # S1 THE MARK: boy at origin facing -Y, eyes z=1.27.
    1: _cam(1, (0, -0.02, 1.24), (0.16, -1, 0.10),
            (0, -0.02, 1.25), (0.12, -1, 0.08), 5.6, 0.88),
    2: _cam(1, (0, -0.03, 1.27), (0.10, -1, 0.05),
            (0, -0.03, 1.27), (0.06, -1, 0.04), 5.6, 0.92),
    # S2 ARCADE: boy (-1.2, 2.55) at cabinet, row along back wall.
    # 3/4 angle along the row (vertical frame is narrow: a frontal
    # wide can only show a band). Foreground change machine +
    # empty cabinet at -2.4 give depth; shot 4 is boy profile.
    3: _cam(2, (-1.0, 2.75, 1.02), (-0.62, -1, 0.22),
            (-0.7, 2.75, 1.00), (-0.50, -1, 0.18), 5.6, 1.0),
    4: _cam(2, (-1.2, 2.60, 0.82), (-1, -0.22, 0.14),
            (-1.2, 2.60, 0.85), (-0.92, -0.35, 0.12), 4.0, 0.92),
    5: _cam(2, (3.0, -0.8, 1.28), (-0.55, -1, 0.08),
            (2.2, 0.1, 1.28), (-0.55, -1, 0.08), 4.0, 0.95),
    # S3 APPROACH: Arthur (1.5,-0.6)->(0.15,0.85), boy (-1.2,2.55).
    6: _cam(3, (1.5, -0.6, 1.28), (-0.45, 0.85, 0.18),
            (0.15, 0.85, 1.28), (-0.45, 0.85, 0.18), 4.0, 1.0),
    7: _cam(3, (0.15, 0.85, 1.56), (-0.38, 0.88, 0.14),
            (0.15, 0.85, 1.56), (-0.35, 0.89, 0.13), 4.5, 0.94),
    8: _cam(3, (-0.45, 1.35, 1.12), (-0.58, -0.78, -0.14),
            (0.5, 0.5, 1.15), (-0.70, -0.70, -0.10), 4.0, 1.0),
    # Shot 9 exit walk: TRACKING target (frame_0632 was a static
    # wide -- walk spans x 0.8..5.9 but vertical frame width at
    # the derived distance is only ~1.9 m, so Arthur sat at the
    # left edge in a black void). Target tracks the pair's
    # midpoint with a lead toward the door: Arthur right-third,
    # boy enters left, exit door/sign enter frame at the end.
    9: _cam(3, (1.90, -0.40, 1.02), (-0.52, -1, 0.20),
            (5.85, -0.58, 1.02), (-0.52, -1, 0.20), 5.6, 1.0),
    # S4 LOCKED ROOM: boy sitting (-1.6,1.55), eyes z~1.19.
    10: _cam(4, (-1.6, 1.50, 1.19), (0.30, -1, 0.14),
             (-1.6, 1.50, 1.19), (0.26, -1, 0.12), 5.6, 0.94),
    11: _cam(4, (-0.7, 1.10, 0.88), (0.28, -1, 0.30),
             (-0.7, 1.10, 0.88), (0.28, -1, 0.30), 5.6, 2.0),
    12: _cam(4, (0.7, 1.90, 1.02), (-0.30, -1, 0.10),
             (0.7, 1.90, 1.02), (-0.26, -1, 0.09), 4.0, 0.96),
    13: _cam(4, (0.9, 0.40, 0.58), (-0.32, -1, 0.42),
             (0.9, 0.40, 0.58), (-0.28, -1, 0.38), 4.5, 0.88),
    # S5/S6 TABLE: boy (0,-1.05) facing +Y eyes z~1.09,
    # Arthur (0,1.05) facing -Y eyes z~1.19, table top z=0.74.
    14: _cam(5, (0.25, 0.30, 0.82), (-0.85, -0.55, 0.10),
             (-0.25, 0.35, 0.82), (-0.70, -0.70, 0.10), 4.0, 1.0),
    15: _cam(5, (0, 1.05, 1.10), (-0.22, -1, 0.30),
             (0, 1.05, 1.10), (-0.18, -1, 0.27), 4.0, 0.96),
    16: _cam(5, (0, -1.05, 1.09), (0.42, 1, 0.10),
             (0, -1.05, 1.09), (0.38, 1, 0.09), 4.5, 0.94),
    17: _cam(6, (0, 1.05, 1.08), (-0.20, -1, 0.34),
             (0, 1.05, 1.08), (-0.16, -1, 0.30), 4.0, 0.80),
    18: _cam(6, (0.35, 0.50, 0.82), (0.65, -0.45, 0.62),
             (0.25, 0.50, 0.82), (0.60, -0.40, 0.58), 4.5, 0.92),
    19: _cam(6, (0, 0.25, 1.00), (0, -1, 0.38),
             (0, 0.25, 1.00), (0, -1, 0.35), 4.5, 0.96),
    # S7 FOUNDATION: slab centre (0,0.6), front edge y=-2.2.
    20: _cam(7, (0, 0.90, 1.25), (-0.62, -1, 0.40),
             (0, 0.90, 1.25), (-0.55, -1, 0.34), 8.0, 0.92),
    21: _cam(7, (0, -0.40, 0.65), (-0.60, -1, 0.62),
             (0.3, -1.50, 0.45), (-0.50, -1, 0.30), 5.6, 0.78),
    22: _cam(7, (0, -2.15, 0.38), (0.42, -1, 0.16),
             (0, -2.15, 0.38), (0.38, -1, 0.14), 5.6, 0.92),
    # S8 FAMILY: woman (-2.55,1.0), mother (3.05,2.05),
    # father (2.45,0.15) seated, boy (0.15,0.55).
    23: _cam(8, (-2.55, 1.00, 1.25), (0.55, -1, 0.08),
             (-2.55, 1.00, 1.25), (0.50, -1, 0.07), 4.0, 0.96),
    24: _cam(8, (3.05, 2.05, 1.30), (-0.50, -1, 0.08),
             (3.05, 2.05, 1.30), (-0.46, -1, 0.07), 4.0, 0.96),
    25: _cam(8, (2.45, 0.55, 1.00), (-0.55, -1, 0.15),
             (2.45, 0.55, 1.00), (-0.50, -1, 0.14), 4.0, 0.96),
    26: _cam(8, (0.25, 1.05, 1.02), (-0.10, -1, 0.18),
             (0.25, 1.05, 1.02), (-0.08, -1, 0.18), 5.6, 1.05),
    27: _cam(8, (0.25, 1.05, 1.02), (-0.08, -1, 0.18),
             (0.25, 1.05, 1.02), (-0.06, -1, 0.22), 5.6, 1.85),
}


def build_cameras(coll, focus_empty, horizontal=False):
    scene = bpy.context.scene
    for entry in TIMELINE:
        spec = CAMERAS[entry["index"]]
        ox = sp.SET_ORIGINS[spec["scene"]]
        data = bpy.data.cameras.new(f"Cam{entry['index']:02d}")
        data.lens = entry["lens_mm"]
        # Pin sensor geometry the framing math assumes; fit
        # VERTICAL for 1080x1920 so frame height = d*24/lens.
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
        # Derived distance: subject fills entry["fill"] of frame
        # height at the start framing; end_factor dollies.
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
            # Focus ON the subject target (eyes for ECU/CU) --
            # never a guessed empty position (still_0001 blur).
            focus_empty.location = (ox + tgt[0], tgt[1], tgt[2])
            focus_empty.keyframe_insert("location", frame=frame)
        marker = scene.timeline_markers.new(
            f"S{entry['scene']}_{entry['index']:02d}", frame=entry["start_frame"])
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
    for block in (bpy.data.meshes, bpy.data.cameras, bpy.data.lights):
        pass  # orphan purge is cosmetic; skip for speed/safety
    scene = bpy.context.scene
    root = bpy.data.collections.new("TRINITY_KILLER")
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

    chars = {}

    def spawn(key, spec_key, scene_no, pose_kind, loc, rot_z=0.0,
              seat_h=0.45):
        print(f"  character {key} ({spec_key}) scene {scene_no}")
        spec = (sp.CHARACTERS[spec_key] if spec_key in sp.CHARACTERS
                else sp.BG_CAST[int(spec_key[2:])])
        char = spawn_character(spec, key, collections[scene_no])
        pose(char, pose_kind, seat_h=seat_h)
        ox = sp.SET_ORIGINS[scene_no]
        place(char, (ox + loc[0], loc[1], loc[2]), rot_z)
        chars[key] = char
        return char

    # -- Scene 1: THE MARK -------------------------------------------
    print("SET 1 THE MARK")
    ox = sp.SET_ORIGINS[1]
    plane(collections[1], "VoidFloor", (ox, 0, 0), (8, 8),
          mat("void", "#0a0a0c", 1.0))
    box(collections[1], "VoidBack", (ox, 1.6, 1.6), (8, 0.15, 3.4),
        mat("void_wall", "#0d0d10", 1.0))
    boy1 = spawn("S1Boy", "boy_arcade", 1, "stand", (0, 0, 0))
    # still_0001: 900 W spot 1.7 m overhead blew nose/forehead
    # white. Key moved out+side, energy cut, cone widened so the
    # face is half-lit, not a hotspot; fill up so shadow side
    # still reads; rim down.
    light(collections[1], "MarkKey", "SPOT", (ox + 0.95, -1.15, 2.65),
          240, (1.0, 0.94, 0.85), target=(ox, 0, 1.18), spot_deg=36)
    light(collections[1], "MarkFill", "POINT", (ox - 1.5, -1.9, 1.35),
          20, (0.7, 0.78, 1.0))
    light(collections[1], "MarkRim", "SPOT", (ox - 0.7, 1.3, 2.1), 240,
          (0.75, 0.85, 1.0), target=(ox, 0, 1.3), spot_deg=32)
    head_key(boy1, SHOT[1]["start_frame"], pitch_deg=4, yaw_deg=-7)
    head_key(boy1, SHOT[2]["start_frame"] + 12, pitch_deg=0, yaw_deg=0)
    head_key(boy1, SHOT[2]["end_frame"], pitch_deg=0, yaw_deg=0)
    breathe(boy1, SHOT[1]["start_frame"], SHOT[2]["end_frame"], 0.5)

    # -- Scene 2: THE ARCADE -----------------------------------------
    print("SET 2 THE ARCADE")
    screens, _door = build_arcade(collections[2], sp.SET_ORIGINS[2])
    flicker(screens, SHOT[3]["start_frame"], SHOT[5]["end_frame"])
    boy2 = spawn("S2Boy", "boy_arcade", 2, "play", (-1.2, 2.55, 0), 172)
    arth2 = spawn("S2Arthur", "arthur", 2, "stand", (3.6, -1.6, 0), -131)
    bg_spots = [(-4.8, 2.55, 168), (0.0, 2.55, 192), (2.4, 2.55, 175),
                (-4.75, 0.2, 90), (1.2, 2.55, 186), (3.6, 2.55, 170)]
    for i, (x, y, rz) in enumerate(bg_spots):
        bg = spawn(f"S2Bg{i}", f"bg{i}", 2, "play", (x, y, 0), rz)
        breathe(bg, SHOT[3]["start_frame"], SHOT[5]["end_frame"],
                amp_deg=1.1)
    ox2 = sp.SET_ORIGINS[2]
    # Arthur waits in the background (shots 3-4), then walks in
    # during shot 5 (blocking: "Arthur enters bg, watches") --
    # previously one linear glide across all three shots.
    # Facing angles via facing_deg_for_direction (rest facing
    # -Y): Arthur watches the boy, then walks FACING his travel
    # direction. Old angles were sign-flipped (sideways walk,
    # frame_0429 legs-crossed read).
    key_loc_rot(arth2["armature"], SHOT[3]["start_frame"],
                (ox2 + 3.6, -1.6, 0), math.radians(-131))
    key_loc_rot(arth2["armature"], SHOT[5]["start_frame"],
                (ox2 + 3.6, -1.6, 0), math.radians(-131))
    apply_walk(arth2, SHOT[5]["start_frame"], SHOT[5]["end_frame"],
               (ox2 + 3.6, -1.6, 0), (ox2 + 2.2, 0.1, 0), -131,
               facing_deg_for_direction(-1.4, 1.7),
               label="S2Arthur enter shot5")
    set_linear(arth2["armature"])
    breathe(boy2, SHOT[3]["start_frame"], SHOT[5]["end_frame"], 0.8)

    # -- Scene 3: THE APPROACH (arcade again, colder) -----------------
    print("SET 3 THE APPROACH")
    screens3, door3 = build_arcade(collections[3], sp.SET_ORIGINS[3],
                                   cold=True)
    flicker(screens3, SHOT[6]["start_frame"], SHOT[9]["end_frame"])
    boy3 = spawn("S3Boy", "boy_arcade", 3, "play", (-1.2, 2.55, 0), 180)
    arth3 = spawn("S3Arthur", "arthur", 3, "gesture", (0.6, 0.6, 0), -137)
    ox3 = sp.SET_ORIGINS[3]
    # Arthur approaches (shot 6), HOLDS through his speaking CU
    # (shot 7 -- previously he glided through it), gestures/walks
    # to the exit (shot 8), exits (shot 9). Gesture arm swings at
    # 35% so the open-hand gesture survives the walk.
    apply_walk(arth3, SHOT[6]["start_frame"], SHOT[6]["end_frame"],
               (ox3 + 1.5, -0.6, 0), (ox3 + 0.15, 0.85, 0),
               facing_deg_for_direction(-1.35, 1.45),
               facing_deg_for_direction(-1.35, 1.7),  # face the boy
               arm_scale_r=0.35, label="S3Arthur approach shot6")
    # Turn toward the exit during the last 18 frames before shot
    # 8 (gesture beat), so the walk itself faces travel instead
    # of turning ~150deg mid-stride. Euler values are kept
    # CONTINUOUS (-360 equivalents): keying -141deg then +65deg
    # makes Blender interpolate the long way (+206deg spin);
    # -141 -> -295 is the same facing via the shortest -154deg.
    # Shot 8/9 boundary facing = facing of the COMBINED exit
    # travel, so neither segment turns far while translating:
    # previously shot 9 (frames 611-726) inherited shot 8 facing
    # and turned 18.5deg (Arthur) / 30deg (boy) mid-walk, boy
    # starting at facing.travel dot 0.865 -- read as walking
    # backward after frame ~660 (Bruk). Now every translating
    # segment keeps dot > 0.9 at start/mid/end (test-audited).
    arth_exit_face = facing_deg_for_direction(5.75, -1.45) - 360.0
    key_loc_rot(arth3["armature"], SHOT[8]["start_frame"] - 18,
                (ox3 + 0.15, 0.85, 0),
                math.radians(facing_deg_for_direction(-1.35, 1.7)))
    key_loc_rot(arth3["armature"], SHOT[8]["start_frame"],
                (ox3 + 0.15, 0.85, 0),
                math.radians(facing_deg_for_direction(2.25, -1.05)
                             - 360.0))
    apply_walk(arth3, SHOT[8]["start_frame"], SHOT[8]["end_frame"],
               (ox3 + 0.15, 0.85, 0), (ox3 + 2.4, -0.2, 0),
               facing_deg_for_direction(2.25, -1.05) - 360.0,
               arth_exit_face,
               arm_scale_r=0.35, label="S3Arthur to-exit shot8")
    apply_walk(arth3, SHOT[9]["start_frame"], SHOT[9]["end_frame"],
               (ox3 + 2.4, -0.2, 0), (ox3 + 5.9, -0.6, 0),
               arth_exit_face,
               facing_deg_for_direction(3.5, -0.4) - 360.0,
               arm_scale_r=0.35, label="S3Arthur exit shot9")
    set_linear(arth3["armature"])
    # Boy plays through shots 6-7, arms drop to stand just before
    # shot 8, then follows Arthur out (shots 8-9).
    key_loc_rot(boy3["armature"], SHOT[6]["start_frame"],
                (ox3 - 1.2, 2.55, 0), math.radians(180))
    # Boy turns from the cabinet (180) to his travel direction
    # (46) during the arm-drop beat, then walks facing travel.
    key_loc_rot(boy3["armature"], SHOT[8]["start_frame"] - 18,
                (ox3 - 1.2, 2.55, 0), math.radians(180))
    key_loc_rot(boy3["armature"], SHOT[8]["start_frame"],
                (ox3 - 1.2, 2.55, 0),
                math.radians(facing_deg_for_direction(2.0, -1.95)))
    blend_arms_to_stand(boy3, SHOT[8]["start_frame"] - 18,
                        SHOT[8]["start_frame"])
    # Same combined-travel boundary facing as Arthur (above):
    # boy shot 9 previously started 30deg off travel (dot
    # 0.865) and turned while translating.
    boy_exit_face = facing_deg_for_direction(6.75, -3.15)
    apply_walk(boy3, SHOT[8]["start_frame"], SHOT[8]["end_frame"],
               (ox3 - 1.2, 2.55, 0), (ox3 + 0.8, 0.6, 0),
               facing_deg_for_direction(2.0, -1.95),
               boy_exit_face,
               label="S3Boy follow shot8")
    apply_walk(boy3, SHOT[9]["start_frame"], SHOT[9]["end_frame"],
               (ox3 + 0.8, 0.6, 0), (ox3 + 5.55, -0.6, 0),
               boy_exit_face,
               facing_deg_for_direction(4.75, -1.2),
               label="S3Boy exit shot9")
    set_linear(boy3["armature"])
    head_key(boy3, SHOT[8]["start_frame"], pitch_deg=-14)  # looks up
    head_key(boy3, SHOT[8]["end_frame"], pitch_deg=-6)
    # Door closes at the end of shot 9 (cut to black).
    door3.rotation_euler.z = math.radians(-38)
    door3.keyframe_insert("rotation_euler", frame=SHOT[9]["end_frame"] - 14)
    door3.rotation_euler.z = 0.0
    door3.keyframe_insert("rotation_euler", frame=SHOT[9]["end_frame"])

    # -- Scene 4: THE LOCKED ROOM -------------------------------------
    print("SET 4 THE LOCKED ROOM")
    build_locked_room(collections[4], sp.SET_ORIGINS[4])
    boy4 = spawn("S4Boy", "boy_arcade", 4, "sit", (-1.6, 1.55, 0), 0,
                 seat_h=0.60)
    head_key(boy4, SHOT[10]["start_frame"], pitch_deg=16)   # waking
    head_key(boy4, SHOT[11]["start_frame"], pitch_deg=2, yaw_deg=18)
    head_key(boy4, SHOT[12]["start_frame"], pitch_deg=0, yaw_deg=-24)
    head_key(boy4, SHOT[13]["start_frame"], pitch_deg=10, yaw_deg=-10)
    head_key(boy4, SHOT[13]["end_frame"], pitch_deg=12, yaw_deg=-6)
    breathe(boy4, SHOT[10]["start_frame"], SHOT[13]["end_frame"], 0.9)

    # -- Scenes 5-6: TOY TRAIN / PLAYING HOUSE ------------------------
    for scene_no, staged, boy_key in ((5, False, "boy_pajamas"),
                                      (6, True, "boy_pajamas")):
        print(f"SET {scene_no} {sp.SCENE_TITLES[scene_no]}")
        train = build_table_room(collections[scene_no],
                                 sp.SET_ORIGINS[scene_no], staged=staged)
        boy = spawn(f"S{scene_no}Boy", boy_key, scene_no, "sit",
                    (0, -1.05, 0), 180, seat_h=0.49)
        arth = spawn(f"S{scene_no}Arthur", "arthur", scene_no, "sit",
                     (0, 1.05, 0), 0, seat_h=0.49)
        first = 14 if scene_no == 5 else 17
        last = 16 if scene_no == 5 else 19
        # Train circles continuously; slows in scene 6.
        turns = 2.2 if scene_no == 5 else 1.1
        train.rotation_euler.z = 0
        train.keyframe_insert("rotation_euler",
                              frame=SHOT[first]["start_frame"])
        train.rotation_euler.z = math.radians(360 * turns)
        train.keyframe_insert("rotation_euler",
                              frame=SHOT[last]["end_frame"])
        set_linear(train)
        breathe(arth, SHOT[first]["start_frame"], SHOT[last]["end_frame"],
                0.45)
        breathe(boy, SHOT[first]["start_frame"], SHOT[last]["end_frame"],
                0.7)
        if scene_no == 5:
            head_key(boy, SHOT[15]["start_frame"], pitch_deg=12)
            head_key(boy, SHOT[16]["start_frame"] + 16, pitch_deg=-2)
            head_key(boy, SHOT[16]["end_frame"], pitch_deg=0)
        else:
            head_key(arth, SHOT[17]["start_frame"], pitch_deg=8)
            head_key(arth, SHOT[18]["start_frame"], pitch_deg=16)
            head_key(arth, SHOT[19]["start_frame"], pitch_deg=2)

    # -- Scene 7: THE FOUNDATION --------------------------------------
    print("SET 7 THE FOUNDATION")
    cement = build_foundation(collections[7], sp.SET_ORIGINS[7])
    # Arthur silhouette at the slab's front-left edge (slab top
    # z=0.725), back to camera, looking over the foundation --
    # scale/story for the wide; dusk rim in build_foundation
    # backlights him. Same "arthur" spec as every other set.
    arth7 = spawn("S7Arthur", "arthur", 7, "stand",
                  (-2.05, -1.70, 0.725), 168)
    breathe(arth7, SHOT[20]["start_frame"], SHOT[21]["end_frame"], 0.4)
    head_key(arth7, SHOT[20]["start_frame"], pitch_deg=10)
    head_key(arth7, SHOT[21]["end_frame"], pitch_deg=14)
    cement.location.z = 0.12
    cement.keyframe_insert("location", frame=SHOT[22]["start_frame"])
    cement.location.z = 0.62
    cement.keyframe_insert("location", frame=SHOT[22]["end_frame"])
    set_linear(cement)

    # -- Scene 8: THE FAMILY ------------------------------------------
    print("SET 8 THE FAMILY")
    build_family_room(collections[8], sp.SET_ORIGINS[8])
    # Floor apron toward camera: shot 27 dollies out past the
    # room floor edge; without this the frame bottom is void.
    plane(collections[8], "FamilyApron",
          (sp.SET_ORIGINS[8], -4.6, -0.005), (8.5, 3.4),
          mat("family_apron", "#4a3a2c", 0.7))
    spawn("S8Woman", "woman", 8, "stand", (-2.55, 1.0, 0), 35)
    spawn("S8Mother", "mother", 8, "stand", (3.05, 2.05, 0), -160)
    spawn("S8Father", "father", 8, "sit", (2.45, 0.15, 0), 180,
          seat_h=0.45)
    arth8 = spawn("S8Arthur", "arthur", 8, "stand", (-0.7, 0.9, 0), -12)
    boy8 = spawn("S8Boy", "boy_pajamas", 8, "stand", (0.15, 0.55, 0), 8)
    for char in (arth8, boy8):
        breathe(char, SHOT[23]["start_frame"], SHOT[27]["end_frame"], 0.45)
    head_key(boy8, SHOT[26]["start_frame"], pitch_deg=10)
    head_key(boy8, SHOT[27]["end_frame"], pitch_deg=12)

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
    # Fade to black over the final hold (exposure keys; loop point).
    vs = scene.view_settings
    vs.exposure = 0.0
    vs.keyframe_insert("exposure", frame=1)
    vs.keyframe_insert("exposure", frame=SHOT[27]["start_frame"] + 45)
    vs.exposure = -7.0
    vs.keyframe_insert("exposure", frame=SHOT[27]["end_frame"])
    vs.exposure = 0.0
    # World: near black so sets read by their own lights.
    world = bpy.data.worlds.new("TrinityWorld")
    scene.world = world
    try:
        world.use_nodes = True
        bg = next(n for n in world.node_tree.nodes
                  if n.type == "BACKGROUND")
        bg.inputs[0].default_value = (0.004, 0.004, 0.006, 1.0)
        bg.inputs[1].default_value = 1.0
    except Exception:
        pass
    # Compositor glare/bloom for arcade practicals (defensive:
    # node names changed across 4.2+/5.x; failure = no bloom).
    # CRITICAL: a half-built tree left enabled renders an empty
    # transparent checkerboard. On ANY failure rebuild a plain
    # passthrough; if even that fails, disable compositing.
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
        # Preview: no glare tree at all (compositor is per-frame
        # CPU/GPU cost); bloom is a final-only look.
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
    # Re-pin render settings after compositor/world touches, then
    # active camera = first marker camera, frame 1.
    configure_render(scene, res, preset)
    scene.frame_set(1)
    if scene.timeline_markers:
        scene.camera = scene.timeline_markers[0].camera

    hide_all_helpers()
    render_check(scene)
    os.makedirs(out_dir, exist_ok=True)
    frames_dir = ("frames_preview" if preset == "preview"
                  else "frames")
    os.makedirs(os.path.join(os.path.abspath(out_dir), frames_dir),
                exist_ok=True)
    blend_path = os.path.join(os.path.abspath(out_dir),
                              "trinity_killer.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"    saved {blend_path}")
    if stills:
        # Proof renders; restores frame/filepath/camera, then
        # re-save so the .blend on disk is the clean sequence
        # setup (relative //frames/frame_ output).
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
    parser = argparse.ArgumentParser(description="Trinity Killer builder")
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
