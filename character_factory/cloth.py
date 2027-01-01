"""Reusable artist cloth pipeline -- pure Python, no Blender.

This is the Sebastian Lague RPG E06 "Clothes" workflow made
reusable for every garment the factory builds:

    select body faces -> duplicate -> separate garment ->
    Alt+S fatten along normals -> smooth vertices ->
    flatten hem/waist/neck/cuff rings -> extrude rim inward
    to bridge back to the body -> local ease where cloth and
    body intersect (armpit/shoulder/front/back/crotch) ->
    inherited weights with hand-retargeted brim weights ->
    shrink the covered body under the cloth (shape key).

wardrobe.py owns *what* region/ease each outfit piece needs;
this module owns *how cloth is finished* once skin faces are
duplicated. blender_build.py only supplies the actual skin
meshes and turns the returned verts/faces/weights into objects.
No foreign mesh: every garment vertex starts as one of our own
skin vertices, offset along its own normal, then smoothed.
"""

from __future__ import annotations

import math
from statistics import median

from character_factory import wardrobe as wd

# Artist finishing constants (named, reviewable).
SMOOTH_ITERATIONS = 3
SMOOTH_FACTOR = 0.38        # Laplacian relaxation per iteration
BOUNDARY_SMOOTH_FACTOR = 0.10  # openings keep their placement
RIM_BRIDGE_EASE = 0.0015    # rim lands this far off the skin
RING_FLATTEN_TOLERANCE = 0.014  # verts this close to a region
                                # bound belong to its ring
CUFF_FLATTEN_TOLERANCE = 0.035  # limb fraction near the cuff
COVERED_SHRINK = 0.008      # covered body pulled in under cloth
BRIM_HIP_WEIGHT = 1.0       # artist brim tweak: hip 1.0 ...
BRIM_LEG_WEIGHT = 0.25      # ... with leg 0.2-0.3
MAX_CLOTH_EASE = 0.034      # local bumps never balloon cloth

ARTIST_CLOTH_STEPS = (
    "select body faces in garment region",
    "Shift+D duplicate and P separate garment",
    "assign garment material",
    "Alt+S fatten along skin normals by measured ease",
    "smooth duplicated vertices (Laplacian)",
    "flatten hem/waist/neck/cuff rings",
    "extrude rim inward to bridge cloth to body",
    "local ease at armpit/shoulder/front/back/crotch",
    "inherit body weights; retarget brim weights",
    "shrink covered body under cloth (shape key)",
)


def _sub(a, b):
    return tuple(a[i] - b[i] for i in range(3))


def _add(a, b):
    return tuple(a[i] + b[i] for i in range(3))


def _scale(a, k):
    return tuple(v * k for v in a)


def _dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def _length(a):
    return math.sqrt(_dot(a, a))


def _unit(a):
    n = _length(a)
    return _scale(a, 1.0 / n) if n > 1e-12 else (0.0, 0.0, 0.0)


def _gauss(x, centre, sigma):
    return math.exp(-0.5 * ((x - centre) / max(1e-9, sigma)) ** 2)


def adjacency(vertices, faces):
    """Undirected vertex neighbours from garment faces."""
    neighbours = [set() for _ in vertices]
    for face in faces:
        for i, a in enumerate(face):
            b = face[(i + 1) % len(face)]
            if a != b:
                neighbours[a].add(b)
                neighbours[b].add(a)
    return [sorted(n) for n in neighbours]


def curvature_energy(vertices, faces) -> float:
    """Sum of squared distance to neighbour centroid.

    A hard offset copy of skin keeps the body's ring-to-ring
    kinks; artist vertex smoothing must reduce this number.
    """
    total = 0.0
    for i, neighbours in enumerate(adjacency(vertices, faces)):
        if len(neighbours) < 2:
            continue
        centre = tuple(
            sum(vertices[j][k] for j in neighbours)
            / len(neighbours) for k in range(3))
        total += _dot(_sub(vertices[i], centre),
                      _sub(vertices[i], centre))
    return total


def laplacian_smooth(vertices, faces, iterations=SMOOTH_ITERATIONS,
                     factor=SMOOTH_FACTOR, pinned=(),
                     pinned_factor=BOUNDARY_SMOOTH_FACTOR):
    """Relax duplicated vertices over garment adjacency.

    Interior cloth vertices move toward their neighbour centroid
    (the artist's Smooth Vertices); boundary/opening vertices are
    only lightly relaxed so neckline/hem/cuff placement survives.
    """
    verts = [tuple(v) for v in vertices]
    neighbours = adjacency(verts, faces)
    pinned = set(pinned)
    for _ in range(max(0, iterations)):
        relaxed = []
        for i, point in enumerate(verts):
            if not neighbours[i]:
                relaxed.append(point)
                continue
            centre = tuple(
                sum(verts[j][k] for j in neighbours[i])
                / len(neighbours[i]) for k in range(3))
            step = pinned_factor if i in pinned else factor
            relaxed.append(_add(
                point, _scale(_sub(centre, point), step)))
        verts = relaxed
    return verts


def boundary_edges(faces):
    """Directed edges used by exactly one face (open cloth rim)."""
    counts = {}
    directed = {}
    for face in faces:
        for i, a in enumerate(face):
            b = face[(i + 1) % len(face)]
            key = tuple(sorted((a, b)))
            counts[key] = counts.get(key, 0) + 1
            directed[key] = (a, b)
    return [directed[key] for key, count in counts.items()
            if count == 1]


def boundary_vertices(faces):
    verts = set()
    for a, b in boundary_edges(faces):
        verts.add(a)
        verts.add(b)
    return verts


def boundary_components(faces):
    """Connected components of the boundary graph (rim loops)."""
    neighbours = {}
    for a, b in boundary_edges(faces):
        neighbours.setdefault(a, set()).add(b)
        neighbours.setdefault(b, set()).add(a)
    components, seen = [], set()
    for start in sorted(neighbours):
        if start in seen:
            continue
        stack, component = [start], []
        while stack:
            vert = stack.pop()
            if vert in seen:
                continue
            seen.add(vert)
            component.append(vert)
            stack.extend(sorted(neighbours[vert] - seen))
        components.append(tuple(sorted(component)))
    return tuple(components)


def cloth_ease_at(piece, source, point, m) -> float:
    """Alt+S ease for one duplicated vertex, with local fixes.

    Base ease comes from the wardrobe extraction contract. The
    bumps are the artist's manual intersection fixes: extra room
    only where cloth fights the body (armpit/shoulder slope,
    front/back shoulder, crotch), plus silhouette shaping the
    board reference needs (relaxed waist, shaped inner-tee chest)
    instead of a uniform offset that preserves every skin pinch.
    """
    base = wd.extraction_ease_at(piece, source, point)
    x, y, z = point
    name, segment = piece["name"], source["segment"]
    bump = 0.0
    if segment == "torso":
        # Relaxed waist: cloth bridges chest->hip instead of
        # copying the child's narrow waist as a pinched coat.
        waist_amount = (0.007 if name.startswith("OuterPanel")
                        else 0.005 if name == "Tee" else 0.002)
        bump += waist_amount * _gauss(z, m.z_waist, 0.052)
        # Shaped chest front (inner tee must not read as a slab).
        if y < 0:
            chest_amount = 0.003 if name == "Tee" else 0.002
            bump += chest_amount * _gauss(z, m.z_chest, 0.060)
        # Armpit/shoulder: side torso near shoulder height gets
        # room where sleeve and panel overlap in relaxed pose.
        side = min(1.0, abs(x) / max(1e-9, m.shoulder_width * 0.42))
        bump += 0.005 * side * _gauss(z, m.z_shoulder, 0.042)
        # Front/back shoulder slope intersections.
        if abs(y) > m.chest_depth * 0.32:
            bump += 0.003 * _gauss(
                z, (m.z_shoulder + m.z_neck_base) / 2, 0.045)
        # Crotch: pelvis cloth needs room at the centre fork.
        if name == "Bottom":
            centre = 1.0 - min(
                1.0, abs(x) / max(1e-9, m.hip_width * 0.28))
            bump += 0.006 * centre * _gauss(
                z, m.pelvis_bottom_z + 0.025, 0.045)
    elif segment in ("upper", "fore"):
        frac = wd.limb_frac(point, source["region"])
        if segment == "upper" and frac < 0.20:
            # Deltoid/armpit cap: no shoulder-pad lump, just ease.
            bump += 0.005 * (1.0 - frac / 0.20)
        if (segment == "upper" and frac > 0.86) or (
                segment == "fore" and frac < 0.14):
            bump += 0.004  # elbow bend room
    elif segment in ("thigh", "shin"):
        frac = wd.limb_frac(point, source["region"])
        if segment == "thigh" and frac < 0.16:
            bump += 0.005 * (1.0 - frac / 0.16)  # crotch/hip fork
    return min(MAX_CLOTH_EASE, base + bump)


def _ring_group(record):
    """Flattenable ring a boundary vertex belongs to, or None.

    Torso hem/neck/waist rings are level in Z (artist S,Z);
    sleeve/pants cuffs are level along the limb axis. Front
    opening and seam edges are long vertical rims: they extrude
    inward but are never flattened into a ring.
    """
    region = record["region"]
    if region["kind"] == "torso":
        if record["skin_point"][2] <= (
                region["z_min"] + RING_FLATTEN_TOLERANCE):
            return "lower_ring"
        if record["skin_point"][2] >= (
                region["z_max"] - RING_FLATTEN_TOLERANCE):
            return "upper_ring"
        return None
    if record["frac"] >= (
            region["frac_max"] - CUFF_FLATTEN_TOLERANCE):
        return "cuff_ring"
    return None


def _flatten_rings(vertices, records, boundary):
    """Flatten ring-like boundary groups; return group counts."""
    verts = [tuple(v) for v in vertices]
    groups = {}
    for i in boundary:
        group = _ring_group(records[i])
        if group:
            groups.setdefault(group, []).append(i)
    counts = {}
    for group, indices in groups.items():
        if len(indices) < 3:
            continue
        counts[group] = len(indices)
        if group in ("lower_ring", "upper_ring"):
            level = median(verts[i][2] for i in indices)
            for i in indices:
                verts[i] = (verts[i][0], verts[i][1], level)
        else:  # cuff ring: level along its limb axis
            # All cuff verts share one source segment in practice;
            # use the first record's axis for the whole ring.
            region = records[indices[0]]["region"]
            a, b = region["a"], region["b"]
            axis = _unit(_sub(b, a))
            level = median(_dot(_sub(verts[i], a), axis)
                           for i in indices)
            for i in indices:
                axial = _dot(_sub(verts[i], a), axis)
                verts[i] = _add(
                    verts[i], _scale(axis, level - axial))
    return verts, counts


def _brim_weights(piece, record, group):
    """Hand-retargeted rim weights (artist brim tweak).

    Bottom brims follow the pelvis: hips 1.0 with leg 0.25, so
    the waistband/hem does not tear away with one thigh. Other
    rims anchor to the body part the opening sits on. Non-ring
    rims (front opening/seam) keep inherited skin weights.
    """
    name = piece["name"]
    side = name.rsplit(".", 1)[-1] if "." in name else None
    if name == "Bottom" and group == "upper_ring":
        return {"hips": BRIM_HIP_WEIGHT,
                "thigh.L": BRIM_LEG_WEIGHT,
                "thigh.R": BRIM_LEG_WEIGHT}
    if name.startswith("BottomLeg") and group == "cuff_ring":
        return {"hips": BRIM_HIP_WEIGHT,
                f"thigh.{side}": BRIM_LEG_WEIGHT}
    if name == "Bottom":
        return {"hips": BRIM_HIP_WEIGHT}
    if group == "lower_ring":
        return {"hips": BRIM_HIP_WEIGHT, "spine": BRIM_LEG_WEIGHT}
    if group == "upper_ring":
        return {"neck": 0.75, "chest": BRIM_LEG_WEIGHT}
    return dict(record["weights"])


def build_cloth_piece(piece, skin_meshes, m,
                      smooth_iterations=SMOOTH_ITERATIONS):
    """Duplicate skin faces and finish them as cloth.

    skin_meshes: {object_name: {vertices, normals, faces,
    weights}} in world space. Returns verts/faces/weights plus
    per-source-vertex records and finishing stats. Raises on an
    empty selection: no silent loft fallback, ever.
    """
    records, faces = [], []
    for source in piece["sources"]:
        skin = skin_meshes.get(source["object"])
        if skin is None:
            raise RuntimeError(
                f"cloth source {source['object']} missing for "
                f"{piece['name']}")
        remap = {}

        def duplicated(index, source=source, skin=skin,
                       remap=remap):
            if index not in remap:
                point = tuple(skin["vertices"][index])
                normal = tuple(skin["normals"][index])
                if _length(normal) <= 1e-9:
                    normal = (point[0], point[1], 0.0)
                ease = cloth_ease_at(piece, source, point, m)
                remap[index] = len(records)
                records.append({
                    "source_object": source["object"],
                    "source_index": index,
                    "segment": source["segment"],
                    "region": source["region"],
                    "skin_point": point,
                    "normal": _unit(normal),
                    "ease": ease,
                    "fattened": wd.offset_along_normal(
                        point, normal, ease),
                    "weights": dict(skin["weights"][index]),
                    "frac": (wd.limb_frac(point, source["region"])
                             if source["region"]["kind"] == "limb"
                             else None),
                })
            return remap[index]

        for face in skin["faces"]:
            centre = tuple(
                sum(skin["vertices"][i][k] for i in face)
                / len(face) for k in range(3))
            if wd.face_centroid_in_region(centre, source["region"]):
                faces.append(tuple(duplicated(i) for i in face))
    if not faces:
        raise RuntimeError(
            f"cloth selected no skin faces for {piece['name']} "
            "-- region/topology mismatch")

    fattened = [r["fattened"] for r in records]
    boundary = boundary_vertices(faces)
    curvature_before = curvature_energy(fattened, faces)
    smoothed = laplacian_smooth(
        fattened, faces, iterations=smooth_iterations,
        pinned=boundary)
    curvature_after = curvature_energy(smoothed, faces)
    for record, point in zip(records, smoothed):
        record["smoothed"] = point
    verts, flattened = _flatten_rings(smoothed, records, boundary)
    for record, point in zip(records, verts):
        record["final"] = point

    # Extrude every open rim inward: rim vertex bridges back to
    # (almost) the skin point it was duplicated from, flattened
    # with its ring. This is the artist's extrude + scale-in.
    rim_index = {}
    weights = [dict(r["weights"]) for r in records]
    rim_faces = []
    for i in sorted(boundary):
        record = records[i]
        bridge = wd.offset_along_normal(
            record["skin_point"], record["normal"],
            RIM_BRIDGE_EASE)
        group = _ring_group(record)
        if group in flattened:
            if group in ("lower_ring", "upper_ring"):
                bridge = (bridge[0], bridge[1], verts[i][2])
            elif group == "cuff_ring":
                region = record["region"]
                axis = _unit(_sub(region["b"], region["a"]))
                axial = _dot(_sub(bridge, region["a"]), axis)
                level = _dot(_sub(verts[i], region["a"]), axis)
                bridge = _add(bridge,
                              _scale(axis, level - axial))
        rim_index[i] = len(verts)
        verts.append(bridge)
        weights.append(_brim_weights(piece, record, group))
    for a, b in boundary_edges(faces):
        rim_faces.append((a, rim_index[a], rim_index[b], b))

    eases = [r["ease"] for r in records]
    return {
        "name": piece["name"],
        "vertices": verts,
        "faces": faces + rim_faces,
        "weights": weights,
        "records": records,
        "stats": {
            "source_faces": len(faces),
            "source_verts": len(records),
            "rim_verts": len(rim_index),
            "rim_faces": len(rim_faces),
            "boundary_components": len(boundary_components(faces)),
            "flattened_rings": flattened,
            "smooth_iterations": smooth_iterations,
            "curvature_before": curvature_before,
            "curvature_after": curvature_after,
            "ease_min_m": min(eases),
            "ease_max_m": max(eases),
            "ease_mean_m": sum(eases) / len(eases),
            "sources": [s["object"] for s in piece["sources"]],
        },
    }


def shrink_covered_points(points, normals, covered_indices,
                          amount=COVERED_SHRINK):
    """Shape-key positions: covered body pulled in under cloth.

    Only covered vertices move, inward along their skin normal
    (toward the body axis if a normal is degenerate); exposed
    skin is returned unchanged so openings still show real body.
    """
    covered = set(covered_indices)
    out = []
    for i, point in enumerate(points):
        point = tuple(point)
        if i not in covered:
            out.append(point)
            continue
        normal = _unit(tuple(normals[i])) if normals else (0, 0, 0)
        if _length(normal) <= 1e-9:
            out.append((point[0] * 0.92, point[1] * 0.92,
                        point[2]))
        else:
            out.append(_add(point, _scale(normal, -amount)))
    return out


def cloth_audit(m) -> dict:
    """Numeric proof of the reusable cloth contract for a body."""
    top, bottom = wd.top_spec(m), wd.bottom_spec(m)
    outer = top.outer
    plan = wd.garment_extraction_plan(m)
    # Local intersection ease must exceed base ease at the spots
    # the artist fixes by hand.
    tee_piece = next(p for p in plan if p["name"] == "Tee")
    tee_source = tee_piece["sources"][0]
    waist_point = (m.waist_width / 2, 0.0, m.z_waist)
    shoulder_point = (m.shoulder_width * 0.42, 0.0, m.z_shoulder)
    audit = {
        "method": " -> ".join(ARTIST_CLOTH_STEPS),
        "steps": ARTIST_CLOTH_STEPS,
        "piece_names": tuple(p["name"] for p in plan),
        "smooth_iterations": SMOOTH_ITERATIONS,
        "smooth_factor": SMOOTH_FACTOR,
        "rim_bridge_ease_m": RIM_BRIDGE_EASE,
        "covered_shrink_m": COVERED_SHRINK,
        "brim_hip_weight": BRIM_HIP_WEIGHT,
        "brim_leg_weight": BRIM_LEG_WEIGHT,
        "waist_ease_bump_m": (
            cloth_ease_at(tee_piece, tee_source, waist_point, m)
            - wd.extraction_ease_at(
                tee_piece, tee_source, waist_point)),
        "shoulder_ease_bump_m": (
            cloth_ease_at(tee_piece, tee_source, shoulder_point, m)
            - wd.extraction_ease_at(
                tee_piece, tee_source, shoulder_point)),
        "outer_hem_above_hip_m": (
            outer.hem_z - m.z_hip if outer else None),
        "inner_hem_above_outer_m": (
            top.inner.hem_z - outer.hem_z if outer else None),
        "hood_half_width_ratio": (
            outer.hood_half_width / m.head_width
            if outer and outer.hood_half_width else 0.0),
        "hood_height_ratio": (
            outer.hood_height / m.head_height
            if outer and outer.hood_height else 0.0),
        "opening_max_factor": (
            max(outer.opening_half_widths)
            / (m.chest_width / 2) if outer else 0.0),
        "bottom_style": bottom.style,
    }
    return audit
