"""Verify the saved foundation in Blender without modifying it."""
import bpy
import json
import os
from mathutils.bvhtree import BVHTree

bpy.context.view_layer.update()
head=bpy.data.objects["Head_Mesh"]
body=bpy.data.objects["Body_Mesh"]
face=bpy.data.collections["FACE"]
groom=bpy.data.collections.get("GROOM")
def tree(obj):
    return BVHTree.FromPolygons(
        [obj.matrix_world @ v.co for v in obj.data.vertices],
        [list(p.vertices) for p in obj.data.polygons])
ht=tree(head)
parts={}
for obj in list(face.objects)+(list(groom.objects) if groom else []):
    if obj==head: continue
    parts[obj.name]={"parent":obj.parent.name if obj.parent else None,
                     "head_contact_pairs":len(ht.overlap(tree(obj)))}
result={"head_body_contact_pairs":len(ht.overlap(tree(body))),
        "facial_parts":parts,
        "armatures":sum(o.type=="ARMATURE" for o in bpy.context.scene.objects),
        "mesh_objects":sum(o.type=="MESH" for o in bpy.context.scene.objects)}
result["passed"]=(result["head_body_contact_pairs"]>0 and
    all(p["parent"]==head.name and p["head_contact_pairs"]>0 for p in parts.values()))
path=os.path.join(os.path.dirname(bpy.data.filepath),"saved_scene_validation.json")
with open(path,"w",encoding="utf8") as f: json.dump(result,f,indent=2)
print("SAVED_SCENE_VALIDATION",json.dumps(result),flush=True)
if not result["passed"]: raise RuntimeError("Saved attachment validation failed")
