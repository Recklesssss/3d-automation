"""Board head v22: faceted cage + proportional pulls.

Bruk, after the v20 board_man screenshots: "worse now, watch
YouTube." The ring/loft constructions (v18 sections, v19 bone
rings, v20 more stations) all share one flaw: the head is a
stack of horizontal rings, so every height has ONE width/depth
profile and the surface corners where rings turn. That is not
how the YouTube artists build it.

Sebastian Lague's Blender character modelling method, adopted
literally and procedurally:

1. Start from a NEW CUBE sized to the head box.
2. Subdivision Surface level 1, APPLIED; another subdivision
   pass applied -- the modelling cage (98 verts / 96 quads).
   The cube becomes a smooth blob; no rings, no stations.
3. Mirror symmetry (clipping): every pull is mirrored, the
   final mesh is symmetrised exactly.
4. Proportional editing: drag landmark areas with a smooth
   falloff -- jaw taper/angle, chin forward + narrow,
   cheekbone out, brow shelf forward, socket back, forehead
   slope, muzzle forward, temple/cranium width, occiput back,
   jaw underside up. Front/side loops are first scaled flat
   (the artist's flatten-the-face-plane step) so the face is
   a plane the features sit on, not a ball.
5. NO final subdiv pass (v22): Bruk's v21 screenshot read as
   a smooth round blob with no facets -- the extra pass
   erased the board planes. The 98v/96f cage IS the head,
   flat-shaded in the builder; bounds normalised to the
   measured head box (board 1/7 head).

face_type bone parameters (FACE_BONE_PARAMS) survive as PULL
STRENGTHS: square pulls the jaw angles out/down and the brow
shelf forward; oval tucks the jaw in/up and turns the
cheekbone forward. The outline is whatever the pulls produce.

Features seat on the DEFORMED surface: surface_y_at() casts a
ray from the front (-Y) into the final mesh, so eyes sit in
the socket dent and brows on the shelf the pulls actually
made -- not on a profile table. Pure Python, no bpy.
Smooth (legacy) mode does not use this module.
"""

from __future__ import annotations

import math

# Bone parameters per face_type, now read as pull strengths.
#   jaw_angle_x   jaw-angle pull-out strength / position
#   jaw_angle_z   jaw-angle pull height (fraction of head)
#   masseter      masseter pull-out strength
#   cheek_turn_y  cheekbone pull depth (-1 front, +1 back)
#   temple_x      temple width pull target
#   chin_box_x    chin narrowing pull strength
#   chin_forward  chin forward pull strength
#   brow_shelf    brow forward pull strength
#   socket_recess socket back pull strength
#   muzzle        muzzle forward pull strength
#   cranium_x     cranium width pull target
FACE_BONE_PARAMS = {
    "standard": dict(jaw_angle_x=0.97, jaw_angle_z=0.185,
                     masseter=1.00, cheek_turn_y=-0.18,
                     temple_x=0.94, chin_box_x=1.00,
                     chin_forward=1.00, brow_shelf=1.00,
                     socket_recess=1.00, muzzle=1.00,
                     cranium_x=0.98),
    "square":   dict(jaw_angle_x=1.00, jaw_angle_z=0.155,
                     masseter=1.06, cheek_turn_y=-0.10,
                     temple_x=0.97, chin_box_x=1.05,
                     chin_forward=1.04, brow_shelf=1.12,
                     socket_recess=1.10, muzzle=0.96,
                     cranium_x=0.99),
    "oval":     dict(jaw_angle_x=0.88, jaw_angle_z=0.210,
                     masseter=0.92, cheek_turn_y=-0.24,
                     temple_x=0.90, chin_box_x=0.86,
                     chin_forward=0.96, brow_shelf=0.90,
                     socket_recess=0.90, muzzle=0.98,
                     cranium_x=0.96),
    "round":    dict(jaw_angle_x=0.84, jaw_angle_z=0.195,
                     masseter=0.90, cheek_turn_y=-0.28,
                     temple_x=0.96, chin_box_x=0.80,
                     chin_forward=0.85, brow_shelf=0.82,
                     socket_recess=0.80, muzzle=1.08,
                     cranium_x=1.00),
    "long":     dict(jaw_angle_x=0.90, jaw_angle_z=0.170,
                     masseter=0.94, cheek_turn_y=-0.14,
                     temple_x=0.88, chin_box_x=0.92,
                     chin_forward=1.02, brow_shelf=1.00,
                     socket_recess=1.05, muzzle=0.94,
                     cranium_x=0.93),
}

# Cage / final subdivision levels (see module docstring).
CAGE_SUBDIV_LEVELS = 2     # subdiv applied, then applied again
FINAL_SUBDIV_LEVELS = 0    # v22: cage is the head (facets)


def bone_params(m) -> dict:
    """Resolved pull-strength parameters for a character."""
    return dict(FACE_BONE_PARAMS[m.face_type])


# ---------------------------------------------------------------------------
# Catmull-Clark subdivision (pure Python, quad meshes)
# ---------------------------------------------------------------------------

def catmull_clark_subdivide(verts, faces):
    """One Catmull-Clark pass over a closed quad mesh.

    Standard rules: face point = centroid; edge point = mean
    of edge ends + adjacent face points; vertex point =
    (Q + 2R + (n-3)S) / n. This is Blender's Subdivision
    Surface modifier, applied -- the Lague starting blob.
    """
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
                a,
                edge_index[tuple(sorted((a, nxt)))],
                len(vert_pts) + fi,
                edge_index[tuple(sorted((prev, a)))]))
    return out, new_faces


def _cube(hw, hd, hh, z0):
    """The new cube, sized to the measured head box."""
    verts = [(-hw, -hd, z0), (hw, -hd, z0), (hw, hd, z0),
             (-hw, hd, z0), (-hw, -hd, z0 + hh),
             (hw, -hd, z0 + hh), (hw, hd, z0 + hh),
             (-hw, hd, z0 + hh)]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
             (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return verts, faces


def cube_cage(m):
    """Subdivided-cube modelling cage for a measured head.

    Cube -> subdiv level 1 applied -> subdiv applied again:
    98 verts / 96 quads, a smooth blob with enough cage
    vertices at jaw/cheek/brow heights to drag separately.
    """
    verts, faces = _cube(m.head_width / 2, m.head_depth / 2,
                         m.head_height, m.z_chin)
    for _ in range(CAGE_SUBDIV_LEVELS):
        verts, faces = catmull_clark_subdivide(verts, faces)
    return verts, faces


# ---------------------------------------------------------------------------
# Proportional-editing pulls
# ---------------------------------------------------------------------------

def _smoothstep(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def _pulls(m, b):
    """Landmark drags: (name, centre, displacement, radius, span).

    Centres/radii/spans are in normalised cage space
    (x/head-half-width, y/head-half-depth, z/head-height
    fraction); displacements are metres. span > 0 drags a
    whole ROW of cage verts (brow shelf, muzzle, chin) --
    selecting the loop in Blender -- instead of one vertex.
    Side pulls (centre x != 0, span 0) are mirrored.
    """
    hw, hd, hh = m.head_width / 2, m.head_depth / 2, m.head_height
    eye_nx = m.eye_center_x / hw
    return [
        # Chin dragged forward (row) + narrowed from the sides:
        # a chin, not the bottom pole of a blob.
        ("chin_forward", (0, -0.65, 0.06),
         (0, -0.95 * hd * b["chin_forward"], -0.015 * hh),
         0.46, 0.25),
        # v22: less narrowing -- v21 chin was a weak round nub
        # (0.26x cheek); board chin is a defined box ~0.35x.
        ("chin_narrow", (0.62, -0.50, 0.02),
         (-0.18 * hw / b["chin_box_x"], 0.10 * hd, 0), 0.52, 0),
        # Jaw angle dragged out (square) or tucked in/up (oval):
        # face_type lives here, in the drag, not an outline.
        # v22 stronger + more forward: v21 side jaw was weak/
        # invisible. Angle dragged out and toward the face
        # column so the jaw line reads in profile.
        ("jaw_angle", (0.88, 0.20, b["jaw_angle_z"]),
         ((b["jaw_angle_x"] - 0.89) * 6.0 * hw, -0.12 * hd, 0),
         0.42, 0),
        ("masseter", (0.88, -0.28, 0.24),
         (-0.02 * hw + (b["masseter"] - 1.0) * 0.50 * hw,
          -0.04 * hd, 0),
         0.40, 0),
        # v22 cage corner row (z~0.29) bulges past the cheek
        # without the final subdiv to smooth it in: taper the
        # side in above the jaw angle (hollow under cheekbone).
        ("side_taper", (0.98, 0.12, 0.30),
         (-0.22 * hw, 0, 0), 0.34, 0),
        # Cheekbone dragged out and toward its turn depth.
        ("cheekbone", (0.90, -0.18, 0.44),
         (0.12 * hw,
          (b["cheek_turn_y"] + 0.18) * 0.35 * hd - 0.05 * hd, 0),
         0.52, 0),
        # Temple / cranium width.
        ("temple", (0.95, 0.05, 0.62),
         ((b["temple_x"] - 0.98) * 0.8 * hw, 0, 0), 0.60, 0),
        ("cranium", (0.90, 0.08, 0.84),
         ((b["cranium_x"] - 0.97) * 0.8 * hw, 0, 0), 0.55, 0),
        # Brow shelf row forward, sockets back: the step the
        # ring heads could never make at the eye's own x.
        ("brow_shelf", (0, -0.88, 0.62),
         (0, -0.68 * hd * b["brow_shelf"], 0), 0.36, 0.55),
        ("socket", (eye_nx, -0.88, 0.53),
         (0, 0.62 * hd * b["socket_recess"], 0), 0.26, 0),
        # Forehead slopes back from the shelf; philtrum recesses
        # under the nose; muzzle barrel forward at the mouth.
        ("forehead", (0, -0.82, 0.80),
         (0, 0.26 * hd, 0), 0.48, 0.50),
        ("philtrum", (0, -0.90, 0.37),
         (0, 0.28 * hd, 0), 0.36, 0.20),
        ("muzzle", (0, -0.88, 0.24),
         (0, -0.38 * hd * b["muzzle"], 0), 0.46, 0.35),
        # Occiput back, jaw underside up, crown settled.
        ("occiput", (0, 0.88, 0.66),
         (0, 0.08 * hd, 0), 0.62, 0.40),
        ("jaw_underside", (0, 0.25, -0.02),
         (0, 0.05 * hd, 0.10 * hh), 0.60, 0.40),
        ("crown", (0, 0, 1.0),
         (0, 0.04 * hd, -0.03 * hh), 0.58, 0.40),
    ]


def _flatten_planes(verts, m):
    """Scale front/side cage loops toward flat planes.

    The artist flattens the face front (and temples) before
    dragging features, otherwise the subdiv blob's front is a
    ball and the eyes sit 40mm behind the nose base. Weight
    fades at chin/crown so the jaw and skull still turn.
    """
    hw, hd, hh = m.head_width / 2, m.head_depth / 2, m.head_height
    out = []
    for x, y, z in verts:
        nx, ny, nz = x / hw, y / hd, (z - m.z_chin) / hh
        z_band = _smoothstep(0.02, 0.18, nz) \
            * (1 - _smoothstep(0.78, 0.95, nz))
        front = _smoothstep(0.25, 0.85, -ny) * z_band
        y = y + front * ((-0.92 * hd) - y) * 0.60
        side_band = _smoothstep(0.30, 0.45, nz) \
            * (1 - _smoothstep(0.80, 0.95, nz))
        side = _smoothstep(0.55, 0.90, abs(nx)) * side_band
        target_x = 0.94 * hw if x >= 0 else -0.94 * hw
        x = x + side * (target_x - x) * 0.40
        out.append((x, y, z))
    return out


def _apply_pull(verts, m, centre, displacement, radius, span):
    """One proportional-editing drag (Blender smooth falloff)."""
    hw, hd, hh = m.head_width / 2, m.head_depth / 2, m.head_height
    out = []
    for x, y, z in verts:
        nx, ny, nz = x / hw, y / hd, (z - m.z_chin) / hh
        dx = max(0.0, abs(nx - centre[0]) - span)
        dist = math.sqrt(dx * dx + (ny - centre[1]) ** 2
                         + (nz - centre[2]) ** 2)
        t = dist / radius
        w = (1 - t * t) ** 2 if t < 1 else 0.0
        out.append((x + displacement[0] * w,
                    y + displacement[1] * w,
                    z + displacement[2] * w))
    return out


def _symmetrise(verts):
    """Exact mirror symmetry (mirror modifier + clipping).

    Pulls are mirrored by construction; this removes the
    floating-point asymmetry Catmull-Clark vertex ordering
    introduces, so x -> -x maps the mesh onto itself exactly.
    """
    groups = {}
    for i, (x, y, z) in enumerate(verts):
        key = (round(abs(x), 6), round(y, 6), round(z, 6))
        groups.setdefault(key, []).append(i)
    out = list(verts)
    for idxs in groups.values():
        avg_x = sum(abs(verts[i][0]) for i in idxs) / len(idxs)
        avg_y = sum(verts[i][1] for i in idxs) / len(idxs)
        avg_z = sum(verts[i][2] for i in idxs) / len(idxs)
        for i in idxs:
            x = verts[i][0]
            out[i] = (0.0 if avg_x < 1e-9
                      else math.copysign(avg_x, x), avg_y, avg_z)
    return out


def _normalise_bounds(verts, m):
    """Scale/translate to the measured head box exactly.

    Catmull-Clark shrinks the cube ~15% and pulls move the
    extremes; the board proportions (head width/depth,
    chin->crown = 1/7 of 180cm) are restored per axis while
    every relative pull (jaw vs cheek vs chin) is preserved.
    """
    hd = m.head_depth / 2
    # X scales to the CHEEKBONE width, not the global max:
    # a square jaw pulled widest must not shrink the temples
    # through normalisation (it did -- square temples read
    # narrower than oval). Jaw may then exceed cheek slightly,
    # as on the board, within the measured jaw cap.
    cheek = _band_half_width(verts, m, 0.36, 0.52) or hw_fallback(m)
    x_scale = m.cheek_half_width / cheek
    targets = ((-hd, hd), (m.z_chin, m.z_crown))
    lo = [min(p[k] for p in verts) for k in (1, 2)]
    hi = [max(p[k] for p in verts) for k in (1, 2)]
    return [(p[0] * x_scale,
             targets[0][0] + (p[1] - lo[0])
             * (targets[0][1] - targets[0][0]) / (hi[0] - lo[0]),
             targets[1][0] + (p[2] - lo[1])
             * (targets[1][1] - targets[1][0]) / (hi[1] - lo[1]))
            for p in verts]


def hw_fallback(m):
    return m.head_width / 2


# ---------------------------------------------------------------------------
# Surface sampling (features seat on the deformed mesh)
# ---------------------------------------------------------------------------

def _surface_y(verts, faces, x, z):
    """Front-surface y at (x, z): ray from -Y into the mesh.

    Returns the first (most forward) triangle intersection,
    or None outside the silhouette.
    """
    best = None
    for f in faces:
        for tri in ((f[0], f[1], f[2]), (f[0], f[2], f[3])):
            (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = \
                (verts[i] for i in tri)
            den = (z2 - z3) * (x1 - x3) + (x3 - x2) * (z1 - z3)
            if abs(den) < 1e-14:
                continue
            a = ((z2 - z3) * (x - x3) + (x3 - x2) * (z - z3)) / den
            b = ((z3 - z1) * (x - x3) + (x1 - x3) * (z - z3)) / den
            c = 1 - a - b
            if a >= -1e-9 and b >= -1e-9 and c >= -1e-9:
                y = a * y1 + b * y2 + c * y3
                if best is None or y < best:
                    best = y
    return best


def surface_y_at(m, x, z, plan=None):
    """Deformed front-surface depth at (x, z), with fallback.

    Outside the silhouette (mouth corner on a narrow chin)
    falls back to the nearest front vertex in the xz plane,
    so feature seating never returns None.
    """
    plan = plan or head_mesh(m)
    y = _surface_y(plan["verts"], plan["faces"], x, z)
    if y is not None:
        return y
    front = [p for p in plan["verts"] if p[1] < 0]
    nearest = min(front, key=lambda p: (p[0] - x) ** 2
                  + (p[2] - z) ** 2)
    return nearest[1]


def front_y_at(m, z_frac: float, x: float = 0.0) -> float:
    """Front-surface y at a head-height fraction (and x).

    Sampled from the deformed subdiv-cube mesh: eyes/brows/
    nose/mouth inherit the pulls, not a profile table.
    """
    return surface_y_at(m, x, m.z_chin + z_frac * m.head_height)


# ---------------------------------------------------------------------------
# Head mesh assembly
# ---------------------------------------------------------------------------

def _band_half_width(verts, m, z_lo, z_hi, y_max=None):
    """Widest |x| among verts in a height band (front-filtered)."""
    hh = m.head_height
    pts = [abs(p[0]) for p in verts
           if z_lo <= (p[2] - m.z_chin) / hh <= z_hi
           and (y_max is None or p[1] <= y_max)]
    return max(pts) if pts else 0.0


def _landmarks(m, verts, faces):
    """Named points read off the deformed mesh itself."""
    hh, hd = m.head_height, m.head_depth / 2

    def surf(x, z):
        return surface_y_at(m, x, z,
                            {"verts": verts, "faces": faces})

    def widest(z_lo, z_hi, y_lo=None, y_hi=None):
        pts = [p for p in verts
               if z_lo <= (p[2] - m.z_chin) / hh <= z_hi
               and (y_lo is None or p[1] >= y_lo)
               and (y_hi is None or p[1] <= y_hi) and p[0] >= 0]
        return max(pts, key=lambda p: p[0]) if pts else (0, 0, 0)

    brow_z = m.z_chin + 0.605 * hh
    forehead_z = m.z_chin + 0.74 * hh
    chin_z = m.z_chin + 0.06 * hh
    return {
        "brow_shelf": (m.eye_center_x,
                       surf(m.eye_center_x, brow_z), brow_z),
        "glabella": (0.0, surf(0.0, m.eye_z), m.eye_z),
        "socket": (m.eye_center_x,
                   surf(m.eye_center_x, m.eye_z), m.eye_z),
        "forehead": (0.0, surf(0.0, forehead_z), forehead_z),
        "forehead_side": (m.eye_center_x,
                          surf(m.eye_center_x, forehead_z),
                          forehead_z),
        "temple_mid": widest(0.64, 0.76, y_lo=-0.4 * hd,
                             y_hi=0.4 * hd),
        "temple_front": widest(0.64, 0.76, y_hi=-0.2 * hd),
        "temple_back": widest(0.64, 0.76, y_lo=0.2 * hd),
        "cheekbone": widest(0.36, 0.52, y_hi=0.2 * hd),
        "infraorbital": (m.head_width * 0.31,
                         surf(m.head_width * 0.31,
                              m.z_chin + 0.44 * hh),
                         m.z_chin + 0.44 * hh),
        "muzzle": (0.0, surf(0.0, m.mouth_z), m.mouth_z),
        "mouth_corner": (m.mouth_width / 2,
                         surf(m.mouth_width / 2, m.mouth_z),
                         m.mouth_z),
        "masseter": widest(0.18, 0.32, y_hi=0.0),
        "jaw_angle": widest(0.08, 0.28, y_lo=-0.1 * hd),
        "jaw_underside": min((p for p in verts if p[1] > 0),
                             key=lambda p: p[2]),
        "chin": (0.0, surf(0.0, chin_z), chin_z),
        "chin_box_side": widest(0.0, 0.14, y_hi=-0.35 * hd),
        "nose_bridge": (0.0, surf(0.0, m.nose_bridge_z),
                        m.nose_bridge_z),
        "nose_tip": (0.0, surf(0.0, m.nose_tip_z)
                     - m.nose_projection, m.nose_tip_z),
        "nose_base": (0.0, surf(0.0, m.nose_base_z)
                      - 0.55 * m.nose_projection, m.nose_base_z),
        "nose_side": (m.nose_width / 2,
                      surf(m.nose_width / 2, m.nose_base_z)
                      - 0.30 * m.nose_projection, m.nose_base_z),
        "occiput": max(verts, key=lambda p: p[1]),
        "crown": max(verts, key=lambda p: p[2]),
    }


def head_mesh(m) -> dict:
    """Board head by the Lague method: cube, subdiv, drag.

    Returns verts/faces (98/96 cage, v22 faceted), landmarks
    sampled from the deformed mesh, per-vertex jaw weights,
    the pull list applied, and cage/final counts for audit.
    """
    b = bone_params(m)
    verts, faces = cube_cage(m)
    cage_count = (len(verts), len(faces))
    verts = _flatten_planes(verts, m)
    pulls = _pulls(m, b)
    applied = []
    for name, centre, displacement, radius, span in pulls:
        verts = _apply_pull(verts, m, centre, displacement,
                            radius, span)
        applied.append(name)
        if centre[0] != 0 and span == 0:
            mirror_centre = (-centre[0], centre[1], centre[2])
            mirror_disp = (-displacement[0], displacement[1],
                           displacement[2])
            verts = _apply_pull(verts, m, mirror_centre,
                                mirror_disp, radius, span)
    for _ in range(FINAL_SUBDIV_LEVELS):
        verts, faces = catmull_clark_subdivide(verts, faces)
    verts = _normalise_bounds(_symmetrise(verts), m)
    verts = _symmetrise(verts)
    # Jaw weights: lower-front verts ride the jaw bone,
    # fading up the cheek (pose only; geometry is the pulls').
    jaw_weights = []
    for x, y, z in verts:
        z_frac = (z - m.z_chin) / m.head_height
        low = 1 - _smoothstep(0.05, 0.34, z_frac)
        front = _smoothstep(0.2, -0.6, y / (m.head_depth / 2))
        jaw_weights.append(round(0.55 * low * (0.55 + 0.45 * front),
                                 6))
    plan = {
        "verts": verts,
        "faces": faces,
        "bones": b,
        "pulls": applied,
        "cage_vertex_count": cage_count[0],
        "cage_face_count": cage_count[1],
        "vertex_count": len(verts),
        "face_count": len(faces),
        "jaw_weights": jaw_weights,
    }
    plan["landmarks"] = _landmarks(m, verts, faces)
    plan["front_profile"] = [
        (frac, surface_y_at(m, 0.0, m.z_chin + frac * m.head_height,
                            plan))
        for frac in (0.06, 0.21, 0.36, 0.44, 0.53, 0.605, 0.74,
                     0.86)]
    return plan


def head_planes(m) -> dict:
    """Compatibility name: the board head plan (v21 mesh).

    Kept so builder/presets/tests keep one entry point; the
    plan is now a subdivided-cube mesh, not rings of planes.
    """
    return head_mesh(m)


def head_audit(m) -> dict:
    """Numeric proof of method + proportions, off the mesh."""
    plan = head_mesh(m)
    verts, lm = plan["verts"], plan["landmarks"]
    hd = m.head_depth / 2
    # Exact symmetry: every vert's mirror is also a vert.
    keys = {(round(p[0], 9), round(p[1], 9), round(p[2], 9))
            for p in verts}
    symmetry_error = 0.0
    for x, y, z in verts:
        if (round(-x, 9), round(y, 9), round(z, 9)) not in keys:
            symmetry_error = max(symmetry_error, abs(x))
    return {
        "method": "subdivided_cube_proportional_pulls",
        "cage_vertex_count": plan["cage_vertex_count"],
        "cage_face_count": plan["cage_face_count"],
        "vertex_count": plan["vertex_count"],
        "face_count": plan["face_count"],
        "pulls": plan["pulls"],
        "symmetry_error_m": symmetry_error,
        "head_width_m": 2 * max(abs(p[0]) for p in verts),
        "head_depth_m": max(p[1] for p in verts)
        - min(p[1] for p in verts),
        "head_height_m": max(p[2] for p in verts)
        - min(p[2] for p in verts),
        "socket_recess_m": lm["socket"][1] - lm["brow_shelf"][1],
        "brow_forward_of_forehead_m":
            lm["forehead_side"][1] - lm["brow_shelf"][1],
        "cheekbone_half_width": _band_half_width(
            verts, m, 0.36, 0.52),
        "jaw_angle_half_width": lm["jaw_angle"][0],
        "jaw_angle_z_frac": (lm["jaw_angle"][2] - m.z_chin)
        / m.head_height,
        "jaw_angle_depth": lm["jaw_angle"][1],
        # Cage rows are sparse: chin row sits at z~0.13.
        "chin_half_width": _band_half_width(
            verts, m, 0.0, 0.14, y_max=-0.35 * hd),
        "temple_half_width": _band_half_width(
            verts, m, 0.64, 0.76),
        "chin_forward_of_jaw_underside_m":
            lm["jaw_underside"][1] - lm["chin"][1],
        "nose_tip_forward_of_brow_m":
            lm["brow_shelf"][1] - lm["nose_tip"][1],
        "mouth_front_y": lm["muzzle"][1],
        "chin_front_y": lm["chin"][1],
        "brow_front_y": lm["brow_shelf"][1],
    }
