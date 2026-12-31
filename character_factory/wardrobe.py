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

SHIRT_EASE = 0.012        # regular-fit shirt: ~1.2 cm air gap per side
SHIRT_HEM_DROP = 0.04     # hem sits this far below the hip landmark
SLEEVE_EASE = 0.010       # sleeve radius over arm radius
NECKLINE_CLEARANCE = 0.018  # neckline radius over neck radius
PANTS_EASE = 0.010        # trousers sit closer than a shirt
PANTS_LEG_EASE = 0.012    # leg tube radius over leg radius
SHOE_LENGTH_EASE = 0.015  # toe room
SHOE_WIDTH_EASE = 0.008   # per side
SHOE_HEIGHT_EASE = 0.012  # over the top of the foot
SOLE_THICKNESS = 0.018
HAIR_OFFSET = 0.008       # hair cap stands this far off the skull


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
    sleeve_radius_top: float       # at upper arm
    sleeve_radius_cuff: float      # at forearm/wrist
    neckline_radius: float

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class PantsSpec:
    waist: Ring
    hip: Ring
    thigh_radius: float
    knee_radius: float
    ankle_radius: float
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
    hairline_z: float              # where the cap edge sits on the forehead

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
        Ring(z=m.z_shoulder,
             half_width=m.chest_width / 2 + SHIRT_EASE,
             half_depth=m.chest_depth / 2 + SHIRT_EASE),
        Ring(z=m.z_neck_base + m.neck_length * 0.25,
             half_width=m.neck_radius + NECKLINE_CLEARANCE,
             half_depth=m.neck_radius + NECKLINE_CLEARANCE),
    )
    return ShirtSpec(
        rings=rings,
        # Long sleeve: full upper arm + forearm, stopping at the wrist.
        sleeve_length=m.upper_arm_length + m.forearm_length,
        sleeve_radius_top=m.upper_arm_radius + SLEEVE_EASE,
        sleeve_radius_cuff=m.forearm_radius + SLEEVE_EASE,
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
    return PantsSpec(
        waist=Ring(z=waistband_z,
                   half_width=m.waist_width / 2 + PANTS_EASE,
                   half_depth=m.waist_depth / 2 + PANTS_EASE),
        hip=Ring(z=m.z_hip,
                 half_width=m.hip_width / 2 + PANTS_EASE,
                 half_depth=m.hip_depth / 2 + PANTS_EASE),
        thigh_radius=m.thigh_radius + PANTS_LEG_EASE,
        knee_radius=(m.thigh_radius + m.shin_radius) / 2 + PANTS_LEG_EASE,
        ankle_radius=m.shin_radius * 0.8 + PANTS_LEG_EASE,
        inseam=m.z_hip - m.z_ankle,
        rise=waistband_z - m.z_hip,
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

    Hairline sits at 72% of head height above the chin (forehead
    occupies roughly the top third of the face in this stylisation).
    """
    return HairSpec(
        cap_half_width=m.head_width / 2 + HAIR_OFFSET,
        cap_half_depth=m.head_depth / 2 + HAIR_OFFSET,
        cap_top_z=m.z_crown + HAIR_OFFSET,
        hairline_z=m.z_chin + m.head_height * 0.72,
    )


def wardrobe_for(m: Measurements) -> Wardrobe:
    """All garment specs for one measurement set."""
    return Wardrobe(shirt=shirt_spec(m), pants=pants_spec(m),
                    shoes=shoe_spec(m), hair=hair_spec(m))
