import bpy, math
from mathutils import Vector
r=bpy.data.objects["Performer"]
r.animation_data.action=None
p=r.pose.bones["Pelvis"]
p.location=r.data.bones["Pelvis"].matrix_local.to_3x3().inverted() @ Vector((0,0,-.035))
for side in ("L","R"):
    c=r.pose.bones["Shin."+side].constraints[0]
    for i in range(8):
        c.pole_angle=i*math.pi/4
        bpy.context.view_layer.update()
        print("IK",side,i,tuple(round(v,3) for v in r.pose.bones["Shin."+side].head))
