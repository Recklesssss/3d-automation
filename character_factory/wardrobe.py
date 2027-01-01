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

from character_factory.measurements import Measurements, detail_density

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
    d = detail_density(m.detail_level)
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


def outer_spec(m: Measurements) -> OuterSpec | None:
    """Open jacket/hoodie/cardigan panels over the tee (G41)."""
    style = m.top_style
    if style == "tee":
        return None
    ease = TEE_EASE + LAYER_OFFSET
    hem_z = m.z_hip + (-0.005 if style == "cardigan" else 0.004)  # v12 hip length, not coat
    # Panel rings: tee torso rings minus neckline/collar (the
    # outer collar is an arc behind the neck, built separately).
    rings = _torso_rings(m, ease, hem_z)[:-2]
    # Opening half-width per ring as a fraction of chest half
    # width: near-parallel front edges widening to the neck (V).
    chest_half = m.chest_width / 2
    # v9: opening curves in at waist, V opens to neck (board)
    # One per panel ring (hem..neck transition rings).
    opening_factors = (0.34, 0.29, 0.21, 0.23, 0.26, 0.29,
                       0.33, 0.35, 0.32, 0.29)  # v12 narrower V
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
        lapel_width=(LAPEL_WIDTH if style == "jacket_tee"
                     else FRONT_BAND_WIDTH),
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
    else:  # jeans
        hem_z = m.z_ankle + 0.02
        cuff_h, cuff_r = JEANS_CUFF_HEIGHT, ankle_r + 0.003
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
    jeans = style == "jeans"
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
        fly_width=0.008 if jeans else 0.0,  # v9 flush seam, not a stick
        fly_length=(waistband_top_z - crotch_z - 0.02) if jeans else 0.0,
        pocket_length=m.height_m * 0.062 if jeans else 0.0,
        pocket_width=0.007 if jeans else 0.0,  # v9 flush stitch
        pocket_x=m.hip_width * 0.30 if jeans else 0.0,
        pocket_top_z=m.z_hip + 0.03 if jeans else 0.0,  # below top hem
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
    if bottom.style == "jeans":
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
    if bottom.style == "jeans":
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


# ---------------------------------------------------------------------------
# v11 TRUE artist extraction: duplicate actual skin faces
# ---------------------------------------------------------------------------
# Bruk inspected the v10 shirt/pants beside the character
# (--inspect-garments) and said they were not made the way
# Blender artists make clothes. He was right: v10 lofts were
# calculated rings that mimicked duplicate-faces numbers.
# v11 contract, pure logic here, mesh work in blender_build:
#   1. Select skin FACES by region (torso z-band / limb segment
#      fraction / side / front-opening wedge) -- the artist's
#      face selection, openings cut by NOT selecting faces
#      (neckline = top of torso region, hem = bottom, armhole =
#      torso/sleeve boundary, jacket V = front wedge excluded).
#   2. Duplicate those polygons into a separate object.
#   3. Offset every duplicated vertex along its skin normal by
#      the piece ease (Alt+S shrink/fatten, measured).
#   4. Solidify CLOTH_THICKNESS (3mm).
#   5. Copy the skin vertex groups/weights verbatim per vertex
#      (copy_vertex_weights -- identity, diff exactly 0).
#   6. Covered skin stays masked (v10/v10.1, unchanged).
# What remains loft (honest): collar band, shoulder-yoke
# bridge, lapel/front band, waistband/belt, pockets, fly,
# stitch strips, hood, drawstrings, skirt (flare has no skin
# surface to duplicate), shoes. Those are detail/style pieces
# an artist also models separately on top of the extracted
# garment; the shirt/pants bodies themselves are extracted.

# Outer sleeve sits over the arm with no inner sleeve under it,
# so it takes sleeve ease + a layer margin, not full jacket
# torso ease (17mm would balloon the arm).
OUTER_SLEEVE_EASE = SLEEVE_EASE + 0.0015

EXTRACTION_LOFT_LEFTOVERS = (
    "collar band", "shoulder yoke bridge", "lapel/front band",
    "waistband/belt/buckle", "pockets/fly", "stitch strips",
    "hood/drawstrings", "skirt flare", "shoes")


def _mirror_x(point):
    return (-point[0], point[1], point[2])


def _opening_half_width_at(opening, z: float) -> float:
    """Front-opening half-width at height z (lerped, clamped).

    opening: tuple of (z, half_width) pairs, any order.
    """
    pts = sorted(opening)
    if z <= pts[0][0]:
        return pts[0][1]
    if z >= pts[-1][0]:
        return pts[-1][1]
    for (za, wa), (zb, wb) in zip(pts, pts[1:]):
        if za <= z <= zb:
            t = (z - za) / max(1e-9, zb - za)
            return wa + (wb - wa) * t
    return pts[-1][1]  # pragma: no cover


def face_centroid_in_region(center, region: dict) -> bool:
    """Artist face selection, as a pure predicate on a centroid.

    Torso region: z in [z_min, z_max]; optional side sign keeps
    one half (outer panels, back-centre seam); optional front
    opening excludes front faces (y < 0, front is -Y) whose
    |x| is inside the opening wedge at that height -- that cut
    is the jacket/hoodie/cardigan V, inner tee shows through.
    Limb region: projection fraction along joint a -> b in
    [frac_min, frac_max]; the cuff/hem opening is the boundary
    fraction, the shoulder/hip end keeps the skin cap faces so
    the extracted tube is closed where it meets the torso.
    """
    x, y, z = center
    if region["kind"] == "torso":
        if not region["z_min"] <= z <= region["z_max"]:
            return False
        sign = region.get("side_sign")
        if sign is not None and x * sign < -1e-9:
            return False
        opening = region.get("front_opening")
        if opening and y < 0 and abs(x) < _opening_half_width_at(
                opening, z):
            return False
        return True
    if region["kind"] == "limb":
        a, b = region["a"], region["b"]
        axis = tuple(b[i] - a[i] for i in range(3))
        denom = sum(v * v for v in axis)
        if denom <= 0:
            return False
        frac = sum((center[i] - a[i]) * axis[i]
                   for i in range(3)) / denom
        return region["frac_min"] - 1e-9 <= frac \
            <= region["frac_max"] + 1e-9
    raise ValueError(f"unknown extraction region {region!r}")


def limb_frac(center, region: dict) -> float:
    """Projection fraction of a point along a limb region axis."""
    a, b = region["a"], region["b"]
    axis = tuple(b[i] - a[i] for i in range(3))
    denom = sum(v * v for v in axis)
    if denom <= 0:
        return 0.0
    return sum((center[i] - a[i]) * axis[i]
               for i in range(3)) / denom


def leg_extraction_ease(segment: str, frac: float) -> float:
    """Normal-offset ease for extracted pants/shorts legs.

    LEG_EASE generally; KNEE_LEG_EASE near the knee, where the
    skin front stretches over the joint in gait flexion and
    plain ease poked skin holes (frame_0429/0632). Same bounds
    pants_leg_stations used, now applied per duplicated vertex.
    """
    near_knee = ((segment == "thigh" and frac >= 0.76)
                 or (segment == "shin" and frac <= 0.16))
    return KNEE_LEG_EASE if near_knee else LEG_EASE


def extraction_ease_at(piece: dict, source: dict, center) -> float:
    """Ease for one duplicated vertex of an extracted piece."""
    if piece.get("ease_profile") == "leg":
        return leg_extraction_ease(
            source["segment"], limb_frac(center, source["region"]))
    return piece["ease"]


def offset_along_normal(point, normal, ease: float) -> tuple:
    """Alt+S shrink/fatten: point + unit(normal) * ease.

    A zero/degenerate normal leaves the point unchanged rather
    than producing NaNs; the builder falls back to a radial
    direction before calling this, so that path is defensive.
    """
    length = math.sqrt(sum(v * v for v in normal))
    if length <= 1e-12 or ease == 0:
        return tuple(point)
    return tuple(point[i] + normal[i] / length * ease
                 for i in range(3))


def copy_vertex_weights(source_weights, vertex_indices):
    """Copy skin weights verbatim for duplicated vertices.

    source_weights: per-vertex {bone: weight} of the skin mesh;
    vertex_indices: skin vertex index per duplicated vertex.
    Returns fresh dicts (mutating a garment weight can never
    touch the skin) with values identical -- diff exactly 0,
    the artist's weight transfer with no hand cleanup needed
    because the topology is the skin's own.
    """
    return [dict(source_weights[i]) for i in vertex_indices]


def garment_extraction_plan(m: Measurements) -> tuple[dict, ...]:
    """Every extracted garment piece for this body/outfit.

    Piece: name (builder object name, unchanged from v10 so
    inspect-garments/materials/Trinity keep working), group
    top/bottom, ease (or ease_profile="leg"), sources: tuple of
    {object: skin object name, segment, region} the builder
    duplicates faces from. Regions derive from the same specs
    the detail lofts use (hem/neckline/opening/waistband), so
    extracted body and detail layer agree on every edge.
    Skirt has no piece: its flare is not a skin surface.
    """
    top, bottom = top_spec(m), bottom_spec(m)
    pieces = []

    def torso_source(z_min, z_max, side_sign=None, opening=None):
        region = {"kind": "torso", "z_min": z_min, "z_max": z_max}
        if side_sign is not None:
            region["side_sign"] = side_sign
        if opening:
            region["front_opening"] = opening
        return {"object": "Torso", "segment": "torso",
                "region": region}

    def limb_source(obj, segment, a, b, frac_max):
        return {"object": obj, "segment": segment,
                "region": {"kind": "limb", "a": tuple(a),
                           "b": tuple(b), "frac_min": 0.0,
                           "frac_max": frac_max}}

    # Inner/only tee: torso faces hem -> neckline. The topmost
    # skin ring sits at neck base - 10mm, so the extracted
    # neckline opening is that ring; collar band detail covers
    # the rim. Hem opening = bottom of the region.
    # +2mm over TEE_EASE: the tee overlaps the extracted
    # bottom at the waist/hip, and identical normal offsets
    # from the same skin faces would z-fight (v10 hem rings
    # carried the same +2mm for the same reason).
    pieces.append({
        "name": "Tee", "group": "top", "ease": TEE_EASE + 0.002,
        "sources": (torso_source(top.inner.hem_z,
                                 top.inner.neckline_z),)})

    outer = top.outer
    if outer is not None:
        opening = tuple(
            (ring.z, width) for ring, width in zip(
                outer.rings, outer.opening_half_widths))
        for side, sign in (("L", 1), ("R", -1)):
            pieces.append({
                "name": f"OuterPanel.{side}", "group": "top",
                "ease": GARMENT_EASE["jacket"],
                "sources": (torso_source(
                    outer.hem_z, top.inner.neckline_z,
                    side_sign=sign, opening=opening),)})

    # Sleeves: arm skin faces shoulder -> cuff fraction. Kind
    # matches covered_skin_mask's sleeve_kind exactly, so the
    # mask keep-ring and the extracted cuff agree.
    # v13 connected cloth: every layer owns its sleeves. With
    # an outer layer the inner tee still gets its own short
    # sleeves (ease 2mm under the outer sleeve so the layers
    # nest without z-fighting), because the tee is ONE mesh
    # torso+sleeves, not a torso tube with foreign arm tubes
    # floating through it (Bruk: arm cloth separate = unnatural).
    def sleeve_piece(name, kind, ease, side, sign):
        end_segment, end_frac = SLEEVE_ENDS[kind]
        sh = m.joint_shoulder if sign > 0 else _mirror_x(
            m.joint_shoulder)
        el = m.joint_elbow if sign > 0 else _mirror_x(m.joint_elbow)
        wr = m.joint_wrist if sign > 0 else _mirror_x(m.joint_wrist)
        sources = [limb_source(
            f"UpperArm.{side}", "upper", sh, el,
            end_frac if end_segment == "upper" else 1.0)]
        if end_segment == "fore":
            sources.append(limb_source(
                f"Forearm.{side}", "fore", el, wr, end_frac))
        return {"name": name, "group": "top", "ease": ease,
                "sources": tuple(sources)}

    if outer is not None:
        for side, sign in (("L", 1), ("R", -1)):
            pieces.append(sleeve_piece(
                f"InnerSleeve.{side}", "short",
                SLEEVE_EASE - 0.002, side, sign))
    kind = covered_skin_mask(m)["sleeve_kind"]
    sleeve_ease = SLEEVE_EASE if outer is None else OUTER_SLEEVE_EASE
    for side, sign in (("L", 1), ("R", -1)):
        pieces.append(sleeve_piece(
            f"Sleeve.{side}", kind, sleeve_ease, side, sign))

    if bottom.style != "skirt":
        # Pelvis: torso faces crotch -> waist, including the
        # torso bottom cap fan (crotch closure). Top edge at
        # the waist ring; the waistband detail band covers
        # waist -> waistband top (selecting faces up to
        # waistband top would poke the extracted rim above
        # the band and into the tee at identical ease).
        pieces.append({
            "name": "Bottom", "group": "bottom",
            "ease": BOTTOM_EASE,
            "sources": (torso_source(bottom.crotch_z,
                                     bottom.waistband_z),)})
        for side, sign in (("L", 1), ("R", -1)):
            hip = m.joint_hip if sign > 0 else _mirror_x(
                m.joint_hip)
            knee = m.joint_knee if sign > 0 else _mirror_x(
                m.joint_knee)
            ankle = m.joint_ankle if sign > 0 else _mirror_x(
                m.joint_ankle)
            if bottom.style == "shorts":
                hem_frac = ((hip[2] - bottom.hem_z)
                            / max(1e-9, hip[2] - knee[2]))
                sources = (limb_source(
                    f"Thigh.{side}", "thigh", hip, knee,
                    hem_frac),)
            else:  # jeans to the hem above the ankle
                hem_frac = 1.0 - (bottom.hem_z - m.z_ankle) / max(
                    1e-9, m.z_knee - m.z_ankle)
                sources = (
                    limb_source(f"Thigh.{side}", "thigh",
                                hip, knee, 1.0),
                    limb_source(f"Shin.{side}", "shin",
                                knee, ankle, hem_frac))
            pieces.append({
                "name": f"BottomLeg.{side}", "group": "bottom",
                "ease": LEG_EASE, "ease_profile": "leg",
                "sources": sources})
    return tuple(pieces)


def garment_layer_plan(m: Measurements) -> tuple[dict, ...]:
    """One continuous cloth mesh per layer (v13).

    Bruk inspected the v12 shirt and pointed at the arm: the
    sleeve cloth was a separate tube from the torso cloth, so
    the garment read as pieces stuck together, not one shirt.
    A real shirt is one sewn mesh: torso + sleeves joined at
    the armhole seam, pants pelvis + legs joined at the leg
    seam. This plan groups extraction pieces into layers and
    names the seams cloth.build_connected_cloth must bridge:

      Tee    = Tee + (InnerSleeve.L/R under an outer layer,
               else Sleeve.L/R)   -- armhole seams L/R
      Outer  = OuterPanel.L/R + Sleeve.L/R, panels welded at
               the back-centre skin verts they share
      Bottom = Bottom + BottomLeg.L/R -- leghole seams L/R

    Skirt stays a loft (no skin surface to extract/bridge).
    Layer name = builder object name; inspect-garments then
    shows ONE shirt object and ONE pants object per layer.
    """
    top, bottom = top_spec(m), bottom_spec(m)
    outer = top.outer
    inner_sleeves = ("InnerSleeve.L", "InnerSleeve.R") \
        if outer is not None else ("Sleeve.L", "Sleeve.R")
    layers = [{
        "name": "Tee", "group": "top",
        "material": "inner_top" if outer is not None else "top",
        "pieces": ("Tee",) + inner_sleeves,
        "seams": tuple(
            {"kind": "armhole", "side": side,
             "torso_piece": "Tee", "limb_piece": sleeve}
            for side, sleeve in zip(("L", "R"), inner_sleeves)),
    }]
    if outer is not None:
        layers.append({
            "name": "Outer", "group": "top", "material": "top",
            "pieces": ("OuterPanel.L", "OuterPanel.R",
                       "Sleeve.L", "Sleeve.R"),
            "seams": tuple(
                {"kind": "armhole", "side": side,
                 "torso_piece": f"OuterPanel.{side}",
                 "limb_piece": f"Sleeve.{side}"}
                for side in ("L", "R")),
        })
    if bottom.style != "skirt":
        layers.append({
            "name": "Bottom", "group": "bottom",
            "material": "bottom",
            "pieces": ("Bottom", "BottomLeg.L", "BottomLeg.R"),
            "seams": tuple(
                {"kind": "leghole", "side": side,
                 "torso_piece": "Bottom",
                 "limb_piece": f"BottomLeg.{side}"}
                for side in ("L", "R")),
        })
    return tuple(layers)


def garment_extraction_audit(m: Measurements) -> dict:
    """Numeric proof of the v11 extraction contract.

    Every piece: ease in pro range and above cloth thickness,
    region bounds ordered and inside the skin it duplicates,
    openings present (neckline/hem/cuff/front wedge), weight
    copy identity, and the honest loft-leftover list. The
    builder additionally reports actual duplicated face counts
    per piece in build_report.json and fails on an empty piece.
    """
    plan = garment_extraction_plan(m)
    pieces = []
    for piece in plan:
        sources = []
        for source in piece["sources"]:
            region = source["region"]
            if region["kind"] == "torso":
                bounds = (region["z_min"], region["z_max"])
            else:
                bounds = (region["frac_min"], region["frac_max"])
            sources.append({
                "object": source["object"],
                "segment": source["segment"],
                "kind": region["kind"],
                "bounds": bounds,
                "bounds_ordered": bounds[0] < bounds[1],
                "front_opening": bool(
                    region.get("front_opening")),
                "side_sign": region.get("side_sign"),
            })
        pieces.append({
            "name": piece["name"], "group": piece["group"],
            "ease_m": piece["ease"],
            "ease_profile": piece.get("ease_profile"),
            "sources": sources})
    # Weight-copy identity on a representative skin weight set.
    sample = [{"chest": 0.85, "neck": 0.15}, {"hips": 1.0},
              {"upper_arm.L": 0.8, "clavicle.L": 0.2}]
    copied = copy_vertex_weights(sample, [2, 0, 2, 1])
    weight_diff = max(
        abs(copied[i].get(k, 0.0) - sample[j].get(k, 0.0))
        for i, j in enumerate((2, 0, 2, 1))
        for k in set(copied[i]) | set(sample[j]))
    return {
        "method": "duplicate skin faces -> normal-offset ease "
                  "-> solidify -> copy vertex weights -> mask "
                  "covered skin",
        "pieces": pieces,
        "piece_names": tuple(p["name"] for p in pieces),
        # v13: pieces are sewn into one mesh per layer.
        "layers": [
            {"name": layer["name"], "group": layer["group"],
             "pieces": layer["pieces"],
             "seams": [dict(seam) for seam in layer["seams"]]}
            for layer in garment_layer_plan(m)],
        "layer_names": tuple(
            layer["name"] for layer in garment_layer_plan(m)),
        "weight_copy_diff": weight_diff,
        "cloth_thickness_m": CLOTH_THICKNESS,
        "loft_leftovers": EXTRACTION_LOFT_LEFTOVERS,
    }


def garment_shell_audit(m: Measurements) -> dict:
    """Numeric proof of the v10 offset-shell construction.

    Ease table in pro ranges, shell clearance over skin minus
    Solidify thickness, station/weight identity vs skin for
    sleeve/pants/shorts, torso garment weights = skin weights
    at the same heights, and a covered-skin mask that keeps a
    ring inside every garment edge.
    """
    top, bottom = top_spec(m), bottom_spec(m)
    skin = skin_torso_rings(m)

    def ring_clearance(garment_rings, z_lo, z_hi):
        worst = math.inf
        for i in range(41):
            z = z_lo + (z_hi - z_lo) * i / 40
            s_ring = _ring_at(skin, z)
            g_ring = _ring_at(garment_rings, z)
            for j in range(24):
                phi = 2 * math.pi * j / 24
                worst = min(worst, _ellipse_radius(
                    g_ring.half_width, g_ring.half_depth, phi)
                    - _ellipse_radius(s_ring.half_width,
                                      s_ring.half_depth, phi))
        return worst

    kind = covered_skin_mask(m)["sleeve_kind"]
    outer = top.outer
    sleeve = sleeve_stations(
        m, kind,
        outer.sleeve_radius_top if outer
        else top.inner.sleeve_radius_top,
        outer.sleeve_radius_elbow if outer
        else top.inner.sleeve_radius_hem,
        outer.sleeve_radius_cuff if outer
        else top.inner.sleeve_radius_hem,
        outer.cuff_band_height if outer
        else top.inner.sleeve_hem_band)
    arm_skin = {}
    for segment, profile in _ARM_PROFILES.items():
        for frac, _a, _k, w in profile:
            arm_skin[(segment, frac)] = w
    pants = pants_leg_stations(m, bottom)
    shorts = shorts_leg_stations(m, bottom)
    leg_skin = {(st["segment"], st["frac"]): st["weights"]
                for st in leg_stations(m)}
    mask = covered_skin_mask(m)
    return {
        "ease_m": dict(GARMENT_EASE),
        "cloth_thickness_m": CLOTH_THICKNESS,
        "tee_shell_clearance_m": ring_clearance(
            top.inner.rings, m.z_waist, m.z_shoulder),
        "bottom_shell_clearance_m": ring_clearance(
            bottom_shell_rings(m, bottom),
            m.pelvis_bottom_z, m.z_waist),
        "sleeve_min_clearance_m": min(
            st["radius"] - st["skin_radius"] for st in sleeve),
        "pants_min_clearance_m": min(
            st["radius"] - st["skin_radius"] for st in pants),
        "shorts_min_clearance_m": min(
            st["radius"] - st["skin_radius"] for st in shorts),
        "sleeve_weight_diff": _station_weight_diff(
            [st for st in sleeve if st["segment"] in _ARM_PROFILES],
            lambda st: arm_skin.get((st["segment"], st["frac"]))),
        "pants_weight_diff": _station_weight_diff(
            pants, lambda st: leg_skin.get(
                (st["segment"], st["frac"]))),
        "shorts_weight_diff": _station_weight_diff(
            shorts, lambda st: leg_skin.get(
                (st["segment"], st["frac"]))),
        "torso_weight_diff": max(
            abs(torso_skin_weights_at(m, st["ring"].z).get(k, 0.0)
                - st["weights"].get(k, 0.0))
            for st in skin_torso_stations(m)
            for k in st["weights"]),
        "bottom_shell_station_zs": tuple(
            r.z for r in bottom_shell_rings(m, bottom)),
        "skin_station_zs": tuple(r.z for r in skin),
        "mask": mask,
        "mask_audit": covered_skin_mask_audit(m),
    }


def pose_stress_audit(m: Measurements) -> dict:
    """Garment clearance in stress poses (numeric, pure Python).

    Identical stations/weights mean shell and skin transform
    together, so pose clearance = rest ease - Solidify thickness
    - polygon sag - bend chord loss at joints. Poses: arms down
    (shoulder), elbow bend, walk swing + knee flexion (gait),
    torso bend/twist. Every value must stay > 0: that is the
    pro "verify in stress poses" step, as numbers.
    """
    audit = garment_shell_audit(m)
    sag = 0.001  # polygon sag allowance (see CLOTH_THICKNESS)

    def bend_loss(skin_radius, bend_deg, station_gap_frac,
                  segment_length):
        # Chord between stations either side of the joint cuts
        # the bend corner by ~r(1-cos(theta/2)) scaled by how
        # much of the bend one station gap spans.
        theta = math.radians(bend_deg) * min(1.0, station_gap_frac)
        return skin_radius * (1 - math.cos(theta / 2))

    knee_gap = 0.08  # dense knee stations: thigh .92 -> 1.0
    elbow_gap = 0.14  # upper .86 -> 1.0
    return {
        "arms_down_m": (audit["sleeve_min_clearance_m"]
                        - CLOTH_THICKNESS - sag),
        "elbow_bend_120_m": (
            ELBOW_SLEEVE_EASE - CLOTH_THICKNESS - sag
            - bend_loss(m.elbow_radius, 120, elbow_gap,
                        m.upper_arm_length)),
        "walk_knee_flexion_46_m": (
            KNEE_LEG_EASE + KNEE_FRONT_OFFSET
            - CLOTH_THICKNESS - sag
            - bend_loss(m.knee_radius, 46, knee_gap,
                        m.thigh_length)),
        "walk_hip_swing_25_m": (
            audit["pants_min_clearance_m"]
            - CLOTH_THICKNESS - sag
            - bend_loss(m.thigh_radius, 25, 0.24,
                        m.thigh_length)),
        "torso_bend_twist_m": (
            min(audit["tee_shell_clearance_m"],
                audit["bottom_shell_clearance_m"])
            - CLOTH_THICKNESS - sag),
        "shoulder_yoke_m": (
            shoulder_coverage_audit(m)["yoke_min_top_clearance_m"]
            - CLOTH_THICKNESS - sag),
    }


def glasses_layout(m: Measurements) -> dict:
    """Glasses geometry landmarks (pure; builder lofts/boxes them).

    Frame 0429 profile: temple arm ran INSIDE the head silhouette
    (outer frame x was ~21mm inside head half-width) and the frame
    plane floated 16mm off the face, so glasses read offset. Fix:
    frame plane GLASSES_FRONT_OFFSET proud of the face plane,
    temple arm angles OUT from the lens outer edge to the ear
    (x = head half-width - 4mm, ending over the ear), bridge spans
    the inner frame edges and sits on the nose line.
    """
    depth_scale = 0.80 + 0.20 * min(1.0, 0.53 / 0.63)
    face_front_y = -m.head_depth / 2 * depth_scale
    eye_y = face_front_y - GLASSES_FRONT_OFFSET
    rw = m.eye_width * 0.68
    rh = m.eye_height * 0.80
    outer_x = m.eye_center_x + rw
    ear_x = m.head_width / 2 - 0.004
    temple_z = m.eye_z + rh * 0.55
    return {
        "eye_y": eye_y, "face_front_y": face_front_y,
        "lens_half_width": rw, "lens_half_height": rh,
        "outer_x": outer_x, "inner_x": m.eye_center_x - rw,
        "ear_x": ear_x, "ear_y": m.head_depth * 0.02,
        "temple_points": (
            (outer_x, eye_y, temple_z),
            ((outer_x + ear_x) / 2, eye_y + m.head_depth * 0.30,
             temple_z - (temple_z - m.ear_z) * 0.35),
            (ear_x, m.head_depth * 0.02 + 0.012,
             m.ear_z + m.ear_height * 0.28),
        ),
        "bridge_width": max(m.eye_center_x * 0.9,
                            2 * (m.eye_center_x - rw) + 0.012),
        "bridge_z": m.eye_z + m.eye_height * 0.55,
    }


def shoe_spec(m: Measurements) -> ShoeSpec:
    """Sneaker dims from foot measurements plus named ease (G45)."""
    length = m.foot_length + SHOE_LENGTH_EASE
    height = m.foot_height + SHOE_HEIGHT_EASE
    return ShoeSpec(
        length=length,
        width=m.foot_width + 2 * SHOE_WIDTH_EASE,
        height=height,
        sole_thickness=SOLE_THICKNESS,
        toe_cap_length=length * 0.32,
        toe_cap_height=height * 0.55,
        collar_height=0.020,
        collar_radius=m.ankle_radius + 0.020,  # clears shin at collar z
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
    "swept":    dict(edge_lift=0.00, asym=0.13, width=1.075,  # v9 fringe reads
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
    (110.0, 0.62, 1.055),   # behind ear (v7 G46: back coverage up)
    (140.0, 0.54, 1.070),   # back of skull
    (180.0, 0.48, 1.075),   # nape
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
            # v7 G46: gentler upper shrink — v6 (0.94/0.70/0.40)
            # crossed inside the skull at the back-upper quadrant
            # and skin poked through the hair in Bruk's back shot.
            factor = _interp(t, ((0.0, 1.0),
                                 (0.30, hair.width_ratio / 1.03),
                                 (0.55, 0.98), (0.78, 0.82),
                                 (0.92, 0.50), (1.0, 0.20)))
            radius = edge_r * factor
            # v7 G46: quiff forward/side shift applies by frontness
            # only — shifting the whole ring pulled back points
            # inside the skull.
            frontness = max(0.0, math.cos(theta))
            ring.append((center_x * frontness
                         + math.sin(theta) * hw * radius,
                         center_y * frontness
                         - math.cos(theta) * hd * radius,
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
        sides=detail_density(m.detail_level)["hair_sides"],
    )



def belt_visible(m: Measurements, top: TopSpec, bottom: BottomSpec) -> bool:
    """Belt/buckle/waistband detail only when actually visible (v9).

    v8 waistband stitch band sat proud of the inner tee and drew a
    floating line across it; belt hardware under a covering top is
    hidden geometry that pokes through. Visible when tucked, or
    when the inner hem ends above the waistband top.
    """
    if bottom.style != "jeans":
        return False
    return m.tucked_top or top.inner.hem_z > bottom.waistband_top_z


def pocket_points(m: Measurements, bottom: BottomSpec, sign: int):
    """Jeans pocket stitch points ON the pelvis ellipse (v9).

    v8 used fixed depth factors (0.94/0.90/0.76 of half-depth) that
    sat up to ~11mm proud of the ellipse at pocket x, so the trim
    tubes read as orange sticks. y now solves the ellipse equation
    at each x, +1.2mm stitch offset.
    """
    pts = []
    specs = ((bottom.pocket_x * 0.55, bottom.waist, bottom.pocket_top_z),
             (bottom.pocket_x, bottom.hip,
              bottom.pocket_top_z - bottom.pocket_length * 0.55),
             (bottom.pocket_x + 0.018, bottom.hip,
              bottom.pocket_top_z - bottom.pocket_length))
    for x, ring, z in specs:
        frac = min(0.98, x / ring.half_width)
        y = -(ring.half_depth * math.sqrt(1.0 - frac * frac) + 0.0012)
        pts.append((sign * x, y, z))
    return pts


def outer_collar_points(m: Measurements, outer: OuterSpec):
    """Collar arc points, ends tucked onto the panel slope (v9).

    v8 arc ends floated at neck sides as black chunks. Ends now
    land on the panel front edge at the slope ring (collar_end_*),
    rising around the back of the neck.
    """
    r = m.neck_radius + 0.014
    pts = [(outer.collar_end_x, outer.collar_end_y, outer.collar_end_z)]
    for deg in (65, 95, 130, 180, 230, 265, 295):
        a = math.radians(deg)
        pts.append((math.sin(a) * r, -math.cos(a) * r,
                    m.z_neck_base + 0.006
                    - 0.006 * max(0.0, -math.cos(a))))
    pts.append((-outer.collar_end_x, outer.collar_end_y,
                outer.collar_end_z))
    return pts


def wardrobe_for(m: Measurements) -> Wardrobe:
    """All garment specs for one measurement set."""
    return Wardrobe(top=top_spec(m), bottom=bottom_spec(m),
                    shoes=shoe_spec(m), hair=hair_spec(m))
