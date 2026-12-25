"""Rig-bound modular clothing and headwear shells for the MakeHuman character base."""
from __future__ import annotations
import bpy
import bmesh

GROUPS = {
    "shirt": {"hips", "spine", "chest", "upper_arm_L", "upper_arm_R"},
    "trousers": {"hips", "thigh_L", "thigh_R", "shin_L", "shin_R"},
    "shoes": {"foot_L", "foot_R"},
    "hat": {"head"},
}

def _material(name, rgb):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    rgba = (*map(float, rgb), 1.0)
    mat.diffuse_color = rgba
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = 0.82
    return mat

def _face_score(poly, body, groups_by_index, wanted):
    scores = {name: 0.0 for name in wanted}
    for vertex_index in poly.vertices:
        for assignment in body.data.vertices[vertex_index].groups:
            name = groups_by_index.get(assignment.group)
            if name in scores:
                scores[name] += float(assignment.weight)
    return max(scores.values(), default=0.0) / max(1, len(poly.vertices))

def _make_shell(name, body, armature, collection, wanted_groups, height_range,
                rgb, thickness, threshold=0.28):
    height = max((v.co.z for v in body.data.vertices), default=0.0)
    if height <= 0:
        raise RuntimeError("Character base has invalid vertical bounds.")
    group_map = {g.index: g.name for g in body.vertex_groups}
    body.data.update()
    # The body is already reduced to the approved low-poly density. Do not
    # decimate garment shells a second time: that would collapse them into
    # sparse patches and expose the body through large holes.
    surface_offset = max(0.006, height * 0.008)
    selected = []
    for poly in body.data.polygons:
        z = sum(body.data.vertices[i].co.z for i in poly.vertices) / len(poly.vertices) / height
        if height_range[0] <= z <= height_range[1] and _face_score(poly, body, group_map, wanted_groups) >= threshold:
            selected.append(poly)
    if not selected:
        raise RuntimeError(f"{name}: no base faces matched {sorted(wanted_groups)} in {height_range}.")
    used = sorted({i for poly in selected for i in poly.vertices})
    remap = {old: new for new, old in enumerate(used)}
    mesh = bpy.data.meshes.new(name + "_Mesh")
    mesh.from_pydata(
        [tuple(body.data.vertices[i].co + body.data.vertices[i].normal.normalized() * surface_offset) for i in used], [],
        [tuple(remap[i] for i in poly.vertices) for poly in selected],
    )
    mesh.validate(clean_customdata=False)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    if bm.faces:
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.parent = armature
    obj.matrix_world = body.matrix_world.copy()
    source_groups = {g.index: g.name for g in body.vertex_groups}
    target_groups = {g.name: obj.vertex_groups.new(name=g.name) for g in body.vertex_groups}
    for old_index in used:
        for assignment in body.data.vertices[old_index].groups:
            group_name = source_groups.get(assignment.group)
            if group_name:
                target_groups[group_name].add([remap[old_index]], float(assignment.weight), "REPLACE")
    obj.data.materials.append(_material(name + "_Material", rgb))
    arm = obj.modifiers.new("Character_Armature", "ARMATURE")
    arm.object = armature
    solidify = obj.modifiers.new("Garment_Thickness", "SOLIDIFY")
    solidify.thickness = float(thickness)
    solidify.offset = 1.0
    for face in obj.data.polygons:
        face.use_smooth = False
    obj["character_component"] = name
    obj["character_source_mesh"] = body.name
    obj["character_geometry_style"] = "makehuman_surface_shell_facets"
    obj["character_surface_offset_m"] = float(surface_offset)
    obj["character_garment_shell"] = "outward_offset_from_body_surface"
    obj["character_source_face_count"] = len(selected)
    obj["wardrobe_slot"] = name.rsplit("_", 1)[-1].lower()
    return obj

def build_character_wardrobe(*, name, body, armature, collection,
                             shirt_rgb, trousers_rgb, shoe_rgb, hat_rgb=None,
                             hat_style="none"):
    """Build editable, independently rigged surface-shell wardrobe components.

    The first hat pattern is a fitted skull cap. Brims, collars, garment cuts,
    and decorative details are intentionally separate pattern additions.
    """
    if hat_style not in {"none", "skull_cap"}:
        raise ValueError(f"Unsupported hat style: {hat_style!r}")
    hat_rgb = hat_rgb if hat_rgb is not None else (0.16, 0.16, 0.18)
    patterns = [
        ("shirt", GROUPS["shirt"], (0.43, 0.86), shirt_rgb, 0.0025),
        ("trousers", GROUPS["trousers"], (0.035, 0.60), trousers_rgb, 0.0025),
        ("shoes", GROUPS["shoes"], (0.0, 0.16), shoe_rgb, 0.0035),
    ]
    if hat_style == "skull_cap":
        patterns.append(("hat", GROUPS["hat"], (0.86, 1.0), hat_rgb, 0.0030))
    return [
        _make_shell(
            f"{name}_{slot.title()}", body, armature, collection,
            groups, z_range, color, thickness,
        )
        for slot, groups, z_range, color, thickness in patterns
    ]
