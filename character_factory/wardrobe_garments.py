"""Garment specs (tee/outer/bottom/mask) — wardrobe split.

Split out of wardrobe.py (push-size limit, behaviour
identical): constants/profiles/dataclasses/skin stations in
wardrobe_core.py, extraction/audits/hair in
wardrobe_extract.py, wardrobe.py re-exports everything.
Pure Python, no bpy.
"""

from __future__ import annotations

import math

from character_factory.measurements import Measurements
from character_factory.wardrobe_core import *  # noqa: F401,F403


def _neckline(m: Measurements) -> tuple[float, float]:
    """Crew neckline (z, radius): CREW_DIP below neck base.

    Collar top (neckline + COLLAR_HEIGHT) lands at neck base.
    The old chin-30mm clamp collapsed on stylized children
    (chin ~= neck base): neckline fell to shoulder height and
    a bare trapezius triangle showed above the tee.
    """
    return (m.z_neck_base - CREW_DIP,
            m.neck_radius + NECKLINE_CLEARANCE)


def _torso_rings(m: Measurements, ease: float, hem_z: float,
                 tucked: bool = False,
                 inner_layer: bool = False) -> tuple[Ring, ...]:
    """Torso loft rings hem->collar at body landmarks + ease.

    The slope ring depth covers the torso trapezius ring; the
    final two rings are the integrated crew collar (neckline ->
    band top), radii neck+clearance — no separate collar object,
    no shrinking cone crossing the torso top (G42).
    """
    neckline_z, neckline_r = _neckline(m)
    collar_r = m.neck_radius + COLLAR_CLEARANCE
    cov = ease + SHOULDER_COVERAGE_EASE
    trap_z = (m.z_shoulder + m.z_neck_base) / 2
    trap = Ring(z=trap_z,
                half_width=m.neck_radius * 1.9 + cov,
                half_depth=m.neck_radius * 1.55 + cov)
    # Crew opening is OVAL (wider than deep, like a real
    # neckline): a circular ring of neck+clearance sat INSIDE
    # the skin trapezius width at neckline height, so skin
    # poked through both sides of the collar.
    # Outer layer transitions toward neckline + layer offset so
    # panel-over-tee clearance survives the taper.
    layer = ease - TEE_EASE
    neckline_hw = (m.neck_radius * 1.36 + NECKLINE_CLEARANCE
                   + layer)
    # Depth neck+10mm: skin chest depth at neckline height is
    # still trapezius-sloped (neck+~7mm), so neck+6mm let the
    # chest front poke through the collar edge.
    neckline = Ring(z=neckline_z, half_width=neckline_hw,
                    half_depth=m.neck_radius + 0.010 + layer)
    # Two rounded transition rings trap -> neckline, dims lerped:
    # the old single slope ring (depth 1.90x neck radius, far
    # deeper than the 1.55x skin) + jump to neckline radius read
    # as a flat white disc/shelf from above, with skin chest
    # poking through its front. Garment now follows the skin
    # trapezius surface (+ease) all the way to the collar.
    transitions = tuple(
        Ring(z=trap_z + (neckline_z - trap_z) * f,
             # +4mm ease bump: diagonal clearance vs the skin
             # trapezius ellipse dips below zero on a straight
             # lerp (ellipse radii do not lerp linearly).
             half_width=trap.half_width
             + (neckline_hw - trap.half_width) * f + 0.004,
             half_depth=trap.half_depth
             + (m.neck_radius + 0.010 + layer
                - trap.half_depth) * f
             + 0.004)
        for f in (0.38, 0.72))
    upper = [
        Ring(z=m.z_waist, half_width=m.waist_width / 2 + ease,
             half_depth=m.waist_depth / 2 + ease),
        Ring(z=(m.z_waist + m.z_chest) / 2,
             half_width=(m.waist_width + m.chest_width) / 4 + ease,
             half_depth=(m.waist_depth + m.chest_depth) / 4 + ease),
        Ring(z=m.z_chest, half_width=m.chest_width / 2 + ease,
             half_depth=m.chest_depth / 2 + ease),
        # Shoulder coverage: garment rings at the skin torso's
        # own upper-chest/shoulder ratios + ease (v9.2).
        Ring(z=(m.z_chest + m.z_shoulder) / 2,
             half_width=(m.shoulder_width * UPPER_CHEST_RATIO
                         + cov),
             half_depth=m.chest_depth * 0.46 + ease),
        Ring(z=m.z_shoulder,
             half_width=(m.shoulder_width * SHOULDER_LINE_RATIO
                         + cov),
             half_depth=m.chest_depth * 0.44 + ease),
        trap,
        *transitions,
        neckline,
        Ring(z=neckline_z + COLLAR_HEIGHT,
             half_width=(m.neck_radius * 1.36 + COLLAR_CLEARANCE
                         + layer),
             half_depth=m.neck_radius + 0.012 + layer),
    ]
    if tucked:
        # Hem inside the waistband: narrower than the bottom waist
        # ring, below its top — tee disappears into the jeans and
        # the belt shows (board female). No hip ring.
        hem = Ring(z=hem_z, half_width=m.waist_width / 2 + 0.002,
                   half_depth=m.waist_depth / 2 + 0.002)
        return (hem, *upper)
    if inner_layer:
        # v9: inner tee hem at the belt line (board), ABOVE the
        # jacket hem; no hip ring (hem is above hip), waist dims.
        hem = Ring(z=hem_z, half_width=m.waist_width / 2 + ease + 0.004,
                   half_depth=m.waist_depth / 2 + ease + 0.004)
        return (hem, *upper)
    # Hem/hip rings carry +2mm so the hem clears the bottom hip
    # ring (same base ease would coincide — G39 lesson).
    hem = Ring(z=hem_z, half_width=m.hip_width / 2 + ease + 0.002,
               half_depth=m.hip_depth / 2 + ease + 0.002)
    hip = Ring(z=m.z_hip + 0.03,
               half_width=m.hip_width / 2 + ease + 0.002,
               half_depth=m.hip_depth / 2 + ease + 0.002)
    return (hem, hip, *upper)


def tee_spec(m: Measurements) -> TeeSpec:
    """Short-sleeve tee (or inner tee under an outer layer)."""
    tucked = m.tucked_top
    inner_layer = m.top_style != "tee" and not tucked
    # v9 G58: inner tee ends at belt line, jacket hem lower (board);
    # v8 tee hung to the crotch below the jacket.
    # v12 board silhouette: inner tee ends just above the outer
    # hip hem (not at the waist as a visible slab, not coat-long).
    hem_z = (m.z_waist - 0.010 if tucked
             else m.z_hip + 0.018 if inner_layer
             else m.z_hip - TEE_HEM_DROP)
    neckline_z, neckline_r = _neckline(m)
    return TeeSpec(
        rings=_torso_rings(m, TEE_EASE, hem_z, tucked, inner_layer),
        hem_z=hem_z,
        neckline_z=neckline_z,
        neckline_radius=neckline_r,
        collar_radius=m.neck_radius + COLLAR_CLEARANCE,
        collar_z=neckline_z + COLLAR_HEIGHT,
        sleeve_length=m.upper_arm_length * TEE_SLEEVE_FRACTION,
        # Cap over the deltoid skin profile (1.22x), not nominal.
        sleeve_radius_top=(m.upper_arm_radius * DELTOID_RADIUS_RATIO
                           + SHOULDER_CAP_EASE),
        # Skin radius at the 55% hem station + ease + band.
        sleeve_radius_hem=(arm_skin_radius(m, "upper",
                                           TEE_SLEEVE_FRACTION)
                           + SLEEVE_EASE + 0.002),
        tucked=tucked,
    )


# v17 board clothing: per-style outer-layer character.
# opening = front V width scale, ease_add = extra normal
# offset over jacket ease (puffer loft), hem_drop vs hip,
# lapel = front-edge detail width.
OUTER_STYLE_PARAMS = {
    "jacket_tee": dict(opening=1.00, ease_add=0.000, hem=0.004,
                       lapel=LAPEL_WIDTH),
    "hoodie":     dict(opening=1.00, ease_add=0.002, hem=0.004,
                       lapel=FRONT_BAND_WIDTH),
    "cardigan":   dict(opening=1.00, ease_add=0.000, hem=-0.005,
                       lapel=FRONT_BAND_WIDTH),
    # Board hero: blue shirt open over white tee, collar +
    # buttons + chest pocket detail, sleeves rolled (spec).
    "open_shirt": dict(opening=0.82, ease_add=-0.003, hem=0.010,
                       lapel=0.020),
    "flannel":    dict(opening=0.88, ease_add=0.001, hem=0.006,
                       lapel=0.020),
    # Suit: narrow V (shirt+tie show), wide lapels, longer hem.
    "suit":       dict(opening=0.62, ease_add=0.001, hem=-0.045,
                       lapel=0.045),
    # Puffer: closed-ish front, big loft ease, quilt bands.
    "puffer":     dict(opening=0.30, ease_add=0.020, hem=0.000,
                       lapel=0.012),
}


def outer_spec(m: Measurements) -> OuterSpec | None:
    """Open outer layer panels over the tee (G41, v17 board)."""
    style = m.top_style
    if style == "tee":
        return None
    params = OUTER_STYLE_PARAMS[style]
    ease = TEE_EASE + LAYER_OFFSET + params["ease_add"]
    hem_z = m.z_hip + params["hem"]  # v12 hip length, not coat
    # Panel rings: tee torso rings minus neckline/collar (the
    # outer collar is an arc behind the neck, built separately).
    rings = _torso_rings(m, ease, hem_z)[:-2]
    # Opening half-width per ring as a fraction of chest half
    # width: near-parallel front edges widening to the neck (V).
    chest_half = m.chest_width / 2
    # v9: opening curves in at waist, V opens to neck (board)
    # One per panel ring (hem..neck transition rings).
    opening_factors = tuple(
        f * params["opening"] for f in
        (0.34, 0.29, 0.21, 0.23, 0.26, 0.29,
         0.33, 0.35, 0.32, 0.29))  # v12 narrower V
    openings = tuple(chest_half * f for f in opening_factors)
    rolled = m.outer_sleeve == "rolled" and style != "cardigan"
    # Cuff radius from the skin at the sleeve END station (v9.2).
    # v9 sized every cuff for the wrist; on the cardigan that
    # radius landed mid-forearm, below the forearm skin there,
    # and skin patches poked through both sleeves.
    if style == "cardigan":
        sleeve_length = m.upper_arm_length + m.forearm_length * 0.45
        cuff_radius = (arm_skin_radius(m, "fore", 0.45)
                       + SLEEVE_EASE + 0.002)
    elif rolled:
        # Board adult male/child: sleeves rolled to just below
        # elbow, forearms showing, fat rolled cuff band.
        sleeve_length = m.upper_arm_length + m.forearm_length * 0.18
        cuff_radius = (arm_skin_radius(m, "fore", 0.18)
                       + SLEEVE_EASE + 0.008)
    else:
        sleeve_length = (m.upper_arm_length + m.forearm_length
                         - 0.015)
        cuff_radius = m.wrist_radius + SLEEVE_EASE + 0.002
    hood = style == "hoodie"
    return OuterSpec(
        style=style,
        rings=rings,
        opening_half_widths=openings,
        hem_z=hem_z,
        lapel_width=params["lapel"],
        sleeve_length=sleeve_length,
        sleeve_radius_top=(m.upper_arm_radius * DELTOID_RADIUS_RATIO
                           + SHOULDER_CAP_EASE + 0.003),
        sleeve_radius_elbow=m.elbow_radius + ELBOW_SLEEVE_EASE + 0.002,
        sleeve_radius_cuff=cuff_radius,
        cuff_band_height=0.045 if rolled else CUFF_BAND_HEIGHT,
        sleeve_style="rolled" if rolled else "full",
        collar_end_x=openings[-1],  # slope-ring opening = panel edge
        collar_end_y=-(rings[-1].half_depth * 0.92),
        collar_end_z=rings[-1].z,
        hood_half_width=m.head_width * 0.40 if hood else 0.0,  # v12 small/flat
        hood_half_depth=m.head_depth * 0.24 if hood else 0.0,
        hood_height=m.head_height * 0.24 if hood else 0.0,
        pocket_width=m.hip_width * 0.20 if hood else 0.0,
        pocket_height=m.height_m * 0.055 if hood else 0.0,
        pocket_z=m.z_hip + 0.02 if hood else 0.0,
        ease=ease,
        quilt_rows=4 if style == "puffer" else 0,
    )


def top_spec(m: Measurements) -> TopSpec:
    return TopSpec(style=m.top_style, inner=tee_spec(m),
                   outer=outer_spec(m))



def _ellipse_radius(half_width: float, half_depth: float,
                    phi: float) -> float:
    """Ellipse radius at angle phi (0 = front, pi/2 = side)."""
    return 1.0 / math.sqrt(
        (math.sin(phi) / half_width) ** 2
        + (math.cos(phi) / half_depth) ** 2)


def _ring_at(rings: tuple[Ring, ...], z: float) -> Ring:
    """Loft-interpolated ring dims at height z (clamped)."""
    if z <= rings[0].z:
        return rings[0]
    if z >= rings[-1].z:
        return rings[-1]
    for a, b in zip(rings, rings[1:]):
        if a.z <= z <= b.z:
            t = (z - a.z) / max(1e-9, b.z - a.z)
            return Ring(z, a.half_width + (b.half_width
                                           - a.half_width) * t,
                        a.half_depth + (b.half_depth
                                        - a.half_depth) * t)
    return rings[-1]  # pragma: no cover


def chest_coverage_audit(m: Measurements) -> dict:
    """Numeric chest/trapezius coverage proof for one body.

    Samples the skin torso surface chest -> neck base at dense
    heights x angles and measures radial clearance of the inner
    tee loft (which covers centre-front under every outer style;
    the outer opening is an intentional V over it, never bare
    skin). Also bounds the neckline dip, collar height, and the
    upper-ring transition slope (the flat-disc shelf was a
    depth jump: slope ring 1.90x neck radius -> neckline).
    """
    top = top_spec(m)
    skin = skin_torso_rings(m)
    garment = top.inner.rings
    min_clearance = math.inf
    steps = 60
    for i in range(steps + 1):
        z = m.z_chest + (m.z_neck_base - 0.01 - m.z_chest) * i / steps
        s_ring, g_ring = _ring_at(skin, z), _ring_at(garment, z)
        for j in range(36):
            phi = 2 * math.pi * j / 36
            clearance = (
                _ellipse_radius(g_ring.half_width,
                                g_ring.half_depth, phi)
                - _ellipse_radius(s_ring.half_width,
                                  s_ring.half_depth, phi))
            min_clearance = min(min_clearance, clearance)
    upper = [r for r in garment if r.z >= m.z_chest]
    return {
        "min_chest_clearance_m": min_clearance,
        "neckline_dip_m": m.z_neck_base - top.inner.neckline_z,
        "collar_top_above_neck_base_m": (
            top.inner.collar_z - m.z_neck_base),
        "max_upper_depth_slope": max(
            abs(b.half_depth - a.half_depth) / (b.z - a.z)
            for a, b in zip(upper, upper[1:])),
        "max_upper_width_slope": max(
            abs(b.half_width - a.half_width) / (b.z - a.z)
            for a, b in zip(upper, upper[1:])),
        "outer_opening_top_m": (
            top.outer.opening_half_widths[-1]
            if top.outer else 0.0),
    }

# Legacy entry point: the old shirt is today's tee.
def shirt_spec(m: Measurements) -> TeeSpec:
    return tee_spec(m)


def bottom_spec(m: Measurements) -> BottomSpec:
    """Jeans/shorts/skirt from waist/hip/leg measurements (G44)."""
    style = m.bottom_style
    waistband_z = m.z_waist
    waistband_top_z = waistband_z + WAISTBAND_HEIGHT
    crotch_z = m.z_hip - m.thigh_radius * 0.85
    waist = Ring(z=waistband_z,
                 half_width=m.waist_width / 2 + BOTTOM_EASE,
                 half_depth=m.waist_depth / 2 + BOTTOM_EASE)
    hip = Ring(z=m.z_hip, half_width=m.hip_width / 2 + BOTTOM_EASE,
               half_depth=m.hip_depth / 2 + BOTTOM_EASE)
    # Jeans taper: thigh -> knee -> calf -> ankle, straighter than
    # the skin leg (board straight-leg jeans), ordering preserved.
    thigh_r = m.thigh_radius + LEG_EASE + 0.001
    knee_r = max(m.knee_radius + KNEE_LEG_EASE, thigh_r * 0.74)  # v9 straight-leg + knee bend ease
    calf_r = max(m.shin_radius + LEG_EASE, knee_r * 1.04)
    ankle_r = max(m.ankle_radius + LEG_EASE + 0.002, calf_r * 0.88)  # v9 not skinny
    if style == "shorts":
        hem_z = m.z_knee + m.thigh_length * 0.30  # above the knee
        cuff_h, cuff_r = SHORTS_HEM_BAND, thigh_r * 0.94
    elif style == "skirt":
        hem_z = {"knee": m.z_knee - 0.02,
                 "midi": (m.z_knee + m.z_ankle) / 2,
                 "long": m.z_ankle + 0.06}[m.skirt_length]
        cuff_h, cuff_r = 0.0, 0.0
    else:  # jeans / trousers (board black pants: no cuff)
        hem_z = m.z_ankle + 0.02
        cuff_h, cuff_r = ((JEANS_CUFF_HEIGHT, ankle_r + 0.003)
                          if style == "jeans" else (0.0, ankle_r))
    skirt_rings: tuple[Ring, ...] = ()
    if style == "skirt":
        skirt_rings = (
            Ring(z=waistband_top_z, half_width=waist.half_width,
                 half_depth=waist.half_depth),
            hip,
            Ring(z=(m.z_hip + hem_z) / 2,
                 half_width=m.hip_width / 2 + SKIRT_FLARE * 0.6,
                 half_depth=m.hip_depth / 2 + SKIRT_FLARE * 0.45),
            Ring(z=hem_z,
                 half_width=m.hip_width / 2 + SKIRT_FLARE,
                 half_depth=m.hip_depth / 2 + SKIRT_FLARE * 0.75),
        )
    jeans = style in ("jeans", "trousers")  # belted long pants
    return BottomSpec(
        style=style,
        waist=waist, hip=hip,
        seat=Ring(z=m.z_hip - m.thigh_radius * 0.45,
                  half_width=m.hip_width * 0.46 + BOTTOM_EASE,
                  half_depth=m.hip_depth * 0.50 + BOTTOM_EASE),
        crotch=Ring(z=crotch_z,
                    half_width=abs(m.joint_hip[0])
                    + m.thigh_radius * 0.55,
                    half_depth=max(m.hip_depth * 0.42,
                                   m.pelvis_bottom_half_depth
                                   + BOTTOM_EASE) + BOTTOM_EASE),
        crotch_z=crotch_z,
        thigh_radius=thigh_r, knee_radius=knee_r,
        calf_radius=calf_r, ankle_radius=ankle_r,
        inseam=crotch_z - m.z_ankle,
        rise=waistband_z - crotch_z,
        waistband_z=waistband_z,
        waistband_top_z=waistband_top_z,
        hem_z=hem_z,
        belt_z=waistband_z + 0.002 if jeans else 0.0,
        belt_height=BELT_HEIGHT if jeans else 0.0,
        belt_half_width=waist.half_width + BELT_OFFSET if jeans else 0.0,
        belt_half_depth=waist.half_depth + BELT_OFFSET if jeans else 0.0,
        buckle_width=0.045 if jeans else 0.0,
        buckle_height=0.028 if jeans else 0.0,
        fly_width=0.008 if style == "jeans" else 0.0,
        fly_length=(waistband_top_z - crotch_z - 0.02)
        if style == "jeans" else 0.0,
        pocket_length=m.height_m * 0.062 if style == "jeans" else 0.0,
        pocket_width=0.007 if style == "jeans" else 0.0,
        pocket_x=m.hip_width * 0.30 if style == "jeans" else 0.0,
        pocket_top_z=m.z_hip + 0.03 if style == "jeans" else 0.0,
        cuff_height=cuff_h, cuff_radius=cuff_r,
        skirt_rings=skirt_rings,
        skirt_hem_z=hem_z if style == "skirt" else 0.0,
    )


def pants_spec(m: Measurements) -> BottomSpec:
    return bottom_spec(m)


def pants_leg_stations(m: Measurements, bottom: BottomSpec) -> tuple[dict, ...]:
    """Jeans leg loft stations (left leg; mirror x for right).

    Derived from leg_stations() -- the SAME fractions and weights
    as the skin thigh/shin lofts, dense around the knee -- with
    radius = max(jeans taper floor, skin_radius + ease): LEG_EASE
    generally, KNEE_LEG_EASE at the knee stations, whose ring
    centres are also shifted forward by up to KNEE_FRONT_OFFSET
    (front clearance at the joint = ease + offset; the back stays
    close). Frame_0632: the old pants stations (.42/.82/.94/knee/
    .10, unsubdivided, weights .75/.25 above and .25/.75 below)
    sheared against the subdivided skin (thigh 1.0 at .92, .4/.6
    at shin-start) and the sparse chord cut the bend corner, so
    skin ovals showed through both knees despite nominal ease.
    Matching stations/weights makes cloth and skin transform
    together under flexion by construction.
    """
    hip, ankle = m.joint_hip, m.joint_ankle
    top = (hip[0], hip[1], m.z_hip + m.thigh_radius * 0.55)
    hem = (ankle[0], ankle[1], bottom.hem_z)
    cuff_top = (ankle[0], ankle[1], bottom.hem_z + bottom.cuff_height)
    rows = [{
        "segment": "top", "frac": 0.0, "point": top,
        "radius": max(bottom.thigh_radius,
                      m.thigh_radius * 1.04 + LEG_EASE),
        "skin_radius": m.thigh_radius * 1.04,
        "weights": {"thigh": 0.8, "hips": 0.2}}]
    for st in leg_stations(m):
        segment, frac = st["segment"], st["frac"]
        if segment == "shin" and frac >= 1.0:
            continue  # jeans end at the hem, above the ankle
        near_knee = ((segment == "thigh" and frac >= 0.76)
                     or (segment == "shin" and frac <= 0.16))
        ease = KNEE_LEG_EASE if near_knee else LEG_EASE
        # Jeans taper floor (straight leg, board): thigh -> knee
        # -> calf -> ankle, interpolated along the segment.
        if segment == "thigh":
            floor = bottom.thigh_radius + (
                bottom.knee_radius - bottom.thigh_radius) * frac
        else:
            floor = bottom.calf_radius + (
                bottom.ankle_radius - bottom.calf_radius) * frac
        shift = KNEE_FRONT_OFFSET * _KNEE_FRONT_SHIFT.get(
            (segment, frac), 0.0)
        pt = st["point"]
        rows.append({
            "segment": segment, "frac": frac,
            "point": (pt[0], pt[1] - shift, pt[2]),
            "radius": max(floor, st["skin_radius"] + ease),
            "skin_radius": st["skin_radius"],
            "weights": dict(st["weights"])})
    rows.append({
        "segment": "cuff", "frac": 0.0, "point": cuff_top,
        "radius": max(bottom.ankle_radius,
                      m.ankle_radius * 1.10 + LEG_EASE),
        "skin_radius": m.ankle_radius * 1.10,
        "weights": {"shin": 1.0}})
    rows.append({
        "segment": "cuff", "frac": 1.0, "point": hem,
        "radius": max(bottom.cuff_radius,
                      m.ankle_radius + LEG_EASE),
        "skin_radius": m.ankle_radius,
        "weights": {"shin": 1.0}})
    return tuple(rows)



def bottom_shell_rings(m: Measurements,
                       bottom: BottomSpec) -> tuple[Ring, ...]:
    """Pelvis garment shell: skin torso stations offset by ease.

    Pro workflow, procedural: duplicate the covered skin rings
    (pelvis bottom -> waist), push out by BOTTOM_EASE, keep the
    crotch boundary ring below and the waistband top above as
    garment edges. Before v10 the pelvis was 5 invented rings
    (crotch/seat/hip/waist) at heights no skin ring shared.
    """
    rings = [bottom.crotch]
    for station in skin_torso_stations(m):
        ring = station["ring"]
        if bottom.crotch_z < ring.z <= m.z_waist:
            rings.append(Ring(ring.z, ring.half_width + BOTTOM_EASE,
                              ring.half_depth + BOTTOM_EASE))
    rings.append(Ring(bottom.waistband_top_z,
                      bottom.waist.half_width * 0.99,
                      bottom.waist.half_depth * 0.99))
    return tuple(rings)


def shorts_leg_stations(m: Measurements,
                        bottom: BottomSpec) -> tuple[dict, ...]:
    """Shorts leg shell from the shared thigh skin stations.

    Same fractions/weights as the thigh skin (was: 4 invented
    points, thigh 0.8/hips 0.2 top, no station match), radius =
    skin + LEG_EASE floored at the shorts taper, hem band rings
    at the garment edge.
    """
    hip, knee = m.joint_hip, m.joint_knee
    hem_frac = ((hip[2] - bottom.hem_z)
                / max(1e-9, hip[2] - knee[2]))
    top = (hip[0], hip[1], m.z_hip + m.thigh_radius * 0.55)
    rows = [{"segment": "top", "frac": 0.0, "point": top,
             "radius": max(bottom.thigh_radius,
                           m.thigh_radius * 1.04 + LEG_EASE),
             "skin_radius": m.thigh_radius * 1.04,
             "weights": {"thigh": 0.8, "hips": 0.2}}]
    for st in leg_stations(m):
        if st["segment"] != "thigh" or st["frac"] >= hem_frac:
            continue
        floor = bottom.thigh_radius + (
            bottom.cuff_radius - bottom.thigh_radius) * st["frac"]
        rows.append({"segment": "thigh", "frac": st["frac"],
                     "point": st["point"],
                     "radius": max(floor,
                                   st["skin_radius"] + LEG_EASE),
                     "skin_radius": st["skin_radius"],
                     "weights": dict(st["weights"])})
    band_frac = hem_frac - bottom.cuff_height / max(
        1e-9, hip[2] - knee[2])
    for frac, radius in ((band_frac, bottom.cuff_radius),
                         (hem_frac, bottom.cuff_radius + 0.002)):
        skin, weights = _leg_profile_at(m, "thigh", frac)
        rows.append({
            "segment": "thigh", "frac": frac,
            "point": tuple(hip[i] + (knee[i] - hip[i]) * frac
                           for i in range(3)),
            "radius": max(radius, skin + LEG_EASE),
            "skin_radius": skin, "weights": weights})
    return tuple(rows)


def covered_skin_mask(m: Measurements) -> dict:
    """Which skin the garments cover (pro masking rule).

    Artists hide covered body faces so poke-through cannot show,
    keeping one ring of skin under collar/cuff/hem edges. This
    spec is the pure-Python contract; the builder turns it into
    a Mask modifier per skin object. Ranges are rest-pose:
    torso z-range, arm segment fraction ceilings, leg segment
    fraction ceilings (or skirt hem z), all shrunk by
    MASK_KEEP_RING inside the garment edge.
    """
    top, bottom = top_spec(m), bottom_spec(m)
    if top.outer is None:
        sleeve_kind = "short"
    elif top.outer.style == "cardigan":
        sleeve_kind = "three_quarter"
    else:
        sleeve_kind = top.outer.sleeve_style
    end_segment, end_frac = SLEEVE_ENDS[sleeve_kind]
    arm = {"upper_max_frac": 1.0, "fore_max_frac": 0.0}
    margin_u = MASK_KEEP_RING / max(1e-9, m.upper_arm_length)
    margin_f = MASK_KEEP_RING / max(1e-9, m.forearm_length)
    if end_segment == "upper":
        arm["upper_max_frac"] = max(0.0, end_frac - margin_u)
    else:
        arm["fore_max_frac"] = max(0.0, end_frac - margin_f)
    leg = {"thigh_max_frac": 0.0, "shin_max_frac": 0.0,
           "skirt_hem_z": None}
    if bottom.style in ("jeans", "trousers"):
        leg["thigh_max_frac"] = 1.0
        # Jeans hem sits above the ankle station.
        leg["shin_max_frac"] = max(0.0, 1.0 - (
            (bottom.hem_z - m.z_ankle) + MASK_KEEP_RING)
            / max(1e-9, m.z_knee - m.z_ankle))
    elif bottom.style == "shorts":
        leg["thigh_max_frac"] = max(0.0, (
            (m.joint_hip[2] - bottom.hem_z - MASK_KEEP_RING)
            / max(1e-9, m.joint_hip[2] - m.joint_knee[2])))
    else:  # skirt: mask leg skin above the hem (inside the flare)
        leg["skirt_hem_z"] = bottom.hem_z + MASK_KEEP_RING
    return {
        "torso_z": (bottom.crotch_z + MASK_KEEP_RING,
                    top.inner.neckline_z - MASK_KEEP_RING),
        "arm": arm, "leg": leg,
        "keep_ring_m": MASK_KEEP_RING,
        "sleeve_kind": sleeve_kind,
    }


def covered_skin_mask_audit(m: Measurements) -> dict:
    """Mask bounds vs garment edges, in metres (v10.1).

    Bruk's v10 screenshot: grey cones where forearms/shins
    should be. The spec bounds were right; the builder forgot
    Mask.invert_vertex_group, and Blender's Mask SHOWS the
    vertex group by default -- so it kept the covered skin and
    hid everything exposed. This audit pins the intended
    semantics numerically: every mask boundary stops exactly
    MASK_KEEP_RING inside its garment edge (cuff/hem/collar),
    and the skin beyond each edge stays exposed (forearm past
    a rolled cuff, shin below shorts, ankle below jeans).
    The builder test pins invert_vertex_group=True to match.
    """
    top, bottom = top_spec(m), bottom_spec(m)
    mask = covered_skin_mask(m)
    end_segment, end_frac = SLEEVE_ENDS[mask["sleeve_kind"]]
    arm, leg = mask["arm"], mask["leg"]
    if end_segment == "upper":
        arm_keep = (end_frac - arm["upper_max_frac"]) \
            * m.upper_arm_length
        exposed_forearm = m.forearm_length  # mask never reaches it
        exposed_upper = (1.0 - arm["upper_max_frac"]) \
            * m.upper_arm_length
    else:
        arm_keep = (end_frac - arm["fore_max_frac"]) \
            * m.forearm_length
        exposed_forearm = (1.0 - arm["fore_max_frac"]) \
            * m.forearm_length
        exposed_upper = 0.0  # sleeve covers the whole upper arm
    if bottom.style in ("jeans", "trousers"):
        hem_frac = 1.0 - (bottom.hem_z - m.z_ankle) / max(
            1e-9, m.z_knee - m.z_ankle)
        leg_keep = (hem_frac - leg["shin_max_frac"]) \
            * m.shin_length
        exposed_shin = (1.0 - leg["shin_max_frac"]) \
            * m.shin_length
        exposed_thigh = 0.0
    elif bottom.style == "shorts":
        hem_frac = ((m.joint_hip[2] - bottom.hem_z)
                    / max(1e-9, m.joint_hip[2] - m.joint_knee[2]))
        leg_keep = (hem_frac - leg["thigh_max_frac"]) \
            * m.thigh_length
        exposed_shin = m.shin_length  # mask never reaches it
        exposed_thigh = (1.0 - leg["thigh_max_frac"]) \
            * m.thigh_length
    else:  # skirt
        leg_keep = leg["skirt_hem_z"] - bottom.hem_z
        # Shin skin below the mask boundary stays visible.
        exposed_shin = max(
            0.0, min(m.shin_length,
                     leg["skirt_hem_z"] - m.joint_ankle[2]))
        exposed_thigh = max(
            0.0, min(m.thigh_length,
                     leg["skirt_hem_z"] - m.joint_knee[2]))
    return {
        "sleeve_kind": mask["sleeve_kind"],
        "bottom_style": bottom.style,
        "arm_keep_ring_m": arm_keep,
        "leg_keep_ring_m": leg_keep,
        "collar_keep_ring_m": top.inner.neckline_z
            - mask["torso_z"][1],
        "crotch_keep_ring_m": mask["torso_z"][0]
            - bottom.crotch_z,
        "exposed_upper_arm_m": exposed_upper,
        "exposed_forearm_m": exposed_forearm,
        "exposed_thigh_m": exposed_thigh,
        "exposed_shin_m": exposed_shin,
        "arm": dict(arm), "leg": dict(leg),
    }


def _station_weight_diff(stations, skin_weights_of) -> float:
    """Max |garment weight - skin weight| over matched stations."""
    worst = 0.0
    for st in stations:
        skin_w = skin_weights_of(st)
        if skin_w is None:
            continue
        for key in set(st["weights"]) | set(skin_w):
            worst = max(worst, abs(st["weights"].get(key, 0.0)
                                   - skin_w.get(key, 0.0)))
    return worst

__all__ = ['_neckline', '_torso_rings', 'tee_spec', 'OUTER_STYLE_PARAMS', 'outer_spec', 'top_spec', '_ellipse_radius', '_ring_at', 'chest_coverage_audit', 'shirt_spec', 'bottom_spec', 'pants_spec', 'pants_leg_stations', 'bottom_shell_rings', 'shorts_leg_stations', 'covered_skin_mask', 'covered_skin_mask_audit', '_station_weight_diff']
