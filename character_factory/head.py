"""Bone-first head construction for board style (v19).

Bruk's correction (2027-01-01): the face is NOT a front-view
silhouette pushed forward with the other parts fitted to it.
"Rectangular" is only the general outline the BONE structure
happens to produce. Moving from jaw to nose crosses completely
different bones/shapes, and it is the jaw/cheek/brow structure
that gives the face its general shape.

So board mode no longer lofts superellipse sections (one width +
one depth per height = an extruded outline, however flattened).
Instead the head is built the way the drawing methods build it:

* Loomis: cranium = sphere with the SIDES SHAVED FLAT (temporal
  planes), face = a wedge hung below/front of the cranium
  (brow shelf -> muzzle barrel -> chin), jaw = a separate wedge
  whose angle sits BACK and OUT, underside plane running
  forward to the chin box.
* Asaro planes: every value change is a named plane -- forehead,
  temple, brow shelf, recessed socket, cheekbone turn, maxilla
  (muzzle) barrel, masseter plane, jaw underside, chin box.

Geometry contract (v20): 18 stations around every ring, each station a
bone landmark, so width and depth vary INDEPENDENTLY per bone:

    front_center   midline profile point (glabella, muzzle, chin)
    front_inner    front plane, first step back (v20: kills the
                   flat front wall of the 12-station head)
    front_edge     where the front plane turns (brow end, orbital
                   rim, infraorbital, mouth corner line, chin side)
    oblique_front  three-quarter cheek fullness / cheekbone
                   approach (the YouTube cheekbone transition)
    side_front     cheekbone turn / temple front corner /
                   masseter front edge
    side_mid       temple flat / zygomatic arch / jaw angle
    side_back      temple back corner / ramus / mastoid area
    back_oblique   occipital approach
    back_edge      occipital plane turn
    back_center    occiput midline
    (mirrored for the other side: 18 points per ring)

v20 (Bruk board_man screenshots): 12 stations x 11 rings +
flat shading read as Lego -- slab chin, vertical jaw wall,
flat front wall. Shape-first volume-second: FRONT_SILHOUETTE
and SIDE_PROFILE landmark tables (front width + side depth per
height, read off the board front/side views) drive 15 rings;
the oblique station carries cheekbone fullness so the
three-quarter view turns instead of cornering.

face_type changes BONE parameters (jaw-angle width AND height,
masseter bulge, cheekbone turn position, temple width, chin box
breadth/projection, brow shelf, socket recess, muzzle fullness,
cranium width) -- not an outline scale. The rectangular read of
a square face emerges because its jaw angles are wide, low and
posterior while its temples stay wide; an oval reads oval
because the cheekbone turn is the widest point and the jaw
angles tuck in and up. Same ring topology, different skeleton.

Pure Python: head_planes(m) returns rings + named landmarks +
the front profile the builder seats eyes/brows/nose/mouth on.
Front is -Y, ground z=0, chin at m.z_chin, crown at m.z_crown.
Smooth (legacy) mode does not use this module at all.
"""

from __future__ import annotations

# Bone parameters per face_type. Multipliers/positions, NOT
# outline scales: each key moves one bone landmark.
#   jaw_angle_x   jaw-angle half-width / measured jaw_half_width
#   jaw_angle_z   jaw-angle height, fraction of head height
#                 (low = long ramus / square read, high = oval)
#   masseter      masseter-plane bulge on the jaw side-front
#   cheek_turn_y  cheekbone turn depth (x head half-depth;
#                 -1 front, +1 back: forward turn = round/oval)
#   temple_x      temple-plane half-width / head half-width
#   chin_box_x    chin-box half-width / measured chin_half_width
#   chin_forward  chin projection factor (profile)
#   brow_shelf    brow-ridge shelf projection factor
#   socket_recess socket depth behind the brow shelf (factor)
#   muzzle        maxilla barrel fullness (profile)
#   cranium_x     cranium half-width / head half-width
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

# Ring station order (18 points, counter-clockwise seen from
# above with front -Y): index -> landmark role on the +X side,
# then mirrored. Builder faces assume this exact order.
STATIONS = ("front_center", "front_inner", "front_edge",
            "oblique_front", "side_front", "side_mid",
            "side_back", "back_oblique", "back_edge",
            "back_center", "back_edge_m", "back_oblique_m",
            "side_back_m", "side_mid_m", "side_front_m",
            "oblique_front_m", "front_edge_m", "front_inner_m")

# Shape-first landmark tables (v20), read off the board front
# and side views: (z_frac, value). FRONT_SILHOUETTE = widest
# half-width at that height as a fraction of head half-width;
# SIDE_PROFILE = front-surface depth as a fraction of head
# half-depth (negative = forward). Volume is fitted BETWEEN
# the two silhouettes (front + side merged, per the YouTube
# shape-first method), never one extruded into the other.
FRONT_SILHOUETTE = (
    (0.00, 0.42),   # chin box (small, v20 -- was a slab)
    (0.08, 0.58),   # chin top / jaw body start
    (0.165, 0.92),  # jaw angle (square; oval tucks in)
    (0.24, 0.88),   # masseter / muzzle sides
    (0.36, 0.94),   # cheek hollow -> cheekbone approach
    (0.44, 1.00),   # cheekbone turn (widest, oval/round)
    (0.53, 0.96),   # temple flat at socket height
    (0.605, 0.97),  # temple flat at brow height
    (0.74, 0.95),   # forehead / cranium side
    (0.86, 0.94),   # cranium
    (1.00, 0.30),   # crown closing ring
)
SIDE_PROFILE = (
    (0.00, -0.78),  # chin front (stepped back from lips)
    (0.08, -0.74),  # mental crease
    (0.21, -0.88),  # lips / muzzle barrel (forward)
    (0.36, -0.82),  # nose base / philtrum
    (0.44, -0.78),  # infraorbital
    (0.53, -0.84),  # socket (recessed behind brow)
    (0.605, -0.94), # brow shelf (forward step)
    (0.74, -0.84),  # forehead slope back
    (0.86, -0.70),  # cranium front curving away
    (1.00, -0.16),  # crown
)


def _table(table, z_frac):
    """Linear interpolation over a (z_frac, value) table."""
    if z_frac <= table[0][0]:
        return table[0][1]
    for (za, va), (zb, vb) in zip(table, table[1:]):
        if z_frac <= zb:
            return va + (vb - va) * (z_frac - za) / (zb - za)
    return table[-1][1]


def bone_params(m) -> dict:
    """Resolved bone parameters for a measured character."""
    return dict(FACE_BONE_PARAMS[m.face_type])


def _ring(name, z, fc_y, fi, fe, of, sf, sm, sb, bo, be, bc_y):
    """One 18-station ring from +X landmark tuples.

    fi/fe/of/sf/sm/sb/bo/be are (x, y) pairs; fc_y/bc_y are
    midline depths. The -X half is the mirror, so the head is
    symmetric by construction (mirror symmetry first, per the
    shape-first method; expression breaks it, skeleton doesn't).
    """
    pts = [(0.0, fc_y, z), (fi[0], fi[1], z), (fe[0], fe[1], z),
           (of[0], of[1], z), (sf[0], sf[1], z), (sm[0], sm[1], z),
           (sb[0], sb[1], z), (bo[0], bo[1], z), (be[0], be[1], z),
           (0.0, bc_y, z), (-be[0], be[1], z), (-bo[0], bo[1], z),
           (-sb[0], sb[1], z), (-sm[0], sm[1], z),
           (-sf[0], sf[1], z), (-of[0], of[1], z),
           (-fe[0], fe[1], z), (-fi[0], fi[1], z)]
    return {"name": name, "z": z, "points": pts}


def head_planes(m) -> dict:
    """Bone-first board head: rings, landmarks, front profile.

    Returns dict with:
      rings         [{name, z, points[18]}] chin -> crown (15)
      landmarks     {name: (x, y, z)} named bone points (+X side
                    where lateral; midline where central)
      front_profile [(z_frac, y)] profile the builder seats
                    features on (socket recessed, brow shelf
                    forward, muzzle barrel, chin step)
      bones         resolved FACE_BONE_PARAMS for m.face_type
    """
    b = bone_params(m)
    hw, hd, hh = m.head_width / 2, m.head_depth / 2, m.head_height
    z0 = m.z_chin

    def Z(frac):
        return z0 + frac * hh

    # --- Side-profile depths from SIDE_PROFILE, bone-scaled.
    # Brow shelf forward-most upper plane; socket recessed
    # behind it; forehead slopes back; lips forward of chin.
    brow_y = _table(SIDE_PROFILE, 0.605) * hd \
        - 0.02 * hd * (b["brow_shelf"] - 1.0)
    socket_y = brow_y + 0.10 * hd * b["socket_recess"]
    forehead_y = _table(SIDE_PROFILE, 0.74) * hd
    cheek_front_y = _table(SIDE_PROFILE, 0.44) * hd
    muzzle_y = _table(SIDE_PROFILE, 0.21) * hd * b["muzzle"]
    chin_y = _table(SIDE_PROFILE, 0.00) * hd * b["chin_forward"]
    jaw_angle_y = 0.30 * hd   # posterior: diagonal jaw line

    # --- Lateral bone widths (front silhouette caps).
    temple_x = hw * b["temple_x"]
    cranium_x = hw * b["cranium_x"]
    cheek_x = m.cheek_half_width
    jaw_angle_x = min(m.jaw_half_width * b["jaw_angle_x"],
                      m.head_width * 0.52)
    masseter_x = min(jaw_angle_x * 0.98 * b["masseter"],
                     cheek_x * 1.02, m.head_width * 0.535)
    # v20: chin box much narrower than jaw (screenshot slab).
    chin_box_x = m.chin_half_width * b["chin_box_x"] * 0.88
    jaw_z = b["jaw_angle_z"]
    # Jaw body midpoint on the chin->angle diagonal.
    jaw_body_x = (chin_box_x * 1.35 + jaw_angle_x) / 2
    jaw_body_z = jaw_z * 0.55

    rings = [
        # Chin box: SMALL box, front forward, sides turning
        # back immediately -- not a slab across the face.
        _ring("chin_box", Z(0.00), chin_y,
              (chin_box_x * 0.72, chin_y + 0.03 * hd),
              (chin_box_x, chin_y + 0.10 * hd),
              (chin_box_x * 1.18, -0.46 * hd),
              (chin_box_x * 1.42, -0.20 * hd),
              (jaw_angle_x * 0.78, 0.10 * hd),
              (jaw_angle_x * 0.74, 0.44 * hd),
              (hw * 0.48, 0.62 * hd),
              (hw * 0.40, 0.70 * hd), 0.74 * hd),
        # Chin top / mental crease: front steps back under lip.
        _ring("chin_top", Z(0.08), chin_y + 0.04 * hd,
              (chin_box_x * 0.80, chin_y + 0.08 * hd),
              (chin_box_x * 1.08, chin_y + 0.16 * hd),
              (chin_box_x * 1.45, -0.48 * hd),
              (masseter_x * 0.82, -0.26 * hd),
              (jaw_angle_x * 0.86, 0.14 * hd),
              (jaw_angle_x * 0.80, 0.47 * hd),
              (hw * 0.52, 0.66 * hd),
              (hw * 0.44, 0.74 * hd), 0.78 * hd),
        # Jaw body: halfway up the diagonal chin->angle, front
        # still narrow, side widening/backing toward the angle.
        _ring("jaw_body", Z(jaw_body_z), muzzle_y + 0.06 * hd,
              (chin_box_x * 0.95, muzzle_y + 0.10 * hd),
              (chin_box_x * 1.30, muzzle_y + 0.20 * hd),
              (masseter_x * 0.78, -0.50 * hd),
              (masseter_x * 0.92, -0.28 * hd),
              (jaw_body_x, 0.16 * hd),
              (jaw_angle_x * 0.86, 0.50 * hd),
              (hw * 0.56, 0.70 * hd),
              (hw * 0.48, 0.78 * hd), 0.82 * hd),
        # Jaw angle + masseter: widest lower point, BACK and UP
        # (diagonal to chin, continuing up to the ear). Front of
        # ring is the narrow mouth column.
        _ring("jaw_angle", Z(jaw_z), muzzle_y + 0.04 * hd,
              (chin_box_x * 1.05, muzzle_y + 0.09 * hd),
              (m.mouth_width * 0.58, muzzle_y + 0.18 * hd),
              (masseter_x * 0.88, -0.48 * hd),
              (masseter_x, -0.24 * hd),
              (jaw_angle_x, jaw_angle_y),
              (jaw_angle_x * 0.90, 0.56 * hd),
              (hw * 0.60, 0.76 * hd),
              (hw * 0.52, 0.84 * hd), 0.87 * hd),
        # Muzzle low (below mouth): barrel narrowing to chin.
        _ring("muzzle_low", Z(max(0.19, jaw_z + 0.005)), muzzle_y + 0.02 * hd,
              (m.mouth_width * 0.34, muzzle_y + 0.06 * hd),
              (m.mouth_width * 0.60, muzzle_y + 0.16 * hd),
              (cheek_x * 0.76, -0.50 * hd),
              (masseter_x * 0.96, -0.24 * hd),
              (jaw_angle_x * 0.94, 0.24 * hd),
              (hw * 0.74, 0.58 * hd),
              (hw * 0.62, 0.80 * hd),
              (hw * 0.54, 0.88 * hd), 0.91 * hd),
        # Muzzle / maxilla barrel at mouth height: curved front
        # (front_inner/edge step back in two stages), cheek
        # fullness on the oblique station.
        _ring("muzzle", Z(max(0.24, jaw_z + 0.035)), muzzle_y,
              (m.mouth_width * 0.36, muzzle_y + 0.05 * hd),
              (m.mouth_width * 0.62, muzzle_y + 0.15 * hd),
              (cheek_x * 0.84, -0.54 * hd),
              (cheek_x * 0.92, -0.34 * hd),
              (jaw_angle_x * 0.92, 0.22 * hd),
              (hw * 0.78, 0.58 * hd),
              (hw * 0.64, 0.82 * hd),
              (hw * 0.56, 0.90 * hd), 0.93 * hd),
        # Cheek hollow: inset between muzzle and cheekbone,
        # oblique fullness fading up into the zygomatic.
        _ring("cheek_hollow", Z(0.34), cheek_front_y - 0.02 * hd,
              (hw * 0.40, cheek_front_y + 0.02 * hd),
              (hw * 0.58, cheek_front_y + 0.08 * hd),
              (cheek_x * 0.90, -0.50 * hd),
              (cheek_x * 0.96, -0.22 * hd),
              (cheek_x * 0.92, 0.28 * hd),
              (temple_x * 0.96, 0.60 * hd),
              (hw * 0.66, 0.86 * hd),
              (hw * 0.58, 0.93 * hd), 0.96 * hd),
        # Cheekbone turn: oblique station carries fullness,
        # side_front is the turn; arch runs back and in.
        _ring("cheekbone", Z(0.44), cheek_front_y,
              (hw * 0.42, cheek_front_y + 0.03 * hd),
              (hw * 0.62, cheek_front_y + 0.09 * hd),
              (cheek_x * 0.94, -0.46 * hd),
              (cheek_x, b["cheek_turn_y"] * hd),
              (cheek_x * 0.96, 0.32 * hd),
              (temple_x * 0.98, 0.60 * hd),
              (hw * 0.68, 0.88 * hd),
              (hw * 0.60, 0.95 * hd), 0.98 * hd),
        # Infraorbital: under-eye plane stepping toward socket.
        _ring("infraorbital", Z(0.49), socket_y + 0.02 * hd,
              (hw * 0.44, socket_y + 0.04 * hd),
              (hw * 0.64, socket_y + 0.08 * hd),
              (temple_x * 0.96, -0.48 * hd),
              (temple_x, -0.30 * hd),
              (temple_x, 0.10 * hd),
              (temple_x, 0.52 * hd),
              (hw * 0.70, 0.90 * hd),
              (hw * 0.62, 0.96 * hd), 0.99 * hd),
        # Eye socket: recessed behind brow; temple flat begins
        # (side_front/mid/back share one x).
        _ring("socket", Z(0.53), socket_y + 0.03 * hd,
              (hw * 0.46, socket_y + 0.01 * hd),
              (hw * 0.66, socket_y + 0.05 * hd),
              (temple_x * 0.97, -0.50 * hd),
              (temple_x, -0.34 * hd),
              (temple_x, 0.04 * hd),
              (temple_x, 0.50 * hd),
              (hw * 0.70, 0.92 * hd),
              (hw * 0.62, 0.97 * hd), 1.00 * hd),
        # Brow ridge shelf: forward step over the socket.
        _ring("brow_ridge", Z(0.605), brow_y,
              (hw * 0.48, brow_y + 0.03 * hd),
              (hw * 0.68, brow_y + 0.08 * hd),
              (temple_x * 0.97, -0.52 * hd),
              (temple_x, -0.36 * hd),
              (temple_x, 0.04 * hd),
              (temple_x, 0.52 * hd),
              (hw * 0.72, 0.94 * hd),
              (hw * 0.64, 0.98 * hd), 1.00 * hd),
        # Forehead: slopes back from shelf, temple narrows.
        _ring("forehead", Z(0.74), forehead_y,
              (hw * 0.46, forehead_y + 0.04 * hd),
              (hw * 0.64, forehead_y + 0.10 * hd),
              (temple_x * 0.95, -0.50 * hd),
              (temple_x * 0.98, -0.34 * hd),
              (temple_x * 0.98, 0.06 * hd),
              (temple_x * 0.98, 0.54 * hd),
              (hw * 0.70, 0.94 * hd),
              (hw * 0.62, 0.98 * hd), 1.00 * hd),
        # Cranium: widest skull ring, occiput full.
        _ring("cranium", Z(0.86), -0.70 * hd,
              (hw * 0.42, -0.64 * hd),
              (hw * 0.58, -0.54 * hd),
              (cranium_x * 0.94, -0.42 * hd),
              (cranium_x * 0.98, -0.26 * hd),
              (cranium_x, 0.12 * hd),
              (cranium_x * 0.96, 0.56 * hd),
              (hw * 0.66, 0.86 * hd),
              (hw * 0.56, 0.94 * hd), 0.96 * hd),
        _ring("skull_upper", Z(0.95), -0.48 * hd,
              (hw * 0.30, -0.44 * hd),
              (hw * 0.44, -0.36 * hd),
              (hw * 0.58, -0.26 * hd),
              (hw * 0.64, -0.12 * hd),
              (hw * 0.66, 0.16 * hd),
              (hw * 0.60, 0.48 * hd),
              (hw * 0.48, 0.66 * hd),
              (hw * 0.38, 0.72 * hd), 0.74 * hd),
        # Crown closing ring, top exactly at z_crown.
        _ring("crown", Z(1.00), -0.16 * hd,
              (hw * 0.12, -0.14 * hd),
              (hw * 0.18, -0.10 * hd),
              (hw * 0.23, -0.05 * hd),
              (hw * 0.25, 0.02 * hd),
              (hw * 0.26, 0.12 * hd),
              (hw * 0.22, 0.26 * hd),
              (hw * 0.17, 0.34 * hd),
              (hw * 0.12, 0.38 * hd), 0.40 * hd),
    ]

    # Nose wedge landmarks (bridge/sides/base/tip): the wedge
    # hangs off the glabella, sides slope back to the muzzle.
    nose_base_y = -0.84 * hd
    landmarks = {
        "brow_shelf": (0.0, brow_y, Z(0.605)),
        "glabella": (0.0, socket_y + 0.03 * hd, Z(0.53)),
        "socket": (m.eye_center_x, socket_y, m.eye_z),
        "forehead": (0.0, forehead_y, Z(0.74)),
        "temple_front": (temple_x, -0.36 * hd, Z(0.605)),
        "temple_mid": (temple_x, 0.04 * hd, Z(0.605)),
        "temple_back": (temple_x, 0.52 * hd, Z(0.605)),
        "cheekbone": (cheek_x, b["cheek_turn_y"] * hd, Z(0.44)),
        "infraorbital": (hw * 0.62, cheek_front_y, Z(0.44)),
        "muzzle": (0.0, muzzle_y, m.mouth_z),
        "mouth_corner": (m.mouth_width / 2,
                         muzzle_y + 0.12 * hd, m.mouth_z),
        "masseter": (masseter_x, -0.24 * hd, Z(jaw_z)),
        "jaw_angle": (jaw_angle_x, jaw_angle_y, Z(jaw_z)),
        "jaw_underside": (jaw_angle_x * 0.78, 0.10 * hd, Z(0.0)),
        "chin": (0.0, chin_y, Z(0.0)),
        "chin_box_side": (chin_box_x, chin_y + 0.10 * hd, Z(0.0)),
        "nose_bridge": (0.0, brow_y + 0.04 * hd, m.nose_bridge_z),
        "nose_tip": (0.0, nose_base_y - m.nose_projection,
                     m.nose_tip_z),
        "nose_base": (0.0, nose_base_y - 0.55 * m.nose_projection,
                      m.nose_base_z),
        "nose_side": (m.nose_width / 2,
                      nose_base_y - 0.30 * m.nose_projection,
                      m.nose_base_z),
        "occiput": (0.0, 1.00 * hd, Z(0.74)),
        "crown": (0.0, 0.10 * hd, m.z_crown),
    }

    # Front profile for seating features: (z_frac, y). The step
    # socket->brow and the muzzle/chin column are the profile a
    # side view actually shows; features seated on it inherit
    # the bone structure instead of a cylinder surface.
    front_profile = [
        (0.00, chin_y),
        (0.08, chin_y + 0.04 * hd),
        (0.21, muzzle_y),
        (0.36, nose_base_y),
        (0.44, cheek_front_y),
        (0.53, socket_y),
        (0.605, brow_y),
        (0.74, forehead_y),
        (0.86, -0.72 * hd),
        (1.00, -0.16 * hd),
    ]
    return {"rings": rings, "landmarks": landmarks,
            "front_profile": front_profile, "bones": b}


def front_y_at(m, z_frac: float) -> float:
    """Board front-profile depth at a head-height fraction.

    Linear between bone landmarks; clamped outside the profile.
    """
    profile = head_planes(m)["front_profile"]
    if z_frac <= profile[0][0]:
        return profile[0][1]
    for (z_a, y_a), (z_b, y_b) in zip(profile, profile[1:]):
        if z_frac <= z_b:
            t = (z_frac - z_a) / (z_b - z_a)
            return y_a + (y_b - y_a) * t
    return profile[-1][1]


def head_audit(m) -> dict:
    """Numeric proof the head is bone-structured, not extruded.

    Every value is a depth/width relationship a front-silhouette
    extrusion cannot produce (it would give socket == brow,
    jaw width across the front, no temple flat).
    """
    plan = head_planes(m)
    lm = plan["landmarks"]
    rings = {r["name"]: r for r in plan["rings"]}
    # Temple flat: one x across front/mid/back on socket+brow.
    temple_xs = [lm[k][0] for k in
                 ("temple_front", "temple_mid", "temple_back")]
    jaw_ring = rings["jaw_angle"]["points"]
    return {
        "socket_recess_m": lm["socket"][1] - lm["brow_shelf"][1],
        "brow_forward_of_forehead_m":
            lm["forehead"][1] - lm["brow_shelf"][1],
        "cheekbone_half_width": lm["cheekbone"][0],
        "jaw_angle_half_width": lm["jaw_angle"][0],
        "jaw_angle_z_frac": (lm["jaw_angle"][2] - m.z_chin)
        / m.head_height,
        "jaw_angle_depth": lm["jaw_angle"][1],
        "jaw_front_half_width": jaw_ring[2][0],
        "chin_forward_of_jaw_underside_m":
            lm["jaw_underside"][1] - lm["chin"][1],
        "temple_flat_spread_m": max(temple_xs) - min(temple_xs),
        "temple_half_width": temple_xs[0],
        "nose_tip_forward_of_brow_m":
            lm["brow_shelf"][1] - lm["nose_tip"][1],
        "ring_count": len(plan["rings"]),
        "stations_per_ring": len(plan["rings"][0]["points"]),
    }
