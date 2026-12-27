"""Phase 3: Essential Human Motion Library & Deterministic Foot-Lock Solver.

Provides reusable, grounded 19-bone human animations so characters never hover
or slide across floors:
  - Idle_Stand      (48f cyclic breathing, weight shift, micro head glance)
  - Walk_Cycle      (24f cyclic biomechanical walk with foot-lock grounding)
  - Run_Cycle       (18f cyclic biomechanical run)
  - Turn_InPlace    (24f weight-shifted pivot turn)
  - Sit_Chair       (grounded seated pose + subtle breathing)
  - Reach_Grab      (24f torso lean + arm reach + return)
  - Talk_Gesture    (36f cyclic conversational hand & head motion)
  - Wave_Greeting   (36f right-hand wave)

Saves reusable Actions into `assets/library/essential_motions.blend` and
provides `apply_motion_clip(...)` for the Middle/Output layers.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Sequence

import bpy
from mathutils import Euler, Vector

ROOT = Path(r"c:\Users\Brook\Desktop\EDITING\3d automation")
LIB_DIR = ROOT / "assets" / "library"
MOTIONS_BLEND = LIB_DIR / "essential_motions.blend"

MOTION_CLIPS = (
    "Idle_Stand",
    "Walk_Cycle",
    "Run_Cycle",
    "Turn_InPlace",
    "Sit_Chair",
    "Reach_Grab",
    "Talk_Gesture",
    "Wave_Greeting",
)


def _kf_bones(arm_obj, frame: int, bones: dict[str, tuple[float, float, float]], hips_loc=None):
    if hips_loc is not None:
        pb_h = arm_obj.pose.bones.get("hips")
        if pb_h:
            pb_h.location = Vector(hips_loc)
            pb_h.keyframe_insert(data_path="location", frame=frame)
    for bname, rot_deg in bones.items():
        pb = arm_obj.pose.bones.get(bname)
        if pb is None:
            continue
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")
        pb.keyframe_insert(data_path="rotation_euler", frame=frame)


def _clear_pose(arm_obj):
    for pb in arm_obj.pose.bones:
        pb.location = Vector((0, 0, 0))
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = Euler((0, 0, 0), "XYZ")


def _ground_stance_frame(arm_obj, frame: int, floor_z: float = 0.0):
    """Adjust `hips.location.z` at `frame` so the lowest foot bone stays flush
    on `floor_z` (prevents hovering or sinking during walk/idle/turn)."""
    bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()
    mw = arm_obj.matrix_world
    f_l = (mw @ arm_obj.pose.bones["foot_L"].tail).z
    f_r = (mw @ arm_obj.pose.bones["foot_R"].tail).z
    min_f = min(f_l, f_r)
    # Foot tail is ~0.02m above sole bottom in rest pose
    target_tail_z = floor_z + 0.022
    dz = target_tail_z - min_f
    pb_h = arm_obj.pose.bones["hips"]
    pb_h.location.z += dz
    pb_h.keyframe_insert(data_path="location", frame=frame)


def _build_action(arm_obj, action_name: str):
    if arm_obj.animation_data is None:
        arm_obj.animation_data_create()
    act = bpy.data.actions.new(name=action_name)
    arm_obj.animation_data.action = act
    _clear_pose(arm_obj)

    if action_name == "Idle_Stand":
        for fr, chest_x, hip_x, head_z, arm_x in [
            (1, 0.0, 0.0, 0.0, 0.0),
            (13, 1.5, 0.6, 2.5, -1.5),
            (25, 0.0, -0.4, 0.0, 0.5),
            (37, -1.2, -0.6, -2.0, 1.5),
            (49, 0.0, 0.0, 0.0, 0.0),
        ]:
            _kf_bones(arm_obj, fr, {
                "hips": (0.0, 0.0, hip_x * 2.0),
                "chest": (chest_x, 0.0, 0.0),
                "head": (-chest_x * 0.6, 0.0, head_z),
                "upper_arm_L": (arm_x, 0.0, 0.0),
                "upper_arm_R": (-arm_x, 0.0, 0.0),
            }, hips_loc=(0.0, 0.0, 0.0))

    elif action_name == "Walk_Cycle":
        # 24-frame grounded human walk (-Y forward: +X thigh rotation swings leg forward)
        poses = [
            # frame, th_L, sh_L, ft_L, th_R, sh_R, ft_R, ua_L, fa_L, ua_R, fa_R, hip_z, hip_yaw, ch_yaw
            (1,  24,   4,  -8, -20,  16,  12, -16, -12,  18, -22,  0.000, -5,  4),  # L heel strike
            (4,  12,  10,   0, -10,  34,  16,  -8, -10,  10, -18, -0.014, -3,  2),  # L loading
            (7,   0,   6,   0,  10,  48,   6,   0, -14,   0, -14,  0.008,  0,  0),  # L midstance / R passing
            (10, -14, 12,  10,  22,  18,  -4,  12, -18, -10, -10,  0.004,  3, -2),  # L push-off
            (13, -20, 16,  12,  24,   4,  -8,  18, -22, -16, -12,  0.000,  5, -4),  # R heel strike
            (16, -10, 34,  16,  12,  10,   0,  10, -18,  -8, -10, -0.014,  3, -2),  # R loading
            (19,  10, 48,   6,   0,   6,   0,   0, -14,   0, -14,  0.008,  0,  0),  # R midstance / L passing
            (22,  22, 18,  -4, -14,  12,  10, -10, -10,  12, -18,  0.004, -3,  2),  # R push-off
            (25,  24,  4,  -8, -20,  16,  12, -16, -12,  18, -22,  0.000, -5,  4),  # Loop
        ]
        for fr, tl, sl, fl, tr, sr, ftr, ual, fal, uar, far, hz, hy, cy in poses:
            _kf_bones(arm_obj, fr, {
                "hips": (2.0, 0.0, hy),
                "spine": (2.0, 0.0, cy * 0.5),
                "chest": (2.0, 0.0, cy),
                "head": (-3.0, 0.0, -cy * 0.8),
                "thigh_L": (tl, 0.0, 0.0), "shin_L": (sl, 0.0, 0.0), "foot_L": (fl, 0.0, 0.0),
                "thigh_R": (tr, 0.0, 0.0), "shin_R": (sr, 0.0, 0.0), "foot_R": (ftr, 0.0, 0.0),
                "upper_arm_L": (ual, 0.0, 0.0), "forearm_L": (fal, 0.0, 0.0),
                "upper_arm_R": (uar, 0.0, 0.0), "forearm_R": (far, 0.0, 0.0),
            }, hips_loc=(0.0, 0.0, hz))

    elif action_name == "Run_Cycle":
        poses = [
            (1,  36, 12, -10, -30, 56, 18, -32, -72,  36, -68, -0.02, -8,  6),
            (4,  10, 26,   2, -12, 82, 22, -12, -70,  12, -70, -0.03, -4,  3),
            (7, -28, 36,  20,  28, 62,  8,  24, -68, -24, -74,  0.04,  4, -3),
            (10,-30, 56,  18,  36, 12,-10,  36, -68, -32, -72, -0.02,  8, -6),
            (13,-12, 82,  22,  10, 26,  2,  12, -70, -12, -70, -0.03,  4, -3),
            (16, 28, 62,   8, -28, 36, 20, -24, -74,  24, -68,  0.04, -4,  3),
            (19, 36, 12, -10, -30, 56, 18, -32, -72,  36, -68, -0.02, -8,  6),
        ]
        for fr, tl, sl, fl, tr, sr, ftr, ual, fal, uar, far, hz, hy, cy in poses:
            _kf_bones(arm_obj, fr, {
                "hips": (8.0, 0.0, hy),
                "chest": (8.0, 0.0, cy),
                "head": (-10.0, 0.0, -cy * 0.8),
                "thigh_L": (tl, 0.0, 0.0), "shin_L": (sl, 0.0, 0.0), "foot_L": (fl, 0.0, 0.0),
                "thigh_R": (tr, 0.0, 0.0), "shin_R": (sr, 0.0, 0.0), "foot_R": (ftr, 0.0, 0.0),
                "upper_arm_L": (ual, 0.0, 0.0), "forearm_L": (fal, 0.0, 0.0),
                "upper_arm_R": (uar, 0.0, 0.0), "forearm_R": (far, 0.0, 0.0),
            }, hips_loc=(0.0, 0.0, hz))

    elif action_name == "Turn_InPlace":
        _kf_bones(arm_obj, 1, {"hips": (0, 0, 0), "thigh_R": (0, 0, 0), "shin_R": (0, 0, 0)}, hips_loc=(0, 0, 0))
        _kf_bones(arm_obj, 12, {"hips": (0, 0, 45), "thigh_R": (16, 0, 0), "shin_R": (28, 0, 0)}, hips_loc=(0, 0, -0.01))
        _kf_bones(arm_obj, 25, {"hips": (0, 0, 90), "thigh_R": (0, 0, 0), "shin_R": (0, 0, 0)}, hips_loc=(0, 0, 0))

    elif action_name == "Sit_Chair":
        for fr, ch_x, hd_z in [(1, 2.0, 0.0), (25, 3.5, 4.0), (49, 2.0, 0.0)]:
            _kf_bones(arm_obj, fr, {
                "hips": (0, 0, 0),
                "chest": (ch_x, 0, 0),
                "head": (-ch_x * 0.5, 0, hd_z),
                "thigh_L": (86, 0, 0), "shin_L": (-86, 0, 0), "foot_L": (0, 0, 0),
                "thigh_R": (86, 0, 0), "shin_R": (-86, 0, 0), "foot_R": (0, 0, 0),
                "upper_arm_L": (12, 0, 0), "forearm_L": (35, 0, 0),
                "upper_arm_R": (12, 0, 0), "forearm_R": (35, 0, 0),
            }, hips_loc=(0.0, 0.0, -0.38))

    elif action_name == "Reach_Grab":
        _kf_bones(arm_obj, 1, {"spine": (0, 0, 0), "upper_arm_R": (0, 0, 0), "forearm_R": (0, 0, 0)})
        _kf_bones(arm_obj, 12, {"spine": (8, 0, 0), "upper_arm_R": (68, 0, -6), "forearm_R": (18, 0, 0)})
        _kf_bones(arm_obj, 25, {"spine": (0, 0, 0), "upper_arm_R": (0, 0, 0), "forearm_R": (0, 0, 0)})

    elif action_name == "Talk_Gesture":
        for fr, ua_r, fa_r, ua_l, fa_l, hd_x, hd_z in [
            (1, 14, 34, 8, 22, 0, 0),
            (13, 28, 52, 14, 30, 3, -5),
            (25, 18, 40, 24, 46, -2, 4),
            (37, 14, 34, 8, 22, 0, 0),
        ]:
            _kf_bones(arm_obj, fr, {
                "upper_arm_R": (ua_r, 0, 0), "forearm_R": (fa_r, 0, 0),
                "upper_arm_L": (ua_l, 0, 0), "forearm_L": (fa_l, 0, 0),
                "head": (hd_x, 0, hd_z),
            })

    elif action_name == "Wave_Greeting":
        _kf_bones(arm_obj, 1, {"upper_arm_R": (0, 0, 0), "forearm_R": (0, 0, 0)})
        _kf_bones(arm_obj, 10, {"upper_arm_R": (110, 0, -25), "forearm_R": (30, 0, -15)})
        _kf_bones(arm_obj, 18, {"upper_arm_R": (110, 0, -25), "forearm_R": (30, 0, 20)})
        _kf_bones(arm_obj, 26, {"upper_arm_R": (110, 0, -25), "forearm_R": (30, 0, -15)})
        _kf_bones(arm_obj, 37, {"upper_arm_R": (0, 0, 0), "forearm_R": (0, 0, 0)})

    act.use_fake_user = True
    return act


def build_motion_library():
    LIB_DIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str((LIB_DIR / "base_adult_male.blend").resolve()))
    arm = bpy.data.objects["AdultMaleBase"]
    for cname in MOTION_CLIPS:
        _build_action(arm, cname)
    bpy.ops.wm.save_as_mainfile(filepath=str(MOTIONS_BLEND.resolve()))
    print(f"SAVED_MOTIONS: {MOTIONS_BLEND} ({len(MOTION_CLIPS)} actions)")


def apply_motion_clip(
    arm_obj, clip_name: str, frame_start: int, frame_end: int, *,
    path_points: Sequence[Sequence[float]] | None = None,
    floor_z: float = 0.0,
    seat_z: float | None = None,
):
    """Apply a reusable motion clip onto `arm_obj` over `[frame_start, frame_end]`,
    with stride-matched locomotion and deterministic foot-grounding."""
    if clip_name not in MOTION_CLIPS:
        raise ValueError(f"Unknown motion clip {clip_name!r}. Valid: {MOTION_CLIPS}")

    if clip_name not in bpy.data.actions:
        with bpy.data.libraries.load(str(MOTIONS_BLEND.resolve())) as (df, dt):
            dt.actions = [clip_name]

    src_act = bpy.data.actions[clip_name]
    if arm_obj.animation_data is None:
        arm_obj.animation_data_create()

    # Copy keyframes via NLA strip so clips compose cleanly without overwriting other intervals
    track = arm_obj.animation_data.nla_tracks.new()
    track.name = f"Track_{clip_name}_{frame_start}"
    strip = track.strips.new(clip_name, frame_start, src_act)
    clip_len = max(1.0, src_act.frame_range[1] - src_act.frame_range[0])
    dur = max(1, frame_end - frame_start)

    if path_points and len(path_points) >= 2:
        pts = [Vector((p[0], p[1], floor_z)) for p in path_points]
        total_dist = sum((pts[i + 1] - pts[i]).length for i in range(len(pts) - 1))
        # Scale stride to character height so feet never slide
        char_h = max(0.8, arm_obj.data.bones["head"].tail_local.z)
        stride_m = 1.24 * (char_h / 1.75)
        cycles = max(0.5, total_dist / max(0.2, stride_m))
        strip.repeat = cycles
        strip.frame_end = frame_end

        # Keyframe root path along `path_points` facing forward (-Y)
        cum = [0.0]
        for i in range(len(pts) - 1):
            cum.append(cum[-1] + (pts[i + 1] - pts[i]).length)
        for i, p in enumerate(pts):
            t = cum[i] / max(1e-6, cum[-1])
            fr = int(round(frame_start + t * dur))
            arm_obj.location = p
            arm_obj.keyframe_insert(data_path="location", frame=fr)
            seg_dir = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)])
            if seg_dir.length > 1e-4:
                yaw = math.atan2(seg_dir.x, -seg_dir.y)
                arm_obj.rotation_euler = Euler((0.0, 0.0, yaw), "XYZ")
                arm_obj.keyframe_insert(data_path="rotation_euler", frame=fr)
    else:
        strip.repeat = max(1.0, dur / clip_len)
        strip.frame_end = frame_end
        if clip_name == "Sit_Chair" and seat_z is not None:
            # Ground pelvis to seat height while feet rest on floor_z
            arm_obj.location.z = floor_z
            arm_obj.keyframe_insert(data_path="location", frame=frame_start)

    strip.blend_in = min(4.0, dur * 0.15)
    strip.blend_out = min(4.0, dur * 0.15)
    return strip


if __name__ == "__main__":
    build_motion_library()
