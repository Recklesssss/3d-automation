"""Build the editable Trinity Killer YouTube Short in Blender 5.1.

Run from the repository root with:
  blender --background --factory-startup --python-exit-code 1 --python production/trinity_short/build.py

The build reuses engine/stylized_library.py and its existing 19-bone character rig.
"""
from __future__ import annotations

import bpy
import bmesh
import json
import math
import os
import sys
from pathlib import Path
from mathutils import Euler, Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))
import stylized_library as lib  # noqa: E402

OUT = ROOT / "build_output" / "trinity_short"
OUT.mkdir(parents=True, exist_ok=True)
FPS = 24
DURATION = 76.0
END = round(DURATION * FPS)
V = Vector

bpy.context.preferences.filepaths.save_version = 0
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
for collection in list(bpy.data.collections):
    if collection.name != "Collection":
        bpy.data.collections.remove(collection)
root = bpy.data.collections.get("Collection")
root.name = "TRINITY_SHORT"


def collection(name, parent=root):
    c = bpy.data.collections.new(name)
    parent.children.link(c)
    return c


arcade_col = collection("01_ARCADE")
room_col = collection("02_LOCKED_ROOM")
foundation_col = collection("03_FOUNDATION")
memory_col = collection("04_MEMORY_FRAGMENTS")
character_col = collection("CHARACTERS")
camera_col = collection("CAMERAS")
light_col = collection("LIGHTS")


def material(name, rgb, roughness=0.78):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    rgba = (*rgb, 1.0)
    m.diffuse_color = rgba
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = roughness
    return m


M = {
    "arcade_floor": material("Arcade | charcoal tile", (.105, .12, .15)),
    "arcade_wall": material("Arcade | midnight blue", (.055, .105, .16)),
    "arcade_trim": material("Arcade | warm trim", (.72, .39, .17)),
    "cabinet_red": material("Cabinet | red", (.55, .12, .12)),
    "cabinet_blue": material("Cabinet | blue", (.10, .27, .48)),
    "cabinet_green": material("Cabinet | green", (.12, .36, .26)),
    "screen": material("Cabinet | screen glow", (.12, .40, .52), .38),
    "button": material("Cabinet | buttons", (.90, .58, .18), .42),
    "room_floor": material("Room | muted brown floor", (.22, .16, .12)),
    "room_wall": material("Room | desaturated teal", (.12, .20, .20)),
    "room_wall_alt": material("Room | old plaster", (.35, .29, .22)),
    "wood": material("Wood | dark walnut", (.26, .15, .085)),
    "wood_light": material("Wood | worn oak", (.48, .31, .17)),
    "metal": material("Metal | dull steel", (.22, .25, .26), .45),
    "lock": material("Lock | tarnished brass", (.55, .36, .12), .4),
    "pajama": material("Scott | pale blue cotton", (.43, .66, .76)),
    "pajama_trim": material("Scott | cream piping", (.84, .82, .70)),
    "train_red": material("Toy train | brick red", (.62, .16, .12)),
    "train_blue": material("Toy train | muted blue", (.12, .31, .48)),
    "train_gold": material("Toy train | brass", (.76, .49, .16), .45),
    "track": material("Toy train | dark track", (.12, .095, .075)),
    "concrete": material("Foundation | concrete", (.39, .40, .37)),
    "memory_dark": material("Memory | silhouette", (.035, .045, .052), .95),
    "memory_wall": material("Memory | charcoal walls", (.055, .065, .072)),
    "water": material("Memory | still bath water", (.10, .25, .31), .28),
    "porcelain": material("Memory | porcelain", (.76, .75, .68)),
}


def move_to_collection(obj, target):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    target.objects.link(obj)
    return obj


def cube(name, loc, size, mat, target, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    move_to_collection(obj, target)
    if mat:
        obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Soft cut edges", "BEVEL")
        mod.width = bevel
        mod.segments = 1
    return obj


def ico(name, loc, scale, mat, target, subdivisions=2):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdivisions, radius=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    move_to_collection(obj, target)
    if mat:
        obj.data.materials.append(mat)
    for p in obj.data.polygons:
        p.use_smooth = False
    return obj


def cylinder(name, loc, radius, depth, mat, target, vertices=10, rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth,
                                        location=loc, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    move_to_collection(obj, target)
    if mat:
        obj.data.materials.append(mat)
    return obj


def add_segment(name, base, tip, rx, ry, mat, target, rig=None, bone=None):
    bm = bmesh.new()
    lib._add_lock(bm, V(base), V(tip), rx, ry, segs=8, mid_scale=.98)
    obj = lib._faceted_obj(name, bm, target, mat)
    if rig and bone:
        lib._weight_single(obj, rig, bone)
    return obj


def pose(rig, frame, angles):
    for bone_name, xyz in angles.items():
        pb = rig.pose.bones.get(bone_name)
        if pb is None:
            continue
        basis = rig.data.bones[bone_name].matrix_local.to_quaternion()
        q = Euler(tuple(math.radians(v) for v in xyz), "XYZ").to_quaternion()
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = basis.inverted() @ q @ basis
        pb.keyframe_insert(data_path="rotation_quaternion", frame=frame, group=bone_name)


def frame(seconds):
    return round(seconds * FPS) + 1


def linearize_action(obj):
    if not obj.animation_data or not obj.animation_data.action:
        return
    for fc in obj.animation_data.action.fcurves:
        for key in fc.keyframe_points:
            key.interpolation = "BEZIER"
            key.handle_left_type = "AUTO_CLAMPED"
            key.handle_right_type = "AUTO_CLAMPED"


def add_rig(name, archetype, hair, shirt, shorts, shoes, skin, hair_rgb, loc, target=character_col):
    col = collection(name, target)
    rig = lib.build_stylized_character(
        name, col, archetype=archetype, hair_style=hair,
        shirt_rgb=shirt, shorts_rgb=shorts, shoe_rgb=shoes,
        skin_rgb=skin, hair_rgb=hair_rgb, engine_id=name,
    )
    rig.location = loc
    return rig, col
