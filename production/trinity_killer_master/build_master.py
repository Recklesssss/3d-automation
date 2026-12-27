"""TRINITY KILLER — Master 3D Cinematic Production (Synced to 64.11s VO @ 24 FPS).

Uses the normalized CLO-derived relaxed-rest-pose character library,
modular outfit/shoe library, Humans-adapted hair/beard/brow/age features,
grounded essential human motion clips (zero hovering), and reference-grounded
props (`props_library.py`).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

ROOT = Path(r"c:\Users\Brook\Desktop\EDITING\3d automation")
if str(ROOT / "engine") not in sys.path:
    sys.path.insert(0, str(ROOT / "engine"))

import motion_library as ml
import props_library as pl
import wardrobe_library as wl

VO_PATH = Path(r"C:\Users\Brook\.gemini\antigravity\brain\8768a29f-1980-48dc-9236-e4d694f0fd5f\.user_uploaded\uploaded_media_1798365096002.wav")
OUT_DIR = ROOT / "build_output" / "trinity_killer_master"
BLEND_PATH = OUT_DIR / "trinity_killer_master.blend"

FPS = 24
TOTAL_FRAMES = 1539  # 64.11s @ 24 fps


def _col(name: str, parent=None):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        target = parent if parent is not None else bpy.context.scene.collection
        target.children.link(c)
    return c


def _link(obj, col):
    if obj.name not in col.objects:
        col.objects.link(obj)


def _mat(name: str, rgb, roughness: float = 0.75, metallic: float = 0.0, emission=None, emission_strength: float = 0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1.0)
    m.use_nodes = True
    bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
        bsdf.inputs["Roughness"].default_value = float(roughness)
        bsdf.inputs["Metallic"].default_value = float(metallic)
        if emission is not None and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
            bsdf.inputs["Emission Strength"].default_value = float(emission_strength)
    return m


def _box(name: str, center, size, col, mat=None, rot_deg=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((*size, 1.0)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = False
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(center)
    obj.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")
    if mat:
        obj.data.materials.append(mat)
    _link(obj, col)
    return obj


def _light(name: str, kind: str, loc, energy: float, color, col, rot_deg=(0, 0, 0), size: float = 1.0):
    ld = bpy.data.lights.new(name, kind)
    ld.energy = float(energy)
    ld.color = tuple(color)
    if hasattr(ld, "size"):
        ld.size = float(size)
    lo = bpy.data.objects.new(name, ld)
    lo.location = Vector(loc)
    lo.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")
    _link(lo, col)
    return lo


def _set_bezier(obj):
    if not obj or not obj.animation_data or not obj.animation_data.action:
        return
    act = obj.animation_data.action
    fcurves = getattr(act, "fcurves", None)
    if fcurves is None and hasattr(act, "layers"):
        for layer in act.layers:
            for strip in layer.strips:
                for bag in getattr(strip, "channelbags", []):
                    for fc in bag.fcurves:
                        for kp in fc.keyframe_points:
                            kp.interpolation = "BEZIER"
        return
    if fcurves:
        for fc in fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"


# ---------------------------------------------------------------------------
# 00_GLOBAL: TRINITY_CameraRig
# ---------------------------------------------------------------------------

def build_camera_rig(global_col):
    rig_col = _col("CameraRig", global_col)
    root = bpy.data.objects.new("CameraRoot", None)
    body = bpy.data.objects.new("BodyMotion", None)
    head = bpy.data.objects.new("HeadRotation", None)
    target = bpy.data.objects.new("CameraTarget", None)
    focus = bpy.data.objects.new("FocusTarget", None)
    for o in (root, body, head, target, focus):
        o.empty_display_size = 0.25
        _link(o, rig_col)

    body.parent = root
    head.parent = body

    cam_data = bpy.data.cameras.new("CAM_Trinity_Main")
    cam_data.sensor_width = 36.0
    cam_data.lens = 28.0
    cam_data.clip_start = 0.05
    cam_data.clip_end = 150.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_object = focus
    cam_data.dof.aperture_fstop = 4.5

    cam = bpy.data.objects.new("CAM_Trinity_Main", cam_data)
    _link(cam, rig_col)
    cam.parent = head

    trk = cam.constraints.new("TRACK_TO")
    trk.target = target
    trk.track_axis = "TRACK_NEGATIVE_Z"
    trk.up_axis = "UP_Y"

    bpy.context.scene.camera = cam
    return {
        "root": root, "body": body, "head": head,
        "cam": cam, "cam_data": cam_data,
        "target": target, "focus": focus,
    }


# ---------------------------------------------------------------------------
# 01_ARCADE (0:00 - 0:21 -> Frames 1..504)
# ---------------------------------------------------------------------------

def build_arcade(master_col):
    sc_col = _col("01_ARCADE", master_col)
    env_col = _col("01_Arcade_Environment", sc_col)
    prop_col = _col("01_Arcade_Props", sc_col)
    chr_col = _col("01_Arcade_Characters", sc_col)
    lgt_col = _col("01_Arcade_Lighting", sc_col)

    m_floor = _mat("ENV_Arcade_Floor", (0.11, 0.12, 0.16), roughness=0.45)
    m_wall = _mat("ENV_Arcade_Wall", (0.16, 0.17, 0.22), roughness=0.82)
    m_cnt = _mat("PROP_Arcade_Counter", (0.24, 0.20, 0.18), roughness=0.68)

    _box("ENV_Arcade_Floor", (0, 0, -0.10), (16.0, 12.0, 0.20), env_col, m_floor)
    _box("ENV_Arcade_Ceiling", (0, 0, 3.80), (16.0, 12.0, 0.20), env_col, m_wall)
    _box("ENV_Arcade_WallBack", (0, 5.8, 1.9), (16.0, 0.25, 3.8), env_col, m_wall)
    _box("ENV_Arcade_WallLeft", (-7.8, 0, 1.9), (0.25, 12.0, 3.8), env_col, m_wall)
    _box("ENV_Arcade_WallRight", (7.8, 0, 1.9), (0.25, 12.0, 3.8), env_col, m_wall)
    _box("ENV_Arcade_Counter", (-4.8, 3.2, 0.55), (3.2, 1.0, 1.10), prop_col, m_cnt)

    # 1980s upright arcade cabinets from reference-grounded props_library
    for idx, (cx, cy, rz, prim, scr) in enumerate([
        (-1.45, -2.0, 180, (0.12, 0.18, 0.34), (0.20, 0.68, 1.0)),
        (-2.35, -2.0, 180, (0.38, 0.10, 0.14), (1.0, 0.55, 0.15)),
        (1.95, -2.0, 180, (0.14, 0.26, 0.20), (0.25, 0.95, 0.55)),
        (-2.4, 4.4, 0, (0.36, 0.12, 0.16), (0.20, 0.68, 1.0)),
        (-1.2, 4.4, 0, (0.12, 0.18, 0.34), (1.0, 0.55, 0.15)),
        (0.0, 4.4, 0, (0.38, 0.10, 0.14), (0.25, 0.95, 0.55)),
        (1.2, 4.4, 0, (0.14, 0.26, 0.20), (1.0, 0.55, 0.15)),
    ]):
        pl.spawn_prop("arcade_cabinet", f"PROP_Arcade_Cab_{idx}", prop_col, loc=(cx, cy, 0.0), rot_deg=(0, 0, rz), primary_rgb=prim, screen_rgb=scr)

    # Background visitors standing grounded on floor + Idle_Stand
    bg1 = wl.spawn_normalized_character(
        "CHR_Arcade_Visitor1", chr_col, archetype="adult_male",
        outfit={"top": "hoodie", "bottom": "jeans", "shoes": "sneakers", "top_rgb": (0.18, 0.52, 0.72), "bottom_rgb": (0.16, 0.18, 0.24)},
        hair={"style": "curly", "color": "brown"},
        facial_hair={"style": "stubble", "color": "brown"},
        eyebrows={"style": "normal", "color": "brown"},
        age_appearance="young", face_preset="round",
    )
    bg1.location = Vector((-2.4, 3.3, 0.0))
    bg1.rotation_euler = Euler((0, 0, math.radians(180)), "XYZ")
    ml.apply_motion_clip(bg1, "Idle_Stand", 1, 504)

    bg2 = wl.spawn_normalized_character(
        "CHR_Arcade_Visitor2", chr_col, archetype="adult_female",
        outfit={"top": "tshirt", "bottom": "jeans", "shoes": "sneakers", "top_rgb": (0.76, 0.26, 0.42), "bottom_rgb": (0.14, 0.16, 0.22)},
        hair={"style": "ponytail", "color": "auburn", "tip_color": "blond", "ombre": 0.65},
        eyebrows={"style": "thin", "color": "auburn"},
        age_appearance="young", face_preset="fine",
    )
    bg2.location = Vector((1.2, 3.3, 0.0))
    bg2.rotation_euler = Euler((0, 0, math.radians(180)), "XYZ")
    ml.apply_motion_clip(bg2, "Idle_Stand", 1, 504)

    # Arthur in the Arcade: Idle -> Grounded Walk_Cycle (frames 240..360) -> Talk_Gesture (361..504)
    arthur = wl.spawn_normalized_character(
        "CHR_Arthur_Arcade", chr_col, archetype="adult_male",
        outfit={"top": "button_shirt", "bottom": "trousers", "shoes": "dress_shoes", "top_rgb": (0.52, 0.54, 0.50), "bottom_rgb": (0.12, 0.13, 0.15), "shoe_rgb": (0.10, 0.10, 0.12)},
        hair={"style": "swept", "color": "dark_brown"},
        facial_hair={"style": "short_sideburns", "color": "dark_brown"},
        eyebrows={"style": "bushy", "color": "dark_brown"},
        age_appearance="adult", face_preset="rugged",
    )
    ml.apply_motion_clip(arthur, "Idle_Stand", 1, 240, floor_z=0.0)
    ml.apply_motion_clip(
        arthur, "Walk_Cycle", 240, 360,
        path_points=[(2.5, 2.2), (1.4, 0.2), (0.55, -1.35)],
        floor_z=0.0,
    )
    ml.apply_motion_clip(arthur, "Talk_Gesture", 360, 504, floor_z=0.0)

    _light("LGT_Arcade_Overhead1", "AREA", (0.0, 0.0, 3.45), 420.0, (0.78, 0.88, 1.0), lgt_col, size=4.5)
    _light("LGT_Arcade_Overhead2", "AREA", (-3.5, 2.0, 3.45), 260.0, (0.78, 0.88, 1.0), lgt_col, size=3.5)
    _light("LGT_Arcade_ScreenGlow", "POINT", (-1.45, -1.4, 1.35), 95.0, (0.35, 0.72, 1.0), lgt_col)
    _light("LGT_Arcade_SubjectKey", "POINT", (-0.5, -2.5, 2.4), 190.0, (1.0, 0.90, 0.78), lgt_col)
    return sc_col


# ---------------------------------------------------------------------------
# 02_LOCKED_ROOM (0:21 - 0:27 -> Frames 505..648)
# ---------------------------------------------------------------------------

def build_locked_room(master_col):
    sc_col = _col("02_LOCKED_ROOM", master_col)
    env_col = _col("02_Room_Environment", sc_col)
    prop_col = _col("02_Room_Props", sc_col)
    chr_col = _col("02_Room_Characters", sc_col)
    lgt_col = _col("02_Room_Lighting", sc_col)

    m_wall = _mat("ENV_Room_Wall", (0.24, 0.25, 0.27), roughness=0.88)
    m_floor = _mat("ENV_Room_Floor", (0.18, 0.16, 0.14), roughness=0.82)
    m_pajama = _mat("PROP_Room_Pajamas", (0.45, 0.64, 0.78), roughness=0.85)

    rx, ry = 20.0, 0.0
    _box("ENV_Room_Floor", (rx, ry, -0.10), (5.2, 4.6, 0.20), env_col, m_floor)
    _box("ENV_Room_Ceiling", (rx, ry, 2.85), (5.2, 4.6, 0.20), env_col, m_wall)
    _box("ENV_Room_WallNorth", (rx, ry + 2.2, 1.4), (5.2, 0.20, 2.8), env_col, m_wall)
    _box("ENV_Room_WallSouth", (rx, ry - 2.2, 1.4), (5.2, 0.20, 2.8), env_col, m_wall)
    _box("ENV_Room_WallWest", (rx - 2.5, ry, 1.4), (0.20, 4.6, 2.8), env_col, m_wall)
    _box("ENV_Room_WallEast", (rx + 2.5, ry, 1.4), (0.20, 4.6, 2.8), env_col, m_wall)

    door = pl.spawn_prop("interior_door", "PROP_Room_Door", prop_col, loc=(rx + 0.6, ry + 2.08, 0.0))
    handle = bpy.data.objects.get("PROP_Room_Door_Handle")
    if handle:
        handle.keyframe_insert(data_path="rotation_euler", frame=570)
        handle.rotation_euler = Euler((0.0, math.radians(-22.0), 0.0), "XYZ")
        handle.keyframe_insert(data_path="rotation_euler", frame=585)
        handle.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        handle.keyframe_insert(data_path="rotation_euler", frame=600)

    pl.spawn_prop("dining_table", "PROP_Room_Table", prop_col, loc=(rx - 1.55, ry + 1.25, 0.0), w=0.85, d=0.65, h=0.72)
    _box("PROP_Room_PajamaFold1", (rx - 1.55, ry + 1.25, 0.75), (0.42, 0.34, 0.06), prop_col, m_pajama, rot_deg=(0, 0, 12))
    _box("PROP_Room_PajamaFold2", (rx - 1.55, ry + 1.22, 0.80), (0.36, 0.28, 0.04), prop_col, m_pajama, rot_deg=(0, 0, -6))

    # Scott's POV reach at door
    scott = wl.spawn_normalized_character(
        "CHR_Scott_POV", chr_col, archetype="child",
        outfit={"top": "pajama_top", "bottom": "pajama_pants", "shoes": "barefoot", "top_rgb": (0.45, 0.64, 0.78), "bottom_rgb": (0.45, 0.64, 0.78)},
        hair={"style": "crop", "color": "brown"},
        eyebrows={"style": "normal", "color": "brown"},
        age_appearance="child",
    )
    scott.location = Vector((rx + 0.10, ry + 1.20, 0.0))
    scott.rotation_euler = Euler((0, 0, math.radians(180)), "XYZ")
    for o in chr_col.objects:
        if o.name.startswith("CHR_Scott_POV") and o.type == "MESH":
            o.hide_render = True
            o.keyframe_insert(data_path="hide_render", frame=1)
            o.hide_render = False
            o.keyframe_insert(data_path="hide_render", frame=565)
            o.hide_render = True
            o.keyframe_insert(data_path="hide_render", frame=605)
    ml.apply_motion_clip(scott, "Reach_Grab", 568, 598, floor_z=0.0)

    _light("LGT_Room_Overhead", "POINT", (rx, ry, 2.52), 120.0, (0.86, 0.92, 1.0), lgt_col)
    _light("LGT_Room_SoftFill", "AREA", (rx, ry - 1.2, 1.8), 35.0, (0.75, 0.82, 0.94), lgt_col, size=2.0)
    return sc_col


# ---------------------------------------------------------------------------
# 03_TOY_TRAIN (0:27 - 0:38 -> Frames 649..912)
# ---------------------------------------------------------------------------

def build_toy_train(master_col):
    sc_col = _col("03_TOY_TRAIN", master_col)
    env_col = _col("03_Train_Environment", sc_col)
    trn_col = _col("03_Train_Locomotive", sc_col)
    chr_col = _col("03_Train_Characters", sc_col)
    lgt_col = _col("03_Train_Lighting", sc_col)

    m_room = _mat("ENV_Train_Room", (0.16, 0.17, 0.20), roughness=0.88)
    m_wood = _mat("PROP_Train_TieWood", (0.28, 0.18, 0.12), roughness=0.62)

    tx, ty = 40.0, 0.0
    _box("ENV_Train_Floor", (tx, ty, -0.10), (7.5, 6.5, 0.20), env_col, m_room)
    _box("ENV_Train_WallBack", (tx, ty + 3.0, 1.5), (7.5, 0.20, 3.2), env_col, m_room)
    pl.spawn_prop("dining_table", "PROP_Train_Table", env_col, loc=(tx, ty, 0.0), w=2.4, d=1.6, h=0.76)
    pl.spawn_prop("dining_chair", "PROP_Train_Chair", env_col, loc=(tx, ty + 1.15, 0.0), rot_deg=(0, 0, 0))

    curve_data = bpy.data.curves.new("TrainTrackCurve", type="CURVE")
    curve_data.dimensions = "3D"
    spline = curve_data.splines.new("NURBS")
    n_pts = 24
    spline.points.add(n_pts - 1)
    rx_t, ry_t = 0.85, 0.52
    for i in range(n_pts):
        ang = (i / n_pts) * math.pi * 2.0
        px = tx + math.cos(ang) * rx_t
        py = ty + math.sin(ang) * ry_t
        spline.points[i].co = (px, py, 0.77, 1.0)
        _box(f"PROP_Train_Tie_{i}", (px, py, 0.768), (0.04, 0.12, 0.014), trn_col, m_wood, rot_deg=(0, 0, math.degrees(ang) + 90))
    spline.use_cyclic_u = True
    track_obj = bpy.data.objects.new("PROP_Train_TrackPath", curve_data)
    _link(track_obj, trn_col)

    loco = pl.spawn_prop("toy_locomotive_440", "PROP_Train_Loco", trn_col)
    car1 = pl.spawn_prop("toy_train_car", "PROP_Train_Car_01", trn_col)
    car2 = pl.spawn_prop("toy_train_car", "PROP_Train_Car_02", trn_col)
    for unit, phase in [(loco, 0.0), (car1, 0.075), (car2, 0.140)]:
        con = unit.constraints.new("FOLLOW_PATH")
        con.target = track_obj
        con.use_curve_follow = True
        con.forward_axis = "FORWARD_X"
        con.up_axis = "UP_Z"
        con.use_fixed_location = True
        for fr in range(640, 920, 12):
            con.offset_factor = ((fr - 640) / 180.0 - phase) % 1.0
            con.keyframe_insert(data_path="offset_factor", frame=fr)

    # Arthur seated grounded in chair across the table
    arthur_tr = wl.spawn_normalized_character(
        "CHR_Arthur_Train", chr_col, archetype="adult_male",
        outfit={"top": "button_shirt", "bottom": "trousers", "shoes": "dress_shoes", "top_rgb": (0.52, 0.54, 0.50), "bottom_rgb": (0.12, 0.13, 0.15)},
        hair={"style": "swept", "color": "dark_brown"},
        facial_hair={"style": "short_sideburns", "color": "dark_brown"},
        eyebrows={"style": "bushy", "color": "dark_brown"},
        age_appearance="adult", face_preset="rugged",
    )
    arthur_tr.location = Vector((tx, ty + 1.15, 0.0))
    ml.apply_motion_clip(arthur_tr, "Sit_Chair", 649, 912, floor_z=0.0, seat_z=0.45)

    _light("LGT_Train_WarmLamp", "SPOT", (tx, ty - 0.2, 2.25), 170.0, (1.0, 0.78, 0.52), lgt_col, rot_deg=(8, 0, 0))
    _light("LGT_Train_CoolRim", "AREA", (tx + 1.8, ty + 2.2, 1.9), 50.0, (0.55, 0.70, 0.95), lgt_col, size=1.5)
    return sc_col


# ---------------------------------------------------------------------------
# 04_REENACTMENT (0:38 - 0:45 & 0:51 - 1:00 -> Frames 913..1080 & 1225..1440)
# ---------------------------------------------------------------------------

def build_reenactment(master_col):
    sc_col = _col("04_REENACTMENT", master_col)
    env_col = _col("04_Reenact_Environment", sc_col)
    chr_col = _col("04_Reenact_Characters", sc_col)
    lgt_col = _col("04_Reenact_Lighting", sc_col)

    m_wall = _mat("ENV_Reenact_Wall", (0.48, 0.44, 0.38), roughness=0.88)
    m_floor = _mat("ENV_Reenact_Floor", (0.30, 0.22, 0.16), roughness=0.72)

    cx, cy = 60.0, 0.0
    _box("ENV_Reenact_Floor", (cx, cy, -0.10), (7.5, 6.5, 0.20), env_col, m_floor)
    _box("ENV_Reenact_WallBack", (cx, cy + 2.8, 1.5), (7.5, 0.20, 3.2), env_col, m_wall)
    pl.spawn_prop("dining_table", "PROP_Reenact_Table", env_col, loc=(cx, cy + 0.6, 0.0), w=1.8, d=0.95, h=0.76)

    woman = wl.spawn_normalized_character(
        "CHR_Reenact_Woman", chr_col, archetype="adult_female",
        outfit={"top": "long_sleeve", "bottom": "trousers", "shoes": "dress_shoes", "top_rgb": (0.68, 0.46, 0.44), "bottom_rgb": (0.24, 0.24, 0.28)},
        hair={"style": "bun", "color": "auburn"},
        eyebrows={"style": "thin", "color": "auburn"},
        age_appearance="young", face_preset="fine",
    )
    woman.location = Vector((cx - 0.95, cy + 1.45, 0.0))
    woman.rotation_euler = Euler((0, 0, math.radians(8)), "XYZ")
    ml.apply_motion_clip(woman, "Idle_Stand", 913, 1440, floor_z=0.0)

    mother = wl.spawn_normalized_character(
        "CHR_Reenact_Mother", chr_col, archetype="adult_female",
        outfit={"top": "button_shirt", "bottom": "trousers", "shoes": "dress_shoes", "top_rgb": (0.46, 0.56, 0.50), "bottom_rgb": (0.20, 0.22, 0.24)},
        hair={"style": "long", "color": "ash"},
        eyebrows={"style": "normal", "color": "ash"},
        age_appearance="adult", face_preset="soft",
    )
    mother.location = Vector((cx, cy + 1.55, 0.0))
    ml.apply_motion_clip(mother, "Idle_Stand", 913, 1440, floor_z=0.0)

    father = wl.spawn_normalized_character(
        "CHR_Reenact_Father", chr_col, archetype="adult_male",
        outfit={"top": "jacket", "bottom": "trousers", "shoes": "dress_shoes", "top_rgb": (0.36, 0.38, 0.42), "bottom_rgb": (0.18, 0.18, 0.20)},
        hair={"style": "side_part", "color": "grey"},
        facial_hair={"style": "mustache", "color": "grey"},
        eyebrows={"style": "bushy", "color": "grey"},
        age_appearance="elder", face_preset="severe",
    )
    father.location = Vector((cx + 1.0, cy + 1.45, 0.0))
    father.rotation_euler = Euler((0, 0, math.radians(-8)), "XYZ")
    ml.apply_motion_clip(father, "Idle_Stand", 913, 1440, floor_z=0.0)

    _light("LGT_Reenact_WarmKey", "AREA", (cx - 1.2, cy - 1.2, 2.5), 180.0, (1.0, 0.88, 0.72), lgt_col, size=2.4)
    _light("LGT_Reenact_SoftFill", "AREA", (cx + 1.8, cy - 0.8, 2.2), 70.0, (0.95, 0.90, 0.84), lgt_col, size=2.2)
    return sc_col


# ---------------------------------------------------------------------------
# 05_FOUNDATION (0:45 - 0:51 & 1:00 - 1:04 -> Frames 1081..1224 & 1441..1539)
# ---------------------------------------------------------------------------

def build_foundation(master_col):
    sc_col = _col("05_FOUNDATION", master_col)
    env_col = _col("05_Foundation_Environment", sc_col)
    lgt_col = _col("05_Foundation_Lighting", sc_col)

    m_conc = _mat("ENV_Found_Concrete", (0.32, 0.34, 0.36), roughness=0.92)
    m_soil = _mat("ENV_Found_Soil", (0.20, 0.16, 0.13), roughness=0.96)

    fx, fy = 80.0, 0.0
    _box("ENV_Found_PitFloor", (fx, fy, -0.15), (6.0, 5.0, 0.30), env_col, m_conc)
    _box("ENV_Found_SoilMound1", (fx - 1.6, fy + 1.1, 0.25), (2.2, 1.5, 0.55), env_col, m_soil, rot_deg=(4, -6, 12))
    pl.spawn_prop("foundation_formwork", "PROP_Found_North", env_col, loc=(fx, fy + 2.1, 0.0), length=5.8)
    pl.spawn_prop("foundation_formwork", "PROP_Found_West", env_col, loc=(fx - 2.75, fy, 0.0), rot_deg=(0, 0, 90), length=4.6)
    pl.spawn_prop("foundation_formwork", "PROP_Found_East", env_col, loc=(fx + 2.75, fy, 0.0), rot_deg=(0, 0, 90), length=4.6)

    _light("LGT_Found_CoolKey", "SPOT", (fx + 2.2, fy - 2.8, 4.2), 280.0, (0.68, 0.80, 1.0), lgt_col, rot_deg=(46, 0, 24))
    _light("LGT_Found_Fill", "AREA", (fx - 2.0, fy - 1.5, 2.8), 65.0, (0.58, 0.68, 0.85), lgt_col, size=2.5)
    return sc_col


# ---------------------------------------------------------------------------
# 18-Shot First-Person Camera Choreography Synced to 64.11s VO (1539 frames)
# ---------------------------------------------------------------------------

def animate_18_shots(rig: dict):
    root, body, head, cam_data, target, focus = (
        rig["root"], rig["body"], rig["head"], rig["cam_data"], rig["target"], rig["focus"]
    )

    def kf(fr: int, rpos, tpos, fpos, lens: float, head_deg=(0, 0, 0)):
        root.location = Vector(rpos)
        root.keyframe_insert(data_path="location", frame=fr)
        head.rotation_euler = Euler(tuple(math.radians(a) for a in head_deg), "XYZ")
        head.keyframe_insert(data_path="rotation_euler", frame=fr)
        target.location = Vector(tpos)
        target.keyframe_insert(data_path="location", frame=fr)
        focus.location = Vector(fpos)
        focus.keyframe_insert(data_path="location", frame=fr)
        cam_data.lens = float(lens)
        cam_data.keyframe_insert(data_path="lens", frame=fr)

    # 0:00-0:10 (1..240): Establishing Arcade -> Cabinet
    kf(1, (0.0, -3.5, 1.48), (-1.45, -2.0, 1.25), (-1.45, -2.0, 1.25), 28.0)
    kf(120, (-0.3, -3.3, 1.48), (-1.45, -2.0, 1.25), (-1.45, -2.0, 1.25), 35.0)
    kf(240, (-0.6, -3.1, 1.45), (-1.45, -2.0, 1.22), (-1.45, -2.0, 1.22), 35.0)
    # 0:10-0:21 (241..504): Arthur approaches & speaks ("police officer... go with him")
    kf(241, (0.0, -3.0, 1.46), (1.4, 0.2, 1.48), (1.4, 0.2, 1.48), 50.0)
    kf(360, (0.0, -3.0, 1.46), (0.55, -1.35, 1.52), (0.55, -1.35, 1.52), 50.0)
    kf(470, (0.0, -3.0, 1.44), (0.55, -1.35, 1.50), (0.55, -1.35, 1.50), 50.0)
    kf(504, (0.0, -3.0, 1.22), (0.62, -1.35, 1.05), (0.55, -1.35, 1.50), 45.0, head_deg=(-16, 10, -4))

    # 0:21-0:27 (505..648): Locked room wake -> door handle -> pajamas
    kf(505, (20.0, -1.0, 0.45), (20.0, 1.5, 0.55), (20.0, 1.5, 0.55), 35.0)
    kf(560, (20.0, -0.6, 1.22), (20.26, 2.0, 1.02), (20.26, 2.0, 1.02), 35.0)
    kf(605, (20.25, 0.70, 1.22), (20.26, 2.02, 0.98), (20.26, 2.02, 0.98), 42.0)
    kf(648, (19.3, 0.95, 1.18), (18.45, 1.25, 0.78), (18.45, 1.25, 0.78), 50.0)

    # 0:27-0:38 (649..912): Toy train -> Arthur seated across
    kf(649, (40.0, -1.65, 1.20), (40.0, 0.0, 0.82), (40.0, 0.0, 0.82), 35.0)
    kf(740, (40.4, -1.25, 0.96), (39.8, -0.35, 0.82), (39.8, -0.35, 0.82), 65.0)
    kf(800, (40.0, -1.35, 1.12), (40.0, 1.15, 1.10), (40.0, 1.15, 1.10), 50.0)
    kf(912, (40.0, -1.25, 1.12), (40.0, 1.15, 1.12), (40.0, 1.15, 1.12), 50.0)

    # 0:38-0:45 (913..1080): Playing house arrangement
    kf(913, (60.0, -1.85, 1.32), (60.0, 1.45, 1.28), (60.0, 1.45, 1.28), 35.0)
    kf(1080, (60.0, -1.55, 1.32), (60.0, 1.45, 1.28), (60.0, 1.45, 1.28), 35.0)

    # 0:45-0:51 (1081..1224): Bury you beneath the foundation
    kf(1081, (80.0, -2.9, 1.35), (80.0, 1.4, 0.45), (80.0, 1.4, 0.45), 28.0)
    kf(1224, (80.0, -2.2, 1.10), (80.0, 1.6, 0.35), (80.0, 1.6, 0.35), 32.0)

    # 0:51-1:00 (1225..1440): The woman, the mother, the father
    kf(1225, (59.35, -0.75, 1.38), (59.05, 1.45, 1.40), (59.05, 1.45, 1.40), 50.0)
    kf(1295, (59.30, -0.65, 1.38), (59.05, 1.45, 1.40), (59.05, 1.45, 1.40), 50.0)
    kf(1296, (60.0, -0.70, 1.38), (60.0, 1.55, 1.40), (60.0, 1.55, 1.40), 50.0)
    kf(1365, (60.0, -0.60, 1.38), (60.0, 1.55, 1.40), (60.0, 1.55, 1.40), 50.0)
    kf(1366, (60.75, -0.75, 1.42), (61.0, 1.45, 1.48), (61.0, 1.45, 1.48), 50.0)
    kf(1440, (60.80, -0.65, 1.42), (61.0, 1.45, 1.48), (61.0, 1.45, 1.48), 50.0)

    # 1:00-1:04 (1441..1539): Final Foundation hold ("and you are his plaything")
    kf(1441, (80.0, -2.4, 1.05), (80.0, 1.8, 0.35), (80.0, 1.8, 0.35), 42.0)
    kf(1539, (80.0, -2.4, 1.05), (80.0, 1.8, 0.35), (80.0, 1.8, 0.35), 42.0)

    for obj in (root, body, head, target, focus):
        _set_bezier(obj)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)

    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = TOTAL_FRAMES
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"

    world = scene.world or bpy.data.worlds.new("TrinityWorld")
    scene.world = world
    world.use_nodes = True
    bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
    if bg:
        bg.inputs["Color"].default_value = (0.04, 0.05, 0.07, 1.0)
        bg.inputs["Strength"].default_value = 0.45

    master_col = _col("TRINITY_MASTER")
    global_col = _col("00_GLOBAL", master_col)
    rig = build_camera_rig(global_col)

    build_arcade(master_col)
    build_locked_room(master_col)
    build_toy_train(master_col)
    build_reenactment(master_col)
    build_foundation(master_col)
    animate_18_shots(rig)

    if VO_PATH.exists():
        if not scene.sequence_editor:
            scene.sequence_editor_create()
        strips = getattr(scene.sequence_editor, "strips", None) or getattr(scene.sequence_editor, "sequences", None)
        if strips is not None:
            strips.new_sound(name="TrinityVO", filepath=str(VO_PATH.resolve()), channel=1, frame_start=1)

    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    for a in arms:
        assert len(a.data.bones) == 19, f"{a.name} has {len(a.data.bones)} bones"

    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH.resolve()))
    print(f"SAVED_TRINITY_MASTER_V2: {BLEND_PATH} (characters={len(arms)}, frames={TOTAL_FRAMES})")


if __name__ == "__main__":
    main()
