"""Blender builder: executes plan.py step by step. Runs INSIDE Blender.

Usage (from repo root):
    blender --background --python character_factory/blender_build.py -- \
        --spec character_factory/example_spec.json --out build_output/hero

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
* Garments are EXTRACTED from our own skin meshes (v11, the
  pro duplicate-faces workflow itself): skin faces selected by
  region, duplicated, offset along normals by named ease,
  Solidify thickness, skin vertex weights copied verbatim,
  covered skin masked. Detail pieces with no skin under them
  (collar/yoke/lapels/pockets/stitch/belt/hood/skirt) remain
  measured lofts. Never a foreign mesh.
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

from character_factory.measurements import (detail_density,  # noqa: E402
                                            measure, rig_queue_action,
                                            shading_policy)
from character_factory.inspect_garments import (  # noqa: E402
    inspect_garment_plan, inspect_modifier_kept, parse_build_args)
from character_factory.plan import PLAN, validate_plan  # noqa: E402
from character_factory.weights import (fill_unweighted,  # noqa: E402
                                       ring_weights)
from character_factory.wardrobe import (  # noqa: E402
    CLOTH_THICKNESS, COLLAR_CLEARANCE, COLLAR_HEIGHT,
    FOREARM_PROFILE, MASK_KEEP_RING,
    NOSTRIL_PROJECTION_RATIO,
    NOSTRIL_WIDTH_RATIO, NOSTRIL_X_RATIO,
    SHOULDER_YOKE_LAYER_OFFSET,
    SLEEVE_ENDS,
    UPPER_ARM_PROFILE, belt_visible,
    detail_features, glasses_layout, hair_surface_points,
    arm_skin_radius, leg_skin_radius, leg_stations,
    outer_collar_points,
    pocket_points, shoulder_yoke_stations,
    copy_vertex_weights, covered_skin_mask,
    extraction_ease_at, face_centroid_in_region,
    garment_extraction_audit, garment_extraction_plan,
    garment_shell_audit, offset_along_normal, pose_stress_audit,
    skin_torso_rings, skin_torso_stations,
    torso_skin_weights_at, wardrobe_for)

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
}


# ---------------------------------------------------------------------------
# Small mesh helpers (lofts and boxes from explicit dimensions)
# ---------------------------------------------------------------------------

def _density(ctx):
    """v8 density table for this build (set in step 01)."""
    return ctx.get("density") or detail_density("medium")


def _subdivide(points, weights, subdiv):
    """Insert interpolated rings between loft sections (v8).

    points: [(point, radius), ...] or [(z, hw, hd), ...] tuples of
    numbers; weights aligns with points. Shape unchanged — the
    extra rings only let smooth shading + joint shaping read
    (elbow/knee/calf/forearm refinement without moving landmarks).
    """
    if subdiv <= 1:
        return points, weights
    out_p, out_w = [], []
    for i in range(len(points) - 1):
        for k in range(subdiv):
            t = k / subdiv
            a, b = points[i], points[i + 1]
            if isinstance(a[0], (tuple, list)):
                pt = tuple(a[0][j] + (b[0][j] - a[0][j]) * t
                           for j in range(3))
                out_p.append((pt, a[1] + (b[1] - a[1]) * t))
            else:
                out_p.append(tuple(a[j] + (b[j] - a[j]) * t
                                   for j in range(len(a))))
            wa, wb = weights[i], weights[i + 1]
            merged = {}
            for bone in set(wa) | set(wb):
                merged[bone] = wa.get(bone, 0) * (1 - t) \
                    + wb.get(bone, 0) * t
            out_w.append({b: w for b, w in merged.items() if w > 0.01})
    out_p.append(points[-1])
    out_w.append(weights[-1])
    return out_p, out_w


def _detail(ctx, name, obj, material, bone_weights):
    """Register a micro-detail object: weights + rig + material."""
    if isinstance(bone_weights, str):
        bone_weights = uniform_weights(obj, bone_weights)
    plan_weights(ctx, obj, bone_weights)
    apply_rig(ctx, obj)
    ctx["material_of"][obj.name] = material
    return obj

def _solidify(obj):
    """Cloth thickness (pro Solidify step): one named constant."""
    mod = obj.modifiers.new(name="Solidify", type="SOLIDIFY")
    mod.thickness = CLOTH_THICKNESS
    return mod


def _frame(axis: Vector) -> tuple[Vector, Vector]:
    """Two unit vectors perpendicular to axis (ring plane basis)."""
    axis = axis.normalized()
    helper = Vector((0, 1, 0))
    if abs(axis.dot(helper)) > 0.9:
        helper = Vector((1, 0, 0))
    u = axis.cross(helper).normalized()
    v = axis.cross(u).normalized()
    return u, v


def make_loft(ctx, name, sections, sides, cap_start=True, cap_end=True):
    """Loft elliptical rings into a flat-shaded mesh object.

    sections: list of (center: Vector, radius_u, radius_v, u, v).
    Returns (object, ring_vertex_indices) so callers can assign
    per-ring skin weights.
    """
    verts, faces, rings = [], [], []
    for center, ru, rv, u, v in sections:
        ring = []
        for i in range(sides):
            a = 2 * math.pi * i / sides
            p = center + u * (math.cos(a) * ru) + v * (math.sin(a) * rv)
            ring.append(len(verts))
            verts.append(tuple(p))
        rings.append(ring)
    for r in range(len(rings) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((rings[r][i], rings[r][j],
                          rings[r + 1][j], rings[r + 1][i]))
    if cap_start:
        c = len(verts)
        verts.append(tuple(sections[0][0]))
        for i in range(sides):
            faces.append((c, rings[0][(i + 1) % sides], rings[0][i]))
    if cap_end:
        c = len(verts)
        verts.append(tuple(sections[-1][0]))
        for i in range(sides):
            faces.append((c, rings[-1][i], rings[-1][(i + 1) % sides]))

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = True  # v8: smooth by angle (step 11)
    obj = bpy.data.objects.new(name, mesh)
    ctx["collection"].objects.link(obj)
    ctx["objects"][name] = obj
    return obj, rings


def vertical_sections(rings):
    """(z, half_width, half_depth[, y]) tuples -> loft sections."""
    u, v = Vector((1, 0, 0)), Vector((0, 1, 0))
    out = []
    for ring in rings:
        z, hw, hd = ring[0], ring[1], ring[2]
        y = ring[3] if len(ring) > 3 else 0.0
        out.append((Vector((0, y, z)), hw, hd, u, v))
    return out


def limb_sections(points_radii):
    """[(point, radius), ...] along a limb -> loft sections."""
    sections = []
    pts = [Vector(p) for p, _ in points_radii]
    for i, (point, radius) in enumerate(points_radii):
        if i == 0:
            axis = pts[1] - pts[0]
        elif i == len(pts) - 1:
            axis = pts[-1] - pts[-2]
        else:
            axis = pts[i + 1] - pts[i - 1]
        u, v = _frame(axis)
        sections.append((Vector(point), radius, radius, u, v))
    return sections


def make_box(ctx, name, center, size, axes=None):
    """Axis-aligned (or basis-oriented) box mesh. size = full extents."""
    center = Vector(center)
    if axes is None:
        axes = (Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))
    half = [s / 2 for s in size]
    verts = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                p = (center + axes[0] * sx * half[0]
                     + axes[1] * sy * half[1] + axes[2] * sz * half[2])
                verts.append(tuple(p))
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
             (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = False
    obj = bpy.data.objects.new(name, mesh)
    ctx["collection"].objects.link(obj)
    ctx["objects"][name] = obj
    return obj


def make_ellipsoid(ctx, name, center, scale):
    d = _density(ctx)
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=d["ellipsoid_segments"],
        ring_count=d["ellipsoid_rings"], radius=1.0, location=center)
    obj = bpy.context.active_object
    if obj is None:
        raise RuntimeError("primitive_uv_sphere_add created no object")
    obj.name = name
    obj.scale = scale
    # v8: ellipsoid density follows detail level via segments set
    # by caller default; smooth shading like the board.
    # Move from scene collection into our character collection.
    for coll in list(obj.users_collection):
        coll.objects.unlink(obj)
    ctx["collection"].objects.link(obj)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    ctx["objects"][name] = obj
    return obj


def make_custom_mesh(ctx, name, verts, faces):
    """Mesh from explicit verts/faces; smooth by angle (v8)."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in verts], [], faces)
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    ctx["collection"].objects.link(obj)
    ctx["objects"][name] = obj
    return obj


def tapered_tube(ctx, name, centers_radii, u, v, sides=None):
    """Loft along arbitrary centres with elliptical radii (u, v axes).

    centers_radii: [(center, radius_u, radius_v), ...]. Used for
    brows, lips, moustache wings — features that follow a curve and
    taper, instead of floating boxes (v4 gaps G21/G23).
    """
    if sides is None:
        sides = _density(ctx)["tube_sides"]
    sections = [(Vector(c), ru, rv, u, v) for c, ru, rv in centers_radii]
    return make_loft(ctx, name, sections, sides)


def plan_weights(ctx, obj, per_vertex):
    """Record skin weights to apply in step 06 (or immediately)."""
    ctx["weight_plans"][obj.name] = per_vertex


# ring_weights lives in character_factory/weights.py (pure Python,
# unit-tested). It weights make_loft cap-centre vertices with their
# ring -- leaving them empty was the hand-spike bug in Bruk's
# still_0172: unweighted cap verts stay in the A-pose rest position
# while the posed hand moves, stretching cap triangles into spikes.


def uniform_weights(obj, bone):
    return [{bone: 1.0} for _ in obj.data.vertices]


def apply_rig(ctx, obj):
    """Rig obj now, or queue it if the step-05 armature is absent.

    v9.1: detail objects are created in steps 02-04, BEFORE the
    rig exists. Queueing preserves their weight plan (not popped)
    so step 06 rigs them with weights intact — no crash, and no
    silently unrigged detail objects (step 12 verifies).
    """
    pending = ctx.setdefault("pending_rig", [])
    rigged = ctx.setdefault("rigged_objects", set())
    action = rig_queue_action(
        has_armature=ctx.get("armature") is not None,
        already_pending=obj.name in pending,
        already_rigged=obj.name in rigged)
    if action in ("already_rigged", "already_queued"):
        return False
    if action == "queue":
        pending.append(obj.name)
        return False
    per_vertex = ctx["weight_plans"].pop(obj.name, None)
    if per_vertex:
        # Belt and braces (hand-spike fix): a vertex with no
        # weights never follows the armature and spikes back to
        # the rest pose under posing. Fill from nearest weighted
        # neighbour; ring_weights already covers loft caps, so
        # this should normally fill 0.
        filled = fill_unweighted(
            per_vertex, [tuple(v.co) for v in obj.data.vertices])
        if filled:
            print(f"    WARNING {obj.name}: {filled} unweighted "
                  "verts filled from nearest neighbour")
        groups = {}
        for vi, weights in enumerate(per_vertex):
            for bone, w in weights.items():
                if bone not in groups:
                    groups[bone] = obj.vertex_groups.new(name=bone)
                groups[bone].add([vi], w, "REPLACE")
    if not any(mod.type == "ARMATURE" for mod in obj.modifiers):
        mod = obj.modifiers.new(name="Armature", type="ARMATURE")
        mod.object = ctx["armature"]
    obj.parent = ctx["armature"]
    rigged.add(obj.name)
    if obj.name in pending:
        pending.remove(obj.name)
    return True


def mirror(point):
    return (-point[0], point[1], point[2])


def lerp_point(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


# ---------------------------------------------------------------------------
# Steps 01-13 (one function per plan step, in plan order)
# ---------------------------------------------------------------------------

def step_01_measure(ctx):
    ctx["m"] = measure(ctx["spec"])
    ctx["density"] = detail_density(ctx["m"].detail_level)
    ctx["features"] = detail_features(ctx["m"])
    ctx["wardrobe"] = wardrobe_for(ctx["m"])
    m = ctx["m"]
    print(f"    detail_level={m.detail_level} "
          f"torso_sides={ctx['density']['torso_sides']} "
          f"hair_grooves={ctx['features']['hair_grooves']}")
    print(f"    height={m.height_m:.3f}m head_units={m.head_units:.2f} "
          f"shoulder_w={m.shoulder_width:.3f} waist_w={m.waist_width:.3f}")


def step_02_body(ctx):
    m = ctx["m"]
    d = _density(ctx)
    # Torso rings (v2 trapezius slope, v3 pelvis, v7 top ring).
    # v8: interpolated extra rings (ring_subdiv) for smooth
    # shading; landmark rings/radii unchanged.
    rings = [(r.z, r.half_width, r.half_depth)
             for r in skin_torso_rings(m)]
    # v10: weights from the same skin stations garment shells
    # transfer from (wardrobe.SKIN_TORSO_WEIGHTS).
    weights = [st["weights"] for st in skin_torso_stations(m)]
    rings, weights = _subdivide(rings, weights, d["ring_subdiv"])
    obj, ring_idx = make_loft(ctx, "Torso", vertical_sections(rings),
                              d["torso_sides"], cap_end=False)
    plan_weights(ctx, obj, ring_weights(ring_idx, weights,
                                        len(obj.data.vertices)))
    ctx["material_of"]["Torso"] = "skin"

    # Neck with front/back shaping rings (v8): slight taper +
    # throat hollow (front depth < back via y shift in sections).
    neck_rings = [
        (m.z_neck_base - 0.02, m.neck_radius * 1.06,
         m.neck_radius * 1.02),
        ((m.z_neck_base + m.z_chin) / 2, m.neck_radius * 0.96,
         m.neck_radius * 0.98),
        (m.z_chin + 0.02, m.neck_radius * 0.92, m.neck_radius * 0.94),
    ]
    neck_weights = [{"neck": 1.0}, {"neck": 0.8, "head": 0.2},
                    {"neck": 0.5, "head": 0.5}]
    neck_rings, neck_weights = _subdivide(
        neck_rings, neck_weights, d["ring_subdiv"])
    obj, ring_idx = make_loft(ctx, "Neck", vertical_sections(neck_rings),
                              d["limb_sides"])
    plan_weights(ctx, obj, ring_weights(ring_idx, neck_weights,
                                        len(obj.data.vertices)))
    ctx["material_of"]["Neck"] = "skin"
    # v9.2: collarbone detail tubes REMOVED. They sat proud of
    # the chest at fixed y (neck_radius*1.55) with no relation to
    # the garment surface, so they poked through the tee/collar
    # and read as sticks laid on the chest in every screenshot.
    # (The clavicle BONES in step 05 are rig, not geometry.)
    for side, sign in (("L", 1), ("R", -1)):
        sh = m.joint_shoulder if sign > 0 else mirror(m.joint_shoulder)
        el = m.joint_elbow if sign > 0 else mirror(m.joint_elbow)
        wr = m.joint_wrist if sign > 0 else mirror(m.joint_wrist)
        hip = m.joint_hip if sign > 0 else mirror(m.joint_hip)
        knee = m.joint_knee if sign > 0 else mirror(m.joint_knee)
        ankle = m.joint_ankle if sign > 0 else mirror(m.joint_ankle)

        # Limb profiles with v8 shaping rings: deltoid/biceps/
        # elbow, forearm belly->wrist, thigh->knee, calf->ankle.
        # Radii at landmarks unchanged from v2/v3.
        # v9.2: arm stations/weights come from the wardrobe
        # profile the sleeve is built from, so skin and sleeve
        # match station-for-station (geometry unchanged).
        def _arm(profile, a, b):
            bones = {"upper": f"upper_arm.{side}",
                      "fore": f"forearm.{side}",
                      "clav": f"clavicle.{side}"}
            points = [(lerp_point(a, b, frac),
                       getattr(m, attr) * factor)
                      for frac, attr, factor, _w in profile]
            weights = [{bones[k]: w for k, w in station_w.items()}
                       for _f, _a, _k, station_w in profile]
            return points, weights

        # Leg stations/weights from the wardrobe profile the
        # pants are built from, so skin and pants match
        # station-for-station (frame_0632 knee holes: mismatched
        # fractions/weights + sparse pants chord sheared apart
        # under flexion). Landmark radii/weights unchanged; the
        # dense knee rings are interpolated, silhouette identical.
        def _leg(segment):
            bones = {"thigh": f"thigh.{side}",
                     "shin": f"shin.{side}", "hips": "hips"}
            sts = [st for st in leg_stations(m)
                   if st["segment"] == segment]
            points = [((sign * st["point"][0], st["point"][1],
                        st["point"][2]), st["skin_radius"])
                      for st in sts]
            weights = [{bones[k]: w
                        for k, w in st["weights"].items()}
                       for st in sts]
            return points, weights

        limbs = [
            (f"UpperArm.{side}", *_arm(UPPER_ARM_PROFILE, sh, el)),
            (f"Forearm.{side}", *_arm(FOREARM_PROFILE, el, wr)),
            (f"Thigh.{side}", *_leg("thigh")),
            (f"Shin.{side}", *_leg("shin")),
        ]
        for name, points, limb_weights in limbs:
            points, limb_weights = _subdivide(
                points, limb_weights, d["ring_subdiv"])
            obj, ring_idx = make_loft(ctx, name, limb_sections(points),
                                      d["limb_sides"])
            plan_weights(ctx, obj, ring_weights(
                ring_idx, limb_weights, len(obj.data.vertices)))
            ctx["material_of"][obj.name] = "skin"


def _head_mesh(ctx):
    """Head with real planes (v4 G20): shaped superellipse sections.

    Each level: (z fraction above chin, half-width, half-depth,
    front y-shift). Widths come from measured cheek/jaw/head dims;
    the superellipse exponent flattens the face front and sides so
    forehead/brow/cheek/jaw read as planes, not an ellipsoid.
    Front is -Y. Top vertex sits exactly at z_crown (validation).
    """
    m = ctx["m"]
    hw, hd, hh = m.head_width / 2, m.head_depth / 2, m.head_height
    levels = [
        # frac, half_w, half_d, y_shift (front planes pulled forward)
        # v5 G32: broader chin pushed forward (chin_projection),
        # jaw nearly cheek width, forehead narrower than cheekbones.
        (0.00, m.chin_half_width, hd * 0.56,
         -hd * 0.10 - m.chin_projection * 0.5),                  # chin
        (0.08, m.jaw_half_width * 0.90, hd * 0.70,
         -hd * 0.06 - m.chin_projection * 0.25),
        (0.16, m.jaw_half_width, hd * 0.80, 0.0),                # jaw angle
        (0.30, m.cheek_half_width * 0.96, hd * 0.89, -hd * 0.03),  # hollow
        (0.44, m.cheek_half_width, hd * 0.95, -hd * 0.05),       # cheekbone
        (0.53, hw * 0.98, hd * 0.96, -hd * 0.02),                # eye line
        (0.605, hw * 0.99, hd * 0.99, -hd * 0.07),               # brow ridge
        (0.74, hw * 0.96, hd * 1.00, -hd * 0.03),                # forehead
        (0.86, hw * 0.88, hd * 0.94, hd * 0.02),                 # skull
        (0.95, hw * 0.66, hd * 0.72, hd * 0.05),
        (1.00, hw * 0.18, hd * 0.22, hd * 0.06),                 # crown
    ]
    # v8: denser sides + interpolated levels (chin/jaw/cheek
    # refinement rings); level profile itself unchanged.
    d = _density(ctx)
    subdiv = d["head_subdiv"]
    if subdiv > 1:
        expanded = []
        for a, b in zip(levels, levels[1:]):
            for k in range(subdiv):
                t = k / subdiv
                expanded.append(tuple(a[i] + (b[i] - a[i]) * t
                                      for i in range(4)))
        expanded.append(levels[-1])
        levels = expanded
    sides = d["head_sides"]
    verts, faces, rings = [], [], []
    for frac, half_w, half_d, y_shift in levels:
        ring = []
        for i in range(sides):
            a = 2 * math.pi * i / sides
            sx, cy = math.sin(a), math.cos(a)   # cy=-1 is the face front
            # Superellipse: exponent <1 flattens front/side planes.
            x = math.copysign(abs(sx) ** 0.78, sx) * half_w
            y = math.copysign(abs(cy) ** 0.85, cy) * half_d + y_shift
            ring.append(len(verts))
            verts.append((x, y, m.z_chin + frac * hh))
        rings.append(ring)
    for r in range(len(rings) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((rings[r][i], rings[r][j],
                          rings[r + 1][j], rings[r + 1][i]))
    # Chin cap.
    c = len(verts)
    verts.append((0, -hd * 0.08 - m.chin_projection * 0.4,
                  m.z_chin - hh * 0.012))
    for i in range(sides):
        faces.append((c, rings[0][(i + 1) % sides], rings[0][i]))
    obj = make_custom_mesh(ctx, "Head", verts, faces)
    jaw_rings = max(2, len(rings) // 6)
    plan_weights(ctx, obj, ring_weights(
        rings, [{"head": 0.8, "jaw": 0.2}] * jaw_rings
        + [{"head": 1.0}] * (len(rings) - jaw_rings), len(verts)))
    ctx["material_of"]["Head"] = "skin"
    return obj


def _face_front_y(m, z_frac):
    """Approximate face-plane y at a head-height fraction (front -Y)."""
    # Matches _head_mesh depth profile at the feature heights.
    depth_scale = 0.80 + 0.20 * min(1.0, z_frac / 0.63)
    return -m.head_depth / 2 * depth_scale


def step_03_head_face(ctx):
    m = ctx["m"]
    _head_mesh(ctx)
    hh = m.head_height
    eye_front_y = _face_front_y(m, 0.53)
    brow_raise = m.brow_height_offset * hh

    for side, sign in (("L", 1), ("R", -1)):
        ex = sign * m.eye_center_x
        # --- Eye INSET + ANGULAR (G21/G29): almond prism set into
        # the face plane, pointed corners like the board; big iris
        # only eye_protrusion proud. v4 ellipsoid read small/droopy.
        ew, eh = m.eye_width / 2, m.eye_height / 2 * m.eyelid_openness
        almond = [(-1.0, 0.05), (-0.55, 0.78), (0.15, 1.0),
                  (1.0, 0.28), (0.55, -0.72), (-0.25, -1.0)]
        verts, faces = [], []
        for y in (eye_front_y - 0.001, eye_front_y + m.eye_inset_depth):
            for fx, fz in almond:
                verts.append((ex + sign * fx * ew, y, m.eye_z + fz * eh))
        n = len(almond)
        faces.append(tuple(range(n - 1, -1, -1)))
        faces.append(tuple(range(n, 2 * n)))
        for i in range(n):
            j = (i + 1) % n
            faces.append((i, j, n + j, n + i))
        white = make_custom_mesh(ctx, f"EyeWhite.{side}", verts, faces)
        plan_weights(ctx, white, uniform_weights(white, "head"))
        ctx["material_of"][white.name] = "eye_white"

        iris = make_ellipsoid(
            ctx, f"Iris.{side}",
            (ex, eye_front_y - m.eye_protrusion * 0.4, m.eye_z),
            (m.iris_width / 2, m.eye_protrusion * 1.6,
             m.iris_height / 2 * m.eyelid_openness))
        plan_weights(ctx, iris, uniform_weights(iris, "head"))
        ctx["material_of"][iris.name] = "eyes"
        if ctx["features"]["face_detail"]:
            # v8 eye detail: dark limbal ring behind iris edge,
            # pupil, catchlight — board eyes are glossy/modelled.
            ring = make_ellipsoid(
                ctx, f"IrisRing.{side}",
                (ex, eye_front_y - m.eye_protrusion * 0.2, m.eye_z),
                (m.iris_width * 0.56, m.eye_protrusion * 1.2,
                 m.iris_height * 0.56 * m.eyelid_openness))
            _detail(ctx, ring.name, ring, "pupil", "head")
            pupil = make_ellipsoid(
                ctx, f"Pupil.{side}",
                (ex, eye_front_y - m.eye_protrusion * 1.1, m.eye_z),
                (m.iris_width * 0.20, m.eye_protrusion * 0.9,
                 m.iris_height * 0.24 * m.eyelid_openness))
            _detail(ctx, pupil.name, pupil, "pupil", "head")
            hl = make_ellipsoid(
                ctx, f"EyeHighlight.{side}",
                (ex - sign * m.iris_width * 0.16,
                 eye_front_y - m.eye_protrusion * 1.8,
                 m.eye_z + m.iris_height * 0.22),
                (m.iris_width * 0.09, 0.0012, m.iris_height * 0.09))
            _detail(ctx, hl.name, hl, "highlight", "head")
            # v9.2: eyelid crease tube REMOVED -- with the thick
            # skin_shadow eyelid it read as dirty brown smudges
            # around the eyes in close-up.
        # Upper eyelid: thin line ABOVE the eye opening (v4 wedge
        # covered the eye and read half-closed in neutral, G29).
        # v9.2: slim, sunk, SKIN-tone lid line (was a thick
        # skin_shadow cord proud of the face -- the smudge).
        lid, lid_rings = tapered_tube(ctx, f"Eyelid.{side}", [
            ((ex - sign * ew * 0.88, eye_front_y + 0.004,
              m.eye_z + eh * 0.95), m.eye_height * 0.045, 0.0018),
            ((ex, eye_front_y + 0.002,
              m.eye_z + eh * 1.10), m.eye_height * 0.055, 0.002),
            ((ex + sign * ew * 0.88, eye_front_y + 0.005,
              m.eye_z + eh * 0.82), m.eye_height * 0.04, 0.0018),
        ], Vector((0, 0, 1)), Vector((0, 1, 0)))
        plan_weights(ctx, lid, ring_weights(
            lid_rings, [{"head": 1.0}] * len(lid_rings),
            len(lid.data.vertices)))
        ctx["material_of"][lid.name] = "skin"

        # --- Brow (G29): thick tapered wedge close above the eye,
        # resting slope (inner high, outer low) + expression angle.
        brow_y = _face_front_y(m, 0.605) - 0.002
        inner_dz = math.tan(math.radians(
            m.brow_angle_deg + m.brow_base_angle_deg)) * m.brow_width * 0.5
        brow, brow_rings = tapered_tube(ctx, f"Brow.{side}", [
            ((ex - sign * m.brow_width * 0.48, brow_y,
              m.brow_z + brow_raise + inner_dz),
             m.brow_thickness * 0.58, 0.007),
            ((ex - sign * m.brow_width * 0.10, brow_y - 0.002,
              m.brow_z + brow_raise + inner_dz * 0.35),
             m.brow_thickness * 0.56, 0.008),
            ((ex + sign * m.brow_width * 0.34, brow_y + 0.002,
              m.brow_z + brow_raise - hh * 0.014),
             m.brow_thickness * 0.40, 0.006),
            ((ex + sign * m.brow_width * 0.52, brow_y + 0.007,
              m.brow_z + brow_raise - hh * 0.036),
             m.brow_thickness * 0.20, 0.003),
        ], Vector((0, 0, 1)), Vector((0, 1, 0)))
        plan_weights(ctx, brow, ring_weights(
            brow_rings, [{"head": 1.0}] * len(brow_rings),
            len(brow.data.vertices)))
        ctx["material_of"][brow.name] = "hair"

        # --- Ear (G33): smaller, tucked against skull, shaped.
        ear = make_ellipsoid(
            ctx, f"Ear.{side}",
            (sign * (m.head_width / 2 - 0.009), m.head_depth * 0.02,
             m.ear_z),
            (0.0075, m.ear_width / 2, m.ear_height / 2))
        plan_weights(ctx, ear, uniform_weights(ear, "head"))
        ctx["material_of"][ear.name] = "skin"
        inner = make_ellipsoid(
            ctx, f"EarInner.{side}",
            (sign * (m.head_width / 2 - 0.001), m.head_depth * 0.015,
             m.ear_z + m.ear_height * 0.05),
            (0.0035, m.ear_width * 0.26, m.ear_height * 0.28))
        plan_weights(ctx, inner, uniform_weights(inner, "head"))
        ctx["material_of"][inner.name] = "skin_shadow"
        if ctx["features"]["face_detail"] >= 2:
            # Helix rim: arc tube around the ear top/back edge.
            arc = []
            for deg in (-70, -30, 15, 60, 105, 145):
                a = math.radians(deg)
                arc.append(((sign * (m.head_width / 2 - 0.004),
                             m.head_depth * 0.02
                             + math.sin(a) * m.ear_width * 0.48,
                             m.ear_z + math.cos(a) * m.ear_height * 0.48),
                            0.0032, 0.0032))
            helix, helix_rings = tapered_tube(
                ctx, f"EarHelix.{side}", arc,
                Vector((1, 0, 0)), Vector((0, 0, 1)))
            _detail(ctx, helix.name, helix, "skin",
                    ring_weights(helix_rings, [{"head": 1.0}] * len(arc),
                                 len(helix.data.vertices)))

    # --- Nose (G22): integrated wedge, bridge -> tip -> base taper,
    # base wider than bridge, back sunk flush into the face plane.
    nose_sections = []
    # v5 G30: bridge starts lower with a break (low projection),
    # tip/base wide — v4 was a long narrow straight wedge.
    for z, w_scale, proj_scale in (
            (m.nose_bridge_z, 0.36, 0.16),
            ((m.nose_bridge_z + m.nose_tip_z) / 2, 0.52, 0.58),
            (m.nose_tip_z, 0.72, 1.00),  # v9 refined tip
            (m.nose_base_z, 1.00, 0.60),
            (m.nose_base_z - hh * 0.022, 0.90, 0.28)):
        front = _face_front_y(m, (z - m.z_chin) / hh)
        depth = m.nose_projection * proj_scale + 0.012  # sunk root
        nose_sections.append((
            Vector((0, front - m.nose_projection * proj_scale + depth / 2, z)),
            m.nose_width / 2 * w_scale, depth / 2,
            Vector((1, 0, 0)), Vector((0, 1, 0))))
    nose, nose_rings = make_loft(ctx, "Nose", nose_sections,
                                 _density(ctx)["tube_sides"])
    plan_weights(ctx, nose, ring_weights(
        nose_rings, [{"head": 1.0}] * len(nose_rings),
        len(nose.data.vertices)))
    ctx["material_of"]["Nose"] = "skin"
    if ctx["features"]["face_detail"]:
        # Nostrils (v9.2): small flush insets under the nose
        # base in matte darkened skin. v9 placed glossy black
        # ("pupil", roughness 0.10) ellipsoids at 0.52x nose
        # projection -- proud of the nose bottom ring (0.28x) --
        # so they read as black balls; the philtrum ridges below
        # them read as a nosebleed and are REMOVED.
        for side, sign in (("L", 1), ("R", -1)):
            nostril = make_ellipsoid(
                ctx, f"Nostril.{side}",
                (sign * m.nose_width * NOSTRIL_X_RATIO,
                 _face_front_y(m, 0.36)
                 - m.nose_projection * NOSTRIL_PROJECTION_RATIO,
                 m.nose_base_z - hh * 0.004),
                (m.nose_width * NOSTRIL_WIDTH_RATIO, 0.0022,
                 hh * 0.007))
            _detail(ctx, nostril.name, nostril, "nostril", "head")

    # --- Mouth (G23): curved lip lofts following face curvature,
    # expression curve/open. Never a floating slab.
    mouth_w = m.mouth_width * m.mouth_width_scale
    open_drop = m.mouth_open * hh * 0.055
    if m.mouth_open > 0.05:  # dark interior behind parted lips
        interior = make_ellipsoid(
            ctx, "MouthInterior",
            (0, _face_front_y(m, 0.21) + 0.004, m.mouth_z - open_drop * 0.4),
            (mouth_w * 0.34, 0.006, hh * 0.020 + open_drop * 0.45))
        plan_weights(ctx, interior, uniform_weights(interior, "jaw"))
        ctx["material_of"]["MouthInterior"] = "eyes"

    def lip(name, z_base, radius, material):
        sections = []
        for t in (-1.0, -0.55, 0.0, 0.55, 1.0):
            x = t * mouth_w / 2
            # Corner lift/drop from expression curve; centre fuller.
            z = z_base + m.mouth_curve * hh * 0.028 * t * t
            y = _face_front_y(m, 0.21) + abs(t) * 0.012 - 0.001
            r = radius * (1.0 - 0.32 * abs(t))  # v5 G31 fuller corners
            sections.append(((x, y, z), r, r * 0.72))
        obj, rings = tapered_tube(ctx, name, sections,
                                  Vector((0, 0, 1)), Vector((0, 1, 0)))
        plan_weights(ctx, obj, ring_weights(
            rings, [{"jaw": 1.0}] * len(rings), len(obj.data.vertices)))
        ctx["material_of"][name] = material

    lip("UpperLip", m.mouth_z + m.mouth_height * 0.26,
        m.mouth_height * 0.34, "lips")
    lip("LowerLip", m.mouth_z - m.mouth_height * 0.28 - open_drop,
        m.mouth_height * 0.42, "lips")
    lip("MouthLine", m.mouth_z - open_drop * 0.35,
        m.mouth_height * 0.10, "eyes")


def step_04_hands_feet(ctx):
    m = ctx["m"]
    # Finger length fractions of hand length (index..pinky): middle
    # longest, pinky shortest — uniform fingers read as slabs (G13).
    finger_fracs = (0.38, 0.44, 0.42, 0.32)
    for side, sign in (("L", 1), ("R", -1)):
        wr = Vector(m.joint_wrist if sign > 0 else mirror(m.joint_wrist))
        el = Vector(m.joint_elbow if sign > 0 else mirror(m.joint_elbow))
        arm_dir = (wr - el).normalized()
        width_axis = Vector((0, 1, 0))                    # palm width: front-back
        thick_axis = arm_dir.cross(width_axis).normalized()

        # v3: tapered palm loft (wrist -> palm -> knuckles), thin
        # measured thickness, instead of one wide/thick box (G13).
        palm_sections = []
        for frac, w_scale, t_scale in ((0.0, 0.72, 0.85),
                                       (0.30, 1.00, 1.00),
                                       (0.58, 0.94, 0.88)):
            center = wr + arm_dir * (m.hand_length * frac)
            palm_sections.append((center,
                                  m.hand_width / 2 * w_scale,
                                  m.hand_thickness / 2 * t_scale,
                                  width_axis, thick_axis))
        palm, ring_idx = make_loft(ctx, f"Palm.{side}", palm_sections,
                                   _density(ctx)["limb_sides"])
        plan_weights(ctx, palm, ring_weights(
            ring_idx, [{f"hand.{side}": 1.0}] * len(ring_idx),
            len(palm.data.vertices)))
        ctx["material_of"][palm.name] = "skin"

        # Four fingers: tapered lofts, thinner than the palm, with
        # real gaps (spacing 0.25x hand width, finger 0.17x).
        finger_width = m.hand_width * 0.17
        finger_thick = m.hand_thickness * 0.62
        for i, frac in enumerate(finger_fracs):
            y_off = (i - 1.5) * (m.hand_width / 4)
            base = (wr + arm_dir * (m.hand_length * 0.58)
                    + width_axis * y_off)
            sections = []
            for t, scale in ((0.0, 1.0), (0.55, 0.88), (1.0, 0.62)):
                center = base + arm_dir * (m.hand_length * frac * t)
                sections.append((center, finger_width / 2 * scale,
                                 finger_thick / 2 * scale,
                                 width_axis, thick_axis))
            finger, ring_idx = make_loft(
                ctx, f"Finger{i + 1}.{side}", sections, 8)
            plan_weights(ctx, finger, ring_weights(
                ring_idx, [{f"finger{i + 1}.{side}": 1.0}] * len(ring_idx),
                len(finger.data.vertices)))
            ctx["material_of"][finger.name] = "skin"

        # Thumb: angled toward the front (-Y), tapered like fingers.
        thumb_dir = (arm_dir * 0.82 - width_axis * 0.45).normalized()
        thumb_base = (wr + arm_dir * (m.hand_length * 0.22)
                      - width_axis * (m.hand_width * 0.42))
        sections = []
        for t, scale in ((0.0, 1.05), (0.55, 0.9), (1.0, 0.65)):
            center = thumb_base + thumb_dir * (m.hand_length * 0.34 * t)
            sections.append((center, finger_width * 0.58 * scale,
                             finger_thick * 0.58 * scale,
                             width_axis, thick_axis))
        thumb, ring_idx = make_loft(ctx, f"Thumb.{side}", sections, 8)
        plan_weights(ctx, thumb, ring_weights(
            ring_idx, [{f"thumb.{side}": 1.0}] * len(ring_idx),
            len(thumb.data.vertices)))
        ctx["material_of"][thumb.name] = "skin"

        # v3: foot is a tapered loft INSIDE the shoe dimensions.
        # The v2 foot box poked through the tapered shoe upper and
        # read as a brown box with dark discs (gap G16).
        ankle = m.joint_ankle if sign > 0 else mirror(m.joint_ankle)
        u, v = Vector((1, 0, 0)), Vector((0, 0, 1))
        heel_y = m.foot_length * 0.24
        toe_y = -m.foot_length * 0.68
        sections = []
        for frac, w_scale, h_scale in ((0.0, 0.80, 0.92),
                                       (0.35, 0.92, 0.78),
                                       (0.72, 0.88, 0.52),
                                       (1.0, 0.60, 0.30)):
            y = heel_y + (toe_y - heel_y) * frac
            cz = m.foot_height * h_scale / 2 + 0.004
            sections.append((Vector((ankle[0], y, cz)),
                             m.foot_width / 2 * w_scale,
                             m.foot_height / 2 * h_scale, u, v))
        foot, ring_idx = make_loft(ctx, f"Foot.{side}", sections, _density(ctx)["limb_sides"])
        plan_weights(ctx, foot, ring_weights(
            ring_idx, [{f"foot.{side}": 1.0}] * len(ring_idx),
            len(foot.data.vertices)))
        ctx["material_of"][foot.name] = "skin"


def step_05_rig(ctx):
    m = ctx["m"]
    arm_data = bpy.data.armatures.new("CharacterRig")
    armature = bpy.data.objects.new("CharacterRig", arm_data)
    ctx["collection"].objects.link(armature)
    ctx["armature"] = armature
    bpy.ops.object.select_all(action="DESELECT")
    armature.select_set(True)
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode="EDIT")

    bones = []  # (name, head, tail, parent)

    def add(name, head, tail, parent):
        bones.append((name, Vector(head), Vector(tail), parent))

    add("root", (0, 0, 0), (0, 0, m.z_hip * 0.6), None)
    add("hips", (0, 0, m.z_hip - m.height_m * 0.03), (0, 0, m.z_waist), "root")
    add("spine", (0, 0, m.z_waist), (0, 0, m.z_chest), "hips")
    add("chest", (0, 0, m.z_chest), (0, 0, m.z_neck_base), "spine")
    add("neck", (0, 0, m.z_neck_base), (0, 0, m.z_chin), "chest")
    add("head", (0, 0, m.z_chin), (0, 0, m.z_crown), "neck")
    add("jaw", (0, -m.head_depth * 0.08, m.z_chin + m.head_height * 0.20),
        (0, -m.head_depth * 0.42, m.z_chin + m.head_height * 0.04), "head")

    for side, sign in (("L", 1), ("R", -1)):
        sh = m.joint_shoulder if sign > 0 else mirror(m.joint_shoulder)
        el = m.joint_elbow if sign > 0 else mirror(m.joint_elbow)
        wr = m.joint_wrist if sign > 0 else mirror(m.joint_wrist)
        hip = m.joint_hip if sign > 0 else mirror(m.joint_hip)
        knee = m.joint_knee if sign > 0 else mirror(m.joint_knee)
        ankle = m.joint_ankle if sign > 0 else mirror(m.joint_ankle)
        arm_dir = (Vector(wr) - Vector(el)).normalized()
        fingertip = Vector(wr) + arm_dir * m.hand_length

        add(f"clavicle.{side}", (sign * m.neck_radius, 0, m.z_shoulder),
            sh, "chest")
        add(f"upper_arm.{side}", sh, el, f"clavicle.{side}")
        add(f"forearm.{side}", el, wr, f"upper_arm.{side}")
        add(f"hand.{side}", wr, tuple(fingertip), f"forearm.{side}")
        for i, frac in enumerate((0.38, 0.44, 0.42, 0.32)):
            y_off = (i - 1.5) * (m.hand_width / 4)
            base = Vector(wr) + arm_dir * (m.hand_length * 0.58)
            base.y += y_off
            tip = base + arm_dir * (m.hand_length * frac)
            add(f"finger{i + 1}.{side}", tuple(base), tuple(tip),
                f"hand.{side}")
        thumb_base = Vector(wr) + arm_dir * (m.hand_length * 0.25)
        thumb_base.y -= m.hand_width * 0.55
        add(f"thumb.{side}", tuple(thumb_base),
            tuple(thumb_base + arm_dir * (m.hand_length * 0.34)),
            f"hand.{side}")
        add(f"thigh.{side}", hip, knee, "hips")
        add(f"shin.{side}", knee, ankle, f"thigh.{side}")
        add(f"foot.{side}", ankle,
            (ankle[0], -m.foot_length * 0.62, m.foot_height * 0.45),
            f"shin.{side}")
        add(f"toe.{side}",
            (ankle[0], -m.foot_length * 0.62, m.foot_height * 0.45),
            (ankle[0], -m.foot_length * 0.78, m.foot_height * 0.35),
            f"foot.{side}")

    for name, head, tail, parent in bones:
        bone = arm_data.edit_bones.new(name)
        bone.head, bone.tail = head, tail
        bone.use_connect = False
        if parent:
            bone.parent = arm_data.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    ctx["bone_count"] = len(bones)
    print(f"    armature bones: {len(bones)}")


def step_06_skin_weights(ctx):
    # Rig everything recorded/queued by steps 02-04 (v9.1: the
    # pending queue holds pre-rig detail objects; weight plans
    # hold the rest). Both must drain completely.
    queued = list(ctx.get("pending_rig", []))
    for name in queued:
        apply_rig(ctx, ctx["objects"][name])
    for name in list(ctx["weight_plans"]):
        apply_rig(ctx, ctx["objects"][name])
    leftover = list(ctx.get("pending_rig", [])) + list(ctx["weight_plans"])
    if leftover:
        raise RuntimeError(f"step 06 left unrigged objects: {leftover}")
    print(f"    skinned objects: {len(ctx.get('rigged_objects', ()))} "
          f"(queued pre-rig detail: {len(queued)})")


def _torso_weights(m, z):
    """Garment ring weights = skin weights at that height (v10).

    Pro workflow transfers body weights to the duplicated garment
    faces; here torso_skin_weights_at is exact at skin stations
    and interpolates like loft subdivision between them. The old
    coarse z-band table disagreed with the skin at ring heights.
    """
    return torso_skin_weights_at(m, z)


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


def _extract_garment(ctx, piece, material):
    """Duplicate actual skin faces into a garment (v11).

    The artist method, literally: for each source skin object,
    select polygons whose centroid falls in the piece region
    (wardrobe.face_centroid_in_region -- openings are faces NOT
    selected), duplicate those polygons into a new object,
    offset each duplicated vertex along its skin vertex normal
    by the piece ease (Alt+S), Solidify 3mm, and copy the skin
    vertex weights verbatim (copy_vertex_weights). No loft, no
    invented rings: topology, silhouette and deformation are
    the skin's own, pushed out by measured ease. Fails loudly
    on an empty selection -- never silently falls back to a
    calculated shell (that was v10, and Bruk called it).
    """
    verts, faces, weight_sources = [], [], []
    face_count = 0
    for source in piece["sources"]:
        src = ctx["objects"].get(source["object"])
        if src is None or getattr(src, "type", None) != "MESH":
            raise RuntimeError(
                f"extraction source {source['object']} missing "
                f"for {piece['name']}")
        mesh = src.data
        # Skin objects sit at the origin under the armature, but
        # transform properly anyway (defensive, Blender 5.1).
        matrix = src.matrix_world
        try:
            normal_matrix = matrix.to_3x3().inverted().transposed()
        except Exception:
            normal_matrix = matrix.to_3x3()
        skin_weights = _skin_vertex_weights(src)
        remap = {}

        def duplicated_vertex(index):
            if index not in remap:
                vertex = mesh.vertices[index]
                point = matrix @ vertex.co
                normal = normal_matrix @ vertex.normal
                if normal.length <= 1e-9:
                    # Degenerate normal: fall back to radial
                    # from the body axis so ease still applies.
                    normal = Vector((point.x, point.y, 0.0))
                ease = extraction_ease_at(
                    piece, source, tuple(point))
                remap[index] = len(verts)
                verts.append(offset_along_normal(
                    tuple(point), tuple(normal), ease))
                weight_sources.append((skin_weights, index))
            return remap[index]

        for poly in mesh.polygons:
            center = matrix @ poly.center
            if not face_centroid_in_region(
                    tuple(center), source["region"]):
                continue
            faces.append(tuple(
                duplicated_vertex(i) for i in poly.vertices))
            face_count += 1
    if not faces:
        raise RuntimeError(
            f"extraction selected no skin faces for "
            f"{piece['name']} -- region/topology mismatch")
    obj = make_custom_mesh(ctx, piece["name"], verts, faces)
    _solidify(obj)
    # Weight transfer: verbatim copies of the skin weights.
    per_vertex = []
    for skin_weights, index in weight_sources:
        per_vertex.extend(copy_vertex_weights(
            skin_weights, [index]))
    plan_weights(ctx, obj, per_vertex)
    apply_rig(ctx, obj)
    ctx["material_of"][obj.name] = material
    ctx.setdefault("extracted_garments", {})[piece["name"]] = {
        "sources": [s["object"] for s in piece["sources"]],
        "faces": face_count, "verts": len(verts),
        "ease_m": piece["ease"],
        "ease_profile": piece.get("ease_profile")}
    print(f"    extracted {piece['name']}: {face_count} skin "
          f"faces from "
          f"{[s['object'] for s in piece['sources']]} "
          f"ease={piece['ease'] * 1000:.1f}mm")
    return obj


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


def _sleeve(ctx, side, sign, kind, r_top, r_elbow, r_end, band_h,
            material):
    """Sleeve EXTRACTED from the arm skin (v11).

    Duplicates UpperArm (+ Forearm past the elbow) faces from
    the shoulder to the cuff fraction for `kind`, offset along
    normals by sleeve ease, weights copied from the arm skin.
    The shoulder cap faces are included, so the tube is closed
    at the deltoid where it meets torso + shoulder yoke; the
    cuff opening is the region boundary fraction. r_top /
    r_elbow / r_end / band_h now only size the stitch detail
    ring (kept loft detail) -- the sleeve body is skin faces.
    """
    m = ctx["m"]
    obj = _extract_garment(
        ctx, _extraction_piece(ctx, f"Sleeve.{side}"), material)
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
    return obj


def _shoulder_yoke(ctx, side, sign, layer_offset, material,
                   name):
    """Torso-anchored shoulder bridge (frame_0001 fix).

    Loft along X from inside the collar/slope ring to past the
    shoulder joint, overlapping torso slope medially and sleeve
    cap laterally. Elliptical YZ sections from
    wardrobe.shoulder_yoke_stations: top clears the skin
    shoulder line by ease + layer offset at every station,
    weights graduate chest/neck -> upper-arm (<= 0.60), so the
    bridge covers the trapezius in A-pose AND relaxed pose --
    no skin shoulder-blade gap, no peaked cap rim.
    """
    m = ctx["m"]
    stations = shoulder_yoke_stations(m, layer_offset)
    sections = []
    weights = []
    bones = {"upper": f"upper_arm.{side}",
             "clav": f"clavicle.{side}",
             "chest": "chest", "neck": "neck"}
    for st in stations:
        sections.append((Vector((sign * st["x"], 0, st["z"])),
                         st["half_depth"], st["half_height"],
                         Vector((0, 1, 0)), Vector((0, 0, 1))))
        weights.append({bones[k]: w
                        for k, w in st["weights"].items()})
    obj, ring_idx = make_loft(ctx, name, sections,
                              _density(ctx)["garment_sides"],
                              cap_start=True, cap_end=True)
    _solidify(obj)
    plan_weights(ctx, obj, ring_weights(ring_idx, weights,
                                        len(obj.data.vertices)))
    apply_rig(ctx, obj)
    ctx["material_of"][obj.name] = material
    return obj


def _outer_panel(ctx, outer, side, sign):
    """One open front panel EXTRACTED from torso skin (v11).

    Duplicates this side's torso faces hem -> neckline at
    jacket ease, excluding the front-opening wedge (faces not
    selected = the V cut, inner tee shows through) and the
    other half (back-centre seam where panels meet). Weights
    copied from the torso skin. Lapel/front band below remains
    a measured detail strip on the extracted panel edge.
    """
    m = ctx["m"]
    _extract_garment(
        ctx, _extraction_piece(ctx, f"OuterPanel.{side}"), "top")

    # Lapel (jacket, upper rings) / front band (hoodie, cardigan):
    # a folded strip along the front edge, offset outward.
    start = 4 if outer.style == "jacket_tee" else 0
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
    label = "Lapel" if outer.style == "jacket_tee" else "FrontBand"
    strip = make_custom_mesh(ctx, f"{label}.{side}", verts, faces)
    _solidify(strip)
    per_vertex = [dict() for _ in verts]
    for ring, row in zip(outer.rings[start:], rows):
        for vi in row:
            per_vertex[vi] = _torso_weights(m, ring.z)
    plan_weights(ctx, strip, per_vertex)
    apply_rig(ctx, strip)
    ctx["material_of"][strip.name] = "top"


def _strip(ctx, name, points, radius, material, bone="chest"):
    """Thin detail strip (stitch/seam/groove/drawstring) tube."""
    sections = [(tuple(pt), radius, radius * 0.7) for pt in points]
    obj, rings = tapered_tube(ctx, name, sections,
                              Vector((1, 0, 0)), Vector((0, 0, 1)))
    weights = bone if isinstance(bone, list) else [bone] * len(points)
    per = []
    for w in weights:
        per.append(w if isinstance(w, dict) else {w: 1.0})
    _detail(ctx, obj.name, obj, material,
            ring_weights(rings, per, len(obj.data.vertices)))
    return obj


def _stitch_band(ctx, name, z, half_w, half_d, material="stitch"):
    """Stitch row: thin band proud of a garment ring (v8)."""
    off = ctx["features"]["stitch_offset"]
    return _band(ctx, name, z, ctx["features"]["stitch_width"],
                 half_w + off, half_d + off, material)


def _apply_covered_skin_mask(ctx):
    """Hide skin the garments cover (pro masking, v10).

    Mask modifier + covered_by_garment vertex group per skin
    object, ranges from wardrobe.covered_skin_mask (one ring of
    skin kept inside collar/cuff/hem edges). Covered skin cannot
    poke through cloth it no longer renders under; garment
    openings (collar, cuff, hem, skirt) still show skin.

    CRITICAL (Bruk v10 screenshot, grey-cone forearms/shins):
    Blender's Mask SHOWS the vertex group by default and hides
    everything else. The group here is the COVERED skin, so
    invert_vertex_group MUST be True -- without it the mask
    keeps covered skin and hides exposed forearm/hand-side and
    shin/ankle skin, exactly backwards.
    """
    m = ctx["m"]
    spec = covered_skin_mask(m)
    ctx["masked_skin"] = {}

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
    print(f"    covered skin masked: {ctx['masked_skin']}")


def step_07_top(ctx):
    m, top = ctx["m"], ctx["wardrobe"].top
    tee = top.inner
    # Shirt body EXTRACTED from torso skin faces (v11): hem ->
    # neckline region, normal-offset TEE_EASE, weights copied.
    tee_material = "inner_top" if top.outer else "top"
    _extract_garment(ctx, _extraction_piece(ctx, "Tee"),
                     tee_material)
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
            _shoulder_yoke(ctx, side, sign, 0.0, "top",
                           f"ShoulderYoke.{side}")
            _sleeve(ctx, side, sign, "short", tee.sleeve_radius_top,
                    tee.sleeve_radius_hem, tee.sleeve_radius_hem,
                    tee.sleeve_hem_band, "top")
        print(f"    top_style=tee tucked={tee.tucked}")
        return

    outer = top.outer
    for side, sign in (("L", 1), ("R", -1)):
        _shoulder_yoke(ctx, side, sign, 0.0, "inner_top",
                       f"InnerShoulderYoke.{side}")
        _outer_panel(ctx, outer, side, sign)
        _shoulder_yoke(ctx, side, sign,
                       SHOULDER_YOKE_LAYER_OFFSET,
                       "top", f"ShoulderYoke.{side}")
        kind = ("three_quarter" if outer.style == "cardigan"
                else outer.sleeve_style)  # v9 full/rolled
        _sleeve(ctx, side, sign, kind, outer.sleeve_radius_top,
                outer.sleeve_radius_elbow, outer.sleeve_radius_cuff,
                outer.cuff_band_height, "top")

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
                pocket = make_box(
                    ctx, "ChestPocket",
                    (m.chest_width * 0.30, -(m.chest_depth / 2 + 0.016),
                     m.z_chest + 0.015), (0.075, 0.010, 0.085))
                _detail(ctx, pocket.name, pocket, "top", "chest")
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
                     m.z_chest - 0.075)], 0.0028, "stitch_light",
                    "chest")
                aglet = make_ellipsoid(
                    ctx, f"DrawstringAglet.{side}",
                    (sign * 0.038, -(m.chest_depth / 2 + 0.028),
                     m.z_chest - 0.082), (0.004, 0.004, 0.009))
                _detail(ctx, aglet.name, aglet, "metal", "chest")

    # Collar arc behind the neck (jacket/cardigan collar, hoodie
    # hood rim): tube from front-side around the back.
    # v9: ends tucked onto panel slope edge, slimmer tube — no
    # floating black chunks at the neck sides.
    collar_pts = outer_collar_points(m, outer)
    arc_pts = [(pt, 0.010 if i in (0, len(collar_pts) - 1) else 0.013,
                0.008 if i in (0, len(collar_pts) - 1) else 0.010)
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
        # Hood mass resting behind neck/shoulders + side pockets.
        hood = make_ellipsoid(
            ctx, "Hood",
            (0, m.head_depth * 0.46, m.z_neck_base - 0.015),
            (outer.hood_half_width, outer.hood_half_depth,
             outer.hood_height / 2))
        plan_weights(ctx, hood, uniform_weights(hood, "chest"))
        apply_rig(ctx, hood)
        ctx["material_of"]["Hood"] = "top"
        for side, sign in (("L", 1), ("R", -1)):
            pocket = make_box(
                ctx, f"HoodiePocket.{side}",
                (sign * (outer.opening_half_widths[1]
                         + outer.pocket_width / 2 + 0.008),
                 -(m.hip_depth / 2 + 0.014), outer.pocket_z),
                (outer.pocket_width, 0.014, outer.pocket_height))
            plan_weights(ctx, pocket,
                         uniform_weights(pocket, "hips"))
            apply_rig(ctx, pocket)
            ctx["material_of"][pocket.name] = "top"
    print(f"    top_style={top.style} tucked={tee.tucked} "
          f"sleeve_len={top.sleeve_length:.3f}")


def _band(ctx, name, z_bottom, height, half_w, half_d, material,
          bone="hips"):
    """Short vertical loft band (waistband/belt/cuff overlay)."""
    m = ctx["m"]
    obj, ring_idx = make_loft(ctx, name, vertical_sections([
        (z_bottom, half_w, half_d),
        (z_bottom + height, half_w, half_d),
    ]), _density(ctx)["garment_sides"], cap_start=False, cap_end=False)
    _solidify(obj)
    plan_weights(ctx, obj, ring_weights(
        ring_idx, [_torso_weights(m, z_bottom)] * 2,
        len(obj.data.vertices)))
    apply_rig(ctx, obj)
    ctx["material_of"][name] = material
    return obj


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

    # Jeans/shorts pelvis EXTRACTED from torso skin (v11):
    # faces crotch -> waistband top (incl. torso bottom cap =
    # crotch closure), normal-offset BOTTOM_EASE, weights
    # copied. Waistband/belt/pockets below are detail lofts.
    _extract_garment(ctx, _extraction_piece(ctx, "Bottom"),
                     "bottom")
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
        # Pants/shorts leg EXTRACTED from thigh (+ shin) skin
        # faces (v11): hip -> hem fraction, normal-offset ease
        # (KNEE_LEG_EASE near the knee), weights copied from
        # the leg skin -- cloth and skin are the same topology,
        # so knee flexion cannot shear them apart (frame_0632).
        _extract_garment(
            ctx, _extraction_piece(ctx, f"BottomLeg.{side}"),
            "bottom")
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
                       0.0016, "stitch", seam_weights)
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


def _hair_continuous(ctx):
    """Hair as ONE continuous sculpted loft (v6, gaps G36/G40).

    All points from wardrobe.hair_surface_points: angle-varying
    hairline edge (diagonal fringe, recessed temples, sideburn
    dip, nape drop) lofted to a crown ring offset forward/up at
    the front (quiff), underside tucked inside the head. Single
    closed faceted mesh — v5's five overlapping capped masses
    showed chunk seams and read as a helmet in Bruk's screenshots.
    Same base for swept/short/ponytail/bun; profile parameters
    differ per style. Front is -Y.
    """
    m, hair = ctx["m"], ctx["wardrobe"].hair
    ring_count = _density(ctx)["hair_rings"]
    rings_t = tuple(i / (ring_count - 1) for i in range(ring_count))
    rings_pts, top_center, underside_center = \
        hair_surface_points(m, hair, rings_t=rings_t)
    verts, faces, rings = [], [], []
    for ring_pts in rings_pts:
        ring = []
        for point in ring_pts:
            ring.append(len(verts))
            verts.append(tuple(point))
        rings.append(ring)
    sides = hair.sides
    # Loft edge -> crown (rings[0..-2]); last ring is the tuck.
    for r in range(len(rings) - 2):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((rings[r][i], rings[r][j],
                          rings[r + 1][j], rings[r + 1][i]))
    # Crown fan.
    c = len(verts)
    verts.append(tuple(top_center))
    for i in range(sides):
        faces.append((c, rings[-2][i], rings[-2][(i + 1) % sides]))
    # Edge -> underside tuck ring, then underside fan (inside head).
    for i in range(sides):
        j = (i + 1) % sides
        faces.append((rings[0][j], rings[0][i],
                      rings[-1][i], rings[-1][j]))
    c = len(verts)
    verts.append(tuple(underside_center))
    for i in range(sides):
        faces.append((c, rings[-1][(i + 1) % sides], rings[-1][i]))
    obj = make_custom_mesh(ctx, "Hair", verts, faces)
    plan_weights(ctx, obj, uniform_weights(obj, "head"))
    apply_rig(ctx, obj)
    ctx["material_of"]["Hair"] = "hair"
    return obj


def _facial_hair(ctx):
    m = ctx["m"]
    hh = m.head_height
    if m.facial_hair in ("moustache", "beard", "goatee"):
        for side, sign in (("L", 1), ("R", -1)):
            wing, rings = tapered_tube(ctx, f"Moustache.{side}", [
                ((sign * m.mouth_width * 0.04,
                  _face_front_y(m, 0.26) - 0.004,
                  m.mouth_z + m.mouth_height * 0.78),
                 hh * 0.016, 0.006),
                ((sign * m.mouth_width * 0.30,
                  _face_front_y(m, 0.25) - 0.005,
                  m.mouth_z + m.mouth_height * 0.88),
                 hh * 0.020, 0.007),
                ((sign * m.mouth_width * 0.52,
                  _face_front_y(m, 0.24) + 0.002,
                  m.mouth_z + m.mouth_height * 0.55),
                 hh * 0.010, 0.004),
            ], Vector((0, 0, 1)), Vector((0, 1, 0)))
            plan_weights(ctx, wing, ring_weights(
                rings, [{"jaw": 1.0}] * len(rings),
                len(wing.data.vertices)))
            apply_rig(ctx, wing)
            ctx["material_of"][wing.name] = "hair"
    if m.facial_hair in ("beard", "goatee"):
        # Jaw mass: angle grid from sideburn/cheek down to chin.
        # Beard wraps the jaw; goatee narrows to chin+mouth frame.
        sides = _density(ctx)["head_sides"]
        wrap = 1.0 if m.facial_hair == "beard" else 0.55
        verts, faces, rings = [], [], []
        for frac, scale in ((0.0, 1.0), (0.55, 0.94), (1.0, 0.72)):
            ring = []
            for i in range(sides):
                a = 2 * math.pi * i / sides
                dx, dy = math.sin(a), math.cos(a)
                frontness = max(0.0, -dy)
                # Top edge: high at sideburns, below mouth at front.
                top_z = (m.ear_z - hh * 0.06
                         - frontness ** 2 * hh * 0.30 * wrap
                         + (1 - wrap) * frontness * hh * 0.10)
                if m.facial_hair == "goatee" and abs(dx) > 0.72:
                    top_z = m.jaw_z  # goatee stops before the jaw sides
                bottom_z = m.z_chin - hh * (0.10 if m.facial_hair == "beard"
                                            else 0.07)
                z = top_z + (bottom_z - top_z) * frac
                half_w = (m.jaw_half_width + 0.010) * scale \
                    * (1.0 - (1 - wrap) * abs(dx) * 0.35)
                half_d = m.head_depth / 2 * 0.92 * scale + 0.008
                ring.append(len(verts))
                verts.append((math.copysign(abs(dx) ** 0.85, dx) * half_w,
                              dy * half_d - m.head_depth * 0.03, z))
            rings.append(ring)
        for r in range(len(rings) - 1):
            for i in range(sides):
                j = (i + 1) % sides
                faces.append((rings[r][i], rings[r][j],
                              rings[r + 1][j], rings[r + 1][i]))
        c = len(verts)
        verts.append((0, -m.head_depth * 0.05,
                      m.z_chin - hh * (0.12 if m.facial_hair == "beard"
                                       else 0.09)))
        for i in range(sides):
            faces.append((c, rings[-1][(i + 1) % sides], rings[-1][i]))
        beard = make_custom_mesh(
            ctx, "Beard" if m.facial_hair == "beard" else "Goatee",
            verts, faces)
        _solidify(beard)
        plan_weights(ctx, beard, ring_weights(
            rings, [{"jaw": 1.0}] * len(rings), len(verts)))
        apply_rig(ctx, beard)
        ctx["material_of"][beard.name] = "hair"


def _accessory(ctx):
    m = ctx["m"]
    if m.accessory == "glasses":
        # Layout from wardrobe.glasses_layout (frame_0429: temple
        # arm ran inside the head silhouette and the frame floated
        # 16mm off the face in profile). Temple is now an angled
        # tube from lens outer edge out to the ear.
        lay = glasses_layout(m)
        eye_y = lay["eye_y"]
        rw, rh, bar = (lay["lens_half_width"],
                       lay["lens_half_height"], 0.005)
        for side, sign in (("L", 1), ("R", -1)):
            ex = sign * m.eye_center_x
            for label, center, size in (
                    ("Top", (ex, eye_y, m.eye_z + rh), (rw * 2, bar, bar)),
                    ("Bottom", (ex, eye_y, m.eye_z - rh), (rw * 2, bar, bar)),
                    ("Inner", (ex - sign * rw, eye_y, m.eye_z), (bar, bar, rh * 2)),
                    ("Outer", (ex + sign * rw, eye_y, m.eye_z), (bar, bar, rh * 2))):
                part = make_box(ctx, f"Glasses{label}.{side}", center, size)
                plan_weights(ctx, part, uniform_weights(part, "head"))
                apply_rig(ctx, part)
                ctx["material_of"][part.name] = "glasses"
            temple_pts = [((sign * x, y, z), bar * 0.55, bar * 0.55)
                          for x, y, z in lay["temple_points"]]
            temple, temple_rings = tapered_tube(
                ctx, f"GlassesTemple.{side}", temple_pts,
                Vector((1, 0, 0)), Vector((0, 0, 1)))
            plan_weights(ctx, temple, ring_weights(
                temple_rings, [{"head": 1.0}] * len(temple_pts),
                len(temple.data.vertices)))
            apply_rig(ctx, temple)
            ctx["material_of"][temple.name] = "glasses"
        bridge = make_box(
            ctx, "GlassesBridge",
            (0, eye_y, lay["bridge_z"]),
            (lay["bridge_width"], 0.005, 0.005))
        plan_weights(ctx, bridge, uniform_weights(bridge, "head"))
        apply_rig(ctx, bridge)
        ctx["material_of"]["GlassesBridge"] = "glasses"
    elif m.accessory == "cap":
        hair = ctx["wardrobe"].hair
        # Crown: cap shell in cap colour, sitting over the hairline.
        crown, rings = None, None
        sides = _density(ctx)["head_sides"]
        verts, faces, ring_idx = [], [], []
        base_z = m.z_chin + m.head_height * 0.72
        top_z = m.z_crown + m.head_height * 0.10
        for frac, scale in ((0.0, 1.04), (0.55, 0.96), (1.0, 0.30)):
            ring = []
            for i in range(sides):
                a = 2 * math.pi * i / sides
                ring.append(len(verts))
                verts.append((math.sin(a) * (m.head_width / 2 + 0.012) * scale,
                              math.cos(a) * (m.head_depth / 2 + 0.012) * scale
                              + m.head_depth * 0.03,
                              base_z + (top_z - base_z) * frac))
            ring_idx.append(ring)
        for r in range(len(ring_idx) - 1):
            for i in range(sides):
                j = (i + 1) % sides
                faces.append((ring_idx[r][i], ring_idx[r][j],
                              ring_idx[r + 1][j], ring_idx[r + 1][i]))
        crown = make_custom_mesh(ctx, "CapCrown", verts, faces)
        _solidify(crown)
        plan_weights(ctx, crown, ring_weights(
            ring_idx, [{"head": 1.0}] * len(ring_idx), len(verts)))
        apply_rig(ctx, crown)
        ctx["material_of"]["CapCrown"] = "cap"
        brim, brim_rings = tapered_tube(ctx, "CapBrim", [
            ((0, -m.head_depth * 0.42, base_z + 0.004),
             0.006, m.head_width * 0.34),
            ((0, -m.head_depth * 0.72, base_z - 0.004),
             0.005, m.head_width * 0.36),
            ((0, -m.head_depth * 0.98, base_z - 0.012),
             0.004, m.head_width * 0.28),
        ], Vector((0, 0, 1)), Vector((1, 0, 0)), sides=10)
        plan_weights(ctx, brim, ring_weights(
            brim_rings, [{"head": 1.0}] * len(brim_rings),
            len(brim.data.vertices)))
        apply_rig(ctx, brim)
        ctx["material_of"]["CapBrim"] = "cap"


def step_10_hair(ctx):
    m, hair = ctx["m"], ctx["wardrobe"].hair
    style = m.hair_style
    if style != "bald":
        _hair_continuous(ctx)  # one continuous loft (v6 G36)
        grooves = ctx["features"]["hair_grooves"]
        if grooves:
            # Strand grooves (v8): darker strips following the
            # continuous surface from hairline over the crown,
            # swept direction = angle drift toward the fringe side.
            ring_count = _density(ctx)["hair_rings"]
            rings_t = tuple(i / (ring_count - 1)
                            for i in range(ring_count))
            rings_pts, _, _ = hair_surface_points(
                m, hair, rings_t=rings_t)
            sides = hair.sides
            for g in range(grooves):
                # Spread across front/top angles (-100..+100deg).
                base = int(sides * (0.5 + (g / max(1, grooves - 1)
                                            - 0.5) * 0.55)) % sides
                pts = []
                # v9.2: skip the hairline edge ring -- grooves
                # starting on the edge drew black lines down to
                # the forehead; offset/radius now half-sunk
                # (wardrobe GROOVE_*), colour derived from hair.
                for r, ring in enumerate(rings_pts[1:-1], start=1):
                    idx = (base + (r // 3)) % sides  # sweep drift
                    x, y, z = ring[idx]
                    radial = math.hypot(x, y) or 1.0
                    off = ctx["features"]["groove_offset"]
                    pts.append((x + x / radial * off,
                                y + y / radial * off, z + off * 0.6))
                _strip(ctx, f"HairGroove{g}", pts,
                       ctx["features"]["groove_radius"],
                       "hair_dark", "head")
    if style == "ponytail":
        top = Vector((0, m.head_depth * 0.46,
                      m.z_chin + m.head_height * 0.86))
        tail, tail_rings = tapered_tube(ctx, "Ponytail", [
            (tuple(top), m.head_width * 0.20, m.head_width * 0.17),
            (tuple(top + Vector((0, m.head_depth * 0.16,
                                 -hair.tail_length * 0.38))),
             m.head_width * 0.23, m.head_width * 0.19),
            (tuple(top + Vector((0, m.head_depth * 0.20,
                                 -hair.tail_length * 0.74))),
             m.head_width * 0.16, m.head_width * 0.14),
            (tuple(top + Vector((0, m.head_depth * 0.16,
                                 -hair.tail_length))),
             m.head_width * 0.05, m.head_width * 0.05),
        ], Vector((1, 0, 0)), Vector((0, 1, 0)), sides=10)
        plan_weights(ctx, tail, ring_weights(
            tail_rings, [{"head": 1.0}] * len(tail_rings),
            len(tail.data.vertices)))
        apply_rig(ctx, tail)
        ctx["material_of"]["Ponytail"] = "hair"
        if ctx["features"]["hair_grooves"]:
            for g, xoff in enumerate((-0.035, 0.0, 0.035)):
                _strip(ctx, f"PonytailGroove{g}", [
                    (xoff, m.head_depth * 0.60,
                     m.z_chin + m.head_height * 0.82),
                    (xoff * 1.2, m.head_depth * 0.68,
                     m.z_chin + m.head_height * 0.82
                     - hair.tail_length * 0.45),
                    (xoff * 0.6, m.head_depth * 0.64,
                     m.z_chin + m.head_height * 0.82
                     - hair.tail_length * 0.92)],
                    ctx["features"]["groove_radius"], "hair_dark",
                    "head")
    elif style == "bun":
        bun = make_ellipsoid(
            ctx, "Bun",
            (0, m.head_depth * 0.44, m.z_chin + m.head_height * 0.98),
            (hair.bun_radius, hair.bun_radius * 0.92,
             hair.bun_radius * 0.88))
        plan_weights(ctx, bun, uniform_weights(bun, "head"))
        apply_rig(ctx, bun)
        ctx["material_of"]["Bun"] = "hair"
        if ctx["features"]["hair_grooves"]:
            # Bun twist hint: groove arc over the bun.
            arc = []
            for deg in range(-80, 101, 30):
                a = math.radians(deg)
                arc.append((math.sin(a) * hair.bun_radius * 0.95,
                            m.head_depth * 0.44
                            + hair.bun_radius * 0.55,
                            m.z_chin + m.head_height * 0.98
                            + math.cos(a) * hair.bun_radius * 0.85))
            _strip(ctx, "BunTwist", arc,
                   ctx["features"]["groove_radius"], "hair_dark",
                   "head")
    _facial_hair(ctx)
    _accessory(ctx)
    print(f"    hair_style={style} facial_hair={m.facial_hair} "
          f"accessory={m.accessory} expression={m.expression}")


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


def step_11_materials(ctx):
    colors = dict(DEFAULT_COLORS)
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
                     "hair_dark": 0.95}.get(key, 0.85)
        _set_bsdf_input(bsdf, ("Roughness",), roughness)
        if key in ("metal",):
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
    policy = shading_policy(m.detail_level) if (m := ctx["m"]) else {}
    angle = math.radians(policy["smooth_by_angle_deg"])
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
            ("ZipperTooth", "BeltBuckle", "BeltLoop", "ChestPocket",
             "HoodiePocket"))
        for poly in obj.data.polygons:
            poly.use_smooth = not (is_box and policy["box_flat"])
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
    print(f"    materials applied to {len(ctx['material_of'])} objects; "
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
    if bottom.style == "jeans":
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
        # v9 polish report.
        "proportion_style": m.proportion_style,
        "head_units": m.head_units,
        "outer_sleeve": m.outer_sleeve,
        "belt_visible": belt_visible(m, top, bottom),
        # v10 garment shells: ease/clearance/weight identity,
        # covered-skin mask, pose stress clearances.
        "garment_shell": garment_shell_audit(m),
        # v11 true extraction: plan audit + actual duplicated
        # skin-face counts recorded by _extract_garment.
        "garment_extraction": garment_extraction_audit(m),
        "extracted_garments": ctx.get("extracted_garments", {}),
        "pose_stress_clearance_m": pose_stress_audit(m),
        "masked_skin_verts": ctx.get("masked_skin", {}),
        "inner_hem_z_m": top.inner.hem_z,
        "outer_hem_z_m": top.outer.hem_z if top.outer else None,
        "hem_order_ok": (top.outer is None
                         or top.inner.hem_z > top.outer.hem_z),
        "shading_policy": shading_policy(m.detail_level),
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
        if obj.type == "MESH" and not any(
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
    report["garment_extraction_ok"] = (
        extraction["weight_copy_diff"] == 0.0
        and set(extracted) == set(extraction["piece_names"])
        and all(info["faces"] > 0 and info["verts"] > 0
                for info in extracted.values()))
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
            or not report["garment_extraction_ok"]):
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
    with open(os.path.join(out, "measurements.json"), "w") as f:
        json.dump({"measurements": ctx["m"].to_dict(),
                   "wardrobe": ctx["wardrobe"].to_dict()}, f, indent=2)
    with open(os.path.join(out, "build_report.json"), "w") as f:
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

    with open(args.spec) as f:
        spec = json.load(f)

    # Clean scene (factory-startup recommended; this makes manual runs
    # in an open file explicit rather than silently merging).
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    collection = bpy.data.collections.new("Character")
    bpy.context.scene.collection.children.link(collection)

    ctx = {"spec": spec, "out_dir": args.out, "collection": collection,
           "objects": {}, "weight_plans": {}, "material_of": {},
           "pending_rig": [], "rigged_objects": set(),
           "inspect_sources": {"top": [], "bottom": []}}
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
