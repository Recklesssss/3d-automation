"""Remake of 'The Records That Didn't Exist' using the Reusable Faceted Low-Poly Library.

Features:
- Balthazar, Guide Runner, 6 diverse Family/Spectators, and Pine Trees/Boulders
  all spawned from engine/stylized_library.py (consistent 19-bone rig, flat-shaded
  faceted YouTube Shorts style, zero clothing poke-through).
- 24-frame biomechanical running cycle at 30 FPS (Contact -> Loading -> Push-off ->
  Swing -> Flight -> Contact) with opposite arm/leg swing, backward knee flexion,
  pelvis/torso counter-rotation, and head stabilization.
- Dynamic yellow tether baked directly to hand_L and hand_R across all 1020 frames.
- 9 vertical 9:16 (1080x1920) camera cuts synced to the supplied 34s voice-over.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector

ROOT = Path(r"c:\Users\Brook\Desktop\EDITING\3d automation")
sys.path.insert(0, str(ROOT / "engine"))
import stylized_library as lib

VO_PATH = Path(r"C:\Users\Brook\.gemini\antigravity\brain\8768a29f-1980-48dc-9236-e4d694f0fd5f\.user_uploaded\uploaded_media_1797751048548.wav")
OUT_DIR = ROOT / "build_output" / "the_records_short_stylized"
BLEND_OUT = OUT_DIR / "the_records_short_stylized.blend"


def _bm_box(center, size) -> bmesh.types.BMesh:
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((*size, 1.0)))
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector(center))
    return bm


def _look_euler(cam_pos: Vector, target_pos: Vector) -> Euler:
    return (target_pos - cam_pos).normalized().to_track_quat("-Z", "Y").to_euler("XYZ")


def _build_environment(root_col):
    env_col = lib._col("Environment", root_col)
    m_track = lib._mat("TrackRed", (0.66, 0.23, 0.17), roughness=0.84)
    m_line = lib._mat("TrackWhite", (0.94, 0.94, 0.92), roughness=0.65)
    m_grass = lib._mat("InfieldGrass", (0.24, 0.44, 0.20), roughness=0.92)
    m_conc = lib._mat("Concrete", (0.58, 0.59, 0.60), roughness=0.86)
    m_metal = lib._mat("MetalRail", (0.76, 0.78, 0.80), roughness=0.35, metallic=0.7)
    m_blue = lib._mat("BleacherBlue", (0.18, 0.38, 0.70), roughness=0.60)
    m_banner = lib._mat("FinishBanner", (0.12, 0.32, 0.66), roughness=0.50)
    m_rock = lib._mat("RockGrey", (0.48, 0.49, 0.50), roughness=0.88)

    lib._faceted_obj("TrackSurface", _bm_box((14.0, 0.0, -0.05), (44.0, 7.6, 0.1)), env_col, m_track)
    for li in range(7):
        y = -3.6 + li * 1.2
        lib._faceted_obj(f"LaneLine_{li}", _bm_box((14.0, y, 0.004), (44.0, 0.06, 0.008)), env_col, m_line)
    lib._faceted_obj("StartLine", _bm_box((0.0, 0.0, 0.005), (0.14, 7.2, 0.009)), env_col, m_line)
    lib._faceted_obj("FinishLine", _bm_box((24.0, 0.0, 0.005), (0.18, 7.2, 0.009)), env_col, m_line)
    lib._faceted_obj("GrassSouth", _bm_box((14.0, -14.0, -0.07), (56.0, 20.5, 0.12)), env_col, m_grass)
    lib._faceted_obj("GrassNorth", _bm_box((14.0, 14.0, -0.07), (56.0, 20.5, 0.12)), env_col, m_grass)
    lib._faceted_obj("SpectatorApron", _bm_box((14.0, 6.2, -0.03), (44.0, 4.8, 0.06)), env_col, m_conc)
    lib._faceted_obj("BarrierTopRail", _bm_box((14.0, 3.95, 0.96), (40.0, 0.06, 0.06)), env_col, m_metal)
    for px in range(-4, 34, 4):
        lib._faceted_obj(f"BarrierPost_{px}", _bm_box((float(px), 3.95, 0.48), (0.06, 0.06, 0.96)), env_col, m_metal)
    for tier in range(3):
        by = 5.4 + tier * 0.95
        bz = 0.25 + tier * 0.45
        lib._faceted_obj(f"BleacherStep_{tier}", _bm_box((14.0, by, bz), (26.0, 0.92, 0.45)), env_col, m_conc)
        lib._faceted_obj(f"BleacherSeat_{tier}", _bm_box((14.0, by - 0.12, bz + 0.26), (25.6, 0.48, 0.08)), env_col, m_blue)
    for sy in (-3.85, 3.85):
        lib._faceted_obj(f"FinishPost_{'L' if sy > 0 else 'R'}", _bm_box((24.0, sy, 1.6), (0.14, 0.14, 3.2)), env_col, m_metal)
    lib._faceted_obj("FinishOverhead", _bm_box((24.0, 0.0, 3.1), (0.18, 7.8, 0.42)), env_col, m_banner)

    tape = lib._faceted_obj("FinishTape", _bm_box((24.0, 0.6, 0.88), (0.03, 2.5, 0.065)), env_col, m_line)
    tape.keyframe_insert(data_path="scale", frame=1)
    tape.keyframe_insert(data_path="scale", frame=748)
    tape.scale = Vector((1.0, 0.01, 0.01))
    tape.keyframe_insert(data_path="scale", frame=756)

    # Stylized faceted pine trees + boulders matching reference art direction
    tree_col = lib._col("StylizedTrees", env_col)
    for idx, (tx, ty, h, sc) in enumerate([
        (-5.2, 9.6, 3.8, 1.0),
        (1.8, 10.4, 4.3, 1.1),
        (8.6, 9.8, 3.6, 0.95),
        (15.8, 10.6, 4.5, 1.15),
        (22.4, 9.9, 4.0, 1.0),
        (29.8, 10.4, 4.2, 1.05),
    ]):
        tr = lib.build_stylized_pine_tree(f"Pine_{idx}", tree_col, height=h, seed=idx + 1)
        tr.location = Vector((tx, ty, 0.0))
        tr.scale = Vector((sc, sc, sc))

    for ri, (rx, ry, sc) in enumerate([(-2.5, 8.8, 0.5), (6.0, 9.1, 0.6), (18.5, 8.9, 0.55), (27.5, 9.0, 0.65)]):
        bm_r = bmesh.new()
        lib._add_ico(bm_r, (rx, ry, 0.16 * sc), (0.52 * sc, 0.44 * sc, 0.32 * sc), subdiv=1)
        lib._faceted_obj(f"Boulder_{ri}", bm_r, tree_col, m_rock)


def _kf_pose(arm, frame: int, loc=None, rot_deg=None, bones: dict | None = None):
    if loc is not None:
        arm.location = Vector(loc)
        arm.keyframe_insert(data_path="location", frame=frame)
    if rot_deg is not None:
        arm.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")
        arm.keyframe_insert(data_path="rotation_euler", frame=frame)
    if bones:
        for bname, vals in bones.items():
            pb = arm.pose.bones.get(bname)
            if pb is None:
                continue
            pb.rotation_mode = "XYZ"
            if "rot" in vals:
                pb.rotation_euler = Euler(tuple(math.radians(a) for a in vals["rot"]), "XYZ")
                pb.keyframe_insert(data_path="rotation_euler", frame=frame)
            if "loc" in vals:
                pb.location = Vector(vals["loc"])
                pb.keyframe_insert(data_path="location", frame=frame)


def _neutral():
    return {
        b: {"loc": (0.0, 0.0, 0.0), "rot": (0.0, 0.0, 0.0)}
        for b in [
            "hips", "spine", "chest", "head",
            "upper_arm_L", "forearm_L", "upper_arm_R", "forearm_R",
            "thigh_L", "shin_L", "foot_L", "thigh_R", "shin_R", "foot_R",
        ]
    }


def _biomech_run_pose(phase_idx: int, tether_side: str, is_child: bool) -> dict:
    # 8-phase 24-frame biomechanical stride (Contact -> Loading -> Push-off -> Flight -> mirror)
    half_cycle = [
        (-0.015,  5.0,  6.0, -4.0,   26.0, -14.0,  10.0,  -22.0, -34.0,  -8.0,  -28.0,  76.0,  26.0,  72.0),  # 0: Contact R
        (-0.030,  2.0,  7.0, -2.0,    8.0, -28.0,   4.0,    6.0, -76.0, -12.0,  -12.0,  82.0,  12.0,  80.0),  # 1: Loading R
        ( 0.004, -4.0,  7.0,  3.0,  -24.0, -12.0, -24.0,   32.0, -56.0,   4.0,   26.0,  72.0, -26.0,  78.0),  # 2: Push-off R
        ( 0.032, -6.0,  6.0,  4.0,  -28.0, -60.0, -14.0,   34.0, -26.0,  12.0,   32.0,  68.0, -32.0,  70.0),  # 3: Flight
    ]
    idx = phase_idx % 8
    mirror = idx >= 4
    row = half_cycle[idx % 4]
    (hy, pyaw, sp_p, sp_y, rt, rk, ra, lt, lk, la, rarm, relb, larm, lelb) = row
    if mirror:
        pyaw, sp_y = -pyaw, -sp_y
        rt, rk, ra, lt, lk, la = lt, lk, la, rt, rk, ra
        rarm, relb, larm, lelb = larm, lelb, rarm, relb

    hy_scaled = hy * (0.78 if is_child else 1.0)
    bones = {
        "hips": {"loc": (0.0, hy_scaled, 0.0), "rot": (0.0, 0.0, pyaw)},
        "spine": {"rot": (sp_p, 0.0, sp_y)},
        "chest": {"rot": (sp_p * 0.5, 0.0, sp_y * 0.5)},
        "head": {"rot": (-sp_p * 1.1, 0.0, -sp_y * 0.8)},
        "thigh_R": {"rot": (rt, 0.0, 0.0)},
        "shin_R": {"rot": (rk, 0.0, 0.0)},
        "foot_R": {"rot": (ra, 0.0, 0.0)},
        "thigh_L": {"rot": (lt, 0.0, 0.0)},
        "shin_L": {"rot": (lk, 0.0, 0.0)},
        "foot_L": {"rot": (la, 0.0, 0.0)},
        "upper_arm_R": {"rot": (rarm, 0.0, 4.0)},
        "forearm_R": {"rot": (relb, 0.0, 0.0)},
        "upper_arm_L": {"rot": (larm, 0.0, -4.0)},
        "forearm_L": {"rot": (lelb, 0.0, 0.0)},
    }
    if tether_side == "L":
        bones["upper_arm_L"] = {"rot": (16.0 + larm * 0.22, 0.0, -8.0)}
        bones["forearm_L"] = {"rot": (52.0, 0.0, 0.0)}
    else:
        bones["upper_arm_R"] = {"rot": (14.0 + rarm * 0.22, 0.0, 8.0)}
        bones["forearm_R"] = {"rot": (50.0, 0.0, 0.0)}
    return bones


def _bake_tether(root_col, boy, guide, f_start=1, f_end=1020, step=2):
    p_col = lib._col("Props", root_col)
    m_tether = lib._mat("TetherYellow", (0.98, 0.74, 0.12), roughness=0.45)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=8, radius1=0.014, radius2=0.014, depth=1.0)
    tether = lib._faceted_obj("GuideTether", bm, p_col, m_tether)
    tether["engine_id"] = "short_tether"
    tether.rotation_mode = "QUATERNION"
    up_z = Vector((0, 0, 1))
    scene = bpy.context.scene
    for fr in list(range(f_start, f_end + 1, step)) + [f_end]:
        scene.frame_set(fr)
        bpy.context.view_layer.update()
        pa = boy.matrix_world @ boy.pose.bones["hand_L"].head.lerp(boy.pose.bones["hand_L"].tail, 0.6)
        pb = guide.matrix_world @ guide.pose.bones["hand_R"].head.lerp(guide.pose.bones["hand_R"].tail, 0.6)
        v = pb - pa
        tether.location = (pa + pb) * 0.5
        tether.rotation_quaternion = up_z.rotation_difference(v.normalized())
        tether.scale = Vector((1.0, 1.0, max(0.05, v.length)))
        tether.keyframe_insert(data_path="location", frame=fr)
        tether.keyframe_insert(data_path="rotation_quaternion", frame=fr)
        tether.keyframe_insert(data_path="scale", frame=fr)
    scene.frame_set(f_start)
    bpy.context.view_layer.update()


def _animate(boy, guide, spectators):
    # Save reusable 24f run actions
    for arm, aname, side, is_c in (
        (boy, "Balthazar_RunCycle_24f", "L", True),
        (guide, "Guide_RunCycle_24f", "R", False),
    ):
        act = bpy.data.actions.new(aname)
        arm.animation_data_create()
        arm.animation_data.action = act
        for idx in range(9):
            _kf_pose(arm, idx * 3, bones=_biomech_run_pose(idx % 8, side, is_c))

    boy.animation_data.action = bpy.data.actions.new("Balthazar_Short_1020f")
    guide.animation_data.action = bpy.data.actions.new("Guide_Short_1020f")

    boy_y, guide_y = 0.22, 1.02
    # Scene 1 (1..120): Balthazar jogs to starting line
    _kf_pose(boy, 1, loc=(-2.8, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())
    for k, fr in enumerate(range(12, 108, 3)):
        u = (fr - 12) / 96.0
        _kf_pose(boy, fr, loc=(-2.8 + u * 2.8, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_biomech_run_pose(k, "L", True))
    _kf_pose(boy, 120, loc=(0.0, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())

    # Guide enters in Scene 2
    _kf_pose(guide, 1, loc=(-2.2, guide_y + 0.8, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())
    _kf_pose(guide, 180, loc=(-2.2, guide_y + 0.8, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())
    _kf_pose(guide, 240, loc=(-0.1, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())

    prep_b = _neutral()
    prep_b["spine"] = {"rot": (8.0, 0.0, 0.0)}
    prep_b["upper_arm_L"] = {"rot": (22.0, 0.0, -8.0)}
    prep_b["forearm_L"] = {"rot": (45.0, 0.0, 0.0)}
    prep_g = _neutral()
    prep_g["spine"] = {"rot": (6.0, 0.0, 0.0)}
    prep_g["upper_arm_R"] = {"rot": (22.0, 0.0, 10.0)}
    prep_g["forearm_R"] = {"rot": (42.0, 0.0, 0.0)}
    _kf_pose(boy, 290, loc=(0.0, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=prep_b)
    _kf_pose(guide, 290, loc=(0.0, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=prep_g)
    _kf_pose(boy, 345, loc=(0.0, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=prep_b)
    _kf_pose(guide, 345, loc=(0.0, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=prep_g)

    # Scene 3 & 4 (348..756): Run together using 24-frame stride
    run_start, run_end = 348, 756
    for k, fr in enumerate(range(run_start, run_end + 1, 3)):
        u = (fr - run_start) / (run_end - run_start)
        ease = (u ** 1.25) if u < 0.2 else (0.2 ** 1.25 + (u - 0.2) * 1.1)
        ease = min(1.0, ease / (0.2 ** 1.25 + 0.8 * 1.1))
        x = ease * 24.0
        _kf_pose(boy, fr, loc=(x, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_biomech_run_pose(k, "L", True))
        _kf_pose(guide, fr, loc=(x, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=_biomech_run_pose(k, "R", False))

    # Scene 5 (757..1020): Stop & proud celebration
    _kf_pose(boy, 815, loc=(25.85, 0.30, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())
    _kf_pose(guide, 815, loc=(26.65, 0.58, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())

    celeb_b = _neutral()
    celeb_b["spine"] = {"rot": (-4.0, 0.0, 0.0)}
    celeb_b["upper_arm_L"] = {"rot": (16.0, 0.0, -8.0)}
    celeb_b["forearm_L"] = {"rot": (42.0, 0.0, 0.0)}
    celeb_b["upper_arm_R"] = {"rot": (138.0, 0.0, 12.0)}
    celeb_b["forearm_R"] = {"rot": (20.0, 0.0, 0.0)}
    congrats_g = _neutral()
    congrats_g["head"] = {"rot": (4.0, 0.0, 14.0)}
    congrats_g["upper_arm_L"] = {"rot": (132.0, 0.0, -14.0)}
    congrats_g["forearm_L"] = {"rot": (20.0, 0.0, 0.0)}
    congrats_g["upper_arm_R"] = {"rot": (16.0, 0.0, 10.0)}
    congrats_g["forearm_R"] = {"rot": (40.0, 0.0, 0.0)}

    _kf_pose(boy, 875, loc=(25.85, 0.30, 0.0), rot_deg=(0, 0, 12.0), bones=celeb_b)
    _kf_pose(guide, 875, loc=(26.65, 0.58, 0.0), rot_deg=(0, 0, -18.0), bones=congrats_g)
    _kf_pose(boy, 1020, loc=(25.85, 0.30, 0.0), rot_deg=(0, 0, 6.0), bones=celeb_b)
    _kf_pose(guide, 1020, loc=(26.65, 0.58, 0.0), rot_deg=(0, 0, -22.0), bones=congrats_g)

    # Spectators cheering & clapping on bleachers
    for idx, sp in enumerate(spectators):
        for fr in range(1, 1021, 18):
            up = 115.0 if (fr // 18 + idx) % 2 == 0 else 48.0
            _kf_pose(sp, fr, bones={
                "upper_arm_L": {"rot": (up, 0.0, -18.0)},
                "forearm_L": {"rot": (25.0, 0.0, 0.0)},
                "upper_arm_R": {"rot": (up, 0.0, 18.0)},
                "forearm_R": {"rot": (25.0, 0.0, 0.0)},
            })


def _setup_cameras(root_col):
    cam_col = lib._col("Cameras", root_col)
    scene = bpy.context.scene
    cuts = [
        (1, "Cam_S1_WideStart", 28.0, (4.8, -5.8, 1.15), (-0.4, 0.5, 0.85), (3.4, -4.4, 1.05), (0.0, 0.35, 0.90), 120),
        (121, "Cam_S2_Face", 48.0, (1.5, -1.75, 1.18), (0.0, 0.22, 1.08), (1.25, -1.45, 1.16), (0.0, 0.22, 1.08), 190),
        (191, "Cam_S2_Shoes", 42.0, (0.95, -1.55, 0.30), (0.0, 0.22, 0.14), (0.75, -1.35, 0.25), (0.0, 0.22, 0.14), 240),
        (241, "Cam_S2_TetherPrep", 38.0, (2.0, -2.1, 0.92), (0.0, 0.62, 0.78), (1.7, -1.85, 0.88), (0.0, 0.62, 0.78), 330),
        (331, "Cam_S3_StartRun", 32.0, (2.2, -4.5, 1.15), (0.6, 0.60, 0.92), (8.2, -4.5, 1.15), (7.6, 0.60, 0.92), 510),
        (511, "Cam_S4_TrackSide", 34.0, (8.8, -4.7, 1.12), (8.2, 0.60, 0.95), (17.6, -4.7, 1.12), (16.8, 0.60, 0.95), 640),
        (641, "Cam_S4_TrackFront34", 34.0, (22.5, -3.6, 1.15), (17.0, 0.60, 0.95), (27.8, -3.3, 1.12), (24.0, 0.60, 0.95), 750),
        (751, "Cam_S5_Finish", 34.0, (28.8, -4.0, 1.35), (26.2, 0.45, 1.02), (27.6, -3.4, 1.25), (26.2, 0.45, 1.05), 880),
        (881, "Cam_S5_HeroClose", 35.0, (26.2, -3.45, 1.18), (26.2, 0.45, 1.05), (26.2, -2.85, 1.16), (26.2, 0.45, 1.06), 1020),
    ]
    first = None
    for idx, (fs, cname, lens, p0, t0, p1, t1, fe) in enumerate(cuts):
        cd = bpy.data.cameras.new(cname)
        cd.lens = lens
        cd.clip_end = 150.0
        co = bpy.data.objects.new(cname, cd)
        co.rotation_mode = "XYZ"
        lib._link(co, cam_col)
        co.location = Vector(p0)
        co.rotation_euler = _look_euler(Vector(p0), Vector(t0))
        co.keyframe_insert(data_path="location", frame=fs)
        co.keyframe_insert(data_path="rotation_euler", frame=fs)
        co.location = Vector(p1)
        co.rotation_euler = _look_euler(Vector(p1), Vector(t1))
        co.keyframe_insert(data_path="location", frame=fe)
        co.keyframe_insert(data_path="rotation_euler", frame=fe)
        m = scene.timeline_markers.new(f"M_{cname}", frame=fs)
        m.camera = co
        if idx == 0:
            first = co
    scene.camera = first


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    lib._clear_scene()

    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.render.fps = 30
    scene.frame_start = 1
    scene.frame_end = 1020
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1920
    scene.render.resolution_percentage = 100

    world = scene.world or bpy.data.worlds.new("DaylightSky")
    scene.world = world
    world.color = (0.55, 0.74, 0.94)
    world.use_nodes = True
    bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
    if bg:
        bg.inputs["Color"].default_value = (0.55, 0.74, 0.94, 1.0)
        bg.inputs["Strength"].default_value = 1.1

    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.background_type = "WORLD"

    root_col = lib._col("TheRecordsShort_Stylized")
    _build_environment(root_col)

    sun_data = bpy.data.lights.new("DaylightSun", "SUN")
    sun_data.energy = 3.2
    sun_data.color = (1.0, 0.96, 0.88)
    sun_obj = bpy.data.objects.new("DaylightSun", sun_data)
    sun_obj.rotation_euler = Euler((math.radians(48.0), math.radians(-22.0), math.radians(32.0)), "XYZ")
    lib._link(sun_obj, root_col)

    char_col = lib._col("Characters", root_col)
    boy = lib.build_stylized_character(
        "Balthazar", char_col,
        archetype="child", hair_style="short_bangs",
        shirt_rgb=(0.10, 0.42, 0.92), shorts_rgb=(0.18, 0.28, 0.46),
        shoe_rgb=(0.88, 0.16, 0.18), skin_rgb=(0.92, 0.72, 0.58),
        hair_rgb=(0.30, 0.16, 0.08), engine_id="short_balthazar",
    )
    guide = lib.build_stylized_character(
        "GuideRunner", char_col,
        archetype="adult_male", hair_style="quiff",
        shirt_rgb=(0.96, 0.44, 0.10), shorts_rgb=(0.44, 0.14, 0.16),
        shoe_rgb=(0.88, 0.18, 0.18), skin_rgb=(0.88, 0.68, 0.52),
        hair_rgb=(0.12, 0.10, 0.09), engine_id="short_guide",
    )

    spec_col = lib._col("Spectators", root_col)
    spec_defs = [
        (4.2, 5.15, 0.48, "adult_female", "ponytail", (0.90, 0.36, 0.44), (0.20, 0.26, 0.38), (0.86, 0.66, 0.52), (0.24, 0.14, 0.08)),
        (7.5, 5.15, 0.48, "adult_male", "short_bangs", (0.94, 0.76, 0.24), (0.18, 0.20, 0.24), (0.62, 0.42, 0.28), (0.10, 0.08, 0.07)),
        (12.2, 5.15, 0.48, "adult_female", "bun", (0.26, 0.66, 0.54), (0.18, 0.26, 0.42), (0.88, 0.68, 0.54), (0.45, 0.32, 0.16)),
        (18.5, 5.15, 0.48, "adult_male", "quiff", (0.46, 0.34, 0.76), (0.16, 0.16, 0.20), (0.84, 0.64, 0.48), (0.16, 0.12, 0.10)),
        (22.2, 5.15, 0.48, "adult_female", "ponytail", (0.22, 0.52, 0.86), (0.20, 0.20, 0.24), (0.54, 0.35, 0.24), (0.09, 0.08, 0.08)),
        (25.4, 5.15, 0.48, "adult_male", "short_bangs", (0.88, 0.38, 0.28), (0.18, 0.24, 0.32), (0.86, 0.66, 0.52), (0.34, 0.20, 0.10)),
    ]
    spectators = []
    for i, (x, y, z, arch, hstyle, sh_c, pt_c, sk_c, hr_c) in enumerate(spec_defs):
        sp = lib.build_stylized_character(
            f"Spectator_{i}", spec_col,
            archetype=arch, hair_style=hstyle,
            shirt_rgb=sh_c, shorts_rgb=pt_c, skin_rgb=sk_c, hair_rgb=hr_c,
        )
        sp.location = Vector((x, y, z))
        spectators.append(sp)

    _animate(boy, guide, spectators)
    _bake_tether(root_col, boy, guide, 1, 1020, step=2)
    _setup_cameras(root_col)

    if VO_PATH.exists():
        if not scene.sequence_editor:
            scene.sequence_editor_create()
        strips = getattr(scene.sequence_editor, "strips", None) or getattr(scene.sequence_editor, "sequences", None)
        if strips is not None:
            strips.new_sound(name="VoiceOver", filepath=str(VO_PATH.resolve()), channel=1, frame_start=1)

    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_OUT.resolve()))
    print("SAVED_STYLIZED_BLEND:", BLEND_OUT)


if __name__ == "__main__":
    main()
