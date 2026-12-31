"""Blender builder: executes plan.py step by step. Runs INSIDE Blender.

Usage (from repo root):
    blender --background --python character_factory/blender_build.py -- \
        --spec character_factory/example_spec.json --out build_output/hero

Design rules honoured here:
* Low-poly faceted style BY CONSTRUCTION (lofted elliptical rings,
  10-12 sides, flat shading) — no MakeHuman mesh, no decimation.
* Every dimension comes from measurements.py / wardrobe.py. This file
  contains shape *profiles* (e.g. head ring scale factors) but no body
  measurements of its own.
* Garments are lofted from wardrobe specs (body dims + ease), never
  copied from body faces.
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
"""

from __future__ import annotations

import argparse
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
from mathutils import Vector  # noqa: E402

from character_factory.measurements import measure  # noqa: E402
from character_factory.plan import PLAN, validate_plan  # noqa: E402
from character_factory.wardrobe import wardrobe_for  # noqa: E402

# Ring resolutions: low-poly by construction.
TORSO_SIDES = 16  # v5 G35: soften armor facets
HEAD_SIDES = 12
LIMB_SIDES = 10
GARMENT_SIDES = 16  # v5 G35

DEFAULT_COLORS = {
    "skin": "#c98e6a",
    "shirt": "#3f6fb5",
    "pants": "#333a45",
    "shoes": "#222222",
    "hair": "#2b1d12",
    "eyes": "#1a1a1a",
    "eye_white": "#f2ede6",
    "skin_shadow": "#a8744f",
    "lips": "#a85d5d",
    "glasses": "#1c1c22",
    "cap": "#35507a",
}


# ---------------------------------------------------------------------------
# Small mesh helpers (lofts and boxes from explicit dimensions)
# ---------------------------------------------------------------------------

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
        poly.use_smooth = False  # faceted style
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
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=12, ring_count=8, radius=1.0, location=center)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    # Move from scene collection into our character collection.
    for coll in list(obj.users_collection):
        coll.objects.unlink(obj)
    ctx["collection"].objects.link(obj)
    for poly in obj.data.polygons:
        poly.use_smooth = False
    ctx["objects"][name] = obj
    return obj


def make_custom_mesh(ctx, name, verts, faces):
    """Faceted mesh from explicit verts/faces (v4 head/hair masses)."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in verts], [], faces)
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = False
    obj = bpy.data.objects.new(name, mesh)
    ctx["collection"].objects.link(obj)
    ctx["objects"][name] = obj
    return obj


def tapered_tube(ctx, name, centers_radii, u, v, sides=8):
    """Loft along arbitrary centres with elliptical radii (u, v axes).

    centers_radii: [(center, radius_u, radius_v), ...]. Used for
    brows, lips, moustache wings — features that follow a curve and
    taper, instead of floating boxes (v4 gaps G21/G23).
    """
    sections = [(Vector(c), ru, rv, u, v) for c, ru, rv in centers_radii]
    return make_loft(ctx, name, sections, sides)


def plan_weights(ctx, obj, per_vertex):
    """Record skin weights to apply in step 06 (or immediately)."""
    ctx["weight_plans"][obj.name] = per_vertex


def ring_weights(rings, ring_bone_weights, total_verts):
    """Expand per-ring {bone: weight} dicts to per-vertex dicts."""
    per_vertex = [dict() for _ in range(total_verts)]
    for ring, weights in zip(rings, ring_bone_weights):
        for vi in ring:
            per_vertex[vi] = dict(weights)
    return per_vertex


def uniform_weights(obj, bone):
    return [{bone: 1.0} for _ in obj.data.vertices]


def apply_rig(ctx, obj):
    """Apply recorded vertex groups + armature modifier + parenting."""
    per_vertex = ctx["weight_plans"].pop(obj.name, None)
    if per_vertex:
        groups = {}
        for vi, weights in enumerate(per_vertex):
            for bone, w in weights.items():
                if bone not in groups:
                    groups[bone] = obj.vertex_groups.new(name=bone)
                groups[bone].add([vi], w, "REPLACE")
    mod = obj.modifiers.new(name="Armature", type="ARMATURE")
    mod.object = ctx["armature"]
    obj.parent = ctx["armature"]


def mirror(point):
    return (-point[0], point[1], point[2])


def lerp_point(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


# ---------------------------------------------------------------------------
# Steps 01-13 (one function per plan step, in plan order)
# ---------------------------------------------------------------------------

def step_01_measure(ctx):
    ctx["m"] = measure(ctx["spec"])
    ctx["wardrobe"] = wardrobe_for(ctx["m"])
    m = ctx["m"]
    print(f"    height={m.height_m:.3f}m head_units={m.head_units:.2f} "
          f"shoulder_w={m.shoulder_width:.3f} waist_w={m.waist_width:.3f}")


def step_02_body(ctx):
    m = ctx["m"]
    # Torso: crotch -> hip -> waist -> chest -> shoulder -> neck base.
    # v2: trapezius slope — shoulder ring low/narrow, then a slope
    # ring rising to the neck. No square shelf (gap G4).
    rings = [
        # v3: pelvis bottom is a measured field; pants crotch/seat
        # depth is calculated to stay outside it (gap G14).
        (m.pelvis_bottom_z, m.pelvis_bottom_half_width,
         m.pelvis_bottom_half_depth),
        (m.z_hip, m.hip_width / 2, m.hip_depth / 2),
        (m.z_waist, m.waist_width / 2, m.waist_depth / 2),
        (m.z_chest, m.chest_width / 2, m.chest_depth / 2),
        (m.z_shoulder, m.shoulder_width * 0.42, m.chest_depth * 0.44),
        ((m.z_shoulder + m.z_neck_base) / 2,
         m.neck_radius * 1.9, m.neck_radius * 1.55),  # v3: under shirt slope
        (m.z_neck_base, m.neck_radius * 1.45, m.neck_radius * 1.45),
    ]
    obj, ring_idx = make_loft(ctx, "Torso", vertical_sections(rings), TORSO_SIDES)
    plan_weights(ctx, obj, ring_weights(ring_idx, [
        {"hips": 1.0}, {"hips": 0.8, "spine": 0.2}, {"spine": 1.0},
        {"chest": 1.0}, {"chest": 0.85, "neck": 0.15},
        {"chest": 0.5, "neck": 0.5}, {"neck": 1.0},
    ], len(obj.data.vertices)))
    ctx["material_of"]["Torso"] = "skin"

    # Neck.
    obj, ring_idx = make_loft(ctx, "Neck", vertical_sections([
        (m.z_neck_base - 0.02, m.neck_radius, m.neck_radius),
        (m.z_chin + 0.02, m.neck_radius * 0.92, m.neck_radius * 0.92),
    ]), LIMB_SIDES)
    plan_weights(ctx, obj, ring_weights(
        ring_idx, [{"neck": 1.0}, {"neck": 0.5, "head": 0.5}],
        len(obj.data.vertices)))
    ctx["material_of"]["Neck"] = "skin"

    for side, sign in (("L", 1), ("R", -1)):
        sh = m.joint_shoulder if sign > 0 else mirror(m.joint_shoulder)
        el = m.joint_elbow if sign > 0 else mirror(m.joint_elbow)
        wr = m.joint_wrist if sign > 0 else mirror(m.joint_wrist)
        hip = m.joint_hip if sign > 0 else mirror(m.joint_hip)
        knee = m.joint_knee if sign > 0 else mirror(m.joint_knee)
        ankle = m.joint_ankle if sign > 0 else mirror(m.joint_ankle)

        # v2: deltoid cap -> biceps -> elbow narrowing (gap G5).
        obj, ring_idx = make_loft(ctx, f"UpperArm.{side}", limb_sections([
            (sh, m.upper_arm_radius * 1.22),
            (lerp_point(sh, el, 0.28), m.upper_arm_radius * 1.05),
            (lerp_point(sh, el, 0.62), m.upper_arm_radius * 0.92),
            (el, m.elbow_radius),
        ]), LIMB_SIDES)
        plan_weights(ctx, obj, ring_weights(ring_idx, [
            {f"upper_arm.{side}": 0.8, f"clavicle.{side}": 0.2},
            {f"upper_arm.{side}": 1.0},
            {f"upper_arm.{side}": 1.0},
            {f"upper_arm.{side}": 0.5, f"forearm.{side}": 0.5},
        ], len(obj.data.vertices)))
        ctx["material_of"][obj.name] = "skin"

        obj, ring_idx = make_loft(ctx, f"Forearm.{side}", limb_sections([
            (el, m.elbow_radius),
            (lerp_point(el, wr, 0.30), m.forearm_radius),
            (lerp_point(el, wr, 0.70), m.forearm_radius * 0.80),
            (wr, m.wrist_radius),
        ]), LIMB_SIDES)
        plan_weights(ctx, obj, ring_weights(ring_idx, [
            {f"forearm.{side}": 0.6, f"upper_arm.{side}": 0.4},
            {f"forearm.{side}": 1.0},
            {f"forearm.{side}": 1.0},
            {f"forearm.{side}": 0.6, f"hand.{side}": 0.4},
        ], len(obj.data.vertices)))
        ctx["material_of"][obj.name] = "skin"

        # v2: thigh -> above-knee -> knee narrowing (gap G9).
        obj, ring_idx = make_loft(ctx, f"Thigh.{side}", limb_sections([
            (hip, m.thigh_radius * 1.04),
            (lerp_point(hip, knee, 0.42), m.thigh_radius),
            (lerp_point(hip, knee, 0.82), m.knee_radius * 1.18),
            (knee, m.knee_radius),
        ]), LIMB_SIDES)
        plan_weights(ctx, obj, ring_weights(ring_idx, [
            {f"thigh.{side}": 0.85, "hips": 0.15},
            {f"thigh.{side}": 1.0},
            {f"thigh.{side}": 1.0},
            {f"thigh.{side}": 0.5, f"shin.{side}": 0.5},
        ], len(obj.data.vertices)))
        ctx["material_of"][obj.name] = "skin"

        # v2: knee -> calf belly -> ankle taper (calf > knee > ankle).
        obj, ring_idx = make_loft(ctx, f"Shin.{side}", limb_sections([
            (knee, m.knee_radius),
            (lerp_point(knee, ankle, 0.28), m.shin_radius),
            (lerp_point(knee, ankle, 0.62), m.shin_radius * 0.78),
            (ankle, m.ankle_radius),
        ]), LIMB_SIDES)
        plan_weights(ctx, obj, ring_weights(ring_idx, [
            {f"shin.{side}": 0.6, f"thigh.{side}": 0.4},
            {f"shin.{side}": 1.0},
            {f"shin.{side}": 1.0},
            {f"shin.{side}": 0.6, f"foot.{side}": 0.4},
        ], len(obj.data.vertices)))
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
    sides = 16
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
    plan_weights(ctx, obj, ring_weights(
        rings, [{"head": 0.8, "jaw": 0.2}, {"head": 0.85, "jaw": 0.15}]
        + [{"head": 1.0}] * (len(rings) - 2), len(verts)))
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

        # Upper eyelid: thin line ABOVE the eye opening (v4 wedge
        # covered the eye and read half-closed in neutral, G29).
        lid, lid_rings = tapered_tube(ctx, f"Eyelid.{side}", [
            ((ex - sign * ew * 0.92, eye_front_y + 0.002,
              m.eye_z + eh * 0.92), m.eye_height * 0.09, 0.003),
            ((ex, eye_front_y - 0.001,
              m.eye_z + eh * 1.08), m.eye_height * 0.11, 0.004),
            ((ex + sign * ew * 0.92, eye_front_y + 0.003,
              m.eye_z + eh * 0.78), m.eye_height * 0.08, 0.003),
        ], Vector((0, 0, 1)), Vector((0, 1, 0)))
        plan_weights(ctx, lid, ring_weights(
            lid_rings, [{"head": 1.0}] * len(lid_rings),
            len(lid.data.vertices)))
        ctx["material_of"][lid.name] = "skin_shadow"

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

    # --- Nose (G22): integrated wedge, bridge -> tip -> base taper,
    # base wider than bridge, back sunk flush into the face plane.
    nose_sections = []
    # v5 G30: bridge starts lower with a break (low projection),
    # tip/base wide — v4 was a long narrow straight wedge.
    for z, w_scale, proj_scale in (
            (m.nose_bridge_z, 0.36, 0.16),
            ((m.nose_bridge_z + m.nose_tip_z) / 2, 0.52, 0.58),
            (m.nose_tip_z, 0.84, 1.00),
            (m.nose_base_z, 1.00, 0.60),
            (m.nose_base_z - hh * 0.022, 0.90, 0.28)):
        front = _face_front_y(m, (z - m.z_chin) / hh)
        depth = m.nose_projection * proj_scale + 0.012  # sunk root
        nose_sections.append((
            Vector((0, front - m.nose_projection * proj_scale + depth / 2, z)),
            m.nose_width / 2 * w_scale, depth / 2,
            Vector((1, 0, 0)), Vector((0, 1, 0))))
    nose, nose_rings = make_loft(ctx, "Nose", nose_sections, 10)
    plan_weights(ctx, nose, ring_weights(
        nose_rings, [{"head": 1.0}] * len(nose_rings),
        len(nose.data.vertices)))
    ctx["material_of"]["Nose"] = "skin"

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
                                   LIMB_SIDES)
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
        foot, ring_idx = make_loft(ctx, f"Foot.{side}", sections, LIMB_SIDES)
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
    # Apply every weight plan recorded by steps 02-04.
    for name in list(ctx["weight_plans"]):
        apply_rig(ctx, ctx["objects"][name])
    print(f"    skinned objects: {len(ctx['objects'])}")


def step_07_shirt(ctx):
    m, shirt = ctx["m"], ctx["wardrobe"].shirt
    rings = [(r.z, r.half_width, r.half_depth) for r in shirt.rings]
    # v5 G35: straight hem band — duplicate hem ring one band-height
    # up at identical size, so the front hangs straight instead of
    # tapering to the pointed flap in Bruk's v4 front screenshot.
    hem = rings[0]
    rings = [hem, (hem[0] + shirt.hem_band_height, hem[1], hem[2])] \
        + rings[1:]
    obj, ring_idx = make_loft(ctx, "Shirt", vertical_sections(rings),
                              GARMENT_SIDES, cap_start=False, cap_end=False)
    obj.modifiers.new(name="Solidify", type="SOLIDIFY").thickness = 0.003
    plan_weights(ctx, obj, ring_weights(ring_idx, [
        {"hips": 0.7, "spine": 0.3}, {"hips": 0.6, "spine": 0.4},
        {"spine": 1.0},
        {"spine": 0.5, "chest": 0.5}, {"chest": 1.0},
        {"chest": 1.0}, {"chest": 0.7, "neck": 0.3},
        {"neck": 0.7, "chest": 0.3}, {"neck": 1.0},
    ], len(obj.data.vertices)))
    apply_rig(ctx, obj)
    ctx["material_of"]["Shirt"] = "shirt"

    for side, sign in (("L", 1), ("R", -1)):
        sh = m.joint_shoulder if sign > 0 else mirror(m.joint_shoulder)
        el = m.joint_elbow if sign > 0 else mirror(m.joint_elbow)
        wr = m.joint_wrist if sign > 0 else mirror(m.joint_wrist)
        # v2: sleeve follows deltoid -> upper arm -> elbow -> cuff
        # taper from measured radii + small ease (gap G5).
        # v4 (G27): sleeve cap starts INSIDE the torso slope, above
        # and medial to the shoulder joint, overlapping the shirt
        # body — no skin deltoid patch exposed at the joint.
        # v5 G35: rounded cap — start lower/less medial, two-step
        # radius ramp; v4 cap poked up as a pointed epaulette.
        cap = (sh[0] * 0.78, sh[1], sh[2] + m.upper_arm_radius * 0.22)
        cap_mid = lerp_point(cap, sh, 0.55)
        obj, ring_idx = make_loft(ctx, f"Sleeve.{side}", limb_sections([
            (cap, shirt.sleeve_radius_top * 0.94),
            (cap_mid, shirt.sleeve_radius_top * 1.02),
            (sh, shirt.sleeve_radius_top),
            (lerp_point(sh, el, 0.35),
             m.upper_arm_radius + 0.005),
            (el, shirt.sleeve_radius_elbow),
            (lerp_point(el, wr, 0.45), m.forearm_radius + 0.005),
            (wr, shirt.sleeve_radius_cuff),
        ]), LIMB_SIDES, cap_start=False, cap_end=False)
        obj.modifiers.new(name="Solidify", type="SOLIDIFY").thickness = 0.003
        plan_weights(ctx, obj, ring_weights(ring_idx, [
            {f"clavicle.{side}": 0.55, "chest": 0.45},
            {f"clavicle.{side}": 0.35, f"upper_arm.{side}": 0.65},
            {f"upper_arm.{side}": 0.85, f"clavicle.{side}": 0.15},
            {f"upper_arm.{side}": 1.0},
            {f"upper_arm.{side}": 0.5, f"forearm.{side}": 0.5},
            {f"forearm.{side}": 1.0},
            {f"forearm.{side}": 0.8, f"hand.{side}": 0.2},
        ], len(obj.data.vertices)))
        apply_rig(ctx, obj)
        ctx["material_of"][obj.name] = "shirt"


def step_08_pants(ctx):
    m, pants = ctx["m"], ctx["wardrobe"].pants
    # v2: shaped seat/crotch rings (narrow, shallow) instead of a
    # flat panel hanging between the legs (gap G8).
    rings = [
        (pants.crotch.z, pants.crotch.half_width, pants.crotch.half_depth),
        (pants.seat.z, pants.seat.half_width, pants.seat.half_depth),
        (pants.hip.z, pants.hip.half_width, pants.hip.half_depth),
        (pants.waist.z, pants.waist.half_width, pants.waist.half_depth),
        # v3: waistband band above the waist landmark, under the
        # shirt hem (gap G14).
        (pants.waistband_top_z, pants.waist.half_width * 0.98,
         pants.waist.half_depth * 0.98),
    ]
    obj, ring_idx = make_loft(ctx, "Pants", vertical_sections(rings),
                              GARMENT_SIDES, cap_start=False, cap_end=False)
    obj.modifiers.new(name="Solidify", type="SOLIDIFY").thickness = 0.003
    plan_weights(ctx, obj, ring_weights(ring_idx, [
        {"hips": 1.0}, {"hips": 1.0},
        {"hips": 0.85, "spine": 0.15}, {"spine": 0.7, "hips": 0.3},
        {"spine": 0.8, "hips": 0.2},
    ], len(obj.data.vertices)))
    apply_rig(ctx, obj)
    ctx["material_of"]["Pants"] = "pants"

    for side, sign in (("L", 1), ("R", -1)):
        hip = m.joint_hip if sign > 0 else mirror(m.joint_hip)
        knee = m.joint_knee if sign > 0 else mirror(m.joint_knee)
        ankle = m.joint_ankle if sign > 0 else mirror(m.joint_ankle)
        hem = (ankle[0], ankle[1], pants.hem_z)
        # Leg loft starts INSIDE the pelvis (above hip joint) so it
        # overlaps the seat/crotch rings — no exposed centre panel.
        top = (hip[0], hip[1], m.z_hip + m.thigh_radius * 0.55)
        calf = lerp_point(knee, ankle, 0.28)
        obj, ring_idx = make_loft(ctx, f"PantsLeg.{side}", limb_sections([
            (top, pants.thigh_radius * 0.96),
            (lerp_point(hip, knee, 0.42), pants.thigh_radius),
            (knee, pants.knee_radius),
            (calf, pants.calf_radius),
            (hem, pants.ankle_radius),
        ]), LIMB_SIDES, cap_start=False, cap_end=False)
        obj.modifiers.new(name="Solidify", type="SOLIDIFY").thickness = 0.003
        plan_weights(ctx, obj, ring_weights(ring_idx, [
            {f"thigh.{side}": 0.8, "hips": 0.2},
            {f"thigh.{side}": 1.0},
            {f"thigh.{side}": 0.5, f"shin.{side}": 0.5},
            {f"shin.{side}": 1.0},
            {f"shin.{side}": 1.0},
        ], len(obj.data.vertices)))
        apply_rig(ctx, obj)
        ctx["material_of"][obj.name] = "pants"


def step_09_shoes(ctx):
    m, shoe = ctx["m"], ctx["wardrobe"].shoes
    for side, sign in (("L", 1), ("R", -1)):
        ankle = m.joint_ankle if sign > 0 else mirror(m.joint_ankle)
        # v2: tapered loft heel-collar -> mid -> low toe, not a tall
        # uniform box (gap G10). Sections run heel (+Y) to toe (-Y);
        # character faces -Y, ankle sits ~28% from the heel.
        heel_y = shoe.length * 0.28
        toe_y = -shoe.length * 0.72
        u, v = Vector((1, 0, 0)), Vector((0, 0, 1))
        def section(y_frac, width_scale, height_scale):
            y = heel_y + (toe_y - heel_y) * y_frac
            cz = shoe.sole_thickness + shoe.height * height_scale / 2
            return (Vector((ankle[0], y, cz)),
                    shoe.width / 2 * width_scale,
                    shoe.height / 2 * height_scale, u, v)
        upper, _ = make_loft(ctx, f"Shoe.{side}", [
            section(0.0, 0.82, 1.00),    # heel / ankle collar
            section(0.30, 1.00, 0.84),   # midfoot
            section(0.62, 0.96, 0.62),   # forefoot
            section(0.86, 0.80, 0.42),   # toe box taper
            section(1.0, 0.48, 0.24),    # toe tip, closes small (G16)
        ], LIMB_SIDES)
        plan_weights(ctx, upper, uniform_weights(upper, f"foot.{side}"))
        apply_rig(ctx, upper)
        ctx["material_of"][upper.name] = "shoes"

        # v3: sole follows the upper taper in 4 sections, widest at
        # midfoot, narrow at toe — no flat disc caps (gap G16).
        sole_sections = []
        for frac, w_scale in ((0.0, 0.86), (0.35, 1.0),
                              (0.72, 0.94), (1.0, 0.55)):
            y = heel_y + (toe_y - heel_y) * frac
            sole_sections.append(
                (Vector((ankle[0], y, shoe.sole_thickness / 2)),
                 shoe.width / 2 * w_scale, shoe.sole_thickness / 2, u, v))
        sole, _ = make_loft(ctx, f"Sole.{side}", sole_sections, LIMB_SIDES)
        plan_weights(ctx, sole, uniform_weights(sole, f"foot.{side}"))
        apply_rig(ctx, sole)
        ctx["material_of"][sole.name] = "shoes"


def _loft_polygons(ctx, name, sections):
    """Loft equal-length polygon sections into a closed faceted mass.

    v5 G28: hair is overlapping sculpted masses, not a ring loft —
    each mass is a polygon loft with capped ends, flat shaded.
    """
    verts, faces, rings = [], [], []
    for section in sections:
        ring = []
        for point in section:
            ring.append(len(verts))
            verts.append(tuple(point))
        rings.append(ring)
    n = len(sections[0])
    for r in range(len(rings) - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((rings[r][i], rings[r][j],
                          rings[r + 1][j], rings[r + 1][i]))
    for ring, flip in ((rings[0], True), (rings[-1], False)):
        c = len(verts)
        verts.append(tuple(sum(v[i] for v in
                               (verts[k] for k in ring)) / n
                           for i in range(3)))
        for i in range(n):
            j = (i + 1) % n
            faces.append((c, ring[j], ring[i]) if flip
                         else (c, ring[i], ring[j]))
    obj = make_custom_mesh(ctx, name, verts, faces)
    plan_weights(ctx, obj, uniform_weights(obj, "head"))
    apply_rig(ctx, obj)
    ctx["material_of"][name] = "hair"
    return obj


def _hair_masses(ctx):
    """Sculpted hair: top + diagonal fringe + tapered sides + back.

    All dimensions from wardrobe HairSpec mass parameters (v5 G28).
    Front is -Y. The fringe hairline is asymmetric by
    fringe_asymmetry (diagonal sweep); the quiff rises quiff_height
    above the crown and pushes quiff_forward ahead of the forehead;
    side masses taper (side_taper) to sideburn points above the
    ears; the back mass drops to the nape. Same construction for
    every style — parameters differ, so short/ponytail/bun share
    the sculpted base instead of a cap.
    """
    m, hair = ctx["m"], ctx["wardrobe"].hair
    hw, hd, hh = m.head_width / 2, m.head_depth / 2, m.head_height
    top_z = m.z_crown + hair.quiff_height
    asym = hair.fringe_asymmetry
    edge_l = hair.hairline_z - asym / 2   # swept-low side
    edge_r = hair.hairline_z + asym / 2   # swept-high side
    side_z = hair.hairline_side_z
    back_z = hair.hairline_back_z - hair.back_drop

    def arch(y, half_w, peak_z, left_z, right_z, shift=0.0):
        """Arch polygon section across the skull at depth y."""
        drop = peak_z - min(left_z, right_z)
        return [(-half_w, y, left_z),
                (-half_w * 0.80, y, peak_z - drop * 0.30),
                (-half_w * 0.38 + shift, y, peak_z - drop * 0.06),
                (shift, y, peak_z),
                (half_w * 0.42 + shift, y, peak_z - drop * 0.08),
                (half_w * 0.82, y, peak_z - drop * 0.34),
                (half_w, y, right_z),
                (0.0, y, min(left_z, right_z) - hh * 0.06)]

    # Top mass: fringe line -> quiff peak -> crown -> nape. Front
    # section sits quiff_forward ahead of the forehead plane.
    front_y = -hd * 0.86 - hair.quiff_forward * 0.55
    _loft_polygons(ctx, "HairTop", [
        arch(front_y, hw * 0.86, top_z - hh * 0.05, edge_l, edge_r,
             shift=-hw * 0.10),
        arch(-hd * 0.52 - hair.quiff_forward * 0.30, hw * 1.00, top_z,
             side_z + hh * 0.05, side_z + hh * 0.09, shift=-hw * 0.06),
        arch(-hd * 0.05, hw * 1.04, m.z_crown + hair.quiff_height * 0.72,
             side_z, side_z),
        arch(hd * 0.55, hw * 0.98, m.z_crown + hair.quiff_height * 0.42,
             back_z + hh * 0.10, back_z + hh * 0.10),
        arch(hd * 0.88, hw * 0.74, m.z_crown - hh * 0.04,
             back_z, back_z),
    ])

    # Fringe wedge: diagonal bottom edge across the forehead,
    # overlapping the top mass front. This diagonal is the single
    # strongest anti-cap cue on the board.
    fy = -hd * 0.97 - hair.quiff_forward * 0.35
    by = -hd * 0.55 - hair.quiff_forward * 0.30
    fringe_front = [
        (-hw * 0.90, fy, edge_l - hh * 0.015),
        (-hw * 0.34, fy - hh * 0.01, hair.hairline_z - asym * 0.18),
        (hw * 0.40, fy, hair.hairline_z + asym * 0.30),
        (hw * 0.90, fy + hh * 0.02, edge_r),
        (hw * 0.74, fy + hh * 0.05, top_z - hh * 0.10),
        (-hw * 0.10, fy, top_z - hh * 0.02),
        (-hw * 0.76, fy + hh * 0.03, top_z - hh * 0.08),
    ]
    fringe_back = [(x * 0.96, by, z + hh * 0.05)
                   for x, _y, z in fringe_front]
    _loft_polygons(ctx, "HairFringe", [fringe_front, fringe_back])

    # Side masses: tapered slabs above the ears ending in sideburn
    # points at the front; bottom edge rises toward the back.
    for side, sign in (("L", 1), ("R", -1)):
        outer = sign * (hw + (hair.cap_half_width - hw))
        inner = sign * hw * 0.70
        burn_z = side_z - hair.sideburn_length
        sections = []
        for y, bottom_z, top_edge, shrink in (
                (-hd * 0.58, burn_z, side_z + hh * 0.16, 1.0),
                (-hd * 0.05, side_z - hh * 0.02, side_z + hh * 0.20, 1.0),
                (hd * 0.55, back_z + hh * 0.08, side_z + hh * 0.14,
                 1.0 - hair.side_taper * 0.35)):
            o = outer * shrink
            i_x = inner + (o - inner) * hair.side_taper * 0.4
            sections.append([
                (i_x, y, bottom_z), (o, y, bottom_z + hh * 0.015),
                (o, y, top_edge), (inner, y, top_edge + hh * 0.03)])
        _loft_polygons(ctx, f"HairSide.{side}", sections)

    # Back mass: flattened vertical mass to the nape, overlapping
    # the top mass rear section.
    back, back_rings = tapered_tube(ctx, "HairBack", [
        ((0, hd * 0.80, back_z - hh * 0.02), hw * 0.72, hd * 0.24),
        ((0, hd * 0.86, (back_z + m.z_crown) / 2), hw * 0.88, hd * 0.26),
        ((0, hd * 0.74, m.z_crown + hair.quiff_height * 0.30),
         hw * 0.78, hd * 0.24),
    ], Vector((1, 0, 0)), Vector((0, 1, 0)), sides=10)
    plan_weights(ctx, back, ring_weights(
        back_rings, [{"head": 1.0}] * len(back_rings),
        len(back.data.vertices)))
    apply_rig(ctx, back)
    ctx["material_of"]["HairBack"] = "hair"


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
        sides = 16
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
        beard.modifiers.new(name="Solidify", type="SOLIDIFY").thickness = 0.003
        plan_weights(ctx, beard, ring_weights(
            rings, [{"jaw": 1.0}] * len(rings), len(verts)))
        apply_rig(ctx, beard)
        ctx["material_of"][beard.name] = "hair"


def _accessory(ctx):
    m = ctx["m"]
    if m.accessory == "glasses":
        eye_y = _face_front_y(m, 0.53) - 0.016
        for side, sign in (("L", 1), ("R", -1)):
            ex = sign * m.eye_center_x
            rw, rh, bar = m.eye_width * 0.68, m.eye_height * 0.80, 0.005
            for label, center, size in (
                    ("Top", (ex, eye_y, m.eye_z + rh), (rw * 2, bar, bar)),
                    ("Bottom", (ex, eye_y, m.eye_z - rh), (rw * 2, bar, bar)),
                    ("Inner", (ex - sign * rw, eye_y, m.eye_z), (bar, bar, rh * 2)),
                    ("Outer", (ex + sign * rw, eye_y, m.eye_z), (bar, bar, rh * 2)),
                    # Temple arm back to the ear.
                    ("Temple", (ex + sign * rw, eye_y + m.head_depth * 0.26,
                                m.eye_z + rh * 0.55),
                     (bar, m.head_depth * 0.52, bar))):
                part = make_box(ctx, f"Glasses{label}.{side}", center, size)
                plan_weights(ctx, part, uniform_weights(part, "head"))
                apply_rig(ctx, part)
                ctx["material_of"][part.name] = "glasses"
        bridge = make_box(
            ctx, "GlassesBridge",
            (0, eye_y, m.eye_z + m.eye_height * 0.55),
            (m.eye_center_x * 0.9, 0.005, 0.005))
        plan_weights(ctx, bridge, uniform_weights(bridge, "head"))
        apply_rig(ctx, bridge)
        ctx["material_of"]["GlassesBridge"] = "glasses"
    elif m.accessory == "cap":
        hair = ctx["wardrobe"].hair
        # Crown: hair-mass shape in cap colour, sitting higher.
        crown, rings = None, None
        sides = 16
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
        crown.modifiers.new(name="Solidify", type="SOLIDIFY").thickness = 0.003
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
        _hair_masses(ctx)  # sculpted base for every style (v5 G28)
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
    elif style == "bun":
        bun = make_ellipsoid(
            ctx, "Bun",
            (0, m.head_depth * 0.44, m.z_chin + m.head_height * 0.98),
            (hair.bun_radius, hair.bun_radius * 0.92,
             hair.bun_radius * 0.88))
        plan_weights(ctx, bun, uniform_weights(bun, "head"))
        apply_rig(ctx, bun)
        ctx["material_of"]["Bun"] = "hair"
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


def step_11_materials(ctx):
    colors = dict(DEFAULT_COLORS)
    colors.update(ctx["spec"].get("colors") or {})
    materials = {}
    for key, hex_color in colors.items():
        mat = bpy.data.materials.new(name=f"CF_{key}")
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = _hex_to_linear(hex_color)
        bsdf.inputs["Roughness"].default_value = 0.85
        # v2: Solid viewport shows diffuse/object colour, not the
        # Principled node — set both or inspection is all grey (G11).
        mat.diffuse_color = _hex_to_linear(hex_color)
        materials[key] = mat
    for obj_name, key in ctx["material_of"].items():
        obj = ctx["objects"][obj_name]
        obj.data.materials.clear()
        obj.data.materials.append(materials[key])
        obj.color = materials[key].diffuse_color
    print(f"    materials applied to {len(ctx['material_of'])} objects")


def step_12_validate(ctx):
    m, w = ctx["m"], ctx["wardrobe"]
    head = ctx["objects"]["Head"]
    head_top = max((head.matrix_world @ v.co).z for v in head.data.vertices)
    height_error = abs(head_top - m.height_m)
    # Garment clearance proven from specs: every garment radius/ring
    # must exceed the body dimension it covers.
    clearances = {
        "shirt_chest": w.shirt.rings[3].half_width - m.chest_width / 2,
        "shirt_waist": w.shirt.rings[1].half_width - m.waist_width / 2,
        "sleeve": w.shirt.sleeve_radius_top - m.upper_arm_radius,
        "pants_hip": w.pants.hip.half_width - m.hip_width / 2,
        "pants_thigh": w.pants.thigh_radius - m.thigh_radius,
        "pants_knee": w.pants.knee_radius - m.knee_radius,
        "pants_calf": w.pants.calf_radius - m.shin_radius,
        "sleeve_elbow": w.shirt.sleeve_radius_elbow - m.elbow_radius,
        "shoe_length": w.shoes.length - m.foot_length,
        # v3: shirt hem must overlap pants waistband (G14), pants
        # front must cover the pelvis bottom in depth (G14), and
        # neckline clearance must stay small (G15, checked as >0
        # here and bounded above in pure-Python tests).
        "shirt_pants_overlap": w.pants.waistband_top_z - w.shirt.hem_z,
        "pants_front_coverage": (w.pants.crotch.half_depth
                                 - m.pelvis_bottom_half_depth),
        "neckline_clearance": w.shirt.neckline_radius - m.neck_radius,
        "hair_cap": w.hair.cap_half_width - m.head_width / 2,
    }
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
        # v4: style selections + face checks (inset eyes, G21).
        "hair_style": m.hair_style,
        "facial_hair": m.facial_hair,
        "accessory": m.accessory,
        "expression": m.expression,
        "eye_protrusion_m": m.eye_protrusion,
        "eye_inset_ok": m.eye_protrusion <= 0.004,
        "hair_volume_height_m": m.hair_volume_height,
        # v5: sculpted-hair + crew-neck + hem checks (G28/G34/G35).
        "fringe_asymmetry_m": w.hair.fringe_asymmetry,
        "quiff_forward_m": w.hair.quiff_forward,
        "collar_height_m": w.shirt.collar_z - w.shirt.neckline_z,
        "neck_visible_m": m.z_chin - w.shirt.collar_z,
        "hem_band_height_m": w.shirt.hem_band_height,
    }
    ctx["report"] = report
    print(f"    height_error={height_error:.4f}m "
          f"clearance_ok={report['clearance_ok']} "
          f"bones={report['bone_count']} objects={report['object_count']}")
    if not report["height_ok"] or not report["clearance_ok"]:
        raise RuntimeError(f"validation failed: {report}")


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
    "07_shirt": step_07_shirt,
    "08_pants": step_08_pants,
    "09_shoes": step_09_shoes,
    "10_hair": step_10_hair,
    "11_materials": step_11_materials,
    "12_validate": step_12_validate,
    "13_save": step_13_save,
}


def main(argv):
    parser = argparse.ArgumentParser(description="Parametric character factory")
    parser.add_argument("--spec", required=True, help="character spec JSON path")
    parser.add_argument("--out", required=True, help="output directory")
    args = parser.parse_args(argv)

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
           "objects": {}, "weight_plans": {}, "material_of": {}}
    for step in PLAN:
        print(f"STEP {step.id} {step.title}")
        STEP_FUNCTIONS[step.id](ctx)
    print("BUILD OK")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
