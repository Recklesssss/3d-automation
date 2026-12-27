"""Phase 4: Reference-Grounded Modular Prop & Environment Library.

Builds reusable, bottom-grounded (Z=0.0) props based on real-world reference
proportions (1980s upright arcade cabinet, 4-4-0 toy steam locomotive & cars,
interior door/table/chair, concrete foundation formwork + rebar).
Saves to `assets/library/props_and_envs.blend` and provides `spawn_prop(...)`.
"""

from __future__ import annotations

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

ROOT = Path(r"c:\Users\Brook\Desktop\EDITING\3d automation")
LIB_DIR = ROOT / "assets" / "library"
PROPS_BLEND = LIB_DIR / "props_and_envs.blend"

PROP_TYPES = (
    "arcade_cabinet",
    "dining_table",
    "dining_chair",
    "interior_door",
    "toy_locomotive_440",
    "toy_train_car",
    "foundation_formwork",
)


def _mat(name: str, rgb, roughness: float = 0.72, metallic: float = 0.0, emission=None, emission_strength: float = 0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    rgba = (float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0)
    m.diffuse_color = rgba
    m.use_nodes = True
    bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = float(roughness)
        bsdf.inputs["Metallic"].default_value = float(metallic)
        if emission is not None and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
            bsdf.inputs["Emission Strength"].default_value = float(emission_strength)
    return m


def _obj_from_bm(name: str, bm: bmesh.types.BMesh, col, mat, parent=None):
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = False
    obj = bpy.data.objects.new(name, mesh)
    if mat:
        obj.data.materials.append(mat)
    if obj.name not in col.objects:
        col.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def _add_box(bm, center, size, rot_deg=(0, 0, 0)):
    b_tmp = bmesh.new()
    bmesh.ops.create_cube(b_tmp, size=1.0, matrix=Matrix.Diagonal((*size, 1.0)))
    if any(rot_deg):
        rm = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ").to_matrix()
        bmesh.ops.rotate(b_tmp, verts=b_tmp.verts, cent=Vector((0, 0, 0)), matrix=rm)
    bmesh.ops.translate(b_tmp, verts=b_tmp.verts, vec=Vector(center))
    m_tmp = bpy.data.meshes.new("_tmp_pbox")
    b_tmp.to_mesh(m_tmp)
    b_tmp.free()
    bm.from_mesh(m_tmp)
    bpy.data.meshes.remove(m_tmp)


def _add_cyl(bm, center, r1: float, r2: float, depth: float, segs: int = 10, rot_deg=(0, 0, 0)):
    b_tmp = bmesh.new()
    bmesh.ops.create_cone(b_tmp, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth)
    if any(rot_deg):
        rm = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ").to_matrix()
        bmesh.ops.rotate(b_tmp, verts=b_tmp.verts, cent=Vector((0, 0, 0)), matrix=rm)
    bmesh.ops.translate(b_tmp, verts=b_tmp.verts, vec=Vector(center))
    m_tmp = bpy.data.meshes.new("_tmp_pcyl")
    b_tmp.to_mesh(m_tmp)
    b_tmp.free()
    bm.from_mesh(m_tmp)
    bpy.data.meshes.remove(m_tmp)


def build_arcade_cabinet(name: str, col, primary_rgb=(0.12, 0.16, 0.30), screen_rgb=(0.20, 0.68, 1.0)):
    """1980s upright arcade cabinet (-Y front, Z=0 bottom):
    1.78m H x 0.64m W x 0.80m D, angled marquee, recessed 19" CRT bezel,
    control deck at 0.91m with joysticks + buttons, double-coin door."""
    root = bpy.data.objects.new(name, None)
    if root.name not in col.objects:
        col.objects.link(root)

    m_cab = _mat(f"{name}_Body", primary_rgb, roughness=0.45)
    m_trim = _mat(f"{name}_Trim", (0.06, 0.06, 0.08), roughness=0.65)
    m_scr = _mat(f"{name}_Screen", screen_rgb, roughness=0.15, emission=screen_rgb, emission_strength=3.5)
    m_marq = _mat(f"{name}_Marquee", (1.0, 0.80, 0.25), roughness=0.20, emission=(1.0, 0.80, 0.25), emission_strength=2.8)
    m_btn = _mat(f"{name}_Buttons", (0.92, 0.18, 0.18), roughness=0.30)

    # Lower cabinet body (0 .. 0.90m) + upper side/back housing (0.90 .. 1.78m)
    bm_b = bmesh.new()
    _add_box(bm_b, (0.0, 0.02, 0.45), (0.64, 0.76, 0.90))
    _add_box(bm_b, (0.0, 0.12, 1.34), (0.64, 0.56, 0.88))
    # Side wings framing the bezel
    for sx in (-0.30, 0.30):
        _add_box(bm_b, (sx, -0.14, 1.28), (0.04, 0.22, 0.76))
    _obj_from_bm(f"{name}_Chassis", bm_b, col, m_cab, root)

    # Control deck at 0.91m + coin door on lower front (-Y)
    bm_t = bmesh.new()
    _add_box(bm_t, (0.0, -0.28, 0.91), (0.62, 0.30, 0.08), rot_deg=(12, 0, 0))
    _add_box(bm_t, (0.0, -0.365, 0.42), (0.48, 0.03, 0.52))  # double coin door
    _add_box(bm_t, (0.0, -0.16, 1.24), (0.56, 0.04, 0.44), rot_deg=(-20, 0, 0))  # bezel surround
    _obj_from_bm(f"{name}_BezelAndCoinDoor", bm_t, col, m_trim, root)

    # Illuminated 19" CRT screen & angled top marquee
    bm_s = bmesh.new()
    _add_box(bm_s, (0.0, -0.175, 1.24), (0.44, 0.02, 0.34), rot_deg=(-20, 0, 0))
    _obj_from_bm(f"{name}_Screen", bm_s, col, m_scr, root)

    bm_m = bmesh.new()
    _add_box(bm_m, (0.0, -0.22, 1.66), (0.60, 0.04, 0.20), rot_deg=(18, 0, 0))
    _obj_from_bm(f"{name}_Marquee", bm_m, col, m_marq, root)

    # 2 Joysticks + 4 buttons on deck
    bm_c = bmesh.new()
    for jx in (-0.16, 0.10):
        _add_cyl(bm_c, (jx, -0.28, 0.97), 0.010, 0.010, 0.06, 8)
        _add_cyl(bm_c, (jx, -0.28, 1.00), 0.020, 0.020, 0.022, 8)
        for bx in (0.06, 0.11):
            _add_cyl(bm_c, (jx + bx, -0.27, 0.955), 0.015, 0.015, 0.015, 8)
    _obj_from_bm(f"{name}_Controls", bm_c, col, m_btn, root)
    return root


def build_toy_locomotive_440(name: str, col):
    """Classic 4-4-0 'American' Toy Steam Locomotive (+X forward, Z=0 bottom):
    wedge cowcatcher, 4 leading truck wheels, 4 dominant drive wheels with
    coupling & main rods, boiler, flared balloon stack, steam dome, rear cab."""
    root = bpy.data.objects.new(name, None)
    if root.name not in col.objects:
        col.objects.link(root)

    m_boiler = _mat(f"{name}_Boiler", (0.11, 0.22, 0.14), roughness=0.45)
    m_brass = _mat(f"{name}_Brass", (0.82, 0.62, 0.22), roughness=0.30, metallic=0.8)
    m_iron = _mat(f"{name}_Iron", (0.12, 0.12, 0.14), roughness=0.42, metallic=0.7)
    m_cab = _mat(f"{name}_CabRed", (0.48, 0.12, 0.10), roughness=0.52)

    # Chassis + Boiler + Smokestack + Steam Dome
    bm_b = bmesh.new()
    _add_box(bm_b, (0.0, 0.0, 0.042), (0.26, 0.075, 0.020))  # main frame
    _add_cyl(bm_b, (0.02, 0.0, 0.088), 0.036, 0.036, 0.15, 12, rot_deg=(0, 90, 0))  # boiler
    _add_cyl(bm_b, (0.078, 0.0, 0.145), 0.014, 0.024, 0.052, 10)  # flared balloon smokestack
    _add_cyl(bm_b, (0.01, 0.0, 0.130), 0.016, 0.014, 0.026, 10)  # steam dome
    _obj_from_bm(f"{name}_Boiler", bm_b, col, m_boiler, root)

    # Rear Cab + Roof + Brass Cowcatcher & Headlight
    bm_c = bmesh.new()
    _add_box(bm_c, (-0.085, 0.0, 0.095), (0.072, 0.088, 0.082))
    _add_box(bm_c, (-0.085, 0.0, 0.142), (0.086, 0.098, 0.014))
    _obj_from_bm(f"{name}_Cab", bm_c, col, m_cab, root)

    bm_br = bmesh.new()
    _add_cyl(bm_br, (0.135, 0.0, 0.024), 0.038, 0.008, 0.055, 6, rot_deg=(0, 90, 0))  # cowcatcher wedge
    _add_cyl(bm_br, (0.102, 0.0, 0.118), 0.014, 0.014, 0.022, 8, rot_deg=(0, 90, 0))  # headlight
    _obj_from_bm(f"{name}_BrassTrim", bm_br, col, m_brass, root)

    # Wheels (4 leading truck wheels + 4 dominant drivers) + side coupling rods
    wheels = []
    for wx, rad in [(0.095, 0.014), (0.062, 0.014), (-0.005, 0.028), (-0.065, 0.028)]:
        for wy in (-0.044, 0.044):
            bm_w = bmesh.new()
            _add_cyl(bm_w, (0, 0, 0), rad, rad, 0.010, 12, rot_deg=(90, 0, 0))
            wo = _obj_from_bm(f"{name}_Wheel_{wx:.3f}_{wy:.3f}", bm_w, col, m_iron, root)
            wo.location = Vector((wx, wy, rad))
            wheels.append(wo)

    bm_r = bmesh.new()
    for wy in (-0.052, 0.052):
        _add_box(bm_r, (-0.035, wy, 0.028), (0.072, 0.006, 0.010))  # coupling rod
        _add_box(bm_r, (0.038, wy, 0.034), (0.085, 0.006, 0.008), rot_deg=(0, 5, 0))  # main rod
    _obj_from_bm(f"{name}_Rods", bm_r, col, m_brass, root)
    return root


def build_toy_train_car(name: str, col, color=(0.56, 0.18, 0.14)):
    root = bpy.data.objects.new(name, None)
    if root.name not in col.objects:
        col.objects.link(root)
    m_car = _mat(f"{name}_CarMat", color, roughness=0.50)
    m_iron = _mat(f"{name}_WheelMat", (0.12, 0.12, 0.14), roughness=0.45, metallic=0.7)

    bm = bmesh.new()
    _add_box(bm, (0, 0, 0.062), (0.17, 0.082, 0.068))
    _add_box(bm, (0, 0, 0.102), (0.18, 0.088, 0.012))
    _obj_from_bm(f"{name}_Body", bm, col, m_car, root)

    for wx in (-0.055, 0.055):
        for wy in (-0.044, 0.044):
            bm_w = bmesh.new()
            _add_cyl(bm_w, (0, 0, 0), 0.016, 0.016, 0.010, 10, rot_deg=(90, 0, 0))
            wo = _obj_from_bm(f"{name}_Wheel_{wx:.2f}_{wy:.2f}", bm_w, col, m_iron, root)
            wo.location = Vector((wx, wy, 0.016))
    return root


def build_dining_table(name: str, col, w: float = 1.8, d: float = 0.95, h: float = 0.76):
    root = bpy.data.objects.new(name, None)
    if root.name not in col.objects:
        col.objects.link(root)
    m_wood = _mat(f"{name}_Wood", (0.34, 0.21, 0.13), roughness=0.60)
    bm = bmesh.new()
    _add_box(bm, (0, 0, h - 0.025), (w, d, 0.05))
    _add_box(bm, (0, 0, h - 0.08), (w - 0.14, d - 0.14, 0.06))  # apron
    for lx in (-w * 0.44, w * 0.44):
        for ly in (-d * 0.42, d * 0.42):
            _add_box(bm, (lx, ly, (h - 0.05) * 0.5), (0.07, 0.07, h - 0.05))
    _obj_from_bm(f"{name}_Mesh", bm, col, m_wood, root)
    return root


def build_dining_chair(name: str, col):
    root = bpy.data.objects.new(name, None)
    if root.name not in col.objects:
        col.objects.link(root)
    m_wood = _mat(f"{name}_Wood", (0.30, 0.18, 0.11), roughness=0.62)
    bm = bmesh.new()
    _add_box(bm, (0, 0, 0.45), (0.44, 0.44, 0.04))  # seat
    for lx in (-0.19, 0.19):
        for ly in (-0.19, 0.19):
            _add_box(bm, (lx, ly, 0.22), (0.04, 0.04, 0.44))
    for lx in (-0.19, 0.19):
        _add_box(bm, (lx, 0.19, 0.68), (0.04, 0.04, 0.46))
    _add_box(bm, (0, 0.19, 0.86), (0.42, 0.03, 0.12))
    _obj_from_bm(f"{name}_Mesh", bm, col, m_wood, root)
    return root


def build_interior_door(name: str, col):
    """Interior door with casing frame, recessed panels, and separate animated handle."""
    root = bpy.data.objects.new(name, None)
    if root.name not in col.objects:
        col.objects.link(root)
    m_frame = _mat(f"{name}_Frame", (0.20, 0.20, 0.22), roughness=0.72)
    m_door = _mat(f"{name}_Leaf", (0.30, 0.21, 0.15), roughness=0.65)
    m_metal = _mat(f"{name}_Brass", (0.72, 0.68, 0.52), roughness=0.30, metallic=0.85)

    bm_f = bmesh.new()
    _add_box(bm_f, (-0.48, 0, 1.05), (0.07, 0.14, 2.10))
    _add_box(bm_f, (0.48, 0, 1.05), (0.07, 0.14, 2.10))
    _add_box(bm_f, (0, 0, 2.08), (1.03, 0.14, 0.08))
    _obj_from_bm(f"{name}_Frame", bm_f, col, m_frame, root)

    bm_d = bmesh.new()
    _add_box(bm_d, (0, 0, 1.02), (0.88, 0.045, 2.04))
    _obj_from_bm(f"{name}_Leaf", bm_d, col, m_door, root)

    bm_h = bmesh.new()
    _add_cyl(bm_h, (0, -0.025, 0), 0.028, 0.028, 0.02, 10, rot_deg=(90, 0, 0))
    _add_box(bm_h, (0.055, -0.06, 0), (0.12, 0.02, 0.022))
    handle = _obj_from_bm(f"{name}_Handle", bm_h, col, m_metal, root)
    handle.location = Vector((-0.34, 0, 0.98))
    return root


def build_foundation_formwork(name: str, col, length: float = 5.6):
    """Concrete foundation stem wall + 2x8 wooden formwork boards, 2x4 vertical stakes,
    diagonal kickers, and #4 rebar bars rising from the pour."""
    root = bpy.data.objects.new(name, None)
    if root.name not in col.objects:
        col.objects.link(root)
    m_conc = _mat(f"{name}_Concrete", (0.34, 0.36, 0.38), roughness=0.92)
    m_wood = _mat(f"{name}_Formwork", (0.48, 0.36, 0.22), roughness=0.84)
    m_rebar = _mat(f"{name}_Rebar", (0.28, 0.16, 0.12), roughness=0.65, metallic=0.8)

    bm_c = bmesh.new()
    _add_box(bm_c, (0, 0, 0.35), (length, 0.30, 0.70))
    _obj_from_bm(f"{name}_ConcreteWall", bm_c, col, m_conc, root)

    bm_w = bmesh.new()
    for sy in (-0.17, 0.17):
        for bz in (0.18, 0.42, 0.66):
            _add_box(bm_w, (0, sy, bz), (length + 0.1, 0.04, 0.22))
        for sx in [(-length * 0.45 + i * (length * 0.90 / 6)) for i in range(7)]:
            _add_box(bm_w, (sx, sy * 1.15, 0.45), (0.06, 0.06, 0.90))
            _add_box(bm_w, (sx, sy * 2.4, 0.28), (0.05, 0.55, 0.05), rot_deg=(38 if sy < 0 else -38, 0, 0))
    _obj_from_bm(f"{name}_TimberFormwork", bm_w, col, m_wood, root)

    bm_r = bmesh.new()
    for rx in [(-length * 0.45 + i * (length * 0.90 / 10)) for i in range(11)]:
        _add_cyl(bm_r, (rx, 0, 0.92), 0.010, 0.010, 0.45, 6)
    _obj_from_bm(f"{name}_Rebar", bm_r, col, m_rebar, root)
    return root


def spawn_prop(prop_type: str, name: str, col, loc=(0, 0, 0), rot_deg=(0, 0, 0), **kwargs):
    builders = {
        "arcade_cabinet": build_arcade_cabinet,
        "dining_table": build_dining_table,
        "dining_chair": build_dining_chair,
        "interior_door": build_interior_door,
        "toy_locomotive_440": build_toy_locomotive_440,
        "toy_train_car": build_toy_train_car,
        "foundation_formwork": build_foundation_formwork,
    }
    if prop_type not in builders:
        raise ValueError(f"Unsupported prop_type {prop_type!r}. Valid: {sorted(builders)}")
    obj = builders[prop_type](name, col, **kwargs)
    obj.location = Vector(loc)
    obj.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")
    return obj


def generate_props_library():
    LIB_DIR.mkdir(parents=True, exist_ok=True)
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    col = bpy.context.scene.collection
    spawn_prop("arcade_cabinet", "Lib_ArcadeCabinet", col, loc=(0, 0, 0))
    spawn_prop("dining_table", "Lib_DiningTable", col, loc=(2.5, 0, 0))
    spawn_prop("dining_chair", "Lib_DiningChair", col, loc=(2.5, -0.7, 0))
    spawn_prop("interior_door", "Lib_InteriorDoor", col, loc=(4.5, 0, 0))
    spawn_prop("toy_locomotive_440", "Lib_ToyLocomotive440", col, loc=(6.5, 0, 0))
    spawn_prop("toy_train_car", "Lib_ToyTrainCar", col, loc=(6.2, 0, 0))
    spawn_prop("foundation_formwork", "Lib_FoundationFormwork", col, loc=(10.0, 0, 0))
    bpy.ops.wm.save_as_mainfile(filepath=str(PROPS_BLEND.resolve()))
    print("SAVED_PROPS:", PROPS_BLEND)


if __name__ == "__main__":
    generate_props_library()
