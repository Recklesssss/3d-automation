"""Complete MakeHuman CC0 human base mesh conversion for Blender.

The vendored HM08 OBJ primary body group supplies the entire human surface.
All source dimensions are measured from vertices referenced by that group.
A single uniform scale preserves the source proportions while converting
MakeHuman Y-up / +Z-forward coordinates into Blender -Y-forward / Z-up.
No MPFB add-on or runtime dependency is required.
"""
from __future__ import annotations

from pathlib import Path

import bpy
import bmesh
from mathutils import Vector

from human_basemesh_math import (\n    make_body_transform, map_makehuman_vertex, mapped_body_dimensions,\n)

_ASSET_PATH = (
    Path(__file__).resolve().parents[1]
    / "assets"
    / "reference"
    / "makehuman_base.obj"
)
_HEAD_CUT_Y = 6.40
_HEAD_CAP_FRACTION = 0.66
_BODY_CACHE = None


def _read_body_group():
    global _BODY_CACHE
    if _BODY_CACHE is not None:
        return _BODY_CACHE
    if not _ASSET_PATH.is_file():
        raise FileNotFoundError(
            f"MakeHuman CC0 base mesh is missing: {_ASSET_PATH}"
        )

    vertices = []
    faces = []
    group = ""
    with _ASSET_PATH.open("r", encoding="ascii", errors="strict") as source:
        for line in source:
            fields = line.strip().split()
            if not fields:
                continue
            kind = fields[0]
            if kind == "v" and len(fields) >= 4:
                vertices.append((float(fields[1]), float(fields[2]), float(fields[3])))
            elif kind == "g":
                group = fields[1] if len(fields) > 1 else ""
            elif kind == "f" and group == "body":
                face = []
                for item in fields[1:]:
                    raw_index = int(item.split("/", 1)[0])
                    face.append(raw_index - 1 if raw_index > 0 else len(vertices) + raw_index)
                if len(face) >= 3:
                    faces.append(tuple(face))

    if not vertices or not faces:
        raise RuntimeError("MakeHuman base mesh contains no readable body geometry.")
    _BODY_CACHE = (vertices, faces)
    return _BODY_CACHE


def _head_transform(vertices, faces, head_b, head_t, head_rx, head_ry):
    used = {
        index
        for face in faces
        if all(vertices[index][1] >= _HEAD_CUT_Y for index in face)
        for index in face
    }
    if not used:
        raise RuntimeError("Could not isolate the head from the MakeHuman base mesh.")

    mins = [min(vertices[index][axis] for index in used) for axis in range(3)]
    maxs = [max(vertices[index][axis] for index in used) for axis in range(3)]
    spans = [maxs[axis] - mins[axis] for axis in range(3)]
    if any(span <= 1e-6 for span in spans):
        raise RuntimeError("MakeHuman head bounds are degenerate.")

    return {
        "mins": mins,
        "spans": spans,
        "head_b": float(head_b),
        "head_t": float(head_t),
        "head_rx": float(head_rx),
        "head_ry": float(head_ry),
    }


def _map_vertex(vertex, transform):
    mins, spans = transform["mins"], transform["spans"]
    # MakeHuman: X right, Y up, +Z forward.
    # Blender character convention: X right, Z up, -Y forward.
    x = (vertex[0] - mins[0]) / spans[0] * (2.0 * transform["head_rx"]) - transform["head_rx"]
    y = -(
        (vertex[2] - mins[2]) / spans[2] * (2.0 * transform["head_ry"])
        - transform["head_ry"]
    )
    z = (
        transform["head_b"]
        + (vertex[1] - mins[1]) / spans[1]
        * (transform["head_t"] - transform["head_b"])
    )
    return Vector((x, y, z))


def _create_region(
    name,
    collection,
    material,
    transform,
    *,
    min_source_y,
    radial_offset=0.0,
    decimate_ratio=None,
):
    vertices, faces = _read_body_group()
    selected_faces = [
        face for face in faces
        if all(vertices[index][1] >= min_source_y for index in face)
    ]
    if not selected_faces:
        raise RuntimeError(f"{name}: no MakeHuman faces matched the requested region.")

    used = sorted({index for face in selected_faces for index in face})
    remap = {old: new for new, old in enumerate(used)}
    mapped = []
    center_z = (transform["head_b"] + transform["head_t"]) * 0.5
    for index in used:
        point = _map_vertex(vertices[index], transform)
        if radial_offset:
            radial = Vector((
                point.x / max(transform["head_rx"] ** 2, 1e-8),
                point.y / max(transform["head_ry"] ** 2, 1e-8),
                (point.z - center_z) / max(
                    ((transform["head_t"] - transform["head_b"]) * 0.5) ** 2,
                    1e-8,
                ),
            ))
            if radial.length > 1e-8:
                point += radial.normalized() * radial_offset
        mapped.append(tuple(point))

    polygons = [tuple(remap[index] for index in face) for face in selected_faces]
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    mesh.from_pydata(mapped, [], polygons)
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
    if material:
        obj.data.materials.append(material)
    for polygon in obj.data.polygons:
        polygon.use_smooth = False

    if decimate_ratio is not None and 0.0 < decimate_ratio < 1.0:
        decimate = obj.modifiers.new("Reference_Broad_Facets", "DECIMATE")
        decimate.ratio = float(decimate_ratio)
        if hasattr(decimate, "use_collapse_triangulate"):
            decimate.use_collapse_triangulate = True

    obj["character_component"] = name
    obj["character_geometry_source"] = "MakeHuman HM08 base.obj"
    obj["character_geometry_license"] = "CC0"
    obj["character_geometry_style"] = "reference_base_mesh_facets"
    return obj


def create_reference_head(
    name,
    collection,
    material,
    *,
    head_b,
    head_t,
    head_rx,
    head_ry,
):
    """Create a proportion-fitted head from the original MakeHuman topology."""
    vertices, faces = _read_body_group()
    transform = _head_transform(
        vertices, faces, head_b, head_t, head_rx, head_ry
    )
    obj = _create_region(
        name,
        collection,
        material,
        transform,
        min_source_y=_HEAD_CUT_Y,
        decimate_ratio=0.42,
    )
    obj["character_head_source_cut_y"] = _HEAD_CUT_Y
    return obj, transform


def create_reference_hair_cap(
    name,
    collection,
    material,
    transform,
    *,
    scale=1.0,
):
    """Extract a tight crown cap from the same source head surface."""
    source_min_y = (
        transform["mins"][1]
        + transform["spans"][1] * _HEAD_CAP_FRACTION
    )
    return _create_region(
        name,
        collection,
        material,
        transform,
        min_source_y=source_min_y,
        radial_offset=0.0018 * float(scale),
        decimate_ratio=0.62,
    )

def create_reference_body(
    name,
    collection,
    material,
    *,
    target_height,
    decimate_ratio=0.40,
):
    """Create the complete human body from the vendored MakeHuman body group.

    A single uniform scale maps the source body's measured vertical extent to
    target_height. The same scale is used on X, depth, and height so anatomical
    proportions are not independently stretched. The converted mesh is
    centered horizontally/depth-wise and grounded at Blender Z=0.
    """
    target_height = float(target_height)
    decimate_ratio = float(decimate_ratio)
    if not target_height > 0.0:
        raise ValueError("Reference body target_height must be positive.")
    if not 0.05 <= decimate_ratio <= 1.0:
        raise ValueError("Reference body decimate_ratio must be in [0.05, 1.0].")

    vertices, faces = _read_body_group()
    used = sorted({index for face in faces for index in face})
    if not used:
        raise RuntimeError("MakeHuman body group has no referenced vertices.")

    source_mins = [
        min(vertices[index][axis] for index in used)
        for axis in range(3)
    ]
    source_maxs = [
        max(vertices[index][axis] for index in used)
        for axis in range(3)
    ]
    transform = make_body_transform(source_mins, source_maxs, target_height)
    source_spans = transform["source_spans"]
    source_height = transform["source_height"]
    uniform_scale = transform["uniform_scale"]

    # Every vertex uses the same measured scale and the same axis conversion.
    mapped_vertices = [
        map_makehuman_vertex(vertices[index], transform)
        for index in used
    ]

    remap = {old: new for new, old in enumerate(used)}
    mapped_faces = [
        tuple(remap[index] for index in face)
        for face in faces
    ]

    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    mesh.from_pydata(mapped_vertices, [], mapped_faces)
    mesh.validate(clean_customdata=False)
    mesh.update()

    bm = bmesh.new()
    bm.from_mesh(mesh)
    if not bm.verts or not bm.faces:
        bm.free()
        bpy.data.meshes.remove(mesh)
        raise RuntimeError("Complete MakeHuman body conversion produced an empty mesh.")

    boundary_edges = sum(1 for edge in bm.edges if len(edge.link_faces) == 1)
    non_manifold_edges = sum(1 for edge in bm.edges if len(edge.link_faces) != 2)
    unseen_vertices = set(bm.verts)
    connected_components = 0
    while unseen_vertices:
        connected_components += 1
        pending = [unseen_vertices.pop()]
        while pending:
            vertex = pending.pop()
            for edge in vertex.link_edges:
                neighbor = edge.other_vert(vertex)
                if neighbor in unseen_vertices:
                    unseen_vertices.remove(neighbor)
                    pending.append(neighbor)
    if boundary_edges or non_manifold_edges or connected_components != 1:
        bm.free()
        bpy.data.meshes.remove(mesh)
        raise RuntimeError(
            f"Complete MakeHuman body topology is invalid: "
            f"{boundary_edges} boundary edges, {non_manifold_edges} non-manifold "
            f"edges, {connected_components} connected components."
        )

    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    if material:
        obj.data.materials.append(material)
    for polygon in obj.data.polygons:
        polygon.use_smooth = False

    # Collapse decimation with triangulation gives one consistent faceted
    # treatment to the complete body instead of simplifying body regions apart.
    decimate = obj.modifiers.new("Whole_Body_Reference_Facets", "DECIMATE")
    decimate.ratio = decimate_ratio
    if hasattr(decimate, "use_collapse_triangulate"):
        decimate.use_collapse_triangulate = True

    obj["character_component"] = name
    obj["character_geometry_source"] = "MakeHuman HM08 base.obj"
    obj["character_geometry_license"] = "CC0"
    obj["character_geometry_style"] = "whole_body_reference_facets"
    obj["character_source_vertex_count"] = len(used)
    obj["character_source_face_count"] = len(faces)
    obj["character_source_boundary_edges"] = boundary_edges
    obj["character_source_nonmanifold_edges"] = non_manifold_edges
    obj["character_source_connected_components"] = connected_components
    obj["character_source_bounds"] = str({
        "min": source_mins,
        "max": source_maxs,
    })
    expected_width, expected_depth, expected_height = mapped_body_dimensions(transform)
    obj["character_source_height"] = source_height
    obj["character_target_height"] = expected_height
    obj["character_uniform_source_scale"] = uniform_scale
    obj["character_target_width"] = expected_width
    obj["character_target_depth"] = expected_depth
    obj["character_width_to_height_ratio"] = source_spans[0] / source_height
    obj["character_depth_to_height_ratio"] = source_spans[2] / source_height
    obj["character_decimate_ratio"] = decimate_ratio
    obj["character_expected_face_count"] = int(round(len(faces) * decimate_ratio))

    # Cross-check every mapped axis against the same source-to-target scale.
    actual_mins = [
        min(vertex.co[axis] for vertex in mesh.vertices)
        for axis in range(3)
    ]
    actual_maxs = [
        max(vertex.co[axis] for vertex in mesh.vertices)
        for axis in range(3)
    ]
    actual_min_z = actual_mins[2]
    actual_max_z = actual_maxs[2]
    actual_height = actual_max_z - actual_min_z
    actual_width = actual_maxs[0] - actual_mins[0]
    actual_depth = actual_maxs[1] - actual_mins[1]
    if abs(actual_min_z) > max(1e-5, target_height * 1e-5):
        raise RuntimeError(
            f"{name}: grounded body minimum Z is {actual_min_z:.6f}, expected 0."
        )
    if abs(actual_height - expected_height) > max(1e-5, expected_height * 1e-5):
        raise RuntimeError(
            f"{name}: mapped body height is {actual_height:.6f}, "
            f"expected {expected_height:.6f}."
        )
    for axis_name, actual, expected in (
        ("width", actual_width, expected_width),
        ("depth", actual_depth, expected_depth),
    ):
        if abs(actual - expected) > max(1e-5, expected * 1e-5):
            raise RuntimeError(
                f"{name}: mapped body {axis_name} is {actual:.6f}, "
                f"expected {expected:.6f} from the shared uniform scale."
            )
    obj["character_mapped_bounds"] = str({
        "min": actual_mins,
        "max": actual_maxs,
    })
    return obj

