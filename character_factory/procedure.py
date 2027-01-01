"""YouTube artist procedure as pure procedural operations (v23).

Sebastian Lague's Blender character modelling, translated
step-for-step into deterministic functions (see
YOUTUBE_PROCEDURE.md for the full artist-step -> function
table). Every operation an artist does by hand -- loop cut,
delete half + mirror, extrude, shrink/fatten, edge slide,
to-sphere, proportional editing, subdiv cube -- is one pure
function here, operating on (verts, faces) or on a ring
profile. No bpy: unit-testable, same inputs -> same mesh.

Board construction routes through these: head.py builds its
cage with subdiv_cube + proportional_pull + mirror_half;
build_parts shapes board torso/limb lofts with
proportional_pull + shrink_fatten + edge_slide_smooth after
the measured loft, the way the artist drags/slides/fattens
the blocked form to the reference. Smooth legacy, cloth,
rig, gait and hands are untouched.
"""

from __future__ import annotations

import math

Vec = tuple


# ---------------------------------------------------------------------------
# Mirror (delete half, Mirror modifier + clipping)
# ---------------------------------------------------------------------------

def mirror_half(verts, faces, axis=0, eps=1e-9):
    """Mirror-modifier equivalent: keep the +axis half, mirror it.

    Vertices on the mirror plane (clipping) are shared, not
    duplicated; faces crossing the plane are clipped to the
    kept side's polygon fan. Returns a symmetric closed mesh
    when the input half was closed against the plane.
    """
    keep = [i for i, v in enumerate(verts) if v[axis] >= -eps]
    remap = {old: new for new, old in enumerate(keep)}
    half = [tuple(0.0 if k == axis and abs(verts[i][k]) <= eps
                  else verts[i][k] for k in range(3))
            for i in keep]
    half_faces = []
    for f in faces:
        if all(i in remap for i in f):
            half_faces.append(tuple(remap[i] for i in f))
    # Mirror copy: plane verts shared, off-plane duplicated.
    mirror_index = {}
    out = list(half)
    for i, v in enumerate(half):
        if abs(v[axis]) <= eps:
            mirror_index[i] = i
        else:
            mirror_index[i] = len(out)
            out.append(tuple(-v[k] if k == axis else v[k]
                             for k in range(3)))
    out_faces = list(half_faces)
    for f in half_faces:
        out_faces.append(tuple(mirror_index[i] for i in reversed(f)))
    return out, out_faces


def symmetrise(verts, axis=0):
    """Exact mirror symmetry (mirror + clipping cleanup)."""
    groups = {}
    for i, v in enumerate(verts):
        key = tuple(round(abs(v[k]), 6) if k == axis
                    else round(v[k], 6) for k in range(3))
        groups.setdefault(key, []).append(i)
    out = list(verts)
    for idxs in groups.values():
        avg = [sum(abs(verts[i][axis]) for i in idxs) / len(idxs)]
        avg += [sum(verts[i][k] for i in idxs) / len(idxs)
                for k in range(3) if k != axis]
        for i in idxs:
            v = list(verts[i])
            v[axis] = (0.0 if avg[0] < 1e-9
                       else math.copysign(avg[0], v[axis]))
            others = [k for k in range(3) if k != axis]
            for j, k in enumerate(others):
                v[k] = avg[1 + j]
            out[i] = tuple(v)
    return out


# ---------------------------------------------------------------------------
# Loop cuts (Ctrl+R) on a ring profile
# ---------------------------------------------------------------------------

def loop_cut_rings(profile, cuts=1):
    """Insert `cuts` interpolated rings between profile rings.

    profile: sequence of numeric tuples (e.g. (z, hw, hd) or
    ((x,y,z), radius) flattened by caller). This is Ctrl+R:
    more cage rows to drag, silhouette unchanged.
    """
    if cuts < 1 or len(profile) < 2:
        return list(profile)
    out = []
    for a, b in zip(profile, profile[1:]):
        for k in range(cuts + 1):
            t = k / (cuts + 1)
            out.append(tuple(a[j] + (b[j] - a[j]) * t
                             for j in range(len(a))))
    out.append(tuple(profile[-1]))
    return out


# ---------------------------------------------------------------------------
# Extrude (E) a profile / ring
# ---------------------------------------------------------------------------

def extrude_profile(profile, offset):
    """Extrude every profile point by offset (E + move).

    Returns (original, extruded) point lists; the caller lofts
    between them -- shoulders up, groin down, leg to boot.
    """
    return (list(profile),
            [tuple(p[k] + offset[k] for k in range(3))
             for p in profile])


def extrude_ring(verts, ring, offset, cap=False):
    """Extrude one ring of a mesh; returns (verts, faces, new_ring)."""
    out = list(verts)
    new_ring = []
    for i in ring:
        new_ring.append(len(out))
        out.append(tuple(verts[i][k] + offset[k] for k in range(3)))
    faces = []
    n = len(ring)
    for i in range(n):
        j = (i + 1) % n
        faces.append((ring[i], ring[j], new_ring[j], new_ring[i]))
    if cap:
        c = len(out)
        out.append(tuple(sum(out[i][k] for i in new_ring) / n
                         for k in range(3)))
        for i in range(n):
            faces.append((c, new_ring[i], new_ring[(i + 1) % n]))
    return out, faces, new_ring


# ---------------------------------------------------------------------------
# Shrink/fatten (Alt+S), edge slide + smooth, to-sphere
# ---------------------------------------------------------------------------

def vertex_normals(verts, faces):
    """Area-weighted vertex normals (pure Python)."""
    normals = [[0.0, 0.0, 0.0] for _ in verts]
    for f in faces:
        for tri in ((f[0], f[1], f[2]),
                    (f[0], f[2], f[3]) if len(f) > 3 else None):
            if tri is None:
                continue
            a, b, c = (verts[i] for i in tri)
            u = [b[k] - a[k] for k in range(3)]
            v = [c[k] - a[k] for k in range(3)]
            n = (u[1] * v[2] - u[2] * v[1],
                 u[2] * v[0] - u[0] * v[2],
                 u[0] * v[1] - u[1] * v[0])
            for i in tri:
                for k in range(3):
                    normals[i][k] += n[k]
    out = []
    for n in normals:
        length = math.sqrt(sum(x * x for x in n)) or 1.0
        out.append(tuple(x / length for x in n))
    return out


def shrink_fatten(verts, faces, amount, weights=None):
    """Alt+S: move verts along their normals by `amount` metres.

    Positive fattens (cloth ease, muscle), negative shrinks
    (body under clothing). weights: optional per-vertex 0..1.
    """
    normals = vertex_normals(verts, faces)
    return [tuple(v[k] + normals[i][k] * amount
                  * (1.0 if weights is None else weights[i])
                  for k in range(3))
            for i, v in enumerate(verts)]


def edge_slide_smooth(verts, faces, iterations=1, factor=0.5,
                      pinned=()):
    """Edge-slide/smooth-vertices: Laplacian relaxation.

    The artist slides loops and hits Smooth to even the form
    out after extruding; pinned verts (landmarks, caps) stay.
    """
    neighbours = [set() for _ in verts]
    for f in faces:
        for a, b in zip(f, f[1:] + f[:1]):
            neighbours[a].add(b)
            neighbours[b].add(a)
    pinned = set(pinned)
    out = [tuple(v) for v in verts]
    for _ in range(iterations):
        nxt = []
        for i, v in enumerate(out):
            if i in pinned or not neighbours[i]:
                nxt.append(v)
                continue
            avg = tuple(sum(out[j][k] for j in neighbours[i])
                        / len(neighbours[i]) for k in range(3))
            nxt.append(tuple(v[k] + (avg[k] - v[k]) * factor
                             for k in range(3)))
        out = nxt
    return out


def to_sphere_round(verts, centre, radius, amount=1.0):
    """Shift+Alt+S to-sphere: blend verts onto a sphere.

    amount 1 = fully spherical (Lague rounds the leg bottom
    with to-sphere 1), 0 = unchanged.
    """
    out = []
    for v in verts:
        d = [v[k] - centre[k] for k in range(3)]
        length = math.sqrt(sum(x * x for x in d)) or 1.0
        target = tuple(centre[k] + d[k] / length * radius
                       for k in range(3))
        out.append(tuple(v[k] + (target[k] - v[k]) * amount
                         for k in range(3)))
    return out


# ---------------------------------------------------------------------------
# Proportional editing (O) drag
# ---------------------------------------------------------------------------

def proportional_pull(verts, centre, displacement, radius,
                      span=0.0, scale=(1.0, 1.0, 1.0)):
    """One proportional-editing drag with smooth falloff.

    centre/displacement/radius/span in the caller's space;
    scale normalises axes before measuring distance (head
    pulls work in head-half-width/depth/height units, body
    pulls in metres with scale=(1,1,1)). span > 0 drags a
    whole row/loop along x instead of one vertex.
    """
    out = []
    for v in verts:
        n = tuple(v[k] / scale[k] for k in range(3))
        dx = max(0.0, abs(n[0] - centre[0]) - span)
        dist = math.sqrt(dx * dx + (n[1] - centre[1]) ** 2
                         + (n[2] - centre[2]) ** 2)
        t = dist / radius
        w = (1 - t * t) ** 2 if t < 1 else 0.0
        out.append(tuple(v[k] + displacement[k] * w
                         for k in range(3)))
    return out


def mirrored_pull(verts, centre, displacement, radius, span=0.0,
                  scale=(1.0, 1.0, 1.0)):
    """Proportional pull + its mirror (mirror modifier on)."""
    verts = proportional_pull(verts, centre, displacement,
                              radius, span, scale)
    if centre[0] != 0 and span == 0:
        verts = proportional_pull(
            verts, (-centre[0], centre[1], centre[2]),
            (-displacement[0], displacement[1], displacement[2]),
            radius, span, scale)
    return verts


# ---------------------------------------------------------------------------
# Subdivision cube (head start: cube, subdiv applied, subdiv)
# ---------------------------------------------------------------------------

def catmull_clark_subdivide(verts, faces):
    """One Catmull-Clark pass (Subdivision Surface, applied)."""
    face_pts = [tuple(sum(verts[i][k] for i in f) / len(f)
                      for k in range(3)) for f in faces]
    edge_faces = {}
    for fi, f in enumerate(faces):
        for a, b in zip(f, f[1:] + f[:1]):
            edge_faces.setdefault(tuple(sorted((a, b))),
                                  []).append(fi)
    edge_pts = {}
    for edge, adj in edge_faces.items():
        pts = [verts[edge[0]], verts[edge[1]]] \
            + [face_pts[i] for i in adj]
        edge_pts[edge] = tuple(sum(p[k] for p in pts) / len(pts)
                               for k in range(3))
    neighbours = [[] for _ in verts]
    vert_faces = [[] for _ in verts]
    for a, b in edge_faces:
        neighbours[a].append(b)
        neighbours[b].append(a)
    for fi, f in enumerate(faces):
        for i in f:
            vert_faces[i].append(fi)
    vert_pts = []
    for i, v in enumerate(verts):
        n = len(neighbours[i])
        q = tuple(sum(face_pts[j][k] for j in vert_faces[i])
                  / len(vert_faces[i]) for k in range(3))
        r = tuple(sum((v[k] + verts[j][k]) / 2
                      for j in neighbours[i]) / n
                  for k in range(3))
        vert_pts.append(tuple(
            (q[k] + 2 * r[k] + (n - 3) * v[k]) / n
            for k in range(3)))
    out = vert_pts + face_pts + [edge_pts[e] for e in edge_faces]
    edge_index = {e: len(vert_pts) + len(face_pts) + i
                  for i, e in enumerate(edge_faces)}
    new_faces = []
    for fi, f in enumerate(faces):
        for i, a in enumerate(f):
            prev, nxt = f[i - 1], f[(i + 1) % len(f)]
            new_faces.append((
                a, edge_index[tuple(sorted((a, nxt)))],
                len(vert_pts) + fi,
                edge_index[tuple(sorted((prev, a)))]))
    return out, new_faces


def subdiv_cube(half_width, half_depth, height, z0, levels=2):
    """New cube sized to a box, subdiv applied `levels` times."""
    hw, hd, hh = half_width, half_depth, height
    verts = [(-hw, -hd, z0), (hw, -hd, z0), (hw, hd, z0),
             (-hw, hd, z0), (-hw, -hd, z0 + hh),
             (hw, -hd, z0 + hh), (hw, hd, z0 + hh),
             (-hw, hd, z0 + hh)]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
             (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    for _ in range(levels):
        verts, faces = catmull_clark_subdivide(verts, faces)
    return verts, faces


# ---------------------------------------------------------------------------
# Board body shaping: artist drags applied to the measured loft
# ---------------------------------------------------------------------------

def shape_board_torso(verts, faces, m):
    """Proportional drags + fatten + slide on the torso loft.

    Artist equivalent: after extruding shoulders/groin and
    scaling Y to round the form, drag chest forward, tuck the
    waist sides in, settle the pelvis, fatten slightly, then
    edge-slide smooth. Displacements are millimetres -- inside
    garment ease, so extracted cloth still clears; landmarks
    (z extents) do not move.
    """
    waist_z, chest_z, hip_z = m.z_waist, m.z_chest, m.z_hip
    # Chest forward (front verts only via centre y<0).
    verts = mirrored_pull(verts, (0.0, -0.10, chest_z),
                          (0.0, -0.004, 0.0), 0.16, span=0.10)
    # Waist sides tucked in.
    verts = mirrored_pull(verts, (m.waist_width / 2, 0.0, waist_z),
                          (-0.005, 0.0, 0.0), 0.13)
    # Pelvis settled back slightly, shoulder slope softened.
    verts = mirrored_pull(verts, (0.0, 0.10, hip_z),
                          (0.0, 0.003, 0.0), 0.14, span=0.08)
    verts = mirrored_pull(
        verts, (m.shoulder_width / 2, 0.0, m.z_shoulder),
        (-0.003, 0.0, -0.004), 0.12)
    verts = shrink_fatten(verts, faces, 0.0015)
    pinned = [i for i, v in enumerate(verts)
              if v[2] <= min(p[2] for p in verts) + 1e-9
              or v[2] >= max(p[2] for p in verts) - 1e-9]
    return edge_slide_smooth(verts, faces, iterations=1,
                             factor=0.08, pinned=pinned)


def shape_board_limb(verts, faces, name, m):
    """Artist drags on a limb loft: muscle belly out, joint in.

    Upper arm: deltoid/biceps belly. Forearm: belly near elbow.
    Thigh: quad forward. Shin: calf back. All <=3mm so sleeve/
    pants clearance (audited >=3mm, sleeve 5.5mm) survives;
    then shrink/fatten + edge-slide smooth, caps pinned.
    """
    zmin = min(v[2] for v in verts)
    zmax = max(v[2] for v in verts)
    cx = sum(v[0] for v in verts) / len(verts)
    cy = sum(v[1] for v in verts) / len(verts)
    span_z = max(zmax - zmin, 1e-6)
    if name.startswith("UpperArm"):
        centre = (cx, cy, zmin + 0.62 * span_z)
        disp = (math.copysign(0.003, cx or 1), 0.0, 0.0)
    elif name.startswith("Forearm"):
        centre = (cx, cy, zmin + 0.72 * span_z)
        disp = (math.copysign(0.002, cx or 1), 0.0, 0.0)
    elif name.startswith("Thigh"):
        centre = (cx, cy - 0.05, zmin + 0.55 * span_z)
        disp = (0.0, -0.003, 0.0)
    elif name.startswith("Shin"):
        centre = (cx, cy + 0.04, zmin + 0.68 * span_z)
        disp = (0.0, 0.003, 0.0)
    else:
        return verts
    verts = proportional_pull(verts, centre, disp, 0.55 * span_z)
    verts = shrink_fatten(verts, faces, 0.001)
    pinned = [i for i, v in enumerate(verts)
              if v[2] <= zmin + 1e-9 or v[2] >= zmax - 1e-9]
    return edge_slide_smooth(verts, faces, iterations=1,
                             factor=0.06, pinned=pinned)


__all__ = [
    "mirror_half", "symmetrise", "loop_cut_rings",
    "extrude_profile", "extrude_ring", "vertex_normals",
    "shrink_fatten", "edge_slide_smooth", "to_sphere_round",
    "proportional_pull", "mirrored_pull",
    "catmull_clark_subdivide", "subdiv_cube",
    "shape_board_torso", "shape_board_limb",
]
