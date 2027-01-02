"""Blender builder: executes plan.py step by step. Runs INSIDE Blender.

Usage (from repo root):
    blender --background --python character_factory/blender_build.py -- \
        --spec character_factory/example_spec.json --out build_output/hero
    blender --background --python character_factory/blender_build.py -- \
        --preset square_jawed_man --out build_output/square_jawed_man

Add --inspect-garments to also place unrigged copies of the top
garments at x=+1.2m and the bottom garments at x=-1.2m (same
height, INSPECT_Top_* / INSPECT_Bottom_*) so the shirt and pants
can be inspected alone next to the character. Default off: the
normal build is unchanged.

Design rules honoured here:
* Low-poly faceted style BY CONSTRUCTION (lofted elliptical rings,
  10-12 sides, flat shading) — no MakeHuman mesh, no decimation.
* Every dimension comes from measurements.py / wardrobe.py. This file
  contains shape *profiles* (e.g. head ring scale factors) but no body
  measurements of its own.
* Garments are reusable CLOTH (v12, Sebastian Lague RPG E06
  artist workflow via character_factory/cloth.py): select skin
  faces, Shift+D/P duplicate-separate, Alt+S fatten along
  normals, smooth vertices, flatten hem/waist/neck/cuff rings,
  extrude rim inward to bridge to the body, local ease at
  armpit/shoulder/front/back/crotch, inherited weights with
  retargeted brim weights, covered body shrunk by shape key
  and masked. No shoulder-yoke lumps, no box pockets. Small
  detail (collar/stitch/belt/hood) stays subordinate. Never a
  foreign mesh.
* Steps run in plan.PLAN order and print "STEP nn <id>" so the build
  log can be audited against the plan.

v4: head/face/hair reconstruction from Bruk's design board (see
REFERENCE.md G20-G27): plane-built head, inset eyes, expression
presets, hair as volume with styles, facial hair, accessories.
Expressions are construction-time (shape keys are a later phase).
v5 (G28-G35, Bruk's v4 screenshots; hands/fingers approved and
UNCHANGED): hair rebuilt as overlapping sculpted masses (quiff +
diagonal fringe + tapered sides + back), bolder face (bigger alert
eyes, thick angled brows, shorter/wider nose, wider fuller mouth,
stronger jaw/chin, tucked ears), crew-neck collar, straight hem
band, rounded sleeve cap. The grey diamond on the v4 palm was the
hand BONE display, not a material bug — Palm material is skin.
v6 (G36-G40, Bruk's v5 screenshots; face kept, hands LOCKED):
v5's overlapping hair masses read as a chunky helmet, so hair is
now ONE continuous lofted mesh from wardrobe.hair_surface_points
(angle-varying edge: diagonal fringe, temple recess, sideburn
dip, nape drop; crown forward/up at front), smaller (1.065x head
width, 0.16 HH volume). Collar skin ring fixed (7mm neckline,
collar-base ring, no torso top cap disc); hip skin fixed (shirt
hip ring, pants leg clears thigh skin).
v7 (G41-G48, Bruk: "the top and pants are not it"; hands LOCKED,
face kept): outfit system from the board — tee (short sleeves,
integrated crew collar, hip hem, optional tucked) under open
jacket/hoodie/cardigan panels with lapel/front band + cuff/hood;
jeans (waistband/belt/buckle/fly/pockets/taper/cuff), shorts,
A-line skirt; sneakers (contrasting sole, toe cap, ankle collar).
Hair back coverage fixed (skin patch through back of hair, G46).
v8 (G49+, Bruk: "now you have done the base increase the poly and
details, use the reference!"): detail_level low/medium/high drives
loft density (torso/garment 16->24/32 sides, head 16->32, limbs
10->20, hair 16->32 angles x 12 rings, panel grid, ring subdiv)
from measurements.DETAIL_DENSITY; smooth shading by angle
(WeightedNormal, ~38-50deg) instead of flat facets; modelled
micro-detail: nostrils/philtrum/eyelid crease/iris ring+pupil+
highlight/ear helix/collarbones, hair strand grooves following
hair_surface_points, jacket zipper/buttons/chest pocket/seams,
tee stitch rings, jeans orange stitch/belt loops/rivets, hoodie
drawstrings, cardigan buttons, skirt/shorts stitch, shoe laces/
eyelets/heel counter/tread/toe stitch, extra limb shaping rings.
Hand/finger SHAPE locked: nails skipped deliberately (surface
detail on locked shape risks reading as shape change; documented
in REFERENCE.md). Step 12 reports per-object poly counts.
v9 polish (G57+, v8 screenshot + board resent): DIAGNOSIS — v8
never built: a stray module-level _density(ctx) line crashed at
import, so Bruk opened the previous v7 .blend (flat facets). Line
removed + AST regression test. Shading policy: plain smooth +
Smooth-by-Angle op, NO WeightedNormal. Inner tee hem at belt
line above jacket hem, opening curves in at waist, lapels wider,
collar ends tucked to panel slope, waistband stitch/belt gated
by belt_visible(), pocket/fly stitch flush on the ellipse,
rolled jacket sleeves (board), stylized proportions option
(6.8 heads), hair fringe/volume/grooves up, face pushed angular.
v9.1 (Blender 5.1 traceback): step-02 collarbone _detail called
apply_rig before the step-05 armature existed -> KeyError.
apply_rig now QUEUES pre-rig objects (weights preserved) and
step 06 rigs the queue; step 12 fails on any unrigged mesh.
Also fixed latent _density(ctx)["limb_sides"] NameError (step 04) and hardened
Blender 5.x API calls (materials/shading) with fallbacks.
v9.2 (Bruk screenshots: skin patches through cardigan sleeves,
bare shoulders/detached pajama sleeves, clavicle sticks through
the collar, black nostril balls + philtrum "nosebleed", dirty
under-eye smudges, black hair-groove cords): sleeve loft now
built from wardrobe.sleeve_stations (radius = skin profile +
ease at every station, weights identical to the skin stations,
cuff floored over skin at its own fraction); torso garment
shoulder rings widened to the skin ratios; collarbone detail
objects, philtrum ridges and eyelid crease REMOVED; nostrils
small/flush/matte darkened-skin; eyelid slim skin-tone; grooves
thinner/half-sunk/derived hair colour. Hands LOCKED, untouched.
frame_0001 (boy close-up, red circles): shoulder/sleeve cloth
bleeding -- cap rim peaked, skin shoulder blades between collar
and sleeve in relaxed pose. Root cause: cap stations all weighted
0.8 upper-arm, so the cap rotated off the torso slope arms-down;
open medial rim cut through. Fix: torso-anchored shoulder yoke
(collar -> past joint, every top style/layer), cap weights
graduate chest -> arm, closed cap rim, overlap scaled with arm
radius, cap ease 12 -> 16mm, slope ring widened. Gait/hands/
timing untouched; Trinity render already scheduled, future only.
Split note: mesh helpers, steps 01-06, step 10 (hair)
and mobility builders live in build_parts.py (push-size
limit, behaviour identical) and are re-exported below;
this file keeps garments/shoes/materials/validate/save
and main(), and remains the Blender --python entry point.
"""


from __future__ import annotations

import json
import math
import os
import sys

# Make `from character_factory...` work when Blender runs this file by
# path: repo root is the parent of this file's package directory.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import bpy  # noqa: E402  (only available inside Blender)
from mathutils import Matrix, Vector  # noqa: E402

from character_factory.measurements import (detail_density,  # noqa: E402,F401
                                            measure,  # noqa: F401
                                            rig_queue_action,  # noqa: F401
                                            shading_policy,  # noqa: F401
                                            style_shading_policy)
from character_factory.inspect_garments import (  # noqa: E402
    inspect_garment_plan, inspect_modifier_kept, parse_build_args)
from character_factory.presets import compose_spec  # noqa: E402
from character_factory.library import (  # noqa: E402
    lighting_plan, material_preset_data, palette_colors)
from character_factory.mobility import (  # noqa: E402
    mobility_audit, mobility_plan)  # noqa: F401
from character_factory.cloth import (  # noqa: E402
    build_connected_cloth, cloth_audit, shrink_covered_points)
from character_factory.plan import PLAN, validate_plan  # noqa: E402
from character_factory.weights import (fill_unweighted,  # noqa: E402,F401
                                       ring_weights)
from character_factory.wardrobe import (  # noqa: E402
    CLOTH_THICKNESS, COLLAR_CLEARANCE, COLLAR_HEIGHT,
    FOREARM_PROFILE, MASK_KEEP_RING,  # noqa: F401
    NOSTRIL_PROJECTION_RATIO,  # noqa: F401
    NOSTRIL_WIDTH_RATIO, NOSTRIL_X_RATIO,  # noqa: F401
    SLEEVE_ENDS,
    UPPER_ARM_PROFILE, belt_visible,  # noqa: F401
    detail_features, glasses_layout, hair_surface_points,  # noqa: F401
    arm_skin_radius, leg_skin_radius, leg_stations,
    outer_collar_points,
    pocket_points,
    covered_skin_mask,
    garment_extraction_audit, garment_extraction_plan,
    garment_layer_plan,
    garment_shell_audit, layer_clearance_audit,
    pose_stress_audit,
    skin_torso_rings, skin_torso_stations,  # noqa: F401
    torso_skin_weights_at, wardrobe_for)  # noqa: F401

# Steps 01-06/10, mesh helpers and mobility builders, split
# into build_parts.py and re-exported here so this module's
# namespace (cf.STEP_FUNCTIONS, cf.apply_rig, ...) is unchanged.
from character_factory.build_parts import (  # noqa: E402,F401
    _accessory, _band, _build_cane, _build_wheelchair,
    _density, _detail, _face_front_y, _facial_hair, _frame,
    _hair_continuous, _hair_extras, _head_mesh, _mobility,
    _pose_bone,
    _prop, _solidify, _stitch_band, _strip, _subdivide,
    _torso_weights, _torus_yz, _tube_between,
    apply_rig, lerp_point, limb_sections, make_box,
    make_custom_mesh, make_ellipsoid, make_loft, mirror,
    plan_weights, step_01_measure, step_02_body,
    step_03_head_face, step_04_hands_feet, step_05_rig,
    step_06_skin_weights, step_10_hair, tapered_tube,
    uniform_weights, vertical_sections)

# Ring resolutions come from measurements.DETAIL_DENSITY (v8).
# v9 G57: a stray module-level _density(ctx) assignment here
# crashed the builder at import (ctx/_density undefined), so the
# v8 build never ran and the v7 .blend was inspected instead.

DEFAULT_COLORS = {
    "skin": "#c98e6a",
    # v7 outfit colours (G45/G47); legacy shirt/pants spec colours
    # are mapped onto top/bottom in step 11.
    "top": "#2e3138",
    "inner_top": "#e8e6e0",
    "bottom": "#33527e",
    "belt": "#4a3421",
    "shoes": "#f0ede6",
    "sole": "#c9c4ba",
    "trim": "#c98a3d",
    "hair": "#1f140d",  # v6 G37: darker, less grey wash
    "eyes": "#1a1a1a",
    "eye_white": "#f2ede6",
    "skin_shadow": "#b98a68",  # v9.2 lighter; derived from spec
                               # skin in step 11 when not set
    "nostril": "#6e4a36",      # v9.2 matte darkened skin (derived
                               # from spec skin in step 11)
    "lips": "#a85d5d",
    "glasses": "#1c1c22",
    "cap": "#35507a",
    # v8 detail colours: groove shadow, stitch thread, hardware.
    "hair_dark": "#170e08",  # v9.2 derived from spec hair colour
    "stitch": "#d98e3d",       # jeans orange stitching (board)
    "stitch_light": "#e8e2d4",
    "metal": "#b9bcc2",
    "pupil": "#0a0a0c",
    "highlight": "#ffffff",
    # Mobility props (wheelchair frame/seat, cane wood).
    "mobility_frame": "#3a3f46",
    "mobility_seat": "#1e2126",
    "cane_wood": "#6e4a2a",
    # v17 board clothing detail.
    "tie": "#5a2430",
    "plaid": "#7a2e2e",
    "plaid_dark": "#3a1e22",
}


def _skin_vertex_weights(obj):
    """Per-vertex {bone: weight} read from a rigged skin mesh.

    Defensive for Blender 5.1: group indices resolved through
    the object's vertex_groups, out-of-range groups skipped.
    Skin objects are rigged in step 06, before garments, so
    these are the actual weights the artist would transfer.
    """
    names = {}
    for group in getattr(obj, "vertex_groups", ()) or ():
        names[group.index] = group.name
    per_vertex = []
    for vertex in obj.data.vertices:
        weights = {}
        for entry in getattr(vertex, "groups", ()) or ():
            bone = names.get(entry.group)
            if bone is not None and entry.weight > 0:
                weights[bone] = float(entry.weight)
        per_vertex.append(weights)
    return per_vertex


def _skin_mesh_data(ctx, name):
    """World-space skin mesh for cloth.py duplicate-faces."""
    src = ctx["objects"].get(name)
    if src is None or getattr(src, "type", None) != "MESH":
        raise RuntimeError(f"cloth skin source {name} missing")
    matrix = src.matrix_world
    try:
        normal_matrix = matrix.to_3x3().inverted().transposed()
    except Exception:
        normal_matrix = matrix.to_3x3()
    vertices, normals = [], []
    for vertex in src.data.vertices:
        point = matrix @ vertex.co
        normal = normal_matrix @ vertex.normal
        if normal.length <= 1e-9:
            normal = Vector((point.x, point.y, 0.0))
        vertices.append(tuple(point))
        normals.append(tuple(normal))
    return {
        "vertices": vertices,
        "normals": normals,
        "faces": [tuple(poly.vertices)
                  for poly in src.data.polygons],
        "weights": _skin_vertex_weights(src),
    }


def _extract_connected_garment(ctx, layer):
    """Build ONE sewn cloth mesh for a garment layer (v13).

    cloth.build_connected_cloth duplicates the skin faces for
    every piece in the layer (torso + sleeves, panels +
    sleeves, pelvis + legs), welds shared skin verts, cuts the
    armhole/leghole openings, bridges torso loop -> limb ring
    with a quad strip, blends weights across the seam and
    smooths across it -- so the shirt Bruk inspects is one
    connected mesh, not a torso tube with separate arm tubes
    stuck through it. Here we only assign material, Solidify
    thickness, and rig it. Fails loudly on an empty selection
    or a missing seam loop -- no separate-tube fallback.
    """
    pieces = {name: _extraction_piece(ctx, name)
              for name in layer["pieces"]}
    skin_meshes = {}
    for piece in pieces.values():
        for source in piece["sources"]:
            if source["object"] not in skin_meshes:
                skin_meshes[source["object"]] = _skin_mesh_data(
                    ctx, source["object"])
    cloth = build_connected_cloth(
        layer, pieces, skin_meshes, ctx["m"])
    obj = make_custom_mesh(ctx, layer["name"],
                           cloth["vertices"], cloth["faces"])
    _solidify(obj)
    plan_weights(ctx, obj, cloth["weights"])
    apply_rig(ctx, obj)
    ctx["material_of"][obj.name] = layer["material"]
    stats = dict(cloth["stats"])
    # Back-compat keys for step-12 extraction gate/report.
    stats["faces"] = stats["source_faces"]
    stats["verts"] = stats["source_verts"]
    ctx.setdefault("extracted_garments", {})[layer["name"]] = stats
    seams = ", ".join(
        f"{seam['kind']}.{seam['side']} "
        f"{seam['torso_loop_verts']}->{seam['limb_loop_verts']} "
        f"bridge {seam['bridge_faces']}f"
        for seam in stats["seams"])
    print(f"    cloth {layer['name']}: ONE mesh, "
          f"{stats['components']} component, "
          f"{stats['source_faces']} skin faces duplicated, "
          f"seams [{seams}], rim {stats['rim_verts']} verts")
    return obj


def _garment_layer(ctx, name):
    """The garment_layer_plan layer for an object name."""
    if "layer_plan" not in ctx:
        ctx["layer_plan"] = {
            layer["name"]: layer
            for layer in garment_layer_plan(ctx["m"])}
    layer = ctx["layer_plan"].get(name)
    if layer is None:
        raise RuntimeError(f"no garment layer named {name}")
    return layer


def _extraction_piece(ctx, name):
    """The garment_extraction_plan piece for an object name."""
    if "extraction_plan" not in ctx:
        ctx["extraction_plan"] = {
            piece["name"]: piece
            for piece in garment_extraction_plan(ctx["m"])}
    piece = ctx["extraction_plan"].get(name)
    if piece is None:
        raise RuntimeError(f"no extraction piece named {name}")
    return piece


def _sleeve_stitch(ctx, side, sign, kind):
    """Cuff stitch ring detail on the sewn sleeve (v13).

    The sleeve body is part of the one-piece layer mesh
    (_extract_connected_garment: armhole cut + quad-strip
    bridge + seam smoothing); only this stitch ring remains a
    separate detail loft, sized on the extracted surface.
    """
    m = ctx["m"]
    if ctx["features"]["stitch_rows"]:
        # Stitch ring just above the sleeve hem/cuff (detail).
        sh = m.joint_shoulder if sign > 0 else mirror(m.joint_shoulder)
        el = m.joint_elbow if sign > 0 else mirror(m.joint_elbow)
        wr = m.joint_wrist if sign > 0 else mirror(m.joint_wrist)
        end_segment, end_frac = SLEEVE_ENDS[kind]
        if end_segment == "upper":
            end_pt = lerp_point(sh, el, end_frac)
            axis = (Vector(el) - Vector(sh)).normalized()
        else:
            end_pt = lerp_point(el, wr, end_frac)
            axis = (Vector(wr) - Vector(el)).normalized()
        # Stitch sits on the extracted sleeve surface (skin
        # radius at the cuff + sleeve ease), not the old loft
        # cuff radius -- a rolled-cuff radius would float.
        stitch_r = (arm_skin_radius(m, end_segment, end_frac)
                    + _extraction_piece(
                        ctx, f"Sleeve.{side}")["ease"] + 0.0015)
        stitch_pts = [(tuple(Vector(end_pt) - axis * 0.012),
                       stitch_r),
                      (tuple(Vector(end_pt) - axis * 0.008),
                       stitch_r)]
        stitch, stitch_rings = make_loft(
            ctx, f"SleeveStitch.{side}", limb_sections(stitch_pts),
            _density(ctx)["garment_sides"],
            cap_start=False, cap_end=False)
        _detail(ctx, stitch.name, stitch, "stitch_light",
                ring_weights(
                    stitch_rings,
                    [{(f"upper_arm.{side}"
                       if end_segment == "upper"
                       else f"forearm.{side}"): 1.0}] * 2,
                    len(stitch.data.vertices)))


def _lapel(ctx, outer, side, sign):
    """Slim jacket lapel detail on the sewn outer layer (v13).

    Panels + sleeves are one connected mesh (back-centre weld,
    armhole bridges); only the lapel remains a detail strip.
    Hoodie/cardigan front edge is the cloth rim itself.
    """
    m = ctx["m"]
    if outer.style not in ("jacket_tee", "suit", "open_shirt",
                           "flannel"):
        return
    start = 4
    verts, faces, rows = [], [], []
    for ring, opening in zip(outer.rings[start:],
                             outer.opening_half_widths[start:]):
        phi0 = math.asin(min(0.95, opening / ring.half_width))
        phi1 = phi0 + outer.lapel_width / ring.half_width
        row = []
        for phi, scale in ((phi0, 1.0), (phi1, 1.035)):
            row.append(len(verts))
            verts.append((sign * ring.half_width * math.sin(phi) * scale,
                          -ring.half_depth * math.cos(phi) * scale,
                          ring.z))
        rows.append(row)
    for r in range(len(rows) - 1):
        faces.append((rows[r][0], rows[r][1],
                      rows[r + 1][1], rows[r + 1][0]))
    label = "Lapel" if outer.style in ("jacket_tee", "suit") \
        else "ShirtCollar"
    strip = make_custom_mesh(ctx, f"{label}.{side}", verts, faces)
    _solidify(strip)
    per_vertex = [dict() for _ in verts]
    for ring, row in zip(outer.rings[start:], rows):
        for vi in row:
            per_vertex[vi] = _torso_weights(m, ring.z)
    plan_weights(ctx, strip, per_vertex)
    apply_rig(ctx, strip)
    ctx["material_of"][strip.name] = "top"


def _apply_covered_skin_mask(ctx):
    """Hide skin the garments cover (pro masking, v10).

    Artist covered-body handling, both halves: Mask modifier +
    covered_by_garment vertex group per skin object (one ring
    kept inside collar/cuff/hem edges) AND a ClothShrink shape
    key pulling covered skin inward under the cloth, so edge
    intersections disappear instead of poking through. Garment
    openings (collar, cuff, hem, skirt) still show real skin.

    CRITICAL (Bruk v10 screenshot, grey-cone forearms/shins):
    Blender's Mask SHOWS the vertex group by default and hides
    everything else. The group here is the COVERED skin, so
    invert_vertex_group MUST be True -- without it the mask
    keeps covered skin and hides exposed forearm/hand-side and
    shin/ankle skin, exactly backwards.
    """
    m = ctx["m"]
    spec = covered_skin_mask(m)
    if ctx.get("covered_skin_done"):
        return
    ctx["covered_skin_done"] = True
    ctx["masked_skin"] = {}
    ctx["cloth_shrink_verts"] = {}

    def frac_along(point, a, b):
        axis = Vector(b) - Vector(a)
        return ((Vector(point) - Vector(a)).dot(axis)
                / max(1e-9, axis.length_squared))

    def mask_object(name, covered):
        obj = ctx["objects"].get(name)
        if obj is None:
            return
        indices = [v.index for v in obj.data.vertices
                   if covered(tuple(v.co))]
        if not indices:
            return
        group = obj.vertex_groups.new(name="covered_by_garment")
        group.add(indices, 1.0, "REPLACE")
        # ClothShrink shape key (artist step): covered verts
        # pulled inward along normals; exposed verts unchanged.
        if obj.data.shape_keys is None:
            obj.shape_key_add(name="Basis")
        shrink_key = obj.shape_key_add(name="ClothShrink")
        points = [tuple(v.co) for v in obj.data.vertices]
        normals = [tuple(v.normal) for v in obj.data.vertices]
        for i, point in enumerate(shrink_covered_points(
                points, normals, indices)):
            shrink_key.data[i].co = Vector(point)
        shrink_key.value = 1.0
        ctx["cloth_shrink_verts"][name] = len(indices)
        mod = obj.modifiers.new(name="CoveredSkinMask", type="MASK")
        mod.vertex_group = group.name
        # Group = covered skin to HIDE; Mask shows the group
        # unless inverted (v10 grey-cone bug). Never remove.
        mod.invert_vertex_group = True
        ctx["masked_skin"][name] = len(indices)

    z_lo, z_hi = spec["torso_z"]
    mask_object("Torso", lambda pt: z_lo <= pt[2] <= z_hi)
    for side, sign in (("L", 1), ("R", -1)):
        sh = m.joint_shoulder if sign > 0 else mirror(m.joint_shoulder)
        el = m.joint_elbow if sign > 0 else mirror(m.joint_elbow)
        wr = m.joint_wrist if sign > 0 else mirror(m.joint_wrist)
        hip = m.joint_hip if sign > 0 else mirror(m.joint_hip)
        knee = m.joint_knee if sign > 0 else mirror(m.joint_knee)
        ankle = m.joint_ankle if sign > 0 else mirror(m.joint_ankle)
        arm, leg = spec["arm"], spec["leg"]
        if arm["upper_max_frac"] > 0:
            mask_object(f"UpperArm.{side}", lambda pt, a=sh, b=el:
                        frac_along(pt, a, b)
                        <= arm["upper_max_frac"])
        if arm["fore_max_frac"] > 0:
            mask_object(f"Forearm.{side}", lambda pt, a=el, b=wr:
                        frac_along(pt, a, b)
                        <= arm["fore_max_frac"])
        if leg["skirt_hem_z"] is not None:
            hem_z = leg["skirt_hem_z"]
            mask_object(f"Thigh.{side}",
                        lambda pt, z=hem_z: pt[2] >= z)
            mask_object(f"Shin.{side}",
                        lambda pt, z=hem_z: pt[2] >= z)
        else:
            if leg["thigh_max_frac"] > 0:
                mask_object(f"Thigh.{side}", lambda pt, a=hip, b=knee:
                            frac_along(pt, a, b)
                            <= leg["thigh_max_frac"])
            if leg["shin_max_frac"] > 0:
                mask_object(f"Shin.{side}", lambda pt, a=knee, b=ankle:
                            frac_along(pt, a, b)
                            <= leg["shin_max_frac"])
    print(f"    covered skin masked+shrunk: "
          f"{ctx['masked_skin']}")


def step_07_top(ctx):
    m, top = ctx["m"], ctx["wardrobe"].top
    tee = top.inner
    # Inner/only tee as ONE sewn mesh (v13): torso + sleeves
    # extracted from skin faces, armholes cut, sleeve cap rings
    # bridged to the torso cloth, seam smoothed. Under an
    # outer layer the tee keeps its own short inner sleeves.
    tee_material = "inner_top" if top.outer else "top"
    _extract_connected_garment(ctx, _garment_layer(ctx, "Tee"))
    # Collar band: detail loft over the extracted neckline rim
    # (no skin faces above the neckline to duplicate; an artist
    # models the ribbed band separately too).
    # Band sized to the EXTRACTED neckline rim (top skin ring
    # is neck_radius x 1.08), not the old oval loft collar --
    # a wider band would float around the neck with a gap.
    _band(ctx, "Collar", tee.neckline_z, COLLAR_HEIGHT,
          m.neck_radius * 1.08 + COLLAR_CLEARANCE,
          m.neck_radius * 1.08 + COLLAR_CLEARANCE,
          tee_material, bone="neck")
    if ctx["features"]["stitch_rows"] and not tee.tucked:
        for row in range(ctx["features"]["stitch_rows"]):
            _stitch_band(ctx, f"TeeHemStitch{row}",
                         tee.hem_z + 0.006 + row * 0.007,
                         tee.rings[0].half_width,
                         tee.rings[0].half_depth, "stitch_light")

    if top.outer is None:
        for side, sign in (("L", 1), ("R", -1)):
            _sleeve_stitch(ctx, side, sign, "short")
        print(f"    top_style=tee tucked={tee.tucked}")
        return

    outer = top.outer
    # Outer layer as ONE sewn mesh (v13): panels welded at the
    # back centre, sleeves bridged at both armholes.
    _extract_connected_garment(ctx, _garment_layer(ctx, "Outer"))
    for side, sign in (("L", 1), ("R", -1)):
        _lapel(ctx, outer, side, sign)
        kind = ("three_quarter" if outer.style == "cardigan"
                else outer.sleeve_style)  # v9 full/rolled
        _sleeve_stitch(ctx, side, sign, kind)

    # --- v8 outer detail: front-edge seam strips, zipper teeth
    # (jacket), buttons (cardigan), chest pocket, drawstrings.
    if ctx["features"]["stitch_rows"]:
        for side, sign in (("L", 1), ("R", -1)):
            edge_pts = []
            for ring, opening in zip(outer.rings,
                                     outer.opening_half_widths):
                phi = math.asin(min(0.95, opening / ring.half_width))
                edge_pts.append((
                    sign * (ring.half_width + 0.003) * math.sin(phi),
                    -(ring.half_depth + 0.003) * math.cos(phi),
                    ring.z))
            _strip(ctx, f"OuterSeam.{side}", edge_pts, 0.0018,
                   "stitch_light",
                   [_torso_weights(m, r.z) for r in outer.rings])
            if outer.style == "jacket_tee" and side == "L":
                # Zipper teeth: small metal boxes down the edge.
                teeth = ctx["features"]["zipper_teeth"]
                for i in range(teeth):
                    t = i / max(1, teeth - 1)
                    z = outer.hem_z + t * (m.z_chest - outer.hem_z)
                    ring = min(outer.rings,
                               key=lambda r: abs(r.z - z))
                    opening = outer.opening_half_widths[
                        list(outer.rings).index(ring)]
                    tooth = make_box(
                        ctx, f"ZipperTooth{i}",
                        (opening + 0.004,
                         -(ring.half_depth * 0.97), z),
                        (0.006, 0.004, 0.007))
                    _detail(ctx, tooth.name, tooth, "metal",
                            _torso_weights(m, z) and "chest")
                # Flat pocket suggestion: stitch outline only,
                # no protruding box on the cloth (v12).
                _strip(ctx, "ChestPocketStitch", [
                    (m.chest_width * 0.30 - 0.034,
                     -(m.chest_depth / 2 + 0.022), m.z_chest + 0.055),
                    (m.chest_width * 0.30 + 0.034,
                     -(m.chest_depth / 2 + 0.022), m.z_chest + 0.055)],
                    0.0016, "stitch_light", "chest")
            if outer.style == "cardigan":
                for i in range(4):
                    z = outer.hem_z + 0.05 + i * 0.085
                    ring = min(outer.rings,
                               key=lambda r: abs(r.z - z))
                    opening = outer.opening_half_widths[
                        list(outer.rings).index(ring)]
                    button = make_ellipsoid(
                        ctx, f"CardiganButton{i}.{side}",
                        (sign * (opening + 0.010),
                         -(ring.half_depth * 0.96), z),
                        (ctx["features"]["button_radius"], 0.003,
                         ctx["features"]["button_radius"]))
                    _detail(ctx, button.name, button, "trim",
                            "chest" if z > m.z_waist else "spine")
            if outer.style == "hoodie":
                # Drawstrings from neckline down the front edge.
                top_ring = outer.rings[-1]
                _strip(ctx, f"Drawstring.{side}", [
                    (sign * 0.028, -(m.neck_radius + 0.030),
                     m.z_neck_base - 0.005),
                    (sign * 0.034, -(m.chest_depth / 2 + 0.024),
                     m.z_chest + 0.01),
                    (sign * 0.038, -(m.chest_depth / 2 + 0.028),
                     m.z_chest - 0.085)], 0.0028, "stitch_light",
                    "chest")
                aglet = make_ellipsoid(
                    ctx, f"DrawstringAglet.{side}",
                    (sign * 0.038, -(m.chest_depth / 2 + 0.028),
                     m.z_chest - 0.082), (0.004, 0.004, 0.009))
                _detail(ctx, aglet.name, aglet, "metal", "chest")

    # v17 board clothing detail (detail lofts on the sewn
    # outer layer): shirt buttons + chest pocket, flannel
    # plaid strips, suit tie, puffer quilt bands + zipper.
    if outer.style in ("open_shirt", "flannel", "suit"):
        for i in range(5):
            z = outer.hem_z + 0.06 + i * (
                (m.z_chest - outer.hem_z) / 5)
            ring = min(outer.rings, key=lambda r: abs(r.z - z))
            opening = outer.opening_half_widths[
                list(outer.rings).index(ring)]
            for side, sign in (("L", 1), ("R", -1)):
                button = make_ellipsoid(
                    ctx, f"ShirtButton{i}.{side}",
                    (sign * (opening + 0.012),
                     -(ring.half_depth * 0.97), z),
                    (0.005, 0.003, 0.005))
                _detail(ctx, button.name, button, "trim",
                        "chest" if z > m.z_waist else "spine")
        # Chest pocket: flat stitch outline (board shirt).
        _strip(ctx, "ShirtPocketStitch", [
            (m.chest_width * 0.28 - 0.032,
             -(m.chest_depth / 2 + outer.ease + 0.002),
             m.z_chest + 0.045),
            (m.chest_width * 0.28 + 0.032,
             -(m.chest_depth / 2 + outer.ease + 0.002),
             m.z_chest + 0.045),
            (m.chest_width * 0.28 + 0.032,
             -(m.chest_depth / 2 + outer.ease),
             m.z_chest - 0.015),
            (m.chest_width * 0.28 - 0.032,
             -(m.chest_depth / 2 + outer.ease),
             m.z_chest - 0.015)],
            0.0016, "stitch_light", "chest")
    if outer.style == "flannel":
        # Plaid: raised vertical + horizontal strips following
        # the panel surface (approximation of woven check).
        for side, sign in (("L", 1), ("R", -1)):
            for j, x_frac in enumerate((0.45, 0.75)):
                pts = []
                for ring, opening in zip(
                        outer.rings, outer.opening_half_widths):
                    x = opening + (ring.half_width - opening) \
                        * x_frac
                    frac = min(0.97, x / ring.half_width)
                    y = -(ring.half_depth
                          * math.sqrt(max(0.0, 1 - frac * frac))
                          + 0.002)
                    pts.append((sign * x, y, ring.z))
                _strip(ctx, f"PlaidV{j}.{side}", pts, 0.004,
                       "plaid_dark",
                       [_torso_weights(m, r.z)
                        for r in outer.rings])
            for j in range(3):
                z = outer.hem_z + 0.09 + j * 0.14
                ring = min(outer.rings,
                           key=lambda r: abs(r.z - z))
                opening = outer.opening_half_widths[
                    list(outer.rings).index(ring)]
                _strip(ctx, f"PlaidH{j}.{side}", [
                    (sign * (opening + 0.01),
                     -(ring.half_depth * 0.98), z),
                    (sign * ring.half_width * 0.72,
                     -(ring.half_depth * 0.72), z),
                    (sign * ring.half_width * 0.98,
                     -(ring.half_depth * 0.18), z)],
                    0.004, "plaid", _torso_weights(m, z)
                    and "chest")
    if outer.style == "suit":
        # Tie: knot + tapered blade over the inner tee.
        knot = make_box(ctx, "TieKnot",
                        (0, -(m.neck_radius + 0.030),
                         m.z_neck_base - 0.018),
                        (0.032, 0.014, 0.040))
        _detail(ctx, "TieKnot", knot, "tie", "neck")
        blade, blade_rings = tapered_tube(ctx, "TieBlade", [
            ((0, -(m.chest_depth / 2 + 0.020), m.z_chest + 0.06),
             0.020, 0.005),
            ((0, -(m.chest_depth / 2 + 0.018), m.z_chest - 0.05),
             0.026, 0.005),
            ((0, -(m.waist_depth / 2 + 0.020), m.z_waist + 0.02),
             0.030, 0.005),
            ((0, -(m.waist_depth / 2 + 0.018), m.z_waist - 0.05),
             0.006, 0.004),
        ], Vector((1, 0, 0)), Vector((0, 1, 0)), sides=8)
        _detail(ctx, "TieBlade", blade, "tie",
                ring_weights(blade_rings,
                             [{"chest": 1.0}] * 2
                             + [{"spine": 1.0}] * 2,
                             len(blade.data.vertices)))
    if outer.style == "puffer":
        # Quilt bands: horizontal stitch rings over the loft
        # ease + centre zipper strip.
        for j in range(outer.quilt_rows):
            z = outer.hem_z + 0.07 + j * (
                (m.z_shoulder - outer.hem_z - 0.10)
                / max(1, outer.quilt_rows))
            ring = min(outer.rings, key=lambda r: abs(r.z - z))
            _stitch_band(ctx, f"PufferQuilt{j}", z,
                         ring.half_width, ring.half_depth,
                         "stitch_light")
        _strip(ctx, "PufferZipper", [
            (0, -(r.half_depth + 0.003), r.z)
            for r in outer.rings[1:-2]],
            0.004, "metal",
            [_torso_weights(m, r.z) for r in outer.rings[1:-2]])

    # Collar arc behind the neck (jacket/cardigan collar, hoodie
    # hood rim): tube from front-side around the back.
    # v9: ends tucked onto panel slope edge, slimmer tube — no
    # floating black chunks at the neck sides.
    collar_pts = outer_collar_points(m, outer)
    arc_pts = [(pt, 0.007 if i in (0, len(collar_pts) - 1) else 0.009,
                0.006 if i in (0, len(collar_pts) - 1) else 0.007)
               for i, pt in enumerate(collar_pts)]
    collar, collar_rings = tapered_tube(
        ctx, "OuterCollar", arc_pts, Vector((0, 0, 1)),
        Vector((0, 1, 0)), sides=8)
    plan_weights(ctx, collar, ring_weights(
        collar_rings, [{"chest": 0.5, "neck": 0.5}] * len(collar_rings),
        len(collar.data.vertices)))
    apply_rig(ctx, collar)
    ctx["material_of"]["OuterCollar"] = "top"

    if outer.style == "hoodie":
        # Small flat hood resting low behind neck/shoulders.
        hood = make_ellipsoid(
            ctx, "Hood",
            (0, m.head_depth * 0.42, m.z_neck_base - 0.040),
            (outer.hood_half_width, outer.hood_half_depth,
             outer.hood_height / 2))
        plan_weights(ctx, hood, uniform_weights(hood, "chest"))
        apply_rig(ctx, hood)
        ctx["material_of"]["Hood"] = "top"
        # Pocket welts: flat diagonal stitch strips on the
        # panels, never box pockets stuck onto cloth (v12).
        for side, sign in (("L", 1), ("R", -1)):
            x0 = outer.opening_half_widths[1] + 0.012
            _strip(ctx, f"PocketWelt.{side}", [
                (sign * x0, -(m.hip_depth / 2 + 0.020),
                 outer.pocket_z + outer.pocket_height * 0.35),
                (sign * (x0 + outer.pocket_width),
                 -(m.hip_depth / 2 + 0.016),
                 outer.pocket_z - outer.pocket_height * 0.20)],
                0.0022, "stitch_light", "hips")
    print(f"    top_style={top.style} tucked={tee.tucked} "
          f"sleeve_len={top.sleeve_length:.3f}")


def step_08_bottom(ctx):
    m, bottom = ctx["m"], ctx["wardrobe"].bottom

    if bottom.style == "skirt":
        # Skirt flare has no skin surface to duplicate: it
        # remains a measured loft (honest leftover, v11).
        rings = [(r.z, r.half_width, r.half_depth)
                 for r in reversed(bottom.skirt_rings)]
        obj, ring_idx = make_loft(ctx, "Skirt",
                                  vertical_sections(rings),
                                  _density(ctx)["garment_sides"], cap_start=False,
                                  cap_end=False)
        _solidify(obj)
        plan_weights(ctx, obj, ring_weights(
            ring_idx, [_torso_weights(m, r[0]) for r in rings],
            len(obj.data.vertices)))
        apply_rig(ctx, obj)
        ctx["material_of"]["Skirt"] = "bottom"
        _band(ctx, "Waistband", bottom.waistband_z,
              bottom.waistband_top_z - bottom.waistband_z,
              bottom.waist.half_width + 0.001,
              bottom.waist.half_depth + 0.001, "bottom")
        if ctx["features"]["stitch_rows"]:
            hem_ring = bottom.skirt_rings[-1]
            _stitch_band(ctx, "SkirtHemStitch", bottom.hem_z + 0.010,
                         hem_ring.half_width, hem_ring.half_depth)
            _stitch_band(ctx, "SkirtWaistStitch",
                         bottom.waistband_z + 0.004,
                         bottom.waist.half_width,
                         bottom.waist.half_depth)
        _apply_covered_skin_mask(ctx)
        print(f"    bottom_style=skirt length={m.skirt_length} "
              f"hem_z={bottom.hem_z:.3f}")
        return

    # Jeans/shorts as ONE sewn mesh (v13): pelvis + legs
    # extracted from skin faces, legholes cut in the pelvis
    # cloth, thigh cap rings bridged to it, knee junctions
    # bridged, seams smoothed. Waistband/belt/pockets below
    # are detail lofts on top of the one-piece pants.
    _extract_connected_garment(
        ctx, _garment_layer(ctx, "Bottom"))
    _band(ctx, "Waistband", bottom.waistband_z,
          bottom.waistband_top_z - bottom.waistband_z,
          bottom.waist.half_width + 0.001,
          bottom.waist.half_depth + 0.001, "bottom")

    if belt_visible(m, ctx["wardrobe"].top, bottom):  # v9
        # Belt/buckle only when visible (tucked top); under an
        # untucked tee/jacket they would poke through the fabric.
        _band(ctx, "Belt", bottom.belt_z, bottom.belt_height,
              bottom.belt_half_width, bottom.belt_half_depth, "belt")
        buckle = make_box(
            ctx, "BeltBuckle",
            (0, -(bottom.belt_half_depth + 0.004),
             bottom.belt_z + bottom.belt_height / 2),
            (bottom.buckle_width, 0.008, bottom.buckle_height))
        plan_weights(ctx, buckle, uniform_weights(buckle, "spine"))
        apply_rig(ctx, buckle)
        ctx["material_of"]["BeltBuckle"] = "trim"
    if bottom.style == "jeans":
        # Fly seam strip down the front centre, starting below
        # the top hem when untucked.
        fly_top_z = (bottom.waistband_top_z - 0.004 if m.tucked_top
                     else min(bottom.waistband_top_z - 0.004,
                              ctx["wardrobe"].top.hem_z + 0.01))
        fly, fly_rings = tapered_tube(ctx, "Fly", [
            ((0, -(bottom.waist.half_depth + 0.0012), fly_top_z),
             bottom.fly_width / 2, 0.0015),
            ((0, -(bottom.hip.half_depth + 0.0012), m.z_hip),
             bottom.fly_width / 2, 0.0015),
            ((0, -(bottom.crotch.half_depth + 0.0012),
              bottom.crotch_z + 0.02), bottom.fly_width / 2, 0.0015),
        ], Vector((1, 0, 0)), Vector((0, 1, 0)), sides=8)
        plan_weights(ctx, fly, ring_weights(
            fly_rings, [{"hips": 1.0}] * len(fly_rings),
            len(fly.data.vertices)))
        apply_rig(ctx, fly)
        ctx["material_of"]["Fly"] = "stitch"  # v9 flush seam
        # Front pocket arcs: stitch flush on the pelvis ellipse
        # (v9 pocket_points solves the ellipse; v8 sticks poked).
        for side, sign in (("L", 1), ("R", -1)):
            pts = pocket_points(m, bottom, sign)
            pocket, pocket_rings = tapered_tube(
                ctx, f"Pocket.{side}",
                [(pt, bottom.pocket_width / 2, 0.0015) for pt in pts],
                Vector((1, 0, 0)), Vector((0, 1, 0)), sides=8)
            plan_weights(ctx, pocket, ring_weights(
                pocket_rings, [{"hips": 1.0}] * len(pocket_rings),
                len(pocket.data.vertices)))
            apply_rig(ctx, pocket)
            ctx["material_of"][pocket.name] = "stitch"

    if ctx["features"]["stitch_rows"] and belt_visible(
            m, ctx["wardrobe"].top, bottom):
        # Waistband stitch + belt loops only when visible (v9:
        # the band poked through the tee as a floating line).
        for row in range(ctx["features"]["stitch_rows"]):
            _stitch_band(ctx, f"WaistbandStitch{row}",
                         bottom.waistband_z + 0.005 + row * 0.016,
                         bottom.waist.half_width,
                         bottom.waist.half_depth)
        loops = ctx["features"]["belt_loops"]
        for i in range(loops):
            a = 2 * math.pi * i / loops + 0.35
            loop = make_box(
                ctx, f"BeltLoop{i}",
                (math.sin(a) * (bottom.waist.half_width + 0.004),
                 -math.cos(a) * (bottom.waist.half_depth + 0.004),
                 bottom.waistband_z + 0.014), (0.016, 0.006, 0.034))
            _detail(ctx, loop.name, loop, "bottom", "spine")
        if bottom.style == "jeans":
            for side, sign in (("L", 1), ("R", -1)):
                for label, x, z in (
                        ("Top", bottom.pocket_x * 0.55,
                         bottom.pocket_top_z),
                        ("Bottom", bottom.pocket_x + 0.018,
                         bottom.pocket_top_z - bottom.pocket_length)):
                    rivet = make_ellipsoid(
                        ctx, f"PocketRivet{label}.{side}",
                        (sign * x, -(bottom.hip.half_depth * 0.92), z),
                        (ctx["features"]["rivet_radius"], 0.0025,
                         ctx["features"]["rivet_radius"]))
                    _detail(ctx, rivet.name, rivet, "metal", "hips")

    for side, sign in (("L", 1), ("R", -1)):
        # v18 S8 board trouser/jeans front crease plane: a raised
        # strip down the leg front so flat shading splits the leg
        # into front/side planes like the board trousers.
        if m.style_mode == "board" and bottom.style in (
                "trousers", "jeans"):
            bone_of = {"thigh": f"thigh.{side}",
                       "shin": f"shin.{side}", "hips": "hips"}
            crease_pts, crease_weights = [], []
            for st in leg_stations(m):
                pt = st["point"]
                if pt[2] < bottom.hem_z + 0.01:
                    continue
                crease_pts.append((
                    sign * pt[0],
                    pt[1] - st["skin_radius"] - 0.010, pt[2]))
                crease_weights.append(
                    {bone_of[k]: w
                     for k, w in st["weights"].items()})
            if len(crease_pts) >= 2:
                _strip(ctx, f"TrouserCrease.{side}", crease_pts,
                       0.0022, "bottom", crease_weights)
        # Leg stitch detail on the one-piece pants (v13); leg
        # cloth itself is sewn into the Bottom mesh above, with
        # KNEE_LEG_EASE at the knee so flexion cannot shear
        # cloth from skin (frame_0632).
        if ctx["features"]["stitch_rows"]:
            # Outseam stitch + hem stitch ring (detail lofts
            # sized from the leg stations, on the extracted leg).
            bone_of = {"thigh": f"thigh.{side}",
                       "shin": f"shin.{side}", "hips": "hips"}
            seam_pts, seam_weights = [], []
            for st in leg_stations(m):
                if bottom.style == "shorts" \
                        and st["segment"] != "thigh":
                    continue
                pt = st["point"]
                if pt[2] < bottom.hem_z:
                    continue
                seam_pts.append((
                    sign * (pt[0] + st["skin_radius"] + 0.009),
                    pt[1], pt[2]))
                seam_weights.append(
                    {bone_of[k]: w
                     for k, w in st["weights"].items()})
            if len(seam_pts) >= 2:
                _strip(ctx, f"OutseamStitch.{side}", seam_pts,
                       0.0016,
                       "stitch_light" if bottom.style == "trousers"
                       else "stitch", seam_weights)
            hip = m.joint_hip if sign > 0 else mirror(m.joint_hip)
            hem_pt = (hip[0], hip[1], bottom.hem_z)
            if bottom.style == "shorts":
                hem_frac = ((hip[2] - bottom.hem_z)
                            / max(1e-9, hip[2] - m.joint_knee[2]))
                hem_r = (leg_skin_radius(m, "thigh", hem_frac)
                         + 0.0085)
            else:
                hem_frac = 1.0 - (bottom.hem_z - m.z_ankle) / max(
                    1e-9, m.z_knee - m.z_ankle)
                hem_r = (leg_skin_radius(m, "shin", hem_frac)
                         + 0.0085)
            ring_pts = [(tuple(Vector(hem_pt)
                               + Vector((0, 0, 0.010))),
                         hem_r + 0.0015),
                        (tuple(Vector(hem_pt)
                               + Vector((0, 0, 0.014))),
                         hem_r + 0.0015)]
            hem_stitch, hs_rings = make_loft(
                ctx, f"BottomHemStitch.{side}",
                limb_sections(ring_pts),
                _density(ctx)["garment_sides"],
                cap_start=False, cap_end=False)
            _detail(ctx, hem_stitch.name, hem_stitch, "stitch",
                    ring_weights(
                        hs_rings,
                        [{(f"thigh.{side}"
                           if bottom.style == "shorts"
                           else f"shin.{side}"): 1.0}] * 2,
                        len(hem_stitch.data.vertices)))
    _apply_covered_skin_mask(ctx)
    print(f"    bottom_style={bottom.style} hem_z={bottom.hem_z:.3f}")


def step_09_shoes(ctx):
    m, shoe = ctx["m"], ctx["wardrobe"].shoes
    for side, sign in (("L", 1), ("R", -1)):
        ankle = m.joint_ankle if sign > 0 else mirror(m.joint_ankle)
        # Sneaker (G45): tapered upper heel->toe, contrasting sole,
        # toe-cap overlay, ankle collar band. Faces -Y.
        heel_y = shoe.length * 0.28
        toe_y = -shoe.length * 0.72
        u, v = Vector((1, 0, 0)), Vector((0, 0, 1))

        def section(y_frac, width_scale, height_scale, grow=0.0):
            y = heel_y + (toe_y - heel_y) * y_frac
            cz = shoe.sole_thickness + shoe.height * height_scale / 2
            return (Vector((ankle[0], y, cz)),
                    shoe.width / 2 * width_scale + grow,
                    shoe.height / 2 * height_scale + grow, u, v)

        upper, _ = make_loft(ctx, f"Shoe.{side}", [
            section(0.0, 0.82, 1.00),    # heel / ankle collar
            section(0.30, 1.00, 0.84),   # midfoot
            section(0.62, 0.96, 0.62),   # forefoot
            section(0.86, 0.80, 0.42),   # toe box taper
            section(1.0, 0.48, 0.24),    # toe tip
        ], _density(ctx)["garment_sides"])
        plan_weights(ctx, upper, uniform_weights(upper, f"foot.{side}"))
        apply_rig(ctx, upper)
        ctx["material_of"][upper.name] = "shoes"

        toe_frac = 1.0 - shoe.toe_cap_length / shoe.length
        toe, _ = make_loft(ctx, f"ToeCap.{side}", [
            section(toe_frac, 0.94, 0.58, grow=0.0025),
            section(0.86, 0.80, 0.42, grow=0.0025),
            section(1.0, 0.48, 0.24, grow=0.0025),
        ], _density(ctx)["garment_sides"])
        plan_weights(ctx, toe, uniform_weights(toe, f"foot.{side}"))
        apply_rig(ctx, toe)
        ctx["material_of"][toe.name] = "sole"

        sole_sections = []
        for frac, w_scale in ((0.0, 0.88), (0.35, 1.02),
                              (0.72, 0.96), (1.0, 0.58)):
            y = heel_y + (toe_y - heel_y) * frac
            sole_sections.append(
                (Vector((ankle[0], y, shoe.sole_thickness / 2)),
                 shoe.width / 2 * w_scale, shoe.sole_thickness / 2,
                 u, v))
        sole, _ = make_loft(ctx, f"Sole.{side}", sole_sections,
                            _density(ctx)["garment_sides"])
        plan_weights(ctx, sole, uniform_weights(sole, f"foot.{side}"))
        apply_rig(ctx, sole)
        ctx["material_of"][sole.name] = "sole"

        collar, collar_rings = make_loft(ctx, f"ShoeCollar.{side}", [
            (Vector((ankle[0], 0.012,
                     shoe.sole_thickness + shoe.height
                     - shoe.collar_height / 2)),
             shoe.collar_radius, shoe.collar_radius * 0.95,
             Vector((1, 0, 0)), Vector((0, 1, 0))),
            (Vector((ankle[0], 0.012,
                     shoe.sole_thickness + shoe.height
                     + shoe.collar_height / 2)),
             shoe.collar_radius, shoe.collar_radius * 0.95,
             Vector((1, 0, 0)), Vector((0, 1, 0))),
        ], _density(ctx)["garment_sides"],
            cap_start=False, cap_end=False)
        plan_weights(ctx, collar, ring_weights(
            collar_rings, [{f"foot.{side}": 0.6, f"shin.{side}": 0.4}] * 2,
            len(collar.data.vertices)))
        apply_rig(ctx, collar)
        ctx["material_of"][collar.name] = "trim"
        if ctx["features"]["lace_pairs"]:
            # Laces: cross strips over the tongue + eyelets (v8).
            pairs = ctx["features"]["lace_pairs"]
            for i in range(pairs):
                frac = 0.18 + 0.44 * i / max(1, pairs - 1)
                y = heel_y + (toe_y - heel_y) * frac
                z = (shoe.sole_thickness
                     + shoe.height * (0.92 - 0.38 * frac))
                half = shoe.width * (0.34 - 0.05 * frac)
                for flip in (1, -1):
                    lace = make_box(
                        ctx, f"Lace{i}{'A' if flip > 0 else 'B'}.{side}",
                        (ankle[0], y, z),
                        (half * 2, ctx["features"]["lace_width"],
                         0.0035),
                        axes=(Vector((1, flip * 0.35, -0.10)).normalized(),
                              Vector((-flip * 0.35, 1, 0)).normalized(),
                              Vector((0, 0, 1))))
                    _detail(ctx, lace.name, lace, "stitch_light",
                            f"foot.{side}")
                for esign in (1, -1):
                    eyelet = make_ellipsoid(
                        ctx, f"Eyelet{i}{'L' if esign > 0 else 'R'}.{side}",
                        (ankle[0] + esign * half, y, z - 0.002),
                        (0.0035, 0.0035, 0.002))
                    _detail(ctx, eyelet.name, eyelet, "metal",
                            f"foot.{side}")
            # Heel counter overlay + sole tread strip + toe stitch.
            heel, _ = make_loft(ctx, f"HeelCounter.{side}", [
                section(0.0, 0.84, 0.92, grow=0.0025),
                section(0.16, 0.98, 0.80, grow=0.0025),
            ], _density(ctx)["garment_sides"])
            _detail(ctx, heel.name, heel, "trim", f"foot.{side}")
            tread, _ = make_loft(ctx, f"SoleTread.{side}", [
                (Vector((ankle[0], heel_y, shoe.sole_thickness * 0.30)),
                 shoe.width * 0.46, shoe.sole_thickness * 0.30, u, v),
                (Vector((ankle[0], (heel_y + toe_y) / 2,
                         shoe.sole_thickness * 0.30)),
                 shoe.width * 0.52, shoe.sole_thickness * 0.30, u, v),
                (Vector((ankle[0], toe_y, shoe.sole_thickness * 0.30)),
                 shoe.width * 0.32, shoe.sole_thickness * 0.30, u, v),
            ], _density(ctx)["garment_sides"])
            _detail(ctx, tread.name, tread, "trim", f"foot.{side}")
            toe_y2 = heel_y + (toe_y - heel_y) * 0.68
            _strip(ctx, f"ToeStitch.{side}", [
                (ankle[0] - shoe.width * 0.36, toe_y2,
                 shoe.sole_thickness + shoe.height * 0.30),
                (ankle[0], toe_y2 - 0.012,
                 shoe.sole_thickness + shoe.height * 0.52),
                (ankle[0] + shoe.width * 0.36, toe_y2,
                 shoe.sole_thickness + shoe.height * 0.30)],
                0.0016, "stitch", f"foot.{side}")


def _hex_to_linear(hex_color: str):
    """'#rrggbb' sRGB -> linear RGB tuple for Principled BSDF."""
    h = hex_color.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
              for c in srgb]
    return (*linear, 1.0)


def _darken_hex(hex_color: str, factor: float) -> str:
    """'#rrggbb' scaled toward black (detail colour derivation)."""
    h = hex_color.lstrip("#")
    rgb = [max(0, min(255, round(int(h[i:i + 2], 16) * factor)))
           for i in (0, 2, 4)]
    return "#" + "".join(f"{c:02x}" for c in rgb)


def _set_bsdf_input(bsdf, names, value):
    """Set first existing Principled input; cosmetic, never crash.

    Blender renames inputs across versions (Subsurface ->
    Subsurface Weight in 4.0, Specular -> Specular IOR Level,
    Sheen -> Sheen Weight); try each known name defensively.
    """
    if bsdf is None:
        return False
    for name in names:
        try:
            if name in bsdf.inputs:
                bsdf.inputs[name].default_value = value
                return True
        except Exception:
            continue
    return False


def _principled_bsdf(mat):
    """Principled node by type (name varies by locale/version)."""
    try:
        if mat.node_tree is None:
            return None
        for node in mat.node_tree.nodes:
            if node.type == "BSDF_PRINCIPLED":
                return node
    except Exception:
        pass
    return None


def _add_studio_lighting(ctx):
    """Board Lighting Setup (Studio): lights + camera.

    Pure plan from library.lighting_plan (positions scaled by
    height, aimed at chest/face); here only Blender objects.
    Lights/camera are not meshes, so the step-12 rigged check
    ignores them; names recorded in ctx for the report.
    Default lighting_preset=none adds nothing (Trinity sets
    own their lighting).
    """
    plan = lighting_plan(ctx["m"])
    ctx["studio_lighting"] = {
        "preset": plan["preset"],
        "lights": [light["name"] for light in plan["lights"]],
        "camera": plan["camera"]["name"] if plan["camera"]
        else None}
    if not plan["lights"]:
        return
    if plan["world"]:
        world = bpy.data.worlds.new("StudioWorld")
        world.use_nodes = True
        bg = world.node_tree.nodes.get("Background")
        if bg is not None:
            bg.inputs[0].default_value = _hex_to_linear(
                plan["world"])
            bg.inputs[1].default_value = 0.55
        bpy.context.scene.world = world
    for light in plan["lights"]:
        data = bpy.data.lights.new(light["name"], light["kind"])
        data.energy = light["energy"]
        data.color = _hex_to_linear(light["color"])[:3]
        if hasattr(data, "shape"):
            data.shape = "RECTANGLE"
            data.size = light["size"]
            data.size_y = light["size"] * 0.75
        obj = bpy.data.objects.new(light["name"], data)
        obj.location = light["location"]
        direction = Vector(light["target"]) - obj.location
        obj.rotation_euler = direction.to_track_quat(
            "-Z", "Y").to_euler()
        ctx["collection"].objects.link(obj)
        ctx["objects"][light["name"]] = obj
        ctx["prop_objects"].add(light["name"])
    cam = plan["camera"]
    data = bpy.data.cameras.new(cam["name"])
    data.lens = cam["lens_mm"]
    obj = bpy.data.objects.new(cam["name"], data)
    obj.location = cam["location"]
    direction = Vector(cam["target"]) - obj.location
    obj.rotation_euler = direction.to_track_quat(
        "-Z", "Y").to_euler()
    ctx["collection"].objects.link(obj)
    ctx["objects"][cam["name"]] = obj
    ctx["prop_objects"].add(cam["name"])
    bpy.context.scene.camera = obj


def step_11_materials(ctx):
    colors = dict(DEFAULT_COLORS)
    # v17 palette under explicit spec colours (explicit wins).
    colors.update(palette_colors(ctx["m"].palette))
    spec_colors = dict(ctx["spec"].get("colors") or {})
    # v7 G47: legacy colour keys map onto the outfit system —
    # shirt -> top (outer layer or tee), pants -> bottom. Explicit
    # new keys always win.
    if "shirt" in spec_colors and "top" not in spec_colors:
        spec_colors["top"] = spec_colors["shirt"]
    if "pants" in spec_colors and "bottom" not in spec_colors:
        spec_colors["bottom"] = spec_colors["pants"]
    colors.update(spec_colors)
    # v9.2: detail colours derive from the character's own skin/
    # hair when the spec does not set them. Fixed defaults read
    # as dirt on light skin (skin_shadow smudges) and as black
    # cords on brown hair (hair_dark grooves).
    if "skin_shadow" not in spec_colors:
        colors["skin_shadow"] = _darken_hex(colors["skin"], 0.82)
    if "nostril" not in spec_colors:
        colors["nostril"] = _darken_hex(colors["skin"], 0.52)
    if "hair_dark" not in spec_colors:
        colors["hair_dark"] = _darken_hex(colors["hair"], 0.70)
    materials = {}
    for key, hex_color in colors.items():
        if key in ("shirt", "pants"):
            continue  # legacy aliases, already mapped above
        mat = bpy.data.materials.new(name=f"CF_{key}")
        try:
            mat.use_nodes = True  # deprecated/no-op in newer Blender
        except Exception:
            pass
        bsdf = _principled_bsdf(mat)
        _set_bsdf_input(bsdf, ("Base Color",), _hex_to_linear(hex_color))
        # v8 material detail: skin subsurface, fabric roughness
        # variation by garment, hair sheen, glossy eyes/metal.
        roughness = {"skin": 0.62, "skin_shadow": 0.68,
                     "lips": 0.45, "top": 0.82, "inner_top": 0.78,
                     "bottom": 0.88, "belt": 0.55, "shoes": 0.70,
                     "sole": 0.92, "trim": 0.60, "eyes": 0.12,
                     "eye_white": 0.18, "pupil": 0.10,
                     "highlight": 0.05, "metal": 0.32,
                     "glasses": 0.25, "cap": 0.85,
                     "stitch": 0.80, "stitch_light": 0.80,
                     "nostril": 0.90,  # matte inset, never glossy
                     "hair_dark": 0.95, "mobility_frame": 0.35,
                     "mobility_seat": 0.85,
                     "cane_wood": 0.55}.get(key, 0.85)
        _preset = material_preset_data(ctx["m"].material_preset)
        roughness = min(1.0, roughness
                        * _preset["roughness_scale"])
        _set_bsdf_input(bsdf, ("Roughness",), roughness)
        if _preset["metallic"] and key not in (
                "skin", "skin_shadow", "lips", "eye_white",
                "highlight", "nostril"):
            _set_bsdf_input(bsdf, ("Metallic",),
                            _preset["metallic"])
        _set_bsdf_input(bsdf, ("Sheen Weight", "Sheen"),
                        _preset["sheen"])
        _set_bsdf_input(
            bsdf, ("Specular IOR Level", "Specular"),
            _preset["specular"])
        if key in ("metal", "mobility_frame"):
            _set_bsdf_input(bsdf, ("Metallic",), 0.85)
        if key in ("skin", "skin_shadow", "lips"):
            # Preview polish (mother 53-55s): ear/hand glowed
            # RED backlit by the tall window. Cause: subsurface
            # weight 0.22 with Blender's default radius
            # (1.0, 0.2, 0.1) -- metre-scale red transmission
            # through thin parts. Skin-toned millimetre radius
            # + lower weight keeps the softness, kills the glow.
            _set_bsdf_input(
                bsdf, ("Subsurface Weight", "Subsurface"), 0.08)
            _set_bsdf_input(
                bsdf, ("Subsurface Radius",), (0.012, 0.006, 0.004))
            _set_bsdf_input(
                bsdf, ("Subsurface Scale",), 0.01)
        if key == "hair":
            # v6 G37: front hair facets washed grey in v5 shots —
            # matte, low specular so dark hair stays dark.
            # v8: sheen instead of flat matte (board hair has a
            # soft highlight band) but keep dark colour reading.
            # still_0001: brows (hair material) read grey/white
            # under the key -- sheen+specular washed the dark
            # colour out. Matte and dark now; colour itself was
            # already correct (#2a1a10 from the spec).
            _set_bsdf_input(bsdf, ("Roughness",), 0.90)
            _set_bsdf_input(
                bsdf, ("Specular IOR Level", "Specular"), 0.15)
            _set_bsdf_input(bsdf, ("Sheen Weight", "Sheen"), 0.08)
        # v18 S9 board materials: flat matte colour, no sheen/
        # specular/subsurface softening the facet values (eyes,
        # highlight and metal keep their read).
        if ctx["m"].style_mode == "board" and key not in (
                "eyes", "eye_white", "pupil", "highlight",
                "metal", "mobility_frame"):
            _set_bsdf_input(bsdf, ("Roughness",), 0.92)
            _set_bsdf_input(
                bsdf, ("Specular IOR Level", "Specular"), 0.0)
            _set_bsdf_input(bsdf, ("Sheen Weight", "Sheen"), 0.0)
            _set_bsdf_input(
                bsdf, ("Subsurface Weight", "Subsurface"), 0.0)
        # v2: Solid viewport shows diffuse/object colour, not the
        # Principled node — set both or inspection is all grey (G11).
        mat.diffuse_color = _hex_to_linear(hex_color)
        materials[key] = mat
    for obj_name, key in ctx["material_of"].items():
        obj = ctx["objects"].get(obj_name)
        if obj is None or not hasattr(obj.data, "materials"):
            continue
        try:
            obj.data.materials.clear()
            obj.data.materials.append(materials[key])
            obj.color = materials[key].diffuse_color
        except Exception:
            pass  # cosmetic; geometry/rig already built
    # v9 shading policy (G57): plain smooth polygons +
    # Smooth-by-Angle op (Blender 4.1+), NO WeightedNormal
    # (keep_sharp/FACE_AREA_WITH_ANGLE re-facets), clear custom
    # split normals. Defensive: any API difference falls back to
    # plain smooth, which still reads smooth like the board.
    policy = style_shading_policy(ctx["m"])
    m = ctx["m"]
    angle = (math.radians(policy["smooth_by_angle_deg"])
             if policy["smooth_by_angle_deg"] is not None else None)
    smoothed = 0
    for obj in ctx["objects"].values():
        if obj.type != "MESH":
            continue
        for mod in list(obj.modifiers):
            if mod.type == "WEIGHTED_NORMAL":
                obj.modifiers.remove(mod)
        if hasattr(obj.data, "free_normals_split"):
            try:
                obj.data.free_normals_split()
            except Exception:
                pass
        is_box = obj.name.startswith(
            ("ZipperTooth", "BeltBuckle", "BeltLoop"))
        # v22: board head/hair flat-shaded only; cloth/body
        # keep smooth-by-angle. Prefix match covers Hair*
        # extras/grooves.
        is_flat_obj = obj.name.startswith(
            tuple(policy.get("flat_objects", ()))) \
            if policy.get("flat_objects") else False
        for poly in obj.data.polygons:
            poly.use_smooth = policy["use_smooth"] and not (
                is_box and policy["box_flat"]) and not is_flat_obj
        if policy["flat"] or is_flat_obj:
            continue  # smooth-by-angle would re-smooth facets
        op = getattr(bpy.ops.object, "shade_smooth_by_angle", None)
        if op is None:
            continue  # Blender <4.1: plain smooth fallback
        try:
            bpy.ops.object.select_all(action="DESELECT")
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            op(angle=angle)
            smoothed += 1
        except Exception:
            pass  # plain smooth fallback
    _add_studio_lighting(ctx)
    if policy.get("board"):
        print(f"    materials applied to "
              f"{len(ctx['material_of'])} objects; "
              f"board smooth-by-angle "
              f"{policy['smooth_by_angle_deg']}deg "
              f"on {smoothed} meshes; head/hair FLAT facets")
    else:
        print(f"    materials applied to "
              f"{len(ctx['material_of'])} objects; "
              f"smooth-by-angle {policy['smooth_by_angle_deg']}deg "
              f"on {smoothed} meshes (no WeightedNormal)")


def step_12_validate(ctx):
    m, w = ctx["m"], ctx["wardrobe"]
    top, bottom = w.top, w.bottom
    head = ctx["objects"]["Head"]
    head_top = max((head.matrix_world @ v.co).z for v in head.data.vertices)
    height_error = abs(head_top - m.height_m)
    # Garment clearance proven from specs: every garment radius/ring
    # must exceed the body dimension it covers (v7 outfit, G41-45).
    tee_chest = max(top.inner.rings, key=lambda r: r.half_width)
    clearances = {
        "tee_chest": tee_chest.half_width - m.chest_width / 2,
        "tee_sleeve": top.inner.sleeve_radius_top - m.upper_arm_radius,
        "bottom_hip": bottom.hip.half_width - m.hip_width / 2,
        "bottom_front_coverage": (bottom.crotch.half_depth
                                  - m.pelvis_bottom_half_depth),
        "neckline_clearance": (top.inner.neckline_radius
                               - m.neck_radius),
        "collar_clearance": top.inner.collar_radius - m.neck_radius,
        "shoe_length": w.shoes.length - m.foot_length,
        "hair_cap": w.hair.cap_half_width - m.head_width / 2,
        "bottom_leg_over_thigh": bottom.thigh_radius
        - m.thigh_radius * 1.04,
    }
    if top.outer is not None:
        # Layer offset: outer panels measurably outside the tee.
        # OuterSpec.layer_offset is the measured panel-over-tee
        # ease difference baked into every panel ring.
        clearances["layer_offset"] = top.outer.layer_offset
        clearances["outer_sleeve_elbow"] = (
            top.outer.sleeve_radius_elbow - m.elbow_radius)
    if bottom.style in ("jeans", "trousers"):
        clearances["belt_over_waistband"] = (
            bottom.belt_half_width - bottom.waist.half_width)
        clearances["jeans_knee"] = bottom.knee_radius - m.knee_radius
        clearances["jeans_calf"] = bottom.calf_radius - m.shin_radius
    if top.inner.tucked:
        # Tucked tee hem inside waistband, belt visible above it.
        clearances["tucked_hem_inside"] = (
            bottom.waist.half_width - top.inner.rings[0].half_width)
    else:
        # Untucked hem overlaps waistband, outside bottom hip.
        clearances["hem_overlap"] = (bottom.waistband_top_z
                                     - top.inner.hem_z)
        # v9: with an outer layer the JACKET hem covers the hip;
        # inner tee hem is at the belt line (narrower than hip).
        hem_ring = (top.outer.rings[0] if top.outer
                    else top.inner.rings[0])
        clearances["hem_over_bottom_hip"] = (
            hem_ring.half_width - bottom.hip.half_width)
    report = {
        "objects": sorted(ctx["objects"]),
        "object_count": len(ctx["objects"]),
        "bone_count": ctx["bone_count"],
        "measured_height_m": m.height_m,
        "built_head_top_m": head_top,
        "height_error_m": height_error,
        "height_ok": height_error < 0.02,
        "garment_clearances_m": clearances,
        "clearance_ok": all(c > 0 for c in clearances.values()),
        "plan_steps_executed": [s.id for s in PLAN],
        "hair_style": m.hair_style,
        "facial_hair": m.facial_hair,
        "accessory": m.accessory,
        "expression": m.expression,
        # v17 board library selections.
        "face_type": m.face_type, "nose_type": m.nose_type,
        "brow_type": m.brow_type, "eye_type": m.eye_type,
        "body_type": m.body_type, "palette": m.palette,
        "material_preset": m.material_preset,
        "lighting_preset": m.lighting_preset,
        "studio_lighting": ctx.get("studio_lighting", {}),
        "eye_protrusion_m": m.eye_protrusion,
        "eye_inset_ok": m.eye_protrusion <= 0.004,
        "hair_volume_height_m": m.hair_volume_height,
        "fringe_asymmetry_m": w.hair.fringe_asymmetry,
        "quiff_forward_m": w.hair.quiff_forward,
        "hair_width_ratio": w.hair.width_ratio,
        "hair_objects": sorted(n for n in ctx["objects"]
                               if n.startswith("Hair")),
        # v7 outfit report (G41-G48).
        "top_style": m.top_style,
        "bottom_style": m.bottom_style,
        "tucked_top": m.tucked_top,
        "skirt_length": m.skirt_length,
        "top_sleeve_length_m": top.sleeve_length,
        "top_hem_z_m": top.hem_z,
        "bottom_hem_z_m": bottom.hem_z,
        "collar_height_m": top.inner.collar_z - top.inner.neckline_z,
        "neck_visible_m": m.z_chin - top.inner.collar_z,
        "collar_clearance_m": clearances["collar_clearance"],
        # v8 detail report: density + actual poly counts.
        "detail_level": m.detail_level,
        "style_mode": m.style_mode,
        # v9 polish report.
        "proportion_style": m.proportion_style,
        "head_units": m.head_units,
        "outer_sleeve": m.outer_sleeve,
        "belt_visible": belt_visible(m, top, bottom),
        # v10 garment shells: ease/clearance/weight identity,
        # covered-skin mask, pose stress clearances.
        "garment_shell": garment_shell_audit(m),
        "layer_clearance": layer_clearance_audit(m),
        # v11 true extraction: plan audit + actual duplicated
        # skin-face counts recorded by _extract_connected_garment.
        "garment_extraction": garment_extraction_audit(m),
        # v12 reusable cloth: artist steps + silhouette audit,
        # per-piece finishing stats, covered-body shrink verts.
        "cloth": cloth_audit(m),
        "cloth_shrink_verts": ctx.get("cloth_shrink_verts", {}),
        "extracted_garments": ctx.get("extracted_garments", {}),
        "pose_stress_clearance_m": pose_stress_audit(m),
        "masked_skin_verts": ctx.get("masked_skin", {}),
        "mobility": mobility_audit(m),
        "prop_objects": sorted(ctx.get("prop_objects", ())),
        "inner_hem_z_m": top.inner.hem_z,
        "outer_hem_z_m": top.outer.hem_z if top.outer else None,
        "hem_order_ok": (top.outer is None
                         or top.inner.hem_z > top.outer.hem_z),
        "shading_policy": style_shading_policy(m),
        "density": ctx["density"],
        "detail_features": ctx["features"],
        "poly_counts": {
            name: {"verts": len(obj.data.vertices),
                   "faces": len(obj.data.polygons)}
            for name, obj in sorted(ctx["objects"].items())
            if obj.type == "MESH"},
        "total_verts": sum(len(o.data.vertices)
                           for o in ctx["objects"].values()
                           if o.type == "MESH"),
        "total_faces": sum(len(o.data.polygons)
                           for o in ctx["objects"].values()
                           if o.type == "MESH"),
    }
    unrigged = sorted(
        name for name, obj in ctx["objects"].items()
        if obj.type == "MESH"
        and name not in ctx.get("prop_objects", ()) and not any(
            mod.type == "ARMATURE" and mod.object is ctx.get("armature")
            for mod in obj.modifiers))
    report["unrigged_objects"] = unrigged
    report["rigged_object_count"] = len(ctx.get("rigged_objects", ()))
    ctx["report"] = report
    print(f"    detail={m.detail_level} verts={report['total_verts']} "
          f"faces={report['total_faces']}")
    print(f"    height_error={height_error:.4f}m "
          f"clearance_ok={report['clearance_ok']} "
          f"bones={report['bone_count']} objects={report['object_count']}")
    if unrigged:
        raise RuntimeError(f"unrigged mesh objects: {unrigged}")
    shell = report["garment_shell"]
    mask_audit = shell["mask_audit"]
    # Mask boundaries stop one keep-ring inside every garment
    # edge, and exposed forearm/shin skin always remains
    # (v10 grey-cone regression gate; invert flag in builder).
    mask_ok = (
        all(abs(mask_audit[k] - MASK_KEEP_RING) < 0.002
            for k in ("arm_keep_ring_m", "leg_keep_ring_m",
                      "collar_keep_ring_m",
                      "crotch_keep_ring_m"))
        and mask_audit["exposed_forearm_m"] > 0
        and mask_audit["exposed_shin_m"] > 0)
    report["covered_skin_mask_ok"] = mask_ok
    extraction = report["garment_extraction"]
    extracted = report["extracted_garments"]
    # v13: extracted pieces are sewn into one mesh per layer;
    # every layer present, single connected component, seam
    # bridges built (armhole/leghole/elbow/knee).
    report["garment_extraction_ok"] = (
        extraction["weight_copy_diff"] == 0.0
        and set(extracted) == set(extraction["layer_names"])
        and all(info["faces"] > 0 and info["verts"] > 0
                and info.get("components") == 1
                and info.get("bridge_faces", 0) > 0
                for info in extracted.values()))
    # v12/v13 cloth gate: every layer smoothed + rim-bridged,
    # seam weights continuous, seam curvature reduced by seam
    # smoothing, covered body shrunk, no yoke/box pockets.
    report["cloth_ok"] = (
        bool(extracted)
        and all(info.get("rim_verts", 0) > 0
                and info.get("rim_faces", 0) > 0
                and info.get("smooth_iterations", 0) > 0
                and info.get("curvature_after", 1e9)
                <= info.get("curvature_before", 0.0) * 1.01
                and info.get("weight_step_max", 1e9) <= 0.30
                and info.get("surface_deviation_m", 1e9) <= 0.0015
                and info.get("armhole_boundary_loops", 1) == 0
                and info.get("max_bridge_edge_m", 1e9) <= 0.085
                and all(seam["bridge_faces"] > 0
                        and seam["seam_curvature_after"]
                        < seam["seam_curvature_before"]
                        for seam in info.get("seams", ()))
                for info in extracted.values())
        and bool(report["cloth_shrink_verts"])
        and not any("ShoulderYoke" in name
                    or name.startswith(("HoodiePocket",
                                        "ChestPocket"))
                    and not name.startswith("ChestPocketStitch")
                    for name in ctx["objects"]))
    report["garment_shell_ok"] = (
        shell["tee_shell_clearance_m"] > CLOTH_THICKNESS
        and shell["bottom_shell_clearance_m"] > CLOTH_THICKNESS
        and shell["sleeve_weight_diff"] == 0.0
        and shell["pants_weight_diff"] == 0.0
        and shell["torso_weight_diff"] == 0.0
        and all(v > 0 for v in
                report["pose_stress_clearance_m"].values())
        and mask_ok
        and bool(report["masked_skin_verts"]))
    if (not report["height_ok"] or not report["clearance_ok"]
            or not report["garment_shell_ok"]
            or not report["garment_extraction_ok"]
            or not report["cloth_ok"]
            or not report["layer_clearance"]["ok"]
            or not report["mobility"]["ok"]):
        raise RuntimeError(f"validation failed: {report}")


def _add_inspect_garments(ctx):
    """--inspect-garments: shirt right, pants left, for Bruk.

    Duplicates exactly what steps 07_top / 08_bottom built
    (tracked in ctx["inspect_sources"] by main), grouped in
    INSPECT_Top_Garments / INSPECT_Bottom_Garments collections,
    translated sideways at the SAME height. Copies are unrigged
    (no parent, no Armature/Mask modifier, no vertex groups, no
    animation) so posing the character never distorts them;
    Solidify and materials are preserved so what Bruk inspects
    is the real garment. Runs after step 12 validation, so the
    copies never enter the rig/coverage gates.
    """
    sources = ctx.get("inspect_sources", {})
    plan = inspect_garment_plan(sources.get("top", ()),
                                sources.get("bottom", ()))
    if not plan:
        raise RuntimeError(
            "--inspect-garments: no top/bottom objects tracked")
    collections = {}
    for entry in plan:
        coll_name = entry["collection"]
        if coll_name not in collections:
            coll = bpy.data.collections.new(coll_name)
            bpy.context.scene.collection.children.link(coll)
            collections[coll_name] = coll
        src = ctx["objects"][entry["source"]]
        copy = src.copy()
        if src.data is not None:
            # Own mesh copy: material slots ride along, and
            # editing/inspecting the copy cannot touch the worn
            # garment.
            copy.data = src.data.copy()
        copy.name = entry["name"]
        if copy.data is not None:
            copy.data.name = entry["name"]
        collections[coll_name].objects.link(copy)
        # Reset all pose/rig influence, keep shape modifiers
        # (Solidify cloth thickness stays visible).
        copy.parent = None
        copy.matrix_parent_inverse = Matrix.Identity(4)
        for mod in list(copy.modifiers):
            if not inspect_modifier_kept(mod.type):
                copy.modifiers.remove(mod)
        if hasattr(copy, "vertex_groups"):
            copy.vertex_groups.clear()
        if copy.animation_data is not None:
            copy.animation_data_clear()
        copy.hide_viewport = False
        copy.hide_render = False
        copy.matrix_world = (
            Matrix.Translation(Vector(entry["offset"]))
            @ src.matrix_world)
    ctx["report"]["inspect_garments"] = [
        {"source": e["source"], "name": e["name"],
         "group": e["group"], "offset_x_m": e["offset"][0]}
        for e in plan]
    top_n = sum(1 for e in plan if e["group"] == "top")
    print(f"    inspect garments: {top_n} top copies at "
          f"x={plan[0]['offset'][0]:+.1f}m, "
          f"{len(plan) - top_n} bottom copies at "
          f"x={plan[-1]['offset'][0]:+.1f}m")


def step_13_save(ctx):
    out = ctx["out_dir"]
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "measurements.json"), "w", encoding="utf-8") as f:
        json.dump({"measurements": ctx["m"].to_dict(),
                   "wardrobe": ctx["wardrobe"].to_dict()}, f, indent=2)
    with open(os.path.join(out, "build_report.json"), "w", encoding="utf-8") as f:
        json.dump(ctx["report"], f, indent=2)
    blend_path = os.path.join(out, "character.blend")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(blend_path))
    print(f"    saved {blend_path}")


STEP_FUNCTIONS = {
    "01_measure": step_01_measure,
    "02_body": step_02_body,
    "03_head_face": step_03_head_face,
    "04_hands_feet": step_04_hands_feet,
    "05_rig": step_05_rig,
    "06_skin_weights": step_06_skin_weights,
    "07_top": step_07_top,
    "08_bottom": step_08_bottom,
    "09_shoes": step_09_shoes,
    "10_hair": step_10_hair,
    "11_materials": step_11_materials,
    "12_validate": step_12_validate,
    "13_save": step_13_save,
}


def main(argv):
    args = parse_build_args(argv)

    problems = validate_plan()
    if problems:
        raise RuntimeError(f"build plan is invalid: {problems}")

    # Modular composition: --preset alone builds the preset;
    # --preset + --spec deep-merges the spec file over it as
    # overrides; --spec alone is the legacy full-spec path.
    overrides = {}
    if args.spec:
        with open(args.spec, encoding="utf-8") as f:
            overrides = json.load(f)
    if args.preset:
        spec = compose_spec(args.preset, overrides)
        print(f"PRESET {args.preset} -> spec {spec.get('name')!r}")
    else:
        spec = overrides

    # Clean scene (factory-startup recommended; this makes manual runs
    # in an open file explicit rather than silently merging).
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    collection = bpy.data.collections.new("Character")
    bpy.context.scene.collection.children.link(collection)

    ctx = {"spec": spec, "out_dir": args.out, "collection": collection,
           "objects": {}, "weight_plans": {}, "material_of": {},
           "pending_rig": [], "rigged_objects": set(),
           "inspect_sources": {"top": [], "bottom": []},
           "prop_objects": set()}
    for step in PLAN:
        print(f"STEP {step.id} {step.title}")
        before = set(ctx["objects"])
        STEP_FUNCTIONS[step.id](ctx)
        # Track exactly what the garment steps built, in build
        # order, for --inspect-garments (no-op cost when off).
        group = {"07_top": "top", "08_bottom": "bottom"}.get(step.id)
        if group:
            ctx["inspect_sources"][group].extend(
                name for name in ctx["objects"]
                if name not in before)
        if step.id == "12_validate" and args.inspect_garments:
            _add_inspect_garments(ctx)
    print("BUILD OK")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
