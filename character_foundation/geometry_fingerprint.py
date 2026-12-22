"""Print a geometry and material fingerprint for an open Blender project."""
import bpy
import hashlib
import struct

h=hashlib.sha256()
def text(value):
    data=value.encode("utf8")
    h.update(struct.pack("<I",len(data)))
    h.update(data)
def floats(values):
    for value in values: h.update(struct.pack("<f",value))
for obj in sorted((o for o in bpy.context.scene.objects if o.type=="MESH"),key=lambda o:o.name):
    text(obj.name)
    floats(value for row in obj.matrix_world for value in row)
    for vert in obj.data.vertices: floats(vert.co)
    for poly in obj.data.polygons:
        h.update(struct.pack("<I",len(poly.vertices)))
        for index in poly.vertices: h.update(struct.pack("<I",index))
    for mat in obj.data.materials:
        text(mat.name)
        floats(mat.diffuse_color)
print("FINGERPRINT",h.hexdigest(),flush=True)
