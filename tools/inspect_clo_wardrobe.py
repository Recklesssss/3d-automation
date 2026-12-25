"""Isolated inspection of CLO OBJ/MTL wardrobe assets.

Run from the repository root:
blender assets/library/stylized_adult_male_rigged.blend --background --python tools/inspect_clo_wardrobe.py

This does not fit garments, alter the character, or save over the source .blend.
"""
from __future__ import annotations

import json
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "assets" / "wardrobe_sources" / "raw"
OUT = ROOT / "build_output" / "wardrobe_asset_inspection"
OUT.mkdir(parents=True, exist_ok=True)

def world_bounds(obj):
    points = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    mins = [min(p[i] for p in points) for i in range(3)]
    maxs = [max(p[i] for p in points) for i in range(3)]
    return {"min": mins, "max": maxs, "dimensions": [maxs[i] - mins[i] for i in range(3)]}

def inspect_obj(filename, label):
    path = RAW / filename
    if not path.is_file():
        raise FileNotFoundError(f"Missing required asset: {path}")

    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=str(path))
    imported = [o for o in set(bpy.data.objects) - before if o.type == "MESH"]
    if not imported:
        raise RuntimeError(f"No mesh objects imported from {filename}")

    rows = []
    for obj in sorted(imported, key=lambda o: o.name):
        mats = []
        for slot_index, slot in enumerate(obj.material_slots):
            mat = slot.material
            mats.append({
                "slot": slot_index,
                "name": mat.name if mat else None,
                "diffuse_color": list(mat.diffuse_color) if mat else None,
                "specular_intensity": float(mat.specular_intensity) if mat else None,
                "roughness": (
                    float(next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"),
                               None).inputs["Roughness"].default_value)
                    if mat and mat.use_nodes and any(n.type == "BSDF_PRINCIPLED" for n in mat.node_tree.nodes)
                    else None
                ),
            })

        assignment_counts = {}
        for poly in obj.data.polygons:
            idx = int(poly.material_index)
            key = mats[idx]["name"] if idx < len(mats) else f"UNRESOLVED_SLOT_{idx}"
            assignment_counts[key] = assignment_counts.get(key, 0) + 1

        rows.append({
            "object": obj.name,
            "vertices": len(obj.data.vertices),
            "faces": len(obj.data.polygons),
            "bounds_world": world_bounds(obj),
            "material_slots": mats,
            "face_material_assignments": assignment_counts,
            "has_uv_layer": bool(obj.data.uv_layers),
            "has_vertex_groups": bool(obj.vertex_groups),
            "parent": obj.parent.name if obj.parent else None,
            "rotation_euler": list(obj.rotation_euler),
            "scale": list(obj.scale),
        })

    return rows

# Record the existing character scene without changing it.
armatures = [{"name": o.name, "type": o.type,
              "bone_names": [b.name for b in o.data.bones]}
             for o in bpy.data.objects if o.type == "ARMATURE"]
body_meshes = [{"name": o.name, "vertices": len(o.data.vertices),
                "bounds_world": world_bounds(o)}
               for o in bpy.data.objects if o.type == "MESH"]

report = {
    "blender_version": bpy.app.version_string,
    "source_scene": bpy.data.filepath,
    "character_armatures": armatures,
    "existing_meshes": body_meshes,
    "assets": {
        "Top.obj": inspect_obj("Top.obj", "Top"),
        "Pants.obj": inspect_obj("Pants.obj", "Pants"),
    },
    "orientation_note": (
        "Bounds and transforms are reported in the imported source orientation. "
        "These measurements alone do not prove which horizontal direction is front. "
        "Use a visual preview against the character before selecting an axis conversion."
    ),
}

report_path = OUT / "inspection_report.json"
report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
blend_path = OUT / "wardrobe_import_inspection.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

print("\n=== CLO WARDROBE INSPECTION ===")
print(json.dumps(report, indent=2))
print(f"\nREPORT: {report_path}")
print(f"BLEND: {blend_path}")
