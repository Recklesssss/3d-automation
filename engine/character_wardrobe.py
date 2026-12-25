"""Rig-bound modular clothing and headwear shells for the MakeHuman character base."""
from __future__ import annotations
import bpy
import bmesh

GROUPS = {
    "shirt": {"hips", "spine", "chest", "upper_arm_L", "upper_arm_R", "forearm_L", "forearm_R"},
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
                rgb, thickness, threshold=0.28, surface_offset_factor=0.008, radial_expansion=1.0, depth_expansion=1.0):
    height = max((v.co.z for v in body.data.vertices), default=0.0)
    if height <= 0:
        raise RuntimeError("Character base has invalid vertical bounds.")
    group_map = {g.index: g.name for g in body.vertex_groups}
    body.data.update()
    # The body is already reduced to the approved low-poly density. Do not
    # decimate garment shells a second time: that would collapse them into
    # sparse patches and expose the body through large holes.
    surface_offset = max(0.006, height * surface_offset_factor)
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
        [tuple(((body.data.vertices[i].co + body.data.vertices[i].normal.normalized() * surface_offset).x * radial_expansion, (body.data.vertices[i].co + body.data.vertices[i].normal.normalized() * surface_offset).y * depth_expansion, (body.data.vertices[i].co + body.data.vertices[i].normal.normalized() * surface_offset).z)) for i in used], [],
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


def _make_male_collar(name, body, armature, collection, rgb):
    """Low-poly raised collar ring at the shirt neckline."""
    import math
    zmin = min(v.co.z for v in body.data.vertices)
    height = max(v.co.z for v in body.data.vertices) - zmin
    z = zmin + height * 0.835
    center_y = sum(v.co.y for v in body.data.vertices) / len(body.data.vertices)
    bm = bmesh.new()
    rings = [(z, 0.067 * height / 1.75, 0.060 * height / 1.75),
             (z + 0.035 * height / 1.75, 0.072 * height / 1.75, 0.064 * height / 1.75)]
    ring_verts = []
    for rz, rx, ry in rings:
        ring = []
        for i in range(12):
            a = 2.0 * math.pi * i / 12
            ring.append(bm.verts.new((rx * math.cos(a), center_y + ry * math.sin(a), rz)))
        ring_verts.append(ring)
    for i in range(12):
        j = (i + 1) % 12
        bm.faces.new((ring_verts[0][i], ring_verts[0][j], ring_verts[1][j], ring_verts[1][i]))
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.parent = armature
    obj.matrix_world = body.matrix_world.copy()
    obj.data.materials.append(_material(name + "_Material", rgb))
    vg = obj.vertex_groups.new(name="chest")
    vg.add(list(range(len(mesh.vertices))), 1.0, "REPLACE")
    mod = obj.modifiers.new("Character_Armature", "ARMATURE")
    mod.object = armature
    obj["wardrobe_slot"] = "shirt"
    obj["character_garment_shell"] = "modeled_raised_collar"
    obj["character_surface_offset_m"] = 0.02
    return obj


def _make_male_sleeves(name, body, armature, collection, rgb):
    """Build separate, loose, wrist-length sleeves following the two arm bones."""
    from mathutils import Vector
    result = []
    height = max(v.co.z for v in body.data.vertices) - min(v.co.z for v in body.data.vertices)
    scale = height / 1.75
    mat = _material(f"{name}_Shirt_Material", rgb)

    def make_segment(label, bone_name, radius_a, radius_b, extend_a=0.0, extend_b=0.0):
        bone = armature.data.bones.get(bone_name)
        if bone is None:
            raise RuntimeError(f"Missing arm bone '{bone_name}' for sleeve.")
        axis = (bone.tail_local - bone.head_local).normalized()
        start = bone.head_local - axis * extend_a
        finish = bone.tail_local + axis * extend_b
        direction = (finish - start).normalized()
        reference = Vector((0.0, 0.0, 1.0))
        if abs(direction.dot(reference)) > 0.92:
            reference = Vector((0.0, 1.0, 0.0))
        u = direction.cross(reference).normalized()
        v = direction.cross(u).normalized()
        bm = bmesh.new()
        rings = []
        for center, radius in ((start, radius_a * scale), (finish, radius_b * scale)):
            ring = []
            for i in range(10):
                angle = 2.0 * math.pi * i / 10
                point = center + u * (math.cos(angle) * radius) + v * (math.sin(angle) * radius)
                ring.append(bm.verts.new(point))
            rings.append(ring)
        for i in range(10):
            j = (i + 1) % 10
            bm.faces.new((rings[0][i], rings[0][j], rings[1][j], rings[1][i]))
        bm.faces.new(tuple(reversed(rings[0])))
        bm.faces.new(tuple(rings[1]))
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        mesh = bpy.data.meshes.new(f"{name}_{label}_Mesh")
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        obj = bpy.data.objects.new(f"{name}_{label}", mesh)
        collection.objects.link(obj)
        obj.parent = armature
        obj.matrix_world = body.matrix_world.copy()
        obj.data.materials.append(mat)
        group = obj.vertex_groups.new(name=bone_name)
        group.add(list(range(len(mesh.vertices))), 1.0, "REPLACE")
        arm = obj.modifiers.new("Character_Armature", "ARMATURE")
        arm.object = armature
        solid = obj.modifiers.new("Sleeve_Fabric_Thickness", "SOLIDIFY")
        solid.thickness = 0.004 * scale
        solid.offset = 1.0
        obj["wardrobe_slot"] = "shirt"
        obj["character_garment_shell"] = "loose_wrist_length_bone_following_sleeve"
        obj["character_surface_offset_m"] = 0.012 * scale
        result.append(obj)

    for side in ("L", "R"):
        make_segment(f"Sleeve_Upper_{side}", f"upper_arm_{side}", 0.060, 0.054, 0.010, 0.012)
        make_segment(f"Sleeve_Forearm_{side}", f"forearm_{side}", 0.054, 0.043, 0.012, 0.018)
    return result


def _make_male_shoes(name, body, armature, collection, shoe_rgb, sole_rgb):
    """Create visibly volumetric low-poly shoes with a distinct raised sole."""
    from mathutils import Vector
    result = []
    for side in ("L", "R"):
        group = next((g.index for g in body.vertex_groups if g.name == f"foot_{side}"), None)
        points = [v.co.copy() for v in body.data.vertices
                  if group is not None and any(a.group == group and a.weight > 0.15 for a in v.groups)]
        if not points:
            raise RuntimeError(f"Cannot locate foot_{side} vertices for shoe construction.")
        center = sum(points, Vector()) / len(points)
        body_width = max(p.x for p in points) - min(p.x for p in points)
        body_length = max(p.y for p in points) - min(p.y for p in points)
        width = max(0.105, body_width * 1.35)
        length = max(0.245, body_length * 1.65)
        zmin = min(p.z for p in points)
        height = max(0.095, (max(p.z for p in points) - zmin) * 1.65)
        # Character faces -Y, so the toe is deliberately extended forward.
        shoe_center = Vector((center.x, center.y - length * 0.10, zmin + height * 0.56))

        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        upper = list(bm.verts)
        bmesh.ops.scale(bm, verts=upper, vec=Vector((width * 0.50, length * 0.50, height * 0.43)))
        bmesh.ops.translate(bm, verts=upper, vec=shoe_center)
        upper_edges = list(bm.edges)
        bmesh.ops.bevel(bm, geom=upper_edges, offset=min(width, height) * 0.16,
                        segments=1, profile=0.5, affect="EDGES")
        upper_vertex_count = len(bm.verts)
        for face in bm.faces:
            face.material_index = 0

        bmesh.ops.create_cube(bm, size=1.0)
        sole_verts = list(bm.verts)[upper_vertex_count:]
        bmesh.ops.scale(bm, verts=sole_verts,
                        vec=Vector((width * 0.55, length * 0.54, height * 0.12)))
        bmesh.ops.translate(bm, verts=sole_verts,
                            vec=Vector((center.x, center.y - length * 0.10, zmin + height * 0.12)))
        sole_edges = [edge for edge in bm.edges if all(v in sole_verts for v in edge.verts)]
        bmesh.ops.bevel(bm, geom=sole_edges, offset=min(width, height) * 0.08,
                        segments=1, profile=0.5, affect="EDGES")
        for face in bm.faces:
            if face.calc_center_median().z <= zmin + height * 0.24:
                face.material_index = 1
            face.smooth = False

        mesh = bpy.data.meshes.new(f"{name}_Shoe_{side}_Mesh")
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        obj = bpy.data.objects.new(f"{name}_Shoe_{side}", mesh)
        collection.objects.link(obj)
        obj.parent = armature
        obj.matrix_world = body.matrix_world.copy()
        obj.data.materials.append(_material(f"{name}_Shoe_{side}_Upper", shoe_rgb))
        obj.data.materials.append(_material(f"{name}_Shoe_{side}_Sole", sole_rgb))
        for poly in mesh.polygons:
            poly.use_smooth = False
        vg = obj.vertex_groups.new(name=f"foot_{side}")
        vg.add(list(range(len(mesh.vertices))), 1.0, "REPLACE")
        mod = obj.modifiers.new("Character_Armature", "ARMATURE")
        mod.object = armature
        obj["wardrobe_slot"] = "shoes"
        obj["character_garment_shell"] = "volumetric_beveled_upper_with_raised_separate_sole"
        obj["character_surface_offset_m"] = 0.025
        obj["character_shoe_dimensions"] = [float(width), float(length), float(height)]
        result.append(obj)
    return result

def build_character_wardrobe(*, name, body, armature, collection,
                             shirt_rgb, trousers_rgb, shoe_rgb, hat_rgb=None,
                             hat_style="none", archetype="adult_male",
                             sole_rgb=(0.94, 0.94, 0.92)):
    """Build archetype-specific garments. Women retain the fitted shell pattern;
    men receive a looser shirt, wrist-length sleeves, a raised collar and modeled shoes.
    """
    if hat_style not in {"none", "skull_cap"}:
        raise ValueError(f"Unsupported hat style: {hat_style!r}")
    hat_rgb = hat_rgb if hat_rgb is not None else (0.16, 0.16, 0.18)
    male = archetype == "adult_male"
    # Male torso fabric is independent of the arm tubes. Female keeps the original fitted pattern.
    shirt_groups = {"hips", "spine", "chest"} if male else GROUPS["shirt"] - {"forearm_L", "forearm_R"}
    patterns = [
        ("shirt", shirt_groups, (0.43, 0.86), shirt_rgb, 0.004,
         0.030 if male else 0.008, 1.28 if male else 1.0, 1.22 if male else 1.0),
        ("trousers", GROUPS["trousers"], (0.035, 0.60), trousers_rgb, 0.003,
         0.010 if male else 0.008, 1.06 if male else 1.0, 1.05 if male else 1.0),
    ]
    garments = [
        _make_shell(
            f"{name}_{slot.title()}", body, armature, collection,
            groups, z_range, color, thickness,
            surface_offset_factor=offset,
            radial_expansion=radial,
            depth_expansion=depth,
        )
        for slot, groups, z_range, color, thickness, offset, radial, depth in patterns
    ]
    if male:
        garments.extend(_make_male_sleeves(name, body, armature, collection, shirt_rgb))
        garments.append(_make_male_collar(
            f"{name}_ShirtCollar", body, armature, collection, shirt_rgb
        ))
        garments.extend(_make_male_shoes(
            name, body, armature, collection, shoe_rgb, sole_rgb
        ))
    else:
        garments.append(_make_shell(
            f"{name}_Shoes", body, armature, collection,
            GROUPS["shoes"], (0.0, 0.16), shoe_rgb, 0.0035,
        ))
    if hat_style == "skull_cap":
        garments.append(_make_shell(
            f"{name}_Hat", body, armature, collection,
            GROUPS["hat"], (0.86, 1.0), hat_rgb, 0.0030,
        ))
    return garments
