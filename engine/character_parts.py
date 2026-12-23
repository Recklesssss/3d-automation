"""Anatomical, reference-oriented character part builders.

Parts are built from named volume/profile data, not scene-positioned primitives
scattered through the top-level character routine. Blender remains the only
geometry backend; no external asset or runtime dependency is introduced.
"""
from __future__ import annotations

import bpy
import bmesh
from mathutils import Euler, Vector

from character_geometry import tube_path_bmesh


def _merge_bmesh(destination, source):
    mesh = bpy.data.meshes.new("_character_part_merge")
    source.to_mesh(mesh)
    source.free()
    destination.from_mesh(mesh)
    bpy.data.meshes.remove(mesh)


def _ellipsoid_bmesh(center, radii, segments=12, rings=8):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings, radius=1.0)
    bmesh.ops.scale(bm, vec=Vector(radii), verts=bm.verts)
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector(center))
    return bm


def make_fused_volume_object(
    name,
    collection,
    volumes,
    material,
    *,
    voxel_size=0.009,
    decimate_ratio=0.62,
    triangulate=True,
):
    """Fuse overlapping ellipsoid volumes into one closed, faceted mesh.

    Each volume is a mapping with center, radii, and optional rotation_deg.
    The voxel remesh joins the overlapping anatomical masses; decimation then
    restores broad planes rather than leaving a dense sculpt-like surface.
    """
    if not volumes:
        raise ValueError(f"{name}: at least one volume is required.")
    if voxel_size <= 0:
        raise ValueError("voxel_size must be positive.")

    combined = bmesh.new()
    for volume in volumes:
        center = Vector(volume["center"])
        radii = tuple(float(value) for value in volume["radii"])
        if len(radii) != 3 or any(value <= 0 for value in radii):
            raise ValueError(f"{name}: volume radii must be three positive values.")
        part = _ellipsoid_bmesh(center, radii, segments=16, rings=10)
        rotation = volume.get("rotation_deg")
        if rotation:
            matrix = Euler(tuple(float(value) * 0.017453292519943295 for value in rotation), "XYZ").to_matrix()
            bmesh.ops.rotate(part, verts=part.verts, cent=Vector(center), matrix=matrix)
        _merge_bmesh(combined, part)

    raw_mesh = bpy.data.meshes.new(f"{name}_Raw")
    combined.to_mesh(raw_mesh)
    combined.free()
    raw_mesh.update()
    raw_obj = bpy.data.objects.new(f"{name}_RemeshSource", raw_mesh)
    collection.objects.link(raw_obj)

    try:
        remesh = raw_obj.modifiers.new("Fuse_Anatomical_Volumes", "REMESH")
        remesh.mode = "VOXEL"
        remesh.voxel_size = float(voxel_size)
        if hasattr(remesh, "use_smooth_shade"):
            remesh.use_smooth_shade = False

        decimate = raw_obj.modifiers.new("Restore_Broad_Facets", "DECIMATE")
        decimate.ratio = float(decimate_ratio)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        depsgraph.update()
        evaluated = raw_obj.evaluated_get(depsgraph)
        final_mesh = bpy.data.meshes.new_from_object(
            evaluated, preserve_all_data_layers=True, depsgraph=depsgraph
        )
        if final_mesh is None or len(final_mesh.vertices) == 0:
            raise RuntimeError(f"{name}: voxel remesh produced an empty mesh.")

        if triangulate:
            bm = bmesh.new()
            bm.from_mesh(final_mesh)
            if bm.faces:
                bmesh.ops.triangulate(
                    bm, faces=list(bm.faces), quad_method="BEAUTY", ngon_method="BEAUTY"
                )
                bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
            bm.to_mesh(final_mesh)
            bm.free()
            final_mesh.update()
    finally:
        old_mesh = raw_obj.data
        bpy.data.objects.remove(raw_obj, do_unlink=True)
        if old_mesh and old_mesh.users == 0:
            bpy.data.meshes.remove(old_mesh)

    obj = bpy.data.objects.new(name, final_mesh)
    collection.objects.link(obj)
    if material:
        obj.data.materials.append(material)
    for polygon in obj.data.polygons:
        polygon.use_smooth = False
    obj["character_component"] = name
    obj["character_geometry_style"] = "fused_anatomical_facets"
    obj["character_voxel_size"] = float(voxel_size)
    obj["character_decimate_ratio"] = float(decimate_ratio)
    return obj


def head_volume_profile(head_b, head_t, head_rx, head_ry, head_rz, scale=1.0):
    """Named skull, jaw, cheek, brow, chin and ear volumes for a stylized head."""
    height = head_t - head_b
    center = (head_b + head_t) * 0.5
    s = float(scale)
    return [
        {"name": "skull", "center": (0, 0.006 * s, center + 0.018 * s),
         "radii": (head_rx * 1.05, head_ry * 1.02, head_rz * 1.02)},
        {"name": "jaw", "center": (0, -0.006 * s, head_b + height * 0.30),
         "radii": (head_rx * 0.88, head_ry * 0.93, head_rz * 0.48)},
        {"name": "chin", "center": (0, -head_ry * 0.30, head_b + height * 0.13),
         "radii": (head_rx * 0.56, head_ry * 0.62, head_rz * 0.22)},
        {"name": "cheek_L", "center": (head_rx * 0.50, -head_ry * 0.28, center - height * 0.07),
         "radii": (head_rx * 0.48, head_ry * 0.48, head_rz * 0.32)},
        {"name": "cheek_R", "center": (-head_rx * 0.50, -head_ry * 0.28, center - height * 0.07),
         "radii": (head_rx * 0.48, head_ry * 0.48, head_rz * 0.32)},
        {"name": "brow_ridge", "center": (0, -head_ry * 0.70, center + height * 0.18),
         "radii": (head_rx * 0.78, head_ry * 0.30, head_rz * 0.15)},
        {"name": "ear_L", "center": (head_rx * 0.96, 0.002 * s, center - height * 0.06),
         "radii": (head_rx * 0.25, head_ry * 0.25, head_rz * 0.34)},
        {"name": "ear_R", "center": (-head_rx * 0.96, 0.002 * s, center - height * 0.06),
         "radii": (head_rx * 0.25, head_ry * 0.25, head_rz * 0.34)},
    ]


def nose_volume_profile(center_z, head_ry, scale=1.0):
    s = float(scale)
    return [
        {"name": "bridge", "center": (0, -head_ry * 0.94, center_z + 0.016 * s),
         "radii": (0.022 * s, 0.036 * s, 0.055 * s)},
        {"name": "tip", "center": (0, -head_ry * 1.18, center_z - 0.024 * s),
         "radii": (0.030 * s, 0.032 * s, 0.025 * s)},
    ]


def add_chunky_hair_lock(target_bmesh, points, radii, segments=7):
    """Add a tapered, swept hair clump with an explicit path and section radii."""
    if len(points) != len(radii):
        raise ValueError("Hair lock points and radii must have matching lengths.")
    part = tube_path_bmesh(
        points,
        [radius[0] for radius in radii],
        [radius[1] for radius in radii],
        segments=segments,
    )
    _merge_bmesh(target_bmesh, part)


def build_chunky_hair_bmesh(center_z, head_rx, head_ry, head_rz, scale, hair_style):
    """Create one faceted hair object from a scalp mass plus swept geometric locks."""
    bm = bmesh.new()
    s = float(scale)

    def add_ellipsoid(center, radii, subdivisions=2):
        part = bmesh.new()
        bmesh.ops.create_icosphere(part, subdivisions=subdivisions, radius=1.0)
        bmesh.ops.scale(part, vec=Vector(radii), verts=part.verts)
        bmesh.ops.translate(part, verts=part.verts, vec=Vector(center))
        _merge_bmesh(bm, part)

    def add_lock(points, section_radii, segments=7):
        add_chunky_hair_lock(bm, points, section_radii, segments=segments)

    # A shaped scalp volume; the separate locks create the broad, deliberate clumps.
    add_ellipsoid(
        (0.0, 0.022 * s, center_z + head_rz * 0.64),
        (head_rx * 1.12, head_ry * 1.06, head_rz * 0.58),
        subdivisions=2,
    )
    add_ellipsoid(
        (0.0, 0.055 * s, center_z + head_rz * 0.16),
        (head_rx * 1.03, head_ry * 0.86, head_rz * 0.55),
        subdivisions=2,
    )

    # Sideburns frame the face and connect the hair mass to the ear line.
    for side in (-1.0, 1.0):
        x = side * head_rx * 0.98
        add_lock(
            [(x, -0.015 * s, center_z + head_rz * 0.28),
             (x * 1.02, -0.030 * s, center_z - head_rz * 0.12),
             (x * 0.94, -0.022 * s, center_z - head_rz * 0.38)],
            [(0.024 * s, 0.025 * s), (0.020 * s, 0.018 * s), (0.002 * s, 0.002 * s)],
        )

    if hair_style == "quiff":
        # Swept crown locks overlap the scalp as broad, tapered polygonal masses.
        offsets = (-0.78, -0.40, 0.0, 0.40, 0.78)
        for index, offset in enumerate(offsets):
            x = offset * head_rx
            add_lock(
                [(x * 0.72, 0.055 * s, center_z + head_rz * 0.55),
                 (x * 0.88, -0.005 * s, center_z + head_rz * 0.98),
                 (x * 0.55, -0.095 * s, center_z + head_rz * (1.23 + (0.04 if index == 2 else 0.0)))],
                [(0.050 * s, 0.044 * s), (0.038 * s, 0.032 * s), (0.002 * s, 0.002 * s)],
                segments=7,
            )
        # Short front clumps break the hairline into readable locks.
        for index, offset in enumerate((-0.72, -0.36, 0.0, 0.36, 0.72)):
            x = offset * head_rx
            add_lock(
                [(x * 0.92, -head_ry * 0.66, center_z + head_rz * 0.60),
                 (x, -head_ry * 1.02, center_z + head_rz * 0.42),
                 (x * 0.86, -head_ry * 1.08, center_z + head_rz * 0.16)],
                [(0.034 * s, 0.024 * s), (0.024 * s, 0.018 * s), (0.002 * s, 0.002 * s)],
                segments=6,
            )
    elif hair_style == "short_bangs":
        for index, offset in enumerate((-0.82, -0.46, -0.12, 0.26, 0.66, 0.90)):
            x = offset * head_rx
            add_lock(
                [(x * 0.74, -head_ry * 0.58, center_z + head_rz * 0.64),
                 (x, -head_ry * 0.94, center_z + head_rz * 0.40),
                 (x * 1.02, -head_ry * 1.06, center_z + head_rz * (0.10 + 0.025 * (index % 2)))],
                [(0.030 * s, 0.026 * s), (0.024 * s, 0.018 * s), (0.002 * s, 0.002 * s)],
                segments=6,
            )
        # A few crown facets create an irregular but controlled silhouette.
        for offset in (-0.55, -0.15, 0.28, 0.62):
            x = offset * head_rx
            add_lock(
                [(x, 0.035 * s, center_z + head_rz * 0.78),
                 (x * 1.12, 0.005 * s, center_z + head_rz * 1.16),
                 (x * 0.95, -0.045 * s, center_z + head_rz * 1.25)],
                [(0.028 * s, 0.026 * s), (0.017 * s, 0.015 * s), (0.002 * s, 0.002 * s)],
                segments=6,
            )
    elif hair_style in ("ponytail", "bun"):
        add_ellipsoid(
            (0.0, head_ry * 0.94, center_z + head_rz * 0.54),
            (head_rx * 0.42, head_ry * 0.42, head_rz * 0.40),
            subdivisions=2,
        )
        if hair_style == "ponytail":
            add_lock(
                [(0.0, head_ry * 0.90, center_z + head_rz * 0.50),
                 (0.01 * s, head_ry * 1.45, center_z + head_rz * 0.12),
                 (0.025 * s, head_ry * 1.48, center_z - head_rz * 0.78)],
                [(0.050 * s, 0.042 * s), (0.040 * s, 0.034 * s), (0.004 * s, 0.004 * s)],
                segments=8,
            )

    return bm
