"""Modular Outfit & Footwear Library for Normalized CLO-Derived Bases.

Modifies/extends the normalized `*_Top` and `*_Pants` meshes and adds
grounded, rig-bound footwear (`sneakers`, `boots`, `dress_shoes`, `barefoot`)
without breaking the 19-bone armature or causing poke-through.
"""

from __future__ import annotations

import math
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

TOP_STYLES = ("tshirt", "long_sleeve", "button_shirt", "hoodie", "jacket", "pajama_top")
BOTTOM_STYLES = ("jeans", "trousers", "shorts", "joggers", "pajama_pants")
SHOE_STYLES = ("sneakers", "boots", "dress_shoes", "barefoot")

SHOE_SOLE_HEIGHT = {
    "barefoot": 0.0,
    "dress_shoes": 0.022,
    "sneakers": 0.024,
    "boots": 0.028,
}


def _set_mat_color(obj, name: str, rgb, roughness: float = 0.78):
    mat = bpy.data.materials.new(name)
    rgba = (float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0)
    mat.diffuse_color = rgba
    mat.use_nodes = True
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = float(roughness)
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    for p in obj.data.polygons:
        p.use_smooth = False
    obj.data.update()


def _bvh_push_out(garment, body, min_offset: float):
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bvh = BVHTree.FromBMesh(bm, epsilon=0.0)
    bm.free()
    for v in garment.data.vertices:
        loc, n, _, _ = bvh.find_nearest(v.co)
        if loc is not None:
            signed = (v.co - loc).dot(n)
            if signed < min_offset:
                v.co = loc + n * min_offset
    garment.data.update()


def _extend_sleeves_to_wrists(top_obj, body_obj, arm_obj):
    """Extend short-sleeve `Top` down along `upper_arm` + `forearm` to cover wrists."""
    bones = arm_obj.data.bones
    # Build forearm/lower-arm sleeve shells from elbow to wrist on L/R
    bm_top = bmesh.new()
    bm_top.from_mesh(top_obj.data)
    vg_names = {g.index: g.name for g in top_obj.vertex_groups}

    # Expand existing sleeve cuffs slightly, plus loft clean sleeve extensions
    for side in ("L", "R"):
        ua = bones[f"upper_arm_{side}"]
        fa = bones[f"forearm_{side}"]
        p_mid = ua.head_local.lerp(ua.tail_local, 0.15)
        p_el = fa.head_local.copy()
        p_wr = fa.tail_local.copy()
        # Radius proportional to character height
        h = max(1.0, max(v.co.z for v in body_obj.data.vertices))
        r_top = 0.044 * (h / 1.75)
        r_el = 0.038 * (h / 1.75)
        r_wr = 0.032 * (h / 1.75)

        rings = []
        for c, rad in [(p_mid, r_top), (p_el, r_el), (p_el.lerp(p_wr, 0.5), (r_el + r_wr) * 0.5), (p_wr, r_wr)]:
            z_ax = (p_wr - p_mid).normalized()
            ref = Vector((0, -1, 0))
            x_ax = ref.cross(z_ax).normalized()
            y_ax = z_ax.cross(x_ax).normalized()
            ring = []
            for s in range(10):
                a = (s / 10.0) * math.pi * 2.0
                ring.append(bm_top.verts.new(c + (x_ax * math.cos(a) + y_ax * math.sin(a)) * rad))
            rings.append(ring)
        for i in range(len(rings) - 1):
            for s in range(10):
                sn = (s + 1) % 10
                bm_top.faces.new((rings[i][s], rings[i][sn], rings[i + 1][sn], rings[i + 1][s]))

    bmesh.ops.recalc_face_normals(bm_top, faces=list(bm_top.faces))
    bm_top.to_mesh(top_obj.data)
    bm_top.free()
    top_obj.data.update()

    # Re-transfer weights from BodyBase for all new sleeve verts
    from normalize_clo_base import _transfer_nearest_weights
    _transfer_nearest_weights(top_obj, body_obj, arm_obj)


def _add_collar_and_hood(top_obj, arm_obj, style: str):
    bones = arm_obj.data.bones
    c_neck = bones["neck"].head_local.copy()
    h = max(1.0, bones["head"].tail_local.z)
    sc = h / 1.75

    bm = bmesh.new()
    bm.from_mesh(top_obj.data)
    if style in ("button_shirt", "jacket"):
        # Crisp folded collar around neck base
        r_in, r_out = 0.068 * sc, 0.088 * sc
        ring_b = [bm.verts.new(c_neck + Vector((math.cos(a) * r_in, math.sin(a) * r_in, 0.0))) for a in [i * math.pi * 2 / 10 for i in range(10)]]
        ring_t = [bm.verts.new(c_neck + Vector((math.cos(a) * r_out, math.sin(a) * r_out, 0.035 * sc))) for a in [i * math.pi * 2 / 10 for i in range(10)]]
        for s in range(10):
            sn = (s + 1) % 10
            bm.faces.new((ring_b[s], ring_b[sn], ring_t[sn], ring_t[s]))
    elif style == "hoodie":
        # Resting hood behind neck
        for z_off, y_off, rx, ry in [(0.0, 0.03 * sc, 0.095 * sc, 0.09 * sc), (0.06 * sc, 0.08 * sc, 0.105 * sc, 0.10 * sc)]:
            bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0, matrix=Matrix.Translation(c_neck + Vector((0, y_off, z_off))) @ Matrix.Diagonal((rx, ry, 0.055 * sc, 1.0)))

    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(top_obj.data)
    bm.free()
    top_obj.data.update()


def _apply_bottom_style(pants_obj, body_obj, arm_obj, style: str):
    bones = arm_obj.data.bones
    knee_z = 0.5 * (bones["thigh_L"].tail_local.z + bones["thigh_R"].tail_local.z)
    if style == "shorts":
        bm = bmesh.new()
        bm.from_mesh(pants_obj.data)
        kill = [f for f in bm.faces if (sum(v.co.z for v in f.verts) / len(f.verts)) < knee_z + 0.02]
        if kill:
            bmesh.ops.delete(bm, geom=kill, context="FACES")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(pants_obj.data)
        bm.free()
        pants_obj.data.update()
    elif style == "pajama_pants":
        _bvh_push_out(pants_obj, body_obj, min_offset=0.018)
    elif style == "joggers":
        ankle_z = bones["shin_L"].tail_local.z + 0.05
        for v in pants_obj.data.vertices:
            if v.co.z < ankle_z:
                cx = bones["shin_L"].tail_local.x if v.co.x > 0 else bones["shin_R"].tail_local.x
                v.co.x = cx + (v.co.x - cx) * 0.86
        pants_obj.data.update()


def _build_shoes(name_prefix: str, col, body_obj, arm_obj, style: str, shoe_rgb, sole_rgb) -> list:
    if style == "barefoot":
        return []
    sole_h = SHOE_SOLE_HEIGHT[style]
    bones = arm_obj.data.bones
    h = max(1.0, bones["head"].tail_local.z)
    sc = h / 1.75

    # Lift body/garment/bone Z by sole_h so sole bottom sits cleanly at Z = 0.0
    # (Done on the spawned character instance so shoes never clip through the floor)
    created = []
    for side in ("L", "R"):
        fb = bones[f"foot_{side}"]
        sb = bones[f"shin_{side}"]
        fx = fb.head_local.x
        fy_heel = fb.head_local.y + 0.03 * sc
        fy_toe = fb.tail_local.y - 0.04 * sc
        fy_mid = 0.5 * (fy_heel + fy_toe)
        shoe_l = max(0.18 * sc, abs(fy_heel - fy_toe))
        shoe_w = (0.095 if style != "dress_shoes" else 0.086) * sc
        upper_h = (0.135 if style == "boots" else 0.072) * sc

        bm = bmesh.new()
        # Sole (bottom at Z = 0.0)
        bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=Matrix.Translation((fx, fy_mid, sole_h * 0.5)) @ Matrix.Diagonal((shoe_w * 1.05, shoe_l * 1.02, sole_h, 1.0)),
        )
        # Upper
        bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=Matrix.Translation((fx, fy_mid + 0.01 * sc, sole_h + upper_h * 0.5)) @ Matrix.Diagonal((shoe_w, shoe_l * 0.92, upper_h, 1.0)),
        )
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.010 * sc, segments=1, affect="EDGES", clamp_overlap=True)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))

        mesh = bpy.data.meshes.new(f"{name_prefix}_Shoe_{side}")
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(f"{name_prefix}_Shoe_{side}", mesh)
        if obj.name not in col.objects:
            col.objects.link(obj)
        _set_mat_color(obj, f"{name_prefix}_ShoeMat_{side}", shoe_rgb, roughness=0.58)
        obj.parent = arm_obj
        obj.matrix_parent_inverse = Matrix.Identity(4)
        vg = obj.vertex_groups.new(name=f"foot_{side}")
        vg.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
        mod = obj.modifiers.new("Armature", "ARMATURE")
        mod.object = arm_obj
        obj["wardrobe_slot"] = "shoes"
        created.append(obj)

    # Shift BodyBase foot vertices slightly inward when wearing shoes so toes never poke out
    ankle_z = bones["shin_L"].tail_local.z + 0.02 * sc
    for v in body_obj.data.vertices:
        if v.co.z < ankle_z:
            cx = bones["foot_L"].head_local.x if v.co.x > 0 else bones["foot_R"].head_local.x
            v.co.x = cx + (v.co.x - cx) * 0.72
            v.co.z = max(sole_h + 0.008, v.co.z)
    body_obj.data.update()
    return created


def apply_outfit(
    arm_obj, body_obj, top_obj, pants_obj, col, name_prefix: str, *,
    top_style: str = "tshirt", bottom_style: str = "jeans", shoe_style: str = "sneakers",
    top_rgb=(0.20, 0.42, 0.72), bottom_rgb=(0.16, 0.20, 0.28),
    shoe_rgb=(0.16, 0.16, 0.18), sole_rgb=(0.90, 0.90, 0.88),
) -> list:
    if top_style not in TOP_STYLES:
        raise ValueError(f"Unsupported top style {top_style!r}. Valid: {TOP_STYLES}")
    if bottom_style not in BOTTOM_STYLES:
        raise ValueError(f"Unsupported bottom style {bottom_style!r}. Valid: {BOTTOM_STYLES}")
    if shoe_style not in SHOE_STYLES:
        raise ValueError(f"Unsupported shoe style {shoe_style!r}. Valid: {SHOE_STYLES}")

    if top_style in ("long_sleeve", "button_shirt", "hoodie", "jacket", "pajama_top"):
        _extend_sleeves_to_wrists(top_obj, body_obj, arm_obj)
    if top_style in ("button_shirt", "hoodie", "jacket"):
        _add_collar_and_hood(top_obj, arm_obj, top_style)
        from normalize_clo_base import _transfer_nearest_weights
        _transfer_nearest_weights(top_obj, body_obj, arm_obj)
    if top_style in ("hoodie", "jacket", "pajama_top"):
        _bvh_push_out(top_obj, body_obj, min_offset=0.014 if top_style != "jacket" else 0.018)
    else:
        _bvh_push_out(top_obj, body_obj, min_offset=0.011)

    _apply_bottom_style(pants_obj, body_obj, arm_obj, bottom_style)
    _bvh_push_out(pants_obj, body_obj, min_offset=0.014)

    _set_mat_color(top_obj, f"{name_prefix}_TopMat", top_rgb, roughness=0.78)
    _set_mat_color(pants_obj, f"{name_prefix}_BottomMat", bottom_rgb, roughness=0.82)

    shoes = _build_shoes(name_prefix, col, body_obj, arm_obj, shoe_style, shoe_rgb, sole_rgb)
    return shoes


def spawn_normalized_character(
    name: str, col, *, archetype: str = "adult_male",
    outfit: dict[str, Any] | None = None,
    hair: dict[str, Any] | None = None,
    facial_hair: dict[str, Any] | None = None,
    eyebrows: dict[str, Any] | None = None,
    age_appearance: str = "adult",
    face_preset: str = "neutral",
    skin_rgb=(0.90, 0.72, 0.58),
    engine_id: str | None = None,
    seed: int = 0,
):
    """Load the normalized CLO-derived base (`base_adult_male/female/child.blend`),
    apply outfit + shoes + skin + Humans-adapted hair/beard/brows/age features."""
    from pathlib import Path
    import character_features as cf

    lib_dir = Path(__file__).resolve().parent.parent / "assets" / "library"
    blend_map = {
        "adult_male": ("base_adult_male.blend", "AdultMaleBase"),
        "adult_female": ("base_adult_female.blend", "AdultFemaleBase"),
        "child": ("base_child.blend", "ChildBase"),
    }
    if archetype not in blend_map:
        raise ValueError(f"Unsupported archetype {archetype!r}. Valid: {sorted(blend_map)}")
    fname, base_prefix = blend_map[archetype]

    with bpy.data.libraries.load(str((lib_dir / fname).resolve())) as (df, dt):
        dt.objects = list(df.objects)

    arm_obj = body_obj = top_obj = pants_obj = None
    for o in dt.objects:
        if o is None:
            continue
        if o.name not in col.objects:
            col.objects.link(o)
        if o.type == "ARMATURE":
            arm_obj = o
        elif o.name.endswith("_BodyBase"):
            body_obj = o
        elif o.name.endswith("_Top"):
            top_obj = o
        elif o.name.endswith("_Pants"):
            pants_obj = o

    if any(x is None for x in (arm_obj, body_obj, top_obj, pants_obj)):
        raise RuntimeError(f"Normalized library {fname} is missing required objects.")

    arm_obj.name = name
    arm_obj.data.name = f"{name}_Rig"
    body_obj.name = f"{name}_BodyBase"
    top_obj.name = f"{name}_Top"
    pants_obj.name = f"{name}_Pants"
    for m in (body_obj, top_obj, pants_obj):
        m.parent = arm_obj
        for mod in m.modifiers:
            if mod.type == "ARMATURE":
                mod.object = arm_obj

    _set_mat_color(body_obj, f"{name}_SkinMat", skin_rgb, roughness=0.72)

    o_cfg = outfit or {}
    shoes = apply_outfit(
        arm_obj, body_obj, top_obj, pants_obj, col, name,
        top_style=o_cfg.get("top", "tshirt"),
        bottom_style=o_cfg.get("bottom", "jeans"),
        shoe_style=o_cfg.get("shoes", "sneakers"),
        top_rgb=o_cfg.get("top_rgb", (0.20, 0.42, 0.72)),
        bottom_rgb=o_cfg.get("bottom_rgb", (0.16, 0.20, 0.28)),
        shoe_rgb=o_cfg.get("shoe_rgb", (0.16, 0.16, 0.18)),
        sole_rgb=o_cfg.get("sole_rgb", (0.90, 0.90, 0.88)),
    )

    features = cf.apply_character_features(
        arm_obj, body_obj, col, name,
        archetype=archetype,
        hair=hair,
        facial_hair=facial_hair,
        eyebrows=eyebrows,
        age_appearance=age_appearance,
        face_preset=face_preset,
        seed=seed,
    )

    if engine_id:
        arm_obj["engine_id"] = engine_id
    arm_obj["archetype"] = archetype
    arm_obj["character_components"] = [o.name for o in (body_obj, top_obj, pants_obj, *shoes, *features)]
    return arm_obj
