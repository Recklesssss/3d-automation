"""Reusable Faceted Low-Poly Stylized Asset Library Builder (YouTube Shorts Style).

Completely redesigned sculpted faceted geometry inspired by crisp storybook
triangulated 3D art:
- Oval/egg-shaped sculpted heads with forward chin, nose bridge, eye sockets,
  expressive eyes/brows, C-shaped ears, and gentle smile.
- Layered faceted hair sitting outside the skull with distinct bangs, sideburns,
  and crown tufts (or swept quiff / ponytail / bun).
- Natural sloping shoulders, sculpted neck collar, relaxed A-line shirt & shorts
  with clean cuff overhangs (zero poke-through, zero boxy hip/shoulder shelves).
- Sturdy proportional limbs, chunky stylized hands, sock cuffs, and sculpted
  sneakers/boots with contoured soles.
- Standardized 19-bone armature (-Y forward, +Z up) shared across all archetypes.
"""

from __future__ import annotations

import math
from pathlib import Path

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector

from character_spec import CharacterSpec, resolve_profile

ROOT = Path(r"c:\Users\Brook\Desktop\EDITING\3d automation")
LIB_DIR = ROOT / "assets" / "library"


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


def _mat(name: str, rgb, roughness: float = 0.68, metallic: float = 0.0):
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


def _faceted_obj(name: str, bm: bmesh.types.BMesh, col, mat=None, triangulate: bool = True):
    if triangulate and len(bm.faces) > 0:
        bmesh.ops.triangulate(bm, faces=list(bm.faces), quad_method="BEAUTY", ngon_method="BEAUTY")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = False
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    if mat:
        obj.data.materials.append(mat)
    _link(obj, col)
    return obj


def _bm_loft(rings_pts: list[list[Vector]], cap_start: bool = True, cap_end: bool = True) -> bmesh.types.BMesh:
    bm = bmesh.new()
    rings = [[bm.verts.new(p) for p in r] for r in rings_pts]
    segs = len(rings[0])
    for i in range(len(rings) - 1):
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((rings[i][s], rings[i][sn], rings[i + 1][sn], rings[i + 1][s]))
    if cap_start:
        bm.faces.new(list(reversed(rings[0])))
    if cap_end:
        bm.faces.new(rings[-1])
    return bm


def _merge_bm(dst: bmesh.types.BMesh, src: bmesh.types.BMesh):
    m_tmp = bpy.data.meshes.new("_tmp_merge")
    src.to_mesh(m_tmp)
    src.free()
    dst.from_mesh(m_tmp)
    bpy.data.meshes.remove(m_tmp)


def _oval_ring(
    cx: float,
    cy: float,
    cz: float,
    rx: float,
    ry: float,
    segs: int = 12,
    front_scale: float = 1.0,
    back_scale: float = 1.0,
    tilt_x_deg: float = 0.0,
    tilt_y_deg: float = 0.0,
    phase_rad: float = 0.0,
    facet_jitter: float = 0.0,
) -> list[Vector]:
    pts = []
    rm = Euler((math.radians(tilt_x_deg), math.radians(tilt_y_deg), 0.0), "XYZ").to_matrix() if (tilt_x_deg or tilt_y_deg) else None
    center = Vector((cx, cy, cz))
    for s in range(segs):
        ang = (s / segs) * math.pi * 2.0 + phase_rad
        ca, sa = math.cos(ang), math.sin(ang)
        y_fac = front_scale if sa < 0 else back_scale
        jit = 1.0 + facet_jitter * math.sin((s + 1) * 7.3 + cz * 19.1) if facet_jitter else 1.0
        local = Vector((ca * rx * jit, sa * ry * y_fac * jit, 0.0))
        if rm is not None:
            local = rm @ local
        pts.append(center + local)
    return pts


def _add_ico(bm: bmesh.types.BMesh, center, scale, subdiv: int = 2, jitter: float = 0.0, seed: int = 1):
    b_tmp = bmesh.new()
    bmesh.ops.create_icosphere(b_tmp, subdivisions=subdiv, radius=1.0)
    if jitter > 0.0:
        for i, v in enumerate(b_tmp.verts):
            n = math.sin((i + 1) * 12.9898 + seed * 78.233) * 43758.5453
            f = 1.0 + (n - math.floor(n) - 0.5) * 2.0 * jitter
            v.co *= f
    bmesh.ops.scale(b_tmp, vec=Vector(scale), verts=b_tmp.verts)
    bmesh.ops.translate(b_tmp, verts=b_tmp.verts, vec=Vector(center))
    _merge_bm(bm, b_tmp)


def _add_lock(bm: bmesh.types.BMesh, base: Vector, tip: Vector, rx: float, ry: float, segs: int = 6, mid_scale: float = 0.85):
    d = tip - base
    if d.length < 1e-5:
        return
    z_axis = d.normalized()
    up_ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    x_axis = up_ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot = Matrix((x_axis, y_axis, z_axis)).transposed()

    rings = []
    for t, sc in [(0.0, 1.0), (0.45, mid_scale), (0.82, 0.45), (1.0, 0.08)]:
        c = base.lerp(tip, t)
        ring = []
        for s in range(segs):
            ang = (s / segs) * math.pi * 2.0
            local = Vector((math.cos(ang) * rx * sc, math.sin(ang) * ry * sc, 0.0))
            ring.append(c + (rot @ local))
        rings.append(ring)
    _merge_bm(bm, _bm_loft(rings, cap_start=True, cap_end=True))


def _weight_single(obj, arm_obj, bone_name: str):
    obj.parent = arm_obj
    obj.matrix_parent_inverse = Matrix.Identity(4)
    vg = obj.vertex_groups.new(name=bone_name)
    if len(obj.data.vertices) > 0:
        vg.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj


def _weight_z_blend(obj, arm_obj, z_low: float, bone_low: str, z_high: float, bone_high: str):
    obj.parent = arm_obj
    obj.matrix_parent_inverse = Matrix.Identity(4)
    vg_l = obj.vertex_groups.new(name=bone_low)
    vg_h = obj.vertex_groups.new(name=bone_high)
    span = max(1e-4, z_high - z_low)
    for v in obj.data.vertices:
        t = max(0.0, min(1.0, (v.co.z - z_low) / span))
        if 1.0 - t > 0.01:
            vg_l.add([v.index], 1.0 - t, "REPLACE")
        if t > 0.01:
            vg_h.add([v.index], t, "REPLACE")
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj


# ---------------------------------------------------------------------------
# Universal Stylized Character Builder (19-bone rig, Storybook Faceted Style)
# ---------------------------------------------------------------------------

def build_stylized_character(
    name: str,
    col,
    *,
    archetype: str = "child",  # "child" | "adult_male" | "adult_female"
    hair_style: str = "short_bangs",  # "short_bangs" | "quiff" | "ponytail" | "bun"
    shirt_rgb=(0.10, 0.40, 0.88),
    shorts_rgb=(0.18, 0.28, 0.44),
    shoe_rgb=(0.86, 0.16, 0.18),
    sole_rgb=(0.94, 0.94, 0.92),
    skin_rgb=(0.94, 0.76, 0.63),
    hair_rgb=(0.30, 0.18, 0.11),
    engine_id: str | None = None,
    spec: CharacterSpec | dict | None = None,
):
    if spec is None:
        spec = CharacterSpec(
            archetype=archetype, hair_style=hair_style,
            shirt_rgb=tuple(shirt_rgb), shorts_rgb=tuple(shorts_rgb),
            shoe_rgb=tuple(shoe_rgb), skin_rgb=tuple(skin_rgb), hair_rgb=tuple(hair_rgb),
        ).validated()
    elif isinstance(spec, dict):
        spec = CharacterSpec.from_mapping(spec)
    elif not isinstance(spec, CharacterSpec):
        raise TypeError("spec must be a CharacterSpec or mapping.")
    else:
        spec.validated()

    archetype, hair_style = spec.archetype, spec.hair_style
    shirt_rgb, shorts_rgb = spec.shirt_rgb, spec.shorts_rgb
    shoe_rgb, sole_rgb = spec.shoe_rgb, spec.sole_rgb
    skin_rgb, hair_rgb = spec.skin_rgb, spec.hair_rgb
    profile = resolve_profile(spec)
    s = profile["scale"]
    head_rx, head_ry, head_rz = profile["head_radii"]
    hip_z, waist_z, mid_z, chest_z, neck_z, head_b, head_t = profile["landmarks"]
    sh_x, hip_x = profile["shoulder_hip_width"]
    el_x, wr_x = profile["elbow_wrist_x"]
    el_z, wr_z, hd_z = profile["elbow_wrist_hand_z"]
    kn_z, ak_z = profile["knee_ankle_z"]
    waist_rx, waist_ry = profile["waist_radii"]
    chest_rx, chest_ry = profile["chest_radii"]
    arm_r, leg_r = profile["limb_radii"]
    shoe_w, shoe_l, shoe_h = profile["shoe_dimensions"]


        s = 1.28 / 1.75
        head_rx, head_ry, head_rz = 0.116, 0.130, 0.146
        hip_z, waist_z, mid_z, chest_z, neck_z, head_b, head_t = 0.61, 0.71, 0.83, 0.95, 0.99, 1.02, 1.31
        sh_x, hip_x = 0.136, 0.074
        el_x, wr_x = 0.172, 0.185
        el_z, wr_z, hd_z = 0.79, 0.63, 0.53
        kn_z, ak_z = 0.34, 0.082
        waist_rx, waist_ry = 0.116, 0.088
        chest_rx, chest_ry = 0.128, 0.096
        arm_r, leg_r = 0.042, 0.062
        shoe_w, shoe_l, shoe_h = 0.102, 0.215, 0.088
    elif archetype == "adult_female":
        s = 1.66 / 1.75
        head_rx, head_ry, head_rz = 0.104, 0.118, 0.134
        hip_z, waist_z, mid_z, chest_z, neck_z, head_b, head_t = 0.89, 1.01, 1.18, 1.34, 1.39, 1.43, 1.70
        sh_x, hip_x = 0.164, 0.090
        el_x, wr_x = 0.205, 0.218
        el_z, wr_z, hd_z = 1.10, 0.87, 0.75
        kn_z, ak_z = 0.48, 0.092
        waist_rx, waist_ry = 0.120, 0.090
        chest_rx, chest_ry = 0.144, 0.102
        arm_r, leg_r = 0.045, 0.070
        shoe_w, shoe_l, shoe_h = 0.104, 0.242, 0.092
    else:  # adult_male
        s = 1.0
        head_rx, head_ry, head_rz = 0.110, 0.124, 0.140
        hip_z, waist_z, mid_z, chest_z, neck_z, head_b, head_t = 0.92, 1.05, 1.22, 1.39, 1.44, 1.48, 1.77
        sh_x, hip_x = 0.190, 0.096
        el_x, wr_x = 0.236, 0.250
        el_z, wr_z, hd_z = 1.14, 0.90, 0.77
        kn_z, ak_z = 0.50, 0.096
        waist_rx, waist_ry = 0.138, 0.102
        chest_rx, chest_ry = 0.168, 0.116
        arm_r, leg_r = 0.054, 0.080
        shoe_w, shoe_l, shoe_h = 0.116, 0.268, 0.100

    m_shirt = _mat(f"{name}_Shirt", shirt_rgb, roughness=0.76)
    m_shorts = _mat(f"{name}_Shorts", shorts_rgb, roughness=0.80)
    m_shoe = _mat(f"{name}_Shoe", shoe_rgb, roughness=0.62)
    m_sole = _mat(f"{name}_Sole", sole_rgb, roughness=0.68)
    m_skin = _mat(f"{name}_Skin", skin_rgb, roughness=0.64)
    m_hair = _mat(f"{name}_Hair", hair_rgb, roughness=0.78)
    m_eye = _mat(f"{name}_EyeDark", (0.11, 0.09, 0.08), roughness=0.22)
    m_sclera = _mat(f"{name}_Sclera", (0.91, 0.88, 0.82), roughness=0.32)
    m_iris = _mat(f"{name}_Iris", (0.24, 0.15, 0.09), roughness=0.28)
    m_mouth = _mat(f"{name}_Mouth", (0.62, 0.34, 0.30), roughness=0.58)

    # 1. Universal 19-bone Armature (-Y forward, +Z up)
    arm_data = bpy.data.armatures.new(f"{name}_Rig")
    arm_obj = bpy.data.objects.new(name, arm_data)
    if engine_id:
        arm_obj["engine_id"] = engine_id
    arm_obj.rotation_mode = "XYZ"
    _link(arm_obj, col)

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones
    fwd = Vector((0.0, -1.0, 0.0))

    def add_bone(bname, head, tail, parent=None, connect=False):
        b = eb.new(bname)
        b.head = Vector(head)
        b.tail = Vector(tail)
        b.align_roll(fwd)
        if parent:
            b.parent = eb[parent]
            b.use_connect = connect
        return b

    add_bone("root", (0, 0, 0), (0, -0.22 * s, 0))
    add_bone("hips", (0, 0, hip_z), (0, 0, waist_z), "root")
    add_bone("spine", (0, 0, waist_z), (0, 0, mid_z), "hips", True)
    add_bone("chest", (0, 0, mid_z), (0, 0, chest_z), "spine", True)
    add_bone("neck", (0, 0, chest_z), (0, 0, head_b), "chest", True)
    add_bone("head", (0, 0, head_b), (0, 0, head_t), "neck", True)
    add_bone("jaw", (0, -0.02, head_b + 0.045 * s), (0, -0.09, head_b + 0.03 * s), "head")

    for side, sx in (("R", -1.0), ("L", 1.0)):
        add_bone(f"upper_arm_{side}", (sx * sh_x, 0, chest_z - 0.03 * s), (sx * el_x, 0.01 * s, el_z), "chest")
        add_bone(f"forearm_{side}", (sx * el_x, 0.01 * s, el_z), (sx * wr_x, -0.025 * s, wr_z), f"upper_arm_{side}", True)
        add_bone(f"hand_{side}", (sx * wr_x, -0.025 * s, wr_z), (sx * wr_x, -0.035 * s, hd_z), f"forearm_{side}", True)
        add_bone(f"thigh_{side}", (sx * hip_x, 0, hip_z), (sx * hip_x, 0, kn_z), "hips")
        add_bone(f"shin_{side}", (sx * hip_x, 0, kn_z), (sx * hip_x, 0, ak_z), f"thigh_{side}", True)
        add_bone(f"foot_{side}", (sx * hip_x, 0, ak_z), (sx * hip_x, -0.15 * s, 0.02 * s), f"shin_{side}", True)

    bpy.ops.object.mode_set(mode="OBJECT")

    # 2. Relaxed A-Line Torso Shirt + Sculpted Neck Collar (continuous sloped shoulders)
    torso_rings = [
        _oval_ring(0, 0, waist_z - 0.058 * s, waist_rx * 1.18, waist_ry * 1.18, 14, facet_jitter=0.028),
        _oval_ring(0, 0, waist_z + 0.015 * s, waist_rx * 1.08, waist_ry * 1.08, 14, phase_rad=math.pi / 14, facet_jitter=0.025),
        _oval_ring(0, 0, mid_z, (waist_rx + chest_rx) * 0.52, (waist_ry + chest_ry) * 0.52, 14, facet_jitter=0.025),
        _oval_ring(0, 0, chest_z - 0.035 * s, chest_rx * 1.02, chest_ry * 1.02, 14, phase_rad=math.pi / 14, facet_jitter=0.022),
        _oval_ring(0, 0, chest_z + 0.008 * s, chest_rx * 0.78, chest_ry * 0.84, 14),
        _oval_ring(0, 0, chest_z + 0.032 * s, 0.078 * s, 0.074 * s, 14),
    ]
    torso_obj = _faceted_obj(f"{name}_TorsoShirt", _bm_loft(torso_rings), col, m_shirt)
    _weight_z_blend(torso_obj, arm_obj, waist_z - 0.01 * s, "spine", chest_z - 0.02 * s, "chest")

    # Collar rim hugging the neck
    collar_rings = [
        _oval_ring(0, 0, chest_z + 0.022 * s, 0.084 * s, 0.080 * s, 12),
        _oval_ring(0, -0.004 * s, chest_z + 0.048 * s, 0.074 * s, 0.072 * s, 12),
        _oval_ring(0, 0, chest_z + 0.038 * s, 0.056 * s, 0.056 * s, 12),
    ]
    _weight_single(_faceted_obj(f"{name}_Collar", _bm_loft(collar_rings), col, m_shirt), arm_obj, "chest")

    # Pelvis shorts (smooth transition into relaxed shorts legs)
    pelvis_rings = [
        _oval_ring(0, 0, hip_z - 0.055 * s, waist_rx * 1.14, waist_ry * 1.12, 12, facet_jitter=0.022),
        _oval_ring(0, 0, hip_z + 0.012 * s, waist_rx * 1.15, waist_ry * 1.12, 12, phase_rad=math.pi / 12, facet_jitter=0.022),
        _oval_ring(0, 0, waist_z + 0.010 * s, waist_rx * 1.04, waist_ry * 1.04, 12),
    ]
    _weight_single(_faceted_obj(f"{name}_PelvisShorts", _bm_loft(pelvis_rings), col, m_shorts), arm_obj, "hips")

    # Sturdy short neck
    neck_rings = [
        _oval_ring(0, 0, chest_z + 0.010 * s, 0.060 * s, 0.058 * s, 10),
        _oval_ring(0, 0, head_b + 0.035 * s, 0.056 * s, 0.054 * s, 10),
    ]
    _weight_single(_faceted_obj(f"{name}_Neck", _bm_loft(neck_rings), col, m_skin), arm_obj, "neck")

    # 3. Sculpted Oval Storybook Head (forward chin, cheek volume, nose bridge, C-ears)
    hz = (head_b + head_t) * 0.5
    h_span = head_t - head_b
    # More section density around jaw, cheekbones, eye sockets and forehead
    # keeps the silhouette readable while retaining deliberately planar facets.
    head_profile = [
        (0.00, -0.026 * s, 0.34, 0.42, 1.05, 0.88),
        (0.07, -0.025 * s, 0.53, 0.62, 1.08, 0.89),
        (0.14, -0.021 * s, 0.73, 0.82, 1.08, 0.91),
        (0.23, -0.016 * s, 0.86, 0.92, 1.06, 0.93),
        (0.32, -0.010 * s, 0.95, 0.98, 1.03, 0.96),
        (0.42, -0.005 * s, 1.00, 1.00, 1.00, 0.98),
        (0.52, -0.001 * s, 1.00, 1.00, 0.99, 0.99),
        (0.64, 0.002 * s, 0.98, 0.98, 0.98, 1.00),
        (0.75, 0.005 * s, 0.91, 0.93, 0.98, 1.00),
        (0.84, 0.008 * s, 0.80, 0.84, 0.98, 1.00),
        (0.92, 0.010 * s, 0.61, 0.66, 0.99, 1.00),
        (0.97, 0.012 * s, 0.38, 0.42, 1.00, 1.00),
    ]
    head_rings = [
        _oval_ring(0, cy_off, head_b + zf * h_span, head_rx * rx_f, head_ry * ry_f,
                   18, front_scale=fs, back_scale=bs,
                   phase_rad=math.pi / 18 if i % 2 else 0.0)
        for i, (zf, cy_off, rx_f, ry_f, fs, bs) in enumerate(head_profile)
    ]
    bm_head = _bm_loft(head_rings)
    # Sculpted rounded ears on sides (YZ-oriented, no spikes!)
    for sx in (-1.0, 1.0):
        _add_ico(bm_head, (sx * (head_rx * 0.96), 0.016 * s, hz - 0.008 * s), (0.015 * s, 0.022 * s, 0.032 * s), subdiv=2)
    _weight_single(_faceted_obj(f"{name}_Head", bm_head, col, m_skin), arm_obj, "head")

    # Surface-oriented eyes with visible sclera, iris, pupil and eyelid rims.
    bm_sclera = bmesh.new()
    bm_irises = bmesh.new()
    bm_pupils = bmesh.new()
    bm_lids = bmesh.new()
    bm_brows = bmesh.new()
    for sx in (-1.0, 1.0):
        ex = sx * (0.046 * (1.05 if archetype == "child" else 1.0) * s)
        ey = -(head_ry * 0.96)
        ez = hz + 0.008 * s
        er = (0.021 if archetype == "child" else 0.016) * s
        _add_ico(bm_sclera, (ex, ey - 0.001 * s, ez),
                 (er * 0.88, er * 0.48, er * 1.10), subdiv=2)
        _add_ico(bm_irises, (ex, ey - er * 0.43, ez - er * 0.02),
                 (er * 0.39, er * 0.20, er * 0.48), subdiv=2)
        _add_ico(bm_pupils, (ex, ey - er * 0.59, ez - er * 0.02),
                 (er * 0.20, er * 0.12, er * 0.29), subdiv=1)
        for upper in (True, False):
            zoff = er * (0.83 if upper else -0.83)
            _add_lock(
                bm_lids,
                Vector((ex - er * 0.92, ey - er * 0.34, ez + zoff * 0.12)),
                Vector((ex + er * 0.92, ey - er * 0.34, ez + zoff * 0.12)),
                0.0038 * s, 0.0032 * s, segs=5, mid_scale=0.72,
            )
        _add_lock(
            bm_brows,
            Vector((ex - sx * er * 1.45, ey - 0.010 * s, ez + er * 1.55)),
            Vector((ex + sx * er * 1.45, ey - 0.010 * s, ez + er * 1.70)),
            0.0075 * s, 0.0065 * s, segs=6,
        )
    _weight_single(_faceted_obj(f"{name}_Sclera", bm_sclera, col, m_sclera), arm_obj, "head")
    _weight_single(_faceted_obj(f"{name}_Iris", bm_irises, col, m_iris), arm_obj, "head")
    _weight_single(_faceted_obj(f"{name}_Pupils", bm_pupils, col, m_eye), arm_obj, "head")
    _weight_single(_faceted_obj(f"{name}_Eyelids", bm_lids, col, m_skin), arm_obj, "head")
    _weight_single(_faceted_obj(f"{name}_Brows", bm_brows, col, m_hair), arm_obj, "head")

    # Tapered bridge ending in a wider, faceted nose tip instead of a cube.
    bm_nose = bmesh.new()
    _add_lock(
        bm_nose,
        Vector((0, -(head_ry * 0.94), hz + 0.028 * s)),
        Vector((0, -(head_ry * 1.20), hz - 0.030 * s)),
        0.013 * s, 0.014 * s, segs=7, mid_scale=1.12,
    )
    _weight_single(_faceted_obj(f"{name}_Nose", bm_nose, col, m_skin), arm_obj, "head")

    # Shallow curved lip line with a little volume, not a rectangular plate.
    bm_mouth = bmesh.new()
    _add_lock(
        bm_mouth,
        Vector((-0.025 * s, -(head_ry * 1.04), hz - 0.058 * s)),
        Vector((0.025 * s, -(head_ry * 1.04), hz - 0.058 * s)),
        0.0045 * s, 0.0040 * s, segs=6, mid_scale=1.15,
    )
    _weight_single(_faceted_obj(f"{name}_Mouth", bm_mouth, col, m_mouth), arm_obj, "jaw")

    # Sculpted Layered Hair (sits outside skull, visible triangular bangs + sideburns + crown tufts!)
    bm_hair = bmesh.new()
    hair_rings = [
        _oval_ring(0, 0.028 * s, hz - 0.03 * s, head_rx * 1.06, head_ry * 1.00, 14, front_scale=0.45, back_scale=1.10),
        _oval_ring(0, 0.020 * s, hz + head_rz * 0.24, head_rx * 1.13, head_ry * 1.10, 14, front_scale=0.82, back_scale=1.12, phase_rad=math.pi / 14, facet_jitter=0.02),
        _oval_ring(0, 0.012 * s, hz + head_rz * 0.58, head_rx * 1.12, head_ry * 1.10, 14, front_scale=0.98, back_scale=1.10, facet_jitter=0.02),
        _oval_ring(0, 0.008 * s, hz + head_rz * 0.88, head_rx * 0.92, head_ry * 0.94, 14, phase_rad=math.pi / 14),
        _oval_ring(0, 0.008 * s, hz + head_rz * 1.10, head_rx * 0.44, head_ry * 0.46, 14),
    ]
    _merge_bm(bm_hair, _bm_loft(hair_rings))

    # Sideburns in front of ears
    for sx in (-1.0, 1.0):
        _add_lock(bm_hair, Vector((sx * head_rx * 0.98, -0.015 * s, hz + 0.04 * s)), Vector((sx * head_rx * 0.98, -0.018 * s, hz - 0.032 * s)), 0.020 * s, 0.022 * s, segs=6)

    if hair_style == "short_bangs":
        # Distinct layered bangs sweeping over the forehead (reference style!)
        bang_specs = [
            ((-0.072, -0.088, 0.095), (-0.098, -0.132, 0.036), 0.032, 0.026),
            ((-0.032, -0.112, 0.115), (-0.056, -0.156, 0.044), 0.036, 0.028),
            ((0.014, -0.118, 0.120), (-0.006, -0.162, 0.038), 0.038, 0.028),
            ((0.056, -0.104, 0.110), (0.048, -0.148, 0.046), 0.034, 0.026),
            ((0.084, -0.078, 0.092), (0.100, -0.124, 0.038), 0.030, 0.024),
            # Crown/back cowlick tufts
            ((-0.022, 0.082, 0.122), (-0.046, 0.132, 0.168), 0.024, 0.018),
            ((0.018, 0.088, 0.118), (0.034, 0.138, 0.158), 0.022, 0.016),
        ]
        for b_pt, t_pt, rx_l, ry_l in bang_specs:
            _add_lock(bm_hair, Vector((b_pt[0] * s, b_pt[1] * s, hz + b_pt[2] * s)), Vector((t_pt[0] * s, t_pt[1] * s, hz + t_pt[2] * s)), rx_l * s, ry_l * s, segs=6)
    elif hair_style == "quiff":
        _add_lock(bm_hair, Vector((0.0, 0.01 * s, hz + head_rz * 0.88)), Vector((0.0, -0.135 * s, hz + head_rz * 1.24)), 0.070 * s, 0.045 * s, segs=8)
        _add_lock(bm_hair, Vector((-0.042 * s, -0.02 * s, hz + head_rz * 0.82)), Vector((-0.052 * s, -0.122 * s, hz + head_rz * 1.10)), 0.040 * s, 0.028 * s, segs=6)
        _add_lock(bm_hair, Vector((0.042 * s, -0.02 * s, hz + head_rz * 0.82)), Vector((0.052 * s, -0.122 * s, hz + head_rz * 1.10)), 0.040 * s, 0.028 * s, segs=6)
    elif hair_style in ("ponytail", "bun"):
        _add_ico(bm_hair, (0.0, head_ry * 1.16, hz + 0.02 * s), (0.048 * s, 0.054 * s, 0.048 * s), subdiv=2)
        if hair_style == "ponytail":
            _add_lock(bm_hair, Vector((0.0, head_ry * 1.12, hz + 0.02 * s)), Vector((0.0, head_ry * 1.54, hz - 0.18 * s)), 0.044 * s, 0.036 * s, segs=8)
    _weight_single(_faceted_obj(f"{name}_Hair", bm_hair, col, m_hair), arm_obj, "head")

    # 4. Natural Angled Sleeves, Arms, Chunky Hands, Relaxed Shorts, Legs & Sneakers
    for side, sx in (("R", -1.0), ("L", 1.0)):
        ax = sx * sh_x
        ex = sx * el_x
        wx = sx * wr_x
        sh_z = chest_z - 0.030 * s

        # Relaxed Sleeve (flows seamlessly from sloped shoulder, angled outward along arm)
        sl_rings = [
            _oval_ring(ax - sx * 0.046 * s, 0, sh_z + 0.010 * s, arm_r * 1.06, arm_r * 1.18, 10),
            _oval_ring(ax + (ex - ax) * 0.25, 0.002 * s, sh_z - 0.050 * s, arm_r * 1.24, arm_r * 1.26, 10, phase_rad=math.pi / 10, facet_jitter=0.02),
            _oval_ring(ax + (ex - ax) * 0.54, 0.005 * s, sh_z - 0.115 * s, arm_r * 1.26, arm_r * 1.28, 10),
        ]
        _weight_single(_faceted_obj(f"{name}_Sleeve_{side}", _bm_loft(sl_rings), col, m_shirt), arm_obj, f"upper_arm_{side}")

        # Upper arm (tucked cleanly inside sleeve)
        ua_rings = [
            _oval_ring(ax, 0, sh_z - 0.042 * s, arm_r * 0.78, arm_r * 0.78, 10),
            _oval_ring((ax + ex) * 0.5, 0.005 * s, (sh_z + el_z) * 0.5, arm_r * 0.96, arm_r * 0.96, 10, phase_rad=math.pi / 10, facet_jitter=0.02),
            _oval_ring(ex, 0.010 * s, el_z, arm_r * 0.90, arm_r * 0.90, 10),
        ]
        _weight_single(_faceted_obj(f"{name}_UpperArm_{side}", _bm_loft(ua_rings), col, m_skin), arm_obj, f"upper_arm_{side}")

        # Forearm (natural slight forward bend)
        fa_rings = [
            _oval_ring(ex, 0.010 * s, el_z + 0.015 * s, arm_r * 0.92, arm_r * 0.92, 10),
            _oval_ring((ex + wx) * 0.5, -0.008 * s, (el_z + wr_z) * 0.5, arm_r * 0.88, arm_r * 0.88, 10, phase_rad=math.pi / 10, facet_jitter=0.02),
            _oval_ring(wx, -0.025 * s, wr_z, arm_r * 0.76, arm_r * 0.74, 10),
        ]
        _weight_single(_faceted_obj(f"{name}_Forearm_{side}", _bm_loft(fa_rings), col, m_skin), arm_obj, f"forearm_{side}")

        # Chunky Stylized Hand + Thumb
        bm_hd = bmesh.new()
        hd_rings = [
            _oval_ring(wx, -0.025 * s, wr_z + 0.006 * s, 0.024 * s, 0.030 * s, 8),
            _oval_ring(wx, -0.028 * s, (wr_z + hd_z) * 0.5 + 0.010 * s, 0.026 * s, 0.038 * s, 8, phase_rad=math.pi / 8),
            _oval_ring(wx - sx * 0.005 * s, -0.034 * s, hd_z + 0.016 * s, 0.022 * s, 0.034 * s, 8),
            _oval_ring(wx - sx * 0.008 * s, -0.038 * s, hd_z, 0.014 * s, 0.022 * s, 8),
        ]
        _merge_bm(bm_hd, _bm_loft(hd_rings))
        _add_lock(bm_hd, Vector((wx - sx * 0.014 * s, -0.044 * s, wr_z - 0.010 * s)), Vector((wx - sx * 0.026 * s, -0.068 * s, wr_z - 0.048 * s)), 0.014 * s, 0.014 * s, segs=6)
        # Four distinct tapered fingers. They share the hand bone in this
        # 19-bone rig; the geometry is separated for later rig refinement.
        finger_lengths = (0.043, 0.052, 0.049, 0.040)
        for finger_index, finger_length in enumerate(finger_lengths):
            offset = (finger_index - 1.5) * 0.012 * s
            root = Vector((wx + offset, -0.047 * s, hd_z + 0.006 * s))
            tip = Vector((wx + offset + sx * (finger_index - 1.5) * 0.0015 * s,
                          -0.051 * s, hd_z - finger_length))
            radius = (0.0062, 0.0068, 0.0064, 0.0054)[finger_index] * s
            _add_lock(bm_hd, root, tip, radius, radius * 0.88, segs=6, mid_scale=0.92)
        _weight_single(_faceted_obj(f"{name}_Hand_{side}", bm_hd, col, m_skin), arm_obj, f"hand_{side}")

        # Relaxed A-Line Shorts Leg (flares gently over thigh, clean open hem)
        lx = sx * hip_x
        sh_rings = [
            _oval_ring(lx * 0.92, 0, hip_z + 0.018 * s, leg_r * 1.15, leg_r * 1.18, 12),
            _oval_ring(lx * 0.98, 0, (hip_z + kn_z) * 0.5 + 0.045 * s, leg_r * 1.22, leg_r * 1.24, 12, phase_rad=math.pi / 12, facet_jitter=0.025),
            _oval_ring(lx, 0, (hip_z + kn_z) * 0.5 - 0.005 * s, leg_r * 1.26, leg_r * 1.28, 12, facet_jitter=0.025),
            _oval_ring(lx, 0, (hip_z + kn_z) * 0.5 - 0.022 * s, leg_r * 1.18, leg_r * 1.20, 12),
        ]
        _weight_single(_faceted_obj(f"{name}_ShortsLeg_{side}", _bm_loft(sh_rings), col, m_shorts), arm_obj, f"thigh_{side}")

        # Thigh (tucked inside shorts)
        th_rings = [
            _oval_ring(lx, 0, hip_z - 0.015 * s, leg_r * 0.88, leg_r * 0.88, 12),
            _oval_ring(lx, 0, (hip_z + kn_z) * 0.5, leg_r * 0.94, leg_r * 0.94, 12, phase_rad=math.pi / 12, facet_jitter=0.02),
            _oval_ring(lx, 0, kn_z - 0.01 * s, leg_r * 0.88, leg_r * 0.88, 12),
        ]
        _weight_single(_faceted_obj(f"{name}_Thigh_{side}", _bm_loft(th_rings), col, m_skin), arm_obj, f"thigh_{side}")

        # Shin (proportional knee -> calf -> ankle)
        sk_rings = [
            _oval_ring(lx, 0, kn_z + 0.015 * s, leg_r * 0.88, leg_r * 0.88, 12),
            _oval_ring(lx, 0.008 * s, (kn_z + ak_z) * 0.5 + 0.03 * s, leg_r * 0.88, leg_r * 0.92, 12, phase_rad=math.pi / 12, facet_jitter=0.02),
            _oval_ring(lx, 0, ak_z + 0.085 * s, leg_r * 0.72, leg_r * 0.72, 12),
        ]
        _weight_single(_faceted_obj(f"{name}_Shin_{side}", _bm_loft(sk_rings), col, m_skin), arm_obj, f"shin_{side}")

        # Visible Sock Cuff
        so_rings = [
            _oval_ring(lx, 0, ak_z + 0.095 * s, leg_r * 0.80, leg_r * 0.80, 12),
            _oval_ring(lx, 0, ak_z + 0.060 * s, leg_r * 0.78, leg_r * 0.78, 12, phase_rad=math.pi / 12),
            _oval_ring(lx, 0, ak_z, leg_r * 0.74, leg_r * 0.74, 12),
        ]
        _weight_single(_faceted_obj(f"{name}_Sock_{side}", _bm_loft(so_rings), col, m_sole), arm_obj, f"shin_{side}")

        # Chunky Stylized Sneaker/Boot Upper + Contoured Sole (grounded at Z = 0.0)
        shoe_upper_rings = [
            _oval_ring(lx, -0.052 * s, shoe_h * 0.28, shoe_w * 0.54, shoe_l * 0.52, 12, front_scale=1.10, back_scale=0.90),
            _oval_ring(lx, -0.048 * s, shoe_h * 0.58, shoe_w * 0.50, shoe_l * 0.48, 12, front_scale=1.06, back_scale=0.88, phase_rad=math.pi / 12),
            _oval_ring(lx, -0.020 * s, shoe_h * 0.88, shoe_w * 0.46, shoe_l * 0.34, 12, front_scale=0.92, back_scale=0.88),
            _oval_ring(lx, -0.004 * s, shoe_h * 1.12, shoe_w * 0.42, shoe_l * 0.24, 12),
        ]
        _weight_single(_faceted_obj(f"{name}_ShoeUpper_{side}", _bm_loft(shoe_upper_rings), col, m_shoe), arm_obj, f"foot_{side}")

        shoe_sole_rings = [
            _oval_ring(lx, -0.052 * s, 0.0, shoe_w * 0.58, shoe_l * 0.55, 12, front_scale=1.10, back_scale=0.92),
            _oval_ring(lx, -0.052 * s, shoe_h * 0.32, shoe_w * 0.58, shoe_l * 0.55, 12, front_scale=1.10, back_scale=0.92),
        ]
        _weight_single(_faceted_obj(f"{name}_ShoeSole_{side}", _bm_loft(shoe_sole_rings), col, m_sole), arm_obj, f"foot_{side}")

    return arm_obj


# ---------------------------------------------------------------------------
# Stylized Faceted Pine Tree & Rocks (Reference Style)
# ---------------------------------------------------------------------------

def build_stylized_pine_tree(name: str, col, height: float = 3.8, seed: int = 1):
    m_trunk = _mat("Lib_PineTrunk", (0.34, 0.22, 0.13), roughness=0.88)
    m_foliage = _mat("Lib_PineGreen", (0.22, 0.40, 0.22), roughness=0.82)

    parent = bpy.data.objects.new(name, None)
    _link(parent, col)

    bm_t = bmesh.new()
    bmesh.ops.create_cone(bm_t, cap_ends=True, cap_tris=False, segments=9, radius1=0.14 * (height / 3.8), radius2=0.06 * (height / 3.8), depth=height * 0.52)
    bmesh.ops.translate(bm_t, verts=bm_t.verts, vec=Vector((0, 0, height * 0.26)))
    trunk = _faceted_obj(f"{name}_Trunk", bm_t, col, m_trunk)
    trunk.parent = parent

    bm_f = bmesh.new()
    tiers = [
        (0.32, 0.96, 1.15),
        (0.50, 0.80, 1.05),
        (0.68, 0.62, 0.95),
        (0.84, 0.42, 0.80),
    ]
    for idx, (zf, rad, dep) in enumerate(tiers):
        b_tier = bmesh.new()
        bmesh.ops.create_cone(
            b_tier,
            cap_ends=True,
            cap_tris=False,
            segments=10,
            radius1=rad * (height / 3.8),
            radius2=0.03,
            depth=dep * (height / 3.8),
        )
        for vi, v in enumerate(b_tier.verts):
            if v.co.z < 0.0:
                n = math.sin((vi + 1) * 9.7 + (idx + seed) * 3.1)
                v.co.z += n * 0.04 * (height / 3.8)
                v.co.x *= 1.0 + n * 0.06
                v.co.y *= 1.0 - n * 0.06
        rm = Euler((0.0, 0.0, (idx + seed) * 0.45), "XYZ").to_matrix()
        bmesh.ops.rotate(b_tier, verts=b_tier.verts, cent=Vector((0, 0, 0)), matrix=rm)
        bmesh.ops.translate(b_tier, verts=b_tier.verts, vec=Vector((0, 0, height * (zf + 0.12))))
        _merge_bm(bm_f, b_tier)
    fol = _faceted_obj(f"{name}_Foliage", bm_f, col, m_foliage)
    fol.parent = parent
    return parent


def _clear_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        bpy.data.meshes.remove(m, do_unlink=True)
    for a in list(bpy.data.armatures):
        bpy.data.armatures.remove(a, do_unlink=True)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat, do_unlink=True)


def generate_library_files():
    LIB_DIR.mkdir(parents=True, exist_ok=True)
    specs = [
        ("stylized_child_rigged.blend", "ChildBase", dict(archetype="child", hair_style="short_bangs", shirt_rgb=(0.10, 0.40, 0.88), shorts_rgb=(0.18, 0.28, 0.44), shoe_rgb=(0.86, 0.16, 0.18))),
        ("stylized_adult_male_rigged.blend", "AdultMaleBase", dict(archetype="adult_male", hair_style="quiff", shirt_rgb=(0.95, 0.44, 0.10), shorts_rgb=(0.44, 0.14, 0.16), shoe_rgb=(0.88, 0.18, 0.18))),
        ("stylized_adult_female_rigged.blend", "AdultFemaleBase", dict(archetype="adult_female", hair_style="ponytail", shirt_rgb=(0.84, 0.26, 0.36), shorts_rgb=(0.16, 0.20, 0.28), shoe_rgb=(0.90, 0.90, 0.92))),
    ]
    for fname, cname, kwargs in specs:
        _clear_scene()
        col = _col(cname)
        build_stylized_character(cname, col, **kwargs)
        bpy.ops.wm.save_as_mainfile(filepath=str((LIB_DIR / fname).resolve()))
        print("SAVED_LIB:", fname)

    _clear_scene()
    col_p = _col("PineAndProps")
    build_stylized_pine_tree("StylizedPineTree", col_p, height=3.8, seed=1)
    m_rock = _mat("Lib_RockGrey", (0.48, 0.49, 0.50), roughness=0.88)
    bm_r = bmesh.new()
    _add_ico(bm_r, (3.0, 0, 0.22), (0.44, 0.36, 0.28), subdiv=2, jitter=0.14, seed=7)
    _faceted_obj("StylizedBoulder", bm_r, col_p, m_rock)
    bpy.ops.wm.save_as_mainfile(filepath=str((LIB_DIR / "stylized_pine_and_props.blend").resolve()))
    print("SAVED_LIB: stylized_pine_and_props.blend")


if __name__ == "__main__":
    generate_library_files()
