"""Refined asset-based 3D short builder: 'The Records That Didn't Exist'.

Implements:
- Cleanly fitted athletic clothing (smooth quad-grid shrinkwrapped + solidified
  singlet/shorts, zero jagged cut edges) and natural fade hairline on
  white_Male_no_cloths.blend.
- Consistent bone roll alignment (local +Z forward = -Y) on both rigs so
  sagittal flexion/extension is clean and symmetric.
- Reusable 24-frame biomechanical Human Running Cycle Actions at 30 FPS
  (Contact -> Loading -> Push-off -> Swing -> Flight -> Contact) with
  opposite arm/leg swing, elbow flexion, pelvis/torso counter-rotation,
  head stabilization, and deterministic stance foot-ground contact.
"""

from __future__ import annotations

import math
from pathlib import Path

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector
from mathutils.kdtree import KDTree

ROOT = Path(r"c:\Users\Brook\Desktop\EDITING\3d automation")
ASSETS = ROOT / "assets"
VO_PATH = Path(r"C:\Users\Brook\.gemini\antigravity\brain\8768a29f-1980-48dc-9236-e4d694f0fd5f\.user_uploaded\uploaded_media_1797751048548.wav")
OUT_DIR = ROOT / "build_output" / "the_records_short_assets"
BLEND_OUT = OUT_DIR / "the_records_short_refined.blend"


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
    rgba = (float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0)
    m.diffuse_color = rgba
    if m.node_tree:
        bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            bsdf.inputs["Base Color"].default_value = rgba
            bsdf.inputs["Roughness"].default_value = float(roughness)
            bsdf.inputs["Metallic"].default_value = float(metallic)
    return m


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


def _bind_meshes_auto(meshes, arm_obj):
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
    for m in meshes:
        if m.type == "MESH" and len(m.vertex_groups) == 0:
            bpy.ops.object.select_all(action="DESELECT")
            m.select_set(True)
            arm_obj.select_set(True)
            bpy.context.view_layer.objects.active = arm_obj
            bpy.ops.object.parent_set(type="ARMATURE_ENVELOPE")
    bpy.ops.object.select_all(action="DESELECT")


def _copy_weights_kdtree(source_obj, target_obj, allowed_bones: set[str] | None = None):
    for vg in list(target_obj.vertex_groups):
        target_obj.vertex_groups.remove(vg)

    src_verts = source_obj.data.vertices
    kd = KDTree(len(src_verts))
    mw_s = source_obj.matrix_world
    for i, v in enumerate(src_verts):
        kd.insert(mw_s @ v.co, i)
    kd.balance()

    src_groups = {vg.index: vg.name for vg in source_obj.vertex_groups}
    dst_groups = {}
    mw_t = target_obj.matrix_world
    for tv in target_obj.data.vertices:
        _, idx, _ = kd.find(mw_t @ tv.co)
        for g in src_verts[idx].groups:
            bname = src_groups.get(g.group)
            if not bname or (allowed_bones is not None and bname not in allowed_bones):
                continue
            if bname not in dst_groups:
                dst_groups[bname] = target_obj.vertex_groups.new(name=bname)
            dst_groups[bname].add([tv.index], g.weight, "REPLACE")


def _create_armature_from_points(name: str, col, pts: dict[str, Vector], engine_id: str):
    """Create a 17-bone humanoid armature with consistent local +Z forward (-Y) roll."""
    arm_data = bpy.data.armatures.new(f"{name}_Rig")
    arm_obj = bpy.data.objects.new(name, arm_data)
    arm_obj["engine_id"] = engine_id
    arm_obj.rotation_mode = "XYZ"
    _link(arm_obj, col)

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    fwd = Vector((0.0, -1.0, 0.0))

    def add(bname, head, tail, parent=None, connect=False):
        b = eb.new(bname)
        b.head = Vector(head)
        b.tail = Vector(tail)
        b.align_roll(fwd)
        if parent:
            b.parent = eb[parent]
            b.use_connect = connect
        return b

    add("root", (0, 0, 0), (0, -0.20, 0))
    add("hips", pts["hips"], pts["waist"], "root")
    add("spine", pts["waist"], pts["chest"], "hips", True)
    add("neck", pts["chest"], pts["head_base"], "spine", True)
    add("head", pts["head_base"], pts["head_top"], "neck", True)

    for s in ("R", "L"):
        add(f"upper_arm_{s}", pts[f"shoulder_{s}"], pts[f"elbow_{s}"], "spine")
        add(f"forearm_{s}", pts[f"elbow_{s}"], pts[f"wrist_{s}"], f"upper_arm_{s}", True)
        add(f"hand_{s}", pts[f"wrist_{s}"], pts[f"hand_end_{s}"], f"forearm_{s}", True)
        add(f"thigh_{s}", pts[f"hip_{s}"], pts[f"knee_{s}"], "hips")
        add(f"shin_{s}", pts[f"knee_{s}"], pts[f"ankle_{s}"], f"thigh_{s}", True)
        add(f"foot_{s}", pts[f"ankle_{s}"], pts[f"toe_{s}"], f"shin_{s}", True)

    bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


# ---------------------------------------------------------------------------
# 1. Balthazar (kid_detailed.blend)
# ---------------------------------------------------------------------------

def _import_and_refine_balthazar(char_col):
    loaded = _append_objects(ASSETS / "kid_detailed.blend", target_col=char_col)
    meshes = [o for o in loaded if o.type == "MESH"]
    bpy.context.view_layer.update()
    bmin, bmax = _world_bounds(meshes)
    cx = (bmin.x + bmax.x) * 0.5
    cy = (bmin.y + bmax.y) * 0.5
    for m in meshes:
        m.location.x -= cx
        m.location.y -= cy
        m.location.z -= bmin.z
        bpy.context.view_layer.objects.active = m
        m.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.select_all(action="DESELECT")

    body_m = next(m for m in meshes if "Shirt" not in m.name)
    shirt_m = next(m for m in meshes if "Shirt" in m.name)

    bm_sh = bmesh.new()
    bm_sh.from_mesh(shirt_m.data)
    bmesh.ops.recalc_face_normals(bm_sh, faces=bm_sh.faces)
    for v in bm_sh.verts:
        v.co += v.normal * 0.0045
    bm_sh.to_mesh(shirt_m.data)
    bm_sh.free()
    shirt_m.data.update()

    m_skin = _mat("Kid_Skin", (0.88, 0.68, 0.53), roughness=0.55)
    m_hair = _mat("Kid_Hair", (0.28, 0.14, 0.06), roughness=0.72)
    m_pants = _mat("Kid_Trousers", (0.18, 0.28, 0.45), roughness=0.78)
    m_shoes = _mat("Kid_Trainers", (0.90, 0.16, 0.18), roughness=0.45)
    m_sole = _mat("Kid_Sole", (0.95, 0.95, 0.95), roughness=0.55)
    m_shirt = _mat("Kid_BlueShirt", (0.08, 0.38, 0.90), roughness=0.62)

    shirt_m.data.materials.clear()
    shirt_m.data.materials.append(m_shirt)

    body_m.data.materials.clear()
    for mat in (m_sole, m_shoes, m_pants, m_skin, m_hair):
        body_m.data.materials.append(mat)
    mw_b = body_m.matrix_world
    for poly in body_m.data.polygons:
        c = mw_b @ poly.center
        if c.z <= 0.032:
            poly.material_index = 0
        elif c.z <= 0.125:
            poly.material_index = 1
        elif c.z <= 0.72 and not (c.x < -0.145 and c.z >= 0.54):
            poly.material_index = 2
        elif c.z >= 1.245 or (c.z >= 1.185 and c.y > 0.015):
            poly.material_index = 4
        else:
            poly.material_index = 3

    pts = {
        "hips": Vector((0.0, -0.01, 0.67)),
        "waist": Vector((0.0, -0.02, 0.79)),
        "chest": Vector((0.0, -0.03, 1.02)),
        "head_base": Vector((0.0, -0.03, 1.11)),
        "head_top": Vector((0.0, -0.03, 1.33)),
        "shoulder_R": Vector((-0.14, -0.02, 1.01)),
        "elbow_R": Vector((-0.17, 0.03, 0.85)),
        "wrist_R": Vector((-0.19, 0.05, 0.68)),
        "hand_end_R": Vector((-0.20, 0.05, 0.60)),
        "shoulder_L": Vector((0.14, -0.03, 1.01)),
        "elbow_L": Vector((0.17, -0.08, 0.85)),
        "wrist_L": Vector((0.15, -0.17, 0.84)),
        "hand_end_L": Vector((0.14, -0.21, 0.83)),
        "hip_R": Vector((-0.075, -0.01, 0.66)),
        "knee_R": Vector((-0.075, -0.04, 0.37)),
        "ankle_R": Vector((-0.075, -0.01, 0.08)),
        "toe_R": Vector((-0.075, -0.14, 0.02)),
        "hip_L": Vector((0.075, 0.01, 0.66)),
        "knee_L": Vector((0.075, 0.06, 0.37)),
        "ankle_L": Vector((0.075, 0.14, 0.09)),
        "toe_L": Vector((0.075, 0.01, 0.02)),
    }
    arm = _create_armature_from_points("Balthazar_Refined", char_col, pts, "short_balthazar")
    _bind_meshes_auto([body_m], arm)
    shirt_m.parent = arm
    shirt_m.matrix_parent_inverse = Matrix.Identity(4)
    mod_sh = shirt_m.modifiers.new("Armature", "ARMATURE")
    mod_sh.object = arm
    _copy_weights_kdtree(
        body_m,
        shirt_m,
        allowed_bones={"hips", "spine", "neck", "upper_arm_L", "forearm_L", "upper_arm_R", "forearm_R"},
    )
    return arm, body_m


# ---------------------------------------------------------------------------
# 2. Guide Runner (white_Male_no_cloths.blend) — Smooth Fitted Clothes & Hair
# ---------------------------------------------------------------------------

def _build_smooth_running_clothes(body_obj, col, m_singlet, m_shorts):
    """Build smooth, cleanly hemmed T-shirt/singlet & shorts from quad grids shrinkwrapped to Body_3."""
    # Shrink covered torso/pelvis/thigh vertices of Body_3 inward by 15mm so skin NEVER pokes through clothes
    bm_inner = bmesh.new()
    bm_inner.from_mesh(body_obj.data)
    bmesh.ops.recalc_face_normals(bm_inner, faces=bm_inner.faces)
    for v in bm_inner.verts:
        p = body_obj.matrix_world @ v.co
        if (1.03 <= p.z <= 1.43 and abs(p.x) <= 0.23) or (0.70 <= p.z <= 1.02 and abs(p.x) <= 0.23):
            v.co -= v.normal * 0.015
    bm_inner.to_mesh(body_obj.data)
    bm_inner.free()
    body_obj.data.update()

    def bake_shrinkwrapped(bm, name, mat, offset: float, thick: float = 0.005):
        obj = _mesh_obj(name, bm, col, mat, smooth=True)
        sub = obj.modifiers.new("Subd", "SUBSURF")
        sub.levels = 1
        sub.render_levels = 1
        sw = obj.modifiers.new("Wrap", "SHRINKWRAP")
        sw.target = body_obj
        sw.wrap_method = "NEAREST_SURFACEPOINT"
        sw.offset = offset
        csm = obj.modifiers.new("CSmooth", "CORRECTIVE_SMOOTH")
        csm.iterations = 4
        sol = obj.modifiers.new("Thick", "SOLIDIFY")
        sol.thickness = thick
        sol.offset = 1.0
        bpy.context.view_layer.update()
        new_m = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        for p in new_m.polygons:
            p.use_smooth = True
        old_m = obj.data
        obj.modifiers.clear()
        obj.data = new_m
        bpy.data.meshes.remove(old_m)
        return obj

    # 1. Clean crew-neck athletic running T-shirt (torso + short sleeves -> zero jagged armholes!)
    bm_shirt = bmesh.new()
    rings, segs = 16, 28
    rows = []
    for r in range(rings):
        t = r / (rings - 1)
        z = 0.98 + t * 0.48
        # Narrow cleanly at neck (top) and taper slightly at waist
        rad_x = 0.205 if t < 0.85 else (0.205 - (t - 0.85) * 0.65)
        rad_y = 0.145 if t < 0.85 else (0.145 - (t - 0.85) * 0.35)
        row = []
        for s in range(segs):
            ang = (s / segs) * math.pi * 2.0
            row.append(bm_shirt.verts.new(Vector((math.cos(ang) * rad_x, math.sin(ang) * rad_y, z))))
        rows.append(row)
    for r in range(rings - 1):
        for s in range(segs):
            sn = (s + 1) % segs
            bm_shirt.faces.new((rows[r][s], rows[r][sn], rows[r + 1][sn], rows[r + 1][s]))
    torso_shirt = bake_shrinkwrapped(bm_shirt, "Guide_RunningShirt", m_singlet, offset=0.015)

    # Short sleeves fitted cleanly along Body_3's upper arms
    sleeves = []
    for side, sx in (("R", -1.0), ("L", 1.0)):
        bm_sl = bmesh.new()
        p0 = Vector((sx * 0.19, 0.01, 1.40))
        p1 = Vector((sx * 0.31, 0.015, 1.21))
        axis = (p1 - p0).normalized()
        up_r = Vector((0, 1, 0))
        side_r = axis.cross(up_r).normalized()
        s_rings, s_segs = 8, 18
        s_rows = []
        for r in range(s_rings):
            c = p0.lerp(p1, r / (s_rings - 1))
            row = []
            for s in range(s_segs):
                ang = (s / s_segs) * math.pi * 2.0
                row.append(bm_sl.verts.new(c + (up_r * math.cos(ang) + side_r * math.sin(ang)) * 0.085))
            s_rows.append(row)
        for r in range(s_rings - 1):
            for s in range(s_segs):
                sn = (s + 1) % s_segs
                bm_sl.faces.new((s_rows[r][s], s_rows[r][sn], s_rows[r + 1][sn], s_rows[r + 1][s]))
        sleeves.append(bake_shrinkwrapped(bm_sl, f"Guide_Sleeve_{side}", m_singlet, offset=0.014))

    # 2. Clean hemmed running shorts (waistband + 2 thigh tubes)
    bm_w = bmesh.new()
    w_rows = []
    for r in range(8):
        z = 0.87 + (r / 7.0) * 0.16
        row = []
        for s in range(24):
            ang = (s / 24.0) * math.pi * 2.0
            row.append(bm_w.verts.new(Vector((math.cos(ang) * 0.21, math.sin(ang) * 0.145, z))))
        w_rows.append(row)
    for r in range(7):
        for s in range(24):
            sn = (s + 1) % 24
            bm_w.faces.new((w_rows[r][s], w_rows[r][sn], w_rows[r + 1][sn], w_rows[r + 1][s]))
    shorts_waist = bake_shrinkwrapped(bm_w, "Guide_ShortsWaist", m_shorts, offset=0.016)

    leg_shorts = []
    for side, sx in (("R", -1.0), ("L", 1.0)):
        bm_l = bmesh.new()
        l_rows = []
        for r in range(8):
            t = r / 7.0
            z = 0.67 + t * 0.26
            cx = sx * (0.12 - t * 0.015)
            row = []
            for s in range(18):
                ang = (s / 18.0) * math.pi * 2.0
                row.append(bm_l.verts.new(Vector((cx + math.cos(ang) * 0.105, math.sin(ang) * 0.105, z))))
            l_rows.append(row)
        for r in range(7):
            for s in range(18):
                sn = (s + 1) % 18
                bm_l.faces.new((l_rows[r][s], l_rows[r][sn], l_rows[r + 1][sn], l_rows[r + 1][s]))
        leg_shorts.append(bake_shrinkwrapped(bm_l, f"Guide_ShortsLeg_{side}", m_shorts, offset=0.015))

    return [torso_shirt] + sleeves + [shorts_waist] + leg_shorts


def _build_contoured_sneakers(body_obj, col, m_upper, m_sole):
    shoes = []
    mw = body_obj.matrix_world
    bm_b = bmesh.new()
    bm_b.from_mesh(body_obj.data)
    foot_del = [f for f in bm_b.faces if (mw @ f.calc_center_median()).z < 0.088]
    if foot_del:
        bmesh.ops.delete(bm_b, geom=foot_del, context="FACES")
        bm_b.to_mesh(body_obj.data)
        body_obj.data.update()
    bm_b.free()

    for side, sign in (("R", -1.0), ("L", 1.0)):
        pts = [mw @ v.co for v in body_obj.data.vertices if (mw @ v.co).z <= 0.125 and ((mw @ v.co).x * sign) > 0.02]
        if not pts:
            continue
        min_x, max_x = min(p.x for p in pts) - 0.018, max(p.x for p in pts) + 0.018
        min_y, max_y = min(p.y for p in pts) - 0.026, max(p.y for p in pts) + 0.020
        cx = (min_x + max_x) * 0.5
        w = max(0.110, max_x - min_x)
        sections = [
            (max_y, 0.44 * w, 0.068, 0.056),
            (max_y * 0.35 + min_y * 0.65 + 0.08, 0.48 * w, 0.070, 0.058),
            ((min_y + max_y) * 0.5, 0.50 * w, 0.058, 0.048),
            (min_y + 0.055, 0.48 * w, 0.044, 0.038),
            (min_y, 0.32 * w, 0.030, 0.026),
        ]
        bm = bmesh.new()
        rings = []
        segs = 14
        for y, rx, rz, cz in sections:
            ring = []
            for s in range(segs):
                ang = (s / segs) * math.pi * 2.0
                ca, sa = math.cos(ang), math.sin(ang)
                z = max(0.010, cz + sa * rz)
                ring.append(bm.verts.new(Vector((cx + ca * rx, y, z))))
            rings.append(ring)
        for i in range(len(rings) - 1):
            for s in range(segs):
                sn = (s + 1) % segs
                bm.faces.new((rings[i][s], rings[i][sn], rings[i + 1][sn], rings[i + 1][s]))
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
        upper = _mesh_obj(f"Guide_ShoeUpper_{side}", bm, col, m_upper, smooth=True)
        bm_s = bmesh.new()
        bmesh.ops.create_cube(bm_s, size=1.0, matrix=Matrix.Diagonal((w * 0.96, (max_y - min_y) * 1.02, 0.024, 1.0)))
        bmesh.ops.bevel(bm_s, geom=list(bm_s.edges), offset=0.009, segments=2, affect="EDGES", clamp_overlap=True)
        bmesh.ops.translate(bm_s, verts=bm_s.verts, vec=Vector((cx, (min_y + max_y) * 0.5, 0.012)))
        sole = _mesh_obj(f"Guide_ShoeSole_{side}", bm_s, col, m_sole, smooth=True)
        shoes.extend([upper, sole])
    return shoes


def _import_and_refine_guide(char_col):
    loaded = _append_objects(
        ASSETS / "white_Male_no_cloths.blend",
        predicate=lambda n: n != "eyeR_2",
        target_col=char_col,
    )
    meshes = [o for o in loaded if o.type == "MESH"]
    bpy.context.view_layer.update()
    bmin, bmax = _world_bounds(meshes)
    sf = 1.78 / (bmax.z - bmin.z)
    cx = (bmin.x + bmax.x) * 0.5
    cy = (bmin.y + bmax.y) * 0.5

    for m in meshes:
        mw = m.matrix_world.copy()
        m.parent = None
        m.matrix_world = mw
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

    m_skin = _mat("Guide_Skin", (0.87, 0.65, 0.50), roughness=0.52)
    m_hair = _mat("Guide_Hair", (0.12, 0.10, 0.09), roughness=0.72)
    m_fade = _mat("Guide_HairFade", (0.28, 0.22, 0.18), roughness=0.72)
    m_eye_w = _mat("Guide_EyeWhite", (0.95, 0.95, 0.96), roughness=0.15)
    m_iris = _mat("Guide_EyeIris", (0.20, 0.14, 0.09), roughness=0.10)
    m_teeth = _mat("Guide_Teeth", (0.92, 0.91, 0.88), roughness=0.35)
    m_singlet = _mat("Guide_OrangeShirt", (0.95, 0.42, 0.09), roughness=0.58)
    m_shorts = _mat("Guide_MaroonShorts", (0.42, 0.12, 0.14), roughness=0.68)
    m_shoe = _mat("Guide_RedSneaker", (0.86, 0.15, 0.17), roughness=0.45)
    m_sole = _mat("Guide_ShoeSole", (0.95, 0.95, 0.95), roughness=0.55)

    body_obj = None
    for m in meshes:
        if m.name.startswith("Body_3"):
            body_obj = m
            m.data.materials.clear()
            m.data.materials.append(m_skin)
            m.data.materials.append(m_fade)
            # Natural short-cropped side/back hairline fade on scalp
            mw = m.matrix_world
            for p in m.data.polygons:
                c = mw @ p.center
                if (c.z >= 1.69 and c.y > -0.05) or (c.z >= 1.63 and c.y > 0.015):
                    p.material_index = 1
        elif "Hair" in m.name or "EyeBrow" in m.name:
            m.data.materials.clear()
            m.data.materials.append(m_hair)
        elif "teeth" in m.name:
            m.data.materials.clear()
            m.data.materials.append(m_teeth)
        elif "eye" in m.name:
            m.data.materials.clear()
            m.data.materials.append(m_eye_w)
            m.data.materials.append(m_iris)
            mw = m.matrix_world
            min_ey = min((mw @ p.center).y for p in m.data.polygons)
            for p in m.data.polygons:
                if (mw @ p.center).y <= min_ey + 0.004:
                    p.material_index = 1

    clothes = []
    if body_obj is not None:
        clothes.extend(_build_smooth_running_clothes(body_obj, char_col, m_singlet, m_shorts))
        clothes.extend(_build_contoured_sneakers(body_obj, char_col, m_shoe, m_sole))

    pts = {
        "hips": Vector((0.0, 0.0, 0.92)),
        "waist": Vector((0.0, 0.0, 1.07)),
        "chest": Vector((0.0, 0.0, 1.41)),
        "head_base": Vector((0.0, 0.0, 1.52)),
        "head_top": Vector((0.0, 0.0, 1.77)),
        "shoulder_R": Vector((-0.20, 0.01, 1.41)),
        "elbow_R": Vector((-0.34, 0.02, 1.17)),
        "wrist_R": Vector((-0.47, 0.00, 0.95)),
        "hand_end_R": Vector((-0.53, -0.02, 0.83)),
        "shoulder_L": Vector((0.20, 0.01, 1.41)),
        "elbow_L": Vector((0.34, 0.02, 1.17)),
        "wrist_L": Vector((0.47, 0.00, 0.95)),
        "hand_end_L": Vector((0.53, -0.02, 0.83)),
        "hip_R": Vector((-0.105, 0.0, 0.91)),
        "knee_R": Vector((-0.135, 0.0, 0.50)),
        "ankle_R": Vector((-0.160, 0.02, 0.08)),
        "toe_R": Vector((-0.165, -0.13, 0.02)),
        "hip_L": Vector((0.105, 0.0, 0.91)),
        "knee_L": Vector((0.135, 0.0, 0.50)),
        "ankle_L": Vector((0.160, 0.02, 0.08)),
        "toe_L": Vector((0.165, -0.13, 0.02)),
    }
    arm = _create_armature_from_points("GuideRunner_Refined", char_col, pts, "short_guide")
    _bind_meshes_auto(meshes, arm)
    for c in clothes:
        c.parent = arm
        c.matrix_parent_inverse = Matrix.Identity(4)
        mod = c.modifiers.new("Armature", "ARMATURE")
        mod.object = arm
        if body_obj is not None:
            allowed = None
            if "RunningShirt" in c.name:
                allowed = {"hips", "spine", "neck", "upper_arm_L", "upper_arm_R"}
            elif "Sleeve_L" in c.name:
                allowed = {"spine", "upper_arm_L", "forearm_L"}
            elif "Sleeve_R" in c.name:
                allowed = {"spine", "upper_arm_R", "forearm_R"}
            elif "Shorts" in c.name:
                allowed = {"hips", "spine", "thigh_L", "thigh_R"}
            _copy_weights_kdtree(body_obj, c, allowed_bones=allowed)
    return arm, body_obj


# ---------------------------------------------------------------------------
# 3. Crowd Spectators & Environment
# ---------------------------------------------------------------------------

def _import_refined_crowd(spec_col):
    configs = [
        ("Crowd_character 1.blend", "andre_lp", (4.5, 5.2, 0.45), (0.20, 0.44, 0.76), (0.14, 0.16, 0.22), False),
        ("Crowd_character_2.blend", "anna_lp", (9.2, 5.2, 0.45), (0.86, 0.34, 0.46), (0.18, 0.24, 0.36), False),
        ("Crowd_character 3.blend", "anthony_lp", (14.5, 5.45, 0.56), (0.28, 0.66, 0.48), (0.22, 0.22, 0.24), False),
        ("Crowd_character 1.blend", "andre_lp", (20.2, 5.2, 0.45), (0.92, 0.68, 0.22), (0.16, 0.18, 0.24), False),
        ("Crowd_character_2.blend", "anna_lp", (24.6, 5.2, 0.45), (0.48, 0.34, 0.72), (0.16, 0.16, 0.20), False),
    ]
    m_skin = _mat("Spec_Skin", (0.84, 0.64, 0.50), roughness=0.6)
    m_hair = _mat("Spec_Hair", (0.14, 0.10, 0.08), roughness=0.75)
    m_shoes = _mat("Spec_Shoes", (0.85, 0.85, 0.88), roughness=0.55)

    for idx, (fname, arm_prefix, loc, shirt_c, pant_c, fix_rot) in enumerate(configs):
        loaded = _append_objects(
            ASSETS / fname,
            predicate=lambda n, ap=arm_prefix: n.startswith(ap),
            target_col=spec_col,
        )
        arm = next((o for o in loaded if o.type == "ARMATURE"), None)
        mesh_o = next((o for o in loaded if o.type == "MESH"), None)
        if arm is None:
            continue
        if fix_rot and mesh_o is not None:
            mesh_o.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
            bpy.context.view_layer.update()

        m_shirt = _mat(f"Spec_Shirt_{idx}", shirt_c, roughness=0.68)
        m_pant = _mat(f"Spec_Pant_{idx}", pant_c, roughness=0.78)
        if mesh_o is not None:
            bpy.context.view_layer.update()
            mw_c = mesh_o.matrix_world
            mesh_o.data.materials.clear()
            for mat in (m_shoes, m_pant, m_shirt, m_skin, m_hair):
                mesh_o.data.materials.append(mat)
            for poly in mesh_o.data.polygons:
                cz = (mw_c @ poly.center).z
                if cz <= 0.12:
                    poly.material_index = 0
                elif cz <= 0.96:
                    poly.material_index = 1
                elif cz <= 1.44:
                    poly.material_index = 2
                elif cz <= 1.66:
                    poly.material_index = 3
                else:
                    poly.material_index = 4

        arm.location = Vector(loc)
        arm.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        l_arm = arm.pose.bones.get("Population_Base_L_Upperarm")
        r_arm = arm.pose.bones.get("Population_Base_R_Upperarm")
        for b, sx in ((l_arm, 1.0), (r_arm, -1.0)):
            if b is None:
                continue
            b.rotation_mode = "XYZ"
            for fr in range(1, 1021, 24):
                ang = 52.0 if (fr // 24 + idx) % 2 == 0 else 12.0
                b.rotation_euler = Euler((math.radians(-ang * 0.8), 0.0, math.radians(sx * ang * 0.4)), "XYZ")
                b.keyframe_insert(data_path="rotation_euler", frame=fr)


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

    tree_col = _col("RealisticTrees", env_col)
    tree_objs = _append_objects(ASSETS / "realistic_Tree .blend", predicate=lambda n: n == "Fir Tree", target_col=tree_col)
    for mat in bpy.data.materials:
        ml = mat.name.lower()
        if "twig" in ml or "leaf" in ml or "fir" in ml:
            mat.diffuse_color = (0.14, 0.34, 0.14, 1.0)
        elif "bark" in ml:
            mat.diffuse_color = (0.28, 0.18, 0.11, 1.0)
    if tree_objs:
        base_tree = tree_objs[0]
        base_tree.location = Vector((-4.5, 12.0, 0.0))
        base_tree.scale = Vector((0.85, 0.85, 0.85))
        for ti, (tx, ty, sc) in enumerate([(4.0, 12.2, 0.82), (12.0, 12.5, 0.90), (20.0, 12.0, 0.85), (28.5, 12.4, 0.88)]):
            inst = base_tree.copy()
            inst.data = base_tree.data
            inst.location = Vector((tx, ty, 0.0))
            inst.rotation_euler = Euler((0.0, 0.0, ti * 1.1), "XYZ")
            inst.scale = Vector((sc, sc, sc))
            _link(inst, tree_col)


# ---------------------------------------------------------------------------
# 4. Biomechanical 24-Frame Human Running Cycle (30 FPS) + Choreography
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
        b: {"loc": (0.0, 0.0, 0.0), "rot": (0.0, 0.0, 0.0)}
        for b in [
            "hips", "spine", "head",
            "upper_arm_L", "forearm_L", "upper_arm_R", "forearm_R",
            "thigh_L", "shin_L", "foot_L", "thigh_R", "shin_R", "foot_R",
        ]
    }


def _biomech_run_pose_for_phase(phase_idx: int, tether_side: str, is_child: bool) -> dict:
    """Return one of the 8 biomechanical keyframes in a 24-frame stride (0..24, 3-frame steps).

    All bones have local +Z aligned forward (-Y_world), so for limb bones pointing down:
      +X rotation swings the limb FORWARD (-Y_world); -X swings BACKWARD (+Y_world).
      Wait: for shin, +X swings forward and -X bends knee BACKWARD (+Y_world).
      For upper_arm, +X swings arm FORWARD (-Y_world) and -X swings BACKWARD.
      For forearm, +X flexes elbow FORWARD/UP (-Y_world).
    """
    # Mirror-symmetric 8-keyframe biomechanical cycle (phases 0..7 -> frames 0,3,6,9,12,15,18,21)
    # 0: R Initial Contact (heel/midfoot strikes)
    # 1: R Loading / Mid-stance (knee absorbs impact, hips dip, L leg swings through)
    # 2: R Push-Off (R hip extends back, ankle plantarflexes, L knee drives forward)
    # 3: Flight (both feet airborne, hips peak)
    # 4: L Initial Contact (mirror of 0)
    # 5: L Loading / Mid-stance (mirror of 1)
    # 6: L Push-Off (mirror of 2)
    # 7: Flight (mirror of 3)
    half_cycle = [
        # (hip_y_drop, pelvis_yaw, spine_pitch, spine_yaw,
        #  r_thigh, r_knee, r_ankle, l_thigh, l_knee, l_ankle,
        #  r_arm, r_elbow, l_arm, l_elbow)
        (-0.015,  5.0,  9.0, -6.0,   24.0, -14.0,  10.0,  -22.0, -34.0,  -8.0,  -26.0,  78.0,  24.0,  72.0),  # 0: R Contact
        (-0.032,  2.0, 10.0, -3.0,    8.0, -28.0,   4.0,    6.0, -74.0, -12.0,  -10.0,  82.0,  10.0,  80.0),  # 1: R Loading
        ( 0.004, -4.0, 11.0,  4.0,  -24.0, -12.0, -22.0,   30.0, -56.0,   4.0,   24.0,  72.0, -24.0,  78.0),  # 2: R Push-off
        ( 0.030, -6.0, 10.0,  6.0,  -28.0, -58.0, -14.0,   32.0, -28.0,  12.0,   30.0,  68.0, -30.0,  70.0),  # 3: Flight
    ]
    idx = phase_idx % 8
    mirror = idx >= 4
    row = half_cycle[idx % 4]
    (hy, pyaw, sp_p, sp_y, rt, rk, ra, lt, lk, la, rarm, relb, larm, lelb) = row
    if mirror:
        pyaw, sp_y = -pyaw, -sp_y
        rt, rk, ra, lt, lk, la = lt, lk, la, rt, rk, ra
        rarm, relb, larm, lelb = larm, lelb, rarm, relb

    # Scale bounce slightly for child
    hy_scaled = hy * (0.82 if is_child else 1.0)
    # Note: for Guide Runner (in A-pose, arms angled out ~25 deg), tuck Z slightly inward so arms hang naturally
    arm_tuck = 18.0 if not is_child else 6.0

    bones = {
        "hips": {"loc": (0.0, hy_scaled, 0.0), "rot": (0.0, 0.0, pyaw)},
        "spine": {"rot": (sp_p, 0.0, sp_y)},
        "head": {"rot": (-sp_p * 0.65, 0.0, -sp_y * 0.5)},
        "thigh_R": {"rot": (rt, 0.0, 0.0)},
        "shin_R": {"rot": (rk, 0.0, 0.0)},
        "foot_R": {"rot": (ra, 0.0, 0.0)},
        "thigh_L": {"rot": (lt, 0.0, 0.0)},
        "shin_L": {"rot": (lk, 0.0, 0.0)},
        "foot_L": {"rot": (la, 0.0, 0.0)},
        "upper_arm_R": {"rot": (rarm, 0.0, arm_tuck)},
        "forearm_R": {"rot": (relb, 0.0, 0.0)},
        "upper_arm_L": {"rot": (larm, 0.0, -arm_tuck)},
        "forearm_L": {"rot": (lelb, 0.0, 0.0)},
    }
    if tether_side == "L":
        bones["upper_arm_L"] = {"rot": (16.0 + larm * 0.25, 0.0, -10.0)}
        bones["forearm_L"] = {"rot": (54.0, 0.0, 0.0)}
    else:
        bones["upper_arm_R"] = {"rot": (14.0 + rarm * 0.25, 0.0, arm_tuck + 6.0)}
        bones["forearm_R"] = {"rot": (52.0, 0.0, 0.0)}
    return bones


def create_reusable_run_action(arm, action_name: str, tether_side: str, is_child: bool):
    """Create a reusable 24-frame cyclic running Blender Action (30 FPS)."""
    act = bpy.data.actions.new(name=action_name)
    arm.animation_data_create()
    arm.animation_data.action = act
    for idx in range(9):  # frames 0, 3, 6, 9, 12, 15, 18, 21, 24
        fr = idx * 3
        _kf_pose(arm, fr, bones=_biomech_run_pose_for_phase(idx % 8, tether_side, is_child))
    return act


def _ground_stance_feet(arm, ref_mesh, f_start: int, f_end: int, stance_check_step: int = 3):
    """Deterministically enforce ground contact (Z = 0.0) so feet neither sink nor float during stance."""
    scene = bpy.context.scene
    deps = bpy.context.evaluated_depsgraph_get()
    # Sample bottom vertices of ref_mesh in rest pose (shoes/feet)
    foot_v_indices = [
        v.index for v in ref_mesh.data.vertices
        if (ref_mesh.matrix_world @ v.co).z <= 0.14
    ]
    if not foot_v_indices:
        return
    for fr in range(f_start, f_end + 1, stance_check_step):
        scene.frame_set(fr)
        bpy.context.view_layer.update()
        eval_m = ref_mesh.evaluated_get(deps).to_mesh()
        mw = ref_mesh.matrix_world
        min_z = min((mw @ eval_m.vertices[i].co).z for i in foot_v_indices)
        ref_mesh.evaluated_get(deps).to_mesh_clear()
        # Only correct downward penetration or stance gap if within 6cm of ground
        if min_z < 0.0 or min_z < 0.055:
            pb_h = arm.pose.bones["hips"]
            # In hips local space, +Y is down (-Z_world), so subtracting min_z moves character up by -min_z
            pb_h.location.z -= min_z
            pb_h.keyframe_insert(data_path="location", frame=fr)


def _bake_tether(root_col, boy, guide, f_start=1, f_end=1020, step=2):
    p_col = _col("Props", root_col)
    m_tether = _mat("TetherYellow", (0.98, 0.72, 0.08), roughness=0.45)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=10, radius1=0.015, radius2=0.015, depth=1.0)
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
    # Create reusable 24-frame run cycle actions first (Deliverable requirement!)
    create_reusable_run_action(boy, "Balthazar_RunCycle_24f", "L", True)
    create_reusable_run_action(guide, "Guide_RunCycle_24f", "R", False)

    # Clear active action on main timeline and author full 1020-frame short using the exact 24f stride
    boy.animation_data.action = bpy.data.actions.new("Balthazar_Short_1020f")
    guide.animation_data.action = bpy.data.actions.new("Guide_Short_1020f")

    boy_y, guide_y = 0.22, 1.15
    # Scene 1 (1..120): Balthazar jogs into frame toward start line
    _kf_pose(boy, 1, loc=(-2.8, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())
    for k, fr in enumerate(range(12, 108, 3)):
        u = (fr - 12) / 96.0
        _kf_pose(boy, fr, loc=(-2.8 + u * 2.8, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_biomech_run_pose_for_phase(k, "L", True))
    _kf_pose(boy, 120, loc=(0.0, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())

    # Guide enters in Scene 2
    _kf_pose(guide, 1, loc=(-2.2, guide_y + 0.8, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())
    _kf_pose(guide, 180, loc=(-2.2, guide_y + 0.8, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())
    _kf_pose(guide, 240, loc=(-0.1, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())

    # Preparation (290..345): forward lean, tether ready
    prep_b = _neutral()
    prep_b["spine"] = {"rot": (12.0, 0.0, 0.0)}
    prep_b["upper_arm_L"] = {"rot": (24.0, 0.0, -8.0)}
    prep_b["forearm_L"] = {"rot": (45.0, 0.0, 0.0)}
    prep_g = _neutral()
    prep_g["spine"] = {"rot": (10.0, 0.0, 0.0)}
    prep_g["upper_arm_R"] = {"rot": (22.0, 0.0, 20.0)}
    prep_g["forearm_R"] = {"rot": (42.0, 0.0, 0.0)}
    _kf_pose(boy, 290, loc=(0.0, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=prep_b)
    _kf_pose(guide, 290, loc=(0.0, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=prep_g)
    _kf_pose(boy, 345, loc=(0.0, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=prep_b)
    _kf_pose(guide, 345, loc=(0.0, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=prep_g)

    # Scene 3 & 4 (348..756): Continuous 24-frame biomechanical stride (3-frame phase steps!)
    run_start, run_end = 348, 756
    for k, fr in enumerate(range(run_start, run_end + 1, 3)):
        u = (fr - run_start) / (run_end - run_start)
        ease = (u ** 1.25) if u < 0.2 else (0.2 ** 1.25 + (u - 0.2) * 1.1)
        ease = min(1.0, ease / (0.2 ** 1.25 + 0.8 * 1.1))
        x = ease * 24.0
        _kf_pose(boy, fr, loc=(x, boy_y, 0.0), rot_deg=(0, 0, 90.0), bones=_biomech_run_pose_for_phase(k, "L", True))
        _kf_pose(guide, fr, loc=(x, guide_y, 0.0), rot_deg=(0, 0, 90.0), bones=_biomech_run_pose_for_phase(k, "R", False))

    # Scene 5 (757..1020): Decelerate & celebrate
    _kf_pose(boy, 815, loc=(25.75, 0.30, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())
    _kf_pose(guide, 815, loc=(26.65, 0.65, 0.0), rot_deg=(0, 0, 90.0), bones=_neutral())

    celeb_b = _neutral()
    celeb_b["spine"] = {"rot": (-4.0, 0.0, 0.0)}
    celeb_b["upper_arm_L"] = {"rot": (16.0, 0.0, -8.0)}
    celeb_b["forearm_L"] = {"rot": (42.0, 0.0, 0.0)}
    celeb_b["upper_arm_R"] = {"rot": (140.0, 0.0, 12.0)}
    celeb_b["forearm_R"] = {"rot": (22.0, 0.0, 0.0)}
    congrats_g = _neutral()
    congrats_g["head"] = {"rot": (4.0, 0.0, 14.0)}
    congrats_g["upper_arm_L"] = {"rot": (132.0, 0.0, -14.0)}
    congrats_g["forearm_L"] = {"rot": (20.0, 0.0, 0.0)}
    congrats_g["upper_arm_R"] = {"rot": (16.0, 0.0, 20.0)}
    congrats_g["forearm_R"] = {"rot": (40.0, 0.0, 0.0)}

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
        (881, "Cam_S5_HeroClose", 35.0, (26.2, -3.55, 1.18), (26.2, 0.45, 1.05), (26.2, -2.95, 1.16), (26.2, 0.45, 1.06), 1020),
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

    root_col = _col("TheRecordsShort_Refined")
    _build_environment(root_col)
    char_col = _col("Characters", root_col)
    boy, boy_mesh = _import_and_refine_balthazar(char_col)
    guide, guide_mesh = _import_and_refine_guide(char_col)
    spec_col = _col("Spectators", root_col)
    _import_refined_crowd(spec_col)

    _animate(boy, guide)
    _ground_stance_feet(boy, boy_mesh, 12, 108, stance_check_step=3)
    _ground_stance_feet(boy, boy_mesh, 348, 756, stance_check_step=3)
    _ground_stance_feet(guide, guide_mesh, 348, 756, stance_check_step=3)
    _bake_tether(root_col, boy, guide, 1, 1020, step=2)
    _setup_cameras(root_col)

    if VO_PATH.exists():
        if not scene.sequence_editor:
            scene.sequence_editor_create()
        strips = getattr(scene.sequence_editor, "strips", None) or getattr(scene.sequence_editor, "sequences", None)
        if strips is not None:
            strips.new_sound(name="VoiceOver", filepath=str(VO_PATH.resolve()), channel=1, frame_start=1)

    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_OUT.resolve()))
    print("SAVED_REFINED_BLEND:", BLEND_OUT)


if __name__ == "__main__":
    main()
