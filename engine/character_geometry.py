"""Reusable low-poly character geometry vocabulary.

Functions operate on Blender BMeshes/mathutils and deliberately know nothing
about character semantics, materials, rigs, or scene policy.
"""
from __future__ import annotations

import math
import bmesh
from mathutils import Euler, Matrix, Vector


def oval_ring(cx, cy, cz, rx, ry, segs=12, front_scale=1.0, back_scale=1.0,
              tilt_x_deg=0.0, tilt_y_deg=0.0, phase_rad=0.0, facet_jitter=0.0):
    if segs < 3 or rx <= 0 or ry <= 0:
        raise ValueError("Oval ring requires positive radii and at least three segments.")
    points = []
    rotation = Euler((math.radians(tilt_x_deg), math.radians(tilt_y_deg), 0.0), "XYZ").to_matrix() if (tilt_x_deg or tilt_y_deg) else None
    center = Vector((cx, cy, cz))
    for index in range(segs):
        angle = (index / segs) * math.tau + phase_rad
        ca, sa = math.cos(angle), math.sin(angle)
        y_factor = front_scale if sa < 0 else back_scale
        jitter = 1.0 + facet_jitter * math.sin((index + 1) * 7.3 + cz * 19.1) if facet_jitter else 1.0
        local = Vector((ca * rx * jitter, sa * ry * y_factor * jitter, 0.0))
        if rotation is not None:
            local = rotation @ local
        points.append(center + local)
    return points


def loft_rings(rings_points, cap_start=True, cap_end=True):
    if len(rings_points) < 2:
        raise ValueError("A loft requires at least two profile rings.")
    segment_count = len(rings_points[0])
    if segment_count < 3 or any(len(ring) != segment_count for ring in rings_points):
        raise ValueError("All loft rings must have the same segment count (at least three).")
    bm = bmesh.new()
    rings = [[bm.verts.new(point) for point in ring] for ring in rings_points]
    for ring_index in range(len(rings) - 1):
        for segment in range(segment_count):
            nxt = (segment + 1) % segment_count
            bm.faces.new((rings[ring_index][segment], rings[ring_index][nxt],
                          rings[ring_index + 1][nxt], rings[ring_index + 1][segment]))
    if cap_start:
        bm.faces.new(list(reversed(rings[0])))
    if cap_end:
        bm.faces.new(rings[-1])
    return bm


def add_ellipsoid(target_bmesh, center, scale, subdivisions=2, jitter=0.0,
                  seed=1, merge_bmesh=None):
    if subdivisions < 1 or any(float(v) <= 0 for v in scale):
        raise ValueError("Ellipsoid scale must be positive and subdivisions >= 1.")
    part = bmesh.new()
    bmesh.ops.create_icosphere(part, subdivisions=subdivisions, radius=1.0)
    if jitter:
        for index, vertex in enumerate(part.verts):
            value = math.sin((index + 1) * 12.9898 + seed * 78.233) * 43758.5453
            factor = 1.0 + (value - math.floor(value) - 0.5) * 2.0 * jitter
            vertex.co *= factor
    bmesh.ops.scale(part, vec=Vector(scale), verts=part.verts)
    bmesh.ops.translate(part, verts=part.verts, vec=Vector(center))
    if merge_bmesh is None:
        mesh = _mesh_from_bmesh(part)
        target_bmesh.from_mesh(mesh)
        import bpy
        bpy.data.meshes.remove(mesh)
    else:
        merge_bmesh(target_bmesh, part)


def _mesh_from_bmesh(part):
    import bpy
    mesh = bpy.data.meshes.new("_character_geometry_merge")
    part.to_mesh(mesh)
    part.free()
    return mesh


def add_tapered_form(target_bmesh, base, tip, rx, ry, segments=6,
                     mid_scale=0.85, merge_bmesh=None):
    direction = tip - base
    if direction.length < 1e-5:
        return
    if rx <= 0 or ry <= 0 or segments < 3:
        raise ValueError("Tapered form requires positive radii and at least three segments.")
    axis = direction.normalized()
    up = Vector((0.0, 0.0, 1.0)) if abs(axis.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    x_axis = up.cross(axis).normalized()
    y_axis = axis.cross(x_axis).normalized()
    rotation = Matrix((x_axis, y_axis, axis)).transposed()
    rings = []
    for t, factor in ((0.0, 1.0), (0.45, mid_scale), (0.82, 0.45), (1.0, 0.08)):
        center = base.lerp(tip, t)
        rings.append([
            center + rotation @ Vector((math.cos(i * math.tau / segments) * rx * factor,
                                        math.sin(i * math.tau / segments) * ry * factor, 0.0))
            for i in range(segments)
        ])
    part = loft_rings(rings)
    if merge_bmesh is not None:
        merge_bmesh(target_bmesh, part)
    else:
        mesh = _mesh_from_bmesh(part)
        target_bmesh.from_mesh(mesh)
        import bpy
        bpy.data.meshes.remove(mesh)
