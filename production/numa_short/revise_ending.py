"""Correct the final gesture on the already-built editable scene."""
import bpy
import math
from mathutils import Euler, Vector
from pathlib import Path

out=Path(bpy.data.filepath).parent
rig=bpy.data.objects["Alex"]
scene=bpy.context.scene
angles={"hips":(0,0,0),"spine":(0,0,0),"neck":(0,0,0),
        "head":(-4,0,16),"chest":(-4,0,0),"jaw":(5,0,0),
        "upper_arm_L":(-8,-115,0),"forearm_L":(0,0,0),"hand_L":(0,0,0),
        "upper_arm_R":(-15,72,0),"forearm_R":(-15,0,0),"hand_R":(0,0,0)}
for f in [1019,1021,1024,1027,1030,1033,1036]:
    for name,xyz in angles.items():
        pb=rig.pose.bones[name]
        basis=rig.data.bones[name].matrix_local.to_quaternion()
        q=Euler(tuple(math.radians(x) for x in xyz),"XYZ").to_quaternion()
        pb.rotation_mode="QUATERNION"
        pb.rotation_quaternion=basis.inverted() @ q @ basis
        pb.keyframe_insert(data_path="rotation_quaternion",frame=f,group=name)
scene.frame_set(1)
cam=bpy.data.objects["Freeze"]
cam.location=(.75,-2.6,1.60)
cam.rotation_euler=(Vector((0,0,1.40))-cam.location).to_track_quat("-Z","Y").to_euler()
cam.data.lens=30
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(out/"numa_short_revision.blend"))
scene.frame_set(1028)
scene.render.resolution_percentage=55
scene.render.filepath=str(out/"ending_test.png")
bpy.ops.render.render(write_still=True)
