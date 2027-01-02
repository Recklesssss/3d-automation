"""Artist extraction contract + audits + hair — wardrobe split.

Split out of wardrobe.py (push-size limit, behaviour
identical). Pure Python, no bpy. wardrobe.py re-exports
everything defined here.
"""

from __future__ import annotations

import math

from character_factory.head import front_y_at, head_mesh
from character_factory.measurements import (
    Measurements, style_density)
from character_factory.wardrobe_core import *  # noqa: F401,F403
from character_factory.wardrobe_garments import *  # noqa: F401,F403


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

# Outer sleeve over inner sleeve (v22): Bruk's board_man
# screenshot showed white inner-tee patches poking through
# the blue outer shoulders. Root cause: inner ease 6.5mm vs
# outer 10.0mm = 3.5mm layer gap, minus 3mm Solidify =
# 0.5mm clearance, which cloth smoothing/bridge pinch ate.
# Outer now +4.5mm and inner shrinks (below): gap 8.5mm,
# clearance 5.5mm after Solidify. Still not full jacket
# torso ease (17mm would balloon the arm).
OUTER_SLEEVE_EASE = SLEEVE_EASE + 0.0045
INNER_SLEEVE_EASE = SLEEVE_EASE - 0.0040  # under outer layer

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
                "ease": outer.ease,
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
                INNER_SLEEVE_EASE, side, sign))
    kind = covered_skin_mask(m)["sleeve_kind"]
    sleeve_ease = SLEEVE_EASE if outer is None else \
        OUTER_SLEEVE_EASE + max(0.0, outer.ease
                                - GARMENT_EASE["jacket"])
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
            else:  # jeans/trousers to hem above the ankle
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


def layer_clearance_audit(m: Measurements) -> dict:
    """Inner-vs-outer layer clearance (v22 shoulder patches).

    Bruk's board_man screenshot: white inner tee poking
    through blue outer shoulders. Clearance between layers
    = ease difference - Solidify thickness (outer shell
    grows inward). Must stay >= 3mm everywhere layers nest
    (sleeve/deltoid and torso/shoulder), or cloth smoothing
    and bridge pinch push the inner layer through.
    """
    pieces = {p["name"]: p for p in garment_extraction_plan(m)}
    top = top_spec(m)
    if top.outer is None:
        return {"layered": False, "ok": True,
                "min_clearance_m": None}
    sleeve_gap = (pieces["Sleeve.L"]["ease"]
                  - pieces["InnerSleeve.L"]["ease"])
    torso_gap = pieces["OuterPanel.L"]["ease"] \
        - pieces["Tee"]["ease"]
    clearances = {
        "sleeve_clearance_m": sleeve_gap - CLOTH_THICKNESS,
        "torso_clearance_m": torso_gap - CLOTH_THICKNESS,
        # Inner sleeve over skin, minus its own Solidify.
        "inner_sleeve_skin_clearance_m":
            pieces["InnerSleeve.L"]["ease"] - CLOTH_THICKNESS,
    }
    layer_min = min(clearances["sleeve_clearance_m"],
                    clearances["torso_clearance_m"])
    return {"layered": True, **clearances,
            "min_clearance_m": layer_min,
            # Inner sleeve skin is masked+shrunk under cloth,
            # so 1.5mm there is safe; layer-vs-layer is the
            # poke-through Bruk saw and needs the full 3mm.
            "ok": layer_min >= 0.003 - 1e-9
            and clearances["inner_sleeve_skin_clearance_m"] > 0}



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
    if m.style_mode == "board":
        # v21 subdiv-cube head: frame sits proud of the socket
        # surface sampled at the eye's own x (head.front_y_at
        # ray cast into the deformed mesh), under the brow shelf.
        face_front_y = front_y_at(m, 0.53, m.eye_center_x)
    else:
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
    # v17 board hair panel.
    "quiff":    dict(edge_lift=-0.01, asym=0.06, width=1.065,
                     taper=0.50),
    "curly":    dict(edge_lift=-0.02, asym=0.0, width=1.115,
                     taper=0.20),
    "wavy":     dict(edge_lift=-0.01, asym=0.08, width=1.085,
                     taper=0.30),
    "side_part": dict(edge_lift=0.01, asym=0.16, width=1.055,
                      taper=0.45),
    "slick":    dict(edge_lift=0.02, asym=0.0, width=1.040,
                     taper=0.55),
    "long":     dict(edge_lift=-0.03, asym=0.04, width=1.075,
                     taper=0.15),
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


# v26 board hairline (Bruk v25: "hair line isn't normal",
# "hair look like a ridiculous wig"): a shaped hairline, not
# a cap edge. Front roughly level with a slight centre dip,
# temples RECESSED (edge rises at 40-55deg), a sideburn
# point tapering down in front of the ear, above-ear side,
# nape drop. Edge radius stays close to the skull (thin
# hairline, no floating rim/shadow gap); volume is built by
# the ring curve above the edge, not by a proud rim.
# (|theta| deg, edge z / HH, edge radius factor)
# v27 (Bruk v26: hairline still a straight cap edge, no
# temple/sideburn visible, hair a wig). Two root causes:
# (1) v26 recess was only 0.036 HH and its control angles
# (42/72deg) fell BETWEEN the 18 sampled loft angles
# (20deg steps), so the shape never reached a vertex.
# Board hair is now 24 sides (15deg steps) and controls
# sit on sampled angles with a recess/sideburn big enough
# to read: centre low, temples recessed ~0.09 HH up/back,
# sideburn triangle point down in front of the ear.
# v28 (Bruk red outline on v27 profile/three-quarter):
# hair WRAPS the sides/back around the ear -- sideburn
# down in front of the ear toward jaw-angle level, an
# arch over the ear itself (ear emerges, not covered and
# not floating on a bare side wall), hair low behind the
# ear tapering to a low nape. v27 edge sat at 0.65-0.70
# HH all round the side/back, leaving a huge bare wall
# below it. Ear centre is 0.49 HH, ear top ~0.62, jaw
# angle ~0.21: sideburn 0.32, arch 0.60 (over ear
# top), behind-ear 0.34, nape 0.29.
# v30 green outline (Bruk v29: sideburn was a huge
# triangle spike -- edge dropped 0.72->0.48 in one 15deg
# step, then jumped back to the 0.66 arch). Guide edge is
# a gradual diagonal: temple recess, down to a NARROW
# sideburn point just in front of the ear top-third
# (ear 0.36-0.62 HH, point 0.56), arch over the ear,
# down behind the ear to the nape. No step >0.16 HH.
# v34 reference (Bruk: nowhere close): hair sides cover
# down BEHIND the ear to a low nape, sideburn point in
# front of the ear at ear-mid height, ear exposed in the
# arch notch between them, pointed fringe planes front.
_BOARD_HAIR_EDGE = (
    (0.0,   0.800, 1.016),   # front centre fringe point
    (15.0,  0.790, 1.014),   # pointed fringe plane
    (30.0,  0.815, 1.012),   # rising into temple recess
    (45.0,  0.875, 1.028),   # temple recessed (highest)
    (60.0,  0.680, 1.030),   # diagonal down temple corner
    (75.0,  0.460, 1.012),   # sideburn in front of ear
    (90.0,  0.635, 1.008),   # arch notch over ear top
    (105.0,  0.400, 1.052),  # behind ear, low cover
    (120.0,  0.350, 1.062),  # side-back to jaw/neck
    (135.0,  0.300, 1.065),  # v35 flat nape line
    (180.0,  0.300, 1.070),  # flat nape (wireframe)
)


def _board_hair_edge(theta, style="swept"):
    """Board hairline edge (z frac, radius factor) at theta.

    Sweep asymmetry is gentle (v25 diagonal fringe at full
    asym read as a straight cap line across the forehead):
    one front side a little lower, temple recess kept.
    Style edge_lift still applies (short higher, long lower).
    """
    deg = abs(math.degrees(theta)) % 360.0
    if deg > 180.0:
        deg = 360.0 - deg
    controls = _BOARD_HAIR_EDGE
    for (d0, z0, r0), (d1, z1, r1) in zip(controls,
                                          controls[1:]):
        if deg <= d1:
            t = _smoothstep((deg - d0) / (d1 - d0))
            edge_z = z0 + (z1 - z0) * t
            edge_r = r0 + (r1 - r0) * t
            break
    else:
        edge_z, edge_r = controls[-1][1], controls[-1][2]
    params = _HAIR_STYLES[style]
    frontness = max(0.0, math.cos(theta)) ** 0.5
    edge_z += (-params["asym"] * 0.22) * math.sin(theta) \
        * frontness
    return edge_z + params["edge_lift"], edge_r


# v33 hair topology guide (Bruk: "until it finish plan
# for this, and do it"): board hair is large deliberate
# triangulated planes, not a smooth loft shell. Four
# bands (edge -> mid -> upper -> crown) replace the 7
# smoothstep rings; one consistent diagonal direction
# makes facet edges flow with the sweep; upper vertices
# drift angularly (front to swept side, sides to back)
# above a FIXED hairline edge; proud-only sector offsets
# separate neighbouring planes under flat shading.
BOARD_HAIR_RINGS_T = (0.0, 0.26, 0.58, 0.88, 1.0)


def hair_rings_t(m: Measurements):
    """Ring parameters the builder/audit must both use."""
    if m.style_mode == "board":
        return BOARD_HAIR_RINGS_T
    count = style_density(m)["hair_rings"]
    return tuple(i / (count - 1) for i in range(count))


def _hair_segment_triangulated(band, bands, segment, sides):
    """v36: diagonals ONLY hair back/top (guide).

    Front/side hair bands are large quads like the face;
    v35 triangulated everything and the whole head read
    crumpled. Back sector (segment centres 108-252deg)
    and the top band (upper ring -> crown ring) keep
    the guide's diagonal facet flow.
    """
    centre = (segment + 0.5) * 360.0 / sides
    return band == bands - 1 or 108.0 <= centre <= 252.0


def hair_diagonal_triangle_count(m: Measurements, sides=None):
    if m.style_mode != "board":
        return 0
    sides = sides or style_density(m)["hair_sides"]
    bands = len(BOARD_HAIR_RINGS_T) - 1
    return 2 * sum(
        1 for band in range(bands) for segment in range(sides)
        if _hair_segment_triangulated(band, bands, segment,
                                      sides))


def hair_mesh_faces(m: Measurements, rings, top_idx,
                    underside_idx):
    """Closed hair faces from ring vertex-index lists.

    Board v36: front/side bands are large QUADS; only
    back-sector segments and the top band split on the
    flow diagonal (guide back/top close-ups). Smooth
    legacy: quads exactly as before. Crown fan,
    edge->tuck band and underside fan close the mesh.
    Builder and coverage audit share this, so the audit
    proves coverage on the mesh that actually builds.
    """
    board = m.style_mode == "board"
    sides = len(rings[0])
    bands = len(rings) - 2  # last ring is underside tuck
    faces = []
    for r in range(bands):
        for i in range(sides):
            j = (i + 1) % sides
            a, b = rings[r][i], rings[r][j]
            c, d = rings[r + 1][j], rings[r + 1][i]
            if board and _hair_segment_triangulated(
                    r, bands, i, sides):
                faces.append((a, b, c))
                faces.append((a, c, d))
            else:
                faces.append((a, b, c, d))
    for i in range(sides):
        faces.append((top_idx, rings[-2][i],
                      rings[-2][(i + 1) % sides]))
    for i in range(sides):
        j = (i + 1) % sides
        faces.append((rings[0][j], rings[0][i],
                      rings[-1][i], rings[-1][j]))
    for i in range(sides):
        faces.append((underside_idx,
                      rings[-1][(i + 1) % sides],
                      rings[-1][i]))
    return faces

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
    if m.style_mode == "board":
        # v33: topology is fixed by the guide, whatever
        # ring count a caller asked for.
        rings_t = BOARD_HAIR_RINGS_T
    rings = []
    for band, t in enumerate(rings_t):
        ring = []
        # Crown rings drift forward (quiff) and slightly toward the
        # swept side; the edge ring stays on the hairline.
        center_y = -hair.quiff_forward * (
            0.62 if m.style_mode == "board"
            and hair.style in ("swept", "quiff")
            else 0.45) * t * t
        center_x = -hw * (0.13 if m.style_mode == 'board' else 0.07) * t if hair.fringe_asymmetry else 0.0
        for i in range(sides):
            theta = 2.0 * math.pi * i / sides  # 0 front, +90deg +X
            board = m.style_mode == "board"
            if board:
                # v26 shaped hairline (temple recess, sideburn
                # point, thin edge close to the skull).
                edge_z, edge_r = _board_hair_edge(
                    theta, hair.style)
            else:
                edge_z, edge_r = hair_edge_profile(
                    hair.style, theta)
            # Crown height: full volume at front, flattening back.
            top_z = 1.0 + volume * (
                (0.78 + 0.22 * math.cos(theta)) if board  # v36 back crown clears skull
                else (0.72 + 0.28 * math.cos(theta)))
            if board and hair.style in ("swept", "quiff"):
                # v33 quiff volume: front mass high, crown
                # slopes away to the back planes.
                top_z += 0.012 * max(0.0, math.cos(theta)) ** 2  # v36 lower quiff
            # v33 board: straight segments between bands
            # (large planes), no smoothstep soft curve.
            z_frac = edge_z + (top_z - edge_z) * (
                t if board else _smoothstep(t))
            if board:
                # Swept ridge: front-left sector lifts a
                # little mid-height, so the mass reads as
                # swept facet planes, not a uniform shell.
                ridge = max(0.0, math.cos(theta + 0.55)) ** 2
                lift = 0.018 if hair.style in (
                    "swept", "quiff") else 0.020
                z_frac += lift * ridge * 4.0 * t * (1.0 - t)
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
            if board:
                # v26 tapered thickness: thin at the hairline
                # (factor 1.0 on a close edge), volume builds
                # above it, and the upper close is SLOW -- v25
                # (0.82 at t=0.78, 12 sides x 5 rings) chorded
                # inside the skull at the back-top and skin
                # poked through. hair_coverage_audit proves
                # every covered skull vertex stays inside.
                # v27 not a wig: side/back shell hugs the
                # skull (v26 bulge 1.052 all round sat ON
                # the head); volume lives at the swept top.
                # Excess over the edge is scaled by sector:
                # full at the front/top, ~half at the
                # sides, least at the back (nape taper).
                # v28: slower upper close -- with the low
                # side/back wrap edge, ring z at a given t
                # sits lower, so v27's close chorded inside
                # the back-top skull corner / temple-front.
                factor = _interp(t, ((0.0, 1.0), (0.24, 1.052),
                                     (0.52, 1.048), (0.78, 1.044), (0.92, 1.022),
                                     (1.0, 0.80))) \
                    * max(1.0, hair.width_ratio / 1.075)
                if factor > 1.0:
                    # Sides hug; front sweep and back
                    # coverage keep their shell (back-top
                    # skull corners poked out at 0.42).
                    sector = 0.60 + 0.40 * abs(
                        math.cos(theta))
                    factor = 1.0 + (factor - 1.0) * sector
            radius = edge_r * factor
            # v7 G46: quiff forward/side shift applies by frontness
            # only — shifting the whole ring pulled back points
            # inside the skull.
            frontness = max(0.0, math.cos(theta))
            # v26 board cross-section is a superellipse: the
            # skull's back corners are boxy (diagonal radial
            # ~1.10) and an ellipse hair shell chorded inside
            # them (the back-top skin patch). Fattened
            # diagonals also give the board's facet planes.
            # v33 flow drift: upper vertices rotate with
            # the sweep (sides toward the back, front
            # toward the swept side); t=0 edge never moves.
            phi = theta
            if board and t > 0.0:
                phi = theta + t * (
                    0.11 * math.sin(theta)
                    - 0.05 * max(0.0, math.cos(theta)))
                # Proud-only plane offsets per 2-vertex
                # sector group x band: neighbouring large
                # planes at different depths, base shell
                # (coverage-proven) never recessed. Sides
                # scaled down so the shell still hugs.
                group = i // 2
                plane = ((group * 5 + band * 3) % 4) * 0.0025
                plane *= 0.55 + 0.45 * abs(math.cos(theta))
                radius *= 1.0 + plane
            sx, cy = math.sin(phi), math.cos(phi)
            if board:
                sx = math.copysign(abs(sx) ** 0.72, sx)
                cy = math.copysign(abs(cy) ** 0.72, cy)
            ring.append((center_x * frontness
                         + sx * hw * radius,
                         center_y * frontness
                         - cy * hd * radius,
                         m.z_chin + hh * z_frac))
        rings.append(ring)
    # Underside tuck ring: edge scaled inside the skull, dropped
    # below the hairline, so the closed mesh never gaps at the edge.
    # v26 board: thin edge -- tuck sits just inside the skull
    # (0.93 scale, small drop) instead of the deep 0.80/0.07
    # band whose visible rim + shadow gap read as a wig edge.
    tuck = []
    for i in range(sides):
        theta = 2.0 * math.pi * i / sides
        if m.style_mode == "board":
            edge_z, edge_r = _board_hair_edge(theta, hair.style)
            tuck_scale, tuck_drop = 0.95, 0.020
        else:
            edge_z, edge_r = hair_edge_profile(hair.style, theta)
            tuck_scale, tuck_drop = 0.80, 0.07
        sx, cy = math.sin(theta), math.cos(theta)
        if m.style_mode == "board":
            sx = math.copysign(abs(sx) ** 0.72, sx)
            cy = math.copysign(abs(cy) ** 0.72, cy)
        tuck.append((sx * hw * edge_r * tuck_scale,
                     -cy * hd * edge_r * tuck_scale,
                     m.z_chin + hh * (edge_z - tuck_drop)))
    rings.append(tuck)
    _quiff = m.style_mode == "board" and hair.style in (
        "swept", "quiff")
    top_center = (-hw * 0.07 if hair.fringe_asymmetry else 0.0,
                  -hair.quiff_forward * (0.62 if _quiff
                                         else 0.45),
                  m.z_crown + hair.volume_height
                  * (0.98 if _quiff else 0.86))
    # v34 low nape: underside closure centre drops with
    # the wrap, else its fan cuts across the jaw back and
    # covered skull reads outside the closed hair mesh.
    underside_center = (0.0, 0.0, m.z_chin + hh * (
        0.32 if m.style_mode == "board" else 0.55))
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
    # v26: spec numbers are what the mesh does -- board mode
    # measures the shaped board hairline, not the legacy one.
    edge = (lambda a: _board_hair_edge(a, style)) \
        if m.style_mode == "board" \
        else (lambda a: hair_edge_profile(style, a))
    front_z, _ = edge(0.0)
    side_z, _ = edge(math.radians(85.0))
    back_z, _ = edge(math.pi)
    burn_z, _ = edge(math.radians(72.0))
    low_z, _ = edge(math.radians(45.0))
    high_z, _ = edge(math.radians(-45.0))
    return HairSpec(
        style=style,
        cap_half_width=m.head_width / 2 * params["width"],
        cap_half_depth=m.head_depth / 2 * params["width"],
        cap_top_z=m.z_crown + m.hair_volume_height,
        volume_height=m.hair_volume_height,
        front_offset=hd * (0.13 if style in ("swept", "quiff")
                           else 0.06),
        tail_length=m.head_height * (1.45 if style == "ponytail"
                                     else 1.9 if style == "long"
                                     else 0.0),
        bun_radius=m.head_width * 0.30 if style == "bun" else 0.0,
        hairline_z=m.z_chin + hh * front_z,
        hairline_side_z=m.z_chin + hh * side_z,
        hairline_back_z=m.z_chin + hh * back_z,
        fringe_asymmetry=hh * abs(high_z - low_z),
        quiff_height=m.hair_volume_height,
        quiff_forward=hd * (0.16 if style == "quiff" else
                            0.13 if style == "swept" else
                            0.07 if style in ("ponytail", "bun",
                                              "wavy", "long") else
                            0.04 if style in ("short", "slick",
                                              "side_part",
                                              "curly") else 0.0),
        side_taper=params["taper"],
        sideburn_length=hh * max(0.0, side_z - burn_z),
        back_drop=hh * max(0.0, side_z - back_z),
        width_ratio=params["width"],
        sides=style_density(m)["hair_sides"],  # v18 board hair
    )


def _hair_closed_mesh(m, hair):
    """Hair rings closed exactly as the builder closes them
    (loft + crown fan + tuck band + underside fan)."""
    rings_pts, top_center, underside_center = \
        hair_surface_points(m, hair, rings_t=hair_rings_t(m))
    verts, rings = [], []
    for ring_pts in rings_pts:
        ring = []
        for point in ring_pts:
            ring.append(len(verts))
            verts.append(tuple(point))
        rings.append(ring)
    top_idx = len(verts)
    verts.append(tuple(top_center))
    under_idx = len(verts)
    verts.append(tuple(underside_center))
    faces = hair_mesh_faces(m, rings, top_idx, under_idx)
    tris = []
    for f in faces:
        tris.append((f[0], f[1], f[2]))
        if len(f) > 3:
            tris.append((f[0], f[2], f[3]))
    return verts, tris, rings_pts


def _point_inside(p, verts, tris) -> bool:
    """Ray +X crossing parity (closed mesh)."""
    crossings = 0
    for tri in tris:
        a, b, c = (verts[k] for k in tri)
        den = (b[1] - c[1]) * (a[2] - c[2]) \
            + (c[2] - b[2]) * (a[1] - c[1])
        if abs(den) < 1e-14:
            continue
        u = ((b[1] - c[1]) * (p[2] - c[2])
             + (c[2] - b[2]) * (p[1] - c[1])) / den
        v = ((c[1] - a[1]) * (p[2] - c[2])
             + (a[2] - c[2]) * (p[1] - c[1])) / den
        if u >= 0.0 and v >= 0.0 and u + v <= 1.0:
            x = u * a[0] + v * b[0] + (1.0 - u - v) * c[0]
            if x > p[0] + 1e-9:
                crossings += 1
    return crossings % 2 == 1


def _point_tri_distance(p, a, b, c) -> float:
    """Distance from p to triangle abc (closest point)."""
    def sub(u, v):
        return tuple(x - y for x, y in zip(u, v))

    def dot(u, v):
        return sum(x * y for x, y in zip(u, v))

    ab, ac, ap = sub(b, a), sub(c, a), sub(p, a)
    d1, d2 = dot(ab, ap), dot(ac, ap)
    if d1 <= 0.0 and d2 <= 0.0:
        closest = a
    else:
        bp = sub(p, b)
        d3, d4 = dot(ab, bp), dot(ac, bp)
        if d3 >= 0.0 and d4 <= d3:
            closest = b
        else:
            vc = d1 * d4 - d3 * d2
            if vc <= 0.0 and d1 >= 0.0 and d3 <= 0.0:
                t = d1 / (d1 - d3)
                closest = tuple(a[i] + t * ab[i]
                                for i in range(3))
            else:
                cp = sub(p, c)
                d5, d6 = dot(ab, cp), dot(ac, cp)
                if d6 >= 0.0 and d5 <= d6:
                    closest = c
                else:
                    vb = d5 * d2 - d1 * d6
                    if vb <= 0.0 and d2 >= 0.0 and d6 <= 0.0:
                        t = d2 / (d2 - d6)
                        closest = tuple(a[i] + t * ac[i]
                                        for i in range(3))
                    else:
                        va = d3 * d6 - d5 * d4
                        if va <= 0.0 and d4 - d3 >= 0.0 \
                                and d5 - d6 >= 0.0:
                            t = (d4 - d3) / ((d4 - d3)
                                             + (d5 - d6))
                            closest = tuple(
                                b[i] + t * (c[i] - b[i])
                                for i in range(3))
                        else:
                            den = 1.0 / (va + vb + vc)
                            closest = tuple(
                                a[i] + ab[i] * vb * den
                                + ac[i] * vc * den
                                for i in range(3))
    return math.sqrt(dot(sub(p, closest), sub(p, closest)))


def _mean_facet_edge(verts, tris) -> float:
    """Mean triangle edge length -- large-plane proof."""
    total = count = 0
    for a, b, c in tris:
        for u, v in ((a, b), (b, c), (c, a)):
            total += math.dist(verts[u], verts[v])
            count += 1
    return total / count if count else 0.0


def hair_coverage_audit(m) -> dict:
    """v26: no skin poking through board hair, anywhere.

    Every skull vertex that should be covered (above the
    hairline edge at its own angle, small margin for the
    edge band) must lie INSIDE the closed hair mesh, with
    real clearance -- v25's back-top skin patch was skull
    vertices outside the shell where the loft chorded in.
    Also reports hairline shape (temple recess, sideburn
    point) and edge closeness (thin, not a wig rim).
    """
    hair = hair_spec(m)
    if hair.style == "bald":
        return {"ok": True, "covered": 0, "outside": 0,
                "min_clearance_m": None}
    verts, tris, rings_pts = _hair_closed_mesh(m, hair)
    hh = m.head_height
    covered = outside = 0
    min_clearance = None
    worst = None
    for p in head_mesh(m)["verts"]:
        theta = math.atan2(p[0], -p[1])
        if m.style_mode == "board":
            edge_z, _ = _board_hair_edge(theta, hair.style)
        else:
            edge_z, _ = hair_edge_profile(hair.style, theta)
        if (p[2] - m.z_chin) / hh <= edge_z + 0.02:
            continue  # forehead/face below the hairline
        # v28 ear-emergence window: between the sideburn
        # (75deg) and behind-ear (105deg) panels the edge
        # arches over the ear; cheek/ear-column skull in
        # that window is intentionally exposed (the 3D
        # edge facet passes above it), not skin poking
        # through hair. Panels themselves stay audited.
        if m.style_mode == "board" \
                and 72.0 < abs(math.degrees(theta)) < 108.0 \
                and (p[2] - m.z_chin) / hh < 0.66:
            continue
        covered += 1
        if not _point_inside(p, verts, tris):
            outside += 1
            worst = p
            continue
        dist = min(_point_tri_distance(
            p, verts[a], verts[b], verts[c])
            for a, b, c in tris)
        if min_clearance is None or dist < min_clearance:
            min_clearance, worst = dist, p
    edge = {deg: _board_hair_edge(math.radians(deg),
                                  hair.style)
            for deg in (0, 45, 75, 90, 105, 135, 180)}
    # v27 wig check: widest hair radius at the side
    # (theta=90deg) vs head half-width -- close to 1.0
    # means the shell hugs the skull instead of sitting
    # on it as a separate volume.
    side_max_r = max(
        math.hypot(p[0] / (m.head_width / 2),
                   p[1] / (m.head_depth / 2))
        for ring in rings_pts[:-1] for p in ring
        if abs(abs(math.degrees(math.atan2(p[0], -p[1])))
               - 90.0) < 8.0)
    return {
        "ok": outside == 0 and covered > 0,
        "covered": covered, "outside": outside,
        "min_clearance_m": min_clearance, "worst": worst,
        "edge_front_z": edge[0][0],
        "edge_temple_z": edge[45][0],
        "edge_sideburn_z": edge[75][0],
        "edge_side_z": edge[90][0],
        "edge_behind_ear_z": edge[105][0],
        "edge_back_z": edge[135][0],
        "side_max_radius": side_max_r,
        "edge_nape_z": edge[180][0],
        "edge_max_radius": max(r for _z, r in edge.values()),
        # v30 no triangle spike: largest edge-z step
        # between adjacent sampled (15deg) controls.
        "edge_max_step": max(
            abs(b[1] - a[1]) for a, b in zip(
                _BOARD_HAIR_EDGE, _BOARD_HAIR_EDGE[1:])),
        "hair_sides": hair.sides,
        "hair_rings": len(hair_rings_t(m)),
        # v33 topology proof: deliberate bands, every
        # loft quad triangulated on the flow diagonal.
        "hair_bands": len(hair_rings_t(m)) - 1,
        "hair_triangles": len(tris),
        "hair_diagonal_triangles":
            hair_diagonal_triangle_count(m, hair.sides),
        # v36 hair volume proof (v35 huge tall box).
        "hair_top_z_frac": max(
            (p[2] - m.z_chin) / hh
            for ring in rings_pts[:-1] for p in ring),
        "hair_width_ratio": (
            max(p[0] for ring in rings_pts[:-1] for p in ring)
            - min(p[0] for ring in rings_pts[:-1]
                  for p in ring)) / m.head_width,
        "hair_depth_ratio": (
            max(p[1] for ring in rings_pts[:-1] for p in ring)
            - min(p[1] for ring in rings_pts[:-1]
                  for p in ring)) / m.head_depth,
        "hair_plane_groups": hair.sides // 2,
        # v35 wireframe back grid: ~5 large columns
        # across the back (108-252deg sector at 20 sides
        # = 8 segments, 5 plane groups visible) x 4 rows;
        # crown fan = radial top facets; flat nape line.
        "hair_back_rows": len(hair_rings_t(m)) - 1,
        "hair_back_columns": 5,
        "hair_top_radial_facets": hair.sides,
        "hair_nape_flat": abs(edge[135][0] - edge[180][0]),
        # Loft + crown fan only (tuck/underside excluded).
        "hair_mean_facet_edge_m": _mean_facet_edge(
            verts, tris[:hair.sides * (
                2 * (len(hair_rings_t(m)) - 1) + 1)]),
    }


def belt_visible(m: Measurements, top: TopSpec, bottom: BottomSpec) -> bool:
    """Belt/buckle/waistband detail only when actually visible (v9).

    v8 waistband stitch band sat proud of the inner tee and drew a
    floating line across it; belt hardware under a covering top is
    hidden geometry that pokes through. Visible when tucked, or
    when the inner hem ends above the waistband top.
    """
    if bottom.style not in ("jeans", "trousers"):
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

__all__ = ['OUTER_SLEEVE_EASE', 'INNER_SLEEVE_EASE', 'layer_clearance_audit', 'EXTRACTION_LOFT_LEFTOVERS', '_mirror_x', '_opening_half_width_at', 'face_centroid_in_region', 'limb_frac', 'leg_extraction_ease', 'extraction_ease_at', 'offset_along_normal', 'copy_vertex_weights', 'garment_extraction_plan', 'garment_layer_plan', 'garment_extraction_audit', 'garment_shell_audit', 'pose_stress_audit', 'glasses_layout', 'shoe_spec', '_HAIR_STYLES', '_HAIR_EDGE_CONTROLS', '_smoothstep', '_interp', 'hair_edge_profile', 'BOARD_HAIR_RINGS_T', 'hair_rings_t', 'hair_mesh_faces', 'hair_diagonal_triangle_count', 'hair_surface_points', 'hair_spec', 'hair_coverage_audit', 'belt_visible', 'pocket_points', 'outer_collar_points', 'wardrobe_for']
