"""Whole-body reference character foundation and reusable scene library.

The active character builder starts from the complete vendored MakeHuman CC0
body mesh. One uniform source-to-target scale preserves the whole-body
proportions; controlled decimation and flat shading establish the initial
faceted style. The complete body is skinned to the unchanged 19-bone reference
rig with normalized, joint-local weights. Facial details, hair, and clothing
remain deferred until the complete silhouette and polygon density pass visual
review. Character orientation is -Y forward and +Z up.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys

# Blender's --python runner does not consistently add the script directory to
# sys.path. Resolve this module's sibling engine modules explicitly.
ENGINE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = ENGINE_DIR.parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector

from character_spec import CharacterSpec, PROFILE_DATA, resolve_profile
from character_geometry import add_ellipsoid, add_tapered_form, loft_rings, oval_ring
from character_assembly import finalize_character_assembly
from character_wardrobe import build_character_wardrobe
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

ROOT = Path(__file__).resolve().parents[1]
LIB_DIR = ROOT / "assets" / "library"

def _profile_shape_factors(profile, archetype):
    """Derive nonuniform body-shape factors from the named archetype profile."""
    base = PROFILE_DATA["adult_male"]
    scale = float(profile["reference_height"]) / float(base["reference_height"])

    def ratio(field, index):
        return float(profile[field][index]) / (float(base[field][index]) * scale)

    return {
        "x": [
            (0.00, ratio("shoe_dimensions", 0)),
            (0.13, ratio("limb_radii", 0)),
            (0.36, ratio("limb_radii", 0)),
            (0.48, ratio("shoulder_hip_width", 1)),
            (0.57, ratio("waist_radii", 0)),
            (0.68, ratio("chest_radii", 0)),
            (0.79, ratio("shoulder_hip_width", 0)),
            (0.84, ratio("head_radii", 0)),
            (1.00, ratio("head_radii", 0)),
        ],
        "y": [
            (0.00, ratio("shoe_dimensions", 1)),
            (0.13, ratio("limb_radii", 1)),
            (0.36, ratio("limb_radii", 1)),
            (0.48, ratio("waist_radii", 1)),
            (0.57, ratio("waist_radii", 1)),
            (0.68, ratio("chest_radii", 1)),
            (0.79, ratio("chest_radii", 1)),
            (0.84, ratio("head_radii", 1)),
            (1.00, ratio("head_radii", 1)),
        ],
        "head_z": ratio("head_radii", 2),
    }


def _sample_profile_factor(samples, z_fraction):
    z = max(0.0, min(1.0, float(z_fraction)))
    for (za, va), (zb, vb) in zip(samples, samples[1:]):
        if za <= z <= zb:
            t = (z - za) / max(1e-8, zb - za)
            return va * (1.0 - t) + vb * t
    return samples[0][1] if z < samples[0][0] else samples[-1][1]


def _apply_profile_shape(point, z_fraction, factors, base_z, base_height):
    """Apply the same smooth archetype morph to mesh vertices and rig landmarks."""
    point = Vector(point)
    point.x *= _sample_profile_factor(factors["x"], z_fraction)
    point.y *= _sample_profile_factor(factors["y"], z_fraction)
    if z_fraction >= 0.78:
        head_center = base_z + base_height * 0.89
        point.z = head_center + (point.z - head_center) * factors["head_z"]
    return point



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


def _point_segment_distance(point: Vector, head: Vector, tail: Vector) -> float:
    axis = tail - head
    length_sq = axis.length_squared
    if length_sq <= 1e-12:
        return (point - head).length
    t = max(0.0, min(1.0, (point - head).dot(axis) / length_sq))
    return (point - (head + axis * t)).length


def _weight_body_to_reference_rig(body, arm_obj):
    """Skin the complete body to the unchanged 19-bone reference rig.

    Each vertex is assigned to its nearest deforming bone segment. Only that
    bone and directly connected parent/child bones may share influence, which
    keeps blending local to anatomical joints and prevents cross-limb weights.
    The root remains a non-deforming global control bone.
    """
    bones = {bone.name: bone for bone in arm_obj.data.bones}
    expected = {
        "root", "hips", "spine", "chest", "neck", "head", "jaw",
        "upper_arm_R", "forearm_R", "hand_R",
        "upper_arm_L", "forearm_L", "hand_L",
        "thigh_R", "shin_R", "foot_R",
        "thigh_L", "shin_L", "foot_L",
    }
    if len(bones) != 19 or set(bones) != expected:
        raise RuntimeError("Body skinning requires the exact existing 19-bone interface.")

    deform_names = sorted(expected - {"root"})
    adjacency = {name: set() for name in deform_names}
    for name in deform_names:
        parent = bones[name].parent
        if parent and parent.name in adjacency:
            adjacency[name].add(parent.name)
            adjacency[parent.name].add(name)

    body_height = max(
        (v.co.z for v in body.data.vertices), default=1.0
    ) - min((v.co.z for v in body.data.vertices), default=0.0)
    blend_width = max(0.035, body_height * 0.045)
    segments = {
        name: (bones[name].head_local.copy(), bones[name].tail_local.copy())
        for name in deform_names
    }

    # Rebuild groups deterministically; the root group is retained as an
    # explicit control-bone slot but receives no deforming weights.
    for group in list(body.vertex_groups):
        body.vertex_groups.remove(group)
    groups = {
        name: body.vertex_groups.new(name=name)
        for name in sorted(expected)
    }
    weighted_counts = {name: 0 for name in expected}

    for vertex in body.data.vertices:
        point = vertex.co
        distances = {
            name: _point_segment_distance(point, head, tail)
            for name, (head, tail) in segments.items()
        }
        nearest = min(distances, key=distances.get)
        nearest_distance = distances[nearest]
        candidates = [nearest]
        candidates.extend(
            name for name in sorted(adjacency[nearest])
            if distances[name] - nearest_distance <= blend_width
        )

        raw = {
            name: math.exp(
                -((distances[name] - nearest_distance) / blend_width) ** 2
            )
            for name in candidates
        }
        total = sum(raw.values())
        if total <= 1e-12:
            raise RuntimeError(
                f"Could not calculate normalized skin weights for vertex {vertex.index}."
            )
        for name, value in raw.items():
            weight = value / total
            if weight > 1e-6:
                groups[name].add([vertex.index], weight, "REPLACE")
                weighted_counts[name] += 1

    missing = [name for name in deform_names if weighted_counts[name] == 0]
    if missing:
        raise RuntimeError(
            "Reference body skinning produced no weighted vertices for deform bones: "
            + ", ".join(missing)
        )

    unweighted = []
    non_normalized = []
    for vertex in body.data.vertices:
        total = sum(item.weight for item in vertex.groups)
        if total <= 1e-8:
            unweighted.append(vertex.index)
        elif abs(total - 1.0) > 1e-4:
            non_normalized.append((vertex.index, total))
    if unweighted or non_normalized:
        raise RuntimeError(
            "Reference body skin weights failed coverage/normalization: "
            f"{len(unweighted)} unweighted vertices, "
            f"{len(non_normalized)} non-normalized vertices."
        )

    # Attach the existing MakeHuman mesh without changing its current
    # world-space rest shape or placement. Setting the parent first and then
    # restoring matrix_world lets Blender calculate the required local
    # transform instead of assuming the mesh and armature share an identity
    # transform.
    body_world_matrix = body.matrix_world.copy()
    body.parent = arm_obj
    body.matrix_parent_inverse = arm_obj.matrix_world.inverted_safe()
    body.matrix_world = body_world_matrix

    # Keep one Armature modifier, explicitly targeting the same armature
    # object that owns the established 19-bone interface.
    armature_modifiers = [
        modifier for modifier in body.modifiers
        if modifier.type == "ARMATURE"
    ]
    if armature_modifiers:
        modifier = armature_modifiers[0]
        for extra_modifier in armature_modifiers[1:]:
            body.modifiers.remove(extra_modifier)
    else:
        modifier = body.modifiers.new("Armature", "ARMATURE")
    modifier.object = arm_obj
    modifier.use_vertex_groups = True
    modifier.use_bone_envelopes = False
    body["character_skinning_method"] = "adjacent_bone_segment_distance_v1"
    body["character_skinning_deform_bones"] = json.dumps(deform_names)
    body["character_skinning_root_role"] = "non_deforming_global_control"
    body["character_skinning_blend_width"] = float(blend_width)
    body["character_skinning_weighted_vertex_count"] = len(body.data.vertices)
    body["character_skinning_group_weighted_counts"] = json.dumps(
        weighted_counts, sort_keys=True, separators=(",", ":")
    )
    return weighted_counts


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
    hair_cfg: dict | None = None,
    facial_hair_cfg: dict | None = None,
    eyebrows_cfg: dict | None = None,
    age_appearance: str = "adult",
    face_preset: str = "neutral",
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
    hat_style: str = "none",
    shirt_rgb=(0.10, 0.40, 0.88),
    trousers_rgb=(0.18, 0.28, 0.44),
    shorts_rgb=None,
    shoe_rgb=(0.86, 0.16, 0.18),
    sole_rgb=(0.94, 0.94, 0.92),
    skin_rgb=(0.94, 0.76, 0.63),
    hair_rgb=(0.30, 0.18, 0.11),
    engine_id: str | None = None,
    spec: CharacterSpec | dict | None = None,
    hair_cfg: dict | None = None,
    facial_hair_cfg: dict | None = None,
    eyebrows_cfg: dict | None = None,
    age_appearance: str = "adult",
    face_preset: str = "neutral",
):
    """Build a MakeHuman-derived faceted character with rig-bound wardrobe shells."""
    if spec is None:
        spec = CharacterSpec(
            archetype=archetype,
            hair_style=hair_style,
            hat_style=hat_style,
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
            "hat_style": hat_style,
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
        decimate_ratio=0.06,
    )
    body_coords = [vertex.co for vertex in body.data.vertices]
    source_body_min = Vector((
        min(point.x for point in body_coords),
        min(point.y for point in body_coords),
        min(point.z for point in body_coords),
    ))
    source_body_max = Vector((
        max(point.x for point in body_coords),
        max(point.y for point in body_coords),
        max(point.z for point in body_coords),
    ))
    source_body_size = source_body_max - source_body_min
    if any(float(value) <= 1e-8 for value in source_body_size):
        raise RuntimeError("MakeHuman base has degenerate bounds before archetype shaping.")

    profile_factors = _profile_shape_factors(profile, spec.archetype)
    for vertex in body.data.vertices:
        z_fraction = (vertex.co.z - source_body_min.z) / source_body_size.z
        vertex.co = _apply_profile_shape(
            vertex.co, z_fraction, profile_factors,
            source_body_min.z, source_body_size.z,
        )
    body.data.update()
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
    # Rebuild the rest skeleton from the manually corrected reference rig.
    # Coordinates are stored in the reference body's local bounding-box space
    # and remapped proportionally onto this generated complete-body mesh.
    rig_template_path = (
        Path(__file__).resolve().parents[1]
        / "assets" / "reference" / "manual_humanoid_rig.json"
    )
    if not rig_template_path.is_file():
        raise FileNotFoundError(
            f"Manual humanoid rig reference is missing: {rig_template_path}"
        )
    with rig_template_path.open("r", encoding="utf-8") as handle:
        rig_template = json.load(handle)

    reference_bounds = rig_template["reference_body_bounds"]
    reference_min = Vector(reference_bounds["min"])
    reference_max = Vector(reference_bounds["max"])
    reference_size = reference_max - reference_min
    current_size = body_max - body_min
    if any(float(value) <= 1e-8 for value in reference_size) or any(
        float(value) <= 1e-8 for value in current_size
    ):
        raise RuntimeError("Manual rig reference or generated body has degenerate bounds.")

    def remap_reference_point(coordinate):
        source_point = Vector(coordinate)
        normalized = Vector((
            (source_point.x - reference_min.x) / reference_size.x,
            (source_point.y - reference_min.y) / reference_size.y,
            (source_point.z - reference_min.z) / reference_size.z,
        ))
        base_point = Vector((
            source_body_min.x + normalized.x * source_body_size.x,
            source_body_min.y + normalized.y * source_body_size.y,
            source_body_min.z + normalized.z * source_body_size.z,
        ))
        return _apply_profile_shape(
            base_point, normalized.z, profile_factors,
            source_body_min.z, source_body_size.z,
        )

    rig_records = rig_template.get("bones", [])
    expected_bone_names = {
        "root", "hips", "spine", "chest", "neck", "head", "jaw",
        "upper_arm_R", "forearm_R", "hand_R",
        "upper_arm_L", "forearm_L", "hand_L",
        "thigh_R", "shin_R", "foot_R",
        "thigh_L", "shin_L", "foot_L",
    }
    template_names = [record.get("name") for record in rig_records]
    if len(rig_records) != 19 or set(template_names) != expected_bone_names:
        raise RuntimeError(
            "Manual rig reference must contain exactly the established 19 bone names."
        )

    # Keep the established bone interface and parent graph, but use the
    # manually measured rest positions and roll orientations from the report.
    armature_data = bpy.data.armatures.new(f"{name}_Rig")
    armature = bpy.data.objects.new(name, armature_data)
    if engine_id:
        armature["engine_id"] = engine_id
    armature.rotation_mode = "XYZ"
    _link(armature, col)

    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode="EDIT")
    edit_bones = armature_data.edit_bones
    edit_bones_by_name = {}

    for record in rig_records:
        bone_name = record["name"]
        head = remap_reference_point(record["head"])
        tail = remap_reference_point(record["tail"])
        if (tail - head).length <= 1e-6:
            raise RuntimeError(f"Manual rig reference contains a zero-length bone: {bone_name}.")

        orientation = Matrix(record["orientation"])
        _axis, roll = bpy.types.Bone.AxisRollFromMatrix(
            orientation,
            axis=(tail - head),
        )

        edit_bone = edit_bones.new(bone_name)
        edit_bone.head = head
        edit_bone.tail = tail
        edit_bone.roll = float(roll)
        edit_bones_by_name[bone_name] = edit_bone

    for record in rig_records:
        bone_name = record["name"]
        parent_name = record.get("parent")
        edit_bone = edit_bones_by_name[bone_name]
        if parent_name:
            parent_bone = edit_bones_by_name.get(parent_name)
            if parent_bone is None:
                raise RuntimeError(
                    f"Manual rig reference has missing parent '{parent_name}' "
                    f"for bone '{bone_name}'."
                )
            edit_bone.parent = parent_bone
            edit_bone.use_connect = bool(record.get("connected", False))
            if edit_bone.use_connect:
                joint_gap = (edit_bone.head - parent_bone.tail).length
                if joint_gap > 1e-5:
                    raise RuntimeError(
                        f"Connected manual joint '{parent_name}' -> '{bone_name}' "
                        f"has a {joint_gap:.6f}m reference gap."
                    )
        elif record.get("connected", False):
            raise RuntimeError(
                f"Root bone '{bone_name}' cannot be connected without a parent."
            )

    bpy.ops.object.mode_set(mode="OBJECT")



    # Skin the complete reference surface to the established 19-bone rig.
    # Root remains a non-deforming global control; the other 18 bones receive
    # normalized anatomical weights based on their measured rest segments.
    _weight_body_to_reference_rig(body, armature)

    armature["character_rig_source"] = "user_manual_reference_rest_rig"
    armature["character_rig_stage"] = "weighted_reference_body_rig"
    armature["character_rig_body_width"] = float(body_width)
    armature["character_rig_body_depth"] = float(body_depth)
    armature["character_rig_body_height"] = float(body_height)
    armature["character_rig_landmarks"] = "manual_reference_rig_remapped_to_body_bounds_v1"
    armature["character_rig_hand_landmark_fit"] = (
        "manual_reference_hand_bones_remapped_to_body_bounds_v1"
    )
    armature["character_base_mesh"] = body.name
    armature["character_base_source"] = "MakeHuman HM08 CC0 complete body"
    armature["character_geometry_stage"] = "whole_body_silhouette_and_reduced_facets"
    armature["character_rigging_stage"] = "anatomical_vertex_weights_v1"

    if spec.height is not None:
        armature["character_requested_height_scale"] = float(
            profile["requested_height_scale"]
        )
    armature["character_base_mesh"] = body.name
    armature["character_base_source"] = "MakeHuman HM08 CC0 complete body"
    armature["character_geometry_stage"] = "whole_body_silhouette_and_facets"
    armature["character_rigging_stage"] = "anatomical_vertex_weights_v1"

    wardrobe = build_character_wardrobe(
        name=name,
        body=body,
        armature=armature,
        collection=col,
        shirt_rgb=spec.shirt_rgb,
        trousers_rgb=spec.trousers_rgb,
        shoe_rgb=spec.shoe_rgb,
        hat_rgb=spec.hair_rgb,
        hat_style=spec.hat_style,
        archetype=spec.archetype,
        sole_rgb=spec.sole_rgb,
    )
    armature["character_wardrobe_stage"] = "archetype_specific_wardrobe_v2"
    armature["character_wardrobe_slots"] = ["shirt", "trousers", "shoes", "hat"]

    extra_features = []
    if hair_cfg is not None or facial_hair_cfg is not None or eyebrows_cfg is not None or age_appearance != "adult" or face_preset != "neutral":
        from character_features import apply_character_features
        h_cfg = dict(hair_cfg) if hair_cfg is not None else {"style": spec.hair_style, "color": spec.hair_rgb}
        extra_features = apply_character_features(
            armature,
            body,
            col,
            name,
            archetype=spec.archetype,
            hair=h_cfg,
            facial_hair=facial_hair_cfg,
            eyebrows=eyebrows_cfg,
            age_appearance=age_appearance,
            face_preset=face_preset,
        )
        armature["character_features_stage"] = "humans_adapted_v1"

    return finalize_character_assembly(armature, [body, *wardrobe, *extra_features], spec)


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
    template_dir = ROOT / "character_templates"
    specs = [
        ("stylized_child_rigged.blend", "ChildBase", "child.json"),
        ("stylized_adult_male_rigged.blend", "AdultMaleBase", "adult_male.json"),
        ("stylized_adult_female_rigged.blend", "AdultFemaleBase", "adult_female.json"),
    ]
    for fname, cname, template_name in specs:
        template_path = template_dir / template_name
        if not template_path.is_file():
            raise FileNotFoundError(f"Character template is missing: {template_path}")
        with template_path.open("r", encoding="utf-8") as handle:
            template_spec = CharacterSpec.from_mapping(json.load(handle))
        _clear_scene()
        col = _col(cname)
        build_stylized_character(cname, col, spec=template_spec)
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
