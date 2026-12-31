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

from dataclasses import asdict, dataclass

from character_factory.measurements import Measurements

# ---------------------------------------------------------------------------
# Ease allowances (metres of extra room over the body, per side)
# ---------------------------------------------------------------------------

SHIRT_EASE = 0.008        # v2: was 0.012 (boxy shirt)
SHIRT_HEM_DROP = 0.04     # hem sits this far below the hip landmark
SHIRT_HEM_FLARE = 0.003   # v5: was 0.006 (pointed front flap, G35);
                          # still outside pants (ease 0.008+0.003 > 0.006)
SHIRT_HEM_BAND = 0.028    # v5: straight hem band height (G35)
SLEEVE_EASE = 0.005       # v2: was 0.010 (sleeve tubes)
NECKLINE_CLEARANCE = 0.016  # v5: crew-neck opening (was 0.010, G34)
COLLAR_CLEARANCE = 0.012  # v5: collar rib radius over neck radius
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
    # v5 sculpted-mass parameters (G28): the hair silhouette must
    # differ measurably from the skull — diagonal fringe, raised
    # quiff pushed forward, tapered sides with sideburn points.
    fringe_asymmetry: float = 0.0  # hairline z difference L vs R
    quiff_height: float = 0.0      # front mass rise above crown
    quiff_forward: float = 0.0     # front mass forward of forehead
    side_taper: float = 0.0        # side mass bottom narrowing 0..1
    sideburn_length: float = 0.0   # sideburn point below side hairline
    back_drop: float = 0.0         # back mass below back hairline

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
    neckline_z = m.z_neck_base + m.neck_length * 0.10
    collar_radius = m.neck_radius + COLLAR_CLEARANCE
    rings = (
        # v3: hem flares over the pants waistband/hip (gap G14) —
        # hem must be outside pants in width AND depth at its height.
        Ring(z=hem_z,
             half_width=m.hip_width / 2 + SHIRT_EASE + SHIRT_HEM_FLARE,
             half_depth=m.hip_depth / 2 + SHIRT_EASE + SHIRT_HEM_FLARE),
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
        Ring(z=m.z_shoulder + m.height_m * 0.012,
             half_width=m.shoulder_width * 0.40 + SHIRT_EASE,
             half_depth=m.chest_depth * 0.50 + SHIRT_EASE),
        # v3: slope ring halfway shoulder->neckline, depth still
        # covering the torso trapezius ring (gap G15).
        Ring(z=(m.z_shoulder + neckline_z) / 2,
             half_width=m.shoulder_width * 0.30 + SHIRT_EASE,
             half_depth=m.neck_radius * 1.75 + SHIRT_EASE),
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


def hair_spec(m: Measurements) -> HairSpec:
    """Hair as overlapping sculpted MASSES (v5, gap G28).

    v4 was one angle-dependent ring loft and still read as a
    straight-edged cap: horizontal hairline, flat sides, skull
    silhouette. The board's hair is a sculpted mass — raised front
    quiff, DIAGONAL swept fringe (asymmetric hairline), sides
    tapering above the ears with sideburn points, back mass to the
    nape. Those are explicit parameters here, per style, all
    functions of head height/depth; the builder lofts overlapping
    faceted masses (top / fringe / sides / back) from them.
    Front hairline centre 75% of head height, sides 62%, back 46%.
    """
    style = m.hair_style
    hh, hd = m.head_height, m.head_depth
    # Per-style mass parameters: (offset factor, fringe asymmetry /
    # HH, quiff height / HH, quiff forward / HD, side taper,
    # sideburn / HH, back drop / HH)
    params = {
        "swept":    (1.7, 0.11, 0.20, 0.17, 0.45, 0.10, 0.04),
        "short":    (0.9, 0.045, 0.08, 0.06, 0.35, 0.07, 0.02),
        "ponytail": (1.3, 0.03, 0.12, 0.05, 0.25, 0.03, 0.06),
        "bun":      (1.2, 0.02, 0.13, 0.04, 0.25, 0.03, 0.05),
        "bald":     (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
    }[style]
    offset_f, asym, quiff_h, quiff_f, taper, sideburn, back_drop = params
    offset = HAIR_OFFSET * offset_f
    return HairSpec(
        style=style,
        cap_half_width=m.head_width / 2 + offset,
        cap_half_depth=m.head_depth / 2 + offset,
        cap_top_z=m.z_crown + m.hair_volume_height,
        volume_height=m.hair_volume_height,
        front_offset=hd * quiff_f,
        tail_length=m.head_height * 1.45 if style == "ponytail" else 0.0,
        bun_radius=m.head_width * 0.30 if style == "bun" else 0.0,
        hairline_z=m.z_chin + hh * 0.75,
        hairline_side_z=m.z_chin + hh * 0.62,
        hairline_back_z=m.z_chin + hh * 0.46,
        fringe_asymmetry=hh * asym,
        quiff_height=hh * quiff_h,
        quiff_forward=hd * quiff_f,
        side_taper=taper,
        sideburn_length=hh * sideburn,
        back_drop=hh * back_drop,
    )


def wardrobe_for(m: Measurements) -> Wardrobe:
    """All garment specs for one measurement set."""
    return Wardrobe(shirt=shirt_spec(m), pants=pants_spec(m),
                    shoes=shoe_spec(m), hair=hair_spec(m))
