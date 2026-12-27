"""Phase 1: Normalize `clo_pants_fitted_test.blend` into clean, relaxed-rest-pose
reusable base assets (`base_adult_male.blend`, `base_adult_female.blend`,
`base_child.blend`) with zero poke-through and grounded feet (Z_min = 0.0).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(r"c:\Users\Brook\Desktop\EDITING\3d automation")
SRC_BLEND = ROOT / "build_output" / "wardrobe_fit_tests" / "clo_pants_fitted_test.blend"
LIB_DIR = ROOT / "assets" / "library"


def _apply_all_transforms(obj):
    if obj.type != "MESH":
        return
    mw = obj.matrix_local.copy()
    if mw != Matrix.Identity(4):
        obj.data.transform(mw)
        obj.matrix_local = Matrix.Identity(4)
        obj.data.update()


def _apply_modifier_by_name(obj, mod_name: str):
    if mod_name not in obj.modifiers:
        return
    bpy.context.view_layer.objects.active = obj
    with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
        bpy.ops.object.modifier_apply(modifier=mod_name)


def _bvh_push_out(garment, body, min_offset: float = 0.009):
    """Push any garment vertex closer than `min_offset` (or inside) outside `body`."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()
    eval_body = body.evaluated_get(depsgraph)
    bm = bmesh.new()
    bm.from_mesh(eval_body.to_mesh())
    eval_body.to_mesh_clear()
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bvh = BVHTree.FromBMesh(bm, epsilon=0.0)
    bm.free()

    pushed = 0
    for v in garment.data.vertices:
        loc, n, _, dist = bvh.find_nearest(v.co)
        if loc is None:
            continue
        signed = (v.co - loc).dot(n)
        if signed < min_offset:
            v.co = loc + n * min_offset
            pushed += 1
    garment.data.update()
    return pushed


def _transfer_nearest_weights(garment, body, arm_obj):
    """Transfer 19-bone weights cleanly from `body` to `garment` by nearest vertex."""
    from mathutils.kdtree import KDTree

    kd = KDTree(len(body.data.vertices))
    for i, v in enumerate(body.data.vertices):
        kd.insert(v.co, i)
    kd.balance()

    src_names = {g.index: g.name for g in body.vertex_groups}
    for g in list(garment.vertex_groups):
        garment.vertex_groups.remove(g)
    dst_groups = {b.name: garment.vertex_groups.new(name=b.name) for b in arm_obj.data.bones}

    for v in garment.data.vertices:
        _, idx, _ = kd.find(v.co)
        for assign in body.data.vertices[idx].groups:
            gname = src_names.get(assign.group)
            if gname in dst_groups and assign.weight > 0.001:
                dst_groups[gname].add([v.index], float(assign.weight), "REPLACE")


def _clean_faceted_shading(obj):
    for p in obj.data.polygons:
        p.use_smooth = False
    obj.data.update()


def _pose_to_relaxed_rest(arm_obj, meshes: list):
    """Move outstretched A/T-pose into a relaxed standing neutral pose, bake onto
    meshes, and set as the new Rest Pose."""
    arm_obj.data.pose_position = "POSE"
    # Clear any stray pose offsets & unlock rotations first
    for pb in arm_obj.pose.bones:
        pb.lock_location = (False, False, False)
        pb.lock_rotation = (False, False, False)
        pb.lock_rotation_w = False
        pb.location = Vector((0, 0, 0))
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = Matrix.Identity(3).to_quaternion()
        pb.scale = Vector((1, 1, 1))
    bpy.context.view_layer.update()

    # Helper: rotate bone in pose mode so its world direction matches target_dir
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")

    def aim_bone(bone_name: str, target_dir: Vector):
        pb = arm_obj.pose.bones[bone_name]
        bpy.context.view_layer.update()
        bpy.context.scene.frame_set(bpy.context.scene.frame_current)
        cur_dir = (pb.tail - pb.head).normalized()
        tgt = target_dir.normalized()
        q_world = cur_dir.rotation_difference(tgt)
        q_local = (pb.matrix.to_3x3().inverted() @ q_world.to_matrix() @ pb.matrix.to_3x3()).to_quaternion()
        pb.rotation_quaternion = pb.rotation_quaternion @ q_local
        bpy.context.view_layer.update()
        bpy.context.scene.frame_set(bpy.context.scene.frame_current)

    # Bring arms down naturally (~16 deg outward from vertical, smooth shoulder line)
    aim_bone("upper_arm_R", Vector((-0.28, -0.04, -1.0)))
    aim_bone("forearm_R", Vector((-0.18, -0.18, -1.0)))
    aim_bone("hand_R", Vector((-0.14, -0.16, -1.0)))

    aim_bone("upper_arm_L", Vector((0.28, -0.04, -1.0)))
    aim_bone("forearm_L", Vector((0.18, -0.18, -1.0)))
    aim_bone("hand_L", Vector((0.14, -0.16, -1.0)))

    # Bring legs to natural straight hip-width stance (no knock-knees)
    aim_bone("thigh_R", Vector((0.02, 0.0, -1.0)))
    aim_bone("shin_R", Vector((0.0, 0.0, -1.0)))
    aim_bone("foot_R", Vector((0.0, -1.0, -0.12)))

    aim_bone("thigh_L", Vector((-0.02, 0.0, -1.0)))
    aim_bone("shin_L", Vector((0.0, 0.0, -1.0)))
    aim_bone("foot_L", Vector((0.0, -1.0, -0.12)))

    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "XYZ"
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    bpy.context.scene.frame_set(bpy.context.scene.frame_current)

    # Bake current deformed pose onto each mesh (keeping a fresh Armature modifier)
    for m_obj in meshes:
        # Remove Decimate after applying so we have clean editable faceted geometry
        for mod in list(m_obj.modifiers):
            if mod.type == "DECIMATE":
                _apply_modifier_by_name(m_obj, mod.name)
        for mod in list(m_obj.modifiers):
            if mod.type == "ARMATURE":
                _apply_modifier_by_name(m_obj, mod.name)
        new_arm = m_obj.modifiers.new("Armature", "ARMATURE")
        new_arm.object = arm_obj

    # Apply current pose as the new Rest Pose
    bpy.context.view_layer.objects.active = arm_obj
    with bpy.context.temp_override(object=arm_obj, active_object=arm_obj, selected_objects=[arm_obj]):
        bpy.ops.object.mode_set(mode="POSE")
        bpy.ops.pose.armature_apply(selected=False)
        bpy.ops.object.mode_set(mode="OBJECT")

    # Normalize root bone to ground midpoint (0,0,0) -> (0,-0.22,0)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_obj.data.edit_bones
    eb["root"].head = Vector((0.0, 0.0, 0.0))
    eb["root"].tail = Vector((0.0, -0.22, 0.0))
    bpy.ops.object.mode_set(mode="OBJECT")


def _ground_character(arm_obj, meshes: list):
    """Shift all meshes and non-root bones in Z so lowest vertex sits at Z = 0.0."""
    min_z = min(min(v.co.z for v in m.data.vertices) for m in meshes if len(m.data.vertices) > 0)
    dz = -min_z
    if abs(dz) > 1e-6:
        for m in meshes:
            for v in m.data.vertices:
                v.co.z += dz
            m.data.update()
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.object.mode_set(mode="EDIT")
        for b in arm_obj.data.edit_bones:
            if b.name != "root":
                b.head.z += dz
                b.tail.z += dz
        bpy.ops.object.mode_set(mode="OBJECT")


def _reshape_archetype(arm_obj, meshes: list, archetype: str):
    """Derive `adult_female` (1.66m) or `child` (1.28m, larger head ratio) from
    the normalized `adult_male` (1.75m) base."""
    if archetype == "adult_male":
        return

    if archetype == "adult_female":
        h_scale = 1.66 / 1.75
        sh_x_scale = 0.86
        hip_x_scale = 1.04
        waist_x_scale = 0.86
        head_scale = 0.94
        z_head_pivot = arm_obj.data.bones["head"].head_local.z
        def warp(co: Vector) -> Vector:
            p = co.copy()
            # Head slightly refined
            if p.z >= z_head_pivot:
                p.x *= head_scale
                p.y *= head_scale
            else:
                tz = p.z / 1.75
                # Narrower shoulders (tz ~0.78), slimmer waist (tz ~0.58), fuller hips (tz ~0.50)
                sh_w = max(0.0, 1.0 - abs(tz - 0.78) / 0.14)
                wa_w = max(0.0, 1.0 - abs(tz - 0.60) / 0.10)
                hp_w = max(0.0, 1.0 - abs(tz - 0.50) / 0.10)
                p.x *= 1.0 - (1.0 - sh_x_scale) * sh_w - (1.0 - waist_x_scale) * wa_w + (hip_x_scale - 1.0) * hp_w
            p *= h_scale
            return p
    else:  # child (1.28m with smooth 1:5.5 childlike head-to-body ratio, zero chest crease)
        body_scale = 1.18 / 1.75
        head_scale = 0.86
        z_neck = arm_obj.data.bones["neck"].head_local.z
        def warp(co: Vector) -> Vector:
            p = co.copy()
            t = max(0.0, min(1.0, (p.z - (z_neck - 0.10)) / 0.18))
            w = t * t * (3.0 - 2.0 * t)
            p_body = Vector((p.x * 0.94 * body_scale, p.y * body_scale, p.z * body_scale))
            p_head = Vector((0.0, 0.0, z_neck * body_scale)) + (p - Vector((0.0, 0.0, z_neck))) * head_scale
            return p_body.lerp(p_head, w)

    for m in meshes:
        for v in m.data.vertices:
            v.co = warp(v.co)
        m.data.update()

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    for b in arm_obj.data.edit_bones:
        if b.name != "root":
            b.head = warp(b.head)
            b.tail = warp(b.tail)
    bpy.ops.object.mode_set(mode="OBJECT")
    _ground_character(arm_obj, meshes)


def _rename_archetype(arm_obj, body, top, pants, prefix: str):
    arm_obj.name = prefix
    arm_obj.data.name = f"{prefix}_Rig"
    body.name = f"{prefix}_BodyBase"
    top.name = f"{prefix}_Top"
    pants.name = f"{prefix}_Pants"
    for m in (body, top, pants):
        m.parent = arm_obj
        for mod in m.modifiers:
            if mod.type == "ARMATURE":
                mod.object = arm_obj


def build_normalized_bases():
    LIB_DIR.mkdir(parents=True, exist_ok=True)
    for arch, fname, prefix in [
        ("adult_male", "base_adult_male.blend", "AdultMaleBase"),
        ("adult_female", "base_adult_female.blend", "AdultFemaleBase"),
        ("child", "base_child.blend", "ChildBase"),
    ]:
        bpy.ops.wm.open_mainfile(filepath=str(SRC_BLEND.resolve()))
        arm = bpy.data.objects["AdultMaleBase"]
        body = bpy.data.objects["AdultMaleBase_BodyBase"]
        top = bpy.data.objects["Top"]
        pants = bpy.data.objects["Pants"]
        meshes = [body, top, pants]

        # 1. Bake garment modifiers & apply cm->m transforms
        for g in (pants, top):
            for mod in list(g.modifiers):
                if mod.type in ("SHRINKWRAP",):
                    _apply_modifier_by_name(g, mod.name)
                elif mod.type == "SUBSURF":
                    g.modifiers.remove(mod)
            _apply_all_transforms(g)

        # 2. Convert outstretched A/T-pose -> natural relaxed standing rest pose
        _pose_to_relaxed_rest(arm, meshes)
        _ground_character(arm, meshes)

        # 3. Derive archetype proportions, eliminate any poke-through, & transfer clean weights
        _reshape_archetype(arm, meshes, arch)
        p_top = _bvh_push_out(top, body, min_offset=0.011)
        p_pants = _bvh_push_out(pants, body, min_offset=0.012)
        _transfer_nearest_weights(top, body, arm)
        _transfer_nearest_weights(pants, body, arm)
        for m in meshes:
            _clean_faceted_shading(m)
        _rename_archetype(arm, body, top, pants, prefix)

        # Tag metadata
        arm["base_source"] = "clo_pants_fitted_test_normalized"
        arm["archetype"] = arch
        top["wardrobe_slot"] = "top"
        pants["wardrobe_slot"] = "bottom"

        out_path = LIB_DIR / fname
        bpy.ops.wm.save_as_mainfile(filepath=str(out_path.resolve()))
        xmin = min(min(v.co.x for v in m.data.vertices) for m in meshes)
        xmax = max(max(v.co.x for v in m.data.vertices) for m in meshes)
        zmin = min(min(v.co.z for v in m.data.vertices) for m in meshes)
        zmax = max(max(v.co.z for v in m.data.vertices) for m in meshes)
        print(f"SAVED {fname}: height={zmax-zmin:.3f}m, x=[{xmin:.3f},{xmax:.3f}], z_min={zmin:.4f}, pushed=(top:{p_top}, pants:{p_pants}), bones={len(arm.data.bones)}")


if __name__ == "__main__":
    build_normalized_bases()
