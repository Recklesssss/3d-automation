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

SHIRT_EASE = 0.008        # v2: was 0.012 (boxy shirt)        # regular-fit shirt: ~1.2 cm air gap per side
SHIRT_HEM_DROP = 0.04     # hem sits this far below the hip landmark
SLEEVE_EASE = 0.005       # v2: was 0.010 (sleeve tubes)       # sleeve radius over arm radius
NECKLINE_CLEARANCE = 0.018  # neckline radius over neck radius
PANTS_EASE = 0.008        # trousers sit closer than a shirt
PANTS_LEG_EASE = 0.007    # v2: was 0.012 (trouser tubes)    # leg tube radius over leg radius
SHOE_LENGTH_EASE = 0.015  # toe room
SHOE_WIDTH_EASE = 0.008   # per side
SHOE_HEIGHT_EASE = 0.006  # v2: was 0.012  # over the top of the foot
SOLE_THICKNESS = 0.012    # v2: was 0.018
HAIR_OFFSET = 0.005       # v2: was 0.008 (helmet)       # hair cap stands this far off the skull


@dataclass(frozen=True)
class Ring:
    """One elliptical loft ring: height z, half-width, half-depth."""
    z: float
    half_width: float
    half_depth: float


@dataclass(frozen=True)
class ShirtSpec:
    rings: tuple[Ring, ...]        # hem -> waist -> chest -> shoulder -> neckline
    sleeve_length: float           # shoulder joint to cuff (long sleeve)
    sleeve_radius_top: float       # at deltoid/upper arm
    sleeve_radius_elbow: float     # v2: measured elbow + ease (not average)
    sleeve_radius_cuff: float      # at wrist + ease
    neckline_radius: float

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
    cap_half_width: float          # head_width/2 + offset
    cap_half_depth: float          # head_depth/2 + offset
    cap_top_z: float               # crown + offset
    hairline_z: float              # front hairline (forehead)
    hairline_side_z: float         # v2: lower at sides
    hairline_back_z: float         # v2: lowest at back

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
    rings = (
        Ring(z=m.z_hip - SHIRT_HEM_DROP,
             half_width=m.hip_width / 2 + SHIRT_EASE,
             half_depth=m.hip_depth / 2 + SHIRT_EASE),
        Ring(z=m.z_waist,
             half_width=m.waist_width / 2 + SHIRT_EASE,
             half_depth=m.waist_depth / 2 + SHIRT_EASE),
        Ring(z=m.z_chest,
             half_width=m.chest_width / 2 + SHIRT_EASE,
             half_depth=m.chest_depth / 2 + SHIRT_EASE),
        # v2: shoulder ring follows the trapezius slope — narrower
        # than chest, at shoulder-joint height, not a vertical wall.
        Ring(z=m.z_shoulder + m.height_m * 0.012,
             half_width=m.shoulder_width * 0.40 + SHIRT_EASE,
             half_depth=m.chest_depth * 0.44 + SHIRT_EASE),
        Ring(z=m.z_neck_base + m.neck_length * 0.25,
             half_width=m.neck_radius + NECKLINE_CLEARANCE,
             half_depth=m.neck_radius + NECKLINE_CLEARANCE),
    )
    return ShirtSpec(
        rings=rings,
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
    # v2 shaped rise: pelvis narrows and shallows toward the crotch
    # so no flat panel hangs between the leg lofts (gap G8).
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
                  half_depth=m.hip_depth * 0.44 + PANTS_EASE),
        crotch=Ring(z=crotch_z,
                    half_width=abs(m.joint_hip[0]) + m.thigh_radius * 0.55,
                    half_depth=m.hip_depth * 0.30 + PANTS_EASE),
        inseam=crotch_z - m.z_ankle,
        rise=waistband_z - crotch_z,
        waistband_z=waistband_z,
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
    """Hair cap: head ellipsoid radii + HAIR_OFFSET on every side.

    Front hairline at 78% of head height, sides 62%, back 48% —
    a shaped edge, not the v1 horizontal helmet ring (gap G2).
    """
    return HairSpec(
        cap_half_width=m.head_width / 2 + HAIR_OFFSET,
        cap_half_depth=m.head_depth / 2 + HAIR_OFFSET,
        cap_top_z=m.z_crown + HAIR_OFFSET,
        hairline_z=m.z_chin + m.head_height * 0.78,
        hairline_side_z=m.z_chin + m.head_height * 0.62,
        hairline_back_z=m.z_chin + m.head_height * 0.48,
    )


def wardrobe_for(m: Measurements) -> Wardrobe:
    """All garment specs for one measurement set."""
    return Wardrobe(shirt=shirt_spec(m), pants=pants_spec(m),
                    shoes=shoe_spec(m), hair=hair_spec(m))
