"""Garment dimensions derived from body measurements — pure Python.

This module is why the measurement model exists. Pro Blender
artists duplicate the body faces a garment covers, offset them
along normals by ease, Solidify, transfer the body weights, and
hide the covered skin. Since v11 the builder does exactly that
to our own skin meshes (Torso / UpperArm / Forearm / Thigh /
Shin): garment_extraction_plan() below is the pure face-region
contract (which skin faces, which opening cuts, how much ease),
and blender_build duplicates those actual polygons, offsets
their vertices along their normals, Solidifies, and copies the
skin vertex groups verbatim. v10's calculated loft "shells"
mimicked the numbers but were not this method -- Bruk inspected
the shirt/pants beside the character and called it. Detail
pieces with no skin faces under them (collar band, shoulder
yoke bridge, lapels, pockets, stitch, belt, hood, skirt flare)
remain measured lofts on top of the extracted garments.
Every garment dimension is still an explicit function:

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

from character_factory.measurements import Measurements, style_density

# ---------------------------------------------------------------------------
# Ease allowances (metres of extra room over the body, per side)
# ---------------------------------------------------------------------------
# v7 outfit system (G41-G45): layered tops + detailed bottoms.
# Every allowance is named so fit changes are one-line reviews.

TEE_EASE = 0.006          # tee body over torso (v6 shirt 0.008+flare)
TEE_HEM_DROP = 0.015      # untucked hem below hip landmark (G43:
                          # v6 0.040 + flare read as a skirt)
TEE_HEM_BAND = 0.018      # straight hem band height
TEE_SLEEVE_FRACTION = 0.55  # short sleeve ends mid-upper-arm (board)
SLEEVE_EASE = 0.0085      # sleeve radius over SKIN PROFILE radius
                          # at the same station (v9.2: was 0.005 over
                          # nominal radius; deltoid skin is 1.22x
                          # nominal and Solidify eats 3mm, so the
                          # old clearance at the shoulder was ~0)
CLOTH_THICKNESS = 0.003   # Solidify shell thickness (inward);
                          # every ease must exceed this + polygon
                          # sag, or skin pokes through the shell
# v10 garment-shell ease table (pro workflow numbers): fitted
# garments sit 5-10mm off the skin, jackets 10-20mm. Every shell
# ease below is checked against this table by garment_shell_audit.
GARMENT_EASE = {
    "tee": TEE_EASE,                    # fitted
    "sleeve": SLEEVE_EASE,              # fitted
    "jacket": TEE_EASE + 0.011,  # + LAYER_OFFSET (below)         # outer layer total offset
    "bottom": 0.006,  # = BOTTOM_EASE (defined below)
    "leg": 0.007,     # = LEG_EASE (defined below)
}
MASK_KEEP_RING = 0.015  # covered-skin mask stops this far inside
                        # collar/cuff/hem edges: one skin ring stays
                        # under every garment edge (pro masking rule)
SHOULDER_CAP_EASE = 0.011  # cap radius over deltoid skin (1.22x);
                          # slimmed from 16mm (pad look): still
                          # > SLEEVE_EASE + Solidify/sag, and the
                          # yoke + chest-anchored weights now stop
                          # the relaxed-pose lift that made 12mm
                          # cut skin at frame_0001
SHOULDER_CAP_OVERLAP = 0.060  # MINIMUM cap-centre medial overlap;
                          # shoulder_cap_overlap() scales it with
                          # arm radius (1.55x, capped 78mm) so the
                          # cap tube always crosses the torso
                          # shoulder ring + yoke (below).
SHOULDER_CAP_RISE_RATIO = 0.04  # cap centre above joint, x arm r:
                          # near-level centre path, no conical peak
# Cap radius profile (frac cap-centre -> joint, radius x r_top,
# floored at deltoid + SHOULDER_CAP_EASE in sleeve_stations):
# seven stations, smooth dome, widest mid-cap, adjacent steps
# <= 0.015 so no ring reads as a pad edge (frame_0001 red circles:
# five stations + open medial rim read as a peaked cut edge).
SHOULDER_CAP_PROFILE = (
    (0.00, 0.995), (0.18, 1.002), (0.36, 1.006),
    (0.54, 1.008), (0.72, 1.006), (0.88, 1.002),
    (0.97, 1.000),
)
# Cap weights graduate chest -> arm along the cap. frame_0001 root
# cause: every cap station was 0.8 upper-arm / 0.2 clavicle, so in
# a relaxed arms-down pose the whole cap rotated around the joint,
# its medial end lifted off the torso slope, and bare trapezius/
# shoulder-blade skin showed between collar and sleeve while the
# lifted rim peaked. Medial stations now stay with the chest;
# lateral stations follow the arm. (chest/clav/upper keys.)
SHOULDER_CAP_WEIGHTS = (
    {"chest": 0.70, "clav": 0.20, "upper": 0.10},
    {"chest": 0.60, "clav": 0.22, "upper": 0.18},
    {"chest": 0.48, "clav": 0.24, "upper": 0.28},
    {"chest": 0.34, "clav": 0.24, "upper": 0.42},
    {"chest": 0.20, "clav": 0.22, "upper": 0.58},
    {"chest": 0.08, "clav": 0.20, "upper": 0.72},
    {"upper": 0.80, "clav": 0.20},
)
# Shoulder yoke: torso-anchored bridge collar -> deltoid, built
# for every top style/layer. It covers the trapezius slope the
# sleeve cap rotates away from in relaxed pose, overlaps the
# torso slope ring medially and the sleeve cap laterally, and
# its top sits YOKE_EASE over the skin shoulder line.
SHOULDER_YOKE_EASE = 0.005  # top over skin shoulder line: cloth
                          # thickness 3mm + polygon sag ~1mm +
                          # pose margin; was 10mm (pad look)
SHOULDER_YOKE_LAYER_OFFSET = 0.005  # outer yoke over inner yoke
                          # (not full LAYER_OFFSET: outer top is
                          # skin+10mm, was skin+21mm = shoulder pad)
SHOULDER_YOKE_OVERLAP = 0.62  # lateral end past joint, x deltoid r
ELBOW_SLEEVE_EASE = 0.0105  # extra clearance at the elbow bend
DELTOID_RADIUS_RATIO = 1.22  # skin radius at shoulder / arm radius
# Torso shoulder coverage (v9.2): skin torso half-widths are
# 0.40x shoulder width at upper chest and 0.42x at the shoulder
# (blender_build step 02), but garment rings were 0.36x/0.28x
# ("no armor shoulder", v7) -- INSIDE the skin, so bare shoulder
# triangles showed above/beside every top. Garment ratios must
# match the skin ratios; ease provides the clearance.
UPPER_CHEST_RATIO = 0.40
SHOULDER_LINE_RATIO = 0.42
SHOULDER_COVERAGE_EASE = 0.002  # on top of garment ease
NECKLINE_CLEARANCE = 0.006  # crew opening over neck (G42)
COLLAR_CLEARANCE = 0.008  # collar band outer radius over neck;
                          # band sits ON the tee loft (one mesh)
COLLAR_HEIGHT = 0.012     # crew band height (not a turtleneck)
CREW_DIP = 0.012          # neckline below neck base; collar top
                          # lands AT neck base (was chin-30mm clamp:
                          # on the stylized child chin ~= neck base,
                          # so the clamp dropped the whole neckline
                          # to shoulder height and bare trapezius
                          # showed between neck, yoke and tee)
LAYER_OFFSET = 0.011      # outer panel/sleeve over inner tee:
                          # measured, so layers never z-fight (G41)
LAPEL_WIDTH = 0.032       # v12: lapel detail must not dominate cloth
FRONT_BAND_WIDTH = 0.010  # v12: slim edge detail, rim bridge is the edge
CUFF_BAND_HEIGHT = 0.030  # jacket/hoodie cuff band
BOTTOM_EASE = 0.006       # waist/hip rings over body
WAISTBAND_HEIGHT = 0.028  # jeans/shorts/skirt waistband (G44)
BELT_HEIGHT = 0.024
BELT_OFFSET = 0.002  # v7: belt under untucked tee, over waistband       # belt band outside waistband
LEG_EASE = 0.007          # jeans leg radius over leg radius
KNEE_LEG_EASE = 0.020     # extra clearance AT the knee bend: skin
                          # front stretches over the joint at max
                          # gait flexion and Solidify eats 3mm, so
                          # plain LEG_EASE poked a skin hole through
                          # the pants knee (Bruk frame_0429; still
                          # showing at 0.014 in frame_0632, where the
                          # sparse pants rings + weight mismatch vs
                          # the subdivided skin ate the margin)
KNEE_FRONT_OFFSET = 0.008  # pants knee rings shifted this far
                          # FORWARD (-Y) at the joint, tapering
                          # away above/below: the bend needs room
                          # at the front, not the back, so front
                          # clearance = KNEE_LEG_EASE + offset
                          # while the back stays close (frame_0632)
GLASSES_FRONT_OFFSET = 0.009  # frame plane proud of face plane
                          # (was 0.016: floated off the nose in profile)
JEANS_CUFF_HEIGHT = 0.028
SHORTS_HEM_BAND = 0.024
SKIRT_FLARE = 0.075       # skirt hem half-width over hip half-width
SHOE_LENGTH_EASE = 0.015  # toe room
SHOE_WIDTH_EASE = 0.008   # v9: chunky sneaker width
SHOE_HEIGHT_EASE = 0.010  # v9: chunky sneaker height
SOLE_THICKNESS = 0.020    # v9: chunky board sneakers    # v7 sneaker sole (contrasting, G45)
HAIR_OFFSET = 0.005

# v8 detail-feature sizes (G49+): micro-detail is measured too.
# Stitch strips sit this far proud of the garment surface; groove
# strips follow the hair surface offset outward by GROOVE_OFFSET.
STITCH_OFFSET = 0.0025
STITCH_WIDTH = 0.0035
GROOVE_OFFSET = 0.0012    # v9.2: centre offset from hair surface;
                          # v9 0.0028 + radius 0.0026 stood 5.4mm
                          # proud as black cords on the hair
GROOVE_RADIUS = 0.0013    # v9.2: half-sunk thin groove strips
# Face detail (v9.2): nostrils are small flush insets in darkened
# skin, not glossy black balls proud of the nose base.
NOSTRIL_WIDTH_RATIO = 0.07   # nostril half-width / nose width
NOSTRIL_X_RATIO = 0.24       # nostril centre offset / nose width
NOSTRIL_PROJECTION_RATIO = 0.34  # centre depth / nose projection
                                 # (nose base surface is ~0.60 at
                                 # base z, 0.28 at the bottom ring,
                                 # so the inset sits flush under it)
BUTTON_RADIUS = 0.0075
RIVET_RADIUS = 0.004
LACE_WIDTH = 0.006


# ---------------------------------------------------------------------------
# Arm skin profile + sleeve stations (v9.2, cloth-hole fix)
# ---------------------------------------------------------------------------
# ONE source for the arm silhouette: blender_build step 02 lofts
# the skin from these stations and the sleeve from sleeve_stations()
# below, so sleeve radius/weights match the skin at every station
# BY CONSTRUCTION. v9 sleeve radii were nominal-radius + ease with
# hardcoded mid-sleeve values and a wrist-based cuff radius applied
# mid-forearm on the cardigan (cuff 31.7mm over 31.5mm forearm skin,
# minus 3mm Solidify = skin patches), and cap/elbow weights lagged
# the skin (cap mostly clavicle/chest, elbow 50/50 vs forearm skin
# 40/60), so posed arms rotated out of their sleeves.
# Station: (fraction along segment, radius attr, radius factor,
# weights) with weight keys upper/fore/clav.
UPPER_ARM_PROFILE = (
    (0.00, "upper_arm_radius", DELTOID_RADIUS_RATIO,
     {"upper": 0.8, "clav": 0.2}),
    (0.16, "upper_arm_radius", 1.14, {"upper": 1.0}),
    (0.34, "upper_arm_radius", 1.02, {"upper": 1.0}),
    (0.62, "upper_arm_radius", 0.92, {"upper": 1.0}),
    (0.86, "elbow_radius", 1.10, {"upper": 1.0}),
    (1.00, "elbow_radius", 1.00, {"upper": 0.5, "fore": 0.5}),
)
FOREARM_PROFILE = (
    (0.00, "elbow_radius", 1.00, {"upper": 0.4, "fore": 0.6}),
    (0.16, "forearm_radius", 1.04, {"fore": 1.0}),
    (0.38, "forearm_radius", 0.94, {"fore": 1.0}),
    (0.66, "forearm_radius", 0.79, {"fore": 1.0}),
    (0.88, "wrist_radius", 1.14, {"fore": 1.0}),
    (1.00, "wrist_radius", 1.00, {"fore": 1.0}),
)
_ARM_PROFILES = {"upper": UPPER_ARM_PROFILE, "fore": FOREARM_PROFILE}
# Sleeve end station per kind: (segment, fraction along segment).
SLEEVE_ENDS = {"short": ("upper", TEE_SLEEVE_FRACTION),
               "three_quarter": ("fore", 0.45),
               "rolled": ("fore", 0.18),
               "long": ("fore", 0.98),
               "full": ("fore", 0.98)}  # OuterSpec.sleeve_style


def arm_skin_radius(m: Measurements, segment: str, frac: float) -> float:
    """Skin radius at a fraction along upper arm / forearm.

    Linear between profile stations -- the same interpolation the
    loft subdivision performs, so clearance checks are exact.
    """
    profile = _ARM_PROFILES[segment]
    frac = max(0.0, min(1.0, frac))
    for (f0, attr0, k0, _), (f1, attr1, k1, _) in zip(
            profile, profile[1:]):
        if frac <= f1:
            r0, r1 = getattr(m, attr0) * k0, getattr(m, attr1) * k1
            return r0 + (r1 - r0) * (frac - f0) / (f1 - f0)
    attr, k = profile[-1][1], profile[-1][2]
    return getattr(m, attr) * k


def sleeve_stations(m: Measurements, kind: str, r_top: float,
                    r_elbow: float, r_end: float,
                    band_h: float) -> tuple[dict, ...]:
    """Sleeve loft stations matched to the arm skin profile.

    Each station: segment ("cap"/"upper"/"fore"), frac (cap: 0..1
    cap-centre -> shoulder joint; else fraction along the arm
    segment), skin_radius, radius, weights (upper/fore/clav).
    Invariants (unit-testable): radius >= skin_radius + SLEEVE_EASE
    at every station (ELBOW_SLEEVE_EASE at the elbow, cap ease at
    the shoulder), and weights equal the skin station weights, so
    sleeve and skin transform together under posing. The end/band
    radius is floored at skin-at-that-fraction + ease -- a cuff
    radius sized for the wrist can never taper below forearm skin
    again (the cardigan forearm holes).
    """
    end_segment, end_frac = SLEEVE_ENDS[kind]
    deltoid = m.upper_arm_radius * DELTOID_RADIUS_RATIO
    stations = [
        {"segment": "cap", "frac": frac, "skin_radius": deltoid,
         "radius": max(r_top * factor,
                       deltoid + SHOULDER_CAP_EASE),
         "weights": dict(weights)}
        for (frac, factor), weights in zip(
            SHOULDER_CAP_PROFILE, SHOULDER_CAP_WEIGHTS)
    ]
    segments = ("upper",) if end_segment == "upper" \
        else ("upper", "fore")
    for segment in segments:
        seg_end = end_frac if segment == end_segment else 1.0
        seg_len = (m.upper_arm_length if segment == "upper"
                   else m.forearm_length)
        # Profile stations up to the end; a non-end segment keeps
        # its final station too (upper-arm elbow ring, whose
        # weights differ from the forearm elbow ring).
        fracs = [(frac, weights, False)
                 for frac, _a, _k, weights in _ARM_PROFILES[segment]
                 if frac < seg_end
                 or (segment != end_segment and frac == seg_end)]
        if segment == end_segment:
            band_frac = seg_end - band_h / seg_len
            last = fracs[-1][0] if fracs else 0.0
            if kind == "rolled":
                # Band is taller than the rolled forearm section:
                # it starts just below the elbow.
                band_frac = max(0.02, band_frac)
                fracs.append((band_frac, None, False))
            elif band_frac > last + 0.02:
                fracs.append((band_frac, None, False))
            fracs.append((seg_end, None, True))  # sleeve end
            fracs.sort(key=lambda item: item[0])
        for frac, weights, is_end in fracs:
            skin = arm_skin_radius(m, segment, frac)
            if weights is None:
                # Band/end: skin weight here is the constant
                # segment weight (upper 1.0 / fore 1.0); radius
                # floored over the skin at THIS fraction.
                weights = {segment: 1.0}
                # Band start steps toward the cuff radius; the
                # end station takes it (floored over skin).
                target = r_end if is_end else r_end * 0.97
                radius = max(target, skin + SLEEVE_EASE + 0.002)
            elif frac == 0.0 and segment == "upper":
                radius = max(r_top, skin + SHOULDER_CAP_EASE)
            elif frac in (0.0, 1.0):
                # Elbow stations (both skin lofts): bend ease.
                radius = max(r_elbow, skin + ELBOW_SLEEVE_EASE)
            else:
                radius = skin + SLEEVE_EASE
            if kind == "rolled" and segment == "fore" and frac >= 0.02:
                radius = max(radius, r_end * 0.97)  # inside cuff band
            stations.append({"segment": segment, "frac": frac,
                             "skin_radius": skin, "radius": radius,
                             "weights": dict(weights)})
    return tuple(stations)


def shoulder_cap_slope(m: Measurements) -> float:
    """Cap centre-path slope (rise/run) medial->joint.

    Preview polish audit: pointed pads were slope ~0.43 (rise
    0.30 x arm radius over 38mm overlap). Rounded cap must stay
    <= 0.20 for every body size.
    """
    return (m.upper_arm_radius * SHOULDER_CAP_RISE_RATIO
            / shoulder_cap_overlap(m))


def shoulder_cap_overlap(m: Measurements) -> float:
    """Cap-centre medial overlap, scaled with arm size.

    At least SHOULDER_CAP_OVERLAP and at least 1.55x arm radius,
    so adult caps cross the torso ring as surely as child caps
    (a fixed 52mm was 1.44x a boy's arm radius but only 1.13x an
    adult's). Capped so the medial rim stays outside the neck.
    """
    return min(0.078, max(SHOULDER_CAP_OVERLAP,
                          m.upper_arm_radius * 1.55))


def _shoulder_skin_top_z(m: Measurements, x: float) -> float:
    """Skin shoulder-line height at lateral offset x (left side).

    Neck base -> deltoid top (smoothstep) medial to the joint,
    then the deltoid sphere falloff lateral to it. This is the
    surface the yoke must clear at every station.
    """
    joint_x, joint_z = m.joint_shoulder[0], m.joint_shoulder[2]
    deltoid = m.upper_arm_radius * DELTOID_RADIUS_RATIO
    medial_x = m.neck_radius * 0.85
    if x <= joint_x:
        t = (x - medial_x) / max(1e-6, joint_x - medial_x)
        return (m.z_neck_base
                + (joint_z + deltoid - m.z_neck_base)
                * _smoothstep(t))
    t = min(1.0, (x - joint_x) / deltoid)
    return joint_z + deltoid * math.sqrt(max(0.0, 1.0 - t * t))


def _smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def shoulder_yoke_stations(m: Measurements,
                           layer_offset: float = 0.0
                           ) -> tuple[dict, ...]:
    """Torso-anchored shoulder bridge, collar -> past the joint.

    Stations run medial (inside the collar/slope ring) to lateral
    (SHOULDER_YOKE_OVERLAP x deltoid radius past the shoulder
    joint, overlapping the sleeve cap). Each station: x, z
    (centre), half_depth (Y), half_height (Z), top_z, skin_top_z,
    weights. Top clears the skin shoulder line by
    SHOULDER_YOKE_EASE + layer_offset at EVERY station; weights
    graduate chest/neck -> clavicle/upper-arm (upper <= 0.60, so
    the bridge cannot lift off the torso in relaxed pose the way
    the old 0.8-upper cap did -- frame_0001).
    """
    joint_x = m.joint_shoulder[0]
    deltoid = m.upper_arm_radius * DELTOID_RADIUS_RATIO
    # Medial end TUCKED INTO the collar band (x inside the neck,
    # top just below collar top, depth = collar depth): the cap
    # is buried in the garment, so no torn/irregular edge where
    # yoke meets skin (Bruk close-ups after slim yoke). It emerges
    # gradually as depth grows to torso shoulder depth.
    medial_x = m.neck_radius * 0.55
    lateral_x = joint_x + deltoid * SHOULDER_YOKE_OVERLAP
    collar_top_z = m.z_neck_base  # neckline dip + band height
    collar_depth = m.neck_radius + COLLAR_CLEARANCE
    shoulder_depth = m.chest_depth * 0.44 + TEE_EASE
    # Eight stations, smooth taper: section feathers into the
    # collar medially and the sleeve cap laterally (no
    # shelf/step, no capped-ellipsoid pad edge).
    fracs = (0.0, 0.12, 0.25, 0.38, 0.50, 0.60, 0.70, 0.79,
             0.87, 0.93, 0.97, 1.0)
    weights = (
        {"chest": 0.75, "neck": 0.25},
        {"chest": 0.80, "clav": 0.20},
        {"chest": 0.72, "clav": 0.21, "upper": 0.07},
        {"chest": 0.63, "clav": 0.24, "upper": 0.13},
        {"chest": 0.55, "clav": 0.27, "upper": 0.18},
        {"chest": 0.49, "clav": 0.28, "upper": 0.23},
        {"chest": 0.42, "clav": 0.28, "upper": 0.30},
        {"chest": 0.35, "clav": 0.26, "upper": 0.39},
        {"chest": 0.29, "clav": 0.24, "upper": 0.47},
        {"chest": 0.25, "clav": 0.22, "upper": 0.53},
        {"chest": 0.22, "clav": 0.21, "upper": 0.57},
        {"chest": 0.20, "clav": 0.20, "upper": 0.60},
    )
    stations = []
    for frac, station_weights in zip(fracs, weights):
        x = medial_x + (lateral_x - medial_x) * frac
        skin_top = _shoulder_skin_top_z(m, x)
        dome = math.sin(math.pi * frac) ** 0.8
        # Slim natural section: HEIGHT hugs the shoulder line
        # (pad look was height), but DEPTH follows the torso:
        # collar depth medially -> shoulder depth mid-yoke ->
        # deltoid depth laterally. The slim-yoke depth
        # (0.95x deltoid everywhere) was a narrow strip over a
        # wide chest, so its medial edge tore across the skin.
        taper = 0.62 + 0.38 * dome
        half_height = deltoid * 0.48 * taper + layer_offset
        depth_in = collar_depth + (shoulder_depth - collar_depth) \
            * _smoothstep(frac / 0.50)
        depth_out = shoulder_depth + (
            deltoid * 0.95 + SHOULDER_YOKE_EASE - shoulder_depth) \
            * _smoothstep((frac - 0.50) / 0.50)
        half_depth = (depth_in if frac <= 0.50 else depth_out) \
            + layer_offset
        if frac == 0.0:
            top_z = collar_top_z - 0.002 + layer_offset
        else:
            top_z = skin_top + SHOULDER_YOKE_EASE + layer_offset
        stations.append({
            "frac": frac, "x": x, "z": top_z - half_height,
            "half_depth": half_depth, "half_height": half_height,
            "top_z": top_z, "skin_top_z": skin_top,
            "weights": dict(station_weights)})
    return tuple(stations)


def shoulder_coverage_audit(m: Measurements) -> dict:
    """Numeric shoulder-coverage proof for one body (any top).

    Covers the frame_0001 failure: cap clearance/overlap/slope,
    yoke span + top clearance, medial anchoring weights, and
    profile smoothness. Tests assert these bounds for every top
    style x adult/child/female.
    """
    deltoid = m.upper_arm_radius * DELTOID_RADIUS_RATIO
    cap = [s for s in sleeve_stations(m, "long", 0.09, 0.06,
                                      0.04, 0.03)
           if s["segment"] == "cap"]
    yoke = shoulder_yoke_stations(m)
    factors = [f for _frac, f in SHOULDER_CAP_PROFILE]
    return {
        "cap_overlap_m": shoulder_cap_overlap(m),
        "cap_overlap_arm_radii": (shoulder_cap_overlap(m)
                                  / m.upper_arm_radius),
        "cap_min_clearance_m": min(
            s["radius"] - s["skin_radius"] for s in cap),
        "cap_slope": shoulder_cap_slope(m),
        "cap_max_radius_step": max(
            abs(b - a) for a, b in zip(factors, factors[1:])),
        "cap_medial_chest_weight": cap[0]["weights"].get(
            "chest", 0.0),
        "cap_medial_upper_weight": cap[0]["weights"].get(
            "upper", 0.0),
        "yoke_medial_x": yoke[0]["x"],
        "yoke_lateral_x": yoke[-1]["x"],
        "yoke_lateral_past_joint_m": (
            yoke[-1]["x"] - m.joint_shoulder[0]),
        # Exposed stations only: station 0 is tucked inside
        # the collar band by design (below collar top).
        "yoke_min_top_clearance_m": min(
            s["top_z"] - s["skin_top_z"] for s in yoke[1:]),
        "yoke_medial_top_below_collar_m": (
            m.z_neck_base - yoke[0]["top_z"]),
        "yoke_medial_half_depth_m": yoke[0]["half_depth"],
        "yoke_max_upper_weight": max(
            s["weights"].get("upper", 0.0) for s in yoke),
        # Exposed top only (station 0 tucked in collar).
        "yoke_top_slope_max": max(
            abs(b["top_z"] - a["top_z"]) / (b["x"] - a["x"])
            for a, b in zip(yoke[1:], yoke[2:])),
        "yoke_max_half_height_ratio": max(
            s["half_height"] for s in yoke) / deltoid,
        "yoke_max_half_depth_ratio": max(
            s["half_depth"] for s in yoke) / deltoid,
        "yoke_end_taper_ratio": max(
            yoke[0]["half_height"], yoke[-1]["half_height"]
        ) / max(s["half_height"] for s in yoke),
        "yoke_section_step_max": max(
            max(abs(b["half_height"] - a["half_height"]),
                abs(b["half_depth"] - a["half_depth"]))
            / deltoid
            for a, b in zip(yoke, yoke[1:])),
        "deltoid_radius_m": deltoid,
    }


# ---------------------------------------------------------------------------
# Leg skin profile + shared leg stations (frame_0632 knee holes)
# ---------------------------------------------------------------------------
# Same construction as the arm/sleeve pair above, for the leg:
# ONE source for the leg silhouette. blender_build step 02 lofts
# the thigh/shin skin from leg_stations() and step 08 lofts the
# pants from pants_leg_stations(), which is derived from the SAME
# stations -- identical fractions and identical weights, radius =
# skin + ease. Before this, skin and pants had different station
# fractions (skin thigh .76/.92/1.0 subdivided x2-3, pants
# .82/.94/1.0 unsubdivided) and different weights at the same
# height (skin .92 = thigh 1.0, pants .94 = thigh .75/shin .25;
# skin shin-start = .4/.6, pants knee = .5/.5), so under knee
# flexion the two surfaces sheared apart and the pants chord
# between sparse rings cut the corner of the bend -- skin ovals
# through both knees in frame_0632 despite 14mm nominal ease.
# Base profile: (fraction along segment, radius attr, factor,
# weights) -- exactly the v2-v9 skin landmarks, unchanged.
THIGH_PROFILE = (
    (0.00, "thigh_radius", 1.04, {"thigh": 0.85, "hips": 0.15}),
    (0.24, "thigh_radius", 1.02, {"thigh": 1.0}),
    (0.50, "thigh_radius", 0.94, {"thigh": 1.0}),
    (0.76, "knee_radius", 1.30, {"thigh": 1.0}),
    (0.92, "knee_radius", 1.08, {"thigh": 1.0}),
    (1.00, "knee_radius", 1.00, {"thigh": 0.5, "shin": 0.5}),
)
SHIN_PROFILE = (
    (0.00, "knee_radius", 1.00, {"thigh": 0.4, "shin": 0.6}),
    (0.16, "shin_radius", 1.02, {"shin": 1.0}),
    (0.36, "shin_radius", 0.92, {"shin": 1.0}),
    (0.62, "shin_radius", 0.74, {"shin": 1.0}),
    (0.86, "ankle_radius", 1.22, {"shin": 1.0}),
    (1.00, "ankle_radius", 1.00, {"shin": 1.0}),
)
_LEG_PROFILES = {"thigh": THIGH_PROFILE, "shin": SHIN_PROFILE}
# Station fractions actually lofted: base landmarks PLUS dense
# rings around the knee (thigh .86/.96, shin .04/.08 -- roughly
# 0.42/0.50/0.58 of the whole leg), interpolated from the base
# profile so the silhouette is unchanged, only better sampled
# where the bend is. Skin and pants share every one of these.
LEG_STATION_FRACS = {
    "thigh": (0.00, 0.24, 0.42, 0.50, 0.62, 0.76, 0.86, 0.92,
              0.96, 1.00),
    "shin": (0.00, 0.04, 0.08, 0.16, 0.28, 0.36, 0.62, 0.86,
             1.00),
}
# Forward (-Y) shift of pants rings near the knee, as a fraction
# of KNEE_FRONT_OFFSET, keyed by (segment, frac); absent = 0.
_KNEE_FRONT_SHIFT = {
    ("thigh", 0.76): 0.4, ("thigh", 0.86): 0.7,
    ("thigh", 0.92): 0.9, ("thigh", 0.96): 1.0,
    ("thigh", 1.00): 1.0, ("shin", 0.00): 1.0,
    ("shin", 0.04): 0.9, ("shin", 0.08): 0.7,
    ("shin", 0.16): 0.4,
}


def _leg_profile_at(m: Measurements, segment: str, frac: float):
    """(skin_radius, weights) at a fraction along thigh/shin.

    Linear between base profile stations -- the same interpolation
    the loft subdivision performs, so inserted dense stations and
    subdivided rings agree exactly.
    """
    profile = _LEG_PROFILES[segment]
    frac = max(0.0, min(1.0, frac))
    for (f0, attr0, k0, w0), (f1, attr1, k1, w1) in zip(
            profile, profile[1:]):
        if frac <= f1:
            t = (frac - f0) / (f1 - f0) if f1 > f0 else 0.0
            r0, r1 = getattr(m, attr0) * k0, getattr(m, attr1) * k1
            weights = {key: w0.get(key, 0.0) * (1 - t)
                       + w1.get(key, 0.0) * t
                       for key in set(w0) | set(w1)}
            return (r0 + (r1 - r0) * t,
                    {k: w for k, w in weights.items() if w > 0.01})
    attr, k, w = profile[-1][1], profile[-1][2], profile[-1][3]
    return getattr(m, attr) * k, dict(w)


def leg_skin_radius(m: Measurements, segment: str,
                    frac: float) -> float:
    """Skin radius at a fraction along thigh / shin."""
    return _leg_profile_at(m, segment, frac)[0]


def leg_stations(m: Measurements) -> tuple[dict, ...]:
    """Shared skin/pants leg stations (left leg; mirror x).

    Each station: segment ("thigh"/"shin"), frac along segment,
    point, skin_radius, weights (thigh/shin/hips keys). The skin
    lofts (step 02) and the pants loft (step 08, via
    pants_leg_stations) are both built from these, so fractions
    and weights match BY CONSTRUCTION -- the frame_0632 fix.
    """
    joints = {"thigh": (m.joint_hip, m.joint_knee),
              "shin": (m.joint_knee, m.joint_ankle)}
    stations = []
    for segment in ("thigh", "shin"):
        a, b = joints[segment]
        for frac in LEG_STATION_FRACS[segment]:
            skin, weights = _leg_profile_at(m, segment, frac)
            stations.append({
                "segment": segment, "frac": frac,
                "point": tuple(a[i] + (b[i] - a[i]) * frac
                               for i in range(3)),
                "skin_radius": skin, "weights": weights})
    return tuple(stations)


def detail_features(m: Measurements) -> dict:
    """Micro-detail counts/sizes for the spec's detail level.

    Pure Python so tests can prove e.g. high has more grooves,
    laces and stitch rows than medium, and sizes scale with the
    body (child buttons smaller than adult buttons).
    """
    d = style_density(m)  # v18: board density wins over detail
    scale = m.height_m / 1.75
    return {
        "level": m.detail_level,
        "hair_grooves": d["hair_grooves"],
        "stitch_rows": d["stitch_strips"],
        "lace_pairs": d["lace_pairs"],
        "face_detail": d["face_detail"],
        "smooth_angle_deg": d["smooth_angle_deg"],
        "stitch_offset": STITCH_OFFSET,
        "stitch_width": STITCH_WIDTH * scale,
        "groove_offset": GROOVE_OFFSET,
        "groove_radius": GROOVE_RADIUS * scale,
        "button_radius": BUTTON_RADIUS * scale,
        "rivet_radius": RIVET_RADIUS * scale,
        "lace_width": LACE_WIDTH * scale,
        "nostril_width_ratio": NOSTRIL_WIDTH_RATIO,
        "sleeve_ease": SLEEVE_EASE,
        "cloth_thickness": CLOTH_THICKNESS,
        "zipper_teeth": 14 if d["face_detail"] else 0,
        "belt_loops": 5 if d["face_detail"] else 0,
    }



@dataclass(frozen=True)
class Ring:
    """One elliptical loft ring: height z, half-width, half-depth."""
    z: float
    half_width: float
    half_depth: float


@dataclass(frozen=True)
class TeeSpec:
    """Inner/only top: torso rings + short sleeves + crew collar.

    Rings (untucked): hem -> hip -> waist -> rib -> chest ->
    shoulder -> slope -> neckline -> collar top, ONE loft so the
    collar band sits on the shirt (v6's shrinking collar rings +
    torso top disc showed a floating choker + skin ring, G42).
    Tucked: hem ring inside the waistband, no hip ring.
    """
    rings: tuple[Ring, ...]
    hem_z: float
    neckline_z: float
    neckline_radius: float   # neck + NECKLINE_CLEARANCE
    collar_radius: float     # neck + COLLAR_CLEARANCE (band outer)
    collar_z: float          # collar band top
    sleeve_length: float     # shoulder joint -> short-sleeve hem
    sleeve_radius_top: float
    sleeve_radius_hem: float
    sleeve_hem_band: float = 0.016
    hem_band_height: float = TEE_HEM_BAND
    tucked: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


# Legacy name (pre-v7 shirt == today's tee).
ShirtSpec = TeeSpec


@dataclass(frozen=True)
class OuterSpec:
    """Open outer layer: jacket / hoodie / cardigan (G41).

    Panel rings are body landmarks + TEE_EASE + LAYER_OFFSET, so
    the layer is measurably outside the inner tee at every ring.
    opening_half_widths aligns with rings: the front opening edge
    x-offset per ring (inner tee visible centre-front).
    """
    style: str
    rings: tuple[Ring, ...]        # hem -> ... -> slope (no collar)
    opening_half_widths: tuple[float, ...]
    hem_z: float
    lapel_width: float             # jacket lapel / front band width
    sleeve_length: float           # shoulder joint -> cuff/hem
    sleeve_radius_top: float
    sleeve_radius_elbow: float
    sleeve_radius_cuff: float
    cuff_band_height: float = CUFF_BAND_HEIGHT
    layer_offset: float = LAYER_OFFSET
    hood_half_width: float = 0.0   # hoodie only
    hood_half_depth: float = 0.0
    hood_height: float = 0.0
    sleeve_style: str = "full"     # v9: full / rolled (3/4 + cuff)
    collar_end_x: float = 0.0      # v9: collar ends tucked to panel
    collar_end_y: float = 0.0
    collar_end_z: float = 0.0
    pocket_width: float = 0.0      # hoodie side pockets
    pocket_height: float = 0.0
    pocket_z: float = 0.0
    ease: float = 0.017            # extraction ease (puffer bigger)
    quilt_rows: int = 0            # puffer horizontal quilt bands

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class TopSpec:
    style: str                     # tee/jacket_tee/hoodie/cardigan
    inner: TeeSpec
    outer: OuterSpec | None        # None for plain tee

    @property
    def hem_z(self) -> float:
        return self.outer.hem_z if self.outer else self.inner.hem_z

    @property
    def sleeve_length(self) -> float:
        return (self.outer.sleeve_length if self.outer
                else self.inner.sleeve_length)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class BottomSpec:
    """Jeans / shorts / skirt (G44). Pelvis + leg dims shared;
    style-specific fields are 0/empty when not applicable."""
    style: str
    waist: Ring
    hip: Ring
    seat: Ring
    crotch: Ring
    crotch_z: float
    thigh_radius: float
    knee_radius: float
    calf_radius: float
    ankle_radius: float
    inseam: float
    rise: float
    waistband_z: float
    waistband_top_z: float
    hem_z: float                   # jeans hem / shorts hem / skirt hem
    belt_z: float = 0.0            # belt band bottom (jeans)
    belt_height: float = 0.0
    belt_half_width: float = 0.0
    belt_half_depth: float = 0.0
    buckle_width: float = 0.0
    buckle_height: float = 0.0
    fly_width: float = 0.0
    fly_length: float = 0.0
    pocket_length: float = 0.0     # front pocket arc strip length
    pocket_width: float = 0.0
    pocket_x: float = 0.0          # pocket strip centre offset
    pocket_top_z: float = 0.0
    cuff_height: float = 0.0       # jeans cuff / shorts hem band
    cuff_radius: float = 0.0
    skirt_rings: tuple[Ring, ...] = ()
    skirt_hem_z: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


PantsSpec = BottomSpec  # legacy name


@dataclass(frozen=True)
class ShoeSpec:
    """Sneaker (G45): upper + contrasting sole + toe cap + collar."""
    length: float
    width: float
    height: float
    sole_thickness: float
    toe_cap_length: float = 0.0
    toe_cap_height: float = 0.0
    collar_height: float = 0.0
    collar_radius: float = 0.0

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


@dataclass(frozen=True)
class Wardrobe:
    top: TopSpec
    bottom: BottomSpec
    shoes: ShoeSpec
    hair: HairSpec

    # Legacy aliases (pre-v7 names) for validation/report code.
    @property
    def shirt(self) -> TeeSpec:
        return self.top.inner

    @property
    def pants(self) -> BottomSpec:
        return self.bottom

    def to_dict(self) -> dict:
        return {"top": self.top.to_dict(),
                "bottom": self.bottom.to_dict(),
                "shoes": self.shoes.to_dict(),
                "hair": self.hair.to_dict(),
                "shirt": self.shirt.to_dict(),
                "pants": self.pants.to_dict()}


def skin_torso_rings(m: Measurements) -> tuple[Ring, ...]:
    """Skin torso loft rings -- ONE source for builder + audits.

    blender_build step 02 lofts the torso from these; garment
    rings and chest_coverage_audit() derive from the same list,
    so garment-vs-skin clearance is exact by construction.
    """
    return (
        Ring(m.pelvis_bottom_z, m.pelvis_bottom_half_width,
             m.pelvis_bottom_half_depth),
        Ring((m.pelvis_bottom_z + m.z_hip) / 2,
             m.hip_width * 0.47, m.hip_depth * 0.47),
        Ring(m.z_hip, m.hip_width / 2, m.hip_depth / 2),
        Ring((m.z_hip + m.z_waist) / 2,
             (m.hip_width + m.waist_width) / 4,
             (m.hip_depth + m.waist_depth) / 4),
        Ring(m.z_waist, m.waist_width / 2, m.waist_depth / 2),
        Ring((m.z_waist + m.z_chest) / 2,
             (m.waist_width + m.chest_width) / 4,
             (m.waist_depth + m.chest_depth) / 4),
        Ring(m.z_chest, m.chest_width / 2, m.chest_depth / 2),
        Ring((m.z_chest + m.z_shoulder) / 2,
             m.shoulder_width * UPPER_CHEST_RATIO,
             m.chest_depth * 0.46),
        Ring(m.z_shoulder,
             m.shoulder_width * SHOULDER_LINE_RATIO,
             m.chest_depth * 0.44),
        Ring((m.z_shoulder + m.z_neck_base) / 2,
             m.neck_radius * 1.9, m.neck_radius * 1.55),
        Ring(m.z_neck_base - 0.01, m.neck_radius * 1.08,
             m.neck_radius * 1.08),
    )


# Skin torso weights per skin_torso_rings() station -- ONE source.
# Builder lofts skin from these; garment shells take the SAME
# weights at the same heights (pro workflow: transfer body weights
# to the duplicated garment faces). Before v10 garments used a
# coarse z-band approximation (_torso_weights) that disagreed with
# the skin at ring heights, so cloth sheared against skin in pose.
SKIN_TORSO_WEIGHTS = (
    {"hips": 1.0}, {"hips": 0.9, "spine": 0.1},
    {"hips": 0.8, "spine": 0.2}, {"hips": 0.4, "spine": 0.6},
    {"spine": 1.0}, {"spine": 0.6, "chest": 0.4},
    {"chest": 1.0}, {"chest": 0.95, "neck": 0.05},
    {"chest": 0.85, "neck": 0.15}, {"chest": 0.5, "neck": 0.5},
    {"neck": 1.0},
)


def skin_torso_stations(m: Measurements) -> tuple[dict, ...]:
    """Skin torso stations: ring + weights, pelvis -> neck base."""
    return tuple({"ring": ring, "weights": dict(weights)}
                 for ring, weights in zip(skin_torso_rings(m),
                                          SKIN_TORSO_WEIGHTS))


def torso_skin_weights_at(m: Measurements, z: float) -> dict:
    """Skin torso weights at height z (exact at skin stations).

    Linear between stations -- the same interpolation loft
    subdivision performs -- so a garment ring at any height
    carries the weights the skin surface there carries.
    """
    stations = skin_torso_stations(m)
    if z <= stations[0]["ring"].z:
        return dict(stations[0]["weights"])
    if z >= stations[-1]["ring"].z:
        return dict(stations[-1]["weights"])
    for a, b in zip(stations, stations[1:]):
        za, zb = a["ring"].z, b["ring"].z
        if za <= z <= zb:
            t = (z - za) / max(1e-9, zb - za)
            merged = {k: a["weights"].get(k, 0.0) * (1 - t)
                      + b["weights"].get(k, 0.0) * t
                      for k in set(a["weights"]) | set(b["weights"])}
            return {k: w for k, w in merged.items() if w > 0.01}
    return dict(stations[-1]["weights"])  # pragma: no cover

__all__ = ['_smoothstep', 'TEE_EASE', 'TEE_HEM_DROP', 'TEE_HEM_BAND', 'TEE_SLEEVE_FRACTION', 'SLEEVE_EASE', 'CLOTH_THICKNESS', 'GARMENT_EASE', 'MASK_KEEP_RING', 'SHOULDER_CAP_EASE', 'SHOULDER_CAP_OVERLAP', 'SHOULDER_CAP_RISE_RATIO', 'SHOULDER_CAP_PROFILE', 'SHOULDER_CAP_WEIGHTS', 'SHOULDER_YOKE_EASE', 'SHOULDER_YOKE_LAYER_OFFSET', 'SHOULDER_YOKE_OVERLAP', 'ELBOW_SLEEVE_EASE', 'DELTOID_RADIUS_RATIO', 'UPPER_CHEST_RATIO', 'SHOULDER_LINE_RATIO', 'SHOULDER_COVERAGE_EASE', 'NECKLINE_CLEARANCE', 'COLLAR_CLEARANCE', 'COLLAR_HEIGHT', 'CREW_DIP', 'LAYER_OFFSET', 'LAPEL_WIDTH', 'FRONT_BAND_WIDTH', 'CUFF_BAND_HEIGHT', 'BOTTOM_EASE', 'WAISTBAND_HEIGHT', 'BELT_HEIGHT', 'BELT_OFFSET', 'LEG_EASE', 'KNEE_LEG_EASE', 'KNEE_FRONT_OFFSET', 'GLASSES_FRONT_OFFSET', 'JEANS_CUFF_HEIGHT', 'SHORTS_HEM_BAND', 'SKIRT_FLARE', 'SHOE_LENGTH_EASE', 'SHOE_WIDTH_EASE', 'SHOE_HEIGHT_EASE', 'SOLE_THICKNESS', 'HAIR_OFFSET', 'STITCH_OFFSET', 'STITCH_WIDTH', 'GROOVE_OFFSET', 'GROOVE_RADIUS', 'NOSTRIL_WIDTH_RATIO', 'NOSTRIL_X_RATIO', 'NOSTRIL_PROJECTION_RATIO', 'BUTTON_RADIUS', 'RIVET_RADIUS', 'LACE_WIDTH', 'UPPER_ARM_PROFILE', 'FOREARM_PROFILE', '_ARM_PROFILES', 'SLEEVE_ENDS', 'arm_skin_radius', 'sleeve_stations', 'shoulder_cap_slope', 'shoulder_cap_overlap', '_shoulder_skin_top_z', 'shoulder_yoke_stations', 'shoulder_coverage_audit', 'THIGH_PROFILE', 'SHIN_PROFILE', '_LEG_PROFILES', 'LEG_STATION_FRACS', '_KNEE_FRONT_SHIFT', '_leg_profile_at', 'leg_skin_radius', 'leg_stations', 'detail_features', 'Ring', 'TeeSpec', 'ShirtSpec', 'OuterSpec', 'TopSpec', 'BottomSpec', 'PantsSpec', 'ShoeSpec', 'HairSpec', 'Wardrobe', 'skin_torso_rings', 'SKIN_TORSO_WEIGHTS', 'skin_torso_stations', 'torso_skin_weights_at']
