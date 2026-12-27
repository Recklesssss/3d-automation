"""Output Layer — Deterministic Blender Execution Worker (v1.1).

Contains no AI agent. Receives validated, ordered operation batches conforming to
schemas/operation_and_result.schema.json, executes them strictly in order inside
Blender, persists obj["engine_id"] on created objects, maintains the editable
.blend project, and returns factual execution results and scene telemetry.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import traceback
from pathlib import Path

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector


def _blender_version_str() -> str:
    v = bpy.app.version
    return f"{v[0]}.{v[1]}.{v[2]}"


def _find_by_engine_id(engine_id: str):
    for obj in bpy.data.objects:
        if obj.get("engine_id") == engine_id:
            return obj
    return None


def _get_or_create_collection(name: str):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def _link_object(obj, collection_name: str | None = None):
    col = _get_or_create_collection(collection_name) if collection_name else bpy.context.scene.collection
    if obj.name not in col.objects:
        col.objects.link(obj)


def _clear_default_scene():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh, do_unlink=True)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat, do_unlink=True)
    for cam in list(bpy.data.cameras):
        bpy.data.cameras.remove(cam, do_unlink=True)
    for light in list(bpy.data.lights):
        bpy.data.lights.remove(light, do_unlink=True)


def _apply_transform(obj, params: dict):
    pos = params.get("position", [0.0, 0.0, 0.0])
    rot_deg = params.get("rotation_deg", [0.0, 0.0, 0.0])
    euler_order = params.get("euler_order", "XYZ")
    scale = params.get("scale", [1.0, 1.0, 1.0])
    obj.location = Vector((float(pos[0]), float(pos[1]), float(pos[2])))
    obj.rotation_mode = euler_order
    obj.rotation_euler = Euler(
        (math.radians(rot_deg[0]), math.radians(rot_deg[1]), math.radians(rot_deg[2])),
        euler_order,
    )
    obj.scale = Vector((float(scale[0]), float(scale[1]), float(scale[2])))


def _exec_create_box(op: dict) -> dict:
    p = op["parameters"]
    target_id = op["target_id"]
    w = float(p["width"])
    d = float(p["depth"])
    h = float(p["height"])
    ox, oy, oz = p.get("origin_offset", [0.0, 0.0, 0.0])

    mesh = bpy.data.meshes.new(p.get("name", target_id))
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((w, d, h, 1.0)))
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector((-ox, -oy, -oz)))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(p.get("name", target_id), mesh)
    obj["engine_id"] = target_id
    _link_object(obj, p.get("collection"))
    _apply_transform(obj, p)
    return {"affected_engine_ids": [target_id]}


def _exec_create_cylinder(op: dict) -> dict:
    p = op["parameters"]
    target_id = op["target_id"]
    radius = float(p["radius"])
    height = float(p["height"])
    segments = int(p.get("segments", 32))
    ox, oy, oz = p.get("origin_offset", [0.0, 0.0, 0.0])

    mesh = bpy.data.meshes.new(p.get("name", target_id))
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=height,
    )
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector((-ox, -oy, -oz)))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(p.get("name", target_id), mesh)
    obj["engine_id"] = target_id
    _link_object(obj, p.get("collection"))
    _apply_transform(obj, p)
    return {"affected_engine_ids": [target_id]}


def _exec_boolean_difference(op: dict) -> dict:
    p = op["parameters"]
    target_id = p["target_object_id"]
    cutter_id = p["cutter_object_id"]
    target = _find_by_engine_id(target_id)
    cutter = _find_by_engine_id(cutter_id)
    if target is None:
        raise RuntimeError(f"Boolean target object '{target_id}' not found.")
    if cutter is None:
        raise RuntimeError(f"Boolean cutter object '{cutter_id}' not found.")

    bpy.context.view_layer.update()
    mod = target.modifiers.new(name=f"Bool_{cutter_id}", type="BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = p.get("solver", "EXACT")
    mod.object = cutter

    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_target = target.evaluated_get(depsgraph)
    new_mesh = bpy.data.meshes.new_from_object(eval_target)
    old_mesh = target.data
    target.modifiers.remove(mod)
    target.data = new_mesh
    if old_mesh and old_mesh.users == 0:
        bpy.data.meshes.remove(old_mesh)

    if p.get("delete_cutter", True):
        cutter_mesh = cutter.data
        bpy.data.objects.remove(cutter, do_unlink=True)
        if cutter_mesh and cutter_mesh.users == 0:
            bpy.data.meshes.remove(cutter_mesh)

    bpy.context.view_layer.update()
    return {"affected_engine_ids": [target_id, cutter_id]}


def _exec_set_parent(op: dict) -> dict:
    p = op["parameters"]
    child_id = p["child_id"]
    parent_id = p["parent_id"]
    child = _find_by_engine_id(child_id)
    parent = _find_by_engine_id(parent_id)
    if child is None:
        raise RuntimeError(f"Child object '{child_id}' not found.")
    if parent is None:
        raise RuntimeError(f"Parent object '{parent_id}' not found.")
    bpy.context.view_layer.update()
    world_mat = child.matrix_world.copy()
    child.parent = parent
    if p.get("keep_world_transform", True):
        child.matrix_world = world_mat
    return {"affected_engine_ids": [child_id, parent_id]}


def _exec_assign_pbr(op: dict) -> dict:
    p = op["parameters"]
    target_id = p["target_id"]
    obj = _find_by_engine_id(target_id)
    if obj is None or obj.type != "MESH":
        raise RuntimeError(f"Mesh object '{target_id}' not found for material assignment.")

    mat_name = p.get("material_name", p.get("material_id", f"Mat_{target_id}"))
    mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(name=mat_name)
    mat["engine_id"] = p.get("material_id", mat_name)
    mat.use_nodes = True

    bsdf = next(
        (n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None
    )
    if bsdf is None:
        bsdf = mat.node_tree.nodes.new(type="ShaderNodeBsdfPrincipled")

    if "base_color" in p and "Base Color" in bsdf.inputs:
        bc = list(p["base_color"])
        if len(bc) == 3:
            bc.append(1.0)
        rgba = tuple(float(x) for x in bc)
        bsdf.inputs["Base Color"].default_value = rgba
        mat.diffuse_color = rgba
    if "roughness" in p and "Roughness" in bsdf.inputs:
        bsdf.inputs["Roughness"].default_value = float(p["roughness"])
    if "metallic" in p and "Metallic" in bsdf.inputs:
        bsdf.inputs["Metallic"].default_value = float(p["metallic"])
    if "alpha" in p and "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = float(p["alpha"])
    if "transmission" in p and "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = float(p["transmission"])
    if "emission_color" in p and "Emission Color" in bsdf.inputs:
        ec = list(p["emission_color"])
        if len(ec) == 3:
            ec.append(1.0)
        bsdf.inputs["Emission Color"].default_value = tuple(float(x) for x in ec)
    if "emission_strength" in p and "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = float(p["emission_strength"])

    if len(obj.data.materials) == 0:
        obj.data.materials.append(mat)
    else:
        obj.data.materials[0] = mat
    return {"affected_engine_ids": [target_id]}


def _make_mat(name: str, rgba: tuple[float, float, float, float], roughness: float = 0.65, metallic: float = 0.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.diffuse_color = rgba
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        bsdf = mat.node_tree.nodes.new(type="ShaderNodeBsdfPrincipled")
    if "Base Color" in bsdf.inputs:
        bsdf.inputs["Base Color"].default_value = rgba
    if "Roughness" in bsdf.inputs:
        bsdf.inputs["Roughness"].default_value = float(roughness)
    if "Metallic" in bsdf.inputs:
        bsdf.inputs["Metallic"].default_value = float(metallic)
    return mat


def _rgba(color, default=(0.8, 0.8, 0.8, 1.0)) -> tuple[float, float, float, float]:
    if not color:
        return default
    c = [float(x) for x in color]
    if len(c) == 3:
        c.append(1.0)
    return (c[0], c[1], c[2], c[3])


def _create_skinned_part(
    name: str,
    arm_obj,
    bone_name: str,
    mat,
    bm: bmesh.types.BMesh,
    collection_name: str | None,
    engine_id: str,
):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj["engine_id"] = engine_id
    obj.data.materials.append(mat)
    _link_object(obj, collection_name)
    obj.parent = arm_obj
    obj.matrix_parent_inverse = Matrix.Identity(4)

    vg = obj.vertex_groups.new(name=bone_name)
    if len(mesh.vertices) > 0:
        vg.add(list(range(len(mesh.vertices))), 1.0, "REPLACE")

    mod = obj.modifiers.new(name="Armature", type="ARMATURE")
    mod.object = arm_obj
    return obj


def _bm_box(center: tuple[float, float, float], size: tuple[float, float, float]) -> bmesh.types.BMesh:
    bm = bmesh.new()
    sx, sy, sz = size
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((sx, sy, sz, 1.0)))
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector(center))
    return bm


def _bm_tapered_limb(
    p_start: tuple[float, float, float],
    p_end: tuple[float, float, float],
    r_start: float,
    r_end: float,
    segments: int = 8,
) -> bmesh.types.BMesh:
    bm = bmesh.new()
    v0 = Vector(p_start)
    v1 = Vector(p_end)
    axis = v1 - v0
    length = axis.length
    mid = (v0 + v1) * 0.5
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=r_start,
        radius2=r_end,
        depth=length,
    )
    rot_quat = Vector((0.0, 0.0, 1.0)).rotation_difference(axis.normalized())
    bmesh.ops.rotate(bm, verts=bm.verts, cent=Vector((0.0, 0.0, 0.0)), matrix=rot_quat.to_matrix())
    bmesh.ops.translate(bm, verts=bm.verts, vec=mid)
    return bm


def _bm_uv_sphere(center: tuple[float, float, float], scale: tuple[float, float, float], segs: int = 10, rings: int = 7) -> bmesh.types.BMesh:
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
    bmesh.ops.scale(bm, vec=Vector(scale), verts=bm.verts)
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector(center))
    return bm


def _exec_create_humanoid_rigged(op: dict) -> dict:
    p = op["parameters"]
    target_id = op["target_id"]
    name = p.get("name", target_id)
    col = p.get("collection", name)
    variant = p.get("variant", "male")
    h = float(p.get("height", 1.75))
    s = h / 1.75  # normalized scale factor
    has_ponytail = bool(p.get("has_ponytail", variant == "female"))

    shirt_mat = _make_mat(f"{name}_Shirt", _rgba(p.get("shirt_color"), (0.18, 0.36, 0.65, 1.0)), roughness=0.72)
    trousers_mat = _make_mat(f"{name}_Trousers", _rgba(p.get("trousers_color"), (0.09, 0.09, 0.11, 1.0)), roughness=0.78)
    shoe_mat = _make_mat(f"{name}_Sneakers", _rgba(p.get("shoe_color"), (0.92, 0.92, 0.94, 1.0)), roughness=0.55)
    skin_mat = _make_mat(f"{name}_Skin", _rgba(p.get("skin_color"), (0.86, 0.66, 0.52, 1.0)), roughness=0.62)
    hair_mat = _make_mat(f"{name}_Hair", _rgba(p.get("hair_color"), (0.12, 0.09, 0.07, 1.0)), roughness=0.75)
    eye_mat = _make_mat(f"{name}_Eyes", (0.06, 0.05, 0.05, 1.0), roughness=0.25)
    mouth_mat = _make_mat(f"{name}_Mouth", (0.52, 0.25, 0.22, 1.0), roughness=0.6)

    # Body proportions in armature local space (Forward = -Y, Up = +Z, Right = -X, Left = +X)
    hip_z = 0.92 * s
    waist_z = 1.04 * s
    chest_z = 1.38 * s
    neck_z = 1.46 * s
    head_base_z = 1.50 * s
    head_top_z = 1.74 * s
    shoulder_w = (0.20 if variant == "male" else 0.175) * s
    hip_w = (0.105 if variant == "male" else 0.115) * s
    elbow_z = 1.13 * s
    wrist_z = 0.89 * s
    hand_end_z = 0.77 * s
    knee_z = 0.50 * s
    ankle_z = 0.09 * s

    # 1. Create Armature with hierarchical bones
    arm_data = bpy.data.armatures.new(f"{name}_Armature")
    arm_obj = bpy.data.objects.new(name, arm_data)
    arm_obj["engine_id"] = target_id
    _link_object(arm_obj, col)
    _apply_transform(arm_obj, p)

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    def add_bone(bname, head, tail, parent=None, connect=False):
        b = eb.new(bname)
        b.head = Vector(head)
        b.tail = Vector(tail)
        if parent is not None:
            b.parent = eb[parent]
            b.use_connect = connect
        return b

    add_bone("root", (0.0, 0.0, 0.0), (0.0, -0.25 * s, 0.0))
    add_bone("hips", (0.0, 0.0, hip_z), (0.0, 0.0, waist_z), "root", False)
    add_bone("spine", (0.0, 0.0, waist_z), (0.0, 0.0, chest_z), "hips", True)
    add_bone("neck", (0.0, 0.0, chest_z), (0.0, 0.0, head_base_z), "spine", True)
    add_bone("head", (0.0, 0.0, head_base_z), (0.0, 0.0, head_top_z), "neck", True)
    if has_ponytail:
        add_bone("ponytail", (0.0, 0.09 * s, 1.66 * s), (0.0, 0.22 * s, 1.46 * s), "head", False)

    for side, sx in (("R", -1.0), ("L", 1.0)):
        add_bone(f"upper_arm_{side}", (sx * shoulder_w, 0.0, chest_z), (sx * (shoulder_w + 0.05 * s), 0.0, elbow_z), "spine", False)
        add_bone(f"forearm_{side}", (sx * (shoulder_w + 0.05 * s), 0.0, elbow_z), (sx * (shoulder_w + 0.07 * s), -0.02 * s, wrist_z), f"upper_arm_{side}", True)
        add_bone(f"hand_{side}", (sx * (shoulder_w + 0.07 * s), -0.02 * s, wrist_z), (sx * (shoulder_w + 0.07 * s), -0.03 * s, hand_end_z), f"forearm_{side}", True)
        add_bone(f"thigh_{side}", (sx * hip_w, 0.0, hip_z), (sx * hip_w, 0.0, knee_z), "hips", False)
        add_bone(f"shin_{side}", (sx * hip_w, 0.0, knee_z), (sx * hip_w, 0.0, ankle_z), f"thigh_{side}", True)
        add_bone(f"foot_{side}", (sx * hip_w, 0.0, ankle_z), (sx * hip_w, -0.17 * s, 0.02 * s), f"shin_{side}", True)

    bpy.ops.object.mode_set(mode="OBJECT")

    affected = [target_id]

    def part(suffix, bone, mat, bm):
        pid = f"{target_id}_{suffix}"
        _create_skinned_part(f"{name}_{suffix}", arm_obj, bone, mat, bm, col, pid)
        affected.append(pid)

    # 2. Connected low-poly body meshes skinned to bones
    torso_w = (0.31 if variant == "male" else 0.25) * s
    pelvis_w = (0.28 if variant == "male" else 0.30) * s
    part("Pelvis", "hips", trousers_mat, _bm_box((0.0, 0.0, 0.96 * s), (pelvis_w, 0.17 * s, 0.17 * s)))
    part("Torso", "spine", shirt_mat, _bm_box((0.0, 0.0, 1.22 * s), (torso_w, 0.18 * s, 0.39 * s)))
    part("Neck", "neck", skin_mat, _bm_tapered_limb((0.0, 0.0, 1.40 * s), (0.0, 0.0, 1.52 * s), 0.055 * s, 0.05 * s, 8))

    # Head & facial features (facing -Y)
    part("Head", "head", skin_mat, _bm_uv_sphere((0.0, 0.0, 1.62 * s), (0.105 * s, 0.115 * s, 0.125 * s), 10, 7))
    part("Nose", "head", skin_mat, _bm_box((0.0, -0.115 * s, 1.61 * s), (0.026 * s, 0.032 * s, 0.042 * s)))
    part("Eye_L", "head", eye_mat, _bm_box((0.038 * s, -0.102 * s, 1.64 * s), (0.024 * s, 0.018 * s, 0.018 * s)))
    part("Eye_R", "head", eye_mat, _bm_box((-0.038 * s, -0.102 * s, 1.64 * s), (0.024 * s, 0.018 * s, 0.018 * s)))
    part("Brow_L", "head", hair_mat, _bm_box((0.038 * s, -0.105 * s, 1.665 * s), (0.038 * s, 0.016 * s, 0.011 * s)))
    part("Brow_R", "head", hair_mat, _bm_box((-0.038 * s, -0.105 * s, 1.665 * s), (0.038 * s, 0.016 * s, 0.011 * s)))
    part("Mouth", "head", mouth_mat, _bm_box((0.0, -0.103 * s, 1.565 * s), (0.052 * s, 0.014 * s, 0.012 * s)))
    part("HairCap", "head", hair_mat, _bm_uv_sphere((0.0, 0.016 * s, 1.665 * s), (0.114 * s, 0.12 * s, 0.092 * s), 10, 6))
    if has_ponytail:
        part("Ponytail", "ponytail", hair_mat, _bm_tapered_limb((0.0, 0.09 * s, 1.66 * s), (0.0, 0.22 * s, 1.44 * s), 0.042 * s, 0.018 * s, 8))

    # Limbs, sleeves, hands, trousers, and white sneakers
    for side, sx in (("R", -1.0), ("L", 1.0)):
        sh = (sx * shoulder_w, 0.0, chest_z)
        el = (sx * (shoulder_w + 0.05 * s), 0.0, elbow_z)
        wr = (sx * (shoulder_w + 0.07 * s), -0.02 * s, wrist_z)
        sleeve_end = (sx * (shoulder_w + 0.025 * s), 0.0, 1.25 * s)
        part(f"Sleeve_{side}", f"upper_arm_{side}", shirt_mat, _bm_tapered_limb(sh, sleeve_end, 0.062 * s, 0.056 * s, 8))
        part(f"UpperArm_{side}", f"upper_arm_{side}", skin_mat, _bm_tapered_limb(sh, el, 0.046 * s, 0.040 * s, 8))
        part(f"Forearm_{side}", f"forearm_{side}", skin_mat, _bm_tapered_limb(el, wr, 0.039 * s, 0.032 * s, 8))
        part(f"Hand_{side}", f"hand_{side}", skin_mat, _bm_box((sx * (shoulder_w + 0.07 * s), -0.025 * s, 0.83 * s), (0.042 * s, 0.072 * s, 0.11 * s)))

        hip_pt = (sx * hip_w, 0.0, hip_z)
        knee_pt = (sx * hip_w, 0.0, knee_z)
        ank_pt = (sx * hip_w, 0.0, ankle_z)
        part(f"Thigh_{side}", f"thigh_{side}", trousers_mat, _bm_tapered_limb(hip_pt, knee_pt, 0.082 * s, 0.065 * s, 8))
        part(f"Shin_{side}", f"shin_{side}", trousers_mat, _bm_tapered_limb(knee_pt, ank_pt, 0.064 * s, 0.048 * s, 8))
        # Sneaker sits cleanly on Z = 0.0 (bottom at 0.0, height 0.09*s)
        part(f"Shoe_{side}", f"foot_{side}", shoe_mat, _bm_box((sx * hip_w, -0.065 * s, 0.045 * s), (0.092 * s, 0.23 * s, 0.09 * s)))

    return {"affected_engine_ids": affected}


def _exec_spawn_stylized_character(op: dict) -> dict:
    """Instantiate the shared faceted character library through a registered capability."""
    p = op["parameters"]
    target_id = op["target_id"]
    name = p.get("name", target_id)
    collection_name = p.get("collection", name)
    col = _get_or_create_collection(collection_name)

    engine_dir = str(Path(__file__).resolve().parent)
    if engine_dir not in sys.path:
        sys.path.insert(0, engine_dir)
    import stylized_library as lib

    if "outfit" in p and p["outfit"]:
        import wardrobe_library as wl
        arm_obj = wl.spawn_normalized_character(
            name, col,
            archetype=p.get("archetype", "adult_male"),
            outfit=p.get("outfit"),
            hair=p.get("hair"),
            facial_hair=p.get("facial_hair"),
            eyebrows=p.get("eyebrows"),
            age_appearance=p.get("age_appearance", "adult"),
            face_preset=p.get("face_preset", "neutral"),
            skin_rgb=tuple(p.get("skin_rgb", [0.90, 0.72, 0.58])),
            engine_id=target_id,
        )
        _apply_transform(arm_obj, p)
        if len(arm_obj.data.bones) != 19:
            raise RuntimeError(f"Character '{target_id}' expected 19 bones, found {len(arm_obj.data.bones)}.")
        return {
            "object_name": arm_obj.name,
            "engine_id": target_id,
            "bone_count": len(arm_obj.data.bones),
            "verified": True,
        }

    arm_obj = lib.build_stylized_character(
        name,
        col,
        archetype=p.get("archetype", "adult_male"),
        hair_style=p.get("hair_style", "short_bangs"),
        hat_style=p.get("hat_style", "none"),
        shirt_rgb=tuple(p.get("shirt_rgb", [0.10, 0.40, 0.88])),
        shorts_rgb=tuple(p.get("shorts_rgb", [0.18, 0.28, 0.44])),
        shoe_rgb=tuple(p.get("shoe_rgb", [0.86, 0.16, 0.18])),
        skin_rgb=tuple(p.get("skin_rgb", [0.94, 0.76, 0.63])),
        hair_rgb=tuple(p.get("hair_rgb", [0.30, 0.18, 0.11])),
        engine_id=target_id,
        hair_cfg=p.get("hair"),
        facial_hair_cfg=p.get("facial_hair"),
        eyebrows_cfg=p.get("eyebrows"),
        age_appearance=p.get("age_appearance", "adult"),
        face_preset=p.get("face_preset", "neutral"),
    )
    _apply_transform(arm_obj, p)

    if len(arm_obj.data.bones) != 19:
        raise RuntimeError(
            f"Character '{target_id}' expected the manual 19-bone rig, "
            f"found {len(arm_obj.data.bones)}."
        )

    # Reject generic substitutions: this capability must instantiate the
    # vendored MakeHuman source body and the user's manually corrected rig.
    base_mesh_name = arm_obj.get("character_base_mesh")
    body = bpy.data.objects.get(str(base_mesh_name)) if base_mesh_name else None
    if arm_obj.get("character_base_source") != "MakeHuman HM08 CC0 complete body":
        raise RuntimeError(
            f"Character '{target_id}' was not built from the approved MakeHuman base."
        )
    if body is None or body.type != "MESH":
        raise RuntimeError(
            f"Character '{target_id}' is missing its MakeHuman base mesh '{base_mesh_name}'."
        )
    if body.parent != arm_obj or body.get("character_geometry_source") != "MakeHuman HM08 base.obj":
        raise RuntimeError(
            f"Character '{target_id}' has an invalid MakeHuman base mesh attachment/source."
        )

    decimate = next(
        (modifier for modifier in body.modifiers if modifier.type == "DECIMATE"),
        None,
    )
    if decimate is None or abs(float(decimate.ratio) - 0.06) > 1e-6:
        actual_ratio = float(decimate.ratio) if decimate else None
        raise RuntimeError(
            f"Character '{target_id}' must use the 0.06 MakeHuman base decimation; "
            f"found {actual_ratio}."
        )
    armature_modifier = next(
        (modifier for modifier in body.modifiers if modifier.type == "ARMATURE"),
        None,
    )
    if armature_modifier is None or armature_modifier.object != arm_obj:
        raise RuntimeError(
            f"Character '{target_id}' base mesh is not skinned to its own manual rig."
        )

    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated_body = body.evaluated_get(depsgraph)
    evaluated_mesh = evaluated_body.to_mesh()
    try:
        evaluated_face_count = len(evaluated_mesh.polygons)
    finally:
        evaluated_body.to_mesh_clear()

    arm_obj["character_base_geometry_source"] = body.get("character_geometry_source")
    arm_obj["character_base_decimate_ratio"] = float(decimate.ratio)
    arm_obj["character_base_evaluated_face_count"] = int(evaluated_face_count)
    arm_obj["character_base_mesh_name"] = body.name
    arm_obj["character_base_rig_bound"] = True
    if evaluated_face_count <= 0:
        raise RuntimeError(f"Character '{target_id}' MakeHuman base has no evaluated faces.")

    component_names = json.loads(arm_obj.get("character_component_names", "[]"))
    component_objects = [bpy.data.objects.get(component_name) for component_name in component_names]
    if any(component is None for component in component_objects):
        missing = [
            component_name for component_name, component in zip(component_names, component_objects)
            if component is None
        ]
        raise RuntimeError(
            f"Character '{target_id}' assembly manifest references missing components: {missing}."
        )
    wardrobe_slots = {
        component.get("wardrobe_slot")
        for component in component_objects
        if component is not None and component.get("wardrobe_slot")
    }
    required_wardrobe = {"shirt", "trousers", "shoes"}
    if not required_wardrobe.issubset(wardrobe_slots):
        raise RuntimeError(
            f"Character '{target_id}' wardrobe is incomplete: "
            f"expected {sorted(required_wardrobe)}, found {sorted(wardrobe_slots)}."
        )
    for component in component_objects:
        if component is None or component.get("wardrobe_slot") is None:
            continue
        arm_mod = next(
            (modifier for modifier in component.modifiers if modifier.type == "ARMATURE"),
            None,
        )
        if component.parent != arm_obj or arm_mod is None or arm_mod.object != arm_obj:
            raise RuntimeError(
                f"Character '{target_id}' wardrobe component '{component.name}' is not bound to its own rig."
            )
        if float(component.get("character_surface_offset_m", 0.0)) < 0.005:
            raise RuntimeError(
                f"Character '{target_id}' wardrobe component '{component.name}' "
                "has no verified outward garment offset."
            )
        if not component.data.materials or component.data.materials[0] is None:
            raise RuntimeError(
                f"Character '{target_id}' wardrobe component '{component.name}' "
                "has no assigned garment material."
            )

    arm_obj["character_wardrobe_verified_slots"] = sorted(wardrobe_slots)
    arm_obj["character_wardrobe_verified_component_count"] = len(
        [component for component in component_objects if component and component.get("wardrobe_slot")]
    )
    return {"affected_engine_ids": [target_id]}


def _exec_keyframe_pose(op: dict, sampled_frames_by_id: dict) -> dict:
    p = op["parameters"]
    target_id = p["target_id"]
    arm_obj = _find_by_engine_id(target_id)
    if arm_obj is None or arm_obj.type != "ARMATURE":
        raise RuntimeError(f"Armature target '{target_id}' not found for pose animation.")

    scene = bpy.context.scene
    if "fps" in p:
        scene.render.fps = int(p["fps"])
    if "frame_start" in p:
        scene.frame_start = int(p["frame_start"])
    if "frame_end" in p:
        scene.frame_end = int(p["frame_end"])

    euler_order = p.get("euler_order", "XYZ")
    arm_obj.rotation_mode = euler_order

    frames_seen = sampled_frames_by_id.setdefault(target_id, set())
    for kf in p["keyframes"]:
        frame = int(kf["frame"])
        frames_seen.add(frame)
        if "object_location" in kf:
            loc = kf["object_location"]
            arm_obj.location = Vector((float(loc[0]), float(loc[1]), float(loc[2])))
            arm_obj.keyframe_insert(data_path="location", frame=frame)
        if "object_rotation_deg" in kf:
            rot = kf["object_rotation_deg"]
            arm_obj.rotation_euler = Euler(
                (math.radians(rot[0]), math.radians(rot[1]), math.radians(rot[2])),
                euler_order,
            )
            arm_obj.keyframe_insert(data_path="rotation_euler", frame=frame)
        for bone_name, bvals in kf.get("bones", {}).items():
            pb = arm_obj.pose.bones.get(bone_name)
            if pb is None:
                raise RuntimeError(
                    f"Animation target '{target_id}' is missing required bone '{bone_name}'."
                )
            pb.rotation_mode = euler_order
            if "rotation_deg" in bvals:
                r = bvals["rotation_deg"]
                pb.rotation_euler = Euler(
                    (math.radians(r[0]), math.radians(r[1]), math.radians(r[2])),
                    euler_order,
                )
                pb.keyframe_insert(data_path="rotation_euler", frame=frame)
            if "location" in bvals:
                bl = bvals["location"]
                pb.location = Vector((float(bl[0]), float(bl[1]), float(bl[2])))
                pb.keyframe_insert(data_path="location", frame=frame)

    return {"affected_engine_ids": [target_id]}


def _exec_keyframe_transform(op: dict, sampled_frames_by_id: dict) -> dict:
    p = op["parameters"]
    target_id = p["target_id"]
    obj = _find_by_engine_id(target_id)
    if obj is None:
        raise RuntimeError(f"Animation target '{target_id}' not found.")

    scene = bpy.context.scene
    if "fps" in p:
        scene.render.fps = int(p["fps"])
    if "frame_start" in p:
        scene.frame_start = int(p["frame_start"])
    if "frame_end" in p:
        scene.frame_end = int(p["frame_end"])

    euler_order = p.get("euler_order", obj.rotation_mode if obj.rotation_mode in {"XYZ","XZY","YXZ","YZX","ZXY","ZYX"} else "XYZ")
    obj.rotation_mode = euler_order

    frames_seen = sampled_frames_by_id.setdefault(target_id, set())
    for kf in p["keyframes"]:
        frame = int(kf["frame"])
        frames_seen.add(frame)
        if "location" in kf:
            obj.location = Vector((float(kf["location"][0]), float(kf["location"][1]), float(kf["location"][2])))
            obj.keyframe_insert(data_path="location", frame=frame)
        if "rotation_deg" in kf:
            r = kf["rotation_deg"]
            obj.rotation_euler = Euler(
                (math.radians(r[0]), math.radians(r[1]), math.radians(r[2])),
                euler_order,
            )
            obj.keyframe_insert(data_path="rotation_euler", frame=frame)
        if "scale" in kf:
            s = kf["scale"]
            obj.scale = Vector((float(s[0]), float(s[1]), float(s[2])))
            obj.keyframe_insert(data_path="scale", frame=frame)

    return {"affected_engine_ids": [target_id]}


def _exec_create_text(op: dict) -> dict:
    """Create editable text geometry through the registered text capability."""
    p = op["parameters"]
    target_id = op["target_id"]
    curve = bpy.data.curves.new(name=p.get("name", target_id), type="FONT")
    curve.body = str(p["body"])
    curve.size = float(p.get("size", 1.0))
    curve.align_x = p.get("align", "LEFT")
    curve.extrude = float(p.get("extrude", 0.0))
    obj = bpy.data.objects.new(p.get("name", target_id), curve)
    obj["engine_id"] = target_id
    _link_object(obj, p.get("collection"))
    _apply_transform(obj, p)
    color = list(p.get("color", [0.02, 0.02, 0.02, 1.0]))
    if len(color) == 3:
        color.append(1.0)
    mat = bpy.data.materials.new(name=f"Mat_{target_id}")
    mat.diffuse_color = tuple(float(c) for c in color)
    mat.use_nodes = True
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf:
        bsdf.inputs["Base Color"].default_value = tuple(float(c) for c in color)
    curve.materials.append(mat)
    return {"affected_engine_ids": [target_id]}


def _exec_create_camera(op: dict) -> dict:
    p = op["parameters"]
    target_id = op["target_id"]
    cam_data = bpy.data.cameras.new(p.get("name", target_id))
    cam_data.lens = float(p.get("lens_mm", 35.0))
    cam_obj = bpy.data.objects.new(p.get("name", target_id), cam_data)
    cam_obj["engine_id"] = target_id
    _link_object(cam_obj, p.get("collection"))
    _apply_transform(cam_obj, p)
    scene = bpy.context.scene
    if p.get("set_active", True):
        scene.camera = cam_obj
    for frame in sorted({int(value) for value in p.get("cut_frames", [])}):
        marker = scene.timeline_markers.new(f"CAMERA_CUT_{target_id}", frame=frame)
        marker.camera = cam_obj
    return {"affected_engine_ids": [target_id]}


def _exec_create_light(op: dict) -> dict:
    p = op["parameters"]
    target_id = op["target_id"]
    light_type = p.get("light_type", "SUN")
    light_data = bpy.data.lights.new(p.get("name", target_id), type=light_type)
    light_data.energy = float(p.get("energy", 3.0))
    if "color" in p:
        light_data.color = tuple(float(c) for c in p["color"][:3])
    light_obj = bpy.data.objects.new(p.get("name", target_id), light_data)
    light_obj["engine_id"] = target_id
    _link_object(light_obj, p.get("collection"))
    _apply_transform(light_obj, p)
    return {"affected_engine_ids": [target_id]}


def _exec_save_blend(op: dict, state: dict) -> dict:
    path = Path(op["parameters"]["filepath"]).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    state["blend_file_path"] = str(path)
    state["output_artifacts"].append(str(path))
    return {"affected_engine_ids": []}


def _exec_render_frame(op: dict, state: dict) -> dict:
    p = op["parameters"]
    scene = bpy.context.scene
    if "frame" in p:
        scene.frame_set(int(p["frame"]))
    if "resolution_x" in p:
        scene.render.resolution_x = int(p["resolution_x"])
    if "resolution_y" in p:
        scene.render.resolution_y = int(p["resolution_y"])
    scene.render.engine = p.get("render_engine", "BLENDER_WORKBENCH")
    if scene.render.engine == "CYCLES" and "samples" in p:
        scene.cycles.device = "CPU"
        scene.cycles.samples = int(p["samples"])
        scene.cycles.use_denoising = False
    if "world_color" in p:
        world = scene.world or bpy.data.worlds.new("World")
        scene.world = world
        world.use_nodes = True
        bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
        if bg:
            wc = p["world_color"]
            bg.inputs["Color"].default_value = (float(wc[0]), float(wc[1]), float(wc[2]), 1.0)
            bg.inputs["Strength"].default_value = float(p.get("world_strength", 1.0))
    out_path = Path(p["filepath"]).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)
    state["output_artifacts"].append(str(out_path))
    return {"affected_engine_ids": []}


def _world_bbox(obj):
    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs = [c.x for c in corners]
    ys = [c.y for c in corners]
    zs = [c.z for c in corners]
    return [round(min(xs), 6), round(min(ys), 6), round(min(zs), 6)], [
        round(max(xs), 6),
        round(max(ys), 6),
        round(max(zs), 6),
    ]


def _collect_telemetry(sampled_frames_by_id: dict) -> list[dict]:
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()
    scene.frame_set(scene.frame_start)
    bpy.context.view_layer.update()

    telemetry = []
    for obj in bpy.data.objects:
        eid = obj.get("engine_id")
        if not eid:
            continue
        mw = obj.matrix_world
        loc = mw.to_translation()
        euler = mw.to_euler(obj.rotation_mode if obj.rotation_mode in {"XYZ","XZY","YXZ","YZX","ZXY","ZYX"} else "XYZ")
        dims = obj.dimensions
        item = {
            "engine_id": str(eid),
            "blender_name": obj.name,
            "world_position": [round(loc.x, 6), round(loc.y, 6), round(loc.z, 6)],
            "rotation_euler_deg": [
                round(math.degrees(euler.x), 6),
                round(math.degrees(euler.y), 6),
                round(math.degrees(euler.z), 6),
            ],
            "rotation_mode": obj.rotation_mode,
            "scale": [round(obj.scale.x, 6), round(obj.scale.y, 6), round(obj.scale.z, 6)],
            "dimensions": [round(dims.x, 6), round(dims.y, 6), round(dims.z, 6)],
        }
        if obj.parent and obj.parent.get("engine_id"):
            item["parent_engine_id"] = str(obj.parent["engine_id"])
        if obj.type == "MESH":
            bmin, bmax = _world_bbox(obj)
            item["bbox_world_min"] = bmin
            item["bbox_world_max"] = bmax
            props = {
                "vertex_count": len(obj.data.vertices),
                "polygon_count": len(obj.data.polygons),
            }
            if obj.data.materials:
                props["material_name"] = obj.data.materials[0].name
        elif obj.type == "ARMATURE":
            props = {
                "object_type": obj.type,
                "bone_count": len(obj.data.bones),
                "bones": [b.name for b in obj.data.bones],
            }
            for key in (
                "character_base_source",
                "character_base_geometry_source",
                "character_base_decimate_ratio",
                "character_base_evaluated_face_count",
                "character_base_mesh_name",
                "character_base_rig_bound",
                "character_rig_source",
            ):
                if key in obj:
                    props[key] = obj[key]
        else:
            props = {"object_type": obj.type}

        if eid in sampled_frames_by_id:
            samples = {}
            for fr in sorted(sampled_frames_by_id[eid]):
                scene.frame_set(fr)
                bpy.context.view_layer.update()
                f_mw = obj.matrix_world
                f_loc = f_mw.to_translation()
                f_euler = f_mw.to_euler(obj.rotation_mode if obj.rotation_mode in {"XYZ","XZY","YXZ","YZX","ZXY","ZYX"} else "XYZ")
                entry = {
                    "world_position": [round(f_loc.x, 6), round(f_loc.y, 6), round(f_loc.z, 6)],
                    "rotation_euler_deg": [
                        round(math.degrees(f_euler.x), 6),
                        round(math.degrees(f_euler.y), 6),
                        round(math.degrees(f_euler.z), 6),
                    ],
                }
                if obj.type == "MESH":
                    fbmin, fbmax = _world_bbox(obj)
                    entry["bbox_world_min"] = fbmin
                    entry["bbox_world_max"] = fbmax
                elif obj.type == "ARMATURE":
                    pb_info = {}
                    for pb in obj.pose.bones:
                        r = pb.rotation_euler
                        if abs(r.x) > 1e-4 or abs(r.y) > 1e-4 or abs(r.z) > 1e-4:
                            pb_info[pb.name] = [
                                round(math.degrees(r.x), 3),
                                round(math.degrees(r.y), 3),
                                round(math.degrees(r.z), 3),
                            ]
                    entry["pose_bones_deg"] = pb_info
                samples[str(fr)] = entry
            props["sampled_frames"] = samples
            props["fps"] = scene.render.fps
            props["frame_start"] = scene.frame_start
            props["frame_end"] = scene.frame_end
            scene.frame_set(scene.frame_start)
            bpy.context.view_layer.update()

        item["properties"] = props
        telemetry.append(item)
    return telemetry


def run_env() -> dict:
    return {
        "message_type": "environment_info",
        "blender_version": _blender_version_str(),
        "environment_status": "ready",
    }


def run_execute(batch: dict) -> dict:
    _clear_default_scene()
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    state = {"blend_file_path": None, "output_artifacts": []}
    sampled_frames_by_id: dict[str, set[int]] = {}
    op_results = []
    failed_ops: set[str] = set()

    for op in batch["operations"]:
        op_id = op["op_id"]
        cap_id = op["capability_id"]
        target_id = op.get("target_id")
        deps = op.get("depends_on", [])

        if any(d in failed_ops for d in deps):
            failed_ops.add(op_id)
            r = {
                "op_id": op_id,
                "capability_id": cap_id,
                "status": "skipped",
                "error_message": "Skipped because prerequisite operation failed.",
            }
            if target_id:
                r["target_id"] = target_id
            op_results.append(r)
            continue

        try:
            if cap_id == "mesh.create_box":
                info = _exec_create_box(op)
            elif cap_id == "mesh.create_cylinder":
                info = _exec_create_cylinder(op)
            elif cap_id == "mesh.boolean_difference":
                info = _exec_boolean_difference(op)
            elif cap_id == "object.set_parent":
                info = _exec_set_parent(op)
            elif cap_id == "material.assign_pbr":
                info = _exec_assign_pbr(op)
            elif cap_id == "animation.keyframe_transform":
                info = _exec_keyframe_transform(op, sampled_frames_by_id)
            elif cap_id == "character.create_humanoid_rigged":
                info = _exec_create_humanoid_rigged(op)
            elif cap_id == "library.spawn_stylized_character":
                info = _exec_spawn_stylized_character(op)
            elif cap_id == "animation.keyframe_pose":
                info = _exec_keyframe_pose(op, sampled_frames_by_id)
            elif cap_id == "sculpt.create_dragon_head":
                script_dir = str(Path(__file__).resolve().parent)
                if script_dir not in sys.path:
                    sys.path.insert(0, script_dir)
                import dragon_sculpt
                info = dragon_sculpt.create_dragon_head_sculpt(op)
            elif cap_id == "production.build_records_short":
                script_dir = str(Path(__file__).resolve().parent)
                if script_dir not in sys.path:
                    sys.path.insert(0, script_dir)
                import records_short
                info = records_short.build_records_short(op)
            elif cap_id == "text.create":
                info = _exec_create_text(op)
            elif cap_id == "scene.create_camera":
                info = _exec_create_camera(op)
            elif cap_id == "scene.create_light":
                info = _exec_create_light(op)
            elif cap_id == "output.save_blend":
                info = _exec_save_blend(op, state)
            elif cap_id == "output.render_frame":
                info = _exec_render_frame(op, state)
            else:
                raise RuntimeError(f"Unsupported capability '{cap_id}' in Blender executor.")

            r = {
                "op_id": op_id,
                "capability_id": cap_id,
                "status": "succeeded",
                "affected_engine_ids": info.get("affected_engine_ids", []),
            }
            if target_id:
                r["target_id"] = target_id
            op_results.append(r)
        except Exception as exc:
            failed_ops.add(op_id)
            r = {
                "op_id": op_id,
                "capability_id": cap_id,
                "status": "failed",
                "error_message": str(exc),
                "diagnostics": traceback.format_exc(),
            }
            if target_id:
                r["target_id"] = target_id
            op_results.append(r)

    if not failed_ops:
        overall = "succeeded"
    elif len(failed_ops) == len(batch["operations"]):
        overall = "failed"
    else:
        overall = "partial"

    result = {
        "message_type": "execution_result",
        "schema_version": "1.1",
        "batch_id": batch["batch_id"],
        "environment": {
            "blender_version": _blender_version_str(),
            "environment_status": "ready",
        },
        "overall_status": overall,
        "output_artifacts": state["output_artifacts"],
        "operation_results": op_results,
        "scene_telemetry": _collect_telemetry(sampled_frames_by_id),
    }
    if state["blend_file_path"]:
        result["blend_file_path"] = state["blend_file_path"]
    return result


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["env", "execute"], required=True)
    parser.add_argument("--input", dest="input_path")
    parser.add_argument("--output", dest="output_path", required=True)
    args = parser.parse_args(argv)

    if args.mode == "env":
        payload = run_env()
    else:
        with open(args.input_path, encoding="utf-8") as f:
            batch = json.load(f)
        payload = run_execute(batch)

    out_path = Path(args.output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)


if __name__ == "__main__":
    main()
