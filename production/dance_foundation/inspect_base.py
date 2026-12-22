import bpy
from pathlib import Path
from mathutils import Vector

out=Path(bpy.data.filepath).parent.parent
s=bpy.context.scene
cam=bpy.data.objects.new("Adult inspection",bpy.data.cameras.new("Adult inspection"))
s.collection.objects.link(cam)
cam.data.type="ORTHO"
cam.data.ortho_scale=2.05
for name,loc,target,scale in [
    ("front",(0,-4,.95),(0,0,.90),2.05),
    ("three_quarter",(2.4,-3.7,1.30),(0,0,.90),2.05),
    ("face",(1,-2,1.72),(0,0,1.63),.38),
    ("profile",(4,0,.95),(0,0,.90),2.05),
    ("rear",(2.4,3.7,1.3),(0,0,.90),2.05)]:
    cam.location=loc
    cam.rotation_euler=(Vector(target)-cam.location).to_track_quat("-Z","Y").to_euler()
    cam.data.ortho_scale=scale
    s.camera=cam
    s.render.resolution_x=600
    s.render.resolution_y=850 if name!="face" else 600
    s.render.filepath=str(out/("base_"+name+".png"))
    bpy.ops.render.render(write_still=True)
