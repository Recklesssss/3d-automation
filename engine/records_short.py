"""Full 3D Animated Short Builder: 'The Records That Didn't Exist' (Blender 5.1).

Vertical 9:16 (1080x1920), 30 FPS, 1020 frames (34.0 seconds).
Constructs:
- Balthazar (8yo blind runner, stylized child anatomy, curly hair, blue shirt,
  denim shorts, red/white trainers, full skeletal armature + facial bones).
- Guide Runner (adult male, athletic build, swept hair, orange singlet, maroon
  shorts, red/white shoes, sport cuff, full skeletal armature).
- Dynamic yellow/orange Tether curve hooked to both runners' hands.
- 6 simplified stylized Family/Spectator characters cheering & clapping.
- Outdoor athletics track (lanes, start/finish lines, finish banner, infield,
  low barrier, bleachers, warm daylight sky).
- Full 5-scene skeletal animation + 10 camera cuts synced to the exact 34s VO.
"""

from __future__ import annotations

import math
from pathlib import Path
import random

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _col(name: str, parent=None):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    c = bpy.data.collections.new(name)
    target = parent if parent is not None else bpy.context.scene.collection
    target.children.link(c)
    return c


def _link(obj, col):
    if obj.name not in col.objects:
        col.objects.link(obj)


def _smooth(mesh):
    for p in mesh.polygons:
        p.use_smooth = True


def _mat(name: str, rgb, roughness: float = 0.6, metallic: float = 0.0, emission=None, emission_strength: float = 0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    rgba = (float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0)
    m.diffuse_color = rgba
    bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        bsdf = m.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = float(roughness)
    bsdf.inputs["Metallic"].default_value = float(metallic)
    if emission is not None and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = float(emission_strength)
    return m


def _mesh_obj(name: str, bm: bmesh.types.BMesh, col, mat=None, smooth: bool = True, engine_id: str | None = None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        _smooth(mesh)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    if engine_id:
        obj["engine_id"] = engine_id
    if mat:
        obj.data.materials.append(mat)
    _link(obj, col)
    return obj


def _skinned_part(name: str, arm_obj, bone_name: str, bm: bmesh.types.BMesh, col, mat, smooth: bool = True, engine_id: str | None = None):
    obj = _mesh_obj(name, bm, col, mat, smooth=smooth, engine_id=engine_id)
    obj.parent = arm_obj
    obj.matrix_parent_inverse = Matrix.Identity(4)
    vg = obj.vertex_groups.new(name=bone_name)
    if len(obj.data.vertices) > 0:
        vg.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj
    return obj


def _bm_box(center, size, bevel: float = 0.0) -> bmesh.types.BMesh:
    bm = bmesh.new()
    sx, sy, sz = size
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((sx, sy, sz, 1.0)))
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector(center))
    return bm


def _bm_sphere(center, scale, segs: int = 16, rings: int = 12) -> bmesh.types.BMesh:
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
    bmesh.ops.scale(bm, vec=Vector(scale), verts=bm.verts)
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector(center))
    return bm


def _bm_capsule_limb(p0, p1, r0: float, r1: float, segs: int = 14) -> bmesh.types.BMesh:
    bm = bmesh.new()
    v0 = Vector(p0)
    v1 = Vector(p1)
    axis = v1 - v0
    length = max(1e-4, axis.length)
    mid = (v0 + v1) * 0.5
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=length
    )
    rot_q = Vector((0.0, 0.0, 1.0)).rotation_difference(axis.normalized())
    bmesh.ops.rotate(bm, verts=bm.verts, cent=Vector((0, 0, 0)), matrix=rot_q.to_matrix())
    bmesh.ops.translate(bm, verts=bm.verts, vec=mid)
    return bm


def _look_euler(cam_pos: Vector, target_pos: Vector) -> Euler:
    direction = (target_pos - cam_pos).normalized()
    return direction.to_track_quat("-Z", "Y").to_euler("XYZ")


# ---------------------------------------------------------------------------
# Environment: Outdoor Athletics Running Track
# ---------------------------------------------------------------------------

def _build_track_environment(root_col):
    env_col = _col("Environment", root_col)
    m_track = _mat("TrackRed", (0.64, 0.21, 0.16), roughness=0.82)
    m_line = _mat("TrackLineWhite", (0.94, 0.94, 0.92), roughness=0.65)
    m_grass = _mat("InfieldGrass", (0.18, 0.42, 0.16), roughness=0.92)
    m_conc = _mat("ConcreteGrey", (0.58, 0.59, 0.60), roughness=0.85)
    m_metal = _mat("BarrierMetal", (0.76, 0.78, 0.80), roughness=0.35, metallic=0.7)
    m_blue_seat = _mat("BleacherBlue", (0.16, 0.36, 0.68), roughness=0.58)
    m_banner = _mat("FinishBanner", (0.10, 0.30, 0.65), roughness=0.45)

    # Track runs along +X from x = -8 to x = 36 (width Y from -3.6 to +3.6: 6 lanes of 1.2m)
    _mesh_obj("TrackSurface", _bm_box((14.0, 0.0, -0.05), (44.0, 7.6, 0.1)), env_col, m_track, smooth=False, engine_id="short_track_surface")

    # White lane lines (7 lines for 6 lanes)
    for li in range(7):
        y = -3.6 + li * 1.2
        _mesh_obj(f"LaneLine_{li}", _bm_box((14.0, y, 0.004), (44.0, 0.06, 0.008)), env_col, m_line, smooth=False)

    # Starting line at x = 0.0, Finish line at x = 24.0
    _mesh_obj("StartLine", _bm_box((0.0, 0.0, 0.005), (0.14, 7.2, 0.009)), env_col, m_line, smooth=False, engine_id="short_start_line")
    _mesh_obj("FinishLine", _bm_box((24.0, 0.0, 0.005), (0.18, 7.2, 0.009)), env_col, m_line, smooth=False, engine_id="short_finish_line")

    # Infield & surrounding grass
    _mesh_obj("GrassSouth", _bm_box((14.0, -14.0, -0.07), (56.0, 20.5, 0.12)), env_col, m_grass, smooth=False)
    _mesh_obj("GrassNorth", _bm_box((14.0, 14.0, -0.07), (56.0, 20.5, 0.12)), env_col, m_grass, smooth=False)

    # Concrete apron + perimeter railing on +Y (far side, behind runners)
    _mesh_obj("SpectatorApron", _bm_box((14.0, 6.2, -0.03), (44.0, 4.8, 0.06)), env_col, m_conc, smooth=False)
    _mesh_obj("BarrierTopRail", _bm_box((14.0, 3.95, 0.96), (40.0, 0.06, 0.06)), env_col, m_metal)
    for px in range(-4, 34, 4):
        _mesh_obj(f"BarrierPost_{px}", _bm_box((float(px), 3.95, 0.48), (0.06, 0.06, 0.96)), env_col, m_metal)

    # Simple 3-tier bleachers behind the railing
    for tier in range(3):
        by = 5.4 + tier * 0.95
        bz = 0.25 + tier * 0.45
        _mesh_obj(f"BleacherStep_{tier}", _bm_box((14.0, by, bz), (26.0, 0.92, 0.45)), env_col, m_conc, smooth=False)
        _mesh_obj(f"BleacherSeat_{tier}", _bm_box((14.0, by - 0.12, bz + 0.26), (25.6, 0.48, 0.08)), env_col, m_blue_seat, smooth=False)

    # Finish line gantry posts + subtle banner overhead (x = 24.0)
    for sy in (-3.85, 3.85):
        _mesh_obj(f"FinishPost_{'L' if sy > 0 else 'R'}", _bm_capsule_limb((24.0, sy, 0.0), (24.0, sy, 3.2), 0.08, 0.07, 12), env_col, m_metal)
    _mesh_obj("FinishOverhead", _bm_box((24.0, 0.0, 3.1), (0.18, 7.8, 0.42)), env_col, m_banner, smooth=False)

    # Finish tape across lane 3 & 4 (y = -0.6..+1.8, z = 0.86)
    tape_obj = _mesh_obj("FinishTape", _bm_box((24.0, 0.6, 0.86), (0.03, 2.5, 0.065)), env_col, m_line, smooth=False, engine_id="short_finish_tape")
    # Tape breaks gently on frame 752 as runners cross
    tape_obj.keyframe_insert(data_path="scale", frame=1)
    tape_obj.keyframe_insert(data_path="scale", frame=748)
    tape_obj.scale = Vector((1.0, 0.01, 0.01))
    tape_obj.keyframe_insert(data_path="scale", frame=756)

    # Simple stylized stadium trees far behind bleachers for depth
    m_trunk = _mat("TreeTrunk", (0.32, 0.22, 0.14), roughness=0.9)
    m_leaf = _mat("TreeLeaf", (0.16, 0.38, 0.16), roughness=0.85)
    for ti, tx in enumerate([-6.0, 4.0, 14.0, 26.0, 34.0]):
        ty = 11.5 + (ti % 2) * 1.4
        _mesh_obj(f"TreeTrunk_{ti}", _bm_capsule_limb((tx, ty, 0.0), (tx, ty, 2.4), 0.22, 0.15, 10), env_col, m_trunk)
        _mesh_obj(f"TreeCrown_{ti}", _bm_sphere((tx, ty, 3.6), (1.7, 1.5, 1.6), 12, 8), env_col, m_leaf)


# ---------------------------------------------------------------------------
# Characters: Balthazar (8yo), Guide Runner (adult), Spectators (6)
# ---------------------------------------------------------------------------

def _build_stylized_runner(
    name: str,
    engine_id: str,
    col,
    *,
    is_child: bool,
    shirt_rgb,
    shorts_rgb,
    shoe_rgb,
    skin_rgb,
    hair_rgb,
    has_curls: bool = False,
    has_watch: bool = False,
):
    # Forward axis = -Y, Up = +Z, Right = -X, Left = +X
    if is_child:
        h_scale = 1.28 / 1.75
        head_rx, head_ry, head_rz = 0.145, 0.152, 0.158
        hip_z, waist_z, chest_z, neck_z, head_base_z, head_top_z = 0.62, 0.72, 0.96, 1.02, 1.05, 1.32
        shoulder_w, hip_w = 0.155, 0.082
        elbow_z, wrist_z, hand_end_z = 0.80, 0.64, 0.55
        knee_z, ankle_z = 0.34, 0.075
        torso_w, torso_d = 0.24, 0.15
        arm_r, leg_r = 0.036, 0.056
        shoe_size = (0.095, 0.20, 0.078)
    else:
        h_scale = 1.0
        head_rx, head_ry, head_rz = 0.112, 0.122, 0.138
        hip_z, waist_z, chest_z, neck_z, head_base_z, head_top_z = 0.93, 1.06, 1.40, 1.48, 1.52, 1.78
        shoulder_w, hip_w = 0.215, 0.105
        elbow_z, wrist_z, hand_end_z = 1.15, 0.90, 0.78
        knee_z, ankle_z = 0.50, 0.09
        torso_w, torso_d = 0.33, 0.19
        arm_r, leg_r = 0.048, 0.076
        shoe_size = (0.105, 0.26, 0.092)

    m_shirt = _mat(f"{name}_Shirt", shirt_rgb, roughness=0.62)
    m_shorts = _mat(f"{name}_Shorts", shorts_rgb, roughness=0.72)
    m_shoe = _mat(f"{name}_Shoe", shoe_rgb, roughness=0.45)
    m_sole = _mat(f"{name}_Sole", (0.95, 0.95, 0.95), roughness=0.6)
    m_skin = _mat(f"{name}_Skin", skin_rgb, roughness=0.52)
    m_hair = _mat(f"{name}_Hair", hair_rgb, roughness=0.72)
    m_eye_w = _mat(f"{name}_EyeWhite", (0.96, 0.96, 0.96), roughness=0.18)
    m_iris = _mat(f"{name}_Iris", (0.28, 0.15, 0.07), roughness=0.12)
    m_mouth = _mat(f"{name}_Mouth", (0.62, 0.26, 0.24), roughness=0.5)
    m_watch = _mat(f"{name}_Watch", (0.08, 0.08, 0.09), roughness=0.35, metallic=0.3)

    arm_data = bpy.data.armatures.new(f"{name}_Rig")
    arm_obj = bpy.data.objects.new(name, arm_data)
    arm_obj["engine_id"] = engine_id
    arm_obj.rotation_mode = "XYZ"
    _link(arm_obj, col)

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    def add_bone(bname, head, tail, parent=None, connect=False):
        b = eb.new(bname)
        b.head = Vector(head)
        b.tail = Vector(tail)
        if parent:
            b.parent = eb[parent]
            b.use_connect = connect
        return b

    add_bone("root", (0, 0, 0), (0, -0.25, 0))
    add_bone("hips", (0, 0, hip_z), (0, 0, waist_z), "root")
    add_bone("spine", (0, 0, waist_z), (0, 0, chest_z), "hips", True)
    add_bone("neck", (0, 0, chest_z), (0, 0, head_base_z), "spine", True)
    add_bone("head", (0, 0, head_base_z), (0, 0, head_top_z), "neck", True)
    add_bone("jaw", (0, -0.02, head_base_z + 0.06 * h_scale), (0, -0.10, head_base_z + 0.04 * h_scale), "head")

    for side, sx in (("R", -1.0), ("L", 1.0)):
        add_bone(f"upper_arm_{side}", (sx * shoulder_w, 0, chest_z), (sx * (shoulder_w + 0.045 * h_scale), 0, elbow_z), "spine")
        add_bone(f"forearm_{side}", (sx * (shoulder_w + 0.045 * h_scale), 0, elbow_z), (sx * (shoulder_w + 0.055 * h_scale), -0.02, wrist_z), f"upper_arm_{side}", True)
        add_bone(f"hand_{side}", (sx * (shoulder_w + 0.055 * h_scale), -0.02, wrist_z), (sx * (shoulder_w + 0.055 * h_scale), -0.025, hand_end_z), f"forearm_{side}", True)
        add_bone(f"thigh_{side}", (sx * hip_w, 0, hip_z), (sx * hip_w, 0, knee_z), "hips")
        add_bone(f"shin_{side}", (sx * hip_w, 0, knee_z), (sx * hip_w, 0, ankle_z), f"thigh_{side}", True)
        add_bone(f"foot_{side}", (sx * hip_w, 0, ankle_z), (sx * hip_w, -0.16 * h_scale, 0.02), f"shin_{side}", True)

    bpy.ops.object.mode_set(mode="OBJECT")

    # Connected stylized body parts (overlap waist so zero gap ever appears)
    _skinned_part(f"{name}_Pelvis", arm_obj, "hips", _bm_box((0, 0, hip_z + 0.04 * h_scale), (torso_w * 0.98, torso_d * 0.98, 0.24 * h_scale), bevel=0.04 * h_scale), col, m_shorts)
    _skinned_part(f"{name}_Torso", arm_obj, "spine", _bm_box((0, 0, (hip_z + chest_z) * 0.51), (torso_w, torso_d, (chest_z - hip_z) * 0.98), bevel=0.042 * h_scale), col, m_shirt)
    _skinned_part(f"{name}_Neck", arm_obj, "neck", _bm_capsule_limb((0, 0, chest_z - 0.02), (0, 0, head_base_z + 0.04), 0.048 * h_scale, 0.044 * h_scale, 14), col, m_skin)

    # Head & expressive stylized face (-Y forward)
    hz = (head_base_z + head_top_z) * 0.5
    _skinned_part(f"{name}_Head", arm_obj, "head", _bm_sphere((0, 0, hz), (head_rx, head_ry, head_rz), 20, 14), col, m_skin)
    for sx, tag in ((-1.0, "R"), (1.0, "L")):
        ex = sx * (0.050 if is_child else 0.040)
        ey = -(head_ry - 0.024)
        ez = hz + (0.008 if is_child else 0.014)
        er = 0.030 if is_child else 0.021
        _skinned_part(f"{name}_Ear_{tag}", arm_obj, "head", _bm_sphere((sx * (head_rx - 0.006), 0.01, hz - 0.005), (0.022 * h_scale, 0.026 * h_scale, 0.038 * h_scale), 10, 8), col, m_skin)
        _skinned_part(f"{name}_EyeW_{tag}", arm_obj, "head", _bm_sphere((ex, ey, ez), (er, er * 0.55, er), 12, 10), col, m_eye_w)
        _skinned_part(f"{name}_Iris_{tag}", arm_obj, "head", _bm_sphere((ex, ey - er * 0.42, ez), (er * 0.58, er * 0.30, er * 0.58), 10, 8), col, m_iris)
        _skinned_part(f"{name}_Brow_{tag}", arm_obj, "head", _bm_box((ex, ey - 0.002, ez + er * 1.28), (er * 1.55, 0.014, 0.013 * h_scale), bevel=0.004), col, m_hair)

    _skinned_part(f"{name}_Nose", arm_obj, "head", _bm_sphere((0, -head_ry - 0.003, hz - 0.022 * h_scale), (0.021 * h_scale, 0.022 * h_scale, 0.019 * h_scale), 10, 8), col, m_skin)
    _skinned_part(f"{name}_Smile", arm_obj, "jaw", _bm_box((0, -head_ry + 0.014, hz - 0.068 * h_scale), (0.064 * h_scale, 0.016, 0.015 * h_scale), bevel=0.005), col, m_mouth)

    # Hair: Full curly cap + dense curls for Balthazar, swept quiff for Guide Runner
    if has_curls:
        bm_hair = bmesh.new()
        # Solid inner cap so zero bald gaps show
        bm_cap = bmesh.new()
        bmesh.ops.create_uvsphere(bm_cap, u_segments=14, v_segments=10, radius=1.0)
        bmesh.ops.scale(bm_cap, vec=Vector((head_rx * 1.04, head_ry * 1.05, head_rz * 0.80)), verts=bm_cap.verts)
        bmesh.ops.translate(bm_cap, verts=bm_cap.verts, vec=Vector((0.0, 0.025, hz + 0.055)))
        mtmp = bpy.data.meshes.new("_hcap")
        bm_cap.to_mesh(mtmp)
        bm_cap.free()
        bm_hair.from_mesh(mtmp)
        bpy.data.meshes.remove(mtmp)

        rng = random.Random(42)
        for _ in range(72):
            theta = rng.uniform(0.0, math.pi * 2.0)
            phi = rng.uniform(0.05, math.pi * 0.66)
            if math.sin(theta) < -0.45 and phi > 0.62:
                continue
            px = math.cos(theta) * math.sin(phi) * head_rx * 1.02
            py = math.sin(theta) * math.sin(phi) * head_ry * 1.02 + 0.022
            pz = math.cos(phi) * head_rz * 0.96 + hz + 0.036
            cr = rng.uniform(0.038, 0.055)
            bm_c = bmesh.new()
            bmesh.ops.create_uvsphere(bm_c, u_segments=8, v_segments=6, radius=cr)
            bmesh.ops.translate(bm_c, verts=bm_c.verts, vec=Vector((px, py, pz)))
            mesh_tmp = bpy.data.meshes.new("_curl")
            bm_c.to_mesh(mesh_tmp)
            bm_c.free()
            bm_hair.from_mesh(mesh_tmp)
            bpy.data.meshes.remove(mesh_tmp)
        _skinned_part(f"{name}_CurlyHair", arm_obj, "head", bm_hair, col, m_hair)
    else:
        _skinned_part(f"{name}_HairCap", arm_obj, "head", _bm_sphere((0, 0.015, hz + head_rz * 0.42), (head_rx * 1.03, head_ry * 1.03, head_rz * 0.72), 16, 10), col, m_hair)
        _skinned_part(f"{name}_HairQuiff", arm_obj, "head", _bm_box((0, -0.02, hz + head_rz * 0.98), (0.125, 0.14, 0.075), bevel=0.025), col, m_hair)

    # Limbs, hands, shorts, socks, and structured red/white trainers
    for side, sx in (("R", -1.0), ("L", 1.0)):
        sh = (sx * shoulder_w, 0, chest_z)
        el = (sx * (shoulder_w + 0.045 * h_scale), 0, elbow_z)
        wr = (sx * (shoulder_w + 0.055 * h_scale), -0.02, wrist_z)
        sl_end = (sx * (shoulder_w + 0.025 * h_scale), 0, chest_z - (0.10 if not is_child else 0.09))
        if is_child:
            _skinned_part(f"{name}_Sleeve_{side}", arm_obj, f"upper_arm_{side}", _bm_capsule_limb(sh, sl_end, arm_r * 1.38, arm_r * 1.25, 12), col, m_shirt)
        _skinned_part(f"{name}_UpperArm_{side}", arm_obj, f"upper_arm_{side}", _bm_capsule_limb(sh, el, arm_r * 1.08, arm_r * 0.92, 12), col, m_skin)
        _skinned_part(f"{name}_Forearm_{side}", arm_obj, f"forearm_{side}", _bm_capsule_limb(el, wr, arm_r * 0.92, arm_r * 0.76, 12), col, m_skin)
        _skinned_part(f"{name}_Hand_{side}", arm_obj, f"hand_{side}", _bm_box((sx * (shoulder_w + 0.055 * h_scale), -0.022, (wrist_z + hand_end_z) * 0.5), (0.045 * h_scale, 0.075 * h_scale, 0.105 * h_scale), bevel=0.015 * h_scale), col, m_skin)
        if has_watch and side == "R":
            _skinned_part(f"{name}_Watch", arm_obj, f"forearm_{side}", _bm_capsule_limb((wr[0], wr[1], wr[2] + 0.025), (wr[0], wr[1], wr[2] - 0.01), arm_r * 0.95, arm_r * 0.95, 12), col, m_watch)

        hip_pt = (sx * hip_w, 0, hip_z)
        knee_pt = (sx * hip_w, 0, knee_z)
        mid_thigh = (sx * hip_w, 0, (hip_z + knee_z) * 0.5 + 0.03 * h_scale)
        ank_pt = (sx * hip_w, 0, ankle_z)
        _skinned_part(f"{name}_Shorts_{side}", arm_obj, f"thigh_{side}", _bm_capsule_limb(hip_pt, mid_thigh, leg_r * 1.24, leg_r * 1.18, 12), col, m_shorts)
        _skinned_part(f"{name}_Thigh_{side}", arm_obj, f"thigh_{side}", _bm_capsule_limb(hip_pt, knee_pt, leg_r * 1.05, leg_r * 0.84, 12), col, m_skin)
        _skinned_part(f"{name}_Shin_{side}", arm_obj, f"shin_{side}", _bm_capsule_limb(knee_pt, ank_pt, leg_r * 0.84, leg_r * 0.64, 12), col, m_skin)
        _skinned_part(f"{name}_Sock_{side}", arm_obj, f"shin_{side}", _bm_capsule_limb((sx * hip_w, 0, ankle_z + 0.08 * h_scale), ank_pt, leg_r * 0.72, leg_r * 0.68, 12), col, m_sole)
        # Sneaker upper + crisp white sole sitting on Z = 0.0
        _skinned_part(f"{name}_Shoe_{side}", arm_obj, f"foot_{side}", _bm_box((sx * hip_w, -0.055 * h_scale, shoe_size[2] * 0.62), (shoe_size[0], shoe_size[1], shoe_size[2] * 0.72), bevel=0.016 * h_scale), col, m_shoe)
        _skinned_part(f"{name}_Sole_{side}", arm_obj, f"foot_{side}", _bm_box((sx * hip_w, -0.055 * h_scale, shoe_size[2] * 0.17), (shoe_size[0] * 1.05, shoe_size[1] * 1.03, shoe_size[2] * 0.34), bevel=0.006 * h_scale), col, m_sole)

    return arm_obj


def _build_spectators(root_col):
    spec_col = _col("Spectators", root_col)
    specs = [
        (4.2, 5.25, 0.48, (0.92, 0.42, 0.32), (0.18, 0.25, 0.42), (0.58, 0.38, 0.26)),
        (7.5, 5.25, 0.48, (0.95, 0.78, 0.24), (0.20, 0.22, 0.25), (0.86, 0.66, 0.50)),
        (12.2, 5.25, 0.48, (0.30, 0.68, 0.55), (0.18, 0.28, 0.48), (0.84, 0.63, 0.48)),
        (18.5, 5.25, 0.48, (0.45, 0.32, 0.75), (0.16, 0.16, 0.20), (0.48, 0.31, 0.21)),
        (22.2, 5.25, 0.48, (0.88, 0.36, 0.45), (0.22, 0.22, 0.24), (0.88, 0.68, 0.54)),
        (25.4, 5.25, 0.48, (0.22, 0.52, 0.85), (0.18, 0.24, 0.34), (0.80, 0.60, 0.46)),
    ]
    for i, (x, y, z, shirt_c, pant_c, skin_c) in enumerate(specs):
        m_s = _mat(f"SpecShirt_{i}", shirt_c, roughness=0.72)
        m_p = _mat(f"SpecPant_{i}", pant_c, roughness=0.8)
        m_k = _mat(f"SpecSkin_{i}", skin_c, roughness=0.6)
        m_h = _mat(f"SpecHair_{i}", (0.12 + 0.06 * (i % 3), 0.09, 0.07), roughness=0.75)

        parent = bpy.data.objects.new(f"Spectator_{i}", None)
        parent.location = Vector((x, y, z))
        _link(parent, spec_col)

        torso = _mesh_obj(f"SpecTorso_{i}", _bm_box((0, 0, 0.52), (0.34, 0.22, 0.46), bevel=0.04), spec_col, m_s)
        legs = _mesh_obj(f"SpecLegs_{i}", _bm_box((0, 0, 0.18), (0.30, 0.22, 0.36), bevel=0.03), spec_col, m_p)
        head = _mesh_obj(f"SpecHead_{i}", _bm_sphere((0, 0, 0.90), (0.125, 0.125, 0.135), 10, 8), spec_col, m_k)
        hair = _mesh_obj(f"SpecHair_{i}", _bm_sphere((0, 0.015, 0.96), (0.132, 0.13, 0.095), 10, 6), spec_col, m_h)
        for o in (torso, legs, head, hair):
            o.parent = parent

        # Animated cheering/clapping arms
        for sx, tag in ((-1.0, "R"), (1.0, "L")):
            arm = _mesh_obj(f"SpecArm_{i}_{tag}", _bm_capsule_limb((0, 0, 0), (0, 0, 0.38), 0.045, 0.038, 8), spec_col, m_s)
            arm.location = Vector((sx * 0.20, 0.0, 0.68))
            arm.parent = parent
            arm.rotation_mode = "XYZ"
            for fr in range(1, 1021, 18):
                # Cheer harder during race & finish (frames 700..1020)
                amp = 32.0 if fr < 680 else 58.0
                ang = (amp if (fr // 18 + i) % 2 == 0 else -18.0)
                arm.rotation_euler = Euler((math.radians(-18.0), math.radians(sx * (20.0 + ang * 0.35)), 0.0), "XYZ")
                arm.keyframe_insert(data_path="rotation_euler", frame=fr)


# ---------------------------------------------------------------------------
# Dynamic Tether (always connected between Balthazar's hand & Guide's hand)
# ---------------------------------------------------------------------------

def _bake_tether_between_hands(tether_obj, boy_arm, guide_arm, frame_start: int = 1, frame_end: int = 1020, step: int = 2):
    """Bake tether cylinder transform directly to exact world hand-bone positions."""
    scene = bpy.context.scene
    tether_obj.rotation_mode = "QUATERNION"
    up_z = Vector((0.0, 0.0, 1.0))
    for fr in list(range(frame_start, frame_end + 1, step)) + [frame_end]:
        scene.frame_set(fr)
        bpy.context.view_layer.update()
        pb_a = boy_arm.pose.bones["hand_L"]
        pb_b = guide_arm.pose.bones["hand_R"]
        pa = boy_arm.matrix_world @ pb_a.head.lerp(pb_a.tail, 0.65)
        pb = guide_arm.matrix_world @ pb_b.head.lerp(pb_b.tail, 0.65)
        vec = pb - pa
        dist = max(0.05, vec.length)
        mid = (pa + pb) * 0.5
        tether_obj.location = mid
        tether_obj.rotation_quaternion = up_z.rotation_difference(vec.normalized())
        tether_obj.scale = Vector((1.0, 1.0, dist))
        tether_obj.keyframe_insert(data_path="location", frame=fr)
        tether_obj.keyframe_insert(data_path="rotation_quaternion", frame=fr)
        tether_obj.keyframe_insert(data_path="scale", frame=fr)
    scene.frame_set(frame_start)
    bpy.context.view_layer.update()


def _build_dynamic_tether(root_col, boy_arm, guide_arm):
    t_col = _col("Props", root_col)
    m_tether = _mat("TetherYellow", (0.98, 0.72, 0.08), roughness=0.48)

    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=10, radius1=0.015, radius2=0.015, depth=1.0
    )
    tether_obj = _mesh_obj("GuideTether", bm, t_col, m_tether, smooth=True, engine_id="short_tether")
    return tether_obj, None, None


# ---------------------------------------------------------------------------
# Skeletal Animation Choreography (1020 frames @ 30 FPS)
# ---------------------------------------------------------------------------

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


def _neutral_bones():
    return {
        "hips": {"loc": (0, 0, 0), "rot": (0, 0, 0)},
        "spine": {"rot": (0, 0, 0)},
        "head": {"rot": (0, 0, 0)},
        "upper_arm_L": {"rot": (0, 0, 0)},
        "forearm_L": {"rot": (0, 0, 0)},
        "upper_arm_R": {"rot": (0, 0, 0)},
        "forearm_R": {"rot": (0, 0, 0)},
        "thigh_L": {"rot": (0, 0, 0)},
        "shin_L": {"rot": (0, 0, 0)},
        "foot_L": {"rot": (0, 0, 0)},
        "thigh_R": {"rot": (0, 0, 0)},
        "shin_R": {"rot": (0, 0, 0)},
        "foot_R": {"rot": (0, 0, 0)},
    }


def _run_pose(phase: float, tether_side: str, is_child: bool):
    """Return coordinated opposite arm/leg running cycle pose (knees bend backward!)."""
    s = math.sin(phase)
    c = math.cos(phase)
    stride = 38.0 if is_child else 34.0
    l_thigh = s * stride
    r_thigh = -s * stride
    # Knee bends backward (negative X rotation in Blender forward=-Y bones!)
    l_knee = -max(0.0, -c * 58.0 + 18.0)
    r_knee = -max(0.0, c * 58.0 + 18.0)
    bounce = abs(math.sin(phase)) * (0.045 if is_child else 0.055) - 0.02

    bones = {
        "hips": {"loc": (0.0, bounce, 0.0), "rot": (0.0, 0.0, -s * 6.0)},
        "spine": {"rot": (11.0 if is_child else 8.0, 0.0, s * 8.0)},
        "head": {"rot": (-6.0, 0.0, -s * 4.0)},
        "thigh_L": {"rot": (l_thigh, 0.0, 0.0)},
        "shin_L": {"rot": (l_knee, 0.0, 0.0)},
        "foot_L": {"rot": (-l_thigh * 0.25, 0.0, 0.0)},
        "thigh_R": {"rot": (r_thigh, 0.0, 0.0)},
        "shin_R": {"rot": (r_knee, 0.0, 0.0)},
        "foot_R": {"rot": (-r_thigh * 0.25, 0.0, 0.0)},
        "upper_arm_L": {"rot": (r_thigh * 0.9, 0.0, 0.0)},
        "forearm_L": {"rot": (-58.0, 0.0, 0.0)},
        "upper_arm_R": {"rot": (l_thigh * 0.9, 0.0, 0.0)},
        "forearm_R": {"rot": (-58.0, 0.0, 0.0)},
    }
    # Keep tether hand held slightly forward & inward between runners
    if tether_side == "L":
        bones["upper_arm_L"] = {"rot": (-38.0 + r_thigh * 0.22, 0.0, -14.0)}
        bones["forearm_L"] = {"rot": (-42.0, 0.0, 0.0)}
    else:
        bones["upper_arm_R"] = {"rot": (-34.0 + l_thigh * 0.22, 0.0, 14.0)}
        bones["forearm_R"] = {"rot": (-42.0, 0.0, 0.0)}
    return bones


def _animate_short(boy, guide):
    # Both run along +X, so their facing (-Y local) rotates +90° around Z -> faces +X!
    boy_y = 0.22
    guide_y = 1.02

    # --- Scene 1 (1..120): Balthazar enters toward starting line (x = -2.8 -> 0.0)
    _kf_pose(boy, 1, loc=(-2.8, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral_bones())
    for fr in range(15, 110, 8):
        t = (fr - 1) / 105.0
        x = -2.8 + t * 2.8
        _kf_pose(boy, fr, loc=(x, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_run_pose(fr * 0.32, "L", True))
    _kf_pose(boy, 120, loc=(0.0, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral_bones())

    # Guide starts slightly back-left & walks up to Balthazar during Scene 2
    _kf_pose(guide, 1, loc=(-2.2, guide_y + 0.8, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral_bones())
    _kf_pose(guide, 180, loc=(-2.2, guide_y + 0.8, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral_bones())

    # --- Scene 2 (121..330): Meet runner, guide joins, prepare tether
    _kf_pose(boy, 210, loc=(0.0, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones={"head": {"rot": (4.0, 0.0, -6.0)}})
    _kf_pose(guide, 240, loc=(-0.15, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral_bones())
    # Hold tether hands out together
    prep_boy = _neutral_bones()
    prep_boy["spine"] = {"rot": (12.0, 0.0, 0.0)}
    prep_boy["upper_arm_L"] = {"rot": (-44.0, 0.0, -18.0)}
    prep_boy["forearm_L"] = {"rot": (-38.0, 0.0, 0.0)}
    prep_guide = _neutral_bones()
    prep_guide["spine"] = {"rot": (10.0, 0.0, 0.0)}
    prep_guide["upper_arm_R"] = {"rot": (-40.0, 0.0, 18.0)}
    prep_guide["forearm_R"] = {"rot": (-38.0, 0.0, 0.0)}
    _kf_pose(boy, 290, loc=(0.0, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=prep_boy)
    _kf_pose(guide, 290, loc=(0.0, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=prep_guide)
    _kf_pose(boy, 345, loc=(0.0, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=prep_boy)
    _kf_pose(guide, 345, loc=(0.0, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=prep_guide)

    # --- Scene 3 & 4 (346..755): Accelerate & run together to finish line (x = 0.0 -> 24.0)
    run_start, run_end = 346, 755
    for fr in range(run_start, run_end + 1, 6):
        u = (fr - run_start) / (run_end - run_start)
        # Smooth ease-in acceleration then steady sprint
        ease = (u ** 1.35) if u < 0.25 else (0.25 ** 1.35 + (u - 0.25) * 1.12)
        ease = min(1.0, ease / (0.25 ** 1.35 + 0.75 * 1.12))
        x = ease * 24.0
        phase = (fr - run_start) * 0.42
        _kf_pose(boy, fr, loc=(x, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_run_pose(phase, "L", True))
        _kf_pose(guide, fr, loc=(x, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=_run_pose(phase + 0.15, "R", False))

    # --- Scene 5 (756..1020): Decelerate past finish, congratulate, celebrate!
    _kf_pose(boy, 815, loc=(26.2, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral_bones())
    _kf_pose(guide, 815, loc=(26.2, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral_bones())

    # Turn slightly toward each other & camera (-Y side) for celebration (arms OUT and UP in V!)
    celeb_boy = _neutral_bones()
    celeb_boy["spine"] = {"rot": (-6.0, 0.0, 0.0)}
    celeb_boy["head"] = {"rot": (-6.0, 0.0, 0.0)}
    celeb_boy["upper_arm_L"] = {"rot": (0.0, 0.0, -140.0)}
    celeb_boy["forearm_L"] = {"rot": (0.0, 0.0, -12.0)}
    celeb_boy["upper_arm_R"] = {"rot": (0.0, 0.0, 140.0)}
    celeb_boy["forearm_R"] = {"rot": (0.0, 0.0, 12.0)}

    congrats_guide = _neutral_bones()
    congrats_guide["head"] = {"rot": (6.0, 0.0, 16.0)}
    congrats_guide["upper_arm_R"] = {"rot": (-35.0, 0.0, 28.0)}
    congrats_guide["forearm_R"] = {"rot": (-30.0, 0.0, 0.0)}
    congrats_guide["upper_arm_L"] = {"rot": (0.0, 0.0, -138.0)}

    _kf_pose(boy, 875, loc=(26.2, boy_y, 0.0), rot_deg=(0, 0, 16.0), bones=celeb_boy)
    _kf_pose(guide, 875, loc=(26.2, guide_y, 0.0), rot_deg=(0, 0, -22.0), bones=congrats_guide)

    # Proud standing finish pose facing camera (-Y)
    proud_boy = _neutral_bones()
    proud_boy["spine"] = {"rot": (-4.0, 0.0, 0.0)}
    proud_boy["head"] = {"rot": (-6.0, 0.0, 0.0)}
    proud_boy["upper_arm_R"] = {"rot": (0.0, 0.0, 148.0)}
    proud_boy["upper_arm_L"] = {"rot": (0.0, 0.0, -148.0)}
    _kf_pose(boy, 945, loc=(26.2, boy_y, 0.0), rot_deg=(0, 0, 8.0), bones=proud_boy)
    _kf_pose(boy, 1020, loc=(26.2, boy_y, 0.0), rot_deg=(0, 0, 4.0), bones=proud_boy)
    _kf_pose(guide, 1020, loc=(26.2, guide_y, 0.0), rot_deg=(0, 0, -26.0), bones=congrats_guide)


# ---------------------------------------------------------------------------
# Cameras & Timeline Markers synced to 34-second narration
# ---------------------------------------------------------------------------

def _make_cam(name: str, col, lens: float, pos_start, tgt_start, f_start: int, pos_end=None, tgt_end=None, f_end: int | None = None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_end = 150.0
    co = bpy.data.objects.new(name, cd)
    co.rotation_mode = "XYZ"
    _link(co, col)
    p0, t0 = Vector(pos_start), Vector(tgt_start)
    co.location = p0
    co.rotation_euler = _look_euler(p0, t0)
    co.keyframe_insert(data_path="location", frame=f_start)
    co.keyframe_insert(data_path="rotation_euler", frame=f_start)
    if pos_end is not None and tgt_end is not None and f_end is not None:
        p1, t1 = Vector(pos_end), Vector(tgt_end)
        co.location = p1
        co.rotation_euler = _look_euler(p1, t1)
        co.keyframe_insert(data_path="location", frame=f_end)
        co.keyframe_insert(data_path="rotation_euler", frame=f_end)
    return co


def _setup_cameras(root_col, boy, guide):
    cam_col = _col("Cameras", root_col)
    scene = bpy.context.scene

    cuts = [
        # (frame, camera_name, lens, p0, t0, p1, t1, end_frame)
        (1, "Cam_S1_WideStart", 28.0, (4.8, -5.8, 1.15), (-0.4, 0.4, 0.85), (3.4, -4.4, 1.05), (0.0, 0.3, 0.90), 120),
        (121, "Cam_S2_Face", 50.0, (1.5, -1.65, 1.18), (0.0, 0.22, 1.12), (1.2, -1.35, 1.16), (0.0, 0.22, 1.12), 190),
        (191, "Cam_S2_Shoes", 42.0, (0.95, -1.55, 0.28), (0.0, 0.22, 0.14), (0.75, -1.3, 0.24), (0.0, 0.22, 0.14), 240),
        (241, "Cam_S2_TetherPrep", 40.0, (1.85, -2.0, 0.92), (0.0, 0.62, 0.78), (1.55, -1.75, 0.88), (0.0, 0.62, 0.78), 330),
        (331, "Cam_S3_StartRun", 32.0, (2.2, -4.4, 1.15), (0.6, 0.6, 0.92), (8.2, -4.4, 1.15), (7.6, 0.6, 0.92), 510),
        (511, "Cam_S4_TrackSide", 35.0, (8.8, -4.6, 1.10), (8.2, 0.6, 0.95), (17.6, -4.6, 1.10), (16.8, 0.6, 0.95), 640),
        (641, "Cam_S4_TrackFront34", 35.0, (22.5, -3.5, 1.15), (17.0, 0.6, 0.95), (27.8, -3.2, 1.10), (24.0, 0.6, 0.95), 750),
        (751, "Cam_S5_Finish", 36.0, (28.8, -3.8, 1.35), (25.6, 0.6, 1.00), (27.6, -3.0, 1.25), (26.2, 0.45, 1.05), 880),
        (881, "Cam_S5_HeroClose", 48.0, (26.8, -2.55, 1.18), (26.2, 0.22, 1.08), (26.55, -1.78, 1.16), (26.2, 0.22, 1.10), 1020),
    ]

    first_cam = None
    for idx, (fs, cname, lens, p0, t0, p1, t1, fe) in enumerate(cuts):
        cam = _make_cam(cname, cam_col, lens, p0, t0, fs, p1, t1, fe)
        if idx == 0:
            first_cam = cam
        marker = scene.timeline_markers.new(f"M_{cname}", frame=fs)
        marker.camera = cam

    scene.camera = first_cam
    return first_cam


# ---------------------------------------------------------------------------
# Entrypoint called by output_blender.py
# ---------------------------------------------------------------------------

def build_records_short(op: dict) -> dict:
    p = op["parameters"]
    target_id = op["target_id"]
    name = p.get("name", target_id)
    root_col = _col(p.get("collection", name))

    scene = bpy.context.scene
    scene.render.fps = int(p.get("fps", 30))
    scene.frame_start = int(p.get("frame_start", 1))
    scene.frame_end = int(p.get("frame_end", 1020))
    scene.render.resolution_x = int(p.get("resolution_x", 1080))
    scene.render.resolution_y = int(p.get("resolution_y", 1920))
    scene.render.resolution_percentage = 100

    # Daylight sky world
    world = scene.world or bpy.data.worlds.new("DaylightSky")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.42, 0.64, 0.92, 1.0)
    bg.inputs["Strength"].default_value = 1.15
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Warm outdoor late-afternoon key + soft sky fill
    l_col = _col("Lighting", root_col)
    sun_d = bpy.data.lights.new("SunKey", type="SUN")
    sun_d.energy = 3.2
    sun_d.color = (1.0, 0.94, 0.84)
    sun_d.angle = math.radians(2.5)
    sun_o = bpy.data.objects.new("SunKey", sun_d)
    sun_o.rotation_euler = Euler((math.radians(52.0), math.radians(10.0), math.radians(-38.0)), "XYZ")
    _link(sun_o, l_col)

    fill_d = bpy.data.lights.new("SkyFill", type="SUN")
    fill_d.energy = 0.85
    fill_d.color = (0.76, 0.86, 1.0)
    fill_o = bpy.data.objects.new("SkyFill", fill_d)
    fill_o.rotation_euler = Euler((math.radians(115.0), 0.0, math.radians(140.0)), "XYZ")
    _link(fill_o, l_col)

    # Root empty for traceability
    root_empty = bpy.data.objects.new(name, None)
    root_empty["engine_id"] = target_id
    _link(root_empty, root_col)

    _build_track_environment(root_col)

    char_col = _col("Characters", root_col)
    boy = _build_stylized_runner(
        "Balthazar",
        f"{target_id}_balthazar",
        char_col,
        is_child=True,
        shirt_rgb=(0.08, 0.36, 0.88),
        shorts_rgb=(0.20, 0.34, 0.56),
        shoe_rgb=(0.86, 0.14, 0.16),
        skin_rgb=(0.90, 0.68, 0.52),
        hair_rgb=(0.28, 0.13, 0.06),
        has_curls=True,
        has_watch=False,
    )
    guide = _build_stylized_runner(
        "GuideRunner",
        f"{target_id}_guide",
        char_col,
        is_child=False,
        shirt_rgb=(0.96, 0.44, 0.10),
        shorts_rgb=(0.44, 0.14, 0.14),
        shoe_rgb=(0.88, 0.16, 0.18),
        skin_rgb=(0.88, 0.66, 0.50),
        hair_rgb=(0.10, 0.09, 0.10),
        has_curls=False,
        has_watch=True,
    )
    _build_spectators(root_col)
    tether_obj, _, _ = _build_dynamic_tether(root_col, boy, guide)
    _animate_short(boy, guide)
    _bake_tether_between_hands(tether_obj, boy, guide, scene.frame_start, scene.frame_end, step=2)
    _setup_cameras(root_col, boy, guide)

    # Import supplied voice-over narration directly into Blender VSE
    vo_path = p.get("voiceover_path")
    if vo_path and Path(vo_path).exists():
        if not scene.sequence_editor:
            scene.sequence_editor_create()
        se = scene.sequence_editor
        strips = getattr(se, "strips", None) or getattr(se, "sequences", None)
        if strips is not None:
            strips.new_sound(name="VoiceOver", filepath=str(Path(vo_path).resolve()), channel=1, frame_start=1)

    return {
        "affected_engine_ids": [
            target_id,
            f"{target_id}_balthazar",
            f"{target_id}_guide",
            "short_tether",
            "short_track_surface",
            "short_start_line",
            "short_finish_line",
        ]
    }
