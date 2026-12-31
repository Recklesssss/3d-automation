"""Garment dimensions derived from body measurements — pure Python.

This module is why the measurement model exists. In the old system,
clothing was copied from body faces and pushed outward, so nobody
could say how big a shirt actually was. Here every garment dimension
is an explicit function:

    garment dimension = body measurement + named ease allowance

"Ease" is the tailoring term for the extra room a garment has over
the body. Each allowance below is a named constant with a reason, so
changing how loose the shirt fits is a one-line, reviewable change —
and the validation step can prove clearance (garment > body) from
numbers alone, before Blender even opens.

All specs expose ``to_dict()`` for JSON reporting. Ring dimensions are
half-width / half-depth (radii of the elliptical loft rings the
Blender builder creates), at named heights taken from landmarks.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

from character_factory.measurements import Measurements

# ---------------------------------------------------------------------------
# Ease allowances (metres of extra room over the body, per side)
# ---------------------------------------------------------------------------

SHIRT_EASE = 0.008        # v2: was 0.012 (boxy shirt)
SHIRT_HEM_DROP = 0.04     # hem sits this far below the hip landmark
SHIRT_HEM_FLARE = 0.003   # v5: was 0.006 (pointed front flap, G35);
                          # still outside pants (ease 0.008+0.003 > 0.006)
SHIRT_HEM_BAND = 0.020    # v6: straight hem band height (G39)
SLEEVE_EASE = 0.005       # v2: was 0.010 (sleeve tubes)
NECKLINE_CLEARANCE = 0.007  # v6: opening over neck (v5 0.016 left a
                            # visible skin ring inside collar, G38)
COLLAR_CLEARANCE = 0.005  # v6: collar rib radius over neck (G38)
COLLAR_BASE_CLEARANCE = 0.022  # v6: collar-base ring over neck,
                               # low, overlapping shirt slope (G38)
COLLAR_HEIGHT = 0.008     # v5: low crew rib (was 0.020 turtleneck, G34)
PANTS_EASE = 0.006        # v3: was 0.008; pants under shirt hem, closer fit
PANTS_WAISTBAND_HEIGHT = 0.025  # v3: waistband band above waist landmark
PANTS_LEG_EASE = 0.007    # v2: was 0.012 (trouser tubes)    # leg tube radius over leg radius
SHOE_LENGTH_EASE = 0.015  # toe room
SHOE_WIDTH_EASE = 0.004   # v3: was 0.008/side (shoes too wide)
SHOE_HEIGHT_EASE = 0.005  # over foot loft top (v3 foot is inside shoe)
SOLE_THICKNESS = 0.010    # v3: was 0.012 (child shoe ratio)
HAIR_OFFSET = 0.005       # v2: was 0.008 (helmet)       # hair cap stands this far off the skull


@dataclass(frozen=True)
class Ring:
    """One elliptical loft ring: height z, half-width, half-depth."""
    z: float
    half_width: float
    half_depth: float


@dataclass(frozen=True)
class ShirtSpec:
    rings: tuple[Ring, ...]        # hem -> waist -> rib -> chest -> shoulder
                                   # -> slope -> neckline -> collar
    hem_z: float                   # v3: must be below pants waistband (overlap)
    neckline_z: float              # v3: neckline ring height
    collar_radius: float           # v3: collar band radius (neck + clearance)
    collar_z: float                # v3: collar top height
    sleeve_length: float           # shoulder joint to cuff (long sleeve)
    sleeve_radius_top: float       # at deltoid/upper arm
    sleeve_radius_elbow: float     # v2: measured elbow + ease (not average)
    sleeve_radius_cuff: float      # at wrist + ease
    neckline_radius: float
    hem_band_height: float = SHIRT_HEM_BAND  # v5: straight hem band
    collar_base_radius: float = 0.0  # v6: low ring overlapping slope
    collar_base_z: float = 0.0       # v6: its height (below neckline)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class PantsSpec:
    waist: Ring
    hip: Ring
    thigh_radius: float
    knee_radius: float
    calf_radius: float             # v2: calf belly, > knee
    ankle_radius: float
    crotch_z: float                # v2: shaped rise bottom (no block)
    seat: Ring                     # v2: shaped seat ring above crotch
    crotch: Ring                   # v2: narrow/shallow crotch ring
    inseam: float                  # crotch (hip landmark) to ankle
    rise: float                    # waistband z minus crotch z
    waistband_z: float
    waistband_top_z: float         # v3: top of waistband band
    hem_z: float                   # just above the ankle

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class ShoeSpec:
    length: float                  # foot_length + toe ease
    width: float                   # foot_width + 2 * side ease
    height: float                  # foot_height + top ease
    sole_thickness: float

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class HairSpec:
    style: str                     # v4: swept/short/ponytail/bun/bald
    cap_half_width: float          # head_width/2 + offset
    cap_half_depth: float          # head_depth/2 + offset
    cap_top_z: float               # crown + volume height (v4)
    volume_height: float           # v4: hair mass above crown
    front_offset: float            # v4: quiff/front mass forward shift
    tail_length: float             # v4: ponytail length (0 otherwise)
    bun_radius: float              # v4: bun size (0 otherwise)
    hairline_z: float              # front hairline (forehead)
    hairline_side_z: float         # v2: lower at sides
    hairline_back_z: float         # v2: lowest at back
    # v6 continuous-loft parameters (G36/G40): ONE sculpted mesh
    # from hair_edge_profile(); silhouette differs from skull by
    # diagonal fringe + quiff, but stays close (board: ~1.06x head
    # width, 0.14-0.18 HH above crown). v5's overlapping masses
    # read as a chunky helmet and were rejected.
    fringe_asymmetry: float = 0.0  # edge z difference at +/-45deg
    quiff_height: float = 0.0      # front rise above crown (= volume)
    quiff_forward: float = 0.0     # crown-ring forward offset scale
    side_taper: float = 0.0        # side edge closeness 0..1
    sideburn_length: float = 0.0   # sideburn dip below above-ear edge
    back_drop: float = 0.0         # nape edge below side edge
    width_ratio: float = 1.0       # max hair width / head width
    sides: int = 16                # loft angles (faceted, continuous)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Wardrobe:
    shirt: ShirtSpec
    pants: PantsSpec
    shoes: ShoeSpec
    hair: HairSpec

    def to_dict(self) -> dict:
        return asdict(self)


def shirt_spec(m: Measurements) -> ShirtSpec:
    """Shirt rings follow torso landmarks, each widened by SHIRT_EASE.

    The shoulder ring uses chest width (the shirt body), while the
    sleeves — separate tubes along the arms — cover the shoulders.
    The neckline ring is a circle of neck radius + clearance.
    """
    hem_z = m.z_hip - SHIRT_HEM_DROP
    # v5 G34: crew neck — opening sits low at the neck base so skin
    # neck shows above the rib; v4 sat 35% up the neck + 20mm band
    # and read as a turtleneck.
    # v6: clamp below the chin — child neck_length floors at 20mm
    # while the real chin-neck-base gap can be ~1mm, which put the
    # collar above the chin.
    neckline_z = min(m.z_neck_base + m.neck_length * 0.10,
                     m.z_chin - 0.020)
    collar_radius = m.neck_radius + COLLAR_CLEARANCE
    collar_base_z = neckline_z - 0.017  # adult: neck_base-12mm
    collar_base_radius = m.neck_radius + COLLAR_BASE_CLEARANCE
    rings = (
        # v3: hem flares over the pants waistband/hip (gap G14) —
        # hem must be outside pants in width AND depth at its height.
        Ring(z=hem_z,
             half_width=m.hip_width / 2 + SHIRT_EASE + SHIRT_HEM_FLARE,
             half_depth=m.hip_depth / 2 + SHIRT_EASE + SHIRT_HEM_FLARE),
        # v6 G39: hip ring — the shirt side runs straight hem->hip
        # (over the pants hip/waistband), taper concentrated
        # hip->waist; v5 tapered straight from the hem band and
        # left a point at the band corner + skin at the hips.
        Ring(z=m.z_hip + 0.03,
             half_width=m.hip_width / 2 + SHIRT_EASE + SHIRT_HEM_FLARE * 0.5,
             half_depth=m.hip_depth / 2 + SHIRT_EASE + SHIRT_HEM_FLARE * 0.5),
        Ring(z=m.z_waist,
             half_width=m.waist_width / 2 + SHIRT_EASE,
             half_depth=m.waist_depth / 2 + SHIRT_EASE),
        # v3: rib ring between waist and chest so the torso taper is
        # a curve, not two straight walls (gap G18).
        Ring(z=(m.z_waist + m.z_chest) / 2,
             half_width=(m.waist_width + m.chest_width) / 4 + SHIRT_EASE,
             half_depth=(m.waist_depth + m.chest_depth) / 4 + SHIRT_EASE),
        Ring(z=m.z_chest,
             half_width=m.chest_width / 2 + SHIRT_EASE,
             half_depth=m.chest_depth / 2 + SHIRT_EASE),
        # Shoulder ring follows the trapezius slope — narrower than
        # chest, at shoulder-joint height, not a vertical wall.
        # v3: depth raised so skin slope ring cannot poke through.
        # v6: clamped below collar-base (child neck is very short,
        # ring heights must stay ordered).
        Ring(z=min(m.z_shoulder + m.height_m * 0.012,
                   collar_base_z - 0.024),
             half_width=m.shoulder_width * 0.40 + SHIRT_EASE,
             half_depth=m.chest_depth * 0.50 + SHIRT_EASE),
        # v3: slope ring halfway shoulder->neckline, depth still
        # covering the torso trapezius ring (gap G15).
        Ring(z=min((m.z_shoulder + neckline_z) / 2,
                   collar_base_z - 0.012),
             half_width=m.shoulder_width * 0.30 + SHIRT_EASE,
             half_depth=m.neck_radius * 1.75 + SHIRT_EASE),
        # v6 G38: collar-base ring, low and wider, overlapping the
        # shirt slope and covering the torso top ring — v5 jumped
        # slope -> wide neckline and skin showed inside the collar.
        Ring(z=collar_base_z,
             half_width=collar_base_radius,
             half_depth=collar_base_radius),
        Ring(z=neckline_z,
             half_width=m.neck_radius + NECKLINE_CLEARANCE,
             half_depth=m.neck_radius + NECKLINE_CLEARANCE),
        # v3: collar band — small ring hugging the neck above the
        # neckline, closing the skin shelf.
        Ring(z=neckline_z + COLLAR_HEIGHT,
             half_width=collar_radius,
             half_depth=collar_radius),
    )
    return ShirtSpec(
        rings=rings,
        hem_z=hem_z,
        neckline_z=neckline_z,
        collar_radius=collar_radius,
        collar_z=neckline_z + COLLAR_HEIGHT,
        # Long sleeve: full upper arm + forearm, stopping at the wrist.
        sleeve_length=m.upper_arm_length + m.forearm_length,
        sleeve_radius_top=m.upper_arm_radius * 1.18 + SLEEVE_EASE,
        sleeve_radius_elbow=m.elbow_radius + SLEEVE_EASE,
        sleeve_radius_cuff=m.wrist_radius + SLEEVE_EASE + 0.004,
        neckline_radius=m.neck_radius + NECKLINE_CLEARANCE,
        collar_base_radius=collar_base_radius,
        collar_base_z=collar_base_z,
    )


def pants_spec(m: Measurements) -> PantsSpec:
    """Pants: pelvis rings from waist/hip + ease, leg tubes from radii.

    Knee radius interpolates thigh->shin (the knee itself is slimmer
    than both muscle bellies, but a straight trouser leg keeps some
    room there, hence the average plus ease).
    """
    waistband_z = m.z_waist
    hem_z = m.z_ankle + 0.02
    # Shaped rise: pelvis narrows toward the crotch so no flat panel
    # hangs between the leg lofts (gap G8) — but v3: depth must stay
    # OUTSIDE the torso pelvis bottom or skin pokes through the
    # front as a triangle (gap G14). Seat/crotch depth factors are
    # therefore tied to hip_depth with the pelvis bottom covered.
    crotch_z = m.z_hip - m.thigh_radius * 0.85
    return PantsSpec(
        waist=Ring(z=waistband_z,
                   half_width=m.waist_width / 2 + PANTS_EASE,
                   half_depth=m.waist_depth / 2 + PANTS_EASE),
        hip=Ring(z=m.z_hip,
                 half_width=m.hip_width / 2 + PANTS_EASE,
                 half_depth=m.hip_depth / 2 + PANTS_EASE),
        thigh_radius=m.thigh_radius + PANTS_LEG_EASE,
        knee_radius=m.knee_radius + PANTS_LEG_EASE,
        calf_radius=m.shin_radius + PANTS_LEG_EASE,
        ankle_radius=m.ankle_radius + PANTS_LEG_EASE + 0.004,
        crotch_z=crotch_z,
        seat=Ring(z=m.z_hip - m.thigh_radius * 0.45,
                  half_width=m.hip_width * 0.46 + PANTS_EASE,
                  half_depth=m.hip_depth * 0.50 + PANTS_EASE),
        crotch=Ring(z=crotch_z,
                    half_width=abs(m.joint_hip[0]) + m.thigh_radius * 0.55,
                    half_depth=max(m.hip_depth * 0.42,
                                   m.pelvis_bottom_half_depth + PANTS_EASE)
                    + PANTS_EASE),
        inseam=crotch_z - m.z_ankle,
        rise=waistband_z - crotch_z,
        waistband_z=waistband_z,
        waistband_top_z=waistband_z + PANTS_WAISTBAND_HEIGHT,
        hem_z=hem_z,
    )


def shoe_spec(m: Measurements) -> ShoeSpec:
    """Shoe box dimensions from foot measurements plus named ease."""
    return ShoeSpec(
        length=m.foot_length + SHOE_LENGTH_EASE,
        width=m.foot_width + 2 * SHOE_WIDTH_EASE,
        height=m.foot_height + SHOE_HEIGHT_EASE,
        sole_thickness=SOLE_THICKNESS,
    )


# ---------------------------------------------------------------------------
# Hair: one continuous sculpted loft (v6, gaps G36/G40)
# ---------------------------------------------------------------------------
# v5 built hair from 5 overlapping capped masses; Bruk's screenshots
# showed a boxy helmet with chunk seams. The board's hair is a single
# continuous surface. So hair is now a loft whose every ring point is
# a smooth function of angle theta (0 = front centre, +/-90deg =
# sides, 180deg = back; character faces -Y, +X is character-left):
#
#   edge height/radius vary by angle (diagonal fringe, recessed
#   temples, sideburn dip, above-ear side, nape drop), rings rise
#   hairline -> crown, crown rings offset forward/up at the front
#   (quiff) and flatten toward the back, underside tucked into the
#   head. Adjacent-angle deltas are bounded by construction — the
#   tests prove continuity, width and height ratios from numbers.

# Per-style profile parameters:
#   edge lift (added to all edge heights, HH), fringe asymmetry
#   (HH, swept/ponytail only), width ratio, side taper, back lift
_HAIR_STYLES = {
    "swept":    dict(edge_lift=0.00, asym=0.09, width=1.065,
                     taper=0.45),
    "short":    dict(edge_lift=0.035, asym=0.0, width=1.045,
                     taper=0.35),
    "ponytail": dict(edge_lift=-0.01, asym=0.05, width=1.055,
                     taper=0.25),
    "bun":      dict(edge_lift=0.02, asym=0.0, width=1.050,
                     taper=0.25),
    "bald":     dict(edge_lift=0.0, asym=0.0, width=1.0, taper=0.0),
}

# Edge control points: (|theta| deg from front, edge z / HH above
# chin, edge radius factor vs head half-width/half-depth).
_HAIR_EDGE_CONTROLS = (
    (0.0,   0.80, 1.010),   # front hairline centre
    (30.0,  0.78, 1.005),   # fringe sweeping toward temple
    (50.0,  0.72, 0.995),   # temple recessed (edge higher/tighter)
    (65.0,  0.64, 1.020),   # sideburn point (dip, in front of ear)
    (85.0,  0.67, 1.030),   # side above the ear
    (110.0, 0.62, 1.035),   # behind ear, descending
    (140.0, 0.54, 1.040),   # back of skull
    (180.0, 0.48, 1.035),   # nape
)


def _smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _interp(t: float, controls) -> float:
    """Smoothstep interpolation over (t, value) control points."""
    for (t0, v0), (t1, v1) in zip(controls, controls[1:]):
        if t <= t1:
            return v0 + (v1 - v0) * _smoothstep((t - t0) / (t1 - t0))
    return controls[-1][1]


def hair_edge_profile(style: str, theta: float) -> tuple[float, float]:
    """(edge z fraction of HH above chin, edge radius factor).

    Smoothstep interpolation over control angles, plus the diagonal
    fringe: an asymmetric offset that lowers one front side and
    raises the other (swept/ponytail only — short/bun symmetric).
    """
    params = _HAIR_STYLES[style]
    deg = abs(math.degrees(theta)) % 360.0
    if deg > 180.0:
        deg = 360.0 - deg
    controls = _HAIR_EDGE_CONTROLS
    for (d0, z0, r0), (d1, z1, r1) in zip(controls, controls[1:]):
        if deg <= d1:
            t = _smoothstep((deg - d0) / (d1 - d0))
            z_frac = z0 + (z1 - z0) * t
            radius = r0 + (r1 - r0) * t
            break
    else:
        z_frac, radius = controls[-1][1], controls[-1][2]
    # Diagonal fringe: strongest at the front corners, zero at
    # centre front, sides and back.
    frontness = max(0.0, math.cos(theta)) ** 0.35
    z_frac += (-params["asym"] / 2.0) * math.sin(theta) * frontness
    return z_frac + params["edge_lift"], radius


def hair_surface_points(m: Measurements, hair: HairSpec,
                        rings_t=(0.0, 0.30, 0.55, 0.78, 0.92, 1.0)):
    """Loft rings of (x, y, z) points for the continuous hair mesh.

    Returns (rings, top_center, underside_center): rings[0] is the
    hairline edge, rings[-1] a small crown ring; the builder fans
    the crown ring to top_center and a tucked underside ring
    (rings[0] scaled inside the head, appended last) to
    underside_center, closing ONE mesh with no chunk seams.
    """
    hw, hd, hh = m.head_width / 2, m.head_depth / 2, m.head_height
    volume = hair.volume_height / hh if hh else 0.0
    sides = hair.sides
    rings = []
    for t in rings_t:
        ring = []
        # Crown rings drift forward (quiff) and slightly toward the
        # swept side; the edge ring stays on the hairline.
        center_y = -hair.quiff_forward * 0.45 * t * t
        center_x = -hw * 0.07 * t if hair.fringe_asymmetry else 0.0
        for i in range(sides):
            theta = 2.0 * math.pi * i / sides  # 0 front, +90deg +X
            edge_z, edge_r = hair_edge_profile(hair.style, theta)
            # Crown height: full volume at front, flattening back.
            top_z = 1.0 + volume * (0.72 + 0.28 * math.cos(theta))
            z_frac = edge_z + (top_z - edge_z) * _smoothstep(t)
            # Radius: edge -> small crown ring. The factor curve
            # bulges slightly at t=0.3 so the widest silhouette
            # (~width_ratio x head) sits above the ears, then
            # closes over the crown.
            factor = _interp(t, ((0.0, 1.0),
                                 (0.30, hair.width_ratio / 1.03),
                                 (0.55, 0.94), (0.78, 0.70),
                                 (0.92, 0.40), (1.0, 0.17)))
            radius = edge_r * factor
            ring.append((center_x + math.sin(theta) * hw * radius,
                         center_y - math.cos(theta) * hd * radius,
                         m.z_chin + hh * z_frac))
        rings.append(ring)
    # Underside tuck ring: edge scaled inside the skull, dropped
    # below the hairline, so the closed mesh never gaps at the edge.
    tuck = []
    for i in range(sides):
        theta = 2.0 * math.pi * i / sides
        edge_z, edge_r = hair_edge_profile(hair.style, theta)
        tuck.append((math.sin(theta) * hw * edge_r * 0.80,
                     -math.cos(theta) * hd * edge_r * 0.80,
                     m.z_chin + hh * (edge_z - 0.07)))
    rings.append(tuck)
    top_center = (-hw * 0.07 if hair.fringe_asymmetry else 0.0,
                  -hair.quiff_forward * 0.45,
                  m.z_crown + hair.volume_height * 0.86)
    underside_center = (0.0, 0.0, m.z_chin + hh * 0.55)
    return rings, top_center, underside_center


def hair_spec(m: Measurements) -> HairSpec:
    """Continuous-loft hair spec (v6, gaps G36/G40).

    Dimensions from head measurements + per-style profile
    parameters above. Volume (above crown) comes from
    measurements.HAIR_VOLUME_RATIOS: swept 0.16 HH (v5 0.20 read
    as a helmet), short 0.07, ponytail 0.11, bun 0.12. Width is
    capped near the board's ~1.06x head width. Fringe asymmetry is
    the MEASURED edge difference at +/-45deg from the profile, so
    the spec number is what the mesh actually does.
    """
    style = m.hair_style
    hh, hd = m.head_height, m.head_depth
    params = _HAIR_STYLES[style]
    front_z, _ = hair_edge_profile(style, 0.0)
    side_z, _ = hair_edge_profile(style, math.radians(85.0))
    back_z, _ = hair_edge_profile(style, math.pi)
    burn_z, _ = hair_edge_profile(style, math.radians(65.0))
    low_z, _ = hair_edge_profile(style, math.radians(45.0))
    high_z, _ = hair_edge_profile(style, math.radians(-45.0))
    return HairSpec(
        style=style,
        cap_half_width=m.head_width / 2 * params["width"],
        cap_half_depth=m.head_depth / 2 * params["width"],
        cap_top_z=m.z_crown + m.hair_volume_height,
        volume_height=m.hair_volume_height,
        front_offset=hd * 0.13 if style == "swept" else hd * 0.06,
        tail_length=m.head_height * 1.45 if style == "ponytail" else 0.0,
        bun_radius=m.head_width * 0.30 if style == "bun" else 0.0,
        hairline_z=m.z_chin + hh * front_z,
        hairline_side_z=m.z_chin + hh * side_z,
        hairline_back_z=m.z_chin + hh * back_z,
        fringe_asymmetry=hh * abs(high_z - low_z),
        quiff_height=m.hair_volume_height,
        quiff_forward=hd * (0.13 if style == "swept" else
                            0.07 if style in ("ponytail", "bun") else
                            0.04 if style == "short" else 0.0),
        side_taper=params["taper"],
        sideburn_length=hh * max(0.0, side_z - burn_z),
        back_drop=hh * max(0.0, side_z - back_z),
        width_ratio=params["width"],
        sides=16,
    )


def wardrobe_for(m: Measurements) -> Wardrobe:
    """All garment specs for one measurement set."""
    return Wardrobe(shirt=shirt_spec(m), pants=pants_spec(m),
                    shoes=shoe_spec(m), hair=hair_spec(m))
