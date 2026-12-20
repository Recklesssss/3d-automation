"""Direct deterministic relative-placement resolver (not a constraint solver).

Supports explicit transforms and direct object-to-object reference placement
using explicit object origin conventions, simple anchors, and offsets.
"""

from __future__ import annotations

import math
from typing import Any


def get_box_dimensions(obj: dict[str, Any]) -> tuple[float, float, float]:
    dims = obj.get("dimensions") or {}
    w = float(dims.get("width", dims.get("x", 1.0)))
    d = float(dims.get("depth", dims.get("y", dims.get("radius", 0.5) * 2.0)))
    h = float(dims.get("height", dims.get("z", dims.get("thickness", 1.0))))
    if "radius" in dims and "width" not in dims:
        w = float(dims["radius"]) * 2.0
    if "radius" in dims and "depth" not in dims:
        d = float(dims["radius"]) * 2.0
    return (w, d, h)


def origin_offset_from_center(
    dims: tuple[float, float, float],
    origin: dict[str, Any] | None,
) -> tuple[float, float, float]:
    """Return pivot location relative to geometric box center in local space."""
    w, d, h = dims
    if not origin:
        return (0.0, 0.0, 0.0)
    if "offset" in origin and origin["offset"] is not None:
        ox, oy, oz = origin["offset"]
        return (float(ox), float(oy), float(oz))
    conv = origin.get("convention", "center")
    mapping = {
        "center": (0.0, 0.0, 0.0),
        "bottom_center": (0.0, 0.0, -h / 2.0),
        "top_center": (0.0, 0.0, h / 2.0),
        "bottom_corner_min": (-w / 2.0, -d / 2.0, -h / 2.0),
        "hinge_edge_left": (-w / 2.0, 0.0, -h / 2.0),
        "hinge_edge_right": (w / 2.0, 0.0, -h / 2.0),
        "base_pivot": (0.0, 0.0, -h / 2.0),
    }
    return mapping.get(conv, (0.0, 0.0, 0.0))


def local_bounds(
    dims: tuple[float, float, float],
    origin: dict[str, Any] | None,
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    w, d, h = dims
    px, py, pz = origin_offset_from_center(dims, origin)
    return (
        (-w / 2.0 - px, -d / 2.0 - py, -h / 2.0 - pz),
        (w / 2.0 - px, d / 2.0 - py, h / 2.0 - pz),
    )


def local_anchor_point(
    dims: tuple[float, float, float],
    origin: dict[str, Any] | None,
    anchor: str,
) -> tuple[float, float, float]:
    lmin, lmax = local_bounds(dims, origin)
    cx = (lmin[0] + lmax[0]) / 2.0
    cy = (lmin[1] + lmax[1]) / 2.0
    cz = (lmin[2] + lmax[2]) / 2.0
    anchors = {
        "origin": (0.0, 0.0, 0.0),
        "center": (cx, cy, cz),
        "top_center": (cx, cy, lmax[2]),
        "bottom_center": (cx, cy, lmin[2]),
        "min_x": (lmin[0], cy, cz),
        "max_x": (lmax[0], cy, cz),
        "min_y": (cx, lmin[1], cz),
        "max_y": (cx, lmax[1], cz),
        "bottom_left": (lmin[0], cy, lmin[2]),
        "bottom_right": (lmax[0], cy, lmin[2]),
    }
    if anchor not in anchors:
        raise ValueError(
            f"Unsupported anchor '{anchor}'. Supported anchors: {sorted(anchors.keys())}"
        )
    return anchors[anchor]


def _euler_matrix(
    rot_deg: tuple[float, float, float], order: str = "XYZ"
) -> list[list[float]]:
    rx, ry, rz = (math.radians(a) for a in rot_deg)
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    mats = {
        "X": [[1, 0, 0], [0, cx, -sx], [0, sx, cx]],
        "Y": [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]],
        "Z": [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]],
    }
    # Blender intrinsic XYZ Euler composes as Rz @ Ry @ Rx
    res = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    for axis in reversed(order):
        m = mats[axis]
        res = [
            [sum(res[i][k] * m[k][j] for k in range(3)) for j in range(3)]
            for i in range(3)
        ]
    return res


def _mat_vec(
    mat: list[list[float]], vec: tuple[float, float, float]
) -> tuple[float, float, float]:
    return (
        mat[0][0] * vec[0] + mat[0][1] * vec[1] + mat[0][2] * vec[2],
        mat[1][0] * vec[0] + mat[1][1] * vec[1] + mat[1][2] * vec[2],
        mat[2][0] * vec[0] + mat[2][1] * vec[1] + mat[2][2] * vec[2],
    )


def _default_anchors_for_relation(relation: str) -> tuple[str, str]:
    defaults = {
        "on_top_of": ("top_center", "bottom_center"),
        "adjacent_to": ("max_x", "min_x"),
        "attached_to": ("center", "center"),
        "aligned_with": ("origin", "origin"),
        "offset_from": ("origin", "origin"),
        "embedded_in": ("center", "center"),
    }
    return defaults.get(relation, ("origin", "origin"))


def resolve_world_transforms(
    objects: list[dict[str, Any]],
    default_euler_order: str = "XYZ",
) -> dict[str, dict[str, Any]]:
    """Resolve all object transforms deterministically with cycle detection."""
    by_id = {obj["id"]: obj for obj in objects}
    resolved: dict[str, dict[str, Any]] = {}
    visiting: set[str] = set()

    def _resolve(obj_id: str) -> dict[str, Any]:
        if obj_id in resolved:
            return resolved[obj_id]
        if obj_id in visiting:
            raise ValueError(f"Circular relative_placement detected involving '{obj_id}'.")
        obj = by_id[obj_id]
        visiting.add(obj_id)

        if "transform" in obj:
            tr = obj["transform"]
            result = {
                "position": [float(v) for v in tr["position"]],
                "rotation_deg": [float(v) for v in tr["rotation_deg"]],
                "euler_order": tr.get("euler_order", default_euler_order),
                "scale": [float(v) for v in tr.get("scale", [1.0, 1.0, 1.0])],
            }
        elif "relative_placement" in obj:
            rp = obj["relative_placement"]
            ref_id = rp["reference_object_id"]
            if ref_id not in by_id:
                raise ValueError(
                    f"Object '{obj_id}' references missing object '{ref_id}' in relative_placement."
                )
            ref_obj = by_id[ref_id]
            ref_tr = _resolve(ref_id)
            ref_dims = get_box_dimensions(ref_obj)
            obj_dims = get_box_dimensions(obj)

            def_ref_anchor, def_obj_anchor = _default_anchors_for_relation(rp["relation"])
            ref_anchor = rp.get("reference_anchor", def_ref_anchor)
            obj_anchor = rp.get("object_anchor", def_obj_anchor)

            ref_local_pt = local_anchor_point(ref_dims, ref_obj.get("origin"), ref_anchor)
            ref_mat = _euler_matrix(tuple(ref_tr["rotation_deg"]), ref_tr["euler_order"])
            ref_scaled = (
                ref_local_pt[0] * ref_tr["scale"][0],
                ref_local_pt[1] * ref_tr["scale"][1],
                ref_local_pt[2] * ref_tr["scale"][2],
            )
            ref_rot_pt = _mat_vec(ref_mat, ref_scaled)
            ref_world_anchor = (
                ref_tr["position"][0] + ref_rot_pt[0],
                ref_tr["position"][1] + ref_rot_pt[1],
                ref_tr["position"][2] + ref_rot_pt[2],
            )

            rot_deg = [float(v) for v in rp.get("rotation_deg", [0.0, 0.0, 0.0])]
            euler_order = rp.get("euler_order", default_euler_order)
            scale = [float(v) for v in rp.get("scale", [1.0, 1.0, 1.0])]
            obj_local_pt = local_anchor_point(obj_dims, obj.get("origin"), obj_anchor)
            obj_mat = _euler_matrix(tuple(rot_deg), euler_order)
            obj_scaled = (
                obj_local_pt[0] * scale[0],
                obj_local_pt[1] * scale[1],
                obj_local_pt[2] * scale[2],
            )
            obj_rot_pt = _mat_vec(obj_mat, obj_scaled)

            ox, oy, oz = rp.get("offset", [0.0, 0.0, 0.0])
            world_pos = [
                round(ref_world_anchor[0] + float(ox) - obj_rot_pt[0], 6),
                round(ref_world_anchor[1] + float(oy) - obj_rot_pt[1], 6),
                round(ref_world_anchor[2] + float(oz) - obj_rot_pt[2], 6),
            ]
            result = {
                "position": world_pos,
                "rotation_deg": rot_deg,
                "euler_order": euler_order,
                "scale": scale,
            }
        else:
            result = {
                "position": [0.0, 0.0, 0.0],
                "rotation_deg": [0.0, 0.0, 0.0],
                "euler_order": default_euler_order,
                "scale": [1.0, 1.0, 1.0],
            }

        visiting.remove(obj_id)
        resolved[obj_id] = result
        return result

    for obj in objects:
        _resolve(obj["id"])
    return resolved
