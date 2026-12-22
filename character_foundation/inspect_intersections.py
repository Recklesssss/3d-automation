"""Locate nonadjacent self-intersections in the saved body mesh."""
import bpy
from mathutils.bvhtree import BVHTree
obj=bpy.data.objects["Body_Mesh"]
m=obj.data
tree=BVHTree.FromPolygons([v.co for v in m.vertices],[list(p.vertices) for p in m.polygons])
for a,b in tree.overlap(tree):
    if a>=b or set(m.polygons[a].vertices)&set(m.polygons[b].vertices):
        continue
    print("INTERSECTION",a,b,tuple(round(c,4) for c in m.polygons[a].center),
          tuple(round(c,4) for c in m.polygons[b].center))
