"""Create a separate, provisional rig and inspect joint deformation."""
import bpy
import json
import math
import os
from mathutils import Vector, Quaternion
from mathutils.bvhtree import BVHTree

out=os.path.abspath("build_output/deformation_review")
os.makedirs(out,exist_ok=True)
bpy.context.preferences.filepaths.save_version=0
scene=bpy.context.scene
body=bpy.data.objects["Body_Mesh"]
head=bpy.data.objects["Head_Mesh"]
V=Vector
arm=bpy.data.armatures.new("Review_Skeleton")
rig=bpy.data.objects.new("DEFORMATION_TEST_RIG",arm)
scene.collection.objects.link(rig)
bpy.ops.object.select_all(action="DESELECT")
rig.select_set(True)
bpy.context.view_layer.objects.active=rig
bpy.ops.object.mode_set(mode="EDIT")
segments={}
def bone(name,a,b,parent=None,deform=True):
    e=arm.edit_bones.new(name)
    e.head=V(a)
    e.tail=V(b)
    if parent: e.parent=arm.edit_bones[parent]
    e.use_deform=deform
    segments[name]=(V(a),V(b))
    return e
bone("Root",(0,0,0),(0,0,.10),deform=False)
bone("Pelvis",(0,0,.43),(0,0,.51),"Root")
bone("Spine",(0,0,.51),(0,0,.62),"Pelvis")
bone("Chest",(0,0,.62),(0,0,.75),"Spine")
bone("Neck",(0,0,.75),(0,0,.80),"Chest")
bone("Head",(0,0,.80),(0,0,.98),"Neck")
for s,label in ((1,"L"),(-1,"R")):
    sh=(s*.105,0,.737)
    el=(s*.204,0,.62533)
    wr=(s*.294,-.007,.51992)
    bone("Clavicle."+label,(s*.018,0,.72),sh,"Chest")
    bone("UpperArm."+label,sh,el,"Clavicle."+label)
    bone("Forearm."+label,el,wr,"UpperArm."+label)
    bone("Hand."+label,wr,(s*.348,-.007,.457),"Forearm."+label)
    def mapped(p):
        return (p.x,p.y,.45+(p.z-.43)*(.287/.275))
    direction=V((s*.66,0,-.75)).normalized()
    across=V((0,1,0))
    wrist=V((s*.294,-.007,.497))
    bend=V((-s*.45,0,-.20))
    for digit,offset,length in zip(("Index","Middle","Ring","Little"),
                                   (-.0165,-.0055,.0055,.0165),(.037,.044,.041,.032)):
        p=wrist+direction*.041+across*offset
        mid=p+direction*length*.53+bend*.002
        tip=p+direction*length+bend*.010
        bone(digit+"01."+label,mapped(p),mapped(mid),"Hand."+label)
        bone(digit+"02."+label,mapped(mid),mapped(tip),digit+"01."+label)
    thumbdir=(direction*.72-across*.70).normalized()
    thumb=wrist+direction*.027-across*.020
    mid=thumb+thumbdir*.017
    tip=thumb+thumbdir*.028+direction*.003
    bone("Thumb01."+label,mapped(thumb),mapped(mid),"Hand."+label)
    bone("Thumb02."+label,mapped(mid),mapped(tip),"Thumb01."+label)
    hip=(s*.049,.005,.45)
    knee=(s*.062,-.006,.2564)
    ankle=(s*.067,.014,.0764)
    bone("Thigh."+label,hip,knee,"Pelvis")
    bone("Shin."+label,knee,ankle,"Thigh."+label)
    bone("Foot."+label,ankle,(s*.067,-.046,.025),"Shin."+label)
    bone("Toe."+label,(s*.067,-.046,.025),(s*.067,-.074,.012),"Foot."+label)
bpy.ops.object.mode_set(mode="OBJECT")
rig.show_in_front=True
rig["purpose"]="Provisional joint deformation review"
sigmas={"Pelvis":.092,"Spine":.083,"Chest":.098,"Neck":.035,"Head":.04,
        "Clavicle":.038,"UpperArm":.037,"Forearm":.030,"Hand":.026,
        "Thigh":.056,"Shin":.040,"Foot":.035,"Toe":.025,
        "Index":.007,"Middle":.007,"Ring":.007,"Little":.006,"Thumb":.009}
names=[n for n in segments if n!="Root"]
groups={n:body.vertex_groups.new(name=n) for n in names}
def segment_distance(p,a,b):
    d=b-a
    t=max(0,min(1,(p-a).dot(d)/d.length_squared))
    return (p-(a+d*t)).length
weights_by_vertex=[]
for vert in body.data.vertices:
    p=vert.co
    scores=[]
    for name in names:
        a,b=segments[name]
        base=name.split(".")[0].rstrip("0123456789")
        d=segment_distance(p,a,b)
        score=-2*(d/sigmas[base])**2
        # Prevent influence from the opposite limb away from the midline.
        if name.endswith(".L") and p.x<-.018: score-=30
        if name.endswith(".R") and p.x>.018: score-=30
        scores.append((score,name))
    scores.sort(reverse=True)
    weights=[math.exp(q-scores[0][0]) for q,n in scores]
    total=sum(weights)
    weights_by_vertex.append({name:w/total for (_,name),w in zip(scores,weights) if w/total>1e-6})
# Smooth along connected mesh edges to blend shoulders, hips and ankles.
neighbors=[[] for v in body.data.vertices]
for edge in body.data.edges:
    a,b=edge.vertices
    neighbors[a].append(b)
    neighbors[b].append(a)
for iteration in range(6):
    updated=[]
    for i,old in enumerate(weights_by_vertex):
        adjacent=neighbors[i]
        if not adjacent:
            updated.append(old)
            continue
        new={name:w*.42 for name,w in old.items()}
        for j in adjacent:
            for name,w in weights_by_vertex[j].items():
                new[name]=new.get(name,0)+.58*w/len(adjacent)
        updated.append({name:w for name,w in new.items() if w>1e-6})
    weights_by_vertex=updated
for i,weights in enumerate(weights_by_vertex):
    top=sorted(weights.items(),key=lambda pair:pair[1],reverse=True)[:4]
    total=sum(w for name,w in top)
    for name,w in top:
        groups[name].add([i],w/total,"REPLACE")
mod=body.modifiers.new("Review deformation","ARMATURE")
mod.object=rig
mod.use_deform_preserve_volume=True
# The skull and its parented features follow the head bone rigidly.
bpy.context.view_layer.update()
world=head.matrix_world.copy()
head.parent=rig
head.parent_type="BONE"
head.parent_bone="Head"
bpy.context.view_layer.update()
head.matrix_world=world
bpy.context.view_layer.update()
scene["asset_status"]="Provisional deformation review only"
scene.camera=bpy.data.objects["front_three_quarter"]
scene.render.resolution_x=800
scene.render.resolution_y=1000
scene.render.resolution_percentage=100
scene.display.shading.color_type="MATERIAL"
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out,"deformation_review.blend"))
rest=[v.co.copy() for v in body.data.vertices]
edges=[tuple(e.vertices) for e in body.data.edges]
rest_lengths=[(rest[a]-rest[b]).length for a,b in edges]
faces=[list(p.vertices) for p in body.data.polygons]
def rotate(name,axis,angle):
    pb=rig.pose.bones[name]
    local=arm.bones[name].matrix_local.to_3x3().inverted() @ V(axis)
    pb.rotation_mode="QUATERNION"
    pb.rotation_quaternion=Quaternion(local.normalized(),math.radians(angle))
def reset():
    for pb in rig.pose.bones:
        pb.rotation_mode="QUATERNION"
        pb.rotation_quaternion=(1,0,0,0)
    bpy.context.view_layer.update()
def measure():
    bpy.context.view_layer.update()
    dg=bpy.context.evaluated_depsgraph_get()
    ev=body.evaluated_get(dg)
    mesh=ev.to_mesh()
    pts=[v.co.copy() for v in mesh.vertices]
    ev.to_mesh_clear()
    ratios=sorted((pts[a]-pts[b]).length/d for (a,b),d in zip(edges,rest_lengths) if d>1e-8)
    tree=BVHTree.FromPolygons(pts,faces)
    intersections=sum(1 for a,b in tree.overlap(tree) if a<b and not set(faces[a])&set(faces[b]))
    headtree=BVHTree.FromPolygons([head.matrix_world @ v.co for v in head.data.vertices],
                                  [list(p.vertices) for p in head.data.polygons])
    return {"max_edge_ratio":ratios[-1],"p95_edge_ratio":ratios[int(.95*(len(ratios)-1))],
            "min_edge_ratio":ratios[0],"edges_below_0_5":sum(r<.5 for r in ratios),
            "edges_above_1_5":sum(r>1.5 for r in ratios),
            "nonadjacent_intersection_pairs":intersections,
            "head_body_contact_pairs":len(tree.overlap(headtree))}
tests=[
 ("rest",[]),
 ("shoulder_raise",[("UpperArm.L",(0,1,0),-55)]),
 ("elbow_flex",[("Forearm.L",(.75,0,.66),80)]),
 ("wrist_bend",[("Hand.L",(.75,0,.66),30)]),
 ("hip_flex",[("Thigh.L",(1,0,0),-45)]),
 ("knee_flex",[("Shin.L",(1,0,0),75)]),
 ("ankle_flex",[("Foot.L",(1,0,0),-25)]),
 ("neck_turn",[("Neck",(0,0,1),25)]),
 ("finger_curl",[(digit+joint+".L",(0,1,0),35)
                   for digit in ("Index","Middle","Ring","Little","Thumb")
                   for joint in ("01","02")]),
]
results={}
close_data={
 "shoulder_raise":((.11,0,.73),.19),"elbow_flex":((.204,-.025,.625),.18),
 "wrist_bend":((.294,-.007,.52),.14),"hip_flex":((.049,-.02,.45),.23),
 "knee_flex":((.062,0,.256),.19),"ankle_flex":((.067,.0,.076),.17),
 "neck_turn":((0,0,.78),.23),"finger_curl":((.335,-.007,.48),.12)}
camdata=bpy.data.cameras.new("Temporary_Review_Close")
closecam=bpy.data.objects.new("Temporary_Review_Close",camdata)
scene.collection.objects.link(closecam)
camdata.type="ORTHO"
camdata.clip_start=.001
for label,rots in tests:
    reset()
    for name,axis,angle in rots: rotate(name,axis,angle)
    results[label]=measure()
    scene.render.filepath=os.path.join(out,label+".png")
    bpy.ops.render.render(write_still=True)
    if label in close_data:
        target,scale=close_data[label]
        target=V(target)
        closecam.location=target+V((.45,-.65,.28))
        closecam.rotation_euler=(target-closecam.location).to_track_quat("-Z","Y").to_euler()
        camdata.ortho_scale=scale
        scene.camera=closecam
        scene.render.filepath=os.path.join(out,label+"_close.png")
        bpy.ops.render.render(write_still=True)
        scene.camera=bpy.data.objects["front_three_quarter"]
reset()
report={"scope":"Provisional test rig, automatic distance-based weights",
        "tests":results,"limitations":[
        "Edge ratios cover the entire body and do not measure volume preservation.",
        "Intersection counts exclude adjacent faces and omit separate head contacts.",
        "Single-axis poses do not establish production rig compatibility.",
        "Finger weights and joint axes require manual refinement and additional pose tests."]}
with open(os.path.join(out,"deformation_report.json"),"w",encoding="utf8") as f:
    json.dump(report,f,indent=2)
print("DEFORMATION_REVIEW",json.dumps(results),flush=True)
