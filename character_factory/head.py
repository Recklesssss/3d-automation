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

Geometry contract: 12 stations around every ring, each station a
bone landmark, so width and depth vary INDEPENDENTLY per bone:

    front_center   midline profile point (glabella, muzzle, chin)
    front_edge     where the front plane turns (brow end, orbital
                   rim, infraorbital, mouth corner line, chin side)
    side_front     cheekbone turn / temple front corner /
                   masseter front edge
    side_mid       temple flat / zygomatic arch / jaw angle
    side_back      temple back corner / ramus / mastoid area
    back_edge      occipital plane turn
    back_center    occiput midline
    (mirrored for the other side: 12 points per ring)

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
    "standard": dict(jaw_angle_x=0.97, jaw_angle_z=0.160,
                     masseter=1.00, cheek_turn_y=-0.18,
                     temple_x=0.94, chin_box_x=1.00,
                     chin_forward=1.00, brow_shelf=1.00,
                     socket_recess=1.00, muzzle=1.00,
                     cranium_x=0.98),
    "square":   dict(jaw_angle_x=1.00, jaw_angle_z=0.115,
                     masseter=1.06, cheek_turn_y=-0.10,
                     temple_x=0.97, chin_box_x=1.05,
                     chin_forward=1.04, brow_shelf=1.12,
                     socket_recess=1.10, muzzle=0.96,
                     cranium_x=0.99),
    "oval":     dict(jaw_angle_x=0.88, jaw_angle_z=0.205,
                     masseter=0.92, cheek_turn_y=-0.24,
                     temple_x=0.90, chin_box_x=0.86,
                     chin_forward=0.96, brow_shelf=0.90,
                     socket_recess=0.90, muzzle=0.98,
                     cranium_x=0.96),
    "round":    dict(jaw_angle_x=0.84, jaw_angle_z=0.190,
                     masseter=0.90, cheek_turn_y=-0.28,
                     temple_x=0.96, chin_box_x=0.80,
                     chin_forward=0.85, brow_shelf=0.82,
                     socket_recess=0.80, muzzle=1.08,
                     cranium_x=1.00),
    "long":     dict(jaw_angle_x=0.90, jaw_angle_z=0.135,
                     masseter=0.94, cheek_turn_y=-0.14,
                     temple_x=0.88, chin_box_x=0.92,
                     chin_forward=1.02, brow_shelf=1.00,
                     socket_recess=1.05, muzzle=0.94,
                     cranium_x=0.93),
}

# Ring station order (12 points, counter-clockwise seen from
# above with front -Y): index -> landmark role on the +X side,
# then mirrored. Builder faces assume this exact order.
STATIONS = ("front_center", "front_edge", "side_front",
            "side_mid", "side_back", "back_edge", "back_center",
            "back_edge_m", "side_back_m", "side_mid_m",
            "side_front_m", "front_edge_m")


def bone_params(m) -> dict:
    """Resolved bone parameters for a measured character."""
    return dict(FACE_BONE_PARAMS[m.face_type])


def _ring(name, z, fc_y, fe, sf, sm, sb, be, bc_y):
    """One 12-station ring from +X landmark tuples.

    fe/sf/sm/sb/be are (x, y) pairs; fc_y/bc_y are midline depths.
    The -X half is the mirror, so the head is symmetric by
    construction (Loomis/Asaro heads are built symmetric; the
    expression layer breaks symmetry, the skeleton does not).
    """
    pts = [(0.0, fc_y, z), (fe[0], fe[1], z), (sf[0], sf[1], z),
           (sm[0], sm[1], z), (sb[0], sb[1], z), (be[0], be[1], z),
           (0.0, bc_y, z), (-be[0], be[1], z), (-sb[0], sb[1], z),
           (-sm[0], sm[1], z), (-sf[0], sf[1], z),
           (-fe[0], fe[1], z)]
    return {"name": name, "z": z, "points": pts}


def head_planes(m) -> dict:
    """Bone-first board head: rings, landmarks, front profile.

    Returns dict with:
      rings         [{name, z, points[12]}] chin -> crown
      landmarks     {name: (x, y, z)} named bone points (+X side
                    where lateral; midline where central)
      front_profile [(z_frac, y)] profile the builder seats
                    features on (socket recessed, brow shelf
                    forward, muzzle barrel, chin box)
      bones         resolved FACE_BONE_PARAMS for m.face_type
    """
    b = bone_params(m)
    hw, hd, hh = m.head_width / 2, m.head_depth / 2, m.head_height
    z0 = m.z_chin

    def Z(frac):
        return z0 + frac * hh

    # --- Profile depths (y; front is -Y, more negative = forward)
    # Brow shelf is the forward-most upper-face plane; the socket
    # sits RECESSED behind it (that step is what makes eyes read
    # set into the skull instead of printed on a cylinder).
    brow_y = -(0.88 + 0.07 * b["brow_shelf"]) * hd
    socket_y = brow_y + 0.10 * hd * b["socket_recess"]
    forehead_y = -0.86 * hd
    cheek_front_y = -0.80 * hd          # infraorbital plane
    muzzle_y = -0.90 * hd * b["muzzle"]  # maxilla barrel
    chin_y = -0.82 * hd * b["chin_forward"]
    # Jaw angle is POSTERIOR: the underside plane runs from the
    # chin box back and out to it. Chin forward of it by ~hd.
    jaw_angle_y = 0.30 * hd

    # --- Lateral bone widths
    temple_x = hw * b["temple_x"]       # shaved cranium side
    cranium_x = hw * b["cranium_x"]
    cheek_x = m.cheek_half_width        # zygomatic turn (widest
    #                                     point of oval/round)
    jaw_angle_x = min(m.jaw_half_width * b["jaw_angle_x"],
                      m.head_width * 0.52)
    # Masseter bulges over the ramus but stays inside the cheek
    # cap measurements already enforce (0.54 x head width).
    masseter_x = min(jaw_angle_x * 0.98 * b["masseter"],
                     cheek_x * 1.02, m.head_width * 0.535)
    chin_box_x = m.chin_half_width * b["chin_box_x"]
    jaw_z = b["jaw_angle_z"]

    rings = [
        # Chin box bottom: narrow box, front face forward, sides
        # already turning back into the jaw underside plane.
        _ring("chin_box", Z(0.00), chin_y,
              (chin_box_x, chin_y + 0.10 * hd),
              (chin_box_x * 1.06, -0.34 * hd),
              (jaw_angle_x * 0.86, 0.05 * hd),
              (jaw_angle_x * 0.80, 0.42 * hd),
              (hw * 0.52, 0.66 * hd), 0.72 * hd),
        # Mental crease / chin top: front steps back a little
        # under the lip, jaw body sides widen toward the angle.
        _ring("chin_top", Z(0.075), chin_y + 0.05 * hd,
              (chin_box_x * 1.04, chin_y + 0.14 * hd),
              (masseter_x * 0.94, -0.42 * hd),
              (jaw_angle_x * 0.94, 0.12 * hd),
              (jaw_angle_x * 0.86, 0.46 * hd),
              (hw * 0.56, 0.70 * hd), 0.76 * hd),
        # Jaw angle + masseter plane: widest LOWER point, set
        # BACK (side_mid y posterior). Front of this ring is the
        # narrow chin/mouth column -- width lives at the angle,
        # not across the front. This is the anti-extrusion ring.
        _ring("jaw_angle", Z(jaw_z), muzzle_y + 0.10 * hd,
              (chin_box_x * 1.10, muzzle_y + 0.16 * hd),
              (masseter_x, -0.30 * hd),
              (jaw_angle_x, jaw_angle_y),
              (jaw_angle_x * 0.90, 0.58 * hd),
              (hw * 0.60, 0.78 * hd), 0.82 * hd),
        # Muzzle / maxilla barrel at mouth height: front barrel
        # forward and curved (front_edge steps back), cheek
        # hollow insets above the masseter, ramus tucks in.
        _ring("muzzle", Z(0.24), muzzle_y,
              (m.mouth_width * 0.62, muzzle_y + 0.14 * hd),
              (cheek_x * 0.90, -0.44 * hd),
              (jaw_angle_x * 0.92, 0.22 * hd),
              (hw * 0.78, 0.60 * hd),
              (hw * 0.64, 0.84 * hd), 0.88 * hd),
        # Cheekbone (zygomatic) turn: side_front is the widest
        # point and its DEPTH is a bone parameter (forward turn
        # for oval/round, side turn for square). Arch runs back
        # and slightly in; infraorbital front stays recessed.
        _ring("cheekbone", Z(0.44), cheek_front_y,
              (hw * 0.62, cheek_front_y + 0.06 * hd),
              (cheek_x, b["cheek_turn_y"] * hd),
              (cheek_x * 0.96, 0.34 * hd),
              (temple_x * 0.98, 0.62 * hd),
              (hw * 0.68, 0.90 * hd), 0.94 * hd),
        # Eye socket: front plane RECESSED behind the brow shelf
        # (socket_y > brow_y); glabella centre recessed further
        # (nose root). Temple plane starts: side_front/mid/back
        # share ONE x -- the shaved flat side of the cranium.
        _ring("socket", Z(0.53), socket_y + 0.03 * hd,
              (hw * 0.66, socket_y),
              (temple_x, -0.38 * hd),
              (temple_x, 0.02 * hd),
              (temple_x, 0.48 * hd),
              (hw * 0.70, 0.92 * hd), 0.97 * hd),
        # Brow ridge shelf: front plane jumps FORWARD of the
        # socket and forehead; shelf ends at front_edge, then
        # the temple flat continues at the same x as the socket
        # ring (one continuous temporal plane).
        _ring("brow_ridge", Z(0.605), brow_y,
              (hw * 0.68, brow_y + 0.05 * hd),
              (temple_x, -0.40 * hd),
              (temple_x, 0.02 * hd),
              (temple_x, 0.50 * hd),
              (hw * 0.72, 0.94 * hd), 0.99 * hd),
        # Forehead plane: steps back from the shelf, temple flat
        # narrows slightly as the cranium rounds over.
        _ring("forehead", Z(0.74), forehead_y,
              (hw * 0.64, forehead_y + 0.08 * hd),
              (temple_x * 0.98, -0.42 * hd),
              (temple_x * 0.98, 0.04 * hd),
              (temple_x * 0.98, 0.52 * hd),
              (hw * 0.70, 0.94 * hd), 1.00 * hd),
        # Cranium: widest skull ring, occiput full at back,
        # front already curving away above the forehead.
        _ring("cranium", Z(0.86), -0.72 * hd,
              (hw * 0.56, -0.62 * hd),
              (cranium_x * 0.98, -0.34 * hd),
              (cranium_x, 0.10 * hd),
              (cranium_x * 0.96, 0.56 * hd),
              (hw * 0.62, 0.88 * hd), 0.94 * hd),
        _ring("skull_upper", Z(0.95), -0.48 * hd,
              (hw * 0.40, -0.42 * hd),
              (hw * 0.62, -0.20 * hd),
              (hw * 0.66, 0.14 * hd),
              (hw * 0.60, 0.48 * hd),
              (hw * 0.42, 0.68 * hd), 0.72 * hd),
        # Crown: small closing ring, top exactly at z_crown
        # (builder validation), slightly back of centre.
        _ring("crown", Z(1.00), -0.16 * hd,
              (hw * 0.16, -0.13 * hd),
              (hw * 0.24, -0.04 * hd),
              (hw * 0.26, 0.10 * hd),
              (hw * 0.22, 0.24 * hd),
              (hw * 0.14, 0.34 * hd), 0.38 * hd),
    ]

    # Nose wedge landmarks (bridge/sides/base/tip): the wedge
    # hangs off the glabella, sides slope back to the muzzle.
    nose_base_y = -0.84 * hd
    landmarks = {
        "brow_shelf": (0.0, brow_y, Z(0.605)),
        "glabella": (0.0, socket_y + 0.03 * hd, Z(0.53)),
        "socket": (m.eye_center_x, socket_y, m.eye_z),
        "forehead": (0.0, forehead_y, Z(0.74)),
        "temple_front": (temple_x, -0.40 * hd, Z(0.605)),
        "temple_mid": (temple_x, 0.02 * hd, Z(0.605)),
        "temple_back": (temple_x, 0.50 * hd, Z(0.605)),
        "cheekbone": (cheek_x, b["cheek_turn_y"] * hd, Z(0.44)),
        "infraorbital": (hw * 0.62, cheek_front_y, Z(0.44)),
        "muzzle": (0.0, muzzle_y, m.mouth_z),
        "mouth_corner": (m.mouth_width / 2,
                         muzzle_y + 0.12 * hd, m.mouth_z),
        "masseter": (masseter_x, -0.30 * hd, Z(jaw_z)),
        "jaw_angle": (jaw_angle_x, jaw_angle_y, Z(jaw_z)),
        "jaw_underside": (jaw_angle_x * 0.86, 0.05 * hd, Z(0.0)),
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
        (0.075, chin_y + 0.05 * hd),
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
        "jaw_front_half_width": jaw_ring[1][0],
        "chin_forward_of_jaw_underside_m":
            lm["jaw_underside"][1] - lm["chin"][1],
        "temple_flat_spread_m": max(temple_xs) - min(temple_xs),
        "temple_half_width": temple_xs[0],
        "nose_tip_forward_of_brow_m":
            lm["brow_shelf"][1] - lm["nose_tip"][1],
        "ring_count": len(plan["rings"]),
        "stations_per_ring": len(plan["rings"][0]["points"]),
    }
