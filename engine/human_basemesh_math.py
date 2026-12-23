"""Pure coordinate and scale calculations for the complete MakeHuman body."""
from __future__ import annotations

import math
from typing import Sequence


def make_body_transform(
    source_mins: Sequence[float],
    source_maxs: Sequence[float],
    target_height: float,
) -> dict:
    """Create one uniform MakeHuman-to-Blender transform from measured bounds.

    MakeHuman axes are X right, Y up, +Z forward. Blender character axes are
    X right, Z up, -Y forward. The vertical source span determines one scale
    that is reused for width and depth, preserving both aspect ratios.
    """
    mins = tuple(float(value) for value in source_mins)
    maxs = tuple(float(value) for value in source_maxs)
    target_height = float(target_height)
    if len(mins) != 3 or len(maxs) != 3:
        raise ValueError("Source bounds must each contain three coordinates.")
    if any(not math.isfinite(value) for value in mins + maxs):
        raise ValueError("Source bounds must contain finite coordinates.")
    if not math.isfinite(target_height) or target_height <= 0.0:
        raise ValueError("Target height must be a positive finite number.")
    spans = tuple(maxs[index] - mins[index] for index in range(3))
    if any(span <= 1e-8 for span in spans):
        raise ValueError("Source body bounds must have positive spans on all axes.")

    source_height = spans[1]
    uniform_scale = target_height / source_height
    return {
        "source_mins": mins,
        "source_maxs": maxs,
        "source_spans": spans,
        "source_height": source_height,
        "target_height": target_height,
        "uniform_scale": uniform_scale,
        "center_x": (mins[0] + maxs[0]) * 0.5,
        "center_depth": (mins[2] + maxs[2]) * 0.5,
        "expected_width": spans[0] * uniform_scale,
        "expected_depth": spans[2] * uniform_scale,
    }


def map_makehuman_vertex(vertex: Sequence[float], transform: dict) -> tuple[float, float, float]:
    """Map one source vertex using the shared measured uniform transform."""
    if len(vertex) != 3:
        raise ValueError("A source vertex must contain three coordinates.")
    source_x, source_y, source_z = (float(value) for value in vertex)
    scale = transform["uniform_scale"]
    mins = transform["source_mins"]
    return (
        (source_x - transform["center_x"]) * scale,
        -(source_z - transform["center_depth"]) * scale,
        (source_y - mins[1]) * scale,
    )


def mapped_body_dimensions(transform: dict) -> tuple[float, float, float]:
    """Return expected Blender width, depth and height from one scale."""
    return (
        transform["expected_width"],
        transform["expected_depth"],
        transform["target_height"],
    )
