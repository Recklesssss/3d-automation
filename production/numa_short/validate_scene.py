"""Check the saved project's cameras, rigs, animation and audio references."""
import bpy
import json
import math
from pathlib import Path

s=bpy.context.scene
out=Path(bpy.data.filepath).parent
rigs=[o for o in s.objects if o.type=="ARMATURE"]
markers=[m for m in s.timeline_markers if m.camera]
errors=[]
if len(rigs)!=4: errors.append("Expected four character rigs")
if len(markers)!=21: errors.append("Expected 21 camera cuts")
for rig in rigs:
    if len(rig.data.bones)!=19: errors.append(f"Unexpected bone count: {rig.name}")
    if not rig.animation_data or not rig.animation_data.action:
        errors.append(f"Missing animation: {rig.name}")
audio=[]
for strip in s.sequence_editor.strips:
    if strip.type=="SOUND":
        path=bpy.path.abspath(strip.sound.filepath)
        audio.append({"name":strip.name,"exists":Path(path).is_file()})
        if not Path(path).is_file(): errors.append(f"Missing sound: {path}")
samples=[]
for m in markers:
    s.frame_set(m.frame)
    samples.append({"frame":m.frame,"expected":m.camera.name,
                    "active":s.camera.name if s.camera else None})
    if not s.camera or s.camera.name!=m.camera.name:
        errors.append(f"Camera cut mismatch: {m.name}")
for f in [1,256,512,768,1019,1036]:
    s.frame_set(f)
    for rig in rigs:
        for bone in rig.pose.bones:
            if not all(math.isfinite(v) for row in bone.matrix for v in row):
                errors.append(f"Invalid pose: {rig.name}, frame {f}")
report={"status":"passed" if not errors else "failed","errors":errors,
        "frame_range":[s.frame_start,s.frame_end],"fps":s.render.fps,
        "resolution":[s.render.resolution_x,s.render.resolution_y],
        "rigs":[{"name":r.name,"bones":len(r.data.bones)} for r in rigs],
        "camera_cuts":samples,"audio":audio,
        "execution":"Deterministic Blender script using the existing stylized library. Scene staging and quaternion posing are implemented directly in the script."}
(out/"scene_validation.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
print("SCENE_VALIDATION",report["status"],errors,flush=True)
if errors: raise RuntimeError(str(errors))
