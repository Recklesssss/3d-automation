"""Validate the saved Trinity short scene before rendering or handoff."""
import bpy
import json
import math
from pathlib import Path

scene = bpy.context.scene
out = Path(bpy.data.filepath).resolve().parent
errors = []
rig_names = ("Arthur", "Scott", "YoungArthur")
for name in rig_names:
    rig = bpy.data.objects.get(name)
    if rig is None or rig.type != "ARMATURE":
        errors.append(f"Missing character armature: {name}")
        continue
    if len(rig.data.bones) != 19:
        errors.append(f"{name} has {len(rig.data.bones)} bones, expected the preserved 19-bone rig")
for name in ("Arthur", "Scott", "YoungArthur"):
    rig = bpy.data.objects.get(name)
    if rig and (not rig.animation_data or not rig.animation_data.action):
        errors.append(f"Missing animation action: {name}")

for side in ("L", "R"):
    for part in (f"Scott_Hand_{side}", f"Scott_Forearm_{side}", f"Scott_PajamaSleeve_{side}"):
        obj = bpy.data.objects.get(part)
        if obj is None:
            errors.append(f"Missing first-person hand component: {part}")
        elif obj.hide_render:
            errors.append(f"First-person hand component is hidden from render: {part}")

markers = [m for m in scene.timeline_markers if m.camera]
if len(markers) != 18:
    errors.append(f"Expected 18 camera cuts, found {len(markers)}")
for marker in markers:
    if marker.camera is None or marker.camera.type != "CAMERA":
        errors.append(f"Invalid camera assignment: {marker.name}")

train = bpy.data.objects.get("Toy train motion root")
path = bpy.data.objects.get("Toy train path")
if train is None or not any(c.type == "FOLLOW_PATH" and c.target == path for c in train.constraints):
    errors.append("Toy train is missing its animated Follow Path constraint")
if path is None or not path.data.animation_data or not path.data.animation_data.action:
    errors.append("Toy train path has no animated evaluation time")

if scene.render.resolution_x != 720 or scene.render.resolution_y != 1280:
    errors.append("Scene is not configured for the expected 720x1280 vertical format")
if scene.render.fps != 24:
    errors.append("Scene FPS is not 24")
if scene.frame_start != 1 or scene.frame_end != 1824:
    errors.append("Unexpected timeline range; expected 76 seconds at 24 fps")

finite_samples = [1, 96, 240, 420, 720, 1050, 1420, 1640, 1824]
for f in finite_samples:
    scene.frame_set(f)
    for name in ("Arthur", "YoungArthur"):
        rig = bpy.data.objects.get(name)
        if rig:
            for bone in rig.pose.bones:
                if not all(math.isfinite(v) for row in bone.matrix for v in row):
                    errors.append(f"Non-finite pose on {name}.{bone.name} at frame {f}")
                    break

report = {
    "status": "passed" if not errors else "failed",
    "errors": errors,
    "timeline": {"start": scene.frame_start, "end": scene.frame_end, "fps": scene.render.fps},
    "resolution": [scene.render.resolution_x, scene.render.resolution_y],
    "rigs": [
        {"name": name,
         "exists": bool(bpy.data.objects.get(name)),
         "bone_count": len(bpy.data.objects[name].data.bones) if bpy.data.objects.get(name) else None}
        for name in rig_names
    ],
    "camera_cuts": [{"name": m.name, "frame": m.frame, "camera": m.camera.name} for m in markers],
    "train_path_animated": bool(path and path.data.animation_data and path.data.animation_data.action),
    "first_person_hands_visible": all(not bpy.data.objects[n].hide_render for side in ("L", "R") for n in (f"Scott_Hand_{side}", f"Scott_Forearm_{side}", f"Scott_PajamaSleeve_{side}") if n in bpy.data.objects),
    "audio": "Not embedded; add the approved narration during editorial assembly.",
}
(out / "scene_validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print("TRINITY_SCENE_VALIDATION", report["status"], errors, flush=True)
if errors:
    raise RuntimeError("Trinity scene validation failed: " + "; ".join(errors))
