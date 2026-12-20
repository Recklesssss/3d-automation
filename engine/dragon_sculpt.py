"""Organic Dragon Head Sculpt Generator for Blender (Output Layer helper).

Uses lofted anatomical cross-sections, boolean socket/nostril carving,
Voxel Remesh + Smooth integration, multi-scale Voronoi/Noise displacement,
swept ridged horns, overlapping ventral/lateral neck plates, separate upper
and lower jaws with gums, individual curved teeth, sculpted tongue, and a
cavity/AO clay shader.
"""

from __future__ import annotations

import math
import bpy
import bmesh
from mathutils import Euler, Matrix, Vector


def _ensure_collection(name: str, parent_col=None):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    target = parent_col if parent_col is not None else bpy.context.scene.collection
    target.children.link(col)
    return col


def _link_obj(obj, col):
    if obj.name not in col.objects:
        col.objects.link(obj)


def _smooth_shade(mesh):
    for poly in mesh.polygons:
        poly.use_smooth = True


def _ortho_frame(tangent: Vector):
    t = tangent.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.92 else Vector((0.0, 1.0, 0.0))
    right = t.cross(ref).normalized()
    up = right.cross(t).normalized()
    return right, up


def _loft_tube(
    bm: bmesh.types.BMesh,
    centers: list[Vector],
    radii: list[tuple[float, float]],
    segs: int = 16,
    cap_start: bool = True,
    cap_end: bool = True,
    ridge_amp: float = 0.0,
    ridge_freq: float = 1.0,
    flatten_bottom: float = 1.0,
    keel_top: float = 0.0,
    groove_top: float = 0.0,
    twist_per_step: float = 0.0,
):
    """Loft a smooth organic tube along 3D center points with elliptical radii."""
    rings = []
    n = len(centers)
    for i, c in enumerate(centers):
        if i == 0:
            tan = centers[1] - centers[0]
        elif i == n - 1:
            tan = centers[-1] - centers[-2]
        else:
            tan = centers[i + 1] - centers[i - 1]
        right, up = _ortho_frame(tan)
        rx, ry = radii[i]
        u_param = i / max(1, n - 1)
        ridge = 1.0 + ridge_amp * math.sin(u_param * math.pi * 2.0 * ridge_freq)
        ring = []
        for s in range(segs):
            ang = (s / segs) * math.pi * 2.0 + i * twist_per_step
            ca = math.cos(ang)
            sa = math.sin(ang)
            if sa < 0.0:
                sa_mod = sa * flatten_bottom
            else:
                sa_mod = sa
            r_mult = ridge
            if sa > 0.65 and keel_top > 0.0:
                r_mult += keel_top * ((sa - 0.65) / 0.35) ** 2
            if sa > 0.72 and groove_top > 0.0:
                r_mult -= groove_top * ((sa - 0.72) / 0.28) ** 2
            pt = c + right * (ca * rx * r_mult) + up * (sa_mod * ry * r_mult)
            ring.append(bm.verts.new(pt))
        rings.append(ring)

    for i in range(n - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))

    if cap_start and len(rings[0]) >= 3:
        bm.faces.new(list(reversed(rings[0])))
    if cap_end and len(rings[-1]) >= 3:
        bm.faces.new(rings[-1])


def _sample_bezier(p0: Vector, p1: Vector, p2: Vector, p3: Vector, steps: int) -> list[Vector]:
    pts = []
    for i in range(steps):
        t = i / (steps - 1)
        mt = 1.0 - t
        p = p0 * (mt**3) + p1 * (3 * mt * mt * t) + p2 * (3 * mt * t * t) + p3 * (t**3)
        pts.append(p)
    return pts


def _make_mesh_obj(name: str, bm: bmesh.types.BMesh, col, mat=None, parent=None, engine_id: str | None = None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    _smooth_shade(mesh)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    if engine_id:
        obj["engine_id"] = engine_id
    if mat:
        obj.data.materials.append(mat)
    _link_obj(obj, col)
    if parent:
        obj.parent = parent
    return obj


def _make_clay_material(name: str, base_rgb=(0.56, 0.55, 0.53), bump_strength=0.18, voronoi_scale=42.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (*base_rgb, 1.0)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.68
    bsdf.inputs["Specular IOR Level"].default_value = 0.42
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.05

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.14
    ao.inputs["Color"].default_value = (*base_rgb, 1.0)

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (base_rgb[0] * 0.28, base_rgb[1] * 0.27, base_rgb[2] * 0.26, 1.0)
    ramp.color_ramp.elements[1].position = 0.88
    ramp.color_ramp.elements[1].color = (base_rgb[0] * 1.12, base_rgb[1] * 1.10, base_rgb[2] * 1.06, 1.0)

    nt.links.new(ao.outputs["AO"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    # Procedural fine scale + pore bump
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = voronoi_scale
    vor.inputs["Randomness"].default_value = 0.72

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = voronoi_scale * 2.4
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.65

    mix = nt.nodes.new("ShaderNodeMath")
    mix.operation = "ADD"
    mul_n = nt.nodes.new("ShaderNodeMath")
    mul_n.operation = "MULTIPLY"
    mul_n.inputs[1].default_value = 0.35

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.012

    nt.links.new(tex_coord.outputs["Object"], vor.inputs["Vector"])
    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], mul_n.inputs[0])
    nt.links.new(vor.outputs["Distance"], mix.inputs[0])
    nt.links.new(mul_n.outputs["Value"], mix.inputs[1])
    nt.links.new(mix.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _make_eye_material(name: str):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (0.76, 0.72, 0.62, 1.0)
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.78, 0.74, 0.65, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.06
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 1.0
    return mat


def _apply_voxel_remesh_and_detail(
    obj,
    voxel_size: float,
    smooth_iters: int = 3,
    disp_strength: float = 0.011,
    voronoi_scale: float = 0.042,
    apply_mods: bool = True,
):
    rem = obj.modifiers.new("VoxelRemesh", "REMESH")
    rem.mode = "VOXEL"
    rem.voxel_size = voxel_size
    rem.use_smooth_shade = True

    sm = obj.modifiers.new("OrganicSmooth", "SMOOTH")
    sm.factor = 0.55
    sm.iterations = smooth_iters

    # Scale Voronoi displacement
    tex_scale = bpy.data.textures.get(f"{obj.name}_ScaleTex") or bpy.data.textures.new(
        f"{obj.name}_ScaleTex", type="VORONOI"
    )
    tex_scale.noise_scale = voronoi_scale
    tex_scale.distance_metric = "DISTANCE"
    tex_scale.noise_intensity = 1.0
    tex_scale.weight_1 = 1.0

    disp1 = obj.modifiers.new("ScaleDisplace", "DISPLACE")
    disp1.texture = tex_scale
    disp1.texture_coords = "OBJECT"
    disp1.strength = -disp_strength
    disp1.mid_level = 0.5

    # Secondary organic wrinkle/irregularity displacement
    tex_wrinkle = bpy.data.textures.get(f"{obj.name}_WrinkleTex") or bpy.data.textures.new(
        f"{obj.name}_WrinkleTex", type="CLOUDS"
    )
    tex_wrinkle.noise_scale = voronoi_scale * 2.8
    tex_wrinkle.noise_depth = 3

    disp2 = obj.modifiers.new("WrinkleDisplace", "DISPLACE")
    disp2.texture = tex_wrinkle
    disp2.texture_coords = "OBJECT"
    disp2.strength = disp_strength * 0.55
    disp2.mid_level = 0.5

    if apply_mods:
        bpy.context.view_layer.update()
        depsgraph = bpy.context.evaluated_depsgraph_get()
        eval_obj = obj.evaluated_get(depsgraph)
        new_mesh = bpy.data.meshes.new_from_object(eval_obj)
        _smooth_shade(new_mesh)
        old_mesh = obj.data
        obj.modifiers.clear()
        obj.data = new_mesh
        if old_mesh and old_mesh.users == 0:
            bpy.data.meshes.remove(old_mesh)


def _carve_boolean(target_obj, cutter_obj):
    bpy.context.view_layer.update()
    mod = target_obj.modifiers.new(f"Carve_{cutter_obj.name}", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cutter_obj
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_obj = target_obj.evaluated_get(depsgraph)
    new_mesh = bpy.data.meshes.new_from_object(eval_obj)
    old_mesh = target_obj.data
    target_obj.modifiers.remove(mod)
    target_obj.data = new_mesh
    if old_mesh and old_mesh.users == 0:
        bpy.data.meshes.remove(old_mesh)
    c_mesh = cutter_obj.data
    bpy.data.objects.remove(cutter_obj, do_unlink=True)
    if c_mesh and c_mesh.users == 0:
        bpy.data.meshes.remove(c_mesh)


def _add_curved_spike(bm, base_pt: Vector, mid_pt: Vector, tip_pt: Vector, r_base: float, segs: int = 8, steps: int = 8):
    ctrl1 = base_pt.lerp(mid_pt, 0.7)
    ctrl2 = mid_pt.lerp(tip_pt, 0.55)
    pts = _sample_bezier(base_pt, ctrl1, ctrl2, tip_pt, steps)
    radii = []
    for i in range(steps):
        t = i / (steps - 1)
        r = r_base * ((1.0 - t) ** 0.85) + 0.002
        radii.append((r * 0.78, r * 1.15))
    _loft_tube(bm, pts, radii, segs=segs, cap_start=True, cap_end=True, ridge_amp=0.05, ridge_freq=5.0)


def _add_plate(bm, center: Vector, normal_dir: Vector, width: float, length: float, thick: float):
    """Add a curved overlapping chevron neck plate oriented along the neck surface."""
    n = normal_dir.normalized()
    up_approx = Vector((0.0, 0.0, 1.0))
    right = up_approx.cross(n)
    if right.length < 1e-4:
        right = Vector((1.0, 0.0, 0.0))
    right.normalize()
    down = n.cross(right).normalized()

    # Build a curved 5-point arch plate lofted down its length
    rows = 4
    cols = 7
    front_grid = []
    back_grid = []
    for r in range(rows):
        v = r / (rows - 1)
        w_cur = width * (1.0 - 0.12 * v)
        chevron_drop = length * v
        row_f = []
        row_b = []
        for c in range(cols):
            u = (c / (cols - 1)) * 2.0 - 1.0  # -1..1
            x_off = u * w_cur * 0.5
            # Chevron V-point at center + wrap around neck cylinder
            z_off = -chevron_drop - (1.0 - abs(u)) * (length * 0.34)
            wrap = -abs(u) ** 1.7 * width * 0.24
            flare_out = thick * (0.4 + 1.1 * v)
            p_base = center + right * x_off + down * (-z_off) + n * wrap
            row_f.append(bm.verts.new(p_base + n * flare_out))
            row_b.append(bm.verts.new(p_base - n * (thick * 0.35)))
        front_grid.append(row_f)
        back_grid.append(row_b)

    for r in range(rows - 1):
        for c in range(cols - 1):
            bm.faces.new((front_grid[r][c], front_grid[r][c + 1], front_grid[r + 1][c + 1], front_grid[r + 1][c]))
            bm.faces.new((back_grid[r][c + 1], back_grid[r][c], back_grid[r + 1][c], back_grid[r + 1][c + 1]))
    # Side caps
    for c in range(cols - 1):
        bm.faces.new((back_grid[0][c], back_grid[0][c + 1], front_grid[0][c + 1], front_grid[0][c]))
        bm.faces.new((front_grid[-1][c], front_grid[-1][c + 1], back_grid[-1][c + 1], back_grid[-1][c]))
    for r in range(rows - 1):
        bm.faces.new((back_grid[r][0], front_grid[r][0], front_grid[r + 1][0], back_grid[r + 1][0]))
        bm.faces.new((front_grid[r][-1], back_grid[r][-1], back_grid[r + 1][-1], front_grid[r + 1][-1]))


def create_dragon_head_sculpt(op: dict) -> dict:
    p = op["parameters"]
    target_id = op["target_id"]
    name = p.get("name", target_id)
    root_col_name = p.get("collection", name)
    scale_f = float(p.get("scale_factor", 1.0))
    voxel_size = float(p.get("voxel_size", 0.0115)) * scale_f
    jaw_open_deg = float(p.get("jaw_open_deg", 31.0))
    disp_strength = float(p.get("displacement_strength", 0.012)) * scale_f

    root_col = _ensure_collection(root_col_name)
    col_primary = _ensure_collection("Primary_Anatomy", root_col)
    col_secondary = _ensure_collection("Horns_and_Spines", root_col)
    col_plates = _ensure_collection("Neck_Plates", root_col)
    col_mouth = _ensure_collection("Mouth_and_Teeth", root_col)
    col_eyes = _ensure_collection("Eyes", root_col)

    # Root empty with engine_id
    root_obj = bpy.data.objects.new(name, None)
    root_obj["engine_id"] = target_id
    _link_obj(root_obj, root_col)
    pos = p.get("position", [0.0, 0.0, 0.0])
    rot_deg = p.get("rotation_deg", [0.0, 0.0, 0.0])
    euler_order = p.get("euler_order", "XYZ")
    sc = p.get("scale", [1.0, 1.0, 1.0])
    root_obj.location = Vector((float(pos[0]), float(pos[1]), float(pos[2])))
    root_obj.rotation_mode = euler_order
    root_obj.rotation_euler = Euler(
        (math.radians(rot_deg[0]), math.radians(rot_deg[1]), math.radians(rot_deg[2])),
        euler_order,
    )
    root_obj.scale = Vector((float(sc[0]) * scale_f, float(sc[1]) * scale_f, float(sc[2]) * scale_f))

    mat_skin = _make_clay_material(f"{name}_SkinClay", (0.55, 0.54, 0.52), bump_strength=0.22, voronoi_scale=46.0)
    mat_horn = _make_clay_material(f"{name}_HornClay", (0.48, 0.46, 0.44), bump_strength=0.20, voronoi_scale=28.0)
    mat_teeth = _make_clay_material(f"{name}_TeethClay", (0.72, 0.70, 0.65), bump_strength=0.06, voronoi_scale=60.0)
    mat_mouth = _make_clay_material(f"{name}_MouthClay", (0.42, 0.40, 0.39), bump_strength=0.14, voronoi_scale=35.0)
    mat_eye = _make_eye_material(f"{name}_Eye")

    affected = [target_id]

    # ------------------------------------------------------------------
    # 1. PRIMARY ANATOMY: S-Neck + Skull + Muzzle + Brow + Cheeks
    # ------------------------------------------------------------------
    bm_head = bmesh.new()

    # Curved S-neck rising from bust base up to skull base
    neck_pts = _sample_bezier(
        Vector((0.0, 0.62, -0.58)),
        Vector((0.0, 0.44, -0.24)),
        Vector((0.0, 0.40, 0.14)),
        Vector((0.0, 0.08, 0.25)),
        18,
    )
    neck_radii = []
    for i in range(18):
        t = i / 17.0
        rx = 0.30 * (1.0 - 0.44 * t) + 0.025 * math.sin(t * math.pi)
        ry = 0.28 * (1.0 - 0.38 * t)
        neck_radii.append((rx, ry))
    _loft_tube(bm_head, neck_pts, neck_radii, segs=20, keel_top=0.16)

    # Skull cranium blending into muzzle
    skull_pts = [
        Vector((0.0, 0.22, 0.28)),
        Vector((0.0, 0.10, 0.29)),
        Vector((0.0, -0.02, 0.285)),
        Vector((0.0, -0.14, 0.265)),
        Vector((0.0, -0.25, 0.24)),
        Vector((0.0, -0.36, 0.22)),
        Vector((0.0, -0.46, 0.205)),
        Vector((0.0, -0.53, 0.195)),
    ]
    skull_radii = [
        (0.195, 0.165),
        (0.205, 0.16),
        (0.185, 0.145),
        (0.155, 0.12),
        (0.132, 0.10),
        (0.116, 0.092),
        (0.098, 0.082),
        (0.058, 0.055),
    ]
    _loft_tube(bm_head, skull_pts, skull_radii, segs=20, flatten_bottom=0.58, keel_top=0.10)

    # Sculpted upper lip flare (gives snarling curled margin)
    for sx in (-1.0, 1.0):
        lip_pts = [
            Vector((sx * 0.155, -0.02, 0.19)),
            Vector((sx * 0.138, -0.16, 0.185)),
            Vector((sx * 0.112, -0.32, 0.172)),
            Vector((sx * 0.086, -0.46, 0.168)),
            Vector((sx * 0.032, -0.535, 0.162)),
        ]
        lip_r = [(0.042, 0.046), (0.040, 0.044), (0.038, 0.040), (0.036, 0.038), (0.028, 0.032)]
        _loft_tube(bm_head, lip_pts, lip_r, segs=12)

        # Prominent swept brow ridge shielding eye socket
        brow_pts = [
            Vector((sx * 0.09, -0.25, 0.28)),
            Vector((sx * 0.145, -0.17, 0.325)),
            Vector((sx * 0.175, -0.07, 0.345)),
            Vector((sx * 0.195, 0.06, 0.348)),
            Vector((sx * 0.205, 0.18, 0.33)),
        ]
        brow_r = [(0.032, 0.026), (0.044, 0.034), (0.050, 0.038), (0.046, 0.034), (0.036, 0.028)]
        _loft_tube(bm_head, brow_pts, brow_r, segs=12)

        # Muscular cheekbone / zygomatic arch
        cheek_pts = [
            Vector((sx * 0.115, -0.22, 0.21)),
            Vector((sx * 0.172, -0.09, 0.215)),
            Vector((sx * 0.215, 0.06, 0.22)),
            Vector((sx * 0.210, 0.18, 0.225)),
        ]
        cheek_r = [(0.036, 0.030), (0.050, 0.038), (0.054, 0.042), (0.044, 0.036)]
        _loft_tube(bm_head, cheek_pts, cheek_r, segs=12)

        # Flared nostril boss
        nostril_pts = [
            Vector((sx * 0.048, -0.40, 0.245)),
            Vector((sx * 0.078, -0.445, 0.23)),
            Vector((sx * 0.062, -0.485, 0.205)),
        ]
        _loft_tube(bm_head, nostril_pts, [(0.028, 0.026), (0.034, 0.030), (0.024, 0.022)], segs=10)

    head_obj = _make_mesh_obj(f"{name}_HeadBody", bm_head, col_primary, mat_skin, root_obj, f"{target_id}_head_body")
    affected.append(f"{target_id}_head_body")

    # FIRST voxel-remesh the multi-part lofted head/neck into a single watertight manifold mesh
    rem0 = head_obj.modifiers.new("PreWeldRemesh", "REMESH")
    rem0.mode = "VOXEL"
    rem0.voxel_size = voxel_size * 1.1
    rem0.use_smooth_shade = True
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_obj = head_obj.evaluated_get(depsgraph)
    welded_mesh = bpy.data.meshes.new_from_object(eval_obj)
    old_mesh = head_obj.data
    head_obj.modifiers.remove(rem0)
    head_obj.data = welded_mesh
    if old_mesh and old_mesh.users == 0:
        bpy.data.meshes.remove(old_mesh)

    # NOW carve eye sockets and nostrils cleanly out of the watertight manifold mesh
    for sx, tag in ((-1.0, "R"), (1.0, "L")):
        bm_sock = bmesh.new()
        bmesh.ops.create_uvsphere(bm_sock, u_segments=14, v_segments=10, radius=0.048)
        bmesh.ops.scale(bm_sock, vec=Vector((1.05, 1.35, 0.85)), verts=bm_sock.verts)
        bmesh.ops.translate(bm_sock, verts=bm_sock.verts, vec=Vector((sx * 0.148, -0.105, 0.285)))
        cutter = _make_mesh_obj(f"_tmp_eye_cut_{tag}", bm_sock, col_primary)
        _carve_boolean(head_obj, cutter)

        bm_nos = bmesh.new()
        bmesh.ops.create_uvsphere(bm_nos, u_segments=12, v_segments=8, radius=0.024)
        bmesh.ops.scale(bm_nos, vec=Vector((0.8, 1.4, 0.75)), verts=bm_nos.verts)
        bmesh.ops.translate(bm_nos, verts=bm_nos.verts, vec=Vector((sx * 0.068, -0.468, 0.215)))
        cutter_n = _make_mesh_obj(f"_tmp_nos_cut_{tag}", bm_nos, col_primary)
        _carve_boolean(head_obj, cutter_n)

    _apply_voxel_remesh_and_detail(head_obj, voxel_size=voxel_size, smooth_iters=4, disp_strength=disp_strength, voronoi_scale=0.042)

    # ------------------------------------------------------------------
    # 2. SEPARATE LOWER JAW (rotated open cleanly at hinge)
    # ------------------------------------------------------------------
    bm_jaw = bmesh.new()
    for sx in (-1.0, 1.0):
        jaw_pts = [
            Vector((sx * 0.145, 0.04, 0.0)),
            Vector((sx * 0.135, -0.11, -0.02)),
            Vector((sx * 0.108, -0.27, -0.03)),
            Vector((sx * 0.066, -0.41, -0.025)),
            Vector((0.0, -0.485, -0.01)),
        ]
        jaw_r = [(0.056, 0.058), (0.048, 0.052), (0.044, 0.046), (0.040, 0.042), (0.048, 0.046)]
        _loft_tube(bm_jaw, jaw_pts, jaw_r, segs=12)

    # Chin keel / beard boss
    chin_pts = [
        Vector((0.0, -0.28, -0.045)),
        Vector((0.0, -0.42, -0.055)),
        Vector((0.0, -0.485, -0.09)),
    ]
    _loft_tube(bm_jaw, chin_pts, [(0.058, 0.046), (0.052, 0.048), (0.028, 0.030)], segs=12)

    jaw_pivot = Vector((0.0, 0.04, 0.145))
    jaw_obj = _make_mesh_obj(f"{name}_LowerJaw", bm_jaw, col_primary, mat_skin, root_obj, f"{target_id}_lower_jaw")
    jaw_obj.location = jaw_pivot
    jaw_obj.rotation_euler = Euler((math.radians(jaw_open_deg), 0.0, 0.0), "XYZ")
    _apply_voxel_remesh_and_detail(jaw_obj, voxel_size=voxel_size, smooth_iters=3, disp_strength=disp_strength * 0.9, voronoi_scale=0.04)
    affected.append(f"{target_id}_lower_jaw")

    # ------------------------------------------------------------------
    # 3. EYES (seated inside carved sockets)
    # ------------------------------------------------------------------
    for sx, tag in ((-1.0, "R"), (1.0, "L")):
        bm_eye = bmesh.new()
        bmesh.ops.create_uvsphere(bm_eye, u_segments=16, v_segments=12, radius=0.038)
        bmesh.ops.translate(bm_eye, verts=bm_eye.verts, vec=Vector((sx * 0.132, -0.102, 0.286)))
        _make_mesh_obj(f"{name}_Eye_{tag}", bm_eye, col_eyes, mat_eye, root_obj, f"{target_id}_eye_{tag}")
        affected.append(f"{target_id}_eye_{tag}")

    # ------------------------------------------------------------------
    # 4. MOUTH: Gums, Individual Curved Teeth, and Sculpted Tongue
    # ------------------------------------------------------------------
    bm_gums_u = bmesh.new()
    bm_teeth_u = bmesh.new()
    for sx in (-1.0, 1.0):
        gum_pts = [
            Vector((sx * 0.125, -0.05, 0.165)),
            Vector((sx * 0.108, -0.19, 0.155)),
            Vector((sx * 0.085, -0.34, 0.148)),
            Vector((sx * 0.056, -0.46, 0.146)),
            Vector((0.0, -0.505, 0.144)),
        ]
        _loft_tube(bm_gums_u, gum_pts, [(0.022, 0.024)] * 5, segs=10)
        # Teeth along upper jaw
        for ti in range(9):
            u = ti / 8.0
            base = gum_pts[0].lerp(gum_pts[2], u * 1.4) if u < 0.55 else gum_pts[2].lerp(gum_pts[4], (u - 0.55) / 0.45)
            is_fang = (ti in (6, 7))
            tlen = 0.088 if is_fang else (0.042 + 0.018 * (1.0 - abs(u - 0.6)))
            tr = 0.015 if is_fang else 0.009
            tip = base + Vector((sx * -0.006, -0.012, -tlen))
            mid = base.lerp(tip, 0.5) + Vector((0.0, -0.006, 0.0))
            _add_curved_spike(bm_teeth_u, base + Vector((0, 0, 0.01)), mid, tip, tr, segs=8, steps=6)

    _make_mesh_obj(f"{name}_UpperGums", bm_gums_u, col_mouth, mat_mouth, root_obj, f"{target_id}_upper_gums")
    _make_mesh_obj(f"{name}_UpperTeeth", bm_teeth_u, col_mouth, mat_teeth, root_obj, f"{target_id}_upper_teeth")

    # Lower gums & teeth (parented to jaw_obj so they follow open jaw)
    bm_gums_l = bmesh.new()
    bm_teeth_l = bmesh.new()
    for sx in (-1.0, 1.0):
        lgum_pts = [
            Vector((sx * 0.118, -0.06, 0.025)),
            Vector((sx * 0.100, -0.20, 0.005)),
            Vector((sx * 0.072, -0.34, 0.002)),
            Vector((sx * 0.036, -0.44, 0.010)),
            Vector((0.0, -0.465, 0.015)),
        ]
        _loft_tube(bm_gums_l, lgum_pts, [(0.022, 0.022)] * 5, segs=10)
        for ti in range(8):
            u = ti / 7.0
            base = lgum_pts[0].lerp(lgum_pts[2], u * 1.35) if u < 0.55 else lgum_pts[2].lerp(lgum_pts[4], (u - 0.55) / 0.45)
            is_fang = (ti == 6)
            tlen = 0.078 if is_fang else 0.044
            tr = 0.014 if is_fang else 0.009
            tip = base + Vector((sx * -0.005, -0.012, tlen))
            mid = base.lerp(tip, 0.5) + Vector((0.0, 0.005, 0.0))
            _add_curved_spike(bm_teeth_l, base - Vector((0, 0, 0.008)), mid, tip, tr, segs=8, steps=6)

    _make_mesh_obj(f"{name}_LowerGums", bm_gums_l, col_mouth, mat_mouth, jaw_obj, f"{target_id}_lower_gums")
    _make_mesh_obj(f"{name}_LowerTeeth", bm_teeth_l, col_mouth, mat_teeth, jaw_obj, f"{target_id}_lower_teeth")

    # Sculpted curved tongue with central groove
    bm_tongue = bmesh.new()
    tongue_pts = _sample_bezier(
        Vector((0.0, 0.08, 0.13)),
        Vector((0.0, -0.08, 0.10)),
        Vector((0.0, -0.26, 0.01)),
        Vector((0.0, -0.42, -0.08)),
        14,
    )
    tongue_r = []
    for i in range(14):
        t = i / 13.0
        tongue_r.append((0.056 * (1.0 - 0.72 * t) + 0.008, 0.026 * (1.0 - 0.55 * t) + 0.005))
    _loft_tube(bm_tongue, tongue_pts, tongue_r, segs=14, groove_top=0.22)
    tongue_obj = _make_mesh_obj(f"{name}_Tongue", bm_tongue, col_mouth, mat_mouth, root_obj, f"{target_id}_tongue")
    _apply_voxel_remesh_and_detail(tongue_obj, voxel_size=voxel_size * 1.1, smooth_iters=2, disp_strength=disp_strength * 0.35, voronoi_scale=0.055)
    affected.extend([f"{target_id}_upper_gums", f"{target_id}_upper_teeth", f"{target_id}_tongue"])

    # ------------------------------------------------------------------
    # 5. SECONDARY FORMS: Swept Ridged Horns, Crest Spines, Cheek Frills
    # ------------------------------------------------------------------
    bm_horns = bmesh.new()
    # Main large S-curved ridged horns (L/R)
    for sx in (-1.0, 1.0):
        horn_pts = _sample_bezier(
            Vector((sx * 0.11, 0.10, 0.34)),
            Vector((sx * 0.24, 0.34, 0.54)),
            Vector((sx * 0.36, 0.68, 0.52)),
            Vector((sx * 0.44, 1.02, 0.66)),
            24,
        )
        horn_r = []
        for i in range(24):
            t = i / 23.0
            r = 0.072 * ((1.0 - t) ** 0.82) + 0.006
            horn_r.append((r * 0.9, r * 1.08))
        _loft_tube(bm_horns, horn_pts, horn_r, segs=14, ridge_amp=0.085, ridge_freq=14.0)

        # Secondary lower temporal horn
        sub_pts = _sample_bezier(
            Vector((sx * 0.175, 0.12, 0.28)),
            Vector((sx * 0.30, 0.34, 0.33)),
            Vector((sx * 0.38, 0.56, 0.36)),
            Vector((sx * 0.45, 0.72, 0.32)),
            14,
        )
        sub_r = [(0.044 * ((1.0 - i / 13.0) ** 0.85) + 0.004, 0.048 * ((1.0 - i / 13.0) ** 0.85) + 0.004) for i in range(14)]
        _loft_tube(bm_horns, sub_pts, sub_r, segs=10, ridge_amp=0.07, ridge_freq=9.0)

        # Brow horn spike + crown spikes
        _add_curved_spike(bm_horns, Vector((sx * 0.135, -0.17, 0.325)), Vector((sx * 0.18, -0.05, 0.41)), Vector((sx * 0.20, 0.08, 0.46)), 0.032)
        _add_curved_spike(bm_horns, Vector((sx * 0.155, -0.04, 0.34)), Vector((sx * 0.21, 0.12, 0.46)), Vector((sx * 0.24, 0.28, 0.52)), 0.038)

        # Cheek & jaw frill spikes sweeping backward
        cheek_specs = [
            (Vector((sx * 0.185, 0.02, 0.22)), Vector((sx * 0.29, 0.16, 0.23)), Vector((sx * 0.37, 0.34, 0.21)), 0.040),
            (Vector((sx * 0.190, 0.08, 0.17)), Vector((sx * 0.29, 0.24, 0.15)), Vector((sx * 0.36, 0.42, 0.12)), 0.036),
            (Vector((sx * 0.175, 0.12, 0.11)), Vector((sx * 0.26, 0.26, 0.08)), Vector((sx * 0.32, 0.39, 0.03)), 0.030),
            (Vector((sx * 0.150, -0.06, 0.14)), Vector((sx * 0.21, 0.04, 0.11)), Vector((sx * 0.25, 0.16, 0.07)), 0.024),
        ]
        for bp, mp, tp, rb in cheek_specs:
            _add_curved_spike(bm_horns, bp, mp, tp, rb)

    # Nasal tip horn + midline dorsal forehead/neck crest spines
    _add_curved_spike(bm_horns, Vector((0.0, -0.46, 0.245)), Vector((0.0, -0.45, 0.305)), Vector((0.0, -0.41, 0.345)), 0.026)
    crest_specs = [
        (Vector((0.0, -0.22, 0.31)), Vector((0.0, -0.14, 0.40)), Vector((0.0, -0.02, 0.46)), 0.032),
        (Vector((0.0, -0.06, 0.345)), Vector((0.0, 0.06, 0.46)), Vector((0.0, 0.22, 0.54)), 0.038),
        (Vector((0.0, 0.12, 0.34)), Vector((0.0, 0.28, 0.48)), Vector((0.0, 0.46, 0.56)), 0.042),
    ]
    for bp, mp, tp, rb in crest_specs:
        _add_curved_spike(bm_horns, bp, mp, tp, rb)

    # Dorsal sweeping neck spines following neck curve
    for idx in range(6):
        t = idx / 5.0
        bp = Vector((0.0, 0.32 + t * 0.44, 0.26 - t * 0.72))
        mp = bp + Vector((0.0, 0.22 + t * 0.08, 0.08 - t * 0.04))
        tp = bp + Vector((0.0, 0.44 + t * 0.12, 0.04 - t * 0.08))
        _add_curved_spike(bm_horns, bp, mp, tp, 0.048 + t * 0.012)

    horns_obj = _make_mesh_obj(f"{name}_HornsAndSpines", bm_horns, col_secondary, mat_horn, root_obj, f"{target_id}_horns")
    _apply_voxel_remesh_and_detail(horns_obj, voxel_size=voxel_size * 1.15, smooth_iters=2, disp_strength=disp_strength * 0.65, voronoi_scale=0.05)
    affected.append(f"{target_id}_horns")

    # Chin beard spikes (parented to lower jaw)
    bm_chin = bmesh.new()
    _add_curved_spike(bm_chin, Vector((-0.025, -0.45, -0.05)), Vector((-0.03, -0.47, -0.14)), Vector((-0.02, -0.43, -0.22)), 0.026)
    _add_curved_spike(bm_chin, Vector((0.025, -0.45, -0.05)), Vector((0.03, -0.47, -0.14)), Vector((0.02, -0.43, -0.22)), 0.026)
    _add_curved_spike(bm_chin, Vector((0.0, -0.37, -0.06)), Vector((0.0, -0.35, -0.12)), Vector((0.0, -0.30, -0.16)), 0.020)
    _make_mesh_obj(f"{name}_ChinSpikes", bm_chin, col_secondary, mat_horn, jaw_obj, f"{target_id}_chin_spikes")

    # ------------------------------------------------------------------
    # 6. LAYERED OVERLAPPING VENTRAL & LATERAL NECK PLATES
    # ------------------------------------------------------------------
    bm_plates = bmesh.new()
    for i in range(9):
        t = i / 8.0
        # Walk along front surface of curved neck
        p_center = neck_pts[min(16, int(15 - t * 14))] + Vector((0.0, -0.165 - t * 0.115, -0.015))
        w = 0.22 + t * 0.34
        ln = 0.11 + t * 0.06
        _add_plate(bm_plates, p_center, Vector((0.0, -0.92, -0.38)), w, ln, 0.028)

    # Lateral neck armor scale rows (L/R)
    for sx in (-1.0, 1.0):
        for row_idx in range(7):
            t = row_idx / 6.0
            base_c = neck_pts[min(16, int(14 - t * 12))]
            for col_idx in range(3):
                u = col_idx / 2.0
                lat_pos = base_c + Vector((
                    sx * (0.14 + t * 0.09 + 0.02 * math.sin(u * math.pi)),
                    -0.02 + u * 0.22,
                    0.02 - t * 0.04,
                ))
                nrm = Vector((sx * 0.88, -0.25 + u * 0.35, -0.18))
                _add_plate(bm_plates, lat_pos, nrm, 0.12 + t * 0.04, 0.115 + t * 0.03, 0.024)

    plates_obj = _make_mesh_obj(f"{name}_NeckPlates", bm_plates, col_plates, mat_skin, root_obj, f"{target_id}_neck_plates")
    _apply_voxel_remesh_and_detail(plates_obj, voxel_size=voxel_size * 1.25, smooth_iters=2, disp_strength=disp_strength * 0.55, voronoi_scale=0.055)
    affected.append(f"{target_id}_neck_plates")

    return {"affected_engine_ids": affected}
