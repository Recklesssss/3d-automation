"""Fit external MakeHuman clothing meshes to the project's reduced, rigged body.

This adapter deliberately does not import MPFB2 or depend on its runtime. It uses
Blender's BVH geometry queries to fit a source garment while preserving its
existing ease, then transfers body bone weights barycentrically.
"""
from __future__ import annotations

from pathlib import Path

import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def _barycentric(point: Vector, a: Vector, b: Vector, c: Vector):
    v0 = b - a
    v1 = c - a
    v2 = point - a
    d00 = v0.dot(v0)
    d01 = v0.dot(v1)
    d11 = v1.dot(v1)
    d20 = v2.dot(v0)
    d21 = v2.dot(v1)
    denom = d00 * d11 - d01 * d01
    if abs(denom) < 1e-12:
        return (1.0, 0.0, 0.0)
    v = (d11 * d20 - d01 * d21) / denom
    w = (d00 * d21 - d01 * d20) / denom
    u = 1.0 - v - w
    values = [max(0.0, u), max(0.0, v), max(0.0, w)]
    total = sum(values)
    return tuple(value / total for value in values) if total > 1e-12 else (1.0, 0.0, 0.0)


def _body_surface_index(body):
    """Build a triangulated BVH while retaining source body vertex indices."""
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    if bm.faces:
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bmesh.ops.triangulate(
            bm, faces=list(bm.faces),
            quad_method="BEAUTY", ngon_method="BEAUTY",
        )
    bm.faces.ensure_lookup_table()
    bm.faces.index_update()
    tree = BVHTree.FromBMesh(bm, epsilon=0.0)
    return bm, tree


def _transfer_weights(body, garment, face_vertices, bary_weights):
    source_group_names = {group.index: group.name for group in body.vertex_groups}
    target_groups = {
        name: garment.vertex_groups.new(name=name)
        for name in source_group_names.values()
    }
    assignments = {name: [] for name in source_group_names.values()}

    for garment_index, (indices, factors) in enumerate(zip(face_vertices, bary_weights)):
        combined = {}
        for body_index, factor in zip(indices, factors):
            if factor <= 0.0:
                continue
            for assignment in body.data.vertices[body_index].groups:
                group_name = source_group_names.get(assignment.group)
                if group_name:
                    combined[group_name] = (
                        combined.get(group_name, 0.0)
                        + float(assignment.weight) * factor
                    )
        total = sum(combined.values())
        if total <= 1e-10:
            continue
        for group_name, weight in combined.items():
            normalized = weight / total
            if normalized >= 0.001:
                assignments[group_name].append((garment_index, normalized))

    for group_name, entries in assignments.items():
        group = target_groups[group_name]
        for vertex_index, weight in entries:
            group.add([vertex_index], weight, "REPLACE")


def fit_wardrobe_mesh(
    garment,
    body,
    armature,
    *,
    min_offset=0.006,
    max_offset=0.12,
    preserve_source_ease=True,
    add_armature_modifier=True,
    provenance="MakeHuman Community asset",
):
    """Fit one imported garment mesh to the current body and bind it to its rig.

    The garment's original normal distance from the nearest body surface is
    retained (within min/max bounds), so a loose shirt is not flattened onto
    the skin. Bone weights are interpolated from the nearest body triangle.
    Garment and body must be in the same rest pose and physical scale.
    """
    if garment.type != "MESH" or body.type != "MESH":
        raise TypeError("Both garment and body must be mesh objects.")
    if not garment.data.vertices or not garment.data.polygons:
        raise ValueError(f"Garment '{garment.name}' has no usable mesh geometry.")
    if not body.data.vertices or not body.data.polygons:
        raise ValueError(f"Body '{body.name}' has no usable mesh geometry.")
    if armature is None or armature.type != "ARMATURE":
        raise TypeError("A valid character armature is required.")
    if min_offset < 0.0 or max_offset < min_offset:
        raise ValueError("Invalid garment offset bounds.")

    body_inverse = body.matrix_world.inverted_safe()
    source_to_body = body_inverse @ garment.matrix_world
    body_to_world = body.matrix_world.copy()

    bm, tree = _body_surface_index(body)
    if tree is None:
        bm.free()
        raise RuntimeError("Could not build a surface index for the character body.")

    fitted_coordinates = []
    mapped_faces = []
    mapped_factors = []
    distances = []
    try:
        for vertex in garment.data.vertices:
            source_point = source_to_body @ vertex.co
            nearest = tree.find_nearest(source_point)
            if nearest is None or nearest[2] is None:
                raise RuntimeError(
                    f"No body surface match for garment vertex {vertex.index}."
                )
            nearest_point, nearest_normal, face_index, distance = nearest
            face = bm.faces[face_index]
            if len(face.verts) != 3:
                raise RuntimeError("Internal surface index did not produce triangles.")
            body_indices = tuple(v.index for v in face.verts)
            a, b, c = (body.data.vertices[index].co for index in body_indices)
            factors = _barycentric(nearest_point, a, b, c)

            delta = source_point - nearest_point
            signed_offset = delta.dot(nearest_normal)
            if preserve_source_ease:
                offset = min(max_offset, max(min_offset, signed_offset))
            else:
                offset = min_offset
            fitted_point = nearest_point + nearest_normal.normalized() * offset

            fitted_coordinates.append(fitted_point)
            mapped_faces.append(body_indices)
            mapped_factors.append(factors)
            distances.append(float(distance))
    finally:
        bm.free()

    # Store fitted coordinates in the body's local rest space. This also
    # normalizes the imported object's transform to the character's transform.
    for vertex, coordinate in zip(garment.data.vertices, fitted_coordinates):
        vertex.co = coordinate
    garment.matrix_world = body_to_world
    garment.data.update()

    # Replace any source groups with weights derived from the target character.
    for group in list(garment.vertex_groups):
        garment.vertex_groups.remove(group)
    _transfer_weights(body, garment, mapped_faces, mapped_factors)

    garment.parent = armature
    if add_armature_modifier:
        modifier = next(
            (m for m in garment.modifiers if m.type == "ARMATURE" and m.object == armature),
            None,
        )
        if modifier is None:
            modifier = garment.modifiers.new("Character_Armature", "ARMATURE")
            modifier.object = armature

    garment["wardrobe_source"] = str(provenance)
    garment["wardrobe_fit_method"] = "BVH nearest-triangle fit with preserved normal ease"
    garment["wardrobe_weight_method"] = "barycentric body-weight interpolation"
    garment["wardrobe_body_object"] = body.name
    garment["wardrobe_armature_object"] = armature.name
    garment["wardrobe_vertex_count"] = len(garment.data.vertices)
    garment["wardrobe_min_source_distance_m"] = min(distances, default=0.0)
    garment["wardrobe_max_source_distance_m"] = max(distances, default=0.0)
    garment["wardrobe_mean_source_distance_m"] = (
        sum(distances) / len(distances) if distances else 0.0
    )
    garment["wardrobe_fit_validated"] = True
    return {
        "vertices": len(garment.data.vertices),
        "faces": len(garment.data.polygons),
        "mean_source_distance": garment["wardrobe_mean_source_distance_m"],
        "max_source_distance": garment["wardrobe_max_source_distance_m"],
        "fit_method": garment["wardrobe_fit_method"],
        "weight_method": garment["wardrobe_weight_method"],
    }


def import_and_fit_obj(
    filepath,
    body,
    armature,
    collection,
    *,
    object_name=None,
    source_axis="blender",
    min_offset=0.006,
    max_offset=0.12,
    provenance="MakeHuman Community asset",
):
    """Import a single OBJ garment, convert axes if requested, then fit and bind.

    source_axis='makehuman' converts MakeHuman coordinates (Y-up, +Z-forward)
    into this project's Blender convention (Z-up, -Y-forward).
    """
    path = Path(filepath).expanduser().resolve()
    if not path.is_file() or path.suffix.lower() != ".obj":
        raise FileNotFoundError(f"Expected an existing OBJ garment file: {path}")
    if source_axis not in {"blender", "makehuman"}:
        raise ValueError("source_axis must be 'blender' or 'makehuman'.")

    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=str(path))
    imported = [obj for obj in set(bpy.data.objects) - before if obj.type == "MESH"]
    if len(imported) != 1:
        raise RuntimeError(
            f"Expected one mesh in {path.name}, found {len(imported)}. "
            "Split multi-object assets before fitting."
        )

    garment = imported[0]
    garment.name = object_name or path.stem
    garment.data.name = garment.name + "_Mesh"
    for old_collection in list(garment.users_collection):
        old_collection.objects.unlink(garment)
    collection.objects.link(garment)

    if source_axis == "makehuman":
        for vertex in garment.data.vertices:
            x, y, z = vertex.co
            vertex.co = (x, -z, y)
        garment.data.update()

    # OBJ imports have no character rig transform. Put the source mesh into
    # the target body's local rest space before running the surface fit.
    garment.matrix_world = body.matrix_world.copy()
    report = fit_wardrobe_mesh(
        garment, body, armature,
        min_offset=min_offset,
        max_offset=max_offset,
        provenance=f"{provenance}: {path.name}",
    )
    garment["wardrobe_source_file"] = str(path)
    return garment, report
