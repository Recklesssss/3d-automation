"""Board head v36 quad-plane correction (v35 screenshot: triangulated face crumpled, folded ear, brown jaw cap; v34 reference match kept; (reference match: square jaw, no underside band; v32 (v31 red marks: underside band strip + back wedge; (v30 close: nape spike, narrow chin, neck cylinder, sideburn point; v30 guide profile silhouette; (guide profile silhouette; v29 large planes; v28 (v24 volumes, v25 taper, v28 diagonal jawline): distinct anatomical volumes, planar facets.

HEAD MODEL CORRECTION (Bruk screenshot vs customization board).
Root cause of the v21/v22 failure, found by inspection:

* ``_flatten_planes()`` pulled every front cage vertex 60% of
  the way to ONE front plane (y=-0.92*half-depth) across the
  whole chin-to-forehead band, and side verts 40% to one side
  plane. Brow, socket, cheekbone, muzzle and chin therefore
  started life on a common front plane -- exactly the
  "features attached to a front plane" read in the screenshot.
* The 98-vert cage has only ~5 vertex rows over the face, so
  proportional pulls could not separate brow shelf / socket /
  infraorbital rim / cheekbone / cheek hollow / jaw angle:
  measured socket recess was 2.5mm, the jaw-angle landmark
  sat at z-frac 0.12 (too low, under the ear line) and the
  cheekbone had no inward transition below it.
* Bounds normalisation then stretched that flattened cage to
  the measured box, preserving the flattening.

v24 construction (Asaro/Proko planes, board proportions):
the head is built from named anatomical COLUMNS (front centre,
front inner, eye/socket, infraorbital, cheekbone turn, temple
front, side mid = ear/jaw-angle column, side back, back
oblique, back edge, back centre; mirrored = 20 stations)
crossed with anatomical RINGS (chin underside, chin box, jaw
body, jaw angle, mouth/muzzle, upper jaw, cheek hollow, nose
base/maxilla, cheekbone, lower socket, eye, upper socket,
brow shelf, forehead, cranium, crown = 18 rings). Every
station/ring vertex carries its own x AND y, so the volumes
are distinct in 3D:

* skull/cranium: temple + cranium columns, forehead front and
  side planes stepping back from the brow shelf;
* brow shelf row forward, eye column recessed into a socket
  hollow between upper/lower socket rings;
* cheekbone column projecting at its ring, cheek hollow
  tucked in below it, infraorbital rim between socket/cheek;
* upper jaw / muzzle barrel: centre forward, mouth corners
  wrapping back around the barrel;
* mandible: jaw angle posterior near the ear column, jaw
  body running diagonally forward/down to the chin box;
* chin box narrow, forward of the jaw underside.

The rectangular board silhouette is the RESULT of jaw-angle,
cheekbone and temple widths, not an extruded outline. The
nose is an integrated volume (nose_mesh: bridge, side walls,
tip, wings, underside) seated into the maxilla, not a wedge
on the front plane. Features seat by sampling this mesh at
their own x/z. Flat shading in the builder keeps the angular
planes. Pure Python, no bpy. Smooth legacy mode is untouched
and does not use this module.

Visual verification is PENDING Bruk's front/profile/
three-quarter review (character_factory/review_head.py);
tests pin anatomical relationships only, not the board read.
"""

from __future__ import annotations

import math

from character_factory.procedure import (
    catmull_clark_subdivide, subdiv_cube, symmetrise)

# Bone parameters per face_type: volume proportions.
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

CAGE_SUBDIV_LEVELS = 2
FINAL_SUBDIV_LEVELS = 0

# Anatomical columns, front centre -> back centre (mirrored).
# (name, base x / head-half-width, base y / head-half-depth)
STATIONS = (
    ("front_center", 0.00, -1.00),
    ("front_inner", 0.24, -0.97),
    ("eye_socket", 0.47, -0.88),
    ("infraorbital", 0.68, -0.72),
    ("cheekbone", 0.88, -0.45),
    ("temple_front", 0.97, -0.12),
    ("side_mid", 1.00, 0.20),      # ear / jaw-angle column
    ("side_back", 0.97, 0.55),
    ("back_oblique", 0.82, 0.85),
    ("back_edge", 0.48, 0.98),
    ("back_center", 0.00, 1.00),
)
_ST = {name: i for i, (name, _x, _y) in enumerate(STATIONS)}


def bone_params(m) -> dict:
    return dict(FACE_BONE_PARAMS[m.face_type])


def cube_cage(m):
    """Legacy subdivided-cube cage (procedure reference/tests).

    No longer the board head construction (see module
    docstring); kept so procedure.py ops stay exercised.
    """
    return subdiv_cube(m.head_width / 2, m.head_depth / 2,
                       m.head_height, m.z_chin,
                       levels=CAGE_SUBDIV_LEVELS)


def _smoothstep(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def _rings(m, b):
    """Anatomical rings: (name, z_frac, width, depth, y_shift,
    front_y, overrides{station: (x_hw, y_hd)}).

    width/depth scale the base station x/y; front_y is the
    front-centre depth; overrides place a volume's own column
    (socket recess, cheekbone turn, jaw angle, chin box...)
    independently of its neighbours -- the anti-flattening
    mechanism. x in head-half-widths, y in head-half-depths,
    front is -Y.
    """
    hw = m.head_width / 2
    cheek_x = m.cheek_half_width / hw
    # v25: jaw clearly inside cheekbone (v24 slab: jaw~=cheek)
    # v31 squarer jaw angle (guide), still inside cheek
    jaw_x = min(m.jaw_half_width, m.cheek_half_width * 0.96) / hw  # v34 square
    # v31 wider/flatter chin (v30 pointed, jaw diagonal
    # too steep in front view); v25 cap overshot narrow.
    chin_x = min(m.chin_half_width, hw * 0.36) / hw \
        * (0.90 + 0.06 * b["chin_box_x"])
    socket_y = -0.79 - 0.02 * (b["socket_recess"] - 1.0)
    brow_y = -0.93 - 0.02 * (b["brow_shelf"] - 1.0)
    cheek_y = -0.50 + 0.10 * b["cheek_turn_y"]
    muzzle_y = -0.88 - 0.03 * (b["muzzle"] - 1.0)
    chin_y = -0.75 - 0.03 * (b["chin_forward"] - 1.0)  # v36 chin behind mouth
    temple_x = 0.97 * (0.96 + 0.04 * b["temple_x"])
    # v25 shape taper (Bruk review PNGs): lower rings narrow
    # chin<jaw<cheek<temple, back column rounds in below the
    # occiput, jaw angle rises so the underside slopes up to
    # the ear. v24 lower rings stayed near full width/depth,
    # reading as a jaw slab + vertical side/back wall.
    def back(x1, y1, x2, y2, x3, y3, y4):
        return {"side_back": (x1, y1), "back_oblique": (x2, y2),
                "back_edge": (x3, y3), "back_center": (0.0, y4)}
    # v30 guide profile silhouette (Bruk v29: "didn't
    # change" -- sideburn triangle, jaw underside slab,
    # neck step, cheek bands, profile not the red outline).
    # Root cause: ring topology forced the BACK column
    # down to chin height at full occiput depth, so the
    # lower head was a slab overhanging a narrow neck, and
    # stacked rings (jaw_angle/mouth/nose_base) banded the
    # side wall. Now the lower head is FOUR rings whose
    # z rises front->side->back along the guide outline:
    # chin front point low, diagonal jawline up-back to
    # the jaw angle under the ear, back column ending at
    # the nape where the neck takes over, throat diagonal
    # from chin underside to the neck front. Between the
    # jawline ring and the cheekbone ring there is ONE
    # facet band = the angular cheek plane (mouth/nose
    # seat on it by surface sampling).
    jawline_z = 0.090 + 0.30 * (b["jaw_angle_z"] - 0.155)
    return [
        # v35 wireframe: NO chin_underside ring. The
        # chin_box -> jaw_crease band is the ONE diagonal
        # underside plane chin->jaw angle in profile.
        # Chin box: narrow front point, underside plane
        # running up-back under the jawline.
        ("chin_box", 0.000, 0.68, 0.60, 0.00, chin_y,
         {"front_inner": (chin_x, chin_y + 0.02),
          "eye_socket": (0.48, -0.66),
          "infraorbital": (0.60, -0.50),
          "cheekbone": (0.55, -0.32),
          "temple_front": (0.58, -0.08),
          "side_mid": (jaw_x * 0.72, 0.14),  # v36 tucked underside
          **back(0.52, 0.26, 0.42, 0.34, 0.26, 0.40, 0.42)}),
        # Jawline ring = the red outline: front under the
        # chin, side = jaw angle under the ear (z-frac
        # ~0.35, ear bottom 0.36), back = nape junction
        # (z-frac ~0.38) where neck back goes vertical.
        ("jaw_crease", jawline_z, 0.88, 0.80, 0.00, -0.88,
         {"front_inner": (0.34, -0.81),
          # mouth corners wrap back round the muzzle
          "eye_socket": (0.55, -0.47),
          "infraorbital": (0.70, -0.40),
          "cheekbone": (0.82, -0.38),
          "temple_front": (0.88, -0.10),
          # v31 jaw angle under the ear (y 0.38 pointed
          # back behind the ear = profile spike), nape
          # tapered in/down toward the neck back.
          "side_mid": (jaw_x, 0.29),
          # v32 back wedge removed: back column tapers
          # to neck width/depth, nape inset from (not
          # proud of) the vertical neck back, hair nape
          # edge (0.40 HH) above the junction.
          **back(0.68, 0.38, 0.52, 0.47, 0.30, 0.54, 0.56)}),
        # v35 wireframe horizontal levels: mouth and
        # nose-base rows across the cheek plane (large
        # quads in head_mesh; v36 no face diagonals), interpolated
        # on the v34 cheek surface so silhouette/features
        # do not move -- topology lines only.
        ("mouth_level", 0.210, 0.94, 0.92, 0.00, -0.87,
         {"front_inner": (0.33, -0.82),
          "eye_socket": (0.54, -0.62),
          "infraorbital": (0.70, -0.52),
          "cheekbone": (0.86, -0.42),
          "temple_front": (0.92, -0.12),
          "side_mid": (jaw_x * 0.99, 0.14),
          **back(0.78, 0.44, 0.62, 0.62, 0.38, 0.72, 0.74)}),
        ("nose_base_level", 0.360, 0.98, 0.97, 0.00, -0.83,
         {"front_inner": (0.32, -0.81),
          "eye_socket": (0.52, -0.74),
          "infraorbital": (0.70, -0.66),
          "cheekbone": (cheek_x * 0.98, cheek_y - 0.02),
          "temple_front": (temple_x, -0.15),
          "side_mid": (0.93, 0.08),
          **back(0.88, 0.52, 0.72, 0.76, 0.42, 0.90, 0.92)}),
        # Cheekbone projection + infraorbital rim.
        ("cheekbone", 0.440, 1.00, 0.99, 0.00, -0.81,
         {"front_inner": (0.32, -0.80),
          "eye_socket": (0.50, -0.81),
          "infraorbital": (0.70, -0.76),
          "cheekbone": (cheek_x, cheek_y),
          "temple_front": (temple_x, -0.16),
          "side_mid": (0.925, 0.02)}),  # v31 flush w/ square jaw
        ("lower_socket", 0.500, 0.98, 1.00, 0.00, -0.85,
         {"eye_socket": (0.47, socket_y - 0.03),
          "infraorbital": (0.68, -0.74),
          "cheekbone": (cheek_x * 0.95, cheek_y + 0.02),
          "temple_front": (temple_x, -0.15),
          "side_mid": (0.93, 0.16)}),
        # Eye seated INSIDE the socket hollow.
        ("eye_socket", 0.530, 0.97, 1.00, 0.00, -0.88,
         {"front_inner": (0.26, -0.87),
          "eye_socket": (0.47, socket_y),
          "infraorbital": (0.67, -0.72),
          "cheekbone": (cheek_x * 0.93, cheek_y + 0.03),
          "temple_front": (temple_x, -0.14),
          "side_mid": (0.93, 0.16)}),
        ("upper_socket", 0.575, 0.97, 1.00, 0.00, -0.92,
         {"eye_socket": (0.47, socket_y - 0.07),
          "infraorbital": (0.68, -0.76),
          "cheekbone": (cheek_x * 0.93, cheek_y + 0.03),
          "temple_front": (temple_x, -0.14),
          "side_mid": (0.94, 0.16)}),
        # Brow shelf row forward of socket and forehead.
        ("brow_shelf", 0.605, 0.98, 1.00, 0.00, brow_y - 0.02,
         {"front_inner": (0.26, brow_y - 0.01),
          "eye_socket": (0.47, brow_y),
          "infraorbital": (0.68, -0.80),
          "cheekbone": (cheek_x * 0.94, cheek_y + 0.02),
          "temple_front": (temple_x, -0.15),
          "side_mid": (0.95, 0.16)}),
        ("forehead_low", 0.660, 0.97, 1.00, 0.01, -0.90,
         {"eye_socket": (0.47, -0.86),
          "infraorbital": (0.68, -0.76),
          "cheekbone": (cheek_x * 0.94, cheek_y + 0.04),
          "temple_front": (temple_x, -0.13),
          "side_mid": (0.95, 0.17)}),
        ("forehead", 0.760, 0.95, 0.99, 0.03, -0.86,
         {"eye_socket": (0.47, -0.82),
          "cheekbone": (cheek_x * 0.92, cheek_y + 0.07),
          "temple_front": (temple_x * 0.98, -0.11),
          "side_mid": (0.94, 0.18)}),
        ("cranium", 0.860, 0.92, 0.97, 0.06, -0.74,
         {"temple_front": (temple_x * 0.94, -0.08),
          "side_mid": (0.90, 0.20)}),
        ("skull_top", 0.940, 0.78, 0.86, 0.09, -0.52, {}),
        ("crown", 1.000, 0.44, 0.58, 0.13, -0.24, {}),
    ]


VOLUMES = ("skull", "brow_shelf", "eye_socket", "cheekbone",
           "upper_jaw_muzzle", "mandible", "chin_box", "nose")

# v27 diagonal jawline (Bruk v26: crease was only an
# underside shadow band, no defined line). Root cause: the
# rings were HORIZONTAL, so the jaw border sat at one z all
# the way round -- a stripe, never a line. A real jawline
# runs diagonally: ear/jaw-angle high and wide, chin low
# and narrow. Lower rings now TILT: z rises by ring tilt x
# station factor (0 at front centre, 1 at the ear column,
# easing round the back), so the crease ring itself is the
# straight diagonal silhouette edge ear->chin, with the
# masseter plane above it and the tucked underside below.
# v30: tilt keeps rising round the back (nape highest)
# instead of easing down -- the back column must END at
# the nape/neck junction, not descend to the chin.
_STATION_TILT = {
    "front_center": 0.00, "front_inner": 0.12,
    "eye_socket": 0.34, "infraorbital": 0.55,
    "cheekbone": 0.76, "temple_front": 0.92,
    # v31 back tilt eases: nape rounds down to the neck
    # instead of ending in a pointed wedge behind the ear.
    # v32 back column rises to the nape junction just
    # under the hair edge, throat recessed behind the
    # jawline diagonal -- no underside band/wedge.
    "side_mid": 1.00, "side_back": 1.08,
    "back_oblique": 1.18, "back_edge": 1.25,
    "back_center": 1.25,
}
_RING_TILT = {
    # v34: chin_box side/back rises to just under the
    # jawline (band 22mm -> ~9mm, in throat shadow, not a
    # dark strip); front chin stays low/flat.
    "chin_box": 0.300,  # v36 side/back just under jawline
    "jaw_crease": 0.235,
}


def _surface_y(verts, faces, x, z):
    """Front-surface y at (x, z): ray from -Y into the mesh."""
    best = None
    for f in faces:
        tris = [(f[0], f[1], f[2])]
        if len(f) > 3:
            tris.append((f[0], f[2], f[3]))
        for tri in tris:
            (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = \
                (verts[i] for i in tri)
            den = (z2 - z3) * (x1 - x3) + (x3 - x2) * (z1 - z3)
            if abs(den) < 1e-14:
                continue
            a = ((z2 - z3) * (x - x3) + (x3 - x2) * (z - z3)) / den
            bb = ((z3 - z1) * (x - x3) + (x1 - x3) * (z - z3)) / den
            c = 1 - a - bb
            if a >= -1e-9 and bb >= -1e-9 and c >= -1e-9:
                y = a * y1 + bb * y2 + c * y3
                if best is None or y < best:
                    best = y
    return best


def surface_y_at(m, x, z, plan=None):
    plan = plan or head_mesh(m)
    y = _surface_y(plan["verts"], plan["faces"], x, z)
    if y is not None:
        return y
    front = [p for p in plan["verts"] if p[1] < 0]
    nearest = min(front, key=lambda p: (p[0] - x) ** 2
                  + (p[2] - z) ** 2)
    return nearest[1]


def front_y_at(m, z_frac: float, x: float = 0.0) -> float:
    return surface_y_at(m, x, m.z_chin + z_frac * m.head_height)


def _band_half_width(verts, m, z_lo, z_hi, y_max=None):
    hh = m.head_height
    pts = [abs(p[0]) for p in verts
           if z_lo <= (p[2] - m.z_chin) / hh <= z_hi
           and (y_max is None or p[1] <= y_max)]
    return max(pts) if pts else 0.0


def head_mesh(m) -> dict:
    """Board head from distinct anatomical volumes (v24)."""
    b = bone_params(m)
    hw, hd, hh = m.head_width / 2, m.head_depth / 2, m.head_height
    rings = _rings(m, b)
    # Full station loop: half stations + mirrored interior.
    loop = list(range(len(STATIONS))) + \
        list(range(len(STATIONS) - 2, 0, -1))
    signs = [1] * len(STATIONS) + [-1] * (len(STATIONS) - 2)
    verts, faces, ring_idx, grid = [], [], [], {}
    for r, (name, z_frac, width, depth, shift, front_y,
            overrides) in enumerate(rings):
        ring = []
        for s_idx, sign in zip(loop, signs):
            s_name, base_x, base_y = STATIONS[s_idx]
            if s_name in overrides:
                x_f, y_f = overrides[s_name]
            elif s_idx == 0:
                x_f, y_f = 0.0, front_y
            else:
                x_f, y_f = base_x * width, shift + base_y * depth
            idx = len(verts)
            z_eff = z_frac + _RING_TILT.get(name, 0.0) \
                * _STATION_TILT[s_name]
            verts.append((sign * x_f * hw, y_f * hd,
                          m.z_chin + z_eff * hh))
            ring.append(idx)
            if sign > 0:
                grid[(name, s_name)] = verts[idx]
        ring_idx.append(ring)
    n = len(loop)
    for r in range(len(ring_idx) - 1):
        for i in range(n):
            j = (i + 1) % n
            # v36: LARGE QUAD planes. v35 split every
            # face quad on a diagonal; flat shading then
            # gave each half its own normal and the face
            # read crumpled in Bruk's screenshot. Diagonals
            # belong only to hair back/top (guide), never
            # to the face/head/neck.
            a, b = ring_idx[r][i], ring_idx[r][j]
            c, d = ring_idx[r + 1][j], ring_idx[r + 1][i]
            faces.append((a, b, c, d))
    # Chin underside + crown caps (fans inside the silhouette).
    chin_c = len(verts)
    # v36 jaw brown-box fix: v35 cap centre sat at chin
    # bottom/front, so its fan made a huge dark downward-
    # facing box under the jaw in profile. Centre now
    # sits up/back inside the neck volume; the fan is a
    # tucked throat closure behind the jawline, while
    # chin_box front (z-frac 0) keeps exact head bounds.
    verts.append((0.0, 0.28 * hd, m.z_chin + 0.17 * hh))
    for i in range(n):
        faces.append((chin_c, ring_idx[0][(i + 1) % n],
                      ring_idx[0][i]))
    crown_c = len(verts)
    verts.append((0.0, 0.16 * hd, m.z_crown))
    for i in range(n):
        faces.append((crown_c, ring_idx[-1][i],
                      ring_idx[-1][(i + 1) % n]))
    verts = symmetrise(verts)
    # Re-read grid after symmetrise (x signs preserved exactly).
    jaw_weights = []
    for x, y, z in verts:
        z_frac = (z - m.z_chin) / hh
        low = 1 - _smoothstep(0.05, 0.34, z_frac)
        front = _smoothstep(0.2, -0.6, y / hd)
        jaw_weights.append(round(0.55 * low * (0.55 + 0.45 * front),
                                 6))
    plan = {
        "verts": verts, "faces": faces, "bones": b,
        "method": "anatomical_volumes_planar",
        "volumes": list(VOLUMES),
        "stations": [s[0] for s in STATIONS],
        "ring_names": [r[0] for r in rings],
        # v35 wireframe grid: named vertical columns x
        # horizontal levels (centre/nose-side/cheek/temple
        # x chin/mouth/nose-base/eye/brow).
        "face_columns": ["front_center", "front_inner",
                         "cheekbone", "temple_front"],
        "face_levels": ["chin_box", "mouth_level",
                        "nose_base_level", "eye_socket",
                        "brow_shelf"],
        "triangulated": False,  # v36 quad face planes
        "quad_face_count": sum(1 for f in faces if len(f) == 4),
        "cap_triangle_count": sum(1 for f in faces if len(f) == 3),
        "pulls": list(VOLUMES),  # compat: named construction steps
        "cage_vertex_count": len(verts),
        "cage_face_count": len(faces),
        "vertex_count": len(verts), "face_count": len(faces),
        "jaw_weights": jaw_weights, "grid": grid,
    }
    plan["landmarks"] = _landmarks(m, plan)
    plan["front_profile"] = [
        (frac, surface_y_at(m, 0.0, m.z_chin + frac * hh, plan))
        for frac in (0.06, 0.21, 0.36, 0.44, 0.53, 0.605, 0.74,
                     0.86)]
    return plan


def _landmarks(m, plan):
    verts, grid = plan["verts"], plan["grid"]
    hh, hd = m.head_height, m.head_depth / 2

    def surf(x, z):
        return surface_y_at(m, x, z, plan)

    def widest(z_lo, z_hi, y_lo=None, y_hi=None):
        pts = [p for p in verts
               if z_lo <= (p[2] - m.z_chin) / hh <= z_hi
               and (y_lo is None or p[1] >= y_lo)
               and (y_hi is None or p[1] <= y_hi) and p[0] >= 0]
        return max(pts, key=lambda p: p[0]) if pts else (0, 0, 0)

    brow_z = m.z_chin + 0.605 * hh
    forehead_z = m.z_chin + 0.74 * hh
    chin_z = m.z_chin + 0.06 * hh
    nose = nose_mesh(m, plan)
    return {
        "brow_shelf": grid[("brow_shelf", "eye_socket")],
        "glabella": (0.0, surf(0.0, m.eye_z), m.eye_z),
        "socket": grid[("eye_socket", "eye_socket")],
        "forehead": (0.0, surf(0.0, forehead_z), forehead_z),
        "forehead_side": (m.eye_center_x,
                          surf(m.eye_center_x, forehead_z),
                          forehead_z),
        "temple_mid": widest(0.64, 0.76, y_lo=-0.4 * hd,
                             y_hi=0.4 * hd),
        "temple_front": grid[("forehead", "temple_front")],
        "temple_back": widest(0.64, 0.76, y_lo=0.2 * hd),
        "cheekbone": grid[("cheekbone", "cheekbone")],
        "cheek_hollow": grid[("jaw_crease", "cheekbone")],  # v30 cheek plane foot
        "infraorbital": grid[("cheekbone", "infraorbital")],
        "muzzle": (0.0, surf(0.0, m.mouth_z), m.mouth_z),
        "mouth_corner": (m.mouth_width / 2,
                         surf(m.mouth_width / 2, m.mouth_z),
                         m.mouth_z),
        "masseter": widest(0.18, 0.32, y_hi=0.0),
        "jaw_angle": grid[("jaw_crease", "side_mid")],  # v30 jawline ring
        "jaw_crease": grid[("jaw_crease", "side_mid")],
        "jaw_crease_front": grid[("jaw_crease",
                                  "front_inner")],
        "jaw_crease_cheek": grid[("jaw_crease",
                                  "cheekbone")],
        "jaw_body": grid[("chin_box", "side_mid")],  # v29 band collapsed
        "masseter_side": grid[("cheekbone", "side_mid")],  # v30 cheek plane top
        "jaw_underside": min((p for p in verts if p[1] > 0),
                             key=lambda p: p[2]),
        "chin": (0.0, surf(0.0, chin_z), chin_z),
        "chin_box_side": grid[("chin_box", "front_inner")],
        "nose_bridge": nose["landmarks"]["bridge"],
        "nose_tip": nose["landmarks"]["tip"],
        "nose_base": nose["landmarks"]["base"],
        "nose_side": nose["landmarks"]["wing"],
        "nose_underside": nose["landmarks"]["underside"],
        "occiput": max(verts, key=lambda p: p[1]),
        "crown": max(verts, key=lambda p: p[2]),
    }


def nose_mesh(m, plan=None) -> dict:
    """Integrated nose volume: bridge/side walls/tip/wings/base.

    Horizontal sections, each a 7-point arc across the nose
    (wing root -> side wall -> ridge -> side wall -> wing
    root) with the root sunk into the maxilla surface; the
    lowest section tucks back/up as the underside, so the
    nose hangs over the philtrum instead of ending in a slab.
    """
    hh = m.head_height
    # (z, half-width scale, projection scale, root sink)
    sections = [
        (m.nose_bridge_z + hh * 0.03, 0.26, 0.05),
        (m.nose_bridge_z, 0.32, 0.22),
        ((m.nose_bridge_z + m.nose_tip_z) / 2, 0.38, 0.62),
        (m.nose_tip_z, 0.48, 1.00),  # v34 smaller angular tip
        (m.nose_base_z + hh * 0.012, 0.74, 0.78),   # wings widest
        (m.nose_base_z, 0.68, 0.52),                # underside turn
        (m.nose_base_z - hh * 0.028, 0.46, 0.18),   # tucked under
    ]
    # Arc across: (x / half-width, y from ridge toward root)
    arc = [(-1.0, 1.0), (-0.82, 0.45), (-0.45, 0.12), (0.0, 0.0),
           (0.45, 0.12), (0.82, 0.45), (1.0, 1.0)]
    verts, faces, rings = [], [], []
    for z, w_scale, proj in sections:
        face_y = surface_y_at(m, 0.0, z, plan) if plan else \
            front_y_at(m, (z - m.z_chin) / hh)
        ridge_y = face_y - m.nose_projection * proj
        root_y = face_y + 0.010  # sunk into maxilla
        ring = []
        for fx, fy in arc:
            ring.append(len(verts))
            verts.append((fx * m.nose_width / 2 * w_scale,
                          ridge_y + fy * (root_y - ridge_y), z))
        rings.append(ring)
    for r in range(len(rings) - 1):
        for i in range(len(arc) - 1):
            faces.append((rings[r][i], rings[r][i + 1],
                          rings[r + 1][i + 1], rings[r + 1][i]))
    # Cap top (into glabella) and underside.
    for ring, flip in ((rings[0], True), (rings[-1], False)):
        c = len(verts)
        cx = sum(verts[i][0] for i in ring) / len(ring)
        cy = sum(verts[i][1] for i in ring) / len(ring) + 0.006
        cz = verts[ring[0]][2]
        verts.append((cx, cy, cz))
        for i in range(len(ring) - 1):
            faces.append((c, ring[i + 1], ring[i]) if flip
                         else (c, ring[i], ring[i + 1]))
    tip = verts[rings[3][3]]
    return {
        "verts": verts, "faces": faces,
        "landmarks": {
            "bridge": verts[rings[1][3]],
            "tip": tip,
            "base": verts[rings[5][3]],
            "wing": verts[rings[4][6]],
            "underside": verts[rings[6][3]],
        },
    }


def ear_mesh(m, sign, center_x) -> dict:
    """v36 simple prominent oval ear with recessed inner.

    Bruk v35 screenshot: four concentric triangulated
    loops folded like paper. This is three gentle oval
    loops only -- outer boundary sunk in the side wall,
    proud rim, smaller inner oval recessed a few mm --
    joined by QUADS, plus a centre fan. No steep folds,
    no diagonal creases; smooth-by-angle in the builder
    (Ear is not a flat object) keeps it a clean oval.
    """
    cy, cz = m.head_depth * 0.04, m.ear_z
    hw_, hh_ = m.ear_width / 2, m.ear_height / 2
    # (x offset from centre, loop scale) outer->rim->inner
    loops_spec = ((-0.004, 1.00), (0.007, 0.88),
                  (0.002, 0.52))
    verts, faces, loops = [], [], []
    segments = 10
    for dx, scale in loops_spec:
        loop = []
        for k in range(segments):
            a = 2 * math.pi * k / segments
            sy, sz = math.sin(a), math.cos(a)
            # Oval: fuller upper/back, narrower lobe.
            y_scale = scale * (0.92 + 0.08 * max(0.0, sz))
            loop.append(len(verts))
            verts.append((sign * (center_x + dx),
                          cy + sy * hw_ * y_scale,
                          cz + sz * hh_ * scale))
        loops.append(loop)
    for r in range(len(loops) - 1):
        for i in range(segments):
            j = (i + 1) % segments
            a, b = loops[r][i], loops[r][j]
            c, d = loops[r + 1][j], loops[r + 1][i]
            faces.append((a, b, c, d) if sign > 0
                         else (a, d, c, b))
    centre = len(verts)
    verts.append((sign * (center_x + 0.001), cy, cz))
    back = len(verts)
    verts.append((sign * (center_x - 0.010), cy, cz))
    for i in range(segments):
        j = (i + 1) % segments
        faces.append((centre, loops[-1][j], loops[-1][i])
                     if sign > 0 else
                     (centre, loops[-1][i], loops[-1][j]))
        faces.append((back, loops[0][i], loops[0][j])
                     if sign > 0 else
                     (back, loops[0][j], loops[0][i]))
    return {"verts": verts, "faces": faces,
            "rim_x": center_x + 0.007,
            "cavity_x": center_x + 0.001,
            "inner_x": center_x + 0.002,
            "loop_count": len(loops_spec),
            "quad_face_count": sum(
                1 for f in faces if len(f) == 4)}

def head_planes(m) -> dict:
    """Compatibility entry point: the board head plan."""
    return head_mesh(m)


def head_audit(m) -> dict:
    plan = head_mesh(m)
    verts, lm = plan["verts"], plan["landmarks"]
    hd, hh = m.head_depth / 2, m.head_height
    keys = {(round(p[0], 9), round(p[1], 9), round(p[2], 9))
            for p in verts}
    symmetry_error = 0.0
    for x, y, z in verts:
        if (round(-x, 9), round(y, 9), round(z, 9)) not in keys:
            symmetry_error = max(symmetry_error, abs(x))
    return {
        "method": plan["method"],
        "volumes": plan["volumes"],
        "station_count": len(plan["stations"]) * 2 - 2,
        "ring_count": len(plan["ring_names"]),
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
        "cheekbone_half_width": lm["cheekbone"][0],
        "cheek_hollow_half_width": lm["cheek_hollow"][0],
        "cheekbone_projection_m":
            lm["cheek_hollow"][1] - lm["cheekbone"][1],
        "jaw_angle_half_width": lm["jaw_angle"][0],
        "jaw_angle_z_frac": (lm["jaw_angle"][2] - m.z_chin) / hh,
        "jaw_angle_depth": lm["jaw_angle"][1],
        "jaw_diagonal_rise_m": lm["jaw_angle"][2] - lm["chin"][2],
        "jaw_diagonal_run_m": lm["jaw_angle"][1] - lm["chin"][1],
        "chin_half_width": lm["chin_box_side"][0],
        "temple_half_width": _band_half_width(verts, m, 0.64, 0.76),
        "chin_forward_of_jaw_underside_m":
            lm["jaw_underside"][1] - lm["chin"][1],
        "nose_tip_forward_of_brow_m":
            lm["brow_shelf"][1] - lm["nose_tip"][1],
        "nose_underside_recess_m":
            lm["nose_underside"][1] - lm["nose_tip"][1],
        "mouth_curvature_m":
            lm["mouth_corner"][1] - lm["muzzle"][1],
        "mouth_front_y": lm["muzzle"][1],
        "chin_front_y": lm["chin"][1],
        "brow_front_y": lm["brow_shelf"][1],
        # v25 taper audit: distinct temple/cheek/jaw/chin
        # widths, underside slope, rounded lower occiput.
        "chin_jaw_ratio": lm["chin_box_side"][0]
        / max(lm["jaw_angle"][0], 1e-9),
        "jaw_cheek_ratio": lm["jaw_angle"][0]
        / max(lm["cheekbone"][0], 1e-9),
        "side_mid_widths": {
            **{name: plan["grid"][(name, "side_mid")][0]
               for name in ("chin_box", "jaw_crease",
                            "cheekbone", "eye_socket",
                            "forehead")},
            # v30 merged rings keep audit names
            "jaw_angle": plan["grid"][("jaw_crease",
                                       "side_mid")][0],
            "jaw_body": plan["grid"][("chin_box",
                                      "side_mid")][0],
            "cheek_hollow": plan["grid"][("jaw_crease",
                                          "cheekbone")][0]},
        "lower_occiput_y": plan["grid"][("jaw_crease",
                                         "back_center")][1],
        # v30 guide silhouette points (z-fracs): jaw angle
        # under the ear, nape junction, throat back.
        "jaw_angle_side_z_frac":
            (lm["jaw_angle"][2] - m.z_chin) / hh,
        "nape_z_frac": (plan["grid"][("jaw_crease",
                                      "back_center")][2]
                        - m.z_chin) / hh,
        "throat_back_z_frac":
            (plan["grid"][("chin_box",
                           "back_center")][2] - m.z_chin) / hh,
        "cheek_plane_bands": 3,  # v35 mouth/nose levels
        # v31: nape taper (occiput -> nape junction) and
        # chin width; profile spike was nape y close to
        # occiput at jaw height, behind the neck back.
        "nape_taper_m": lm["occiput"][1]
        - plan["grid"][("jaw_crease", "back_center")][1],
        "chin_width_m": 2 * lm["chin_box_side"][0],
        "occiput_y": lm["occiput"][1],
        "underside_slope": (lm["jaw_angle"][2] - lm["chin"][2])
        / max(lm["jaw_angle"][1] - lm["chin"][1], 1e-9),
        # v26 jawline definition: crease proud of the tucked
        # underside below and the masseter plane above, with
        # a hard facet-normal break across the crease.
        "jaw_crease_half_width": lm["jaw_crease"][0],
        "jaw_underside_tuck_m": lm["jaw_crease"][0]
        - lm["jaw_body"][0],
        "jaw_corner_drop_m": lm["masseter_side"][0]
        - lm["jaw_angle"][0],  # v30 cheek top vs jawline
        "jaw_plane_break_deg": _jaw_plane_break_deg(lm),
        # v27 diagonal jawline: crease edge rises ear-ward
        # and stands proud of the masseter above it, so it
        # is the silhouette edge, not a shadow stripe.
        "jaw_crease_side_z_frac":
            (lm["jaw_crease"][2] - m.z_chin) / hh,
        "jaw_crease_front_z_frac":
            (lm["jaw_crease_front"][2] - m.z_chin) / hh,
        "jawline_rise_m": lm["jaw_crease"][2]
        - lm["jaw_crease_front"][2],
        "jawline_silhouette_m": lm["jaw_crease"][0]
        - lm["masseter_side"][0],
        # v28 no-spike: crease excess over the jaw-angle
        # ring above it at the side column (v27 ~4.7mm
        # spike; diagonal edge should be ~flush).
        "jaw_crease_spike_m": lm["jaw_crease"][0]
        - lm["masseter_side"][0],
        # v32: underside band tuck, throat recess and
        # nape inset vs neck back (wedge = nape proud).
        "underside_band_tuck_m": lm["jaw_crease"][0]
        - plan["grid"][("chin_box", "side_mid")][0],
        "underside_band_height_m": lm["jaw_crease"][2]
        - plan["grid"][("chin_box", "side_mid")][2],
        "throat_recess_m":
            plan["grid"][("jaw_crease", "back_center")][1]
            - plan["grid"][("chin_box", "back_center")][1],
        "nape_inset_from_neck_back_m": m.neck_radius * 1.12
        - plan["grid"][("jaw_crease", "back_center")][1],
        # v35 wireframe topology proof.
        "face_columns": plan["face_columns"],
        "face_levels": plan["face_levels"],
        "face_level_z_fracs": [
            (plan["grid"][(lvl, "front_center")][2]
             - m.z_chin) / hh
            for lvl in plan["face_levels"]],
        "face_column_x": [
            plan["grid"][("mouth_level", col)][0]
            for col in plan["face_columns"]],
        "underside_bands": 1,  # chin_box->jaw_crease only
        "all_faces_triangles": all(
            len(f) == 3 for f in plan["faces"]),
        # v36 quad-plane proof + tucked jaw cap.
        "quad_face_count": plan["quad_face_count"],
        "cap_triangle_count": plan["cap_triangle_count"],
        "face_triangulated": plan["triangulated"],
        "underside_cap_z_frac": 0.17,
        "underside_cap_y": 0.28 * hd,
        "jaw_temple_spike_m":
            plan["grid"][("jaw_crease", "temple_front")][0]
            - plan["grid"][("cheekbone", "temple_front")][0],
    }


def _jaw_plane_break_deg(lm) -> float:
    """Angle between underside and masseter facet normals
    at the side_mid column across the jawline crease.
    0 = one smooth wall (v25 undefined jawline)."""
    def sub(a, b):
        return tuple(x - y for x, y in zip(a, b))

    def cross(a, b):
        return (a[1] * b[2] - a[2] * b[1],
                a[2] * b[0] - a[0] * b[2],
                a[0] * b[1] - a[1] * b[0])

    # Column direction (around the head, approx +Y at side)
    # crossed with the ring-to-ring direction gives the
    # facet normal of each band at side_mid.
    around = (0.0, 1.0, 0.0)
    under = cross(around, sub(lm["jaw_crease"],
                              lm["jaw_body"]))
    mass = cross(around, sub(lm["masseter_side"],
                             lm["jaw_crease"]))
    dot = sum(a * b for a, b in zip(under, mass))
    norm = math.sqrt(sum(a * a for a in under)
                     * sum(b * b for b in mass)) or 1.0
    return math.degrees(math.acos(max(-1.0, min(1.0,
                                                dot / norm))))
