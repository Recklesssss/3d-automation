"""Build 'The Records That Didn't Exist' using the user's supplied high-detail .blend assets.

Assets used:
- assets/kid_detailed.blend         -> Balthazar (auto-rigged humanoid armature)
- assets/white_Male_no_cloths.blend -> Guide Runner (scaled to 1.78m, clothed via
                                       exact body-shell singlet/shorts + shoes,
                                       auto-rigged humanoid armature)
- assets/Crowd_character 1.blend    -> Spectator Andre (existing 75-bone rig)
- assets/Crowd_character_2.blend    -> Spectator Anna (existing 75-bone rig)
- assets/Crowd_character 3.blend    -> Spectator Anthony (existing 75-bone rig)
- assets/realistic_Tree .blend      -> Realistic Fir Tree instances behind bleachers

Uses the exact same 34s (1020 frames, 30 FPS, 1080x1920 9:16) 5-scene storyboard,
9 camera cuts synced to the supplied voice-over, and baked hand-to-hand tether.
"""

from __future__ import annotations

import math
from pathlib import Path

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector

ROOT = Path(r"c:\Users\Brook\Desktop\EDITING\3d automation")
ASSETS = ROOT / "assets"
VO_PATH = Path(r"C:\Users\Brook\.gemini\antigravity\brain\8768a29f-1980-48dc-9236-e4d694f0fd5f\.user_uploaded\uploaded_media_1797751048548.wav")
OUT_DIR = ROOT / "build_output" / "the_records_short_assets"
BLEND_OUT = OUT_DIR / "the_records_short_detailed.blend"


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


def _mat(name: str, rgb, roughness: float = 0.6, metallic: float = 0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    rgba = (float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0)
    m.diffuse_color = rgba
    bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = float(roughness)
        bsdf.inputs["Metallic"].default_value = float(metallic)
    return m


def _tint_material(mat, rgb):
    if mat is None:
        return
    rgba = (float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0)
    mat.diffuse_color = rgba
    if mat.use_nodes and mat.node_tree:
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf and not bsdf.inputs["Base Color"].is_linked:
            bsdf.inputs["Base Color"].default_value = rgba


def _mesh_obj(name: str, bm: bmesh.types.BMesh, col, mat=None, smooth: bool = True, engine_id: str | None = None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        for p in mesh.polygons:
            p.use_smooth = True
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    if engine_id:
        obj["engine_id"] = engine_id
    if mat:
        obj.data.materials.append(mat)
    _link(obj, col)
    return obj


def _bm_box(center, size) -> bmesh.types.BMesh:
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((*size, 1.0)))
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector(center))
    return bm


def _bm_capsule(p0, p1, r0, r1, segs=12) -> bmesh.types.BMesh:
    bm = bmesh.new()
    v0, v1 = Vector(p0), Vector(p1)
    axis = v1 - v0
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=max(1e-4, axis.length))
    rot_q = Vector((0, 0, 1)).rotation_difference(axis.normalized())
    bmesh.ops.rotate(bm, verts=bm.verts, cent=Vector((0, 0, 0)), matrix=rot_q.to_matrix())
    bmesh.ops.translate(bm, verts=bm.verts, vec=(v0 + v1) * 0.5)
    return bm


def _look_euler(cam_pos: Vector, target_pos: Vector) -> Euler:
    return (target_pos - cam_pos).normalized().to_track_quat("-Z", "Y").to_euler("XYZ")


def _append_objects(blend_path: Path, predicate=None, target_col=None):
    with bpy.data.libraries.load(str(blend_path), link=False) as (data_from, data_to):
        names = [n for n in data_from.objects if (predicate(n) if predicate else True)]
        data_to.objects = names
    loaded = []
    for obj in data_to.objects:
        if obj is not None:
            if target_col is not None:
                _link(obj, target_col)
            loaded.append(obj)
    return loaded


def _world_bounds(objs):
    min_v = Vector((1e9, 1e9, 1e9))
    max_v = Vector((-1e9, -1e9, -1e9))
    for o in objs:
        if o.type != "MESH":
            continue
        for c in o.bound_box:
            wc = o.matrix_world @ Vector(c)
            for i in range(3):
                min_v[i] = min(min_v[i], wc[i])
                max_v[i] = max(max_v[i], wc[i])
    return min_v, max_v


def _create_humanoid_armature(name: str, col, height: float, arm_spread_x: float, wrist_z: float, hand_end_z: float, engine_id: str):
    """Create a clean 17-bone humanoid armature in -Y forward space."""
    s = height / 1.78
    arm_data = bpy.data.armatures.new(f"{name}_Rig")
    arm_obj = bpy.data.objects.new(name, arm_data)
    arm_obj["engine_id"] = engine_id
    arm_obj.rotation_mode = "XYZ"
    _link(arm_obj, col)

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    def add(bname, head, tail, parent=None, connect=False):
        b = eb.new(bname)
        b.head = Vector(head)
        b.tail = Vector(tail)
        if parent:
            b.parent = eb[parent]
            b.use_connect = connect
        return b

    hip_z = 0.92 * s
    waist_z = 1.07 * s
    chest_z = 1.40 * s
    neck_z = 1.49 * s
    head_base_z = 1.54 * s
    head_top_z = 1.76 * s
    sh_x = 0.19 * s
    hip_x = 0.095 * s
    knee_z = 0.49 * s
    ankle_z = 0.08 * s
    elbow_x = (sh_x + arm_spread_x) * 0.52
    elbow_z = (chest_z + wrist_z) * 0.52

    add("root", (0, 0, 0), (0, -0.22 * s, 0))
    add("hips", (0, 0, hip_z), (0, 0, waist_z), "root")
    add("spine", (0, 0, waist_z), (0, 0, chest_z), "hips", True)
    add("neck", (0, 0, chest_z), (0, 0, head_base_z), "spine", True)
    add("head", (0, 0, head_base_z), (0, 0, head_top_z), "neck", True)

    for side, sx in (("R", -1.0), ("L", 1.0)):
        add(f"upper_arm_{side}", (sx * sh_x, 0.0, chest_z), (sx * elbow_x, 0.0, elbow_z), "spine")
        add(f"forearm_{side}", (sx * elbow_x, 0.0, elbow_z), (sx * arm_spread_x, -0.02 * s, wrist_z), f"upper_arm_{side}", True)
        add(f"hand_{side}", (sx * arm_spread_x, -0.02 * s, wrist_z), (sx * (arm_spread_x + 0.02 * s), -0.03 * s, hand_end_z), f"forearm_{side}", True)
        add(f"thigh_{side}", (sx * hip_x, 0.0, hip_z), (sx * hip_x, 0.0, knee_z), "hips")
        add(f"shin_{side}", (sx * hip_x, 0.0, knee_z), (sx * hip_x, 0.0, ankle_z), f"thigh_{side}", True)
        add(f"foot_{side}", (sx * hip_x, 0.0, ankle_z), (sx * hip_x, -0.16 * s, 0.02 * s), f"shin_{side}", True)

    bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


def _bind_meshes_auto(meshes, arm_obj):
    """Bind meshes to armature with automatic heat weights (with envelope fallback)."""
    bpy.ops.object.select_all(action="DESELECT")
    for m in meshes:
        if m.type == "MESH":
            m.select_set(True)
    arm_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    try:
        bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    except Exception:
        bpy.ops.object.parent_set(type="ARMATURE_ENVELOPE")
    # Verify skinning actually created vertex weights; fallback to envelope if empty
    for m in meshes:
        if m.type == "MESH" and len(m.vertex_groups) == 0:
            bpy.ops.object.select_all(action="DESELECT")
            m.select_set(True)
            arm_obj.select_set(True)
            bpy.context.view_layer.objects.active = arm_obj
            bpy.ops.object.parent_set(type="ARMATURE_ENVELOPE")
    bpy.ops.object.select_all(action="DESELECT")


def _transfer_weights(source_obj, target_obj):
    """Copy exact vertex-group weights from source body to clothing mesh so they deform identically."""
    for vg in list(target_obj.vertex_groups):
        target_obj.vertex_groups.remove(vg)
    for vg in source_obj.vertex_groups:
        target_obj.vertex_groups.new(name=vg.name)

    dt = target_obj.modifiers.new("WeightTransfer", "DATA_TRANSFER")
    dt.object = source_obj
    dt.use_vert_data = True
    dt.data_types_verts = {"VGROUP_WEIGHTS"}
    dt.vert_mapping = "POLYINTERP_NEAREST"
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action="DESELECT")
    target_obj.select_set(True)
    bpy.context.view_layer.objects.active = target_obj
    try:
        bpy.ops.object.datalayout_transfer(modifier=dt.name)
    except Exception:
        pass
    try:
        bpy.ops.object.modifier_apply(modifier=dt.name)
    except Exception:
        target_obj.modifiers.remove(dt)
    bpy.ops.object.select_all(action="DESELECT")


def _extract_clothing_shell(body_obj, name: str, z_min: float, z_max: float, x_abs_max: float, col, mat, offset: float = 0.012):
    """Duplicate a slice of the real body mesh and solidify slightly to create fitted athletic clothing."""
    dup = body_obj.copy()
    dup.data = body_obj.data.copy()
    dup.name = name
    dup.data.materials.clear()
    dup.data.materials.append(mat)
    _link(dup, col)

    bm = bmesh.new()
    bm.from_mesh(dup.data)
    mw = dup.matrix_world
    to_del = []
    for f in bm.faces:
        c = mw @ f.calc_center_median()
        if not (z_min <= c.z <= z_max and abs(c.x) <= x_abs_max):
            to_del.append(f)
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for v in bm.verts:
        v.co += v.normal * offset
    bm.to_mesh(dup.data)
    bm.free()
    for p in dup.data.polygons:
        p.use_smooth = True
    dup.data.update()
    return dup


def _build_fitted_shoes(body_obj, col, mat):
    """Create fitted running shoes directly from the actual left/right foot bounds of Body_3."""
    shoes = []
    mw = body_obj.matrix_world
    for side, sign in (("R", -1.0), ("L", 1.0)):
        pts = [mw @ v.co for v in body_obj.data.vertices if (mw @ v.co).z <= 0.105 and ((mw @ v.co).x * sign) > 0.02]
        if not pts:
            continue
        min_x = min(p.x for p in pts) - 0.012
        max_x = max(p.x for p in pts) + 0.012
        min_y = min(p.y for p in pts) - 0.016
        max_y = max(p.y for p in pts) + 0.014
        min_z = 0.0
        max_z = max(p.z for p in pts) + 0.018
        cx = (min_x + max_x) * 0.5
        cy = (min_y + max_y) * 0.5
        cz = (min_z + max_z) * 0.5
        sx = max(0.08, max_x - min_x)
        sy = max(0.20, max_y - min_y)
        sz = max(0.075, max_z - min_z)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((sx, sy, sz, 1.0)))
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.018, segments=2, affect="EDGES", clamp_overlap=True)
        bmesh.ops.translate(bm, verts=bm.verts, vec=Vector((cx, cy, cz)))
        shoe = _mesh_obj(f"Guide_Shoe_{side}", bm, col, mat, smooth=True)
        shoes.append(shoe)
    return shoes


# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------

def _build_environment(root_col):
    env_col = _col("Environment", root_col)
    m_track = _mat("TrackRed", (0.64, 0.21, 0.16), roughness=0.82)
    m_line = _mat("TrackLineWhite", (0.94, 0.94, 0.92), roughness=0.65)
    m_grass = _mat("InfieldGrass", (0.18, 0.42, 0.16), roughness=0.92)
    m_conc = _mat("ConcreteGrey", (0.58, 0.59, 0.60), roughness=0.85)
    m_metal = _mat("BarrierMetal", (0.76, 0.78, 0.80), roughness=0.35, metallic=0.7)
    m_blue = _mat("BleacherBlue", (0.16, 0.36, 0.68), roughness=0.58)
    m_banner = _mat("FinishBanner", (0.10, 0.30, 0.65), roughness=0.45)

    _mesh_obj("TrackSurface", _bm_box((14.0, 0.0, -0.05), (44.0, 7.6, 0.1)), env_col, m_track, smooth=False)
    for li in range(7):
        y = -3.6 + li * 1.2
        _mesh_obj(f"LaneLine_{li}", _bm_box((14.0, y, 0.004), (44.0, 0.06, 0.008)), env_col, m_line, smooth=False)
    _mesh_obj("StartLine", _bm_box((0.0, 0.0, 0.005), (0.14, 7.2, 0.009)), env_col, m_line, smooth=False)
    _mesh_obj("FinishLine", _bm_box((24.0, 0.0, 0.005), (0.18, 7.2, 0.009)), env_col, m_line, smooth=False)
    _mesh_obj("GrassSouth", _bm_box((14.0, -14.0, -0.07), (56.0, 20.5, 0.12)), env_col, m_grass, smooth=False)
    _mesh_obj("GrassNorth", _bm_box((14.0, 14.0, -0.07), (56.0, 20.5, 0.12)), env_col, m_grass, smooth=False)
    _mesh_obj("SpectatorApron", _bm_box((14.0, 6.2, -0.03), (44.0, 4.8, 0.06)), env_col, m_conc, smooth=False)
    _mesh_obj("BarrierTopRail", _bm_box((14.0, 3.95, 0.96), (40.0, 0.06, 0.06)), env_col, m_metal)
    for px in range(-4, 34, 4):
        _mesh_obj(f"BarrierPost_{px}", _bm_box((float(px), 3.95, 0.48), (0.06, 0.06, 0.96)), env_col, m_metal)
    for tier in range(3):
        by = 5.4 + tier * 0.95
        bz = 0.25 + tier * 0.45
        _mesh_obj(f"BleacherStep_{tier}", _bm_box((14.0, by, bz), (26.0, 0.92, 0.45)), env_col, m_conc, smooth=False)
        _mesh_obj(f"BleacherSeat_{tier}", _bm_box((14.0, by - 0.12, bz + 0.26), (25.6, 0.48, 0.08)), env_col, m_blue, smooth=False)
    for sy in (-3.85, 3.85):
        _mesh_obj(f"FinishPost_{'L' if sy > 0 else 'R'}", _bm_capsule((24.0, sy, 0.0), (24.0, sy, 3.2), 0.08, 0.07, 12), env_col, m_metal)
    _mesh_obj("FinishOverhead", _bm_box((24.0, 0.0, 3.1), (0.18, 7.8, 0.42)), env_col, m_banner, smooth=False)

    tape = _mesh_obj("FinishTape", _bm_box((24.0, 0.6, 0.88), (0.03, 2.5, 0.065)), env_col, m_line, smooth=False)
    tape.keyframe_insert(data_path="scale", frame=1)
    tape.keyframe_insert(data_path="scale", frame=748)
    tape.scale = Vector((1.0, 0.01, 0.01))
    tape.keyframe_insert(data_path="scale", frame=756)

    # Import realistic_Tree .blend Fir Tree (with Geometry Nodes!) and place behind bleachers
    tree_col = _col("RealisticTrees", env_col)
    tree_objs = _append_objects(
        ASSETS / "realistic_Tree .blend",
        predicate=lambda n: n == "Fir Tree",
        target_col=tree_col,
    )
    # Give Fir Tree materials crisp Workbench diffuse_color so needles render lush green
    for mat in bpy.data.materials:
        ml = mat.name.lower()
        if "twig" in ml or "needle" in ml or "leaf" in ml or "pine" in ml or "fir" in ml:
            mat.diffuse_color = (0.14, 0.34, 0.14, 1.0)
        elif "bark" in ml or "trunk" in ml or "wood" in ml:
            mat.diffuse_color = (0.28, 0.18, 0.11, 1.0)
    if tree_objs:
        base_tree = tree_objs[0]
        base_tree.location = Vector((-4.5, 11.2, 0.0))
        base_tree.scale = Vector((1.1, 1.1, 1.1))
        for ti, (tx, ty, sc) in enumerate([
            (3.5, 11.5, 1.0),
            (11.5, 11.8, 1.15),
            (19.5, 11.2, 1.05),
            (28.0, 11.6, 1.1),
        ]):
            inst = base_tree.copy()
            inst.data = base_tree.data
            inst.location = Vector((tx, ty, 0.0))
            inst.rotation_euler = Euler((0.0, 0.0, ti * 1.1), "XYZ")
            inst.scale = Vector((sc, sc, sc))
            _link(inst, tree_col)


# ---------------------------------------------------------------------------
# Import & Rig Supplied Characters
# ---------------------------------------------------------------------------

def _import_and_rig_balthazar(char_col):
    loaded = _append_objects(ASSETS / "kid_detailed.blend", target_col=char_col)
    meshes = [o for o in loaded if o.type == "MESH"]
    bpy.context.view_layer.update()
    bmin, bmax = _world_bounds(meshes)
    cx = (bmin.x + bmax.x) * 0.5
    cy = (bmin.y + bmax.y) * 0.5
    # Recenter to (0, 0, 0) standing on Z=0
    for m in meshes:
        m.location.x -= cx
        m.location.y -= cy
        m.location.z -= bmin.z
        bpy.context.view_layer.objects.active = m
        m.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.select_all(action="DESELECT")

    # Tint shirt blue & body warm stylized skin tone for crisp Workbench color readability
    for m in meshes:
        for mat in m.data.materials:
            if not mat:
                continue
            if "Shirt" in mat.name:
                _tint_material(mat, (0.08, 0.36, 0.88))
            else:
                _tint_material(mat, (0.86, 0.66, 0.52))

    bpy.context.view_layer.update()
    bmin2, bmax2 = _world_bounds(meshes)
    h = bmax2.z - bmin2.z
    arm = _create_humanoid_armature(
        "Balthazar_Detailed", char_col,
        height=h,
        arm_spread_x=0.22,
        wrist_z=0.58,
        hand_end_z=0.49,
        engine_id="short_balthazar",
    )
    # Bind body first, then transfer weights directly to shirt so arms never pierce shirt
    body_meshes = [m for m in meshes if "Shirt" not in m.name]
    shirt_meshes = [m for m in meshes if "Shirt" in m.name]
    _bind_meshes_auto(body_meshes, arm)
    if shirt_meshes:
        _bind_meshes_auto(shirt_meshes, arm)
        if body_meshes:
            for sh in shirt_meshes:
                _transfer_weights(body_meshes[0], sh)
    return arm


def _import_and_rig_guide(char_col):
    loaded = _append_objects(
        ASSETS / "white_Male_no_cloths.blend",
        predicate=lambda n: n != "eyeR_2",  # skip duplicate stray eye mesh
        target_col=char_col,
    )
    meshes = [o for o in loaded if o.type == "MESH"]
    bpy.context.view_layer.update()

    # Clear parents while keeping world transforms, scale uniformly to 1.78m, ground at Z=0
    bmin, bmax = _world_bounds(meshes)
    cur_h = bmax.z - bmin.z
    sf = 1.78 / cur_h
    cx = (bmin.x + bmax.x) * 0.5
    cy = (bmin.y + bmax.y) * 0.5

    for m in meshes:
        mw = m.matrix_world.copy()
        m.parent = None
        m.matrix_world = mw
    # Remove any imported empties
    for o in loaded:
        if o.type == "EMPTY":
            bpy.data.objects.remove(o, do_unlink=True)

    for m in meshes:
        m.location.x = (m.location.x - cx) * sf
        m.location.y = (m.location.y - cy) * sf
        m.location.z = (m.location.z - bmin.z) * sf
        m.scale = m.scale * sf
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action="DESELECT")
    for m in meshes:
        m.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.select_all(action="DESELECT")

    # Tint body/hair/eyebrows nicely
    body_obj = None
    for m in meshes:
        if m.name.startswith("Body_3"):
            body_obj = m
        for mat in m.data.materials:
            if not mat:
                continue
            if "Hair" in mat.name:
                _tint_material(mat, (0.10, 0.08, 0.07))
            elif "Body" in mat.name:
                _tint_material(mat, (0.87, 0.65, 0.50))

    # Fit athletic running singlet (orange) & maroon running shorts directly onto Body_3!
    extra_clothes = []
    if body_obj is not None:
        m_singlet = _mat("Guide_OrangeSinglet", (0.95, 0.42, 0.09), roughness=0.58)
        m_shorts = _mat("Guide_MaroonShorts", (0.42, 0.12, 0.14), roughness=0.68)
        m_shoe = _mat("Guide_RedSneaker", (0.86, 0.15, 0.17), roughness=0.45)
        singlet = _extract_clothing_shell(body_obj, "Guide_Singlet", 0.99, 1.48, 0.25, char_col, m_singlet, offset=0.012)
        shorts = _extract_clothing_shell(body_obj, "Guide_Shorts", 0.66, 1.03, 0.24, char_col, m_shorts, offset=0.014)
        extra_clothes.extend([singlet, shorts])
        extra_clothes.extend(_build_fitted_shoes(body_obj, char_col, m_shoe))

    all_meshes = meshes + extra_clothes
    bpy.context.view_layer.update()
    # Guide is in A-pose with wide arm span; measure wrist/hand roughly from scaled proportions
    arm = _create_humanoid_armature(
        "GuideRunner_Detailed", char_col,
        height=1.78,
        arm_spread_x=0.49,
        wrist_z=0.92,
        hand_end_z=0.80,
        engine_id="short_guide",
    )
    _bind_meshes_auto(meshes, arm)
    if extra_clothes:
        _bind_meshes_auto(extra_clothes, arm)
        if body_obj is not None:
            for ec in extra_clothes:
                _transfer_weights(body_obj, ec)
    return arm


def _import_crowd_spectators(spec_col):
    """Import pre-rigged Andre, Anna, Anthony (keeping clean _hd version only) and animate cheering."""
    configs = [
        ("Crowd_character 1.blend", "andre_hd", (4.5, 5.2, 0.45), (0.20, 0.42, 0.72)),
        ("Crowd_character_2.blend", "anna_hd", (9.2, 5.2, 0.45), (0.86, 0.34, 0.44)),
        ("Crowd_character 3.blend", "anthony_hd", (14.5, 5.2, 0.45), (0.28, 0.66, 0.48)),
        ("Crowd_character 1.blend", "andre_hd", (20.2, 5.2, 0.45), (0.92, 0.68, 0.22)),
        ("Crowd_character_2.blend", "anna_hd", (24.6, 5.2, 0.45), (0.48, 0.34, 0.72)),
    ]
    for idx, (fname, arm_prefix, loc, tint_rgb) in enumerate(configs):
        loaded = _append_objects(
            ASSETS / fname,
            predicate=lambda n, ap=arm_prefix: n.startswith(ap),
            target_col=spec_col,
        )
        arm = next((o for o in loaded if o.type == "ARMATURE"), None)
        if arm is None:
            continue
        arm.location = Vector(loc)
        arm.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        for o in loaded:
            if o.type == "MESH":
                for mat in o.data.materials:
                    _tint_material(mat, tint_rgb)
        # Animate existing Reallusion arm bones cheering!
        l_arm = arm.pose.bones.get("Population_Base_L_Upperarm")
        r_arm = arm.pose.bones.get("Population_Base_R_Upperarm")
        for b, sx in ((l_arm, 1.0), (r_arm, -1.0)):
            if b is None:
                continue
            b.rotation_mode = "XYZ"
            for fr in range(1, 1021, 24):
                ang = (52.0 if (fr // 24 + idx) % 2 == 0 else 12.0)
                b.rotation_euler = Euler((math.radians(-ang * 0.8), 0.0, math.radians(sx * ang * 0.4)), "XYZ")
                b.keyframe_insert(data_path="rotation_euler", frame=fr)


# ---------------------------------------------------------------------------
# Tether, Animation Choreography & Cameras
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


def _neutral():
    return {
        b: {"rot": (0.0, 0.0, 0.0)}
        for b in [
            "hips", "spine", "head",
            "upper_arm_L", "forearm_L", "upper_arm_R", "forearm_R",
            "thigh_L", "shin_L", "foot_L", "thigh_R", "shin_R", "foot_R",
        ]
    }


def _run_pose(phase: float, tether_side: str, is_child: bool):
    s = math.sin(phase)
    c = math.cos(phase)
    stride = 36.0 if is_child else 34.0
    l_thigh = s * stride
    r_thigh = -s * stride
    l_knee = -max(0.0, -c * 52.0 + 14.0)
    r_knee = -max(0.0, c * 52.0 + 14.0)
    bounce = abs(math.sin(phase)) * (0.04 if is_child else 0.05) - 0.015

    bones = {
        "hips": {"loc": (0.0, bounce, 0.0), "rot": (0.0, 0.0, -s * 5.0)},
        "spine": {"rot": (10.0 if is_child else 8.0, 0.0, s * 7.0)},
        "head": {"rot": (-5.0, 0.0, -s * 3.0)},
        "thigh_L": {"rot": (l_thigh, 0.0, 0.0)},
        "shin_L": {"rot": (l_knee, 0.0, 0.0)},
        "foot_L": {"rot": (-l_thigh * 0.2, 0.0, 0.0)},
        "thigh_R": {"rot": (r_thigh, 0.0, 0.0)},
        "shin_R": {"rot": (r_knee, 0.0, 0.0)},
        "foot_R": {"rot": (-r_thigh * 0.2, 0.0, 0.0)},
        "upper_arm_L": {"rot": (r_thigh * 0.85, 0.0, 0.0)},
        "forearm_L": {"rot": (-48.0, 0.0, 0.0)},
        "upper_arm_R": {"rot": (l_thigh * 0.85, 0.0, 0.0)},
        "forearm_R": {"rot": (-48.0, 0.0, 0.0)},
    }
    if tether_side == "L":
        bones["upper_arm_L"] = {"rot": (-28.0 + r_thigh * 0.2, 0.0, -12.0)}
        bones["forearm_L"] = {"rot": (-32.0, 0.0, 0.0)}
    else:
        bones["upper_arm_R"] = {"rot": (-26.0 + l_thigh * 0.2, 0.0, 12.0)}
        bones["forearm_R"] = {"rot": (-32.0, 0.0, 0.0)}
    return bones


def _bake_tether(root_col, boy, guide, f_start=1, f_end=1020, step=2):
    p_col = _col("Props", root_col)
    m_tether = _mat("TetherYellow", (0.98, 0.72, 0.08), roughness=0.45)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=10, radius1=0.016, radius2=0.016, depth=1.0)
    tether = _mesh_obj("GuideTether", bm, p_col, m_tether, engine_id="short_tether")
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


def _animate(boy, guide):
    boy_y, guide_y = 0.22, 1.12
    _kf_pose(boy, 1, loc=(-2.8, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())
    for fr in range(15, 110, 8):
        x = -2.8 + ((fr - 1) / 105.0) * 2.8
        _kf_pose(boy, fr, loc=(x, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_run_pose(fr * 0.32, "L", True))
    _kf_pose(boy, 120, loc=(0.0, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())

    _kf_pose(guide, 1, loc=(-2.2, guide_y + 0.8, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())
    _kf_pose(guide, 180, loc=(-2.2, guide_y + 0.8, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())
    _kf_pose(guide, 240, loc=(-0.1, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())

    prep_b = _neutral()
    prep_b["spine"] = {"rot": (10.0, 0.0, 0.0)}
    prep_b["upper_arm_L"] = {"rot": (-34.0, 0.0, -14.0)}
    prep_g = _neutral()
    prep_g["spine"] = {"rot": (8.0, 0.0, 0.0)}
    prep_g["upper_arm_R"] = {"rot": (-30.0, 0.0, 14.0)}
    _kf_pose(boy, 290, loc=(0.0, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=prep_b)
    _kf_pose(guide, 290, loc=(0.0, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=prep_g)
    _kf_pose(boy, 345, loc=(0.0, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=prep_b)
    _kf_pose(guide, 345, loc=(0.0, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=prep_g)

    run_start, run_end = 346, 755
    for fr in range(run_start, run_end + 1, 6):
        u = (fr - run_start) / (run_end - run_start)
        ease = (u ** 1.35) if u < 0.25 else (0.25 ** 1.35 + (u - 0.25) * 1.12)
        ease = min(1.0, ease / (0.25 ** 1.35 + 0.75 * 1.12))
        x = ease * 24.0
        phase = (fr - run_start) * 0.42
        _kf_pose(boy, fr, loc=(x, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_run_pose(phase, "L", True))
        _kf_pose(guide, fr, loc=(x, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=_run_pose(phase + 0.15, "R", False))

    _kf_pose(boy, 815, loc=(25.8, 0.30, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())
    _kf_pose(guide, 815, loc=(26.55, 0.65, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())

    # Celebration: side-by-side facing camera (-Y); inner hands hold tether cleanly in the open!
    celeb_b = _neutral()
    celeb_b["spine"] = {"rot": (-4.0, 0.0, 0.0)}
    celeb_b["upper_arm_L"] = {"rot": (-18.0, 0.0, -10.0)}
    celeb_b["forearm_L"] = {"rot": (-20.0, 0.0, 0.0)}
    celeb_b["upper_arm_R"] = {"rot": (0.0, 0.0, 138.0)}
    congrats_g = _neutral()
    congrats_g["head"] = {"rot": (4.0, 0.0, 16.0)}
    congrats_g["upper_arm_L"] = {"rot": (0.0, 0.0, -128.0)}
    congrats_g["upper_arm_R"] = {"rot": (-18.0, 0.0, 10.0)}
    congrats_g["forearm_R"] = {"rot": (-18.0, 0.0, 0.0)}

    _kf_pose(boy, 875, loc=(25.75, 0.30, 0.0), rot_deg=(0, 0, 12.0), bones=celeb_b)
    _kf_pose(guide, 875, loc=(26.65, 0.65, 0.0), rot_deg=(0, 0, -18.0), bones=congrats_g)
    _kf_pose(boy, 1020, loc=(25.75, 0.30, 0.0), rot_deg=(0, 0, 6.0), bones=celeb_b)
    _kf_pose(guide, 1020, loc=(26.65, 0.65, 0.0), rot_deg=(0, 0, -22.0), bones=congrats_g)


def _setup_cameras(root_col):
    cam_col = _col("Cameras", root_col)
    scene = bpy.context.scene
    cuts = [
        (1, "Cam_S1_WideStart", 28.0, (4.8, -5.8, 1.15), (-0.4, 0.5, 0.85), (3.4, -4.4, 1.05), (0.0, 0.35, 0.90), 120),
        (121, "Cam_S2_Face", 48.0, (1.5, -1.75, 1.18), (0.0, 0.22, 1.08), (1.25, -1.45, 1.16), (0.0, 0.22, 1.08), 190),
        (191, "Cam_S2_Shoes", 42.0, (0.95, -1.55, 0.30), (0.0, 0.22, 0.14), (0.75, -1.35, 0.25), (0.0, 0.22, 0.14), 240),
        (241, "Cam_S2_TetherPrep", 38.0, (2.0, -2.1, 0.92), (0.0, 0.68, 0.78), (1.7, -1.85, 0.88), (0.0, 0.68, 0.78), 330),
        (331, "Cam_S3_StartRun", 32.0, (2.2, -4.5, 1.15), (0.6, 0.65, 0.92), (8.2, -4.5, 1.15), (7.6, 0.65, 0.92), 510),
        (511, "Cam_S4_TrackSide", 34.0, (8.8, -4.7, 1.12), (8.2, 0.65, 0.95), (17.6, -4.7, 1.12), (16.8, 0.65, 0.95), 640),
        (641, "Cam_S4_TrackFront34", 34.0, (22.5, -3.6, 1.15), (17.0, 0.65, 0.95), (27.8, -3.3, 1.12), (24.0, 0.65, 0.95), 750),
        (751, "Cam_S5_Finish", 34.0, (28.8, -4.0, 1.35), (26.2, 0.48, 1.02), (27.6, -3.4, 1.25), (26.2, 0.48, 1.05), 880),
        (881, "Cam_S5_HeroClose", 38.0, (26.2, -3.2, 1.20), (26.2, 0.45, 1.06), (26.2, -2.55, 1.18), (26.2, 0.45, 1.08), 1020),
    ]
    first = None
    for idx, (fs, cname, lens, p0, t0, p1, t1, fe) in enumerate(cuts):
        cd = bpy.data.cameras.new(cname)
        cd.lens = lens
        cd.clip_end = 150.0
        co = bpy.data.objects.new(cname, cd)
        co.rotation_mode = "XYZ"
        _link(co, cam_col)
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
    # Clear default scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        bpy.data.meshes.remove(m, do_unlink=True)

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
    world.color = (0.48, 0.70, 0.94)

    root_col = _col("TheRecordsShort_Detailed")
    _build_environment(root_col)
    char_col = _col("Characters", root_col)
    boy = _import_and_rig_balthazar(char_col)
    guide = _import_and_rig_guide(char_col)
    spec_col = _col("Spectators", root_col)
    _import_crowd_spectators(spec_col)

    _animate(boy, guide)
    _bake_tether(root_col, boy, guide, 1, 1020, step=2)
    _setup_cameras(root_col)

    if VO_PATH.exists():
        if not scene.sequence_editor:
            scene.sequence_editor_create()
        strips = getattr(scene.sequence_editor, "strips", None) or getattr(scene.sequence_editor, "sequences", None)
        if strips is not None:
            strips.new_sound(name="VoiceOver", filepath=str(VO_PATH.resolve()), channel=1, frame_start=1)

    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_OUT.resolve()))
    print("SAVED_DETAILED_BLEND:", BLEND_OUT)


if __name__ == "__main__":
    main()
