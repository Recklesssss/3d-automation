"""Skin-weight assignment logic (pure Python, no bpy).

Extracted from blender_build.py so the weight rules can be unit
tested without Blender. blender_build imports ring_weights /
fill_unweighted from here; hand/finger SHAPE is locked, this
module only decides which bone each vertex follows.

HAND-SPIKE ROOT CAUSE (Bruk still_0172, 2027-01-01): every
arcade character's hands exploded into long thin spikes in the
play pose. Palm/finger/thumb/forearm geometry was already
weighted rigidly to hand/finger/forearm bones -- but make_loft
appends cap-centre vertices AFTER the rings, and the old
ring_weights left those cap vertices with an EMPTY weight dict.
An unweighted vertex does not follow the armature at all: it
stays at its rest (A-pose) position while its ring neighbours
rotate down/forward with the pose, so every cap triangle
stretches into a long spike back to the rest pose. One spike
per cap: palm x2, fingers x8, thumb x2, forearm x2, ... per arm.

Fixes, in depth:
1. ring_weights weights cap-centre vertices with their ring's
   weights (start cap = first ring, end cap = last ring).
2. fill_unweighted is a belt-and-braces pass in apply_rig: any
   vertex still unweighted copies its nearest weighted
   neighbour, so no future mesh type can spike this way.
"""

from __future__ import annotations


def ring_weights(rings, ring_bone_weights, total_verts):
    """Expand per-ring {bone: weight} dicts to per-vertex dicts.

    Vertices not in any ring are make_loft cap centres, appended
    after the rings in order (cap_start centre first, then
    cap_end centre; a single extra vertex is the start cap --
    the only single-cap caller is the torso, cap_end=False).
    Cap centres MUST be weighted with their ring or they stay in
    the rest pose and spike under posing (see module docstring).
    """
    if len(rings) != len(ring_bone_weights):
        raise ValueError(
            f"ring_weights: {len(rings)} rings but "
            f"{len(ring_bone_weights)} weight dicts")
    per_vertex = [dict() for _ in range(total_verts)]
    in_rings = set()
    for ring, weights in zip(rings, ring_bone_weights):
        for vi in ring:
            per_vertex[vi] = dict(weights)
            in_rings.add(vi)
    extras = [vi for vi in range(total_verts) if vi not in in_rings]
    if extras and ring_bone_weights:
        # First extra = start cap -> first ring's weights.
        # Remaining extras = end cap -> last ring's weights.
        per_vertex[extras[0]] = dict(ring_bone_weights[0])
        for vi in extras[1:]:
            per_vertex[vi] = dict(ring_bone_weights[-1])
    return per_vertex


def fill_unweighted(per_vertex, positions):
    """Copy nearest weighted neighbour into any empty weight dict.

    per_vertex: list of {bone: weight} (mutated in place).
    positions: list of (x, y, z) aligned with per_vertex.
    Returns the number of vertices filled. Raises if NO vertex
    is weighted (a wholly unweighted mesh is a build bug, not
    something to paper over).
    """
    weighted = [i for i, w in enumerate(per_vertex) if w]
    empty = [i for i, w in enumerate(per_vertex) if not w]
    if not empty:
        return 0
    if not weighted:
        raise ValueError(
            "fill_unweighted: mesh has no weighted vertices at all")
    for vi in empty:
        px, py, pz = positions[vi]
        nearest = min(
            weighted,
            key=lambda i: ((positions[i][0] - px) ** 2
                           + (positions[i][1] - py) ** 2
                           + (positions[i][2] - pz) ** 2))
        per_vertex[vi] = dict(per_vertex[nearest])
    return len(empty)


def uniform_weights(vertex_count, bone):
    """Every vertex rigidly on one bone (detail objects)."""
    return [{bone: 1.0} for _ in range(vertex_count)]
