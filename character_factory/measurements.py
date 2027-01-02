"""Explicit anthropometric measurement model — pure Python, no bpy.

This is the heart of the factory and the deliberate opposite of the
MakeHuman approach. MakeHuman hides its proportions inside a base mesh
plus morph targets: you can slide a value, but you cannot easily ask
"how wide is the waist, in metres, and which formula produced it?"
Here every dimension the builder or the wardrobe needs is a named field
on :class:`Measurements`, produced by a visible formula below.

Model summary
-------------
* Primary inputs: ``gender`` (0 = female, 1 = male), ``age_years``,
  ``muscle`` (0..1), ``weight`` (0..1), optional ``height_m``.
* Height, when not given, is interpolated from a small age/gender
  growth table (``_HEIGHT_TABLE``).
* Body proportions use the classical "head unit" system: total height
  divided by a head count that grows with age (~5 heads for a young
  child, ~7.5 for an adult). This is why children look like children
  here instead of scaled-down adults — the head is relatively bigger
  and the legs relatively shorter.
* Segment landmarks (knee, hip, waist, chest, shoulder, chin) are
  fractions of total height, interpolated between child and adult
  values by ``_adult_factor(age)``.
* Widths/depths are fractions of height with named gender, muscle and
  weight coefficients, so e.g. "weight up => waist up" is one visible
  multiplication, not a morph target.
* Optional ``overrides`` apply bounded scale factors to a few named
  dimensions (head, shoulders, hips, arm length, leg length).

Coordinate convention (matches Blender): metres, Z up, ground at
z = 0, character faces -Y, character's left is +X. A-pose: arms angled
down ``ARM_ANGLE_DEG`` degrees below horizontal.

Every number below is either a named constant or commented with its
reasoning. If a proportion looks wrong in Blender, the fix is a
one-line change here — and the wardrobe follows automatically because
it is derived from these same measurements (see wardrobe.py).
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

# ---------------------------------------------------------------------------
# Named model constants (the "knobs" of the measurement model)
# ---------------------------------------------------------------------------

ARM_ANGLE_DEG = 35.0          # A-pose: upper arms this far below horizontal
FOREARM_EXTRA_ANGLE_DEG = 7.0  # v3: natural slight elbow bend (forearm steeper)
ADULT_AGE = 18.0              # age at which adult proportions fully apply
CHILD_REF_AGE = 4.0           # age at which child proportions fully apply

# Head-unit counts: total height / head height, by age.
# Classical proportion guides: ~5 heads at age 4-5, ~6 at 8, ~7 at 14,
# ~7.5 for an adult. Interpolated linearly between anchor ages.
_HEAD_UNITS_TABLE = (
    (4.0, 5.0),
    (6.0, 5.5),
    (8.0, 6.0),
    (10.0, 6.5),
    (12.0, 6.9),
    (14.0, 7.2),
    (18.0, 7.5),
)
# v9 (board close study): board figures are stylized ~6.5-7 heads,
# head reads larger. proportion_style selects the table; landmarks
# below recompute from the bigger head (chin/neck/face/hair), body
# landmarks stay height fractions so wardrobe still derives cleanly.
PROPORTION_STYLES = ("realistic", "stylized")
_HEAD_UNITS_STYLIZED = (
    (4.0, 4.6), (6.0, 5.0), (8.0, 5.5), (10.0, 5.9),
    (12.0, 6.25), (14.0, 6.55), (18.0, 6.8),
)
OUTER_SLEEVE_STYLES = ("full", "rolled")  # board jacket: rolled 3/4
# v18 STYLE_PLAN (REFERENCE S1/S7): style_mode is THE style switch.
# "board" = low segment counts + flat-shaded planes (the board
# look); "smooth" = v8/v9 dense smooth-shaded legacy (default, so
# Trinity/existing specs never change silently). Character presets
# opt into board. Board proportions: head ~1/7 of height (adult).
STYLE_MODES = ("smooth", "board")
_HEAD_UNITS_BOARD = (
    (4.0, 4.8), (6.0, 5.3), (8.0, 5.8), (10.0, 6.2),
    (12.0, 6.5), (14.0, 6.8), (18.0, 7.0),
)
# Mobility module slot (Bruk lineup: wheelchair man, cane woman).
# Pose + prop only (mobility.py); gait/hand geometry locked.
MOBILITY_STYLES = ("none", "wheelchair", "cane")

# Typical standing height (m) by age, female and male columns.
# Rough population medians; only used when height_m is not supplied.
_HEIGHT_TABLE = (
    # age, female_m, male_m
    (2.0, 0.86, 0.87),
    (4.0, 1.03, 1.04),
    (6.0, 1.15, 1.16),
    (8.0, 1.27, 1.28),
    (10.0, 1.38, 1.38),
    (12.0, 1.50, 1.49),
    (14.0, 1.60, 1.63),
    (16.0, 1.64, 1.72),
    (18.0, 1.65, 1.75),
    (90.0, 1.65, 1.75),  # flat after adulthood (no shrinkage model in v1)
)

# Landmark heights as fractions of total height: (child, adult).
# Children carry their height in the torso/head; adults in the legs,
# so hip/knee fractions rise with age.
_LANDMARK_FRACTIONS = {
    "ankle": (0.045, 0.040),
    "knee": (0.240, 0.285),
    "hip": (0.450, 0.530),        # hip joint / pelvis centre
    "waist": (0.560, 0.600),
    "chest": (0.690, 0.720),
    "shoulder": (0.782, 0.800),   # shoulder joint (v2: sloped, below neck)
    "neck_base": (0.822, 0.838),  # drop neck->shoulder = 0.038H adult
}

# Torso widths as fractions of height: (female, male) at muscle=weight=0.5
# reference build. Shoulders/chest wider on males, hips wider on females.
_WIDTH_FRACTIONS = {
    "shoulder": (0.238, 0.262),  # deltoid cap adds the rest (v2)
    "chest": (0.170, 0.190),
    "waist": (0.134, 0.146),    # v2: stronger chest->waist taper
    "hip": (0.185, 0.170),
}
# Torso depths (front-to-back) as fractions of height: (female, male).
_DEPTH_FRACTIONS = {
    "chest": (0.105, 0.110),
    "waist": (0.090, 0.095),
    "hip": (0.115, 0.105),
}

# How strongly muscle / weight move each dimension. A coefficient of
# 0.20 means going 0 -> 1 on that input scales the dimension by +20%
# relative to the 0.5 reference (i.e. +/-10% around reference).
_MUSCLE_COEF = {"shoulder": 0.12, "chest": 0.16, "waist": 0.04, "hip": 0.02}
_WEIGHT_COEF = {"shoulder": 0.04, "chest": 0.10, "waist": 0.34, "hip": 0.24}
_DEPTH_MUSCLE_COEF = {"chest": 0.10, "waist": 0.02, "hip": 0.02}
_DEPTH_WEIGHT_COEF = {"chest": 0.14, "waist": 0.40, "hip": 0.28}

# Limb lengths as fractions of height (adult values; arm fractions are
# roughly age-stable, leg length follows the hip landmark instead).
UPPER_ARM_FRACTION = 0.170
FOREARM_FRACTION = 0.145
HAND_FRACTION = 0.114   # v2: hand ~= 0.86 x head height (adult)
FOOT_LENGTH_FRACTION = 0.150   # adult; children slightly larger (see code)
FOOT_WIDTH_FRACTION = 0.052   # v3: was 0.055 (shoe width/length 0.40)

# Limb radii as fractions of height at reference build.
_RADIUS_FRACTIONS = {
    "upper_arm": 0.026,   # v2: was 0.030 (tube arms in screenshot)
    "forearm": 0.020,     # v2: was 0.024
    "thigh": 0.047,       # v2: was 0.052 (trouser tubes)
    "shin": 0.032,        # calf belly; v2: was 0.034
    "neck": 0.034,        # floor; actual neck also tied to head (below)
}
# Joint narrowing ratios (v2, REFERENCE.md): joints are narrower than
# the muscle bellies either side — the main anti-tube silhouette cue.
ELBOW_RATIO = 0.76        # elbow radius / upper-arm radius
WRIST_RATIO = 0.62        # wrist radius / forearm radius
KNEE_RATIO = 0.64         # knee radius / thigh radius
ANKLE_RATIO = 0.60        # ankle radius / calf (shin) radius
NECK_HEAD_RATIO = 0.20    # neck radius / head height
_RADIUS_MUSCLE_COEF = {"upper_arm": 0.45, "forearm": 0.35, "thigh": 0.30,
                       "shin": 0.25, "neck": 0.25}
_RADIUS_WEIGHT_COEF = {"upper_arm": 0.30, "forearm": 0.20, "thigh": 0.35,
                       "shin": 0.25, "neck": 0.20}

# Head shape: width/depth as fractions of head height.
HEAD_WIDTH_RATIO = 0.79   # v5: was 0.76 (v4 face long/rectangular, G32)
# Hand shape ratios (v3, REFERENCE.md G13): length was right in v2,
# but width/thickness made brown blocks. Real hand: width ~0.44x
# length, palm thickness ~0.13x length (2.6 cm on a 20 cm hand).
HAND_WIDTH_RATIO = 0.44
HAND_THICKNESS_RATIO = 0.13
HEAD_DEPTH_RATIO = 0.87

# --- Face model (v4, REFERENCE.md G20-G27) -------------------------------
# Ratios read off Bruk's design board (stylized realism: bigger eyes
# and stronger brows than anatomy, features INSET into face planes).
# Heights are fractions of head height above the chin.
# v5 (G29-G34): v4 features were correctly placed but undersized —
# small droopy eyes, long narrow nose, thin mouth, narrow jaw.
# Board features are bolder: bigger angular eyes, thick brows close
# to the eyes, shorter/wider nose, wider fuller mouth, strong jaw.
FACE_MOUTH_Z = 0.21        # mouth line (v5: was 0.20)
FACE_NOSE_BASE_Z = 0.36    # underside of nose (v5: was 0.33)
FACE_NOSE_TIP_Z = 0.415    # v5: was 0.39 (shorter nose)
FACE_NOSE_BRIDGE_Z = 0.575  # bridge break below brow (v5: was 0.60)
FACE_CHEEK_Z = 0.44        # cheekbone widest point
FACE_JAW_Z = 0.16          # jaw angle
FACE_EYE_Z = 0.53          # eye centre line (~half head height)
FACE_BROW_Z = 0.605        # brow line, close to eyes (v5: was 0.63)
FACE_EAR_Z = 0.49          # ear centre ~ eye/nose span
EYE_WIDTH_RATIO = 0.24     # v9: angular rectangular board eyes     # eye width / head width (v5: was 0.19)
EYE_HEIGHT_RATIO = 0.078    # v9: flatter rectangle, not round   # eye height / head height (v5: was 0.060)
EYE_CENTER_X_RATIO = 0.235  # eye centre offset / head width
EYE_PROTRUSION = 0.002     # iris stands this proud of face plane (m)
EYE_INSET_RATIO = 0.035    # eye centre behind face plane / head depth
IRIS_WIDTH_RATIO = 0.58    # iris width / eye width (v5: bigger iris)
BROW_WIDTH_RATIO = 0.29     # v9: very thick/long board brows    # brow length / head width (v5: was 0.24)
NOSE_WIDTH_RATIO = 0.24     # v9: straighter, less trapezoid    # nose base width / head width (v5: 0.21)
NOSE_PROJECTION_RATIO = 0.18  # tip projection / head depth
MOUTH_WIDTH_RATIO = 0.43   # mouth width / head width (v5: was 0.36)
EAR_HEIGHT_RATIO = 0.26    # ear height / head height (v5: was 0.30)
HAIR_VOLUME_RATIOS = {     # hair above crown / head height
    # v6 G40: board 0.14-0.18; v5 swept 0.20 read as a helmet.
    # v9: board quiff is substantial; swept to top of board range.
    # v17 board Hair Types x7: swept/quiff/curly/wavy/
    # side_part/slick/long (+ legacy short/ponytail/bun/bald).
    "swept": 0.18, "quiff": 0.21, "curly": 0.19, "wavy": 0.16,
    "side_part": 0.13, "slick": 0.09, "long": 0.12,
    "short": 0.08, "ponytail": 0.12, "bun": 0.13,
    "bald": 0.0,
}

HAIR_STYLES = tuple(HAIR_VOLUME_RATIOS)
# v17 board Facial Hair x8 (+ legacy "beard" = full_beard alias
# kept so elder presets/Trinity specs never break).
FACIAL_HAIR_STYLES = ("none", "stubble", "moustache", "goatee",
                      "short_beard", "full_beard", "boxed_beard",
                      "chinstrap", "beard")
# v17 board Accessory Options x5 (+ none).
ACCESSORIES = ("none", "glasses", "cap", "sunglasses",
               "headphones", "beanie")

# --- v17 Customization Board feature library -------------------
# Face Types x4 (+ standard = pre-v17 default, unchanged).
# Values are head-param scale factors (HEAD_SHAPE_BOUNDS);
# explicit spec["head"] values override per-key.
FACE_TYPES = {
    "standard": {"jaw": 1.0, "chin": 1.0, "cheek": 1.0, "brow": 1.0},
    "square":   {"jaw": 1.18, "chin": 1.15, "cheek": 1.02, "brow": 1.15},
    "oval":     {"jaw": 0.95, "chin": 0.95, "cheek": 1.00, "brow": 0.95},
    "round":    {"jaw": 0.82, "chin": 0.80, "cheek": 1.12, "brow": 0.85},
    "long":     {"jaw": 0.90, "chin": 1.10, "cheek": 0.90, "brow": 1.00},
}
# Nose Types x6: width/projection scales + tip/base z shifts
# (fractions of head height). Board row: straight, aquiline
# (roman hump, tip down), button (small, tip up), broad,
# narrow, upturned.
NOSE_TYPES = {
    "straight": {"width": 1.00, "projection": 1.00, "tip_dz": 0.000, "base_dz": 0.000},
    "aquiline": {"width": 0.92, "projection": 1.18, "tip_dz": -0.018, "base_dz": -0.008},
    "button":   {"width": 0.82, "projection": 0.78, "tip_dz": 0.020, "base_dz": 0.010},
    "broad":    {"width": 1.22, "projection": 0.92, "tip_dz": -0.004, "base_dz": -0.004},
    "narrow":   {"width": 0.78, "projection": 1.05, "tip_dz": 0.004, "base_dz": 0.002},
    "upturned": {"width": 0.95, "projection": 0.88, "tip_dz": 0.028, "base_dz": 0.016},
}
# Eyebrow Types x4: thickness/width scales, resting angle add
# (deg, + inner up), arch height (fraction of head height,
# builder raises the brow mid-point by this).
BROW_TYPES = {
    "straight_thick": {"thickness": 1.00, "width": 1.00, "angle": 0.0, "arch": 0.000},  # = v9 board brow (default, unchanged)
    "angled":         {"thickness": 1.00, "width": 1.00, "angle": -10.0, "arch": 0.004},
    "arched":         {"thickness": 0.80, "width": 0.95, "angle": 4.0, "arch": 0.022},
    "tapered":        {"thickness": 0.90, "width": 1.12, "angle": 0.0, "arch": 0.008},
}
# Eye Types x6: width/height/iris scales, inset add (m, +
# deeper), eyelid openness multiplier.
EYE_TYPES = {
    "almond":   {"width": 1.00, "height": 1.00, "iris": 1.00, "inset": 0.000, "lid": 1.00},
    "round":    {"width": 0.92, "height": 1.30, "iris": 1.08, "inset": -0.001, "lid": 1.05},
    "narrow":   {"width": 1.05, "height": 0.68, "iris": 0.92, "inset": 0.001, "lid": 0.85},
    "wide":     {"width": 1.18, "height": 1.05, "iris": 1.00, "inset": 0.000, "lid": 1.00},
    "deep_set": {"width": 0.95, "height": 0.92, "iris": 0.95, "inset": 0.004, "lid": 0.92},
    "hooded":   {"width": 1.00, "height": 0.85, "iris": 0.98, "inset": 0.002, "lid": 0.78},
}
# Body Types x4 (+ custom = explicit muscle/weight, legacy).
# (muscle, weight) defaults, used only when the spec does not
# set muscle/weight explicitly.
BODY_TYPES = {
    "custom": None,
    "slim": (0.30, 0.22),
    "average": (0.50, 0.45),
    "athletic": (0.78, 0.38),
    "heavy": (0.45, 0.85),
}
# Palette / material / lighting preset names (data in
# library.py; names validated here so measure() stays the
# single spec gate and library.py can import measurements
# without a cycle).
PALETTE_NAMES = ("none", "board_blue", "board_warm",
                 "board_dark", "board_earth")
MATERIAL_PRESETS = ("board_matte", "soft_fabric", "glossy",
                    "metallic")
LIGHTING_PRESETS = ("none", "warm_key", "blue_rim",
                    "dramatic", "golden")

# Outfit system (v7, REFERENCE.md G41-G48): board outfits are
# layered — open jacket/hoodie/cardigan over a tee, belted jeans,
# shorts, long skirt. Styles are validated enums; garment dims are
# calculated in wardrobe.py from these selections + measurements.
# v17 board Clothing Options x6 (open_shirt/hoodie/flannel/
# suit/puffer/tee) + legacy jacket_tee/cardigan.
TOP_STYLES = ("tee", "jacket_tee", "hoodie", "cardigan",
              "open_shirt", "flannel", "suit", "puffer")
# Outer-layer styles (everything except plain tee): connected
# cloth panels + sleeves over the inner tee.
OUTER_TOP_STYLES = tuple(t for t in TOP_STYLES if t != "tee")

# Detail pass (v8, REFERENCE.md G49+): Bruk approved the base and
# asked to "increase the poly and details, use the reference".
# The board is smooth-shaded stylized realism, not flat facets:
# denser lofts + smooth-by-angle shading + modelled micro-detail
# (strand grooves, nostrils, stitching, laces). detail_level is a
# validated spec field; every density number lives in this table
# so poly budget is a formula, not a builder guess. low ~= v7
# density (fast iteration), medium default, high = board detail
# (all examples). Hand/finger SHAPE is locked at every level.
DETAIL_LEVELS = ("low", "medium", "high")
DETAIL_DENSITY = {
    "low":    dict(torso_sides=16, garment_sides=16, head_sides=16,
                   limb_sides=10, hair_sides=16, hair_rings=6,
                   panel_cols=9, tube_sides=8, ellipsoid_segments=12,
                   ellipsoid_rings=8, ring_subdiv=1, head_subdiv=1,
                   smooth_angle_deg=50.0, hair_grooves=0,
                   stitch_strips=0, lace_pairs=0, face_detail=0),
    "medium": dict(torso_sides=24, garment_sides=24, head_sides=24,
                   limb_sides=16, hair_sides=24, hair_rings=9,
                   panel_cols=13, tube_sides=10, ellipsoid_segments=18,
                   ellipsoid_rings=12, ring_subdiv=2, head_subdiv=2,
                   smooth_angle_deg=42.0, hair_grooves=5,
                   stitch_strips=1, lace_pairs=3, face_detail=1),
    "high":   dict(torso_sides=32, garment_sides=32, head_sides=32,
                   limb_sides=20, hair_sides=32, hair_rings=12,
                   panel_cols=17, tube_sides=12, ellipsoid_segments=24,
                   ellipsoid_rings=16, ring_subdiv=3, head_subdiv=3,
                   smooth_angle_deg=38.0, hair_grooves=7,
                   stitch_strips=2, lace_pairs=4, face_detail=2),
}


def detail_density(level: str) -> dict:
    """Density table for a detail level (copy; loud on typos)."""
    if level not in DETAIL_DENSITY:
        raise ValueError(
            f"detail_level must be one of {', '.join(DETAIL_LEVELS)}, "
            f"got {level!r}")
    return dict(DETAIL_DENSITY[level])


# v9 shading policy (G57): v8 screenshot showed flat facets because
# (1) a stray module-level _density(ctx) line crashed the builder at
# import, so the opened .blend was the previous v7 build, and
# (2) WeightedNormal keep_sharp/FACE_AREA_WITH_ANGLE can re-facet.
# Policy: plain smooth polygons + Blender 4.1+ Smooth-by-Angle op
# (defensive), NO WeightedNormal, clear custom split normals.
SHADING_POLICY = {
    level: dict(use_smooth=True, weighted_normal=False,
                clear_custom_normals=True,
                smooth_by_angle_deg=DETAIL_DENSITY[level]["smooth_angle_deg"],
                box_flat=True)
    for level in DETAIL_LEVELS
}


def shading_policy(level: str) -> dict:
    if level not in SHADING_POLICY:
        raise ValueError(f"detail_level must be one of {DETAIL_LEVELS}, got {level!r}")
    return dict(SHADING_POLICY[level])


# v18 S2: board density -- counted off the board silhouette
# (shirt ~5-6 planes across, sleeves/legs ~6-8 around, hair
# ~10-14 front facets). Overrides detail_level in board mode:
# detail_level=high must NOT resurrect 32-side smooth tubes.
# v20: Bruk board_man screenshots -- 14/12/10 + flat shading
# read as Lego blocks, not the board. Board facets are SMALL
# with soft value steps: more sides everywhere (torso/garment
# 18, head 18 stations, limbs 12, hair 24x7) and smooth-by-
# angle ~55deg so planes read without hard Lego edges.
# v22: hair drops to 12x5 -- v21 18x7 + smooth-by-angle read
# as a smooth helmet; board hair is a few large flat facets.
# v26: back to 18x7 FLAT-shaded (v22 flat_objects keeps the
# facets) -- at 12x5 the back-top chord cut inside the skull
# (skin patch through hair, Bruk v25 profile) and the 30deg
# chords read as a wig rim. Density is coverage, not smoothing.
# v33 hair topology guide: 24 edge vertices stay (hairline
# definition) but only 5 ring levels = 4 large triangulated
# bands with diagonal sweep flow (wardrobe_extract
# BOARD_HAIR_RINGS_T); groove strips off -- facet flow
# replaces drawn-on strands.
BOARD_DENSITY = dict(
    torso_sides=18, garment_sides=18, head_sides=18,
    limb_sides=12, hair_sides=20, hair_rings=5,  # v35 back grid cols
    panel_cols=9, tube_sides=8, ellipsoid_segments=14,
    ellipsoid_rings=8, ring_subdiv=1, head_subdiv=1,
    smooth_angle_deg=55.0, hair_grooves=0,
    stitch_strips=1, lace_pairs=2, face_detail=1)


def style_density(m) -> dict:
    """Density for a measured character (style_mode wins)."""
    if m.style_mode == "board":
        return dict(BOARD_DENSITY)
    return detail_density(m.detail_level)


def style_shading_policy(m) -> dict:
    """Board shading (v20): smooth-by-angle ~55deg.

    v18 flat-everything + 12-14 sides read as Lego in Bruk's
    screenshots; the board's facets are small with SOFT value
    steps. Smooth polygons + a wide smooth-by-angle threshold
    keeps plane breaks (brow shelf, jaw turn, shirt folds)
    while rounding the small facet steps between them.
    Smooth mode keeps the v9 policy exactly.
    """
    if m.style_mode == "board":
        # v22: head + hair FLAT-shaded only (board facets);
        # body/cloth keep smooth-by-angle soft steps. v21
        # smoothed everything and the head/hair read as a
        # smooth blob/helmet in Bruk's screenshot.
        return dict(use_smooth=True, weighted_normal=False,
                    clear_custom_normals=True,
                    smooth_by_angle_deg=BOARD_DENSITY[
                        "smooth_angle_deg"],
                    box_flat=True, flat=False, board=True,
                    flat_objects=("Head", "Hair", "Bun",
                                  "Ponytail", "FacialHair"))
    policy = shading_policy(m.detail_level)
    policy["flat"] = False
    policy["board"] = False
    policy["flat_objects"] = ()
    return policy


def cloth_smooth_iterations(m) -> dict:
    """Board cloth smoothing (v20: piece 2, seam 3 at 18
    sides -- v18 1/2 left Lego steps on the shirt);
    smooth legacy keeps artist smoothing (piece 3, seam 6)."""
    if m.style_mode == "board":
        return {"piece": 2, "seam": 3}
    return {"piece": 3, "seam": 6}


def rig_queue_action(has_armature: bool, already_pending: bool,
                     already_rigged: bool) -> str:
    """v9.1 deferred-rig decision (pure; builder applies it).

    Objects created in steps 02-04 exist before the step-05 rig.
    They must QUEUE (weights preserved) and be rigged in step 06,
    never crash on a missing armature and never stay unrigged.
    Returns 'rig_now', 'queue', 'already_queued' or 'already_rigged'.
    """
    if already_rigged:
        return "already_rigged"
    if has_armature:
        return "rig_now"
    return "already_queued" if already_pending else "queue"


def estimated_loft_faces(sides: int, rings: int) -> int:
    """Quad faces in an open loft (caps excluded) — poly budgeting."""
    return sides * max(0, rings - 1)

BOTTOM_STYLES = ("jeans", "trousers", "shorts", "skirt")  # v17 trousers = board black pants
SKIRT_LENGTHS = ("knee", "midi", "long")

# Expression presets: named construction-time parameters (shape keys
# are a later phase). brow_angle_deg: + inner end up (sad), - inner
# down (angry). mouth_curve: + corners up (smile), - corners down.
# v17 board Expressions x8: neutral/angry/smile(grin)/
# surprised/sad/fear/disgust/determined. teeth_show and
# nose_wrinkle are 0..1 builder detail drivers.
EXPRESSIONS = {
    "neutral":   {"brow_angle_deg": 0.0, "brow_height": 0.0,
                  # v9: slight corner lift, board neutral is not a slit
                  "eyelid_openness": 0.95, "mouth_curve": 0.18,
                  "mouth_width_scale": 1.0, "mouth_open": 0.0,
                  "teeth_show": 0.0, "nose_wrinkle": 0.0},
    "smile":     {"brow_angle_deg": 4.0, "brow_height": 0.06,
                  "eyelid_openness": 0.82, "mouth_curve": 1.0,
                  "mouth_width_scale": 1.18, "mouth_open": 0.25,
                  "teeth_show": 1.0, "nose_wrinkle": 0.0},
    "angry":     {"brow_angle_deg": -22.0, "brow_height": -0.10,
                  "eyelid_openness": 0.72, "mouth_curve": -0.45,
                  "mouth_width_scale": 0.92, "mouth_open": 0.10,
                  "teeth_show": 0.0, "nose_wrinkle": 0.3},
    "sad":       {"brow_angle_deg": 20.0, "brow_height": 0.04,
                  "eyelid_openness": 0.78, "mouth_curve": -1.0,
                  "mouth_width_scale": 0.90, "mouth_open": 0.0,
                  "teeth_show": 0.0, "nose_wrinkle": 0.0},
    "surprised": {"brow_angle_deg": 8.0, "brow_height": 0.16,
                  "eyelid_openness": 1.12, "mouth_curve": 0.0,
                  "mouth_width_scale": 0.72, "mouth_open": 1.0,
                  "teeth_show": 0.0, "nose_wrinkle": 0.0},
    "fear":      {"brow_angle_deg": 16.0, "brow_height": 0.10,
                  "eyelid_openness": 1.15, "mouth_curve": -0.35,
                  "mouth_width_scale": 1.05, "mouth_open": 0.55,
                  "teeth_show": 0.4, "nose_wrinkle": 0.2},
    "disgust":   {"brow_angle_deg": -12.0, "brow_height": -0.06,
                  "eyelid_openness": 0.70, "mouth_curve": -0.70,
                  "mouth_width_scale": 0.88, "mouth_open": 0.18,
                  "teeth_show": 0.3, "nose_wrinkle": 1.0},
    "determined": {"brow_angle_deg": -14.0, "brow_height": -0.05,
                  "eyelid_openness": 0.85, "mouth_curve": -0.10,
                  "mouth_width_scale": 0.95, "mouth_open": 0.0,
                  "teeth_show": 0.0, "nose_wrinkle": 0.0},
}

# Valid input bounds. Outside these the model is not meaningful, so we
# refuse loudly instead of producing a broken character.
BOUNDS = {
    "gender": (0.0, 1.0),
    "age_years": (2.0, 90.0),
    "height_m": (0.75, 2.20),
    "muscle": (0.0, 1.0),
    "weight": (0.0, 1.0),
}
OVERRIDE_BOUNDS = (0.70, 1.40)
KNOWN_OVERRIDES = ("head_scale", "shoulder_scale", "hip_scale",
                   "arm_length_scale", "leg_length_scale")

# Head-shape module params (modular presets, presets.py): bounded
# scale factors on the measured face dims, set via spec["head"].
# 1.0 = measurement-model default face. This is how a preset
# names a face — head/square is jaw/chin/brow up, head/round is
# jaw/chin down + cheek up — without copied builder code. The
# builder already consumes jaw/chin/cheek/brow measurements, so
# scaling them here is the whole wiring; caps in measure() keep
# extreme combos inside the head silhouette.
HEAD_SHAPE_BOUNDS = {
    "jaw": (0.65, 1.25),    # jaw_half_width scale
    "chin": (0.60, 1.40),   # chin_half_width + projection scale
    "cheek": (0.80, 1.20),  # cheek_half_width scale
    "brow": (0.50, 1.60),   # brow thickness + width scale
}

Vec3 = tuple[float, float, float]


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _interp_table(table, age: float, column: int = 1) -> float:
    """Linear interpolation over an (age, value...) anchor table."""
    if age <= table[0][0]:
        return table[0][column]
    for prev, nxt in zip(table, table[1:]):
        if age <= nxt[0]:
            t = (age - prev[0]) / (nxt[0] - prev[0])
            return _lerp(prev[column], nxt[column], t)
    return table[-1][column]


def _adult_factor(age: float) -> float:
    """0 at CHILD_REF_AGE, 1 at ADULT_AGE, linear between.

    Drives every child->adult proportion blend in the model.
    """
    t = (age - CHILD_REF_AGE) / (ADULT_AGE - CHILD_REF_AGE)
    return min(1.0, max(0.0, t))


def _check(name: str, value: float) -> float:
    lo, hi = BOUNDS[name]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number, got {value!r}")
    if not math.isfinite(value) or not (lo <= value <= hi):
        raise ValueError(f"{name} must be between {lo} and {hi}, got {value}")
    return float(value)


@dataclass(frozen=True)
class Measurements:
    """Every dimension the builder and wardrobe need, in metres.

    Produced only by :func:`measure`. Frozen: a character build works
    from one immutable measurement set, so body, rig and wardrobe can
    never disagree mid-build.
    """

    # Inputs echoed back (resolved values, e.g. derived height).
    gender: float
    age_years: float
    muscle: float
    weight: float
    height_m: float
    head_units: float           # height / head height actually used

    # Head and neck.
    head_height: float
    head_width: float
    head_depth: float
    neck_length: float
    neck_radius: float

    # Face landmarks (v4): absolute z heights + sizes, all derived
    # from head dims with age/gender adjustments in measure().
    eye_center_x: float         # offset from centreline
    eye_z: float
    eye_width: float
    eye_height: float
    eye_inset_depth: float      # eye centre behind the face plane
    eye_protrusion: float       # iris proud of face plane (<= 4 mm)
    iris_width: float           # v5: iris size (bigger, alert eyes)
    iris_height: float
    brow_base_angle_deg: float  # v5: resting brow slope (outer down)
    brow_z: float
    brow_width: float
    brow_thickness: float
    nose_bridge_z: float
    nose_tip_z: float
    nose_base_z: float
    nose_width: float           # at the base (nostrils)
    nose_projection: float      # tip forward of face plane
    mouth_z: float
    mouth_width: float
    mouth_height: float         # lip stack height, closed
    cheek_z: float
    cheek_half_width: float
    jaw_z: float
    jaw_half_width: float
    chin_half_width: float      # v5: chin breadth (stronger chin)
    chin_projection: float      # v5: chin forward of jaw plane
    ear_z: float
    head_jaw_scale: float       # spec["head"] params echoed
    head_chin_scale: float
    head_cheek_scale: float
    head_brow_scale: float
    ear_height: float
    ear_width: float            # front-to-back
    hair_volume_height: float   # hair mass above crown (style-driven)

    # Style / expression selections echoed from the spec (validated).
    hair_style: str
    facial_hair: str
    accessory: str
    expression: str
    top_style: str              # v7/v17 outfit system
    bottom_style: str           # jeans/trousers/shorts/skirt
    # v17 board library selections echoed (validated enums).
    face_type: str
    nose_type: str
    brow_type: str
    eye_type: str
    body_type: str
    palette: str
    material_preset: str
    lighting_preset: str
    brow_arch: float            # brow mid-point raise (m)
    teeth_show: float           # expression driver 0..1
    nose_wrinkle: float         # expression driver 0..1
    tucked_top: bool            # v7: tee ends inside waistband
    skirt_length: str           # v7: knee/midi/long (skirt only)
    detail_level: str           # v8: low/medium/high density+detail
    style_mode: str             # v18: board (flat facets) / smooth
    proportion_style: str       # v9: realistic 7.5 / stylized 6.8 heads
    outer_sleeve: str           # v9: full / rolled (board jacket)
    mobility: str               # none / wheelchair / cane (module)
    brow_angle_deg: float
    brow_height_offset: float   # fraction of head height
    eyelid_openness: float
    mouth_curve: float
    mouth_width_scale: float
    mouth_open: float

    # Torso widths and depths.
    shoulder_width: float       # outer shoulder to outer shoulder
    chest_width: float
    chest_depth: float
    waist_width: float
    waist_depth: float
    hip_width: float
    hip_depth: float

    # Landmark heights (z of each level, ground = 0).
    z_ankle: float
    z_knee: float
    z_hip: float
    z_waist: float
    z_chest: float
    z_shoulder: float
    z_neck_base: float
    z_chin: float
    z_crown: float              # == height_m

    # Arm segments.
    upper_arm_length: float
    forearm_length: float
    hand_length: float
    upper_arm_radius: float
    elbow_radius: float
    forearm_radius: float
    wrist_radius: float
    hand_width: float
    hand_thickness: float

    # Leg segments.
    thigh_length: float
    shin_length: float
    foot_length: float
    foot_width: float
    foot_height: float
    thigh_radius: float
    knee_radius: float
    shin_radius: float          # calf belly radius
    ankle_radius: float

    # Pelvis bottom (lowest torso ring) — wardrobe must cover this
    # in depth or skin pokes through the pants front (v3, gap G14).
    pelvis_bottom_z: float
    pelvis_bottom_half_width: float
    pelvis_bottom_half_depth: float

    # Joint positions in A-pose. Left side (+X); mirror x for right.
    joint_shoulder: Vec3
    joint_elbow: Vec3
    joint_wrist: Vec3
    joint_hip: Vec3
    joint_knee: Vec3
    joint_ankle: Vec3

    overrides: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """JSON-serialisable dict (tuples become lists via asdict)."""
        return asdict(self)


def measure(spec: dict) -> Measurements:
    """Compute all measurements from a character spec dict.

    Spec keys: ``gender`` (0..1, default 0.5), ``age_years``
    (default 30), ``muscle`` (0..1, default 0.5), ``weight``
    (0..1, default 0.5), optional ``height_m``, optional
    ``overrides`` dict of bounded scale factors (see KNOWN_OVERRIDES).
    Unknown top-level keys are ignored here (colours etc. belong to
    the builder), but unknown override names raise, because a typo'd
    override silently doing nothing is worse than an error.
    """
    if not isinstance(spec, dict):
        raise ValueError(f"spec must be a dict, got {type(spec).__name__}")

    gender = _check("gender", spec.get("gender", 0.5))
    age = _check("age_years", spec.get("age_years", 30.0))
    # v17 body_type: board slim/average/athletic/heavy derive
    # muscle/weight defaults; explicit spec values always win.
    body_type = spec.get("body_type", "custom")
    if body_type not in BODY_TYPES:
        raise ValueError(
            f"body_type must be one of {', '.join(BODY_TYPES)}, "
            f"got {body_type!r}")
    _body_defaults = BODY_TYPES[body_type] or (0.5, 0.5)
    muscle = _check("muscle", spec.get("muscle", _body_defaults[0]))
    weight = _check("weight", spec.get("weight", _body_defaults[1]))

    overrides = dict(spec.get("overrides") or {})
    for name, value in overrides.items():
        if name not in KNOWN_OVERRIDES:
            raise ValueError(
                f"unknown override {name!r}; known: {', '.join(KNOWN_OVERRIDES)}")
        lo, hi = OVERRIDE_BOUNDS
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not (lo <= value <= hi):
            raise ValueError(f"override {name} must be between {lo} and {hi}, "
                             f"got {value!r}")

    # --- Head-shape module params: bounded, loud on typos. -------
    head_params = dict(spec.get("head") or {})
    if not isinstance(head_params, dict):
        raise ValueError(f"head must be an object, got {head_params!r}")
    for name, value in head_params.items():
        if name not in HEAD_SHAPE_BOUNDS:
            raise ValueError(
                f"unknown head param {name!r}; known: "
                f"{', '.join(HEAD_SHAPE_BOUNDS)}")
        lo, hi = HEAD_SHAPE_BOUNDS[name]
        if isinstance(value, bool) \
                or not isinstance(value, (int, float)) \
                or not (lo <= value <= hi):
            raise ValueError(
                f"head.{name} must be between {lo} and {hi}, "
                f"got {value!r}")
    # v17 face_type supplies the head-param defaults; explicit
    # spec["head"] keys override per-key (preset numbers win).
    face_type = spec.get("face_type", "standard")
    if face_type not in FACE_TYPES:
        raise ValueError(
            f"face_type must be one of {', '.join(FACE_TYPES)}, "
            f"got {face_type!r}")
    _face_defaults = FACE_TYPES[face_type]
    jaw_scale = float(head_params.get("jaw", _face_defaults["jaw"]))
    chin_scale = float(head_params.get("chin", _face_defaults["chin"]))
    cheek_scale = float(head_params.get("cheek", _face_defaults["cheek"]))
    brow_scale = float(head_params.get("brow", _face_defaults["brow"]))

    # --- Style selections (v4): validated enums, loud on typos. -----
    def _choice(name, default, known):
        value = spec.get(name, default)
        if value not in known:
            raise ValueError(
                f"{name} must be one of {', '.join(known)}, got {value!r}")
        return value

    hair_style = _choice("hair_style", "swept", HAIR_STYLES)
    facial_hair = _choice("facial_hair", "none", FACIAL_HAIR_STYLES)
    accessory = _choice("accessory", "none", ACCESSORIES)
    expression = _choice("expression", "neutral", tuple(EXPRESSIONS))
    top_style = _choice("top_style", "tee", TOP_STYLES)
    bottom_style = _choice("bottom_style", "jeans", BOTTOM_STYLES)
    skirt_length = _choice("skirt_length", "midi", SKIRT_LENGTHS)
    detail_level = _choice("detail_level", "medium", DETAIL_LEVELS)
    style_mode = _choice("style_mode", "smooth", STYLE_MODES)
    proportion_style = _choice("proportion_style", "realistic",
                               PROPORTION_STYLES)
    outer_sleeve = _choice("outer_sleeve", "full", OUTER_SLEEVE_STYLES)
    mobility = _choice("mobility", "none", MOBILITY_STYLES)
    nose_type = _choice("nose_type", "straight", tuple(NOSE_TYPES))
    brow_type = _choice("brow_type", "straight_thick",
                        tuple(BROW_TYPES))
    eye_type = _choice("eye_type", "almond", tuple(EYE_TYPES))
    palette = _choice("palette", "none", PALETTE_NAMES)
    material_preset = _choice("material_preset", "board_matte",
                              MATERIAL_PRESETS)
    lighting_preset = _choice("lighting_preset", "none",
                              LIGHTING_PRESETS)
    tucked_top = spec.get("tucked", False)
    if not isinstance(tucked_top, bool):
        raise ValueError(f"tucked must be true/false, got {tucked_top!r}")
    expr = EXPRESSIONS[expression]

    # --- Height: explicit, or from the age/gender growth table. ------
    if spec.get("height_m") is not None:
        height = _check("height_m", spec["height_m"])
    else:
        female_h = _interp_table(_HEIGHT_TABLE, age, column=1)
        male_h = _interp_table(_HEIGHT_TABLE, age, column=2)
        height = _lerp(female_h, male_h, gender)

    adult = _adult_factor(age)
    # Build adjustments are centred on the 0.5 reference build.
    m_adj = muscle - 0.5
    w_adj = weight - 0.5

    # --- Head: head-unit system. --------------------------------------
    head_units = _interp_table(
        _HEAD_UNITS_BOARD if style_mode == "board"
        else _HEAD_UNITS_STYLIZED if proportion_style == "stylized"
        else _HEAD_UNITS_TABLE, age)
    head_height = height / head_units * overrides.get("head_scale", 1.0)
    # Male heads are marginally wider relative to height.
    head_width = head_height * HEAD_WIDTH_RATIO * _lerp(0.97, 1.03, gender)
    head_depth = head_height * HEAD_DEPTH_RATIO

    # --- Landmark heights. ---------------------------------------------
    z = {}
    for name, (child_frac, adult_frac) in _LANDMARK_FRACTIONS.items():
        z[name] = height * _lerp(child_frac, adult_frac, adult)
    z_chin = height - head_height
    # Neck spans neck_base -> chin; guard against extreme head_scale.
    neck_length = max(0.02, z_chin - z["neck_base"])

    # --- Torso widths/depths. ------------------------------------------
    # Children are narrower across the shoulders/chest relative to
    # height; scale those fractions up as the adult factor grows.
    child_narrowing = _lerp(0.85, 1.0, adult)

    def torso_width(name: str) -> float:
        base = _lerp(*_WIDTH_FRACTIONS[name], gender) * height
        scale = (1.0 + _MUSCLE_COEF[name] * m_adj
                 + _WEIGHT_COEF[name] * w_adj)
        return base * scale * child_narrowing

    def torso_depth(name: str) -> float:
        base = _lerp(*_DEPTH_FRACTIONS[name], gender) * height
        scale = (1.0 + _DEPTH_MUSCLE_COEF[name] * m_adj
                 + _DEPTH_WEIGHT_COEF[name] * w_adj)
        return base * scale

    shoulder_width = torso_width("shoulder") * overrides.get("shoulder_scale", 1.0)
    hip_width = torso_width("hip") * overrides.get("hip_scale", 1.0)

    # --- Limb lengths. ---------------------------------------------------
    arm_scale = overrides.get("arm_length_scale", 1.0)
    upper_arm_length = UPPER_ARM_FRACTION * height * arm_scale
    forearm_length = FOREARM_FRACTION * height * arm_scale
    hand_length = HAND_FRACTION * height * arm_scale

    # Leg length follows the hip landmark (children: shorter legs),
    # optionally scaled; knee/ankle split the remaining length.
    leg_scale = overrides.get("leg_length_scale", 1.0)
    thigh_length = (z["hip"] - z["knee"]) * leg_scale
    shin_length = (z["knee"] - z["ankle"]) * leg_scale

    # Children's feet are relatively longer; blend to the adult ratio.
    foot_length = height * _lerp(0.165, FOOT_LENGTH_FRACTION, adult)
    foot_width = FOOT_WIDTH_FRACTION * height * (1.0 + 0.15 * w_adj)
    foot_height = z["ankle"] * 0.62  # v2: was 0.9 (tall shoe boxes)

    # --- Radii. ------------------------------------------------------------
    def radius(name: str) -> float:
        base = _RADIUS_FRACTIONS[name] * height
        scale = (1.0 + _RADIUS_MUSCLE_COEF[name] * m_adj
                 + _RADIUS_WEIGHT_COEF[name] * w_adj)
        # Children's limbs are slimmer relative to height.
        return base * scale * _lerp(0.85, 1.0, adult)

    # Neck must support the head visually: radius tied to head height,
    # with the height-fraction radius as a floor for small heads.
    neck_radius = max(radius("neck"), head_height * NECK_HEAD_RATIO
                      * (1.0 + 0.25 * m_adj + 0.20 * w_adj))
    if style_mode == "board":
        neck_radius *= 1.10  # v34 thick neck / trapezius

    # --- Face landmarks (v4). ------------------------------------------
    # Children: bigger eyes, fuller cheeks, narrower jaw, smaller
    # mouth/nose. Males: wider jaw, thicker brows. Elderly: brow
    # sits lower, ears slightly larger (board age progression).
    elder = min(1.0, max(0.0, (age - 50.0) / 30.0))
    # v20 board proportions (Bruk close-up: slab chin, wide flat
    # mouth, block nose, oversized brows, diamond eyes). Board
    # close-up ratios are finer than the v9 bold-feature ratios;
    # smooth legacy/Trinity keep v9 numbers untouched.
    _board = style_mode == "board"
    _f_mouth = 0.82 if _board else 1.0    # v34 thin straight mouth
    # v22: v21 nose read as a narrow wedge, brows thin --
    # board nose base ~0.24x head, brows thick straight bars.
    _f_nose = 0.88 if _board else 1.0     # v34 smaller straight nose
    _f_brow_w = 1.02 if _board else 1.0
    _f_brow_t = 1.05 if _board else 1.0   # v34 thick straight bars
    _f_eye_w = 0.72 if _board else 1.0    # v34 smaller deep eyes
    _f_eye_h = 0.82 if _board else 1.0
    _f_chin = 0.80 if _board else 1.0
    _eye = EYE_TYPES[eye_type]
    _nose = NOSE_TYPES[nose_type]
    _brow = BROW_TYPES[brow_type]
    eye_width = head_width * EYE_WIDTH_RATIO * _lerp(1.18, 1.0, adult) \
        * _eye["width"] * _f_eye_w
    eye_height = head_height * EYE_HEIGHT_RATIO * _lerp(1.25, 1.0, adult) \
        * _eye["height"] * _f_eye_h
    jaw_half = head_width / 2 * _lerp(0.66, 0.88, adult) \
        * _lerp(0.95, 1.03, gender) * jaw_scale  # v9 board jaw
    # Cap inside the head silhouette: a square jaw may approach
    # cheek width, never exceed the cranium by more than 2%.
    jaw_half = min(jaw_half, head_width * 0.52)
    cheek_half = head_width / 2 * _lerp(0.99, 0.97, adult) \
        * (1.0 + 0.10 * w_adj) * cheek_scale
    cheek_half = min(cheek_half, head_width * 0.54)
    face = dict(
        eye_center_x=head_width * EYE_CENTER_X_RATIO,
        eye_z=z_chin + head_height * FACE_EYE_Z,
        eye_width=eye_width,
        eye_height=eye_height,
        eye_inset_depth=max(0.0, head_depth * EYE_INSET_RATIO
                            + _eye["inset"]),
        eye_protrusion=EYE_PROTRUSION,
        brow_z=z_chin + head_height * (FACE_BROW_Z - 0.02 * elder),
        brow_width=min(head_width * BROW_WIDTH_RATIO * brow_scale
                       * _brow["width"] * _f_brow_w,
                       head_width * 0.38),
        brow_thickness=head_height * _lerp(0.046, 0.066, gender)
        * brow_scale * _brow["thickness"] * _f_brow_t,
        iris_width=eye_width * IRIS_WIDTH_RATIO * _eye["iris"],
        iris_height=eye_height * 0.84 * _eye["iris"],
        # v34 reference brows are straight/horizontal.
        brow_base_angle_deg=(_lerp(5.0, 9.0, gender) * adult
        + _brow["angle"]) * (0.12 if _board else 1.0),
        nose_bridge_z=z_chin + head_height * FACE_NOSE_BRIDGE_Z,
        nose_tip_z=z_chin + head_height
        * (FACE_NOSE_TIP_Z + _nose["tip_dz"]),
        nose_base_z=z_chin + head_height
        * (FACE_NOSE_BASE_Z + _nose["base_dz"]),
        nose_width=head_width * NOSE_WIDTH_RATIO
        * _lerp(0.85, 1.0, adult) * _nose["width"] * _f_nose,
        nose_projection=head_depth * NOSE_PROJECTION_RATIO
        * _lerp(0.75, 1.0, adult) * _nose["projection"]
        * (0.88 if _board else 1.0),
        mouth_z=z_chin + head_height * FACE_MOUTH_Z,
        mouth_width=head_width * MOUTH_WIDTH_RATIO * _lerp(0.88, 1.0, adult) * _f_mouth,
        mouth_height=head_height * _lerp(0.065, 0.075, 1.0 - gender),
        cheek_z=z_chin + head_height * FACE_CHEEK_Z,
        cheek_half_width=cheek_half,
        jaw_z=z_chin + head_height * FACE_JAW_Z,
        jaw_half_width=jaw_half,
        chin_half_width=min(
            jaw_half * _lerp(0.48, 0.60, adult) * chin_scale
            * _f_chin,
            jaw_half * 0.85),
        chin_projection=head_depth * _lerp(0.05, 0.09, adult)
        * _lerp(0.9, 1.1, gender) * chin_scale,
        ear_z=z_chin + head_height * FACE_EAR_Z,
        head_jaw_scale=jaw_scale, head_chin_scale=chin_scale,
        head_cheek_scale=cheek_scale, head_brow_scale=brow_scale,
        # v34 large prominent ear at jaw-angle level.
        ear_height=head_height * EAR_HEIGHT_RATIO
        * (1.0 + 0.12 * elder) * (1.22 if _board else 1.0),
        ear_width=head_depth * 0.16 * (1.30 if _board else 1.0),
        hair_volume_height=head_height
        * HAIR_VOLUME_RATIOS[hair_style]
        * (0.58 if _board and hair_style in ("swept", "quiff")
           else 1.0),  # v36: v35 hair huge/tall box; swept close to skull
        hair_style=hair_style, facial_hair=facial_hair,
        accessory=accessory, expression=expression,
        top_style=top_style, bottom_style=bottom_style,
        tucked_top=tucked_top, skirt_length=skirt_length,
        detail_level=detail_level, style_mode=style_mode,
        proportion_style=proportion_style,
        outer_sleeve=outer_sleeve, mobility=mobility,
        face_type=face_type, nose_type=nose_type,
        brow_type=brow_type, eye_type=eye_type,
        body_type=body_type, palette=palette,
        material_preset=material_preset,
        lighting_preset=lighting_preset,
        brow_arch=head_height * _brow["arch"],
        teeth_show=expr["teeth_show"],
        nose_wrinkle=expr["nose_wrinkle"],
        brow_angle_deg=expr["brow_angle_deg"],
        brow_height_offset=expr["brow_height"],
        eyelid_openness=expr["eyelid_openness"] * _eye["lid"],
        mouth_curve=expr["mouth_curve"] * (0.25 if _board else 1.0),
        mouth_width_scale=expr["mouth_width_scale"],
        mouth_open=expr["mouth_open"],
    )

    # --- Joint positions (left side, A-pose). ------------------------------
    # Shoulder joint sits slightly inside the outer shoulder width.
    shoulder_x = shoulder_width / 2.0 - radius("upper_arm") * 0.6
    angle = math.radians(ARM_ANGLE_DEG)
    # Arm direction: outward (+X) and down, ARM_ANGLE_DEG below horizontal.
    arm_dir = (math.cos(angle), 0.0, -math.sin(angle))
    joint_shoulder = (shoulder_x, 0.0, z["shoulder"])
    joint_elbow = tuple(joint_shoulder[i] + arm_dir[i] * upper_arm_length
                        for i in range(3))
    # v3: forearm angled a few degrees steeper than the upper arm —
    # a perfectly straight arm reads as a stick (gap G17). Segment
    # lengths unchanged; only the elbow angle opens slightly.
    fore_angle = math.radians(ARM_ANGLE_DEG + FOREARM_EXTRA_ANGLE_DEG)
    fore_dir = (math.cos(fore_angle), 0.0, -math.sin(fore_angle))
    joint_wrist = tuple(joint_elbow[i] + fore_dir[i] * forearm_length
                        for i in range(3))

    # Hip joints sit at ~28% of hip width from centre (pelvis anatomy:
    # sockets are well inside the outer hip silhouette).
    hip_x = hip_width * 0.28
    joint_hip = (hip_x, 0.0, z["hip"])
    joint_knee = (hip_x, 0.0, z["hip"] - thigh_length)
    joint_ankle = (hip_x, 0.0, z["hip"] - thigh_length - shin_length)

    return Measurements(
        gender=gender, age_years=age, muscle=muscle, weight=weight,
        height_m=height, head_units=head_units,
        head_height=head_height, head_width=head_width, head_depth=head_depth,
        neck_length=neck_length, neck_radius=neck_radius, **face,
        shoulder_width=shoulder_width,
        chest_width=torso_width("chest"), chest_depth=torso_depth("chest"),
        waist_width=torso_width("waist"), waist_depth=torso_depth("waist"),
        hip_width=hip_width, hip_depth=torso_depth("hip"),
        z_ankle=z["ankle"], z_knee=z["knee"], z_hip=z["hip"],
        z_waist=z["waist"], z_chest=z["chest"], z_shoulder=z["shoulder"],
        z_neck_base=z["neck_base"], z_chin=z_chin, z_crown=height,
        upper_arm_length=upper_arm_length, forearm_length=forearm_length,
        hand_length=hand_length,
        upper_arm_radius=radius("upper_arm"),
        elbow_radius=radius("upper_arm") * ELBOW_RATIO,
        forearm_radius=radius("forearm"),
        wrist_radius=radius("forearm") * WRIST_RATIO,
        hand_width=hand_length * HAND_WIDTH_RATIO,
        hand_thickness=hand_length * HAND_THICKNESS_RATIO,
        thigh_length=thigh_length, shin_length=shin_length,
        foot_length=foot_length, foot_width=foot_width,
        foot_height=foot_height,
        thigh_radius=radius("thigh"),
        knee_radius=radius("thigh") * KNEE_RATIO,
        shin_radius=radius("shin"),
        ankle_radius=radius("shin") * ANKLE_RATIO,
        pelvis_bottom_z=z["hip"] - height * 0.028,
        pelvis_bottom_half_width=hip_width * 0.36,
        pelvis_bottom_half_depth=torso_depth("hip") * 0.36,
        joint_shoulder=joint_shoulder, joint_elbow=joint_elbow,
        joint_wrist=joint_wrist, joint_hip=joint_hip,
        joint_knee=joint_knee, joint_ankle=joint_ankle,
        overrides=overrides,
    )
