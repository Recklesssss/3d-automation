"""Anatomical, reference-oriented character part builders.

Parts are built from named volume/profile data, not scene-positioned primitives
scattered through the top-level character routine. Blender remains the only
geometry backend; no external asset or runtime dependency is introduced.
"""
from __future__ import annotations

import math
import bpy
import bmesh
from mathutils import Euler, Vector

from character_geometry import loft_rings, oval_ring, tube_path_bmesh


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
    decimate_ratio=0.28,
    triangulate=True,
    smooth_iterations=3,
    smooth_factor=0.55,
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

        if int(smooth_iterations) > 0:
            smooth = raw_obj.modifiers.new("Relax_Voxel_Surface", "SMOOTH")
            smooth.factor = float(smooth_factor)
            smooth.iterations = int(smooth_iterations)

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


def make_fused_bmesh_object(
    name, collection, source_bmesh, material, *,
    voxel_size=0.006, decimate_ratio=0.72,
    smooth_iterations=2, smooth_factor=0.35,
):
    """Voxel-union intersecting BMesh shells into one watertight faceted surface."""
    raw_mesh = bpy.data.meshes.new(f"{name}_Raw")
    source_bmesh.to_mesh(raw_mesh)
    source_bmesh.free()
    raw_mesh.update()
    raw_obj = bpy.data.objects.new(f"{name}_RemeshSource", raw_mesh)
    collection.objects.link(raw_obj)
    try:
        remesh = raw_obj.modifiers.new("Fuse_Intersecting_Shells", "REMESH")
        remesh.mode = "VOXEL"
        remesh.voxel_size = float(voxel_size)
        if hasattr(remesh, "use_smooth_shade"):
            remesh.use_smooth_shade = False
        if int(smooth_iterations) > 0:
            smooth = raw_obj.modifiers.new("Relax_Fused_Surface", "SMOOTH")
            smooth.factor = float(smooth_factor)
            smooth.iterations = int(smooth_iterations)
        decimate = raw_obj.modifiers.new("Restore_Faceted_LowPoly_Surface", "DECIMATE")
        decimate.ratio = float(decimate_ratio)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        depsgraph.update()
        evaluated = raw_obj.evaluated_get(depsgraph)
        final_mesh = bpy.data.meshes.new_from_object(
            evaluated, preserve_all_data_layers=True, depsgraph=depsgraph
        )
        if final_mesh is None or not final_mesh.vertices:
            raise RuntimeError(f"{name}: voxel union produced an empty mesh.")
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
    obj["character_geometry_style"] = "voxel_fused_facets"
    obj["character_voxel_size"] = float(voxel_size)
    obj["character_decimate_ratio"] = float(decimate_ratio)
    return obj


def ellipsoid_front_surface_y(x, z, center_z, rx, ry, rz, center_y=0.0):
    """Negative-Y surface point on an ellipsoid; character faces -Y."""
    nx = float(x) / float(rx)
    nz = (float(z) - float(center_z)) / float(rz)
    remainder = 1.0 - nx * nx - nz * nz
    if remainder <= 0.0:
        raise ValueError("Requested facial anchor lies outside the head ellipsoid.")
    return float(center_y) - float(ry) * math.sqrt(remainder)


def hand_volume_profile(wrist_x, wrist_z, hand_z, side_sign, scale=1.0):
    """Named overlapping palm, thumb and four finger volumes for voxel fusion."""
    s, sx = float(scale), float(side_sign)
    palm_mid_z = (float(wrist_z) + float(hand_z)) * 0.5
    palm_length = max(0.045 * s, float(wrist_z) - float(hand_z))
    volumes = [
        {"name": "palm", "center": (wrist_x, -0.035 * s, palm_mid_z),
         "radii": (0.033 * s, 0.025 * s, palm_length * 0.58)},
        {"name": "thumb_base", "center": (wrist_x + sx * 0.024 * s, -0.040 * s, hand_z + 0.012 * s),
         "radii": (0.018 * s, 0.016 * s, 0.030 * s), "rotation_deg": (0, sx * 28, 0)},
        {"name": "thumb_tip", "center": (wrist_x + sx * 0.043 * s, -0.052 * s, hand_z - 0.014 * s),
         "radii": (0.012 * s, 0.012 * s, 0.023 * s), "rotation_deg": (0, sx * 22, 0)},
    ]
    lengths = (0.061, 0.071, 0.067, 0.056)
    radii = (0.0090, 0.0095, 0.0091, 0.0085)
    offsets = (-0.022, -0.007, 0.008, 0.022)
    for index, (length, radius, offset) in enumerate(zip(lengths, radii, offsets)):
        fan = (index - 1.5) / 1.5
        root_z = hand_z + 0.018 * s
        tip_x = wrist_x + offset * s + sx * fan * 0.006 * s
        center_z = root_z - length * 0.48 * s
        volumes.append({
            "name": ("index", "middle", "ring", "pinky")[index],
            "center": ((wrist_x + offset * s + tip_x) * 0.5, -0.047 * s, center_z),
            "radii": (radius * s, radius * 0.92 * s, length * 0.60 * s),
            "rotation_deg": (0, sx * fan * 5.0, 0),
        })
    return volumes


_HEAD_PROFILE = (
    (0.035, 0.48, 0.56, -0.010),
    (0.10, 0.62, 0.70, -0.014),
    (0.22, 0.77, 0.84, -0.014),
    (0.38, 0.88, 0.94, -0.006),
    (0.56, 0.98, 1.00, 0.000),
    (0.74, 1.03, 1.02, 0.004),
    (0.90, 0.98, 0.98, 0.008),
    (0.985, 0.76, 0.80, 0.010),
)


def _catmull_profile_value(a, b, c, d, t):
    """Catmull-Rom interpolation for one anatomical profile channel."""
    t2 = t * t
    t3 = t2 * t
    return 0.5 * (
        2.0 * b + (-a + c) * t
        + (2.0 * a - 5.0 * b + 4.0 * c - d) * t2
        + (-a + 3.0 * b - 3.0 * c + d) * t3
    )


def _head_profile_at_fraction(fraction):
    """Interpolate width, depth and Y offset from the generated skull profile."""
    fraction = max(_HEAD_PROFILE[0][0], min(_HEAD_PROFILE[-1][0], float(fraction)))
    for index in range(len(_HEAD_PROFILE) - 1):
        row_a, row_b = _HEAD_PROFILE[index], _HEAD_PROFILE[index + 1]
        if row_a[0] <= fraction <= row_b[0]:
            t = (fraction - row_a[0]) / (row_b[0] - row_a[0])
            row_0 = _HEAD_PROFILE[max(0, index - 1)]
            row_3 = _HEAD_PROFILE[min(len(_HEAD_PROFILE) - 1, index + 2)]
            values = [
                _catmull_profile_value(row_0[channel], row_a[channel], row_b[channel], row_3[channel], t)
                for channel in (1, 2, 3)
            ]
            return max(0.05, values[0]), max(0.05, values[1]), values[2]
    return tuple(_HEAD_PROFILE[-1][1:])


def head_front_surface_y(x, z, head_b, head_t, head_rx, head_ry, scale=1.0):
    """Return the front (-Y) surface of the same shaped loft used for the skull."""
    height = float(head_t) - float(head_b)
    if height <= 0.0:
        raise ValueError("Head profile requires head_t greater than head_b.")
    fraction = (float(z) - float(head_b)) / height
    width, depth, center_y = _head_profile_at_fraction(fraction)
    normalized_x = float(x) / (float(head_rx) * width)
    remainder = 1.0 - normalized_x * normalized_x
    if remainder <= 0.0:
        raise ValueError("Facial anchor lies outside the shaped head profile.")
    return center_y * float(scale) - float(head_ry) * depth * math.sqrt(remainder)


def head_profile_rings(head_b, head_t, head_rx, head_ry, head_rz, scale=1.0, segments=14):
    """Build a faceted jaw-to-crown loft with spline-smoothed profile sections."""
    s = float(scale)
    height = float(head_t) - float(head_b)
    if height <= 0.0 or segments < 6:
        raise ValueError("Head loft requires positive height and at least six segments.")
    rings = []
    steps_per_span = 3
    for index in range(len(_HEAD_PROFILE) - 1):
        row_a, row_b = _HEAD_PROFILE[index], _HEAD_PROFILE[index + 1]
        row_0 = _HEAD_PROFILE[max(0, index - 1)]
        row_3 = _HEAD_PROFILE[min(len(_HEAD_PROFILE) - 1, index + 2)]
        for step in range(steps_per_span):
            t = step / steps_per_span
            fraction = row_a[0] * (1.0 - t) + row_b[0] * t
            width = max(0.05, _catmull_profile_value(row_0[1], row_a[1], row_b[1], row_3[1], t))
            depth = max(0.05, _catmull_profile_value(row_0[2], row_a[2], row_b[2], row_3[2], t))
            center_y = _catmull_profile_value(row_0[3], row_a[3], row_b[3], row_3[3], t)
            rings.append(oval_ring(
                0.0, center_y * s, head_b + height * fraction,
                head_rx * width, head_ry * depth, segments,
                phase_rad=0.0, facet_jitter=0.0,
            ))
    fraction, width, depth, center_y = _HEAD_PROFILE[-1]
    rings.append(oval_ring(
        0.0, center_y * s, head_b + height * fraction,
        head_rx * width, head_ry * depth, segments,
        phase_rad=0.0, facet_jitter=0.0,
    ))
    return rings


def head_volume_profile(head_b, head_t, head_rx, head_ry, head_rz, scale=1.0):
    """Build overlapping anatomical masses for a fused, stylized head surface."""
    height = float(head_t) - float(head_b)
    center = (float(head_b) + float(head_t)) * 0.5
    s = float(scale)
    rx, ry, rz = float(head_rx), float(head_ry), float(head_rz)
    return [
        {"name": "skull", "center": (0.0, 0.0, center + 0.008 * s),
         "radii": (rx * 1.00, ry * 1.00, rz * 1.00)},
        {"name": "jaw", "center": (0.0, -ry * 0.10, head_b + height * 0.30),
         "radii": (rx * 0.84, ry * 0.88, rz * 0.48)},
        {"name": "chin", "center": (0.0, -ry * 0.46, head_b + height * 0.13),
         "radii": (rx * 0.52, ry * 0.54, rz * 0.22)},
        {"name": "cheek_L", "center": (rx * 0.48, -ry * 0.66, center - height * 0.07),
         "radii": (rx * 0.40, ry * 0.42, rz * 0.30)},
        {"name": "cheek_R", "center": (-rx * 0.48, -ry * 0.66, center - height * 0.07),
         "radii": (rx * 0.40, ry * 0.42, rz * 0.30)},
        {"name": "brow_ridge", "center": (0.0, -ry * 0.74, center + height * 0.18),
         "radii": (rx * 0.70, ry * 0.30, rz * 0.13)},
        {"name": "ear_L", "center": (rx * 0.94, 0.0, center - height * 0.04),
         "radii": (rx * 0.16, ry * 0.16, rz * 0.25)},
        {"name": "ear_R", "center": (-rx * 0.94, 0.0, center - height * 0.04),
         "radii": (rx * 0.16, ry * 0.16, rz * 0.25)},
    ]



def nose_volume_profile(center_z, head_rx, head_ry, head_rz, scale=1.0):
    """Place nose volumes from the skull surface instead of arbitrary Y offsets."""
    s = float(scale)
    skull_z = center_z + 0.018 * s
    skull_rx, skull_ry, skull_rz = head_rx * 1.05, head_ry * 1.02, head_rz * 1.02
    bridge_z = center_z + 0.018 * s
    tip_z = center_z - 0.022 * s
    wing_z = center_z - 0.038 * s
    return [
        {"name": "bridge",
         "center": (0, ellipsoid_front_surface_y(0, bridge_z, skull_z, skull_rx, skull_ry, skull_rz, 0.006 * s) - 0.010 * s, bridge_z),
         "radii": (0.016 * s, 0.018 * s, 0.044 * s)},
        {"name": "tip",
         "center": (0, ellipsoid_front_surface_y(0, tip_z, skull_z, skull_rx, skull_ry, skull_rz, 0.006 * s) - 0.012 * s, tip_z),
         "radii": (0.020 * s, 0.019 * s, 0.018 * s)},
        {"name": "ala_L",
         "center": (0.021 * s, ellipsoid_front_surface_y(0.021 * s, wing_z, skull_z, skull_rx, skull_ry, skull_rz, 0.006 * s) - 0.004 * s, wing_z),
         "radii": (0.008 * s, 0.010 * s, 0.007 * s)},
        {"name": "ala_R",
         "center": (-0.021 * s, ellipsoid_front_surface_y(-0.021 * s, wing_z, skull_z, skull_rx, skull_ry, skull_rz, 0.006 * s) - 0.004 * s, wing_z),
         "radii": (0.011 * s, 0.013 * s, 0.009 * s)},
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
    # Keep the scalp mass compact; the swept locks must define the silhouette
    # rather than disappearing into one oversized cap.
    add_ellipsoid(
        (0.0, 0.028 * s, center_z + head_rz * 0.40),
        (head_rx * 1.06, head_ry * 1.01, head_rz * 0.72),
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
        # Layered crest: broad front roots rise above the scalp, sweep over the
        # crown, then taper toward the rear instead of forming a short cap.
        offsets = (-0.86, -0.62, -0.38, -0.13, 0.13, 0.38, 0.62, 0.86)
        for index, offset in enumerate(offsets):
            x = offset * head_rx
            center_lift = 0.035 if index in (3, 4) else 0.0
            add_lock(
                [
                    (x * 0.72, -head_ry * 0.92, center_z + head_rz * 0.48),
                    (x * 0.98, -head_ry * 0.48, center_z + head_rz * (1.06 + center_lift)),
                    (x * 0.82, head_ry * 0.02, center_z + head_rz * (1.48 + center_lift)),
                    (x * 0.52, head_ry * 0.66, center_z + head_rz * 1.22),
                ],
                [
                    (0.036 * s, 0.033 * s),
                    (0.050 * s, 0.043 * s),
                    (0.043 * s, 0.037 * s),
                    (0.009 * s, 0.008 * s),
                ],
                segments=8,
            )
        # The high crest remains behind the forehead line; the face stays open.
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


def torso_clothing_rings(waist_z, mid_z, chest_z, waist_rx, waist_ry,
                         chest_rx, chest_ry, scale=1.0, segments=14):
    """Return the fitted shirt's named waist-to-shoulder profile rings."""
    s = float(scale)
    return [
        oval_ring(0, 0, waist_z - 0.058 * s, waist_rx * 1.18, waist_ry * 1.18, segments, facet_jitter=0.0),
        oval_ring(0, 0, waist_z + 0.015 * s, waist_rx * 1.08, waist_ry * 1.08, segments, phase_rad=math.pi / segments, facet_jitter=0.0),
        oval_ring(0, 0, mid_z, (waist_rx + chest_rx) * 0.52, (waist_ry + chest_ry) * 0.52, segments, facet_jitter=0.0),
        oval_ring(0, 0, chest_z - 0.035 * s, chest_rx * 1.02, chest_ry * 1.02, segments, phase_rad=math.pi / segments, facet_jitter=0.0),
        oval_ring(0, 0, chest_z + 0.008 * s, chest_rx * 0.78, chest_ry * 0.84, segments),
        oval_ring(0, 0, chest_z + 0.032 * s, 0.078 * s, 0.074 * s, segments),
    ]


def trouser_leg_rings(x, hip_z, knee_z, ankle_z, leg_radius, scale=1.0, segments=14):
    """Return one tailored trouser-leg profile from hip to ankle."""
    s = float(scale)
    r = float(leg_radius)
    return [
        # Narrow upper attachment sits inside the shared trouser seat; the leg
        # gains volume below the crotch instead of forming a central block.
        oval_ring(x * 0.98, 0, hip_z + 0.040 * s, r * 0.66, r * 0.72, segments),
        oval_ring(x * 0.98, 0, hip_z - 0.070 * s, r * 0.90, r * 0.94, segments, phase_rad=math.pi / segments),
        oval_ring(x * 0.99, 0, (hip_z + knee_z) * 0.52, r * 0.98, r * 1.00, segments, facet_jitter=0.0),
        oval_ring(x * 0.97, -0.010 * s, knee_z + 0.055 * s, r * 0.90, r * 0.94, segments),
        oval_ring(x * 0.97, -0.010 * s, knee_z, r * 0.88, r * 0.90, segments, phase_rad=math.pi / segments),
        oval_ring(x, 0.006 * s, (knee_z + ankle_z) * 0.52, r * 0.84, r * 0.88, segments, facet_jitter=0.0),
        oval_ring(x * 1.01, 0.004 * s, ankle_z + 0.075 * s, r * 0.78, r * 0.82, segments),
        oval_ring(x * 1.01, 0.002 * s, ankle_z + 0.015 * s, r * 0.78, r * 0.82, segments),
    ]


def hand_bmesh(wrist_x, wrist_z, hand_z, side_sign, scale=1.0):
    """Build a palm, thumb, and four individually shaped fingers as one mesh."""
    s = float(scale)
    sx = float(side_sign)
    bm = bmesh.new()
    palm_rings = [
        oval_ring(wrist_x, -0.025 * s, wrist_z + 0.006 * s, 0.031 * s, 0.034 * s, 10),
        oval_ring(wrist_x, -0.028 * s, (wrist_z + hand_z) * 0.5 + 0.010 * s, 0.034 * s, 0.043 * s, 10, phase_rad=math.pi / 10),
        oval_ring(wrist_x - sx * 0.005 * s, -0.034 * s, hand_z + 0.016 * s, 0.029 * s, 0.039 * s, 10),
        oval_ring(wrist_x - sx * 0.008 * s, -0.038 * s, hand_z, 0.019 * s, 0.027 * s, 10),
    ]
    _merge_bmesh(bm, loft_rings(palm_rings))
    # Thumb emerges from the outer edge of the palm (away from the torso),
    # then angles slightly forward and down. Three sections avoid the blunt wedge.
    thumb_points = [
        Vector((wrist_x + sx * 0.020 * s, -0.040 * s, wrist_z - 0.006 * s)),
        Vector((wrist_x + sx * 0.043 * s, -0.064 * s, wrist_z - 0.030 * s)),
        Vector((wrist_x + sx * 0.052 * s, -0.073 * s, wrist_z - 0.060 * s)),
    ]
    _merge_bmesh(bm, tube_path_bmesh(
        thumb_points,
        [0.013 * s, 0.011 * s, 0.0075 * s],
        [0.012 * s, 0.010 * s, 0.0070 * s],
        segments=8,
    ))
    # Fingers have rounded tips and a gentle fan rather than parallel spikes.
    finger_lengths = (0.052, 0.058, 0.054, 0.047)
    finger_radii = (0.0085, 0.0090, 0.0085, 0.0078)
    for index, length in enumerate(finger_lengths):
        fan = (index - 1.5) / 1.5
        offset = fan * 0.023 * s
        root = Vector((wrist_x + offset, -0.047 * s, hand_z + 0.010 * s))
        mid = Vector((wrist_x + offset + sx * fan * 0.006 * s,
                      -0.063 * s, hand_z - length * 0.52 * s))
        tip = Vector((wrist_x + offset + sx * fan * 0.012 * s,
                      -0.057 * s, hand_z - length * s))
        radius = finger_radii[index] * s
        _merge_bmesh(bm, tube_path_bmesh(
            [root, mid, tip],
            [radius, radius * 0.96, radius * 0.78],
            [radius * 0.94, radius * 0.90, radius * 0.72],
            segments=7,
        ))
    return bm


def sneaker_upper_rings(x, shoe_width, shoe_length, shoe_height, scale=1.0):
    s = float(scale)
    return [
        oval_ring(x, -0.052 * s, shoe_height * 0.28, shoe_width * 0.54, shoe_length * 0.52, 12, front_scale=1.10, back_scale=0.90),
        oval_ring(x, -0.048 * s, shoe_height * 0.58, shoe_width * 0.50, shoe_length * 0.48, 12, front_scale=1.06, back_scale=0.88, phase_rad=math.pi / 12),
        oval_ring(x, -0.020 * s, shoe_height * 0.88, shoe_width * 0.46, shoe_length * 0.34, 12, front_scale=0.92, back_scale=0.88),
        oval_ring(x, -0.004 * s, shoe_height * 1.12, shoe_width * 0.42, shoe_length * 0.24, 12),
    ]


def sneaker_sole_rings(x, shoe_width, shoe_length, shoe_height, scale=1.0):
    s = float(scale)
    return [
        oval_ring(x, -0.052 * s, 0.0, shoe_width * 0.54, shoe_length * 0.52, 12, front_scale=1.08, back_scale=0.94),
        oval_ring(x, -0.052 * s, shoe_height * 0.20, shoe_width * 0.54, shoe_length * 0.52, 12, front_scale=1.08, back_scale=0.94),
    ]
