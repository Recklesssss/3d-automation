"""Body/head/hair/mobility build steps + mesh helpers (Blender).

Split out of blender_build.py (push-size limit; behaviour
identical): blender_build.py remains the entry point and
re-exports every name defined here, so
``from character_factory import blender_build as cf`` and
``blender --python character_factory/blender_build.py`` are
unchanged. This module holds the small mesh helpers, steps
01-06 (measure/body/head/hands/rig/skin weights), the
garment-detail strip/band helpers, step 10 (hair) and the
mobility (wheelchair/cane) builders. Garments (07-09),
materials (11), validation (12), save (13) and main() stay
in blender_build.py. Runs INSIDE Blender (imports bpy).
"""

from __future__ import annotations

import math
import os
import sys

# Same bootstrap as blender_build.py: make
# `from character_factory...` work when Blender runs a file
# in this package by path (repo root = package's parent).
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import bpy  # noqa: E402  (only available inside Blender)
from mathutils import Matrix, Vector  # noqa: E402

from character_factory.head import (ear_mesh, front_y_at,  # noqa: E402
                                    head_planes, nose_mesh,
                                    surface_y_at)
from character_factory.measurements import (detail_density,  # noqa: E402
                                            measure,
                                            rig_queue_action,
                                            style_density)
from character_factory.mobility import mobility_plan  # noqa: E402
from character_factory.procedure import (  # noqa: E402
    shape_board_limb, shape_board_torso)
from character_factory.weights import (fill_unweighted,  # noqa: E402
                                       ring_weights)
from character_factory.wardrobe import (  # noqa: E402
    CLOTH_THICKNESS, FOREARM_PROFILE,
    NOSTRIL_PROJECTION_RATIO, NOSTRIL_WIDTH_RATIO,
    NOSTRIL_X_RATIO, UPPER_ARM_PROFILE, detail_features,
    glasses_layout, hair_mesh_faces, hair_rings_t,
    hair_surface_points, leg_stations,
    skin_torso_rings, skin_torso_stations,
    torso_skin_weights_at, wardrobe_for)

# Ring resolutions come from measurements.DETAIL_DENSITY (v8).
# v9 G57: a stray module-level _density(ctx) assignment here
# crashed the builder at import (ctx/_density undefined), so the
# v8 build never ran and the v7 .blend was inspected instead.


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


def make_loft(ctx, name, sections, sides, cap_start=True, cap_end=True,
              triangulate=False):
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
            a, b = rings[r][i], rings[r][j]
            c, d = rings[r + 1][j], rings[r + 1][i]
            if triangulate:  # v35 wireframe diagonals
                faces.append((a, b, c))
                faces.append((a, c, d))
            else:
                faces.append((a, b, c, d))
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


def _procedure_shape(ctx, obj, kind):
    """v23: artist drags on board lofts (YOUTUBE_PROCEDURE.md).

    Proportional pulls + shrink/fatten + edge-slide smooth
    from procedure.py, applied to the measured loft verts --
    the blocked form dragged to the reference. Board only;
    smooth legacy/Trinity, cloth, rig, gait, hands untouched.
    Vertex order/count unchanged, so ring weights still align.
    """
    m = ctx["m"]
    if m.style_mode != "board":
        return obj
    verts = [tuple(v.co) for v in obj.data.vertices]
    faces = [tuple(p.vertices) for p in obj.data.polygons]
    if kind == "torso":
        verts = shape_board_torso(verts, faces, m)
    else:
        verts = shape_board_limb(verts, faces, obj.name, m)
    for vert, co in zip(obj.data.vertices, verts):
        vert.co = co
    obj.data.update()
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
    ctx["density"] = style_density(ctx["m"])  # v18 board density
    ctx["features"] = detail_features(ctx["m"])
    ctx["wardrobe"] = wardrobe_for(ctx["m"])
    m = ctx["m"]
    print(f"    style_mode={m.style_mode} "
          f"detail_level={m.detail_level} "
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
    _procedure_shape(ctx, obj, "torso")  # v23 artist drags
    plan_weights(ctx, obj, ring_weights(ring_idx, weights,
                                        len(obj.data.vertices)))
    ctx["material_of"]["Torso"] = "skin"

    # Neck with front/back shaping rings (v8): slight taper +
    # throat hollow (front depth < back via y shift in sections).
    if m.style_mode == "board":
        # v30 guide: solid neck-head connection, NO step
        # ring. v31 (Bruk: neck too wide smooth cylinder,
        # throat flat): narrower than the jaw, shifted
        # back so the throat diagonals chin->neck front
        # and the neck back runs vertical under the nape,
        # 8 sides = large angular planes (guide), not a
        # 12-side ellipse cylinder. Top ring tucks up
        # inside the jaw underside.
        # v35: neck back exactly vertical (y+depth =
        # 1.12r every ring, inset under the nape), throat
        # front diagonals in as it rises; 8 vertical
        # columns. v36: large QUAD planes (v35 diagonals
        # crumpled the face/neck in Bruk's screenshot).
        neck_rings = [
            (m.z_neck_base - 0.04, m.neck_radius * 1.18,  # v34 trapezius
             m.neck_radius * 1.00, m.neck_radius * 0.12),
            (m.z_chin - 0.010, m.neck_radius * 0.98,
             m.neck_radius * 0.96, m.neck_radius * 0.16),
            (m.z_chin + 0.070, m.neck_radius * 0.95,
             m.neck_radius * 0.92, m.neck_radius * 0.20),
        ]
        neck_weights = [{"neck": 1.0},
                        {"neck": 0.8, "head": 0.2},
                        {"neck": 0.4, "head": 0.6}]
        obj, ring_idx = make_loft(
            ctx, "Neck", vertical_sections(neck_rings), 8)
        # v36 neck quad columns, no diagonals
        plan_weights(ctx, obj, ring_weights(
            ring_idx, neck_weights, len(obj.data.vertices)))
        ctx["material_of"]["Neck"] = "skin"
        neck_rings = None
    else:
        neck_rings = [
        (m.z_neck_base - 0.02, m.neck_radius * 1.06,
         m.neck_radius * 1.02),
        ((m.z_neck_base + m.z_chin) / 2, m.neck_radius * 0.96,
         m.neck_radius * 0.98),
        (m.z_chin + 0.02, m.neck_radius * 0.92, m.neck_radius * 0.94),
        ]
    if neck_rings is not None:
        neck_weights = [{"neck": 1.0},
                        {"neck": 0.8, "head": 0.2},
                        {"neck": 0.5, "head": 0.5}]
        neck_rings, neck_weights = _subdivide(
            neck_rings, neck_weights, d["ring_subdiv"])
        obj, ring_idx = make_loft(
            ctx, "Neck", vertical_sections(neck_rings),
            d["limb_sides"])
        plan_weights(ctx, obj, ring_weights(
            ring_idx, neck_weights, len(obj.data.vertices)))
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
            _procedure_shape(ctx, obj, "limb")  # v23 artist drags
            plan_weights(ctx, obj, ring_weights(
                ring_idx, limb_weights, len(obj.data.vertices)))
            ctx["material_of"][obj.name] = "skin"


def _board_head_mesh(ctx):
    """Board head v24: distinct anatomical volumes.

    Named columns (socket, cheekbone turn, temple, jaw-angle)
    crossed with anatomical rings (chin box, jaw angle, muzzle,
    cheek hollow, cheekbone, socket, brow shelf, cranium);
    every vertex has its own x/y so no region is flattened to
    a common front plane (v22 _flatten_planes root cause, see
    character_factory/HEAD_CORRECTION.md). Flat-shaded.
    """
    m = ctx["m"]
    plan = head_planes(m)
    obj = make_custom_mesh(ctx, "Head", plan["verts"],
                           plan["faces"])
    weights = [{"head": 1.0 - w, "jaw": w} if w else {"head": 1.0}
               for w in plan["jaw_weights"]]
    plan_weights(ctx, obj, weights)
    ctx["material_of"]["Head"] = "skin"
    print(f"    head: anatomical volumes "
          f"{plan['vertex_count']}v/{plan['face_count']}f, "
          f"volumes {','.join(plan['volumes'])}")
    return obj


def _head_mesh(ctx):
    """Head with real planes (v4 G20): shaped superellipse sections.

    Board mode delegates to the subdivided-cube construction
    above (v21); the section loft below is the smooth legacy head,
    unchanged. Each level: (z fraction above chin, half-width,
    half-depth, front y-shift). Widths come from measured
    cheek/jaw/head dims; the superellipse exponent flattens the
    face front and sides so forehead/brow/cheek/jaw read as
    planes, not an ellipsoid. Front is -Y. Top vertex sits
    exactly at z_crown (validation).
    """
    m = ctx["m"]
    if m.style_mode == "board":
        return _board_head_mesh(ctx)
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
            _ex, _ey = (0.78, 0.85)
            x = math.copysign(abs(sx) ** _ex, sx) * half_w
            y = math.copysign(abs(cy) ** _ey, cy) * half_d + y_shift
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


def _face_front_y(m, z_frac, x=0.0):
    """Face-surface y at a head-height fraction (front -Y).

    Board mode SAMPLES the deformed subdiv-cube mesh at the
    feature's own x (head.front_y_at ray cast), so eyes sit
    in the socket dent and brows on the shelf the pulls made.
    Smooth legacy keeps its section-loft profile.
    """
    if m.style_mode == "board":
        return front_y_at(m, z_frac, x)
    # Matches _head_mesh depth profile at the feature heights.
    depth_scale = 0.80 + 0.20 * min(1.0, z_frac / 0.63)
    return -m.head_depth / 2 * depth_scale


def step_03_head_face(ctx):
    m = ctx["m"]
    _head_mesh(ctx)
    hh = m.head_height
    eye_front_y = _face_front_y(m, 0.53, m.eye_center_x)
    brow_raise = m.brow_height_offset * hh

    for side, sign in (("L", 1), ("R", -1)):
        ex = sign * m.eye_center_x
        # --- Eye INSET + ANGULAR (G21/G29): almond prism set into
        # the face plane, pointed corners like the board; big iris
        # only eye_protrusion proud. v4 ellipsoid read small/droopy.
        ew, eh = m.eye_width / 2, m.eye_height / 2 * m.eyelid_openness
        # v20 almond: 8 points, curved lid lines, corners
        # only slightly pointed (6-point version read diamond).
        almond = [(-1.0, 0.02), (-0.72, 0.55), (-0.25, 0.88),
                  (0.35, 0.92), (0.85, 0.45), (1.0, 0.05),
                  (0.60, -0.62), (0.0, -0.92), (-0.60, -0.68)]
        verts, faces = [], []
        for depth in (-0.001, m.eye_inset_depth):
            for fx, fz in almond:
                vx, vz = ex + sign * fx * ew, m.eye_z + fz * eh
                # v24 board: eye wraps the socket hollow -- each
                # almond point samples the head surface at its
                # own x/z (was one flat front plane for all).
                vy = (surface_y_at(m, vx, vz) + depth
                      if m.style_mode == "board"
                      else eye_front_y + depth)
                verts.append((vx, vy, vz))
        n = len(almond)
        faces.append(tuple(range(n - 1, -1, -1)))
        faces.append(tuple(range(n, 2 * n)))
        for i in range(n):
            j = (i + 1) % n
            faces.append((i, j, n + j, n + i))
        white = make_custom_mesh(ctx, f"EyeWhite.{side}", verts, faces)
        plan_weights(ctx, white, uniform_weights(white, "head"))
        ctx["material_of"][white.name] = "eye_white"

        # v25: socket surface curves forward toward the nose,
        # burying the iris inner half so it read at the outer
        # corner. Board iris seats on the FORWARD surface at
        # its inner edge, centred in the almond.
        _board_eye = m.style_mode == "board"
        iris_y = (surface_y_at(
            m, ex - sign * m.iris_width / 2, m.eye_z) - 0.0005
            if _board_eye
            else eye_front_y - m.eye_protrusion * 0.4)
        iris = make_ellipsoid(
            ctx, f"Iris.{side}",
            (ex, iris_y, m.eye_z),
            (m.iris_width / 2 * (0.80 if _board_eye else 1.0),
             m.eye_protrusion * 1.6,
             m.iris_height / 2 * m.eyelid_openness
             * (0.85 if _board_eye else 1.0)))
        plan_weights(ctx, iris, uniform_weights(iris, "head"))
        ctx["material_of"][iris.name] = "eyes"
        if ctx["features"]["face_detail"]:
            # v8 eye detail: dark limbal ring behind iris edge,
            # pupil, catchlight — board eyes are glossy/modelled.
            ring = make_ellipsoid(
                ctx, f"IrisRing.{side}",
                (ex, iris_y + m.eye_protrusion * 0.2, m.eye_z),
                (m.iris_width * 0.56, m.eye_protrusion * 1.2,
                 m.iris_height * 0.56 * m.eyelid_openness))
            _detail(ctx, ring.name, ring, "pupil", "head")
            pupil = make_ellipsoid(
                ctx, f"Pupil.{side}",
                (ex, iris_y - m.eye_protrusion * 0.7, m.eye_z),
                (m.iris_width * 0.20, m.eye_protrusion * 0.9,
                 m.iris_height * 0.24 * m.eyelid_openness))
            _detail(ctx, pupil.name, pupil, "pupil", "head")
            hl = make_ellipsoid(
                ctx, f"EyeHighlight.{side}",
                (ex - sign * m.iris_width * 0.16,
                 iris_y - m.eye_protrusion * 1.4,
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
        _board = m.style_mode == "board"
        _lid_pts = [(-0.92, 0.30), (-0.55, 0.78), (0.0, 0.98),
                    (0.55, 0.88), (0.95, 0.38)] if _board else \
            [(-0.88, 0.95), (0.0, 1.10), (0.88, 0.82)]
        lid_sections = []
        for fx, fz in _lid_pts:
            vx, vz = ex + sign * fx * ew, m.eye_z + fz * eh
            vy = (surface_y_at(m, vx, vz) - 0.0015 if _board
                  else eye_front_y + 0.003)
            lid_sections.append(
                ((vx, vy, vz),
                 m.eye_height * (0.07 if _board else 0.05),
                 0.0032 if _board else 0.0019))
        lid, lid_rings = tapered_tube(
            ctx, f"Eyelid.{side}", lid_sections,
            Vector((0, 0, 1)), Vector((0, 1, 0)))
        plan_weights(ctx, lid, ring_weights(
            lid_rings, [{"head": 1.0}] * len(lid_rings),
            len(lid.data.vertices)))
        ctx["material_of"][lid.name] = "skin"
        if _board:
            # Lower lid rim: infraorbital edge under the eye.
            low_sections = []
            for fx, fz in ((-0.85, -0.42), (-0.4, -0.82),
                           (0.1, -0.95), (0.6, -0.72),
                           (0.92, -0.30)):
                vx, vz = ex + sign * fx * ew, m.eye_z + fz * eh
                low_sections.append(
                    ((vx, surface_y_at(m, vx, vz) - 0.0012, vz),
                     m.eye_height * 0.07, 0.0026))
            low, low_rings = tapered_tube(
                ctx, f"LowerEyelid.{side}", low_sections,
                Vector((0, 0, 1)), Vector((0, 1, 0)))
            plan_weights(ctx, low, ring_weights(
                low_rings, [{"head": 1.0}] * len(low_rings),
                len(low.data.vertices)))
            ctx["material_of"][low.name] = "skin"

        # --- Brow (G29): thick tapered wedge close above the eye,
        # resting slope (inner high, outer low) + expression angle.
        brow_y = _face_front_y(m, 0.605, m.eye_center_x) - 0.002

        def _brow_y_at(bx, bz):
            # v24 board: brow follows the shelf at its own x/z.
            if m.style_mode == "board":
                return surface_y_at(m, bx, bz) - 0.002
            return brow_y
        inner_dz = math.tan(math.radians(
            m.brow_angle_deg + m.brow_base_angle_deg)) * m.brow_width * 0.5
        # v34 reference: very thick STRAIGHT horizontal
        # black bars (v25 thin sloped brows read sad).
        _bt = 0.78 if m.style_mode == "board" else 1.0
        if m.style_mode == "board":
            inner_dz = 0.0
        brow, brow_rings = tapered_tube(ctx, f"Brow.{side}", [
            ((ex - sign * m.brow_width * 0.48,
              _brow_y_at(ex - sign * m.brow_width * 0.48,
                         m.brow_z + brow_raise + inner_dz),
              m.brow_z + brow_raise + inner_dz),
             m.brow_thickness * 0.50 * _bt, 0.0045),
            ((ex - sign * m.brow_width * 0.10,
              _brow_y_at(ex - sign * m.brow_width * 0.10,
                         m.brow_z + brow_raise),
              m.brow_z + brow_raise + inner_dz * 0.35
              + m.brow_arch * 0.7),
             m.brow_thickness * 0.48 * _bt, 0.005),
            ((ex + sign * m.brow_width * 0.34,
              _brow_y_at(ex + sign * m.brow_width * 0.34,
                         m.brow_z + brow_raise - hh * (0.004 if _bt < 1 else 0.014)),
              m.brow_z + brow_raise - hh * (0.004 if _bt < 1 else 0.014) + (0.0 if _bt < 1 else m.brow_arch)),
             m.brow_thickness * 0.36 * _bt, 0.004),
            ((ex + sign * m.brow_width * 0.52,
              _brow_y_at(ex + sign * m.brow_width * 0.52,
                         m.brow_z + brow_raise - hh * (0.008 if _bt < 1 else 0.036)),
              m.brow_z + brow_raise - hh * (0.008 if _bt < 1 else 0.036)),
             m.brow_thickness * (0.40 if _bt < 1 else 0.16) * _bt, 0.004),
        ], Vector((0, 0, 1)), Vector((0, 1, 0)))
        plan_weights(ctx, brow, ring_weights(
            brow_rings, [{"head": 1.0}] * len(brow_rings),
            len(brow.data.vertices)))
        ctx["material_of"][brow.name] = "hair"

        # --- Ear (G33): smaller, tucked against skull, shaped.
        # v21 board: ear seats on the deformed mesh's temple
        # landmark, narrower than head_width/2; legacy x would
        # float the ear off the subdiv blob's side.
        if m.style_mode == "board":
            temple_x = head_planes(m)["landmarks"]["temple_mid"][0]
            # v25: side wall tapers at ear height; seat ear
            # into it instead of floating off the temple width.
            # v34 ear proud of the side wall, not an oval
            # cap sunk into it (reference ear is prominent).
            ear_cx = min(temple_x + 0.002, m.head_width * 0.465)
        else:
            ear_cx = m.head_width / 2 - 0.009
        if m.style_mode == "board":
            # v36 simple prominent oval ear + recessed
            # inner oval (head.ear_mesh); v35 folded loops
            # removed. One quad-loop mesh, skin material.
            _ear = ear_mesh(m, sign, ear_cx)
            ear = make_custom_mesh(ctx, f"Ear.{side}",
                                   _ear["verts"],
                                   _ear["faces"])
            plan_weights(ctx, ear, uniform_weights(ear, "head"))
            ctx["material_of"][ear.name] = "skin"
        else:
            ear = make_ellipsoid(
                ctx, f"Ear.{side}",
                (sign * ear_cx, m.head_depth * 0.04, m.ear_z),
                ((0.010 if m.style_mode == "board" else 0.0075),
                 m.ear_width / 2, m.ear_height / 2))
            plan_weights(ctx, ear, uniform_weights(ear, "head"))
            ctx["material_of"][ear.name] = "skin"
            inner = make_ellipsoid(
                ctx, f"EarInner.{side}",
                (sign * (ear_cx + (0.013 if m.style_mode == "board" else 0.008)), m.head_depth * 0.035,
                 m.ear_z + m.ear_height * 0.05),
                (0.0035, m.ear_width * 0.26, m.ear_height * 0.28))
            plan_weights(ctx, inner, uniform_weights(inner, "head"))
            ctx["material_of"][inner.name] = "skin_shadow"
            if ctx["features"]["face_detail"] >= 2:
                # Helix rim: arc tube around the ear top/back edge.
                arc = []
                for deg in (-70, -30, 15, 60, 105, 145):
                    a = math.radians(deg)
                    arc.append(((sign * (ear_cx + (0.011 if m.style_mode == "board" else 0.005)),
                                 m.head_depth * 0.04
                                 + math.sin(a) * m.ear_width * 0.48,
                                 m.ear_z + math.cos(a) * m.ear_height * 0.48),
                                (0.005 if m.style_mode == "board" else 0.0032),
                                (0.005 if m.style_mode == "board" else 0.0032)))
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
    # v22 board: wider integrated nose (v21 narrow wedge);
    # bridge/tip/base all broader, base flares widest.
    _nose_w = ((0.44, 0.60, 0.80, 1.10, 0.96)
               if m.style_mode == "board"
               else (0.30, 0.44, 0.62, 1.00, 0.82))
    for (z, proj_scale), w_scale in zip((
            (m.nose_bridge_z, 0.16),
            ((m.nose_bridge_z + m.nose_tip_z) / 2, 0.58),
            (m.nose_tip_z, 1.00),
            (m.nose_base_z, 0.60),
            (m.nose_base_z - hh * 0.022, 0.28)), _nose_w):
        front = _face_front_y(m, (z - m.z_chin) / hh)
        depth = m.nose_projection * proj_scale + 0.012  # sunk root
        nose_sections.append((
            Vector((0, front - m.nose_projection * proj_scale + depth / 2, z)),
            m.nose_width / 2 * w_scale, depth / 2,
            Vector((1, 0, 0)), Vector((0, 1, 0))))
    if m.style_mode == "board":
        # v24: integrated nose volume (bridge/side walls/tip/
        # wings/underside) from head.nose_mesh, root sunk into
        # the maxilla -- not an elliptical loft on the plane.
        _nose = nose_mesh(m)
        nose = make_custom_mesh(ctx, "Nose", _nose["verts"],
                                _nose["faces"])
        plan_weights(ctx, nose, uniform_weights(nose, "head"))
    else:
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
    if m.style_mode == "board":
        mouth_w *= 0.72  # v34 thin straight mouth (was pink slab)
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
            if m.style_mode == "board":
                # v22: sample surface at the lip's OWN x.
                # Centre-y + 22mm corner setback buried the
                # corners 7mm inside the subdiv head, so a
                # 40%-of-head mouth rendered tiny (Bruk v21).
                y = _face_front_y(m, 0.21, x) - 0.0015
            else:
                y = _face_front_y(m, 0.21) \
                    + abs(t) ** 1.5 * 0.022 - 0.001
            r = radius * (1.0 - 0.35 * abs(t))
            sections.append(((x, y, z), r, r * 0.72))
        obj, rings = tapered_tube(ctx, name, sections,
                                  Vector((0, 0, 1)), Vector((0, 1, 0)))
        plan_weights(ctx, obj, ring_weights(
            rings, [{"jaw": 1.0}] * len(rings), len(obj.data.vertices)))
        ctx["material_of"][name] = material

    _lip_f = 0.38 if m.style_mode == "board" else 1.0
    lip("UpperLip", m.mouth_z + m.mouth_height * (0.10 if _lip_f < 1 else 0.24),
        m.mouth_height * 0.27 * _lip_f, "lips")
    lip("LowerLip", m.mouth_z - m.mouth_height * (0.12 if _lip_f < 1 else 0.26) - open_drop,
        m.mouth_height * 0.33 * _lip_f, "lips")
    lip("MouthLine", m.mouth_z - open_drop * 0.35,
        m.mouth_height * (0.16 if _lip_f < 1 else 0.10), "eyes")
    # v17 expression detail: board grin shows a teeth band;
    # disgust/angry wrinkle the nose bridge (short strips).
    if m.teeth_show > 0.05:
        teeth = make_box(
            ctx, "Teeth",
            (0, _face_front_y(m, 0.21) - 0.001,
             m.mouth_z - open_drop * 0.30),
            (mouth_w * 0.62 * m.teeth_show, 0.004,
             m.mouth_height * 0.42))
        plan_weights(ctx, teeth, uniform_weights(teeth, "jaw"))
        ctx["material_of"]["Teeth"] = "eye_white"
    if m.nose_wrinkle > 0.05:
        for i, dz in enumerate((0.0, hh * 0.022)):
            _strip(ctx, f"NoseWrinkle{i}", [
                (-m.nose_width * 0.42,
                 _face_front_y(m, 0.50) - m.nose_projection * 0.42,
                 m.nose_tip_z + hh * 0.055 + dz),
                (0, _face_front_y(m, 0.50)
                 - m.nose_projection * 0.55,
                 m.nose_tip_z + hh * 0.065 + dz),
                (m.nose_width * 0.42,
                 _face_front_y(m, 0.50) - m.nose_projection * 0.42,
                 m.nose_tip_z + hh * 0.055 + dz)],
                0.0016 * m.nose_wrinkle + 0.0006,
                "skin_shadow", "head")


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



# Garment-detail helpers (used by steps 07-10; _band also
# by _stitch_band, resolved at call time as before).

def _torso_weights(m, z):
    """Garment ring weights = skin weights at that height (v10).

    Pro workflow transfers body weights to the duplicated garment
    faces; here torso_skin_weights_at is exact at skin stations
    and interpolates like loft subdivision between them. The old
    coarse z-band table disagreed with the skin at ring heights.
    """
    return torso_skin_weights_at(m, z)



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
    # v36: board hair front/side quads; diagonals only
    # back/top. v33: 4 large bands with diagonal
    # sweep flow (hair_mesh_faces, shared with the coverage
    # audit); smooth legacy keeps its quad loft.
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
    obj = make_custom_mesh(ctx, "Hair", verts, faces)
    plan_weights(ctx, obj, uniform_weights(obj, "head"))
    apply_rig(ctx, obj)
    ctx["material_of"]["Hair"] = "hair"
    return obj


# v17 board facial-hair variants: (wrap, length HH below
# chin, shell offset m, top-edge drop scale). Stubble is a
# thin close shell; boxed is trimmed/short; chinstrap is a
# narrow jaw line (wrap small, top edge low at sides).
_FACIAL_HAIR_PARAMS = {
    "stubble": (0.95, 0.03, 0.003, 1.0),
    "short_beard": (1.0, 0.06, 0.008, 1.0),
    "beard": (1.0, 0.10, 0.010, 1.0),
    "full_beard": (1.0, 0.16, 0.014, 1.05),
    "boxed_beard": (0.92, 0.05, 0.007, 0.92),
    "chinstrap": (0.80, 0.04, 0.006, 0.55),
    "goatee": (0.55, 0.07, 0.008, 1.0),
}


def _facial_hair(ctx):
    m = ctx["m"]
    hh = m.head_height
    if m.facial_hair in ("moustache", "beard", "goatee",
                         "short_beard", "full_beard",
                         "boxed_beard"):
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
    if m.facial_hair in _FACIAL_HAIR_PARAMS:
        # Jaw mass: angle grid from sideburn/cheek down to chin.
        # Beard wraps the jaw; goatee narrows to chin+mouth
        # frame; stubble/chinstrap are thin trimmed shells.
        sides = _density(ctx)["head_sides"]
        wrap, length_hh, shell_off, top_scale = \
            _FACIAL_HAIR_PARAMS[m.facial_hair]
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
                         * top_scale
                         + (1 - wrap) * frontness * hh * 0.10)
                if m.facial_hair == "goatee" and abs(dx) > 0.72:
                    top_z = m.jaw_z  # goatee stops before the jaw sides
                if m.facial_hair == "chinstrap":
                    # Narrow band following the jaw line only.
                    top_z = m.jaw_z + hh * 0.05 \
                        - frontness * hh * 0.10
                bottom_z = m.z_chin - hh * length_hh
                z = top_z + (bottom_z - top_z) * frac
                half_w = (m.jaw_half_width + shell_off) * scale \
                    * (1.0 - (1 - wrap) * abs(dx) * 0.35)
                half_d = m.head_depth / 2 * 0.92 * scale \
                    + shell_off * 0.8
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
                      m.z_chin - hh * (length_hh + 0.02)))
        for i in range(sides):
            faces.append((c, rings[-1][(i + 1) % sides], rings[-1][i]))
        beard = make_custom_mesh(
            ctx, "FacialHair", verts, faces)
        _solidify(beard)
        plan_weights(ctx, beard, ring_weights(
            rings, [{"jaw": 1.0}] * len(rings), len(verts)))
        apply_rig(ctx, beard)
        ctx["material_of"][beard.name] = "hair"


def _accessory(ctx):
    m = ctx["m"]
    if m.accessory in ("glasses", "sunglasses"):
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
        if m.accessory == "sunglasses":
            # Board sunglasses: dark solid lenses in the frame.
            for side, sign in (("L", 1), ("R", -1)):
                lens = make_box(
                    ctx, f"SunglassLens.{side}",
                    (sign * m.eye_center_x, eye_y + 0.001,
                     m.eye_z),
                    (rw * 1.9, 0.003, rh * 1.9))
                plan_weights(ctx, lens,
                             uniform_weights(lens, "head"))
                apply_rig(ctx, lens)
                ctx["material_of"][lens.name] = "pupil"
    elif m.accessory in ("cap", "beanie"):
        hair = ctx["wardrobe"].hair
        # Crown: cap shell in cap colour, sitting over the hairline.
        crown, rings = None, None
        sides = _density(ctx)["head_sides"]
        verts, faces, ring_idx = [], [], []
        base_z = m.z_chin + m.head_height * (
            0.66 if m.accessory == "beanie" else 0.72)
        top_z = m.z_crown + m.head_height * (
            0.07 if m.accessory == "beanie" else 0.10)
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
        if m.accessory == "beanie":
            # Ribbed band around the beanie edge, no brim.
            band, band_rings = make_loft(
                ctx, "BeanieBand", vertical_sections([
                    (base_z - 0.004, m.head_width / 2 + 0.016,
                     m.head_depth / 2 + 0.016),
                    (base_z + 0.030, m.head_width / 2 + 0.015,
                     m.head_depth / 2 + 0.015)]),
                sides, cap_start=False, cap_end=False)
            _solidify(band)
            plan_weights(ctx, band, ring_weights(
                band_rings, [{"head": 1.0}] * 2,
                len(band.data.vertices)))
            apply_rig(ctx, band)
            ctx["material_of"]["BeanieBand"] = "cap"
            return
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
    elif m.accessory == "headphones":
        # Board headphones: band arc over the crown + ear cups.
        arc = []
        for deg in range(-78, 79, 13):
            a = math.radians(deg)
            arc.append(((math.sin(a) * (m.head_width / 2 + 0.018),
                         m.head_depth * 0.02,
                         m.ear_z + math.cos(a)
                         * (m.head_height * 0.52)),
                        0.009, 0.005))
        band, band_rings = tapered_tube(
            ctx, "HeadphoneBand", arc,
            Vector((0, 1, 0)), Vector((1, 0, 0)), sides=8)
        plan_weights(ctx, band, ring_weights(
            band_rings, [{"head": 1.0}] * len(arc),
            len(band.data.vertices)))
        apply_rig(ctx, band)
        ctx["material_of"]["HeadphoneBand"] = "glasses"
        for side, sign in (("L", 1), ("R", -1)):
            cup = make_ellipsoid(
                ctx, f"HeadphoneCup.{side}",
                (sign * (m.head_width / 2 + 0.014),
                 m.head_depth * 0.02, m.ear_z),
                (0.020, m.ear_width * 0.85, m.ear_height * 0.72))
            plan_weights(ctx, cup, uniform_weights(cup, "head"))
            apply_rig(ctx, cup)
            ctx["material_of"][cup.name] = "glasses"
            pad = make_ellipsoid(
                ctx, f"HeadphonePad.{side}",
                (sign * (m.head_width / 2 + 0.002),
                 m.head_depth * 0.02, m.ear_z),
                (0.010, m.ear_width * 0.62, m.ear_height * 0.52))
            plan_weights(ctx, pad, uniform_weights(pad, "head"))
            apply_rig(ctx, pad)
            ctx["material_of"][pad.name] = "cap"


def _hair_extras(ctx):
    """v17 board hair geometry beyond the continuous loft.

    curly: bump clusters over crown/sides; quiff: front mass;
    wavy: side wave masses; side_part: parting groove strip;
    slick: back-swept groove strips; long: back + side panels
    falling past the shoulders. All measured from head dims,
    head-weighted, hair material.
    """
    m, hair = ctx["m"], ctx["wardrobe"].hair
    style, hh = m.hair_style, m.head_height
    if style == "curly":
        bumps = []
        for ring_i, (z_frac, radius_frac, count) in enumerate((
                (0.98, 0.72, 7), (1.06, 0.55, 6), (0.88, 0.92, 8))):
            for i in range(count):
                a = 2 * math.pi * (i + ring_i * 0.37) / count
                if math.cos(a) > 0.86 and z_frac < 0.95:
                    continue  # keep the fringe line open
                bumps.append((
                    math.sin(a) * m.head_width / 2 * radius_frac,
                    -math.cos(a) * m.head_depth / 2 * radius_frac,
                    m.z_chin + hh * z_frac))
        for i, center in enumerate(bumps):
            r = m.head_width * 0.16
            bump = make_ellipsoid(ctx, f"HairCurl{i}", center,
                                  (r, r * 0.9, r * 0.85))
            plan_weights(ctx, bump, uniform_weights(bump, "head"))
            apply_rig(ctx, bump)
            ctx["material_of"][bump.name] = "hair"
    elif style == "quiff" and m.style_mode != "board":
        # v33 board quiff volume lives in the triangulated
        # hair mesh itself; an ellipsoid mass would blob it.
        mass = make_ellipsoid(
            ctx, "HairQuiff",
            (0, -m.head_depth * 0.30,
             m.z_crown + hair.volume_height * 0.42),
            (m.head_width * 0.40, m.head_depth * 0.30,
             hair.volume_height * 0.62))
        plan_weights(ctx, mass, uniform_weights(mass, "head"))
        apply_rig(ctx, mass)
        ctx["material_of"]["HairQuiff"] = "hair"
    elif style == "wavy":
        for side, sign in (("L", 1), ("R", -1)):
            for i, z_frac in enumerate((0.92, 0.78, 0.64)):
                wave = make_ellipsoid(
                    ctx, f"HairWave.{side}{i}",
                    (sign * m.head_width * 0.47,
                     -m.head_depth * (0.18 - i * 0.16),
                     m.z_chin + hh * z_frac),
                    (m.head_width * 0.13, m.head_depth * 0.20,
                     hh * 0.10))
                plan_weights(ctx, wave,
                             uniform_weights(wave, "head"))
                apply_rig(ctx, wave)
                ctx["material_of"][wave.name] = "hair"
    elif style == "side_part":
        _strip(ctx, "HairPart", [
            (-m.head_width * 0.30, -m.head_depth * 0.40,
             m.z_chin + hh * 0.86),
            (-m.head_width * 0.32, -m.head_depth * 0.10,
             m.z_crown + hair.volume_height * 0.55),
            (-m.head_width * 0.30, m.head_depth * 0.28,
             m.z_chin + hh * 0.92)],
            0.0022, "hair_dark", "head")
    elif style == "slick":
        for i, x_frac in enumerate((-0.30, -0.12, 0.06, 0.24)):
            _strip(ctx, f"HairSlick{i}", [
                (m.head_width * x_frac, -m.head_depth * 0.42,
                 m.z_chin + hh * 0.88),
                (m.head_width * x_frac, -m.head_depth * 0.05,
                 m.z_crown + hair.volume_height * 0.60),
                (m.head_width * x_frac, m.head_depth * 0.38,
                 m.z_chin + hh * 0.80)],
                0.0018, "hair_dark", "head")
    elif style == "long":
        # Back panel + side panels to below the shoulders.
        length = hair.tail_length
        back, back_rings = tapered_tube(ctx, "HairLongBack", [
            ((0, m.head_depth * 0.40, m.z_chin + hh * 0.92),
             m.head_width * 0.46, m.head_depth * 0.16),
            ((0, m.head_depth * 0.48, m.z_chin + hh * 0.45),
             m.head_width * 0.48, m.head_depth * 0.15),
            ((0, m.head_depth * 0.46,
              m.z_chin + hh * 0.92 - length * 0.72),
             m.head_width * 0.44, m.head_depth * 0.13),
            ((0, m.head_depth * 0.42,
              m.z_chin + hh * 0.92 - length),
             m.head_width * 0.34, m.head_depth * 0.10),
        ], Vector((1, 0, 0)), Vector((0, 1, 0)), sides=12)
        plan_weights(ctx, back, ring_weights(
            back_rings, [{"head": 0.7, "neck": 0.3},
                         {"head": 0.5, "chest": 0.5},
                         {"chest": 1.0}, {"chest": 1.0}],
            len(back.data.vertices)))
        apply_rig(ctx, back)
        ctx["material_of"]["HairLongBack"] = "hair"
        for side, sign in (("L", 1), ("R", -1)):
            panel, panel_rings = tapered_tube(
                ctx, f"HairLongSide.{side}", [
                    ((sign * m.head_width * 0.48,
                      -m.head_depth * 0.05,
                      m.z_chin + hh * 0.80),
                     m.head_width * 0.10, m.head_depth * 0.22),
                    ((sign * m.head_width * 0.52,
                      -m.head_depth * 0.02,
                      m.z_chin + hh * 0.30),
                     m.head_width * 0.11, m.head_depth * 0.20),
                    ((sign * m.head_width * 0.50, 0.0,
                      m.z_chin + hh * 0.80 - length * 0.78),
                     m.head_width * 0.08, m.head_depth * 0.15),
                ], Vector((1, 0, 0)), Vector((0, 1, 0)), sides=10)
            plan_weights(ctx, panel, ring_weights(
                panel_rings, [{"head": 1.0}, {"head": 0.5,
                                              "chest": 0.5},
                              {"chest": 1.0}],
                len(panel.data.vertices)))
            apply_rig(ctx, panel)
            ctx["material_of"][panel.name] = "hair"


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
            rings_pts, _, _ = hair_surface_points(
                m, hair, rings_t=hair_rings_t(m))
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
    if style != "bald":
        _hair_extras(ctx)
    _facial_hair(ctx)
    _accessory(ctx)
    _mobility(ctx)
    print(f"    hair_style={style} facial_hair={m.facial_hair} "
          f"accessory={m.accessory} expression={m.expression}")


# ---------------------------------------------------------------------------
# Mobility module (wheelchair / cane): pose + prop, geometry locked.
# Joint targets + prop dims come from mobility.py (pure, tested);
# here we only rotate pose bones to those targets and build the
# stylized prop. Props are unrigged scene objects (tracked in
# ctx["prop_objects"], exempt from the step-12 rigged check).
# ---------------------------------------------------------------------------

def _pose_bone(ctx, name, head, tail, ref=(1.0, 0.0, 0.0)):
    """Point a pose bone from head to tail (armature space)."""
    armature = ctx["armature"]
    pb = armature.pose.bones[name]
    y = (Vector(tail) - Vector(head)).normalized()
    x = Vector(ref) - y * Vector(ref).dot(y)
    if x.length < 1e-5:
        x = Vector((0, 1, 0)) - y * y.y
    x.normalize()
    z = x.cross(y)
    mat = Matrix.Identity(4)
    mat.col[0][:3] = x
    mat.col[1][:3] = y
    mat.col[2][:3] = z
    mat.translation = Vector(head)
    pb.rotation_mode = "QUATERNION"
    pb.matrix = mat
    bpy.context.view_layer.update()


def _prop(ctx, obj, material):
    ctx.setdefault("prop_objects", set()).add(obj.name)
    ctx["material_of"][obj.name] = material
    return obj


def _tube_between(ctx, name, a, b, radius, material):
    axis = Vector(b) - Vector(a)
    u, v = _frame(axis)
    mid = tuple((Vector(a) + Vector(b)) / 2)
    obj, _rings = tapered_tube(
        ctx, name, [(tuple(a), radius, radius),
                    (mid, radius, radius),
                    (tuple(b), radius, radius)], u, v, sides=10)
    return _prop(ctx, obj, material)


def _torus_yz(ctx, name, center, radius, tube, material,
              segments=28, tube_sides=8):
    """Wheel torus in the YZ plane (axle along X)."""
    verts, faces = [], []
    for i in range(segments):
        a = 2 * math.pi * i / segments
        cy = center[1] + radius * math.cos(a)
        cz = center[2] + radius * math.sin(a)
        for j in range(tube_sides):
            b = 2 * math.pi * j / tube_sides
            verts.append((center[0] + tube * math.sin(b),
                          cy + tube * math.cos(b) * math.cos(a),
                          cz + tube * math.cos(b) * math.sin(a)))
    for i in range(segments):
        for j in range(tube_sides):
            i2, j2 = (i + 1) % segments, (j + 1) % tube_sides
            faces.append((i * tube_sides + j, i2 * tube_sides + j,
                          i2 * tube_sides + j2, i * tube_sides + j2))
    obj = make_custom_mesh(ctx, name, verts, faces)
    return _prop(ctx, obj, material)


def _build_wheelchair(ctx, plan):
    m = ctx["m"]
    seat, back = plan["seat"], plan["backrest"]
    wheel, caster, foot = plan["wheel"], plan["caster"], plan["footrest"]
    _prop(ctx, make_box(ctx, "WheelchairSeat", seat["center"],
                        seat["size"]), "mobility_seat")
    _prop(ctx, make_box(ctx, "WheelchairBack", back["center"],
                        back["size"]), "mobility_seat")
    for side, sign in (("L", 1), ("R", -1)):
        wx = sign * wheel["x"]
        centre = (wx, wheel["center_y"], wheel["center_z"])
        _torus_yz(ctx, f"WheelchairWheel.{side}", centre,
                  wheel["radius"], 0.018, "mobility_seat")
        _torus_yz(ctx, f"WheelchairPushRim.{side}",
                  (wx + sign * 0.028, wheel["center_y"],
                   wheel["center_z"]),
                  wheel["radius"] * 0.88, 0.008, "mobility_frame")
        for k in range(6):
            a = math.pi * k / 3
            rim = (wx, wheel["center_y"]
                   + wheel["radius"] * math.cos(a),
                   wheel["center_z"]
                   + wheel["radius"] * math.sin(a))
            _tube_between(ctx, f"WheelchairSpoke{k}.{side}",
                          centre, rim, 0.005, "mobility_frame")
        _prop(ctx, make_ellipsoid(ctx, f"WheelchairHub.{side}",
                                  centre, (0.03, 0.035, 0.035)),
              "mobility_frame")
        cx = sign * caster["x"]
        _torus_yz(ctx, f"WheelchairCaster.{side}",
                  (cx, caster["center_y"], caster["center_z"]),
                  caster["radius"], 0.016, "mobility_seat",
                  segments=18)
        seat_side = (sign * (m.hip_width / 2 + 0.03), 0.0,
                     seat["top_z"] - 0.03)
        _tube_between(ctx, f"WheelchairFrameFront.{side}", seat_side,
                      (cx, caster["center_y"],
                       caster["center_z"] + caster["radius"]),
                      0.014, "mobility_frame")
        _tube_between(ctx, f"WheelchairFrameRear.{side}", seat_side,
                      centre, 0.014, "mobility_frame")
        _tube_between(ctx, f"WheelchairBackPost.{side}",
                      (sign * (m.hip_width / 2 + 0.02),
                       back["center"][1], seat["top_z"]),
                      (sign * (m.hip_width / 2 + 0.02),
                       back["center"][1] + 0.03,
                       plan["push_handle_z"]),
                      0.013, "mobility_frame")
        _tube_between(ctx, f"WheelchairPushHandle.{side}",
                      (sign * (m.hip_width / 2 + 0.02),
                       back["center"][1] + 0.03,
                       plan["push_handle_z"]),
                      (sign * (m.hip_width / 2 + 0.02),
                       back["center"][1] + 0.13,
                       plan["push_handle_z"]),
                      0.016, "mobility_seat")
        _prop(ctx, make_box(
            ctx, f"WheelchairArmrest.{side}",
            (sign * (m.hip_width / 2 + 0.055), -0.02,
             plan["armrest_z"]), (0.05, 0.30, 0.03)),
            "mobility_seat")
        _prop(ctx, make_box(
            ctx, f"WheelchairFootrest.{side}",
            (sign * foot["x"], foot["center_y"], foot["z"]),
            foot["size"]), "mobility_frame")
        _tube_between(ctx, f"WheelchairFootSupport.{side}",
                      (sign * foot["x"], foot["center_y"] + 0.10,
                       foot["z"]),
                      (cx, caster["center_y"],
                       caster["center_z"] + caster["radius"]),
                      0.011, "mobility_frame")


def _build_cane(ctx, plan):
    cane = plan["cane"]
    top, tip = cane["top"], cane["tip"]
    _tube_between(ctx, "CaneShaft", tip, top,
                  cane["shaft_radius"], "cane_wood")
    # Crook handle: arc above the grip, curving toward the body.
    r = cane["handle_radius"]
    pts = []
    for k in range(7):
        a = math.pi - math.pi * k / 6
        pts.append((top[0] + r + r * math.cos(a), top[1],
                    top[2] + r * math.sin(a)))
    for k in range(len(pts) - 1):
        _tube_between(ctx, f"CaneHandle{k}", pts[k], pts[k + 1],
                      cane["shaft_radius"], "cane_wood")
    _prop(ctx, make_ellipsoid(ctx, "CaneTip",
                              (tip[0], tip[1], 0.012),
                              (0.016, 0.016, 0.014)), "mobility_seat")


def _mobility(ctx):
    """Apply mobility module: pose bones + build prop (step 10).

    Pose only — segment lengths, hand geometry and gait are
    untouched. Torso bones get the plan's hip drop + forward
    lean as one rigid transform of their rest matrices; limb
    bones point at the plan's joint targets parent-first.
    """
    m = ctx["m"]
    plan = mobility_plan(m)
    ctx.setdefault("prop_objects", set())
    if plan is None:
        return
    armature = ctx["armature"]
    lean = math.radians(plan["lean_deg"])
    pivot = Vector((0, 0, m.z_hip))
    transform = (Matrix.Translation((0, 0, -plan["hip_drop_m"]))
                 @ Matrix.Translation(pivot)
                 @ Matrix.Rotation(lean, 4, "X")
                 @ Matrix.Translation(-pivot))
    for name in ("root", "hips", "spine", "chest", "neck", "head",
                 "jaw", "clavicle.L", "clavicle.R"):
        pb = armature.pose.bones[name]
        pb.rotation_mode = "QUATERNION"
        pb.matrix = transform @ armature.data.bones[name].matrix_local
        bpy.context.view_layer.update()
    joints = plan["joints"]
    for side, sign in (("L", 1), ("R", -1)):
        if f"leg.{side}" in joints:
            leg = joints[f"leg.{side}"]
            _pose_bone(ctx, f"thigh.{side}", leg["hip"], leg["knee"])
            _pose_bone(ctx, f"shin.{side}", leg["knee"], leg["ankle"])
            toe = (leg["ankle"][0],
                   leg["ankle"][1] - m.foot_length * 0.62,
                   m.foot_height * 0.45)
            _pose_bone(ctx, f"foot.{side}", leg["ankle"], toe)
        arm = joints[f"arm.{side}"]
        _pose_bone(ctx, f"upper_arm.{side}", arm["shoulder"],
                   arm["elbow"], ref=(sign, 0, 0))
        _pose_bone(ctx, f"forearm.{side}", arm["elbow"], arm["wrist"],
                   ref=(sign, 0, 0))
        if plan["mobility"] == "wheelchair":
            hand_dir = Vector((0, -0.7, -0.7)).normalized()
        elif side == "R":
            hand_dir = Vector((0, -0.15, -1)).normalized()
        else:
            hand_dir = Vector((0, -0.1, -1)).normalized()
        _pose_bone(ctx, f"hand.{side}", arm["wrist"],
                   tuple(Vector(arm["wrist"])
                         + hand_dir * m.hand_length),
                   ref=(sign, 0, 0))
    if plan["mobility"] == "wheelchair":
        _build_wheelchair(ctx, plan)
    else:
        _build_cane(ctx, plan)
    print(f"    mobility={plan['mobility']} "
          f"hip_drop={plan['hip_drop_m']:.3f}m "
          f"lean={plan['lean_deg']}deg "
          f"props={len(ctx['prop_objects'])}")



