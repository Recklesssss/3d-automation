"""Rig and dress the adult foundation saved by build_reusable.py."""
import bpy
import math
import json
from pathlib import Path
from mathutils import Vector, Quaternion, Euler

V=Vector
OUT=Path(bpy.data.filepath).parent.parent
scene=bpy.context.scene
body=bpy.data.objects["Body_Mesh"]
head=bpy.data.objects["Head_Mesh"]
scene.render.fps=30
bpy.context.preferences.filepaths.save_version=0

def collection(name):
    c=bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c
wardrobe=collection("PERFORMER | wardrobe")
controls=collection("PERFORMER | rig")

def mat(name,rgb):
    m=bpy.data.materials.new(name)
    m.diffuse_color=(*rgb,1)
    m.use_nodes=True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value=(*rgb,1)
    m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value=.82
    return m
orange=mat("Cotton | orange",(.94,.19,.025))
hem=mat("Cotton | rib",(.64,.09,.012))
denim=mat("Denim | indigo",(.035,.095,.25))
stitch=mat("Denim | seam",(.12,.22,.39))
rubber=mat("Sneaker | sole",(.68,.69,.65))
canvas=mat("Sneaker | slate",(.12,.15,.19))
lace=mat("Sneaker | laces",(.80,.78,.69))
hairm=bpy.data.objects["Hair_Scalp"].data.materials[0]

# Match the construction profile used by build_reusable.py.
land=[(0,0),(.073,.09),(.245,.49),(.430,.92),(.555,1.16),(.705,1.43),(.765,1.51),(1,1.75)]
def transform(p):
    x,y,z=p
    zz=1.75+(z-1)
    for (a,b),(c,d) in zip(land,land[1:]):
        if z<=c:
            zz=b+(z-a)*(d-b)/(c-a)
            break
    t=max(0,min(1,(z-.725)/.055))
    t=t*t*(3-2*t)
    scale=1.8*(1-t)+1.08*t
    return V((x*scale,y*scale,zz))

arm=bpy.data.armatures.new("Performer skeleton")
rig=bpy.data.objects.new("Performer",arm)
controls.objects.link(rig)
rig.show_in_front=True
bpy.ops.object.select_all(action="DESELECT")
rig.select_set(True)
bpy.context.view_layer.objects.active=rig
bpy.ops.object.mode_set(mode="EDIT")
segments={}
def bone(name,a,b,parent=None,deform=True,raw=True):
    a=transform(a) if raw else V(a)
    b=transform(b) if raw else V(b)
    e=arm.edit_bones.new(name)
    e.head=a
    e.tail=b
    if parent: e.parent=arm.edit_bones[parent]
    e.use_deform=deform
    segments[name]=(a,b)
    return e
bone("Root",(0,0,0),(0,0,.10),deform=False)
bone("Pelvis",(0,.005,.43),(0,0,.51),"Root")
bone("Spine",(0,0,.51),(0,0,.62),"Pelvis")
bone("Chest",(0,0,.62),(0,0,.735),"Spine")
bone("Neck",(0,0,.735),(0,0,.78),"Chest")
bone("Head",(0,0,.78),(0,0,1),"Neck")
for sign,side in ((1,"L"),(-1,"R")):
    s=sign
    bone("Clavicle."+side,(s*.018,0,.72),(s*.105,0,.705),"Chest")
    bone("UpperArm."+side,(s*.105,0,.705),(s*.204,0,.598),"Clavicle."+side)
    bone("Forearm."+side,(s*.204,0,.598),(s*.294,-.007,.497),"UpperArm."+side)
    bone("Hand."+side,(s*.294,-.007,.497),(s*.321,-.007,.466),"Forearm."+side)
    direction=V((s*.66,0,-.75)).normalized()
    across=V((0,1,0))
    wrist=V((s*.294,-.007,.497))
    bend=V((-s*.45,0,-.20))
    for digit,offset,length in zip(("Index","Middle","Ring","Little"),
                                   (-.0165,-.0055,.0055,.0165),(.037,.044,.041,.032)):
        p=wrist+direction*.041+across*offset
        mid=p+direction*length*.53+bend*.002
        tip=p+direction*length+bend*.010
        bone(digit+"01."+side,p,mid,"Hand."+side)
        bone(digit+"02."+side,mid,tip,digit+"01."+side)
    thumbdir=(direction*.72-across*.70).normalized()
    p=wrist+direction*.027-across*.020
    mid=p+thumbdir*.017
    tip=p+thumbdir*.028+direction*.003
    bone("Thumb01."+side,p,mid,"Hand."+side)
    bone("Thumb02."+side,mid,tip,"Thumb01."+side)
    hip=(s*.049,.005,.43)
    knee=(s*.062,-.006,.245)
    ankle=(s*.067,.014,.073)
    toe=(s*.067,-.046,.025)
    bone("Thigh."+side,hip,knee,"Pelvis")
    bone("Shin."+side,knee,ankle,"Thigh."+side)
    bone("Foot."+side,ankle,toe,"Shin."+side)
    bone("Toe."+side,toe,(s*.067,-.074,.012),"Foot."+side)
    bone("CTRL_Foot."+side,ankle,toe,"Root",False)
    k=transform(knee)
    bone("CTRL_Knee."+side,k+V((0,-.45,0)),k+V((0,-.45,.10)),"Root",False,False)
bpy.ops.object.mode_set(mode="OBJECT")
for b in arm.bones:
    b.color.palette="THEME04" if b.name.startswith("CTRL") else "DEFAULT"

# Distance weights blended over connected edges, capped at four influences.
names=[n for n in segments if n!="Root" and not n.startswith("CTRL")]
sigmas={"Pelvis":.17,"Spine":.16,"Chest":.18,"Neck":.055,"Head":.055,
        "Clavicle":.080,"UpperArm":.071,"Forearm":.055,"Hand":.042,
        "Thigh":.105,"Shin":.075,"Foot":.060,"Toe":.045,
        "Index":.012,"Middle":.012,"Ring":.012,"Little":.011,"Thumb":.016}
def distance(p,a,b):
    d=b-a
    t=max(0,min(1,(p-a).dot(d)/d.length_squared))
    return (p-a-d*t).length
weights=[]
for vert in body.data.vertices:
    p=vert.co
    scores=[]
    for n in names:
        a,b=segments[n]
        base=n.split(".")[0].rstrip("0123456789")
        score=-2*(distance(p,a,b)/sigmas[base])**2
        if n.endswith(".L") and p.x<-.03: score-=35
        if n.endswith(".R") and p.x>.03: score-=35
        scores.append((score,n))
    scores.sort(reverse=True)
    vals=[math.exp(q-scores[0][0]) for q,n in scores]
    total=sum(vals)
    weights.append({n:w/total for (_,n),w in zip(scores,vals) if w/total>1e-6})
neighbors=[[] for v in body.data.vertices]
for edge in body.data.edges:
    a,b=edge.vertices
    neighbors[a].append(b)
    neighbors[b].append(a)
for _ in range(4):
    new=[]
    for i,old in enumerate(weights):
        adj=neighbors[i]
        if not adj:
            new.append(old)
            continue
        w={n:v*.45 for n,v in old.items()}
        for j in adj:
            for n,v in weights[j].items(): w[n]=w.get(n,0)+.55*v/len(adj)
        new.append(w)
    weights=new
groups={n:body.vertex_groups.new(name=n) for n in names}
for i,w in enumerate(weights):
    top=sorted(w.items(),key=lambda x:x[1],reverse=True)[:4]
    total=sum(v for n,v in top)
    for n,v in top: groups[n].add([i],v/total,"REPLACE")
mod=body.modifiers.new("Performer deformation","ARMATURE")
mod.object=rig
mod.use_deform_preserve_volume=True

# Parent the skull to the head bone while keeping all facial children attached.
bpy.context.view_layer.update()

def bind_rigid(obj,bone):
    bpy.context.view_layer.update()
    world=obj.matrix_world.copy()
    obj.parent=rig
    obj.parent_type="BONE"
    obj.parent_bone=bone
    bpy.context.view_layer.update()
    obj.matrix_world=world

def make_mesh(name,verts,faces,col,material):
    me=bpy.data.meshes.new(name)
    me.from_pydata(verts,[],faces)
    me.update()
    ob=bpy.data.objects.new(name,me)
    col.objects.link(ob)
    ob.data.materials.append(material)
    for p in me.polygons: p.use_smooth=False
    return ob

def garment(name,choose,material,offset):
    selected=[p for p in body.data.polygons if choose(p.center)]
    index={}
    verts=[]
    faces=[]
    source=[]
    for p in selected:
        f=[]
        for i in p.vertices:
            if i not in index:
                v=body.data.vertices[i]
                index[i]=len(verts)
                verts.append(tuple(v.co+v.normal*offset))
                source.append(i)
            f.append(index[i])
        faces.append(f)
    ob=make_mesh(name,verts,faces,wardrobe,material)
    dest={g.name:ob.vertex_groups.new(name=g.name) for g in body.vertex_groups}
    for j,i in enumerate(source):
        for g in body.data.vertices[i].groups:
            dest[body.vertex_groups[g.group].name].add([j],g.weight,"REPLACE")
    a=ob.modifiers.new("Follow performer","ARMATURE")
    a.object=rig
    a.use_deform_preserve_volume=True
    sol=ob.modifiers.new("Fabric thickness","SOLIDIFY")
    sol.thickness=.002
    return ob

jeans=garment("Jeans | legs and seat",
    lambda p: .115<p.z<.94 and abs(p.x)<.245,denim,.009)

# Construct a continuous shirt with shaped shoulder openings and sleeves.
from mathutils.kdtree import KDTree
tree=KDTree(len(body.data.vertices))
for v in body.data.vertices: tree.insert(v.co,v.index)
tree.balance()
def transfer(ob):
    dest={g.name:ob.vertex_groups.new(name=g.name) for g in body.vertex_groups}
    for v in ob.data.vertices:
        near=tree.find_n(v.co,4)
        accum={}
        for _,i,d in near:
            factor=1/max(.003,d)**2
            for g in body.data.vertices[i].groups:
                n=body.vertex_groups[g.group].name
                accum[n]=accum.get(n,0)+g.weight*factor
        top=sorted(accum.items(),key=lambda x:x[1],reverse=True)[:4]
        total=sum(w for n,w in top)
        if total:
            for n,w in top: dest[n].add([v.index],w/total,"REPLACE")
    a=ob.modifiers.new("Follow performer","ARMATURE")
    a.object=rig
    a.use_deform_preserve_volume=True
    sol=ob.modifiers.new("Fabric thickness","SOLIDIFY")
    sol.thickness=.002

sv=[]
sf=[]
rings=[]
profile=[(.925,.194,.118),(.945,.193,.118),(1.07,.173,.108),
         (1.19,.179,.113),(1.30,.199,.122),(1.365,.214,.120),
         (1.421,.194,.106),(1.444,.078,.065),(1.456,.049,.050)]
for z,rx,ry in profile:
    ring=[]
    for j in range(16):
        t=2*math.pi*j/16
        ring.append(len(sv))
        sv.append((rx*math.sin(t),-ry*math.cos(t),z))
    rings.append(ring)
for k in range(len(rings)-1):
    for j in range(16):
        if k in (4,5) and j in (3,4,11,12): continue
        sf.append((rings[k][j],rings[k][(j+1)%16],
                   rings[k+1][(j+1)%16],rings[k+1][j]))
for sign,j0 in ((1,3),(-1,11)):
    old=([rings[4][j] for j in range(j0,j0+2)]+
         [rings[k][j0+2] for k in range(4,6)]+
         [rings[6][j] for j in range(j0+2,j0,-1)]+
         [rings[k][j0] for k in range(6,4,-1)])
    axis=V((sign*.68,0,-.73)).normalized()
    u=V((0,1,0))
    v=axis.cross(u).normalized()
    order=None
    for center,ru,rv in [(V((sign*.231,0,1.366)),.095,.083),
                         (V((sign*.271,0,1.318)),.085,.077),
                         (V((sign*.305,0,1.281)),.080,.073)]:
        pts=[center+u*(ru*math.cos(2*math.pi*j/8))+
                    v*(rv*math.sin(2*math.pi*j/8)) for j in range(8)]
        if order is None:
            choices=[]
            for rev in (False,True):
                for shift in range(8):
                    ix=[((-j if rev else j)+shift)%8 for j in range(8)]
                    choices.append((sum((V(sv[old[j]])-pts[ix[j]]).length_squared for j in range(8)),ix))
            order=min(choices,key=lambda p:p[0])[1]
        new=[]
        for j in order:
            new.append(len(sv))
            sv.append(tuple(pts[j]))
        for j in range(8): sf.append((old[j],old[(j+1)%8],new[(j+1)%8],new[j]))
        old=new
shirt=make_mesh("T-shirt | tailored body and sleeves",sv,sf,wardrobe,orange)
shirt.data.materials.append(hem)
for p in shirt.data.polygons:
    if p.center.z>1.44 or p.center.z<.94: p.material_index=1
transfer(shirt)

# Matching underlayers prevent exposed skin at compressed garment seams.
for material in (orange,denim,canvas,rubber):
    body.data.materials.append(material)
slots={m.name:i for i,m in enumerate(body.data.materials)}
for p in body.data.polygons:
    c=p.center
    m=None
    if c.z<.115: m=rubber if c.z<.031 else canvas
    elif .115<=c.z<.94 and abs(c.x)<.245: m=denim
    elif .93<c.z<1.445 and (abs(c.x)<.205 or (c.z>1.30 and abs(c.x)<.38)):
        if not (c.z>1.425 and abs(c.x)<.07): m=orange
    if m: p.material_index=slots[m.name]


# Swept, angular hair locks overlap the scalp cap in broad directional planes.
def lock(name,points,widths,heights,material):
    verts=[]
    faces=[]
    for i,co in enumerate(points):
        c=V(co)
        d=V(points[min(i+1,len(points)-1)])-V(points[max(0,i-1)])
        d.normalize()
        across=d.cross(V((0,0,1)))
        if across.length<.01: across=V((1,0,0))
        across.normalize()
        up=across.cross(d).normalized()
        for j in range(6):
            t=2*math.pi*j/6
            verts.append(tuple(c+across*widths[i]*math.cos(t)+up*heights[i]*math.sin(t)))
        if i:
            for j in range(6):
                a=(i-1)*6+j
                b=(i-1)*6+(j+1)%6
                faces.append((a,b,b+6,a+6))
    faces.extend([tuple(reversed(range(6))),tuple(range(len(verts)-6,len(verts)))])
    ob=make_mesh(name,verts,faces,wardrobe,material)
    bind_rigid(ob,"Head")
    return ob
for i,x in enumerate((-.070,-.027,.022,.065)):
    lock("Hair | swept crown %02d"%i,
         [(x,-.083,1.693-abs(x)*.10),(x-.014,-.070,1.737+i*.002),
          (x+.012,-.032,1.767-abs(x)*.10),(x+.025,.014,1.757-abs(x)*.15),
          (x+.016,.048,1.727-abs(x)*.15)],
         [.012,.036,.038,.031,.006],[.006,.019,.020,.015,.004],hairm)
for i,x in enumerate((-.067,-.025,.020,.060)):
    lock("Hair | back layer %02d"%i,
         [(x,.005,1.746-abs(x)*.12),(x+.007,.052,1.740-abs(x)*.11),
          (x+.004,.084,1.706-abs(x)*.13),(x,.089,1.659)],
         [.012,.029,.027,.008],[.009,.017,.013,.005],hairm)

# Shoes use shaped cross sections with a flat sole and separate upper.
def shoe_surface(side,sign,sole=False):
    xc=sign*.12
    profile=[(.102,.023,.065),(.078,.047,.105),(.025,.052,.132),
             (-.035,.055,.105),(-.091,.056,.080),(-.135,.046,.060),
             (-.155,.025,.045)]
    verts=[]
    faces=[]
    for i,(y,w,top) in enumerate(profile):
        bottom=.006 if sole else .028
        high=.030 if sole else top
        section=[(-w,bottom),(-w,bottom+(high-bottom)*.50),
                 (-w*.65,high*.94),(0,high),(w*.65,high*.94),
                 (w,bottom+(high-bottom)*.50),(w,bottom)]
        for x,z in section: verts.append((xc+x,y,z))
        if i:
            for j in range(7):
                a=(i-1)*7+j
                b=(i-1)*7+(j+1)%7
                faces.append((a,b,b+7,a+7))
    faces.extend([tuple(reversed(range(7))),tuple(range(len(verts)-7,len(verts)))])
    ob=make_mesh(("Sole" if sole else "Sneaker upper")+" | "+side,verts,faces,
                 wardrobe,rubber if sole else canvas)
    bind_rigid(ob,"Foot."+side)
for side,sign in (("L",1),("R",-1)):
    shoe_surface(side,sign,True)
    shoe_surface(side,sign,False)
    for i,(y,z) in enumerate(((-.080,.084),(-.058,.094),(-.036,.106),(-.014,.115))):
        x=sign*.12
        verts=[(x-.030,y-.003,z-.009),(x+.030,y-.003,z-.009),
               (x+.030,y+.003,z-.009),(x-.030,y+.003,z-.009),
               (x-.030,y-.003,z-.005),(x+.030,y-.003,z-.005),
               (x+.030,y+.003,z-.005),(x-.030,y+.003,z-.005)]
        faces=[(0,1,2,3),(4,7,6,5),(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)]
        ob=make_mesh("Lace | "+side+str(i),verts,faces,wardrobe,lace)
        bind_rigid(ob,"Foot."+side)
world=head.matrix_world.copy()
head.parent=rig
head.parent_type="BONE"
head.parent_bone="Head"
bpy.context.view_layer.update()
head.matrix_world=world
bpy.context.view_layer.update()

pelvis=rig.pose.bones["Pelvis"]
pelvis.location=arm.bones["Pelvis"].matrix_local.to_3x3().inverted() @ V((0,0,-.035))
for side in ("L","R"):
    ik=rig.pose.bones["Shin."+side].constraints.new("IK")
    ik.name="Foot placement"
    ik.target=rig
    ik.subtarget="CTRL_Foot."+side
    ik.pole_target=rig
    ik.pole_subtarget="CTRL_Knee."+side
    ik.chain_count=2
    ik.use_stretch=False
    # Choose the pole angle that keeps the knee closest to its rest location.
    best=(float("inf"),0)
    for step in range(32):
        ik.pole_angle=-math.pi+2*math.pi*step/32
        bpy.context.view_layer.update()
        pos=rig.pose.bones["Shin."+side].head
        sign=1 if side=="L" else -1
        dist=(pos-V((sign*.105,-.10,.49))).length
        if dist<best[0]: best=(dist,ik.pole_angle)
    ik.pole_angle=best[1]
    copy=rig.pose.bones["Foot."+side].constraints.new("COPY_ROTATION")
    copy.target=rig
    copy.subtarget="CTRL_Foot."+side
    copy.owner_space="POSE"
    copy.target_space="POSE"
pelvis.location=(0,0,0)
bpy.context.view_layer.update()

# Facial controls are driven from the armature's custom properties.
properties={"blink":(0,0,1),"brow_raise":(0,0,1),"brow_asym":(0,-1,1),
            "smile":(0,0,1),"mouth_open":(0,0,1),
            "gaze_x":(0,-1,1),"gaze_z":(0,-1,1)}
for name,(value,lo,hi) in properties.items():
    rig[name]=value
    rig.id_properties_ui(name).update(min=lo,max=hi)

def shape(obj,name,delta,prop,expression="v",low=0):
    if not obj.data.shape_keys: obj.shape_key_add(name="Basis")
    key=obj.shape_key_add(name=name)
    inv=obj.matrix_world.to_3x3().inverted()
    for i,v in enumerate(key.data):
        world=obj.matrix_world @ v.co
        v.co+=inv @ V(delta(world,i))
    key.slider_min=low
    key.slider_max=1
    driver=key.driver_add("value").driver
    var=driver.variables.new()
    var.name="v"
    var.type="SINGLE_PROP"
    var.targets[0].id=rig
    var.targets[0].data_path='["'+prop+'"]'
    driver.expression=expression
    return key

for side,sgn in (("Left",1),("Right",-1)):
    brow=bpy.data.objects.get("Eyebrow_"+side)
    if brow:
        shape(brow,"Raise",lambda p,i:(0,-.0005,.008),"brow_raise")
        shape(brow,"Asymmetry",lambda p,i:(0,-.0003,.006*sgn),"brow_asym",low=-1)
    for prefix in ("Eye_","Iris_","Pupil_","Upper_Lid_","Lower_Lid_"):
        ob=bpy.data.objects.get(prefix+side)
        if not ob: continue
        center=1.51+(.885-.765)*(.24/.235)
        if "Lid" not in prefix:
            shape(ob,"Close",lambda p,i:(0,-.0002,(center-p.z)*.98),"blink")
        elif prefix.startswith("Upper"):
            shape(ob,"Close",lambda p,i:(0,-.001,-.016),"blink")
        else:
            shape(ob,"Close",lambda p,i:(0,-.0005,.002),"blink")
        if prefix in ("Iris_","Pupil_"):
            shape(ob,"Look sideways",lambda p,i:(.0028,0,0),"gaze_x",low=-1)
            shape(ob,"Look vertically",lambda p,i:(0,0,.0018),"gaze_z",low=-1)
mouth=bpy.data.objects["Mouth"]
mc=mouth.matrix_world.translation
shape(mouth,"Smile",
      lambda p,i:((p.x-mc.x)*.15,-.0005,
          .005*min(1,abs(p.x)/.024)**2),"smile")
shape(mouth,"Open",lambda p,i:(0,-.0007,.002 if p.z>mc.z else -.009),"mouth_open")
shape(head,"Jaw drop",lambda p,i:(0,0,
      -.009*max(0,min(1,(1.585-p.z)/.060)) if p.y<.035 else 0),"mouth_open")

scene["asset_status"]="Reusable performer, review required"
scene["forward"]="-Y"
scene["controls"]="FK torso and arms; IK feet and knee poles; facial properties on Performer"

def rotate(name,xyz):
    pb=rig.pose.bones[name]
    basis=arm.bones[name].matrix_local.to_quaternion()
    q=Euler(tuple(math.radians(x) for x in xyz),"XYZ").to_quaternion()
    pb.rotation_mode="QUATERNION"
    pb.rotation_quaternion=basis.inverted() @ q @ basis

def translate(name,vec):
    pb=rig.pose.bones[name]
    pb.location=arm.bones[name].matrix_local.to_3x3().inverted() @ V(vec)

def aim(name,direction):
    bpy.context.view_layer.update()
    pb=rig.pose.bones[name]
    current=(pb.tail-pb.head).normalized()
    delta=current.rotation_difference(V(direction).normalized())
    basis=pb.matrix.to_quaternion()
    pb.rotation_mode="QUATERNION"
    pb.rotation_quaternion=pb.rotation_quaternion @ (basis.inverted() @ delta @ basis)

def reset():
    for pb in rig.pose.bones:
        pb.rotation_mode="QUATERNION"
        pb.rotation_quaternion=(1,0,0,0)
        pb.location=(0,0,0)
        pb.scale=(1,1,1)
    for p in properties: rig[p]=0
    bpy.context.view_layer.update()

def key(frame,pose,action=None):
    # Poses are defined in world axes. Feet use root-space IK targets.
    reset()
    torso,arms,feet,face=pose
    for name,xyz in torso.items(): rotate(name,xyz)
    translate("Pelvis",(feet[0][0],feet[0][1],feet[0][2]-.035))
    for side,offset in zip(("L","R"),feet[1:]):
        translate("CTRL_Foot."+side,offset)
    for side,(upper,lower) in zip(("L","R"),arms):
        aim("UpperArm."+side,upper)
        aim("Forearm."+side,lower)
    for side,gesture in zip(("L","R"),arms):
        sign=1 if side=="L" else -1
        for digit in ("Index","Middle","Ring","Little","Thumb"):
            curl=12
            if gesture==point: curl=0 if digit=="Index" else 42
            elif gesture in (wide,wider,up,robot,robotr): curl=0
            elif gesture in (clap_l,clap_r): curl=3
            if digit=="Thumb": curl*=.55
            for part,factor in (("01",.55),("02",.45)):
                rotate(digit+part+"."+side,(0,sign*curl*factor,0))
    for p,v in face.items(): rig[p]=v
    if action: rig.animation_data.action=action
    for pb in rig.pose.bones:
        if pb.name.startswith("CTRL_Knee") or pb.name=="Root": continue
        pb.keyframe_insert(data_path="rotation_quaternion",frame=frame,group=pb.name)
        pb.keyframe_insert(data_path="location",frame=frame,group=pb.name)
    for p in properties: rig.keyframe_insert(data_path='["'+p+'"]',frame=frame)

# Direction vectors are relative to each joint, in the character's forward space.
down=((.35,-.10,-1),(.18,-.45,-1))
downr=((- .35,-.10,-1),(-.18,-.45,-1))
wide=((1,-.25,.05),(1,-.2,.12))
wider=((-1,-.25,.05),(-1,-.2,.12))
point=((.85,-.65,.5),(.8,-.65,.5))
up=((.5,-.35,1),(.3,-.3,1))
robot=((.4,-1,-.12),(.0,-.1,1))
robotr=((- .4,-1,-.12),(.0,-.1,1))
clap_l=((.15,-1,-.08),(-.75,-.75,.12))
clap_r=((- .15,-1,-.08),(.75,-.75,.12))
clap_open=((.6,-1,-.08),(.25,-1,.12))
clap_open_r=((- .6,-1,-.08),(-.25,-1,.12))
neutral=[0,0,0]
def fts(p=(0,0,0),l=(0,0,0),r=(0,0,0)): return (p,l,r)
def pose(torso=None,arms=None,feet=None,face=None):
    return (torso or {},arms or (down,downr),feet or fts(),face or {})

clips={
 "Idle": [
    (1,pose({"Chest":(1,0,0)},face={"smile":.25})),
    (30,pose({"Chest":(-1,1,0),"Head":(0,0,8)},face={"smile":.35,"gaze_x":.4})),
    (60,pose({"Chest":(1,0,0)},face={"smile":.25})),
 ],
 "Side step": [
    (1,pose({"Chest":(0,0,0)},(down,downr),fts(),{"smile":.4})),
    (9,pose({"Pelvis":(0,0,-5),"Chest":(0,-7,0)},(point,downr),
            fts((-.035,0,-.01),(.10,0,.045),(0,0,0)),{"smile":.7,"brow_raise":.4})),
    (17,pose({"Pelvis":(0,0,5),"Chest":(0,8,0)},(wide,downr),
             fts((.045,0,0),(.16,0,0),(0,0,0)),{"smile":.8})),
    (25,pose({"Chest":(0,3,0)},(point,downr),
             fts((.08,0,-.01),(.16,0,0),(-.01,0,.035)),{"smile":.7})),
    (33,pose({"Chest":(0,0,0)},(down,downr),
             fts((.03,0,0),(.12,0,0),(-.04,0,0)),{"smile":.5})),
    (45,pose({"Chest":(0,-5,0)},(wide,wider),
             fts((0,0,-.01),(0,0,0),(0,0,0)),{"smile":.8,"blink":1})),
    (60,pose({"Chest":(0,0,0)},(down,downr),fts(),{"smile":.4})),
 ],
 "Robot accent": [
    (1,pose(face={"smile":.3})),
    (8,pose({"Chest":(0,0,8),"Head":(0,0,-10)},(robot,downr),
            fts((-.025,0,-.015)),{"brow_raise":.7})),
    (16,pose({"Chest":(0,0,-8),"Head":(0,0,12)},(down,robotr),
             fts((.025,0,-.015)),{"brow_asym":.7})),
    (24,pose({"Chest":(0,0,0),"Head":(-6,0,0)},(robot,robotr),
             fts((0,0,-.02)),{"mouth_open":.5,"brow_raise":.8})),
    (38,pose({"Chest":(0,0,0)},(wide,wider),fts((0,0,-.01)),{"smile":.9})),
    (50,pose(face={"smile":.3})),
 ],
 "Shoulder groove": [
    (1,pose(face={"smile":.3})),
    (10,pose({"Chest":(0,-10,7),"Head":(0,7,0)},(point,downr),
             fts((-.025,0,-.015)),{"smile":.8,"brow_raise":.5})),
    (20,pose({"Chest":(0,10,-7),"Head":(0,-7,0)},(down,wider),
             fts((.025,0,-.015)),{"smile":.5})),
    (30,pose({"Chest":(0,-10,7),"Head":(0,7,0)},(wide,downr),
             fts((-.025,0,-.015)),{"smile":.8,"blink":1})),
    (40,pose({"Chest":(0,10,-7),"Head":(0,-7,0)},(down,robotr),
             fts((.025,0,-.015)),{"smile":.7})),
    (55,pose({"Chest":(-5,0,0)},(up,wider),fts((0,0,-.01)),
             {"smile":1,"brow_raise":.8})),
    (65,pose(face={"smile":.3})),
 ],
 "Applause": [
    (1,pose(arms=(clap_open,clap_open_r),face={"smile":.4})),
    (7,pose({"Chest":(4,0,0)},(clap_l,clap_r),face={"smile":.8})),
    (13,pose(arms=(clap_open,clap_open_r),face={"smile":.8})),
    (19,pose({"Chest":(4,0,0)},(clap_l,clap_r),face={"smile":.8})),
    (25,pose(arms=(clap_open,clap_open_r),face={"smile":.8})),
 ]
}
for name,keys in clips.items():
    rig.animation_data_create()
    rig.animation_data.action=None
    action=None
    for f,p in keys:
        rig.animation_data.action=None
        key(f,p,action)
        action=rig.animation_data.action
    action.name="Dance | "+name
    action.use_fake_user=True
rig.animation_data.action=None
reset()
scene.frame_start=1
scene.frame_end=120
scene.frame_set(1)

# Keep the reusable asset separate from the inspection studio.
asset=collection("Performer Asset")
for obj in list(scene.objects):
    if obj.type=="MESH" or obj==rig:
        for c in list(obj.users_collection): c.objects.unlink(obj)
        asset.objects.link(obj)
for obj in list(scene.objects):
    if obj.type in {"CAMERA","LIGHT"}: bpy.data.objects.remove(obj,do_unlink=True)
studio=collection("Inspection Studio")
floor=make_mesh("Studio floor",[(-8,-8,-.012),(8,-8,-.012),(8,8,-.012),(-8,8,-.012)],
                [(0,1,2,3)],studio,mat("Studio | slate",(.15,.19,.23)))
def camera(name,loc,target,lens):
    data=bpy.data.cameras.new(name)
    ob=bpy.data.objects.new(name,data)
    studio.objects.link(ob)
    ob.location=loc
    ob.rotation_euler=(V(target)-ob.location).to_track_quat("-Z","Y").to_euler()
    data.lens=lens
    return ob
def light(name,loc,target,power,color,size):
    data=bpy.data.lights.new(name,"AREA")
    data.energy=power
    data.color=color
    data.shape="DISK"
    data.size=size
    ob=bpy.data.objects.new(name,data)
    studio.objects.link(ob)
    ob.location=loc
    ob.rotation_euler=(V(target)-ob.location).to_track_quat("-Z","Y").to_euler()
light("Key",(-2,-3,4),(0,0,1.1),450,(1,.78,.60),3)
light("Fill",(2,-2,2.6),(0,0,1.1),220,(.65,.80,1),3)
light("Rim",(1,2,3.4),(0,0,1.1),400,(1,.90,.72),2)
cam=camera("Inspect | three quarter",(2.5,-4,1.75),(0,0,.91),65)
camera("Inspect | front",(0,-4.2,1.0),(0,0,.9),65)
camera("Inspect | profile",(4.2,0,1.0),(0,0,.9),65)
camera("Inspect | rear",(0,4.2,1.0),(0,0,.9),65)
camera("Inspect | face",(0,-1.05,1.64),(0,0,1.63),70)
scene.camera=cam
scene.render.engine="BLENDER_EEVEE"
scene.render.resolution_x=1080
scene.render.resolution_y=1920
scene.render.resolution_percentage=100
scene.world.color=(.18,.18,.18)
scene.view_settings.view_transform="AgX"
scene["asset_collection"]="Performer Asset"
scene["actions"]=json.dumps(["Dance | "+n for n in clips])
scene["profile"]="Adult performer, orange shirt, jeans and sneakers"
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"dance_performer.blend"))

import os
if os.environ.get("DANCE_PREVIEWS")=="1":
    scene.render.engine="BLENDER_WORKBENCH"
    scene.display.shading.light="STUDIO"
    scene.display.shading.studio_light="paint.sl"
    scene.display.shading.color_type="MATERIAL"
    scene.display.shading.show_shadows=True
    scene.display.shading.show_cavity=False
    scene.view_settings.view_transform="Standard"
    scene.render.resolution_x=540
    scene.render.resolution_y=760
    for name in ("front","three quarter","profile","rear","face"):
        scene.camera=bpy.data.objects["Inspect | "+name]
        scene.render.filepath=str(OUT/("inspect_"+name.replace(" ","_")+".png"))
        bpy.ops.render.render(write_still=True)
    scene.camera=cam
    for clip,frames in (("Side step",(9,17,25)),("Robot accent",(8,24)),
                        ("Shoulder groove",(10,20,55))):
        rig.animation_data.action=bpy.data.actions["Dance | "+clip]
        for f in frames:
            scene.frame_set(f)
            scene.render.filepath=str(OUT/("pose_"+clip.replace(" ","_")+"_"+str(f)+".png"))
            bpy.ops.render.render(write_still=True)
print("DANCE_ASSET_READY",OUT,flush=True)
