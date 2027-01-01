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
from character_factory.measurements import cloth_smooth_iterations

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
    "sew torso+sleeves / pelvis+legs into one mesh per layer",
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
    if region["kind"] not in ("torso", "limb"):
        return None  # seam bridge verts are never a rim ring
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
    # Connected layers merge pieces: the record knows which
    # piece its rim belongs to (cuff vs waist vs neckline).
    name = record.get("piece_name") or piece["name"]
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


def _build_cloth_piece_raw(piece, skin_meshes, m,
                           smooth_iterations=SMOOTH_ITERATIONS):
    """Duplicate + fatten + smooth + flatten, BEFORE rim/seams.

    Connected layers (build_connected_cloth) merge raw pieces,
    cut armhole/leghole openings, bridge the seams, and only
    then extrude the remaining open rims inward -- a rim flap
    across an armhole would block the sleeve it should join.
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
                    "piece_name": piece["name"],
                    "piece_ease": piece["ease"],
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
            if _face_selected(face, centre, source, skin):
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
    eases = [r["ease"] for r in records]
    return {
        "name": piece["name"],
        "vertices": verts,
        "faces": faces,
        "weights": [dict(r["weights"]) for r in records],
        "records": records,
        "_flattened": flattened,
        "stats": {
            "source_faces": len(faces),
            "source_verts": len(records),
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


def _add_rim_bridges(result):
    """Extrude every remaining open rim inward to the skin.

    Rim vertex bridges back to (almost) the skin point it was
    duplicated from, flattened with its ring: the artist's
    extrude + scale-in. Seam-bridged openings (armhole/leghole)
    are no longer boundary, so they get no flap. Mutates and
    returns result; records stay aligned with source verts.
    """
    verts = result["vertices"]
    faces = result["faces"]
    records = result["records"]
    flattened = result.get("_flattened", {})
    boundary = boundary_vertices(faces)
    rim_index = {}
    weights = result["weights"]
    rim_faces = []
    for i in sorted(boundary):
        if i >= len(records):
            continue  # bridge vert on a rim: no skin point
        record = records[i]
        if record["segment"] == "seam":
            continue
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
        weights.append(_brim_weights(result, record, group))
    for a, b in boundary_edges(faces):
        if a in rim_index and b in rim_index:
            rim_faces.append((a, rim_index[a], rim_index[b], b))
    result["faces"] = faces + rim_faces
    result["stats"]["rim_verts"] = len(rim_index)
    result["stats"]["rim_faces"] = len(rim_faces)
    return result


def build_cloth_piece(piece, skin_meshes, m,
                      smooth_iterations=SMOOTH_ITERATIONS):
    """Duplicate skin faces and finish them as cloth.

    skin_meshes: {object_name: {vertices, normals, faces,
    weights}} in world space. Returns verts/faces/weights plus
    per-source-vertex records and finishing stats. Raises on an
    empty selection: no silent loft fallback, ever.
    """
    return _add_rim_bridges(_build_cloth_piece_raw(
        piece, skin_meshes, m,
        smooth_iterations=smooth_iterations))


# ---------------------------------------------------------------------------
# v13 connected cloth: one sewn mesh per layer
# ---------------------------------------------------------------------------
# Bruk: "the arm is not smoothly connected, so when we make the
# cloth the arm part of the cloth is also separate which make
# the cloth separate not natural". Correct: v12 extracted torso
# and sleeve as separate objects overlapping at the shoulder --
# no armhole, no seam, a visible step where tubes intersect.
# A shirt is ONE mesh: cut the armhole in the torso cloth,
# remove the sleeve cap fan, bridge armhole loop -> sleeve cap
# ring with a quad strip (two interpolated rings so ease and
# weights taper chest/clavicle -> upper arm), smooth across the
# seam. Same for pants: leghole in the pelvis cloth bridged to
# the thigh cap ring, weights hips -> thigh. Outer panels weld
# at the back-centre skin verts they share. Inspect-garments
# then shows one shirt / one pants object per layer.

SEAM_BRIDGE_RINGS = 3
SEAM_BULGE_M = 0.0075     # bridge rings bow out: no pinch crease
SEAM_SIDE_BOW_M = 0.004    # armhole bridge bows toward sleeve
SEAM_SMOOTH_ITERATIONS = 6
# v14 (Bruk screenshot): the v13 armhole ellipse was cut too
# large/high and seam smoothing pulled the bridge inside the
# torso slope -- a notch/hole at the top of the sleeve join
# with the inner tee showing through. Cut smaller/lower so
# torso cloth overlaps the shoulder, bow bridge rings out to
# a target radius, and project back out after smoothing.
ARMHOLE_CENTRE_DROP = 0.54   # x deltoid below shoulder joint
ARMHOLE_RY_FACTOR = 0.88     # x (deltoid + torso ease)
ARMHOLE_RZ_FACTOR = 0.85
LEGHOLE_RADIUS_FACTOR = 0.94  # x (thigh radius + leg ease)
CROTCH_KEEP_FRACTION = 0.12   # x hip width: crotch strip kept
# Cap-fan centre detection. The centre vert sits exactly on
# the joint in float64 measurements, but real skin verts are
# Blender float32 read through matrix_world, so an exact
# (<1e-6) match is fragile. 2.5mm is still an order of
# magnitude below the nearest ring vert (limb radius >= ~20mm
# even on a child), so centre vs ring stays unambiguous.
CAP_CENTRE_TOLERANCE_M = 0.0025
# A seam loop's centre must land this close to its joint/
# centre target, or it is some other rim (cuff/hem/neckline)
# and bridging to it would sew the wrong opening. Measured
# worst legit loop-centre distance across presets/bodies is
# ~0.053m (low-detail armhole); cuff/hem loops are >0.15m.
SEAM_LOOP_MAX_DIST_BASE_M = 0.065
SEAM_LOOP_MAX_DIST_RADIUS_FACTOR = 0.5


def connected_components(vertices, faces):
    """Face-connected components (shared-vertex adjacency)."""
    vert_faces = [[] for _ in vertices]
    for fi, face in enumerate(faces):
        for vi in face:
            if 0 <= vi < len(vert_faces):
                vert_faces[vi].append(fi)
    seen, components = set(), []
    for start in range(len(faces)):
        if start in seen:
            continue
        stack, component = [start], []
        while stack:
            fi = stack.pop()
            if fi in seen:
                continue
            seen.add(fi)
            component.append(fi)
            for vi in faces[fi]:
                stack.extend(vert_faces[vi])
        components.append(tuple(component))
    return components


def ordered_boundary_loops(faces):
    """Boundary loops as ordered vertex cycles.

    Directed boundary edges follow face winding, so following
    start->end walks each rim in order (neckline, hem, cuff,
    armhole, leghole) instead of an unordered vertex set.
    """
    outgoing = {}
    for a, b in boundary_edges(faces):
        outgoing.setdefault(a, []).append(b)
    unused = {(a, b) for a, ends in outgoing.items() for b in ends}
    loops = []
    while unused:
        a, b = sorted(unused)[0]
        loop = [a]
        while True:
            unused.discard((a, b))
            if b == loop[0]:
                break
            loop.append(b)
            nxt = [c for c in outgoing.get(b, ())
                   if (b, c) in unused]
            if not nxt:
                break
            a, b = b, nxt[0]
        if len(loop) >= 3:
            loops.append(tuple(loop))
    return loops


def _split_pinch_vertices(vertices, faces, weights, records):
    """Split non-manifold pinch vertices into per-sector copies.

    Where two legholes nearly touch at the crotch (or an
    armhole grazes the neckline), kept faces around one vertex
    form two fans separated by cut gaps; the boundary loops
    then share that vertex and read as one figure-eight.
    Splitting the vertex per face fan -- what Blender's
    Rip/Separate does by hand -- makes each hole its own loop
    so it can be bridged to its own limb ring.
    """
    verts = [tuple(v) for v in vertices]
    weights = [dict(w) for w in weights]
    records = [dict(r) for r in records]
    faces = [tuple(f) for f in faces]
    splits = 0
    # Only boundary vertices can pinch two rim loops together;
    # interior verts are manifold by construction here.
    incident_map = {}
    for fi, face in enumerate(faces):
        for vi in face:
            incident_map.setdefault(vi, []).append(fi)
    for vi in sorted(boundary_vertices(faces)):
        incident = incident_map.get(vi, [])
        if len(incident) < 2:
            continue
        # Face fans: incident faces linked by an edge through vi.
        neighbours = {fi: set() for fi in incident}
        for i, fi in enumerate(incident):
            for fj in incident[i + 1:]:
                shared = set(faces[fi]) & set(faces[fj])
                if vi in shared and len(shared) >= 2:
                    neighbours[fi].add(fj)
                    neighbours[fj].add(fi)
        groups, seen = [], set()
        for fi in incident:
            if fi in seen:
                continue
            stack, group = [fi], []
            while stack:
                cur = stack.pop()
                if cur in seen:
                    continue
                seen.add(cur)
                group.append(cur)
                stack.extend(neighbours[cur] - seen)
            groups.append(group)
        if len(groups) < 2:
            continue
        # Trial split, kept only if it actually separates
        # boundary loops. A vertex where a hole merely grazes
        # an existing rim can read as two fans yet already
        # traverse as two loops; splitting there merges them
        # into one unsewable loop (adult low-detail armhole).
        loops_before = len(ordered_boundary_loops(faces))
        trial_faces = list(faces)
        trial_verts = list(verts)
        for group in groups[1:]:
            new_index = len(trial_verts)
            trial_verts.append(verts[vi])
            for fi in group:
                trial_faces[fi] = tuple(
                    new_index if v == vi else v
                    for v in trial_faces[fi])
        if len(ordered_boundary_loops(trial_faces)) \
                <= loops_before:
            continue
        for group in groups[1:]:
            new_index = len(verts)
            verts.append(verts[vi])
            weights.append(dict(weights[vi]))
            records.append(dict(records[vi]))
            splits += 1
            for fi in group:
                faces[fi] = tuple(
                    new_index if v == vi else v
                    for v in faces[fi])
    return verts, faces, weights, records, splits


def _blend_weights(a, b, t):
    merged = {k: a.get(k, 0.0) * (1 - t) + b.get(k, 0.0) * t
              for k in set(a) | set(b)}
    total = sum(merged.values()) or 1.0
    return {k: w / total for k, w in merged.items() if w > 0.005}


def _weight_step(a, b):
    return 0.5 * sum(abs(a.get(k, 0.0) - b.get(k, 0.0))
                     for k in set(a) | set(b))


def _axis_basis(axis):
    axis = _unit(axis)
    helper = (0.0, 1.0, 0.0) if abs(axis[1]) <= 0.9 \
        else (1.0, 0.0, 0.0)
    u = _unit((axis[1] * helper[2] - axis[2] * helper[1],
               axis[2] * helper[0] - axis[0] * helper[2],
               axis[0] * helper[1] - axis[1] * helper[0]))
    v = (axis[1] * u[2] - axis[2] * u[1],
         axis[2] * u[0] - axis[0] * u[2],
         axis[0] * u[1] - axis[1] * u[0])
    return axis, u, v


def _align_loop(loop, vertices, centre, axis, reference):
    """Rotate/reverse a seam loop to a common angular start.

    Both loops start at the vertex nearest the reference
    direction (top of the armhole, front of the leghole) and
    wind the same way around the limb axis, so bridge quads
    connect corresponding points instead of twisting.
    """
    axis, u, v = _axis_basis(axis)

    def angle(point):
        rel = _sub(point, centre)
        return math.atan2(_dot(rel, v), _dot(rel, u))

    angles = [angle(vertices[i]) for i in loop]
    total = 0.0
    for a, b in zip(angles, angles[1:] + angles[:1]):
        delta = (b - a + math.pi) % (2 * math.pi) - math.pi
        total += delta
    loop = list(loop)
    if total < 0:
        loop = [loop[0]] + list(reversed(loop[1:]))
        angles = [angle(vertices[i]) for i in loop]
    ref = math.atan2(_dot(reference, v), _dot(reference, u))
    start = min(
        range(len(loop)),
        key=lambda i: abs((angles[i] - ref + math.pi)
                          % (2 * math.pi) - math.pi))
    return tuple(loop[start:] + loop[:start])


def _resample_loop(loop, vertices, weights, count):
    """Arc-length resample a closed loop to `count` samples."""
    points = [vertices[i] for i in loop]
    loop_weights = [weights[i] for i in loop]
    lengths = [_length(_sub(points[(i + 1) % len(points)],
                             points[i]))
               for i in range(len(points))]
    total = sum(lengths) or 1.0
    out_points, out_weights = [], []
    seg, seg_start = 0, 0.0
    for k in range(count):
        target = total * k / count
        while seg < len(points) - 1 and \
                seg_start + lengths[seg] < target:
            seg_start += lengths[seg]
            seg += 1
        span = lengths[seg] or 1.0
        t = max(0.0, min(1.0, (target - seg_start) / span))
        a, b = points[seg], points[(seg + 1) % len(points)]
        out_points.append(tuple(
            a[i] + (b[i] - a[i]) * t for i in range(3)))
        out_weights.append(_blend_weights(
            loop_weights[seg],
            loop_weights[(seg + 1) % len(points)], t))
    return out_points, out_weights


def _bridge_strip(loop_a, loop_b):
    """Quad strip between two loops (tris where counts differ).

    Walks both loops by cumulative fraction -- Blender's
    Bridge Edge Loops -- so a 32-vert armhole joins a 20-vert
    sleeve ring without a fan or a twist.
    """
    n, m = len(loop_a), len(loop_b)
    faces, i, j = [], 0, 0
    while i < n or j < m:
        fi = (i + 1) / n if i < n else 2.0
        fj = (j + 1) / m if j < m else 2.0
        a, a_next = loop_a[i % n], loop_a[(i + 1) % n]
        b, b_next = loop_b[j % m], loop_b[(j + 1) % m]
        if abs(fi - fj) < 1e-9:
            faces.append((a, a_next, b_next, b))
            i += 1
            j += 1
        elif fi < fj:
            faces.append((a, a_next, b))
            i += 1
        else:
            faces.append((a, b_next, b))
            j += 1
    return faces


def _face_piece(face, records):
    names = [records[i].get("piece_name") for i in face]
    return max(set(names), key=names.count)


def _seam_geometry(seam, m):
    """Centre/axis/reference/joint for an armhole or leghole."""
    sign = 1 if seam["side"] == "L" else -1

    def mirror(point):
        return (sign * point[0], point[1], point[2])

    if seam["kind"] == "armhole":
        joint = mirror(m.joint_shoulder)
        axis = _sub(mirror(m.joint_elbow), joint)
        deltoid = m.upper_arm_radius * wd.DELTOID_RADIUS_RATIO
        centre = (joint[0], 0.0,
                  m.z_shoulder - ARMHOLE_CENTRE_DROP * deltoid)
        return {"sign": sign, "joint": joint, "axis": axis,
                "centre": centre, "reference": (0.0, 0.0, 1.0),
                "radius": deltoid}
    if seam["kind"] == "elbow":
        joint = mirror(m.joint_elbow)
        return {"sign": sign, "joint": joint,
                "axis": _sub(mirror(m.joint_wrist), joint),
                "centre": joint, "reference": (0.0, 0.0, 1.0),
                "radius": m.elbow_radius}
    if seam["kind"] == "knee":
        joint = mirror(m.joint_knee)
        return {"sign": sign, "joint": joint,
                "axis": _sub(mirror(m.joint_ankle), joint),
                "centre": joint, "reference": (0.0, -1.0, 0.0),
                "radius": m.knee_radius}
    joint = mirror(m.joint_hip)
    return {"sign": sign, "joint": joint,
            "axis": _sub(mirror(m.joint_knee), joint),
            "centre": joint, "reference": (0.0, -1.0, 0.0),
            "radius": m.thigh_radius}


def _is_cap_points(points, joint):
    """True for cap-fan triangle points at `joint`, by geometry.

    One vertex is the cap centre (on the joint, within
    CAP_CENTRE_TOLERANCE_M -- float32 Blender coords, not an
    exact float64 match) and the other two are ring verts a
    limb-radius away. A tube side quad/triangle near the joint
    has no centre vert, so it never matches.
    """
    if len(points) != 3:
        return False
    dists = sorted(_length(_sub(p, joint)) for p in points)
    return (dists[0] <= CAP_CENTRE_TOLERANCE_M
            and dists[1] > 4 * CAP_CENTRE_TOLERANCE_M)


def _is_cap_face(face, records, joint):
    return _is_cap_points(
        [records[i]["skin_point"] for i in face], joint)


def _face_selected(face, centre, source, skin):
    """Artist face selection, robust to Blender float32 skin.

    Normally wardrobe.face_centroid_in_region. But a limb cap
    fan's centroid sits EXACTLY on the region frac bound (0
    at the joint, 1 at the far joint), and real skin verts
    are float32 read through matrix_world while bounds are
    float64 measurements: rounding pushed the shin cap
    centroid to frac -2.8e-9, outside the predicate's 1e-9
    tolerance, so the cap was never selected in Blender
    (wheelchair_man Bottom knee.L: cut torso=20 cap=0) while
    float64 synthetic skin passed. A cap fan at a bound joint
    is therefore selected by geometry, not centroid frac.
    Caps beyond a cuff/hem bound (frac_max < 1) stay out.
    """
    region = source["region"]
    if wd.face_centroid_in_region(centre, region):
        return True
    if region["kind"] != "limb" or len(face) != 3:
        return False
    points = [skin["vertices"][i] for i in face]
    if region["frac_min"] <= 0.001 and _is_cap_points(
            points, region["a"]):
        return True
    if region["frac_max"] >= 0.999 and _is_cap_points(
            points, region["b"]):
        return True
    return False


def _cut_seam_opening(faces, vertices, records, seam, geo, m,
                      torso_ease):
    """Cut torso opening + limb cap fan; return kept/cut counts."""
    kept, cut_torso, cut_cap = [], 0, 0
    sign = geo["sign"]
    if seam["kind"] in ("elbow", "knee"):
        # Segment junction inside one limb piece (upper arm ->
        # forearm, thigh -> shin were separate tubes with cap
        # fans meeting at the joint): remove both cap fans so
        # the two rings can be bridged into one tube.
        for face in faces:
            if _face_piece(face, records) == seam["torso_piece"]:
                segments = {records[i]["segment"] for i in face}
                if segments & {seam["segment_a"],
                               seam["segment_b"]} and \
                        _is_cap_face(face, records, geo["joint"]):
                    if seam["segment_a"] in segments:
                        cut_torso += 1
                    else:
                        cut_cap += 1
                    continue
            kept.append(face)
        return kept, cut_torso, cut_cap
    # Faces touching a pre-existing boundary vertex
    # (neckline, front opening, hem, waist) are never cut: at
    # low detail the armhole ellipse reaches the shoulder
    # slope / front-top corner, and cutting through merges
    # the armhole loop into the garment's outer boundary loop
    # (one figure-eight, no sewable loop). Leaving that row
    # is the shoulder-seam strip an artist's armhole also
    # stops below.
    boundary = boundary_vertices(faces)
    for face in faces:
        piece = _face_piece(face, records)
        centre = tuple(
            sum(vertices[i][k] for i in face) / len(face)
            for k in range(3))
        if piece == seam["torso_piece"] and not any(
                vi in boundary for vi in face):
            if seam["kind"] == "armhole":
                ry = (geo["radius"] + torso_ease) \
                    * ARMHOLE_RY_FACTOR
                rz = (geo["radius"] + torso_ease) \
                    * ARMHOLE_RZ_FACTOR
                inside = (
                    centre[0] * sign
                    > 0.30 * m.shoulder_width / 2
                    and (centre[1] / ry) ** 2
                    + ((centre[2] - geo["centre"][2]) / rz) ** 2
                    < 1.0)
            else:
                radius = (geo["radius"] + wd.LEG_EASE) \
                    * LEGHOLE_RADIUS_FACTOR
                inside = (
                    abs(centre[0])
                    > max(0.008, CROTCH_KEEP_FRACTION
                          * m.hip_width)
                    and centre[2]
                    < m.z_hip - 0.1 * m.thigh_radius
                    and ((centre[0] - geo["joint"][0]) / radius) ** 2
                    + (centre[1] / radius) ** 2 < 1.0)
            if inside:
                cut_torso += 1
                continue
        if piece == seam["limb_piece"]:
            # Sleeve/thigh cap fan: triangles on the joint
            # centre vertex. Removing them opens the tube ring
            # the bridge sews to (cap dome becomes seam slope).
            if _is_cap_face(face, records, geo["joint"]):
                cut_cap += 1
                continue
        kept.append(face)
    return kept, cut_torso, cut_cap


def _pick_seam_loop(loops, vertices, records, piece, target,
                    segment=None, max_dist=None):
    """Boundary loop belonging to `piece`, nearest `target`.

    With max_dist, the nearest loop must actually be at the
    seam: if the cap fan was neither cut nor absent (tube
    still closed at the joint), the nearest loop is the
    cuff/hem and bridging to it would sew the wrong opening
    -- fail loudly instead.
    """
    best, best_dist = None, None
    for loop in loops:
        names = [records[i].get("piece_name") for i in loop]
        if max(set(names), key=names.count) != piece:
            continue
        if segment is not None:
            segments = [records[i]["segment"] for i in loop]
            if max(set(segments),
                   key=segments.count) != segment:
                continue
        centre = tuple(
            sum(vertices[i][k] for i in loop) / len(loop)
            for k in range(3))
        dist = _length(_sub(centre, target))
        if best_dist is None or dist < best_dist:
            best, best_dist = loop, dist
    if best is None:
        raise RuntimeError(
            f"connected cloth: no seam loop for {piece}")
    if max_dist is not None and best_dist > max_dist:
        raise RuntimeError(
            f"connected cloth: seam loop for {piece}"
            f"{'/' + segment if segment else ''} is "
            f"{best_dist:.3f}m from its joint (max "
            f"{max_dist:.3f}m) -- cap fan neither cut nor "
            "absent, refusing to bridge to a cuff/hem rim")
    return best


def _smooth_seam(vertices, faces, bridge_verts,
                 iterations=SEAM_SMOOTH_ITERATIONS):
    """Laplacian-smooth across the seam, pinned by distance.

    Bridge verts relax most, seam loops less, cloth two rings
    out barely moves -- the join becomes a slope, not a crease,
    without shrinking the garment body. Returns (verts,
    curvature_before, curvature_after) over the seam band.
    """
    neighbours = adjacency(vertices, faces)
    dist = {i: 0 for i in bridge_verts}
    frontier = list(bridge_verts)
    for step in (1, 2, 3):
        nxt = []
        for i in frontier:
            for j in neighbours[i]:
                if j not in dist:
                    dist[j] = step
                    nxt.append(j)
        frontier = nxt
    factors = {0: 0.42, 1: 0.28, 2: 0.14, 3: 0.06}
    band = [i for i, d in dist.items() if d <= 2]

    def band_curvature(verts):
        total = 0.0
        for i in band:
            if len(neighbours[i]) < 2:
                continue
            centre = tuple(
                sum(verts[j][k] for j in neighbours[i])
                / len(neighbours[i]) for k in range(3))
            total += _dot(_sub(verts[i], centre),
                          _sub(verts[i], centre))
        return total

    before = band_curvature(vertices)
    verts = [tuple(v) for v in vertices]
    for _ in range(max(0, iterations)):  # v18 board: fewer
        relaxed = list(verts)
        for i, d in dist.items():
            if not neighbours[i]:
                continue
            centre = tuple(
                sum(verts[j][k] for j in neighbours[i])
                / len(neighbours[i]) for k in range(3))
            relaxed[i] = _add(
                verts[i],
                _scale(_sub(centre, verts[i]), factors[d]))
        verts = relaxed
    return verts, before, band_curvature(verts)


def build_connected_cloth(layer, pieces_by_name, skin_meshes, m,
                          smooth_iterations=None,
                          seam_smooth_iterations=None):
    """Sew one layer's extracted pieces into ONE cloth mesh.

    Merge raw pieces (welding shared skin verts -- outer
    panels at the back centre), cut each seam opening, bridge
    torso loop -> limb ring with interpolated rings, blend
    weights across the bridge, smooth across the seam, then
    extrude the remaining rims (neck/hem/cuff/front opening).
    Raises if a seam loop is missing: no silent separate tubes.
    """
    # v18 S4: smoothing counts follow style_mode unless the
    # caller overrides (board piece 1/seam 2, smooth 3/6).
    _counts = cloth_smooth_iterations(m)
    if smooth_iterations is None:
        smooth_iterations = _counts["piece"]
    if seam_smooth_iterations is None:
        seam_smooth_iterations = _counts["seam"]
    raw = {}
    for name in layer["pieces"]:
        raw[name] = _build_cloth_piece_raw(
            pieces_by_name[name], skin_meshes, m,
            smooth_iterations=smooth_iterations)

    vertices, faces, weights, records = [], [], [], []
    welded = {}
    welded_verts = 0
    for name in layer["pieces"]:
        piece = raw[name]
        remap = {}
        for i, record in enumerate(piece["records"]):
            key = (record["source_object"],
                   record["source_index"],
                   round(record["piece_ease"], 6))
            existing = welded.get(key)
            if existing is not None and _length(_sub(
                    vertices[existing],
                    piece["vertices"][i])) < 0.012:
                # Same skin vertex duplicated by two pieces
                # (outer panels at the back centre): weld to
                # one vertex at the averaged position -- each
                # panel's smoothing pulled it toward its own
                # side, the seam belongs on the centre line.
                vertices[existing] = tuple(
                    (vertices[existing][c]
                     + piece["vertices"][i][c]) / 2
                    for c in range(3))
                weights[existing] = _blend_weights(
                    weights[existing], piece["weights"][i], 0.5)
                remap[i] = existing
                welded_verts += 1
                continue
            remap[i] = len(vertices)
            welded[key] = remap[i]
            vertices.append(tuple(piece["vertices"][i]))
            weights.append(dict(piece["weights"][i]))
            records.append(dict(record))
        for face in piece["faces"]:
            mapped = tuple(remap[i] for i in face)
            if len(set(mapped)) >= 3:
                faces.append(mapped)

    # Segment junctions inside limb pieces (elbow/knee) are
    # sewn first so each sleeve/leg is one tube before it is
    # bridged to the torso/pelvis cloth.
    junction_seams = []
    for name in layer["pieces"]:
        sources = pieces_by_name[name]["sources"]
        for first, second in zip(sources, sources[1:]):
            pair = (first["segment"], second["segment"])
            if pair in (("upper", "fore"), ("thigh", "shin")):
                junction_seams.append({
                    "kind": "elbow" if pair[0] == "upper"
                    else "knee",
                    "side": name.rsplit(".", 1)[-1],
                    "torso_piece": name, "limb_piece": name,
                    "segment_a": pair[0], "segment_b": pair[1]})
    seam_stats = []
    for seam in junction_seams + list(layer["seams"]):
        geo = _seam_geometry(seam, m)
        torso_ease = pieces_by_name[seam["torso_piece"]]["ease"]
        faces, cut_torso, cut_cap = _cut_seam_opening(
            faces, vertices, records, seam, geo, m, torso_ease)
        # A cap cut of 0 is NOT fatal by itself: if the cap
        # fan was never selected into the cloth (real Blender
        # float32 skin put its centroid a hair outside the
        # extraction region -- wheelchair_man knee.L), the
        # limb tube is already open at the joint ring and
        # bridges directly. What must exist is an open loop
        # AT the joint on each side, which _pick_seam_loop
        # verifies by distance below; a still-closed tube
        # (cap present but uncut) fails there instead of
        # bridging to the cuff/hem. The torso opening, by
        # contrast, only exists if we cut it.
        if seam["kind"] in ("armhole", "leghole") \
                and not cut_torso:
            raise RuntimeError(
                f"connected cloth {layer['name']} "
                f"{seam['kind']}.{seam['side']}: cut "
                f"torso={cut_torso} cap={cut_cap}, expected "
                "a torso opening")
        (vertices, faces, weights, records,
         splits) = _split_pinch_vertices(
            vertices, faces, weights, records)
        loops = ordered_boundary_loops(faces)
        loop_max_dist = (
            SEAM_LOOP_MAX_DIST_BASE_M
            + SEAM_LOOP_MAX_DIST_RADIUS_FACTOR * geo["radius"])
        torso_loop = _pick_seam_loop(
            loops, vertices, records, seam["torso_piece"],
            geo["centre"], segment=seam.get("segment_a"),
            max_dist=loop_max_dist)
        limb_loop = _pick_seam_loop(
            loops, vertices, records, seam["limb_piece"],
            geo["joint"], segment=seam.get("segment_b"),
            max_dist=loop_max_dist)
        torso_loop = _align_loop(
            torso_loop, vertices, geo["centre"], geo["axis"],
            geo["reference"])
        limb_loop = _align_loop(
            limb_loop, vertices, geo["joint"], geo["axis"],
            geo["reference"])

        # Weight continuity: seam loops already lean toward the
        # other side, bridge rings interpolate between them, so
        # posing bends cloth across the seam instead of tearing
        # at a chest->upper-arm weight cliff.
        side = seam["side"]
        if seam["kind"] == "armhole":
            torso_anchor = {f"upper_arm.{side}": 0.65,
                            f"clavicle.{side}": 0.35}
            limb_anchor = {"chest": 0.6,
                           f"clavicle.{side}": 0.4}
        elif seam["kind"] == "leghole":
            torso_anchor = {f"thigh.{side}": 0.7, "hips": 0.3}
            limb_anchor = {"hips": 1.0}
        else:  # elbow/knee: skin weights already continuous
            torso_anchor = limb_anchor = None
        if torso_anchor is not None:
            for i in torso_loop:
                weights[i] = _blend_weights(
                    weights[i], torso_anchor, 0.28)
            for i in limb_loop:
                weights[i] = _blend_weights(
                    weights[i], limb_anchor, 0.22)

        count = max(len(torso_loop), len(limb_loop))
        torso_pts, torso_w = _resample_loop(
            torso_loop, vertices, weights, count)
        limb_pts, limb_w = _resample_loop(
            limb_loop, vertices, weights, count)
        axis, _u, _v = _axis_basis(geo["axis"])

        def radial_of(point):
            rel = _sub(point, geo["joint"])
            return _sub(rel, _scale(axis, _dot(rel, axis)))

        # Target surface radius per bridge sample: interpolate
        # the two loop radii and bow OUT past both, so the
        # shoulder slope stays convex and flush with the torso
        # instead of dipping into a notch (v14).
        bridge_targets = []  # (vert index, target radius)
        rings = []
        for ring_i in range(SEAM_BRIDGE_RINGS):
            t = (ring_i + 1) / (SEAM_BRIDGE_RINGS + 1)
            ring = []
            for k in range(count):
                point = tuple(
                    torso_pts[k][c]
                    + (limb_pts[k][c] - torso_pts[k][c]) * t
                    for c in range(3))
                radial = radial_of(point)
                target = (
                    _length(radial_of(torso_pts[k])) * (1 - t)
                    + _length(radial_of(limb_pts[k])) * t
                    + SEAM_BULGE_M * math.sin(math.pi * t))
                if _length(radial) > 1e-9:
                    point = _add(point, _scale(
                        _unit(radial),
                        target - _length(radial)))
                    radial = radial_of(point)
                if seam["kind"] == "armhole":
                    # Bow toward the sleeve on the top/front/
                    # back sectors (where the notch showed);
                    # the armpit underside stays put.
                    topness = max(0.0, _unit(radial)[2]) \
                        if _length(radial) > 1e-9 else 0.0
                    point = (point[0] + geo["sign"]
                             * SEAM_SIDE_BOW_M
                             * math.sin(math.pi * t)
                             * (0.35 + 0.65 * topness),
                             point[1], point[2])
                bridge_targets.append((len(vertices), target))
                ring.append(len(vertices))
                vertices.append(point)
                ring_weights = _blend_weights(
                    torso_w[k], limb_w[k], t)
                weights.append(ring_weights)
                records.append({
                    "piece_name": f"Seam.{seam['kind']}.{side}",
                    "piece_ease": torso_ease,
                    "source_object": "seam",
                    "source_index": -1,
                    "segment": "seam",
                    "region": {"kind": "seam"},
                    "skin_point": point,
                    "normal": _unit(radial)
                    if _length(radial) > 1e-9 else (0, 0, 1),
                    "ease": 0.0,
                    "fattened": point,
                    "smoothed": point,
                    "final": point,
                    "weights": dict(ring_weights),
                    "frac": None,
                })
            rings.append(tuple(ring))

        bridge_faces = []
        bridge_faces += _bridge_strip(torso_loop, rings[0])
        for a, b in zip(rings, rings[1:]):
            bridge_faces += _bridge_strip(a, b)
        bridge_faces += _bridge_strip(rings[-1], limb_loop)
        # Outward winding check against the seam axis.
        score = 0.0
        for face in bridge_faces:
            pts = [vertices[i] for i in face]
            normal = (0.0, 0.0, 0.0)
            for i in range(len(pts)):
                a, b = pts[i], pts[(i + 1) % len(pts)]
                normal = (normal[0] + (a[1] - b[1]) * (a[2] + b[2]),
                          normal[1] + (a[2] - b[2]) * (a[0] + b[0]),
                          normal[2] + (a[0] - b[0]) * (a[1] + b[1]))
            centre = tuple(sum(p[c] for p in pts) / len(pts)
                           for c in range(3))
            rel = _sub(centre, geo["joint"])
            radial = _sub(rel, _scale(axis, _dot(rel, axis)))
            score += _dot(normal, radial)
        if score < 0:
            bridge_faces = [tuple(reversed(f))
                            for f in bridge_faces]
        faces = faces + bridge_faces

        bridge_verts = [i for ring in rings for i in ring]
        vertices, curv_before, curv_after = _smooth_seam(
            vertices, faces, bridge_verts,
            iterations=seam_smooth_iterations)
        # Smoothing must not pinch the bridge inside the
        # target surface (that dip was the visible notch):
        # project any bridge vert that fell below its target
        # radius back out along its radial.
        surface_deviation = 0.0
        for i, target in bridge_targets:
            radial = radial_of(vertices[i])
            radius = _length(radial)
            if radius > 1e-9 and radius < target:
                vertices[i] = _add(vertices[i], _scale(
                    _unit(radial), target - radius))
                radius = target
            surface_deviation = max(
                surface_deviation, target - radius)
        for i, point in enumerate(vertices):
            if i < len(records):
                records[i]["final"] = point

        seam_edges = set()
        for face in bridge_faces:
            for i in range(len(face)):
                seam_edges.add(tuple(sorted(
                    (face[i], face[(i + 1) % len(face)]))))
        seam_stats.append({
            "kind": seam["kind"], "side": side,
            "torso_piece": seam["torso_piece"],
            "limb_piece": seam["limb_piece"],
            "cut_torso_faces": cut_torso,
            "cut_cap_faces": cut_cap,
            # Cap fan never selected (tube already open at
            # the joint) vs cut here; both bridge the same.
            "cap_absent": cut_cap == 0,
            "torso_cap_absent": (
                seam["kind"] in ("elbow", "knee")
                and cut_torso == 0),
            "pinch_splits": splits,
            "torso_loop_verts": len(torso_loop),
            "limb_loop_verts": len(limb_loop),
            "bridge_faces": len(bridge_faces),
            "bridge_quad_faces": sum(
                1 for f in bridge_faces if len(f) == 4),
            "bridge_tri_faces": sum(
                1 for f in bridge_faces if len(f) == 3),
            "max_bridge_edge_m": max(
                _length(_sub(vertices[a], vertices[b]))
                for a, b in seam_edges),
            "weight_step_max": max(
                _weight_step(weights[a], weights[b])
                for a, b in seam_edges),
            "seam_curvature_before": curv_before,
            "seam_curvature_after": curv_after,
            "surface_deviation_m": surface_deviation,
        })

    # Prune verts orphaned by the cuts (cap centres, armhole
    # interior) so the sewn mesh has no loose points.
    used = sorted({i for face in faces for i in face})
    if len(used) < len(vertices):
        remap = {old: new for new, old in enumerate(used)}
        vertices = [vertices[i] for i in used]
        weights = [weights[i] for i in used]
        records = [records[i] for i in used]
        faces = [tuple(remap[i] for i in face) for face in faces]

    flattened = {}
    for piece in raw.values():
        for group, n in piece["stats"]["flattened_rings"].items():
            flattened[group] = flattened.get(group, 0) + n
    result = {
        "name": layer["name"],
        "vertices": vertices,
        "faces": faces,
        "weights": weights,
        "records": records,
        "_flattened": flattened,
        "stats": {
            "source_faces": sum(
                p["stats"]["source_faces"] for p in raw.values()),
            "source_verts": len(records),
            "boundary_components": len(
                boundary_components(faces)),
            "flattened_rings": flattened,
            "smooth_iterations": smooth_iterations,
            "curvature_before": sum(
                p["stats"]["curvature_before"]
                for p in raw.values()),
            "curvature_after": sum(
                p["stats"]["curvature_after"]
                for p in raw.values()),
            "ease_min_m": min(
                p["stats"]["ease_min_m"] for p in raw.values()),
            "ease_max_m": max(
                p["stats"]["ease_max_m"] for p in raw.values()),
            "ease_mean_m": sum(
                p["stats"]["ease_mean_m"] for p in raw.values())
            / len(raw),
            "sources": sorted({
                s for p in raw.values()
                for s in p["stats"]["sources"]}),
            "pieces": {name: p["stats"]
                       for name, p in raw.items()},
            "welded_verts": welded_verts,
            "seams": seam_stats,
            "bridge_faces": sum(
                s["bridge_faces"] for s in seam_stats),
            "weight_step_max": max(
                (s["weight_step_max"] for s in seam_stats),
                default=0.0),
        },
    }
    _add_rim_bridges(result)
    result["stats"]["components"] = len(connected_components(
        result["vertices"], result["faces"]))
    result["stats"]["surface_deviation_m"] = max(
        (s["surface_deviation_m"] for s in seam_stats),
        default=0.0)
    result["stats"]["max_bridge_edge_m"] = max(
        (s["max_bridge_edge_m"] for s in seam_stats),
        default=0.0)
    # Boundary audit (v14): after sewing + rim extrusion the
    # only open loops may be neck/hem/cuff/front/waist rims.
    # A loop centred on a shoulder/hip joint would be an
    # unsewn armhole/leghole -- the hole Bruk saw.
    joints = []
    for seam in layer["seams"]:
        if seam["kind"] in ("armhole", "leghole"):
            joints.append(_seam_geometry(seam, m)["joint"])
    loop_kinds = []
    armhole_loops = 0
    for loop in ordered_boundary_loops(result["faces"]):
        centre = tuple(
            sum(result["vertices"][i][k] for i in loop)
            / len(loop) for k in range(3))
        near_joint = any(
            _length(_sub(centre, joint)) < 0.09
            for joint in joints)
        # v18 board density: neckline/front rim fragments (3-5
        # verts) can sit within 0.09m of a child shoulder joint
        # without being an unsewn armhole -- both armholes
        # bridged, component count 1. A real unsewn armhole/
        # leghole loop is a full cut loop (>=8 verts at board
        # density, 10+ limb sides), so size gates the verdict.
        kind = ("seam_opening"
                if near_joint and len(loop) >= 8 else "rim")
        armhole_loops += kind == "seam_opening"
        loop_kinds.append({
            "kind": kind, "verts": len(loop),
            "centre": tuple(round(c, 4) for c in centre)})
    result["stats"]["boundary_loops"] = loop_kinds
    result["stats"]["armhole_boundary_loops"] = armhole_loops
    return result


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
        "smooth_iterations": cloth_smooth_iterations(m)["piece"],
        "seam_smooth_iterations": cloth_smooth_iterations(m)["seam"],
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
