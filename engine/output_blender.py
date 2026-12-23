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
from mathutils.bvhtree import BVHTree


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


def _exec_spawn_stylized_character(op: dict, *, legacy: bool = False) -> dict:
    """Build a rigged character through the shared faceted character library.

    The legacy capability is retained as a parameter adapter so existing
    constructions stop producing the former box-based humanoid without
    changing their capability ID or input contract.
    """
    p = op["parameters"]
    target_id = op["target_id"]
    if _find_by_engine_id(target_id) is not None:
        raise RuntimeError(f"Character target ID '{target_id}' already exists.")

    name = p.get("name", target_id)
    collection_name = p.get("collection", name)

    if legacy:
        variant = p.get("variant", "male")
        if variant not in ("male", "female"):
            raise ValueError("Legacy humanoid variant must be 'male' or 'female'.")
        archetype = "adult_female" if variant == "female" else "adult_male"
        has_ponytail = bool(p.get("has_ponytail", variant == "female"))
        hair_style = "ponytail" if has_ponytail else ("quiff" if variant == "male" else "short_bangs")
        base_height = 1.66 if variant == "female" else 1.75
        height_scale = float(p.get("height", base_height)) / base_height
        supplied_scale = p.get("scale", [1.0, 1.0, 1.0])
        scale = [float(v) * height_scale for v in supplied_scale]
        colors = {
            "shirt_rgb": p.get("shirt_color", (0.18, 0.36, 0.65)),
            "shorts_rgb": p.get("trousers_color", (0.09, 0.09, 0.11)),
            "shoe_rgb": p.get("shoe_color", (0.92, 0.92, 0.94)),
            "skin_rgb": p.get("skin_color", (0.86, 0.66, 0.52)),
            "hair_rgb": p.get("hair_color", (0.12, 0.09, 0.07)),
        }
    else:
        archetype = p.get("archetype", "adult_male")
        hair_style = p.get("hair_style", "short_bangs")
        scale = p.get("scale", [1.0, 1.0, 1.0])
        colors = {
            "shirt_rgb": p.get("shirt_rgb", (0.10, 0.40, 0.88)),
            "trousers_rgb": p.get("trousers_rgb", p.get("shorts_rgb", (0.18, 0.28, 0.44))),
            "shoe_rgb": p.get("shoe_rgb", (0.86, 0.16, 0.18)),
            "skin_rgb": p.get("skin_rgb", (0.94, 0.76, 0.63)),
            "hair_rgb": p.get("hair_rgb", (0.30, 0.18, 0.11)),
        }

    if archetype not in ("child", "adult_male", "adult_female"):
        raise ValueError(f"Unsupported character archetype '{archetype}'.")
    if hair_style not in ("short_bangs", "quiff", "ponytail", "bun"):
        raise ValueError(f"Unsupported hair style '{hair_style}'.")
    if len(scale) != 3 or any(not math.isfinite(float(v)) or float(v) <= 0 for v in scale):
        raise ValueError("Character scale must contain three positive finite values.")

    script_dir = str(Path(__file__).resolve().parent)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    import stylized_library as character_library

    collection = _get_or_create_collection(collection_name)
    before_names = {obj.name for obj in bpy.data.objects}
    try:
        arm_obj = character_library.build_stylized_character(
            name,
            collection,
            archetype=archetype,
            hair_style=hair_style,
            shirt_rgb=tuple(float(v) for v in colors["shirt_rgb"][:3]),
            trousers_rgb=tuple(float(v) for v in colors.get("trousers_rgb", colors.get("shorts_rgb", (0.18, 0.28, 0.44)))[:3]),
            shoe_rgb=tuple(float(v) for v in colors["shoe_rgb"][:3]),
            skin_rgb=tuple(float(v) for v in colors["skin_rgb"][:3]),
            hair_rgb=tuple(float(v) for v in colors["hair_rgb"][:3]),
            engine_id=target_id,
            spec=p.get("character_spec") if not legacy else None,
        )
        _apply_transform(arm_obj, {
            **p,
            "scale": scale,
        })
        height_scale = float(arm_obj.get("character_requested_height_scale", 1.0))
        if height_scale != 1.0:
            arm_obj.scale = Vector(tuple(float(v) * height_scale for v in scale))
        bpy.context.view_layer.update()

        created = [obj for obj in bpy.data.objects if obj.name not in before_names]
        if arm_obj not in created:
            raise RuntimeError("Stylized character library did not return a newly created armature.")
        if arm_obj.type != "ARMATURE" or len(arm_obj.data.bones) != 19:
            raise RuntimeError("Stylized character must contain the shared 19-bone armature.")

        body_base = next(
            (
                obj for obj in created
                if obj.name == name + "_BodyBase"
                and obj.type == "MESH"
                and obj.get("character_geometry_source") == "MakeHuman HM08 base.obj"
            ),
            None,
        )
        if body_base is None:
            raise RuntimeError(
                "Stylized character is missing its complete MakeHuman body foundation."
            )
        # The armature object's Blender object name is CharacterA_Male;
        # CharacterA_Male_Rig is its Armature datablock name. Validate the
        # actual object references instead of comparing display labels.
        body_base["engine_id"] = f"{target_id}_body"
        if body_base.parent is not arm_obj:
            raise RuntimeError(
                "Character body mesh is not parented to the generated armature object."
            )
        armature_modifiers = [
            modifier for modifier in body_base.modifiers
            if modifier.type == "ARMATURE"
        ]
        if len(armature_modifiers) != 1 or armature_modifiers[0].object is not arm_obj:
            actual_target = (
                armature_modifiers[0].object.name
                if armature_modifiers and armature_modifiers[0].object
                else None
            )
            raise RuntimeError(
                "Character body must have exactly one Armature modifier targeting "
                f"the generated rig object '{arm_obj.name}', got '{actual_target}'."
            )
        expected_groups = {bone.name for bone in arm_obj.data.bones}
        actual_groups = {group.name for group in body_base.vertex_groups}
        if actual_groups != expected_groups:
            raise RuntimeError(
                "Character body vertex groups do not match the 19-bone interface: "
                f"missing={sorted(expected_groups - actual_groups)}, "
                f"unexpected={sorted(actual_groups - expected_groups)}."
            )
        if int(body_base.get("character_source_face_count", 0)) < 1000:
            raise RuntimeError(
                "Stylized character body foundation is incomplete or unexpectedly sparse."
            )
        if (
            int(body_base.get("character_source_boundary_edges", -1)) != 0
            or int(body_base.get("character_source_nonmanifold_edges", -1)) != 0
            or int(body_base.get("character_source_connected_components", -1)) != 1
        ):
            raise RuntimeError(
                "Stylized character body foundation failed closed-manifold connectivity checks."
            )
        if abs(
            float(body_base.get("character_target_height", 0.0))
            - float(body_base.get("character_source_height", 0.0))
              * float(body_base.get("character_uniform_source_scale", 0.0))
        ) > 1e-4:
            raise RuntimeError(
                "Stylized character body scale metadata is internally inconsistent."
            )

        # Verify every rest-bone endpoint stays inside the measured body
        # envelope. This catches the previous failure mode where the old
        # profile-space skeleton was offset from the converted source mesh.
        body_vertices = list(body_base.data.vertices)
        body_min = [
            min(vertex.co[axis] for vertex in body_vertices)
            for axis in range(3)
        ]
        body_max = [
            max(vertex.co[axis] for vertex in body_vertices)
            for axis in range(3)
        ]
        tolerance = max(0.002, float(body_base.get("character_target_height", 1.0)) * 0.01)
        outside_bones = []
        for bone in arm_obj.data.bones:
            for label, endpoint in (("head", bone.head_local), ("tail", bone.tail_local)):
                if any(
                    endpoint[axis] < body_min[axis] - tolerance
                    or endpoint[axis] > body_max[axis] + tolerance
                    for axis in range(3)
                ):
                    outside_bones.append(f"{bone.name}.{label}")
        if outside_bones:
            raise RuntimeError(
                "Character rest rig extends outside the complete-body bounds: "
                + ", ".join(outside_bones)
            )

        # Evaluate the active Decimate modifier rather than trusting its ratio
        # or the source polygon count. This makes the reduced-density target a
        # real build-time acceptance check.
        depsgraph = bpy.context.evaluated_depsgraph_get()
        evaluated_body = body_base.evaluated_get(depsgraph)
        evaluated_mesh = evaluated_body.to_mesh()
        try:
            evaluated_face_count = len(evaluated_mesh.polygons)
        finally:
            evaluated_body.to_mesh_clear()
        if not 500 <= evaluated_face_count <= 3500:
            raise RuntimeError(
                "Character evaluated polygon density is outside the accepted "
                f"foundation range: {evaluated_face_count} faces (expected 500-3500)."
            )
        arm_obj["character_evaluated_body_face_count"] = evaluated_face_count
        # Use several oblique parity rays. Axis-aligned rays can run along
        # triangulation edges or graze thin extremity surfaces, producing
        # unstable odd/even counts even when a sample is inside the mesh.
        # Every ray starts beyond the body's bounding-box diagonal and ends
        # exactly at the tested sample, so an interior point must have odd
        # crossing parity while an exterior point has even parity.
        body_bvh = BVHTree.FromObject(body_base, depsgraph)
        ray_directions = tuple(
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
        body_diagonal = Vector((
            body_max[0] - body_min[0],
            body_max[1] - body_min[1],
            body_max[2] - body_min[2],
        )).length
        ray_length = max(body_diagonal * 2.0, tolerance * 10.0)
        ray_epsilon = max(tolerance * 0.01, 1e-6)

        def ray_parity(point, direction):
            origin = point - direction * ray_length
            intersections = 0
            travelled = 0.0
            while travelled < ray_length:
                hit, _normal, _face_index, hit_distance = body_bvh.ray_cast(
                    origin, direction, ray_length - travelled
                )
                if hit is None:
                    break
                intersections += 1
                step = max(float(hit_distance), 0.0) + ray_epsilon
                origin += direction * step
                travelled += step
            return intersections % 2 == 1

        def point_inside_diagnostics(point):
            inside_flags = tuple(
                ray_parity(point, direction) for direction in ray_directions
            )
            return sum(inside_flags), "".join(
                "1" if inside else "0" for inside in inside_flags
            )

        outside_samples = []
        for bone in arm_obj.data.bones:
            head = bone.head_local
            tail = bone.tail_local
            for fraction in (0.25, 0.50, 0.75):
                sample = head.lerp(tail, fraction)
                inside_votes, ray_pattern = point_inside_diagnostics(sample)
                if inside_votes < 4:
                    # Nearest-face signed distance is diagnostic only. It
                    # helps distinguish genuinely exterior samples from
                    # parity-ray degeneracies; it never changes acceptance.
                    nearest = body_bvh.find_nearest(sample)
                    if nearest[0] is not None:
                        nearest_location, nearest_normal, _face_index, nearest_distance = nearest
                        signed_distance = (sample - nearest_location).dot(nearest_normal)
                        nearest_text = (
                            f"nearest_signed={signed_distance:+.5f}m,"
                            f"nearest_distance={float(nearest_distance):.5f}m"
                        )
                    else:
                        nearest_text = "nearest_face=unavailable"
                    outside_samples.append(
                        f"{bone.name}@{fraction:.2f}"
                        f"(inside_rays={ray_pattern}/7,{nearest_text})"
                    )
        if outside_samples:
            raise RuntimeError(
                "Character guide armature has rest-bone segments outside the "
                "evaluated body surface: " + ", ".join(outside_samples)
            )
        arm_obj["character_rig_bounds_check"] = "sampled_rest_bone_segments_inside_evaluated_body"

        affected = [target_id]
        arm_obj["character_generator"] = "engine.stylized_library.build_stylized_character"
        arm_obj["character_style"] = "faceted_storybook_reference_base"
        arm_obj["character_archetype"] = archetype
        arm_obj["character_hair_style"] = hair_style
        arm_obj["character_review_stage"] = "complete_body_silhouette_and_polygon_density"

        used_ids = {target_id}
        for obj in sorted(created, key=lambda item: item.name):
            if obj is arm_obj:
                continue
            suffix = obj.name[len(name) + 1:] if obj.name.startswith(name + "_") else obj.name
            safe_suffix = "".join(
                ch if ch.isascii() and (ch.isalnum() or ch in "._-") else "_"
                for ch in suffix
            ).strip("._-") or "part"
            child_id = f"{target_id}_{safe_suffix}"
            if child_id in used_ids or _find_by_engine_id(child_id) is not None:
                raise RuntimeError(f"Generated character part ID collision: '{child_id}'.")
            obj["engine_id"] = child_id
            used_ids.add(child_id)
            affected.append(child_id)

        return {"affected_engine_ids": affected}
    except Exception:
        for obj in list(bpy.data.objects):
            if obj.name not in before_names:
                bpy.data.objects.remove(obj, do_unlink=True)
        raise


def _exec_create_humanoid_rigged(op: dict) -> dict:
    """Backward-compatible adapter to the shared faceted character builder."""
    return _exec_spawn_stylized_character(op, legacy=True)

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
                available = ", ".join(b.name for b in arm_obj.pose.bones)
                raise RuntimeError(
                    f"Pose animation references unknown bone '{bone_name}' "
                    f"on armature '{target_id}'. Available bones: {available}"
                )
            if not isinstance(bvals, dict):
                raise RuntimeError(
                    f"Pose animation values for bone '{bone_name}' must be an object."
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


def _exec_create_camera(op: dict) -> dict:
    p = op["parameters"]
    target_id = op["target_id"]
    cam_data = bpy.data.cameras.new(p.get("name", target_id))
    cam_data.lens = float(p.get("lens_mm", 35.0))
    cam_obj = bpy.data.objects.new(p.get("name", target_id), cam_data)
    cam_obj["engine_id"] = target_id
    _link_object(cam_obj, p.get("collection"))
    _apply_transform(cam_obj, p)
    if p.get("set_active", True):
        bpy.context.scene.camera = cam_obj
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


def _evaluated_world_vertex_positions(obj) -> list[Vector]:
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        world_matrix = evaluated.matrix_world.copy()
        return [world_matrix @ vertex.co for vertex in mesh.vertices]
    finally:
        evaluated.to_mesh_clear()


def _probe_armature_deformation(mesh_obj, armature_obj) -> list[dict]:
    """Temporarily rotate each deform bone and measure its own weighted vertices."""
    deform_names = sorted(
        bone.name for bone in armature_obj.data.bones if bone.name != "root"
    )
    group_indices = {group.index: group.name for group in mesh_obj.vertex_groups}
    vertices_by_group = {name: [] for name in deform_names}
    for vertex in mesh_obj.data.vertices:
        for assignment in vertex.groups:
            name = group_indices.get(assignment.group)
            if name in vertices_by_group and assignment.weight > 1e-6:
                vertices_by_group[name].append(vertex.index)

    scene = bpy.context.scene
    saved_frame = scene.frame_current
    saved_subframe = scene.frame_subframe
    animation_data = armature_obj.animation_data
    saved_action = animation_data.action if animation_data else None
    saved_track_mutes = (
        [(track, track.mute) for track in animation_data.nla_tracks]
        if animation_data else []
    )
    saved_pose = {
        pose_bone.name: (
            pose_bone.rotation_mode,
            pose_bone.matrix_basis.copy(),
        )
        for pose_bone in armature_obj.pose.bones
    }
    decimate_states = [
        (modifier, modifier.show_viewport)
        for modifier in mesh_obj.modifiers
        if modifier.type == "DECIMATE"
    ]
    tests = []
    try:
        if animation_data:
            animation_data.action = None
            for track, _mute in saved_track_mutes:
                track.mute = True
        for modifier, _state in decimate_states:
            modifier.show_viewport = False

        def reset_pose():
            for pose_bone in armature_obj.pose.bones:
                pose_bone.rotation_mode = "XYZ"
                pose_bone.location = (0.0, 0.0, 0.0)
                pose_bone.rotation_euler = (0.0, 0.0, 0.0)
                pose_bone.scale = (1.0, 1.0, 1.0)

        scene.frame_set(scene.frame_start)
        reset_pose()
        bpy.context.view_layer.update()
        baseline = _evaluated_world_vertex_positions(mesh_obj)

        for bone_name in deform_names:
            indices = vertices_by_group.get(bone_name, [])
            max_displacement = 0.0
            if indices and len(baseline) == len(mesh_obj.data.vertices):
                pose_bone = armature_obj.pose.bones[bone_name]
                for axis in range(3):
                    reset_pose()
                    rotation = [0.0, 0.0, 0.0]
                    rotation[axis] = math.radians(8.0)
                    pose_bone.rotation_euler = rotation
                    bpy.context.view_layer.update()
                    deformed = _evaluated_world_vertex_positions(mesh_obj)
                    if len(deformed) != len(baseline):
                        raise RuntimeError(
                            "Evaluated mesh vertex count changed during skinning probe."
                        )
                    displacement = max(
                        (deformed[index] - baseline[index]).length
                        for index in indices
                    )
                    max_displacement = max(max_displacement, displacement)
                    if max_displacement > 1e-5:
                        break
            tests.append({
                "bone": bone_name,
                "weighted_vertex_count": len(indices),
                "max_displacement_m": round(max_displacement, 8),
                "passed": bool(indices) and max_displacement > 1e-5,
            })
    except Exception as exc:
        tests.append({
            "bone": "__probe_error__",
            "weighted_vertex_count": 0,
            "max_displacement_m": 0.0,
            "passed": False,
            "error": str(exc),
        })
    finally:
        for pose_bone in armature_obj.pose.bones:
            saved = saved_pose.get(pose_bone.name)
            if saved:
                pose_bone.rotation_mode = saved[0]
                pose_bone.matrix_basis = saved[1]
        if animation_data:
            animation_data.action = saved_action
            for track, mute in saved_track_mutes:
                track.mute = mute
        for modifier, state in decimate_states:
            modifier.show_viewport = state
        scene.frame_set(saved_frame, subframe=saved_subframe)
        bpy.context.view_layer.update()
    return tests


def _sample_animation_mesh_deformation(mesh_obj, armature_obj, frames) -> list[dict]:
    """Measure the evaluated body mesh across the sampled walk-cycle frames."""
    frame_list = sorted({int(frame) for frame in frames})
    if len(frame_list) < 2:
        return []
    scene = bpy.context.scene
    saved_frame = scene.frame_current
    saved_subframe = scene.frame_subframe
    tests = []
    baseline = None
    try:
        for index, frame in enumerate(frame_list):
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            positions = _evaluated_world_vertex_positions(mesh_obj)
            if baseline is None:
                baseline = positions
                tests.append({
                    "frame": frame,
                    "mode": "baseline",
                    "max_displacement_m": 0.0,
                    "passed": True,
                })
                continue
            if len(positions) != len(baseline):
                tests.append({
                    "frame": frame,
                    "mode": "topology_changed",
                    "max_displacement_m": 0.0,
                    "passed": False,
                })
                continue
            displacement = max(
                (positions[i] - baseline[i]).length
                for i in range(len(baseline))
            )
            is_last = index == len(frame_list) - 1
            if is_last:
                passed = displacement <= 1e-4
                mode = "loop_closure"
            else:
                passed = displacement > 1e-5
                mode = "movement"
            tests.append({
                "frame": frame,
                "mode": mode,
                "max_displacement_m": round(displacement, 8),
                "passed": passed,
            })
    except Exception as exc:
        tests.append({
            "frame": frame_list[-1],
            "mode": "probe_error",
            "max_displacement_m": 0.0,
            "passed": False,
            "error": str(exc),
        })
    finally:
        scene.frame_set(saved_frame, subframe=saved_subframe)
        bpy.context.view_layer.update()
    return tests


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
            if obj.get("character_skinning_method"):
                arm_modifiers = [
                    modifier for modifier in obj.modifiers
                    if modifier.type == "ARMATURE"
                ]
                arm_modifier = arm_modifiers[0] if len(arm_modifiers) == 1 else None
                group_names = {group.name for group in obj.vertex_groups}
                group_index_names = {
                    group.index: group.name for group in obj.vertex_groups
                }
                group_counts = {name: 0 for name in group_names}
                weight_sums = []
                weighted_vertices = 0
                for vertex in obj.data.vertices:
                    total_weight = 0.0
                    for assignment in vertex.groups:
                        if assignment.weight > 1e-6:
                            total_weight += assignment.weight
                            name = group_index_names.get(assignment.group)
                            if name:
                                group_counts[name] = group_counts.get(name, 0) + 1
                    weight_sums.append(total_weight)
                    if total_weight > 1e-6:
                        weighted_vertices += 1
                props.update({
                    "character_skinning_method": obj.get("character_skinning_method"),
                    "vertex_group_names": sorted(group_names),
                    "vertex_group_weighted_vertex_counts": group_counts,
                    "weighted_vertex_count": weighted_vertices,
                    "unweighted_vertex_count": len(obj.data.vertices) - weighted_vertices,
                    "weight_sum_min": round(min(weight_sums), 8) if weight_sums else 0.0,
                    "weight_sum_max": round(max(weight_sums), 8) if weight_sums else 0.0,
                    "root_group_role": obj.get("character_skinning_root_role"),
                    "armature_modifier_count": len(arm_modifiers),
                    "armature_modifier_target_engine_id": (
                        str(arm_modifier.object.get("engine_id"))
                        if arm_modifier and arm_modifier.object
                        and arm_modifier.object.get("engine_id") else None
                    ),
                    "armature_modifier_target_object_name": (
                        arm_modifier.object.name
                        if arm_modifier and arm_modifier.object else None
                    ),
                    "armature_modifier_target_data_name": (
                        arm_modifier.object.data.name
                        if arm_modifier and arm_modifier.object
                        and arm_modifier.object.type == "ARMATURE" else None
                    ),
                    "skinning_deformation_tests": (
                        _probe_armature_deformation(obj, arm_modifier.object)
                        if arm_modifier and arm_modifier.object
                        and arm_modifier.object.type == "ARMATURE" else []
                    ),
                    "animation_mesh_deformation_tests": (
                        _sample_animation_mesh_deformation(
                            obj,
                            arm_modifier.object,
                            sampled_frames_by_id.get(
                                str(arm_modifier.object.get("engine_id")), set()
                            ),
                        )
                        if arm_modifier and arm_modifier.object
                        and arm_modifier.object.type == "ARMATURE" else []
                    ),
                })
        elif obj.type == "ARMATURE":
            props = {
                "object_type": obj.type,
                "bone_count": len(obj.data.bones),
                "bones": [b.name for b in obj.data.bones],
                "bone_rest_positions": {
                    bone.name: {
                        "head": [round(float(v), 6) for v in bone.head_local],
                        "tail": [round(float(v), 6) for v in bone.tail_local],
                    }
                    for bone in obj.data.bones
                },
                "guide_rig_stage": obj.get("character_rig_stage"),
                "evaluated_body_face_count": obj.get("character_evaluated_body_face_count"),
            }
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
                    pb_locations = {}
                    for pb in obj.pose.bones:
                        r = pb.rotation_euler
                        if abs(r.x) > 1e-4 or abs(r.y) > 1e-4 or abs(r.z) > 1e-4:
                            pb_info[pb.name] = [
                                round(math.degrees(r.x), 3),
                                round(math.degrees(r.y), 3),
                                round(math.degrees(r.z), 3),
                            ]
                        loc = pb.location
                        if abs(loc.x) > 1e-5 or abs(loc.y) > 1e-5 or abs(loc.z) > 1e-5:
                            pb_locations[pb.name] = [
                                round(loc.x, 6), round(loc.y, 6), round(loc.z, 6)
                            ]
                    entry["pose_bones_deg"] = pb_info
                    entry["pose_bones_location"] = pb_locations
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
