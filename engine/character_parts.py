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
