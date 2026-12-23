"""Whole-body reference character foundation and reusable scene library.

The active character builder starts from the complete vendored MakeHuman CC0
body mesh. One uniform source-to-target scale preserves the whole-body
proportions; controlled decimation and flat shading establish the initial
faceted style. Facial details, hair, clothing, and anatomical rig weights are
deliberately deferred until the complete silhouette and polygon density pass
visual review. Character orientation is -Y forward and +Z up.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

from character_spec import CharacterSpec, resolve_profile
from character_geometry import add_ellipsoid, add_tapered_form, loft_rings, oval_ring
from character_assembly import finalize_character_assembly
from character_parts import (
    build_chunky_hair_bmesh,
    torso_clothing_rings,
    trouser_leg_rings,
    hand_bmesh,
    make_fused_bmesh_object,
    sneaker_upper_rings,
    sneaker_sole_rings,
)
from human_basemesh import create_reference_body, create_reference_head, create_reference_hair_cap
from character_geometry import tube_path_bmesh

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
    obj["character_component"] = name
    obj["character_geometry_style"] = "faceted"
    _link(obj, col)
    return obj


def _bm_loft(rings_pts: list[list[Vector]], cap_start: bool = True, cap_end: bool = True) -> bmesh.types.BMesh:
    return loft_rings(rings_pts, cap_start=cap_start, cap_end=cap_end)


def _merge_bm(dst: bmesh.types.BMesh, src: bmesh.types.BMesh):
    m_tmp = bpy.data.meshes.new("_tmp_merge")
    src.to_mesh(m_tmp)
    src.free()
    dst.from_mesh(m_tmp)
    bpy.data.meshes.remove(m_tmp)


def _oval_ring(cx, cy, cz, rx, ry, segs=12, front_scale=1.0, back_scale=1.0,
               tilt_x_deg=0.0, tilt_y_deg=0.0, phase_rad=0.0, facet_jitter=0.0):
    return oval_ring(cx, cy, cz, rx, ry, segs, front_scale, back_scale,
                     tilt_x_deg, tilt_y_deg, phase_rad, facet_jitter)


def _add_ico(bm, center, scale, subdiv=2, jitter=0.0, seed=1):
    add_ellipsoid(bm, center, scale, subdivisions=subdiv, jitter=jitter,
                  seed=seed, merge_bmesh=_merge_bm)


def _add_lock(bm, base, tip, rx, ry, segs=6, mid_scale=0.85):
    add_tapered_form(bm, base, tip, rx, ry, segments=segs,
                     mid_scale=mid_scale, merge_bmesh=_merge_bm)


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
# Reusable Faceted Character Builder (19-bone rig, Anatomical Volume Workflow)
# ---------------------------------------------------------------------------

def _build_legacy_stylized_character(
    name: str,
    col,
    *,
    archetype: str = "child",  # "child" | "adult_male" | "adult_female"
    hair_style: str = "short_bangs",  # "short_bangs" | "quiff" | "ponytail" | "bun"
    shirt_rgb=(0.10, 0.40, 0.88),
    trousers_rgb=(0.18, 0.28, 0.44),
    shorts_rgb=None,
    shoe_rgb=(0.86, 0.16, 0.18),
    sole_rgb=(0.94, 0.94, 0.92),
    skin_rgb=(0.94, 0.76, 0.63),
    hair_rgb=(0.30, 0.18, 0.11),
    engine_id: str | None = None,
    spec: CharacterSpec | dict | None = None,
):
    if shorts_rgb is not None:
        trousers_rgb = shorts_rgb
    if spec is None:
        spec = CharacterSpec(
            archetype=archetype, hair_style=hair_style,
            shirt_rgb=tuple(shirt_rgb), trousers_rgb=tuple(trousers_rgb),
            shoe_rgb=tuple(shoe_rgb), skin_rgb=tuple(skin_rgb), hair_rgb=tuple(hair_rgb),
        ).validated()
    elif isinstance(spec, dict):
        merged_spec = {
            "archetype": archetype, "hair_style": hair_style,
            "shirt_rgb": tuple(shirt_rgb), "trousers_rgb": tuple(trousers_rgb),
            "shoe_rgb": tuple(shoe_rgb), "sole_rgb": tuple(sole_rgb),
            "skin_rgb": tuple(skin_rgb), "hair_rgb": tuple(hair_rgb),
        }
        merged_spec.update(spec)
        spec = CharacterSpec.from_mapping(merged_spec)
    elif not isinstance(spec, CharacterSpec):
        raise TypeError("spec must be a CharacterSpec or mapping.")
    else:
        spec.validated()

    archetype, hair_style = spec.archetype, spec.hair_style
    shirt_rgb, trousers_rgb = spec.shirt_rgb, spec.trousers_rgb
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

    m_shirt = _mat(f"{name}_Shirt", shirt_rgb, roughness=0.76)
    m_trousers = _mat(f"{name}_Trousers", trousers_rgb, roughness=0.80)
    m_shoe = _mat(f"{name}_Shoe", shoe_rgb, roughness=0.62)
    m_sole = _mat(f"{name}_Sole", sole_rgb, roughness=0.68)
    m_skin = _mat(f"{name}_Skin", skin_rgb, roughness=0.64)
    m_hair = _mat(f"{name}_Hair", hair_rgb, roughness=0.78)
    m_eye = _mat(f"{name}_EyeDark", (0.11, 0.09, 0.08), roughness=0.22)
    m_sclera = _mat(f"{name}_Sclera", (0.91, 0.88, 0.82), roughness=0.32)
    m_iris = _mat(f"{name}_Iris", (0.24, 0.15, 0.09), roughness=0.28)
    m_mouth = _mat(f"{name}_Mouth", (0.30, 0.095, 0.075), roughness=0.58)

    # 1. Reusable 19-bone Armature (-Y forward, +Z up)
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

    # 2. Shaped upper torso shell with sloped shoulders and a fitted collar
    torso_rings = torso_clothing_rings(
        waist_z, mid_z, chest_z, waist_rx, waist_ry, chest_rx, chest_ry, scale=s
    )
    torso_obj = _faceted_obj(f"{name}_TorsoShirt", _bm_loft(torso_rings), col, m_shirt)
    _weight_z_blend(torso_obj, arm_obj, waist_z - 0.01 * s, "spine", chest_z - 0.02 * s, "chest")

    # Collar rim hugging the neck
    collar_rings = [
        _oval_ring(0, 0, chest_z + 0.022 * s, 0.084 * s, 0.080 * s, 12),
        _oval_ring(0, -0.004 * s, chest_z + 0.048 * s, 0.074 * s, 0.072 * s, 12),
        _oval_ring(0, 0, chest_z + 0.038 * s, 0.056 * s, 0.056 * s, 12),
    ]
    _weight_single(_faceted_obj(f"{name}_Collar", _bm_loft(collar_rings), col, m_shirt), arm_obj, "chest")

    # Trouser seat and waistband (continuous overlap with the full-length legs)
    pelvis_rings = [
        _oval_ring(0, 0, hip_z - 0.045 * s, waist_rx * 1.04, waist_ry * 1.04, 12, facet_jitter=0.0),
        _oval_ring(0, 0, hip_z + 0.018 * s, waist_rx * 1.06, waist_ry * 1.05, 12, phase_rad=math.pi / 12, facet_jitter=0.0),
        _oval_ring(0, 0, waist_z + 0.010 * s, waist_rx * 1.04, waist_ry * 1.04, 12),
    ]
    _weight_single(_faceted_obj(f"{name}_TrouserSeat", _bm_loft(pelvis_rings), col, m_trousers), arm_obj, "hips")

    # Shaped neck with shoulder connection
    neck_rings = [
        _oval_ring(0, 0, chest_z + 0.010 * s, 0.060 * s, 0.058 * s, 10),
        _oval_ring(0, 0, head_b + 0.035 * s, 0.056 * s, 0.054 * s, 10),
    ]
    _weight_single(_faceted_obj(f"{name}_Neck", _bm_loft(neck_rings), col, m_skin), arm_obj, "neck")

    # 3. Reference head extracted from the original MakeHuman base topology.
    # This replaces the oversized fused ellipsoid head and preserves real human
    # facial transitions, ears, jaw, and nose as one continuous surface.
    head_obj, head_transform = create_reference_head(
        f"{name}_Head",
        col,
        m_skin,
        head_b=head_b,
        head_t=head_t,
        head_rx=head_rx,
        head_ry=head_ry,
    )
    _weight_single(head_obj, arm_obj, "head")

    def face_surface_y(x, z):
        origin = Vector((float(x), -1.0, float(z)))
        hit, location, _normal, _face_index = head_obj.ray_cast(
            origin, Vector((0.0, 1.0, 0.0))
        )
        if not hit:
            raise RuntimeError(
                f"{name}: could not find the front head surface at x={x:.4f}, z={z:.4f}."
            )
        return location.y

    # 4. Large readable eyes, curved lids, and shaped brows.
    bm_sclera = bmesh.new()
    bm_irises = bmesh.new()
    bm_pupils = bmesh.new()
    bm_lids = bmesh.new()
    bm_brows = bmesh.new()
    for sx in (-1.0, 1.0):
        ex = sx * head_rx * 0.34
        # Small almond-shaped eyes sit in the source mesh's actual eye region.
        ez = head_b + (head_t - head_b) * 0.54
        er = head_rx * 0.105
        ey = face_surface_y(ex, ez) + er * 0.20
        _add_ico(bm_sclera, (ex, ey, ez),
                 (er * 1.20, er * 0.22, er * 0.68), subdiv=2)
        _add_ico(bm_irises, (ex, ey - er * 0.12, ez - er * 0.015),
                 (er * 0.42, er * 0.13, er * 0.48), subdiv=2)
        _add_ico(bm_pupils, (ex, ey - er * 0.20, ez - er * 0.015),
                 (er * 0.20, er * 0.085, er * 0.28), subdiv=1)

        upper_lid = [
            Vector((ex - er * 1.12, ey - er * 0.20, ez + er * 0.15)),
            Vector((ex, ey - er * 0.48, ez + er * 0.88)),
            Vector((ex + er * 1.12, ey - er * 0.20, ez + er * 0.15)),
        ]
        lower_lid = [
            Vector((ex - er * 1.08, ey - er * 0.18, ez - er * 0.12)),
            Vector((ex, ey - er * 0.28, ez - er * 0.78)),
            Vector((ex + er * 1.08, ey - er * 0.18, ez - er * 0.12)),
        ]
        _merge_bm(bm_lids, tube_path_bmesh(upper_lid, 0.0038 * s, 0.0030 * s, segments=7))
        _merge_bm(bm_lids, tube_path_bmesh(lower_lid, 0.0028 * s, 0.0022 * s, segments=7))

        brow_z = ez + er * 1.55
        brow_y = face_surface_y(ex, brow_z) + 0.003 * s
        brow = [
            Vector((ex - er * 1.55, brow_y + 0.002 * s, brow_z - er * 0.10)),
            Vector((ex, brow_y - 0.003 * s, brow_z + er * 0.30)),
            Vector((ex + er * 1.55, brow_y + 0.002 * s, brow_z - er * 0.06)),
        ]
        _merge_bm(bm_brows, tube_path_bmesh(brow, 0.012 * s, 0.008 * s, segments=7))

    _weight_single(_faceted_obj(f"{name}_Sclera", bm_sclera, col, m_sclera), arm_obj, "head")
    _weight_single(_faceted_obj(f"{name}_Iris", bm_irises, col, m_iris), arm_obj, "head")
    _weight_single(_faceted_obj(f"{name}_Pupils", bm_pupils, col, m_eye), arm_obj, "head")
    _weight_single(_faceted_obj(f"{name}_Eyelids", bm_lids, col, m_skin), arm_obj, "head")
    _weight_single(_faceted_obj(f"{name}_Brows", bm_brows, col, m_hair), arm_obj, "head")

    # The MakeHuman head carries the underlying nose/lip anatomy. Keep the
    # required named components as restrained surface accents so the assembly
    # manifest and output validator can identify them independently.
    nose_bm = bmesh.new()
    nose_bridge = [
        _oval_ring(0.0, face_surface_y(0.0, head_b + (head_t-head_b)*0.435) - 0.0025*s,
                   head_b + (head_t-head_b)*0.435, 0.010*s, 0.008*s, 8),
        _oval_ring(0.0, face_surface_y(0.0, head_b + (head_t-head_b)*0.385) - 0.0040*s,
                   head_b + (head_t-head_b)*0.385, 0.013*s, 0.010*s, 8),
        _oval_ring(0.0, face_surface_y(0.0, head_b + (head_t-head_b)*0.345) - 0.0050*s,
                   head_b + (head_t-head_b)*0.345, 0.016*s, 0.011*s, 8),
    ]
    _merge_bm(nose_bm, _bm_loft(nose_bridge))
    _weight_single(_faceted_obj(f"{name}_Nose", nose_bm, col, m_skin), arm_obj, "head")

    mouth_bm = bmesh.new()
    mouth_z = head_b + (head_t - head_b) * 0.265
    mouth_points = [
        Vector((-0.030*s, face_surface_y(-0.030*s, mouth_z + 0.002*s) - 0.0018*s, mouth_z + 0.002*s)),
        Vector((-0.015*s, face_surface_y(-0.015*s, mouth_z) - 0.0025*s, mouth_z)),
        Vector((0.0, face_surface_y(0.0, mouth_z - 0.001*s) - 0.0028*s, mouth_z - 0.001*s)),
        Vector((0.015*s, face_surface_y(0.015*s, mouth_z) - 0.0025*s, mouth_z)),
        Vector((0.030*s, face_surface_y(0.030*s, mouth_z + 0.002*s) - 0.0018*s, mouth_z + 0.002*s)),
    ]
    _merge_bm(mouth_bm, tube_path_bmesh(
        mouth_points, 0.0032*s, 0.0022*s, segments=6
    ))
    _weight_single(_faceted_obj(f"{name}_Mouth", mouth_bm, col, m_mouth), arm_obj, "head")

    # 7. Tight source-topology scalp cap plus a few deliberate swept locks.
    hair_cap_obj = create_reference_hair_cap(
        f"{name}_HairCap",
        col,
        m_hair,
        head_transform,
        scale=s,
    )
    _weight_single(hair_cap_obj, arm_obj, "head")

    head_center_z = (head_b + head_t) * 0.5
    bm_hair = build_chunky_hair_bmesh(
        head_center_z, head_rx, head_ry, head_rz, s, hair_style
    )
    hair_obj = _faceted_obj(f"{name}_HairLocks", bm_hair, col, m_hair)
    _weight_single(hair_obj, arm_obj, "head")

    # 8. Sculpted sleeves, hands, fitted trousers and sneakers
    for side, sx in (("R", -1.0), ("L", 1.0)):
        ax = sx * sh_x
        ex = sx * el_x
        wx = sx * wr_x
        sh_z = chest_z - 0.030 * s

        # Relaxed Sleeve (flows seamlessly from sloped shoulder, angled outward along arm)
        sl_rings = [
            _oval_ring(ax - sx * 0.060 * s, 0, sh_z + 0.018 * s, arm_r * 1.34, arm_r * 1.34, 12),
            _oval_ring(ax + (ex - ax) * 0.18, 0.002 * s, sh_z - 0.040 * s, arm_r * 1.28, arm_r * 1.28, 12, phase_rad=math.pi / 12, facet_jitter=0.0),
            _oval_ring(ax + (ex - ax) * 0.54, 0.005 * s, sh_z - 0.115 * s, arm_r * 1.26, arm_r * 1.28, 12),
        ]
        _weight_single(_faceted_obj(f"{name}_Sleeve_{side}", _bm_loft(sl_rings), col, m_shirt), arm_obj, f"upper_arm_{side}")

        # One continuous arm shell removes the capped elbow intersection.
        arm_rings = [
            _oval_ring(ax, 0, sh_z - 0.042 * s, arm_r * 0.78, arm_r * 0.78, 10),
            _oval_ring((ax + ex) * 0.5, 0.005 * s, (sh_z + el_z) * 0.5, arm_r * 0.96, arm_r * 0.96, 10, phase_rad=math.pi / 10, facet_jitter=0.0),
            _oval_ring(ex, 0.010 * s, el_z, arm_r * 0.90, arm_r * 0.90, 10),
            _oval_ring((ex + wx) * 0.5, -0.008 * s, (el_z + wr_z) * 0.5, arm_r * 0.88, arm_r * 0.88, 10, phase_rad=math.pi / 10, facet_jitter=0.0),
            _oval_ring(wx, -0.032 * s, wr_z + 0.012 * s, arm_r * 0.58, arm_r * 0.58, 10),
        ]
        arm_shell = _faceted_obj(
            f"{name}_ArmShell_{side}", _bm_loft(arm_rings), col, m_skin
        )
        _weight_z_blend(
            arm_shell, arm_obj,
            el_z - 0.045 * s, f"upper_arm_{side}",
            el_z + 0.045 * s, f"forearm_{side}",
        )

        # Named hand-part builder: palm, thumb and four tapered fingers.
        hand_obj = make_fused_bmesh_object(
            f"{name}_Hand_{side}",
            col,
            hand_bmesh(wx, wr_z, hd_z, sx, scale=s),
            m_skin,
            voxel_size=max(0.0018, 0.0025 * s),
            decimate_ratio=0.30,
            smooth_iterations=2,
            smooth_factor=0.35,
        )
        _weight_single(hand_obj, arm_obj, f"hand_{side}")

        # Full-length tailored trouser leg, shaped continuously from hip to ankle.
        lx = sx * hip_x
        trouser_rings = trouser_leg_rings(
            lx, hip_z, kn_z, ak_z, leg_r, scale=s
        )
        trouser_obj = _faceted_obj(
            f"{name}_TrousersLeg_{side}", _bm_loft(trouser_rings), col, m_trousers
        )
        _weight_z_blend(
            trouser_obj, arm_obj,
            kn_z - 0.055 * s, f"thigh_{side}",
            kn_z + 0.055 * s, f"shin_{side}",
        )

        # Thigh (anatomical base beneath the fitted trousers)
        th_rings = [
            _oval_ring(lx, 0, hip_z - 0.015 * s, leg_r * 0.76, leg_r * 0.76, 12),
            _oval_ring(lx, 0, (hip_z + kn_z) * 0.5, leg_r * 0.78, leg_r * 0.78, 12, phase_rad=math.pi / 12, facet_jitter=0.0),
            _oval_ring(lx, 0, kn_z - 0.01 * s, leg_r * 0.72, leg_r * 0.72, 12),
        ]
        _weight_single(_faceted_obj(f"{name}_Thigh_{side}", _bm_loft(th_rings), col, m_skin), arm_obj, f"thigh_{side}")

        # Shin (anatomical base beneath the fitted trousers)
        sk_rings = [
            _oval_ring(lx, 0, kn_z + 0.015 * s, leg_r * 0.66, leg_r * 0.66, 12),
            _oval_ring(lx, 0.008 * s, (kn_z + ak_z) * 0.5 + 0.03 * s, leg_r * 0.64, leg_r * 0.66, 12, phase_rad=math.pi / 12, facet_jitter=0.0),
            _oval_ring(lx, 0, ak_z + 0.085 * s, leg_r * 0.58, leg_r * 0.58, 12),
        ]
        _weight_single(_faceted_obj(f"{name}_Shin_{side}", _bm_loft(sk_rings), col, m_skin), arm_obj, f"shin_{side}")

        # Visible Sock Cuff
        so_rings = [
            _oval_ring(lx, 0, ak_z + 0.095 * s, leg_r * 0.62, leg_r * 0.62, 12),
            _oval_ring(lx, 0, ak_z + 0.060 * s, leg_r * 0.60, leg_r * 0.60, 12, phase_rad=math.pi / 12),
            _oval_ring(lx, 0, ak_z, leg_r * 0.58, leg_r * 0.58, 12),
        ]
        _weight_single(_faceted_obj(f"{name}_Sock_{side}", _bm_loft(so_rings), col, m_trousers), arm_obj, f"shin_{side}")

        # Chunky Stylized Sneaker/Boot Upper + Contoured Sole (grounded at Z = 0.0)
        shoe_upper_rings = sneaker_upper_rings(
            lx, shoe_w, shoe_l, shoe_h, scale=s
        )
        _weight_single(_faceted_obj(f"{name}_ShoeUpper_{side}", _bm_loft(shoe_upper_rings), col, m_shoe), arm_obj, f"foot_{side}")

        # Raised cross-laces make the sneaker read as footwear rather than a boot.
        bm_laces = bmesh.new()
        for lace_index in range(4):
            lace_z = shoe_h * (0.70 + lace_index * 0.085)
            lace_y = -0.080 * s + lace_index * 0.014 * s
            _add_lock(
                bm_laces,
                Vector((lx - shoe_w * 0.22, lace_y, lace_z)),
                Vector((lx + shoe_w * 0.22, lace_y, lace_z + 0.004 * s)),
                0.0035 * s, 0.0030 * s, segs=5, mid_scale=0.85,
            )
        _weight_single(_faceted_obj(f"{name}_ShoeLaces_{side}", bm_laces, col, m_sole), arm_obj, f"foot_{side}")

        shoe_sole_rings = sneaker_sole_rings(
            lx, shoe_w, shoe_l, shoe_h, scale=s
        )
        _weight_single(_faceted_obj(f"{name}_ShoeSole_{side}", _bm_loft(shoe_sole_rings), col, m_sole), arm_obj, f"foot_{side}")

    if spec.height is not None:
        arm_obj["character_requested_height_scale"] = float(profile["requested_height_scale"])
    component_objects = [
        obj for obj in col.objects
        if obj is not arm_obj and obj.name.startswith(name + "_")
    ]
    return finalize_character_assembly(arm_obj, component_objects, spec)



def build_stylized_character(
    name: str,
    col,
    *,
    archetype: str = "child",
    hair_style: str = "short_bangs",
    shirt_rgb=(0.10, 0.40, 0.88),
    trousers_rgb=(0.18, 0.28, 0.44),
    shorts_rgb=None,
    shoe_rgb=(0.86, 0.16, 0.18),
    sole_rgb=(0.94, 0.94, 0.92),
    skin_rgb=(0.94, 0.76, 0.63),
    hair_rgb=(0.30, 0.18, 0.11),
    engine_id: str | None = None,
    spec: CharacterSpec | dict | None = None,
):
    """Build the complete-body reference foundation, without detail layers.

    The complete MakeHuman body is the sole character geometry foundation in
    this stage. Facial parts, hair, clothing, shoes, and decorative meshes are
    intentionally deferred until the whole-body silhouette and facet style
    have been accepted.
    """
    if spec is None:
        spec = CharacterSpec(
            archetype=archetype,
            hair_style=hair_style,
            shirt_rgb=tuple(shirt_rgb),
            trousers_rgb=tuple(shorts_rgb if shorts_rgb is not None else trousers_rgb),
            shoe_rgb=tuple(shoe_rgb),
            sole_rgb=tuple(sole_rgb),
            skin_rgb=tuple(skin_rgb),
            hair_rgb=tuple(hair_rgb),
        ).validated()
    elif isinstance(spec, dict):
        merged = {
            "archetype": archetype,
            "hair_style": hair_style,
            "shirt_rgb": tuple(shirt_rgb),
            "trousers_rgb": tuple(shorts_rgb if shorts_rgb is not None else trousers_rgb),
            "shoe_rgb": tuple(shoe_rgb),
            "sole_rgb": tuple(sole_rgb),
            "skin_rgb": tuple(skin_rgb),
            "hair_rgb": tuple(hair_rgb),
        }
        merged.update(spec)
        spec = CharacterSpec.from_mapping(merged)
    elif not isinstance(spec, CharacterSpec):
        raise TypeError("spec must be a CharacterSpec or mapping.")
    else:
        spec.validated()

    profile = resolve_profile(spec)

    skin_material = _mat(
        f"{name}_BaseSurface",
        spec.skin_rgb,
        roughness=0.72,
    )

    # Build the complete body first. Its measured bounds—not the old
    # procedural archetype landmarks—are the single source of truth for rig
    # placement. This prevents a skeleton authored for a different body scale
    # or proportion set from floating outside the imported mesh.
    body = create_reference_body(
        f"{name}_BodyBase",
        col,
        skin_material,
        target_height=float(profile["reference_height"]),
        decimate_ratio=0.12,
    )
    body_coords = [vertex.co for vertex in body.data.vertices]
    body_min = Vector((
        min(point.x for point in body_coords),
        min(point.y for point in body_coords),
        min(point.z for point in body_coords),
    ))
    body_max = Vector((
        max(point.x for point in body_coords),
        max(point.y for point in body_coords),
        max(point.z for point in body_coords),
    ))
    body_width = body_max.x - body_min.x
    body_depth = body_max.y - body_min.y
    body_height = body_max.z - body_min.z
    # Locate each joint on an actual body cross-section. A ray is cast
    # through the mesh along its depth axis at the requested X/Z location;
    # the midpoint of the containing front/back interval gives a point inside
    # the body volume. If a nominal landmark falls between sparse decimated
    # sections, search a small, bounded X/Z neighborhood for the nearest
    # valid section. This avoids averaging unrelated surface vertices.
    bpy.context.view_layer.update()
    body_bvh = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    ray_margin = max(body_depth * 0.05, 0.01)
    ray_epsilon = max(body_depth * 1e-5, 1e-6)
    depth_center = (body_min.y + body_max.y) * 0.5

    def section_interval(x, z):
        origin = Vector((x, body_min.y - ray_margin, z))
        direction = Vector((0.0, 1.0, 0.0))
        max_distance = body_depth + ray_margin * 2.0
        hits = []
        travelled = 0.0
        while travelled < max_distance:
            hit, _normal, _face_index, distance = body_bvh.ray_cast(
                origin, direction, max_distance - travelled
            )
            if hit is None:
                break
            hits.append(float(hit.y))
            step = max(float(distance), 0.0) + ray_epsilon
            origin += direction * step
            travelled += step
        intervals = [
            (hits[index], hits[index + 1])
            for index in range(0, len(hits) - 1, 2)
            if hits[index + 1] - hits[index] > ray_epsilon * 4.0
        ]
        if not intervals:
            return None
        return min(
            intervals,
            key=lambda pair: abs((pair[0] + pair[1]) * 0.5 - depth_center),
        )

    def point(x_ratio, z_ratio, depth_fraction=0.5):
        if not 0.0 <= depth_fraction <= 1.0:
            raise ValueError("depth_fraction must be between 0 and 1.")
        target_x = (body_min.x + body_max.x) * 0.5 + body_width * x_ratio
        target_z = body_min.z + body_height * z_ratio
        step_x = max(body_width * 0.004, 0.001)
        step_z = max(body_height * 0.004, 0.001)
        # Search nearest rings first; cap displacement to 5% of body width
        # and height so an absent limb cannot silently snap to the torso.
        max_ring = 12
        for ring in range(max_ring + 1):
            candidates = []
            for dx in range(-ring, ring + 1):
                for dz in range(-ring, ring + 1):
                    if ring and max(abs(dx), abs(dz)) != ring:
                        continue
                    x = target_x + dx * step_x
                    z = target_z + dz * step_z
                    if not (body_min.x <= x <= body_max.x and body_min.z <= z <= body_max.z):
                        continue
                    interval = section_interval(x, z)
                    if interval is not None:
                        front, back = interval
                        y = front + (back - front) * depth_fraction
                        candidates.append((dx * dx + dz * dz, x, y, z))
            if candidates:
                _distance, x, y, z = min(candidates, key=lambda item: item[0])
                return Vector((x, y, z))
        raise RuntimeError(
            f"Cannot place guide-rig joint at normalized body landmark "
            f"({x_ratio:.3f}, {z_ratio:.3f}): no interior cross-section nearby."
        )

    # A hand guide bone must follow the palm's interior, not extend to the
    # outermost fingertip bounds. On a decimated, curved hand surface, a
    # straight wrist-to-fingertip chord can leave the body even when both
    # landmarks were sampled from valid cross-sections. Search a small,
    # bounded medial offset while preserving the hand-bone length.
    hand_ray_directions = tuple(
        Vector(direction).normalized()
        for direction in (
            (1.0, 0.371, 0.529),
            (0.217, 1.0, 0.413),
            (0.311, 0.239, 1.0),
            (1.0, -0.613, 0.227),
            (-0.431, 1.0, 0.719),
            (0.593, 0.337, -1.0),
            (-0.353, -0.811, 1.0),
        )
    )
    hand_ray_length = max(
        Vector((body_width, body_depth, body_height)).length * 2.0,
        body_height * 0.1,
    )
    hand_ray_epsilon = max(body_height * 1e-5, 1e-6)
    # Hands are a much thinner anatomical region than the torso. Keep a
    # positive interior margin, but scale it to 0.20% of body height rather
    # than imposing the torso-oriented 0.25% margin that rejected a palm
    # centerline already measured 4.14 mm inside the evaluated surface.
    hand_clearance_min = max(0.002, body_height * 0.0020)

    def hand_segment_quality(head, tail):
        minimum_clearance = float("inf")
        for fraction in (0.0, 0.125, 0.25, 0.375, 0.50, 0.625, 0.75, 0.875, 1.0):
            sample = head.lerp(tail, fraction)
            inside_votes = 0
            for direction in hand_ray_directions:
                origin = sample - direction * hand_ray_length
                travelled = 0.0
                intersections = 0
                while travelled < hand_ray_length:
                    hit, _normal, _face_index, hit_distance = body_bvh.ray_cast(
                        origin, direction, hand_ray_length - travelled
                    )
                    if hit is None:
                        break
                    intersections += 1
                    step = max(float(hit_distance), 0.0) + hand_ray_epsilon
                    origin += direction * step
                    travelled += step
                if intersections % 2 == 1:
                    inside_votes += 1
            if inside_votes < 5:
                return False, 0.0

            nearest = body_bvh.find_nearest(sample)
            if nearest[0] is None:
                return False, 0.0
            minimum_clearance = min(minimum_clearance, float(nearest[3]))

        return minimum_clearance >= hand_clearance_min, minimum_clearance

    hand_landmarks = {}
    def fit_hand_segment(side, sign):
        best_clearance = 0.0
        best_candidate = None
        # The original 0.585 body-height landmark falls through the narrow
        # wrist/finger transition in this source mesh. Search a bounded band
        # upward into the palm as well as slightly inward across the hand.
        # Keep the nominal 0.025 body-width hand-bone span and require every
        # sampled point to be inside with real surface clearance.
        z_candidates = (0.585, 0.590, 0.595, 0.600, 0.605, 0.610, 0.615)
        insets = (0.0, 0.005, 0.010, 0.015, 0.020, 0.025, 0.030, 0.035)
        for z_ratio in z_candidates:
            for inset in insets:
                wrist = point(sign * (0.470 - inset), z_ratio)
                hand_end = point(sign * (0.495 - inset), z_ratio)
                valid, clearance = hand_segment_quality(wrist, hand_end)
                best_clearance = max(best_clearance, clearance)
                if best_candidate is None or clearance > best_candidate[0]:
                    best_candidate = (clearance, z_ratio, inset)
                if valid:
                    hand_landmarks[side] = {
                        "height_ratio": z_ratio,
                        "inset_body_width_ratio": inset,
                        "minimum_surface_clearance_m": clearance,
                    }
                    return wrist, hand_end
        best_text = (
            f"best candidate z_ratio={best_candidate[1]:.3f}, "
            f"inset={best_candidate[2]:.3f}, "
            f"clearance={best_candidate[0]:.5f}m"
            if best_candidate is not None else "no interior candidate"
        )
        raise RuntimeError(
            f"Cannot fit {side} hand guide bone inside the evaluated palm: "
            f"searched z ratios 0.585-0.615 and up to 0.035 body-width inward; "
            f"{best_text} (required clearance {hand_clearance_min:.5f}m)."
        )

    root_head = point(0.0, 0.43)
    root_tail = point(0.0, 0.51)
    pelvis = point(0.0, 0.48)
    waist = point(0.0, 0.56)
    mid_spine = point(0.0, 0.65)
    chest = point(0.0, 0.74)
    neck = point(0.0, 0.81)
    head_base = point(0.0, 0.83)
    head_top = point(0.0, 0.975)

    # Keep the established 19-bone interface, but derive every joint from the
    # actual body bounds instead of PROFILE_DATA's unrelated old landmarks.
    armature_data = bpy.data.armatures.new(f"{name}_Rig")
    armature = bpy.data.objects.new(name, armature_data)
    if engine_id:
        armature["engine_id"] = engine_id
    armature.rotation_mode = "XYZ"
    _link(armature, col)

    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode="EDIT")
    edit_bones = armature_data.edit_bones
    forward = Vector((0.0, -1.0, 0.0))

    def add_bone(bone_name, head, tail, parent=None, connect=False):
        bone = edit_bones.new(bone_name)
        bone.head = Vector(head)
        bone.tail = Vector(tail)
        bone.align_roll(forward)
        if parent:
            bone.parent = edit_bones[parent]
            bone.use_connect = connect
        return bone

    add_bone("root", root_head, root_tail)
    add_bone("hips", pelvis, waist, "root")
    add_bone("spine", waist, mid_spine, "hips", True)
    add_bone("chest", mid_spine, chest, "spine", True)
    add_bone("neck", chest, head_base, "chest", True)
    add_bone("head", head_base, head_top, "neck", True)
    add_bone(
        "jaw",
        point(0.0, 0.875),
        point(0.0, 0.855),
        "head",
    )

    for side, sign in (("R", -1.0), ("L", 1.0)):
        shoulder = point(sign * 0.22, 0.745)
        elbow = point(sign * 0.39, 0.675)
        # Fit the straight hand guide inside the palm volume rather than
        # targeting the fingertip edge of the complete-body bounds.
        wrist, hand_end = fit_hand_segment(side, sign)
        hip = point(sign * 0.15, 0.485)
        knee = point(sign * 0.155, 0.275)
        ankle = point(sign * 0.155, 0.075)
        # MakeHuman feet point forward (+source Z, Blender -Y). Place the
        # guide toe toward the front of the actual foot cross-section.
        toe = point(sign * 0.155, 0.065, depth_fraction=0.15)

        add_bone(f"upper_arm_{side}", shoulder, elbow, "chest")
        add_bone(f"forearm_{side}", elbow, wrist, f"upper_arm_{side}", True)
        add_bone(f"hand_{side}", wrist, hand_end, f"forearm_{side}", True)
        add_bone(f"thigh_{side}", hip, knee, "hips")
        add_bone(f"shin_{side}", knee, ankle, f"thigh_{side}", True)
        add_bone(f"foot_{side}", ankle, toe, f"shin_{side}", True)

    bpy.ops.object.mode_set(mode="OBJECT")

    # Parent the complete surface to the rig. Root-only weighting is explicit:
    # this pass fixes skeleton placement, not yet production deformation.
    _weight_single(body, armature, "root")

    armature["character_rig_source"] = "measured_complete_body_bounds"
    armature["character_rig_stage"] = "neutral_in_mesh_guide_skeleton"
    armature["character_rig_body_width"] = float(body_width)
    armature["character_rig_body_depth"] = float(body_depth)
    armature["character_rig_body_height"] = float(body_height)
    armature["character_rig_landmarks"] = "normalized_body_bounds_v1"
    armature["character_rig_hand_landmark_fit"] = str(hand_landmarks)
    armature["character_base_mesh"] = body.name
    armature["character_base_source"] = "MakeHuman HM08 CC0 complete body"
    armature["character_geometry_stage"] = "whole_body_silhouette_and_reduced_facets"
    armature["character_rigging_stage"] = "root_weighted_foundation_only"

    if spec.height is not None:
        armature["character_requested_height_scale"] = float(
            profile["requested_height_scale"]
        )
    armature["character_base_mesh"] = body.name
    armature["character_base_source"] = "MakeHuman HM08 CC0 complete body"
    armature["character_geometry_stage"] = "whole_body_silhouette_and_facets"
    armature["character_rigging_stage"] = "root_weighted_foundation_only"

    return finalize_character_assembly(armature, [body], spec)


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
        ("stylized_child_rigged.blend", "ChildBase", dict(archetype="child", hair_style="short_bangs", shirt_rgb=(0.10, 0.40, 0.88), trousers_rgb=(0.18, 0.28, 0.44), shoe_rgb=(0.86, 0.16, 0.18))),
        ("stylized_adult_male_rigged.blend", "AdultMaleBase", dict(archetype="adult_male", hair_style="quiff", shirt_rgb=(0.95, 0.44, 0.10), trousers_rgb=(0.44, 0.14, 0.16), shoe_rgb=(0.88, 0.18, 0.18))),
        ("stylized_adult_female_rigged.blend", "AdultFemaleBase", dict(archetype="adult_female", hair_style="ponytail", shirt_rgb=(0.84, 0.26, 0.36), trousers_rgb=(0.16, 0.20, 0.28), shoe_rgb=(0.90, 0.90, 0.92))),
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
