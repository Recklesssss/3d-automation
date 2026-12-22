"""Build the editable child foundation. Run with Blender 5.1 in background."""
import bpy
import bmesh
import math
import json
import os
from mathutils import Vector
from mathutils.bvhtree import BVHTree

OUT = os.path.abspath(os.environ.get("CHARACTER_OUTPUT", "build_output/child_foundation"))
os.makedirs(OUT, exist_ok=True)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
for c in list(bpy.data.collections):
    if c.name != "Collection":
        bpy.data.collections.remove(c)
root = bpy.data.collections.get("Collection")
root.name = "CHARACTER_BASE"
def collection(name):
    c = bpy.data.collections.new(name)
    root.children.link(c)
    return c
body_col = collection("BODY")
face_col = collection("FACE")
hair_col = collection("HAIR")
inspect_col = collection("INSPECTION")

def material(name, rgb):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1)
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*rgb, 1)
    m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = .82
    return m
skin = material("Clay | skin", (.55,.55,.55))
hairmat = material("Clay | hair", (.25,.25,.25))
eye = material("Clay | sclera", (.56,.56,.56))
iris = material("Clay | iris", (.13,.13,.13))
pupil = material("Clay | pupil", (.07,.07,.07))
lip = material("Clay | lip", (.48,.48,.48))

class Surface:
    def __init__(self):
        self.v, self.f = [], []
    def vert(self, p):
        self.v.append(tuple(p))
        return len(self.v)-1
    def face(self, ids):
        self.f.append(tuple(ids))
    def loop(self, points):
        return [self.vert(p) for p in points]
    def bridge(self, a, b):
        assert len(a)==len(b)
        for i in range(len(a)):
            j=(i+1)%len(a)
            self.face((a[i],a[j],b[j],b[i]))
    def object(self, name, col, mat, closed=True):
        mesh=bpy.data.meshes.new(name)
        mesh.from_pydata(self.v, [], self.f)
        mesh.update()
        bm=bmesh.new()
        bm.from_mesh(mesh)
        for vert in list(bm.verts):
            if not vert.link_faces:
                bm.verts.remove(vert)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(mesh)
        bm.free()
        obj=bpy.data.objects.new(name, mesh)
        col.objects.link(obj)
        obj.data.materials.append(mat)
        for p in mesh.polygons:
            p.use_smooth=False
        return obj

def V(x,y,z): return Vector((x,y,z))
def gauss(x, s): return math.exp(-(x/s)**2)
TAU=2*math.pi
def close_patch(surface,boundary,depth):
    # Extend a facial patch into its supporting head surface.
    count=len(surface.v)
    front_faces=list(surface.f)
    for x,y,z in list(surface.v): surface.vert((x,y+depth,z))
    for face in front_faces: surface.face(tuple(i+count for i in reversed(face)))
    surface.bridge(boundary,[i+count for i in boundary])
def oval(center, u, v, a, b, n):
    return [center+u*(a*math.cos(TAU*i/n))+v*(b*math.sin(TAU*i/n)) for i in range(n)]
def align(surface, old, pts):
    # Match the cyclic order of a new cross section to an existing opening.
    n=len(old)
    choices=[]
    for seq in (pts, list(reversed(pts))):
        for k in range(n):
            q=seq[k:]+seq[:k]
            score=sum((Vector(surface.v[old[i]])-q[i]).length_squared for i in range(n))
            choices.append((score,q))
    return min(choices,key=lambda p:p[0])[1]
def append_loft(s, old, sections, u, v, facets=False):
    # sections contain (center, radius_u, radius_v). Preserve the first match.
    n=len(old)
    order=None
    for section,(center,a,b) in enumerate(sections):
        pts=oval(center,u,v,a,b,n)
        if facets and section>0:
            twist=.085*math.sin(section*1.65)
            pts=[center+u*(a*math.cos(TAU*i/n+twist))+v*(b*math.sin(TAU*i/n+twist)) for i in range(n)]
        if order is None:
            candidates=[]
            for rev in (False,True):
                for shift in range(n):
                    ix=[(((-i if rev else i)+shift)%n) for i in range(n)]
                    score=sum((Vector(s.v[old[i]])-pts[ix[i]]).length_squared for i in range(n))
                    candidates.append((score,ix))
            order=min(candidates,key=lambda x:x[0])[1]
        new=s.loop([pts[i] for i in order])
        if facets and section in (2,4,6,8,10):
            for i in range(n):
                j=(i+1)%n
                if i%3==0:
                    s.face((old[i],old[j],new[j]))
                    s.face((old[i],new[j],new[i]))
                else: s.face((old[i],old[j],new[j],new[i]))
        else: s.bridge(old,new)
        old=new
    return old

# Torso rings. Front is -Y. The shoulder openings are part of the torso mesh.
body=Surface()
torso=[
 (.430,.075,.046,.055),(.449,.090,.053,.062),(.480,.0925,.053,.061),
 (.515,.084,.048,.052),(.555,.080,.043,.046),(.598,.085,.050,.054),
 (.635,.095,.058,.059),(.668,.105,.061,.062),(.704,.108,.058,.061),
 (.725,.090,.049,.050),(.735,.044,.034,.039),(.755,.034,.032,.034),
 (.780,.034,.032,.034)]
N=16
rings=[]
for z,w,front,back in torso:
    pts=[]
    for j in range(N):
        t=TAU*j/N
        x=w*math.sin(t)
        c=math.cos(t)
        y=(-front if c>=0 else back)*abs(c)**.76
        if c>0:
            y -= .006*gauss(abs(x)-.043,.034)*gauss(z-.670,.039)
            y += .002*gauss(x,.018)*gauss(z-.671,.038)
            y -= .004*gauss(x,.050)*gauss(z-.550,.045)
        if c<0:
            y += .004*gauss(abs(x)-.043,.025)*gauss(z-.676,.045)
            y -= .003*gauss(x,.018)*gauss(z-.61,.11)
            y += .007*gauss(abs(x)-.043,.028)*gauss(z-.448,.029)
            y -= .003*gauss(x,.018)*gauss(z-.448,.031)
        dz=0
        if .48<z<.71:
            dz=.006*math.cos(2*t)*math.sin((z-.48)*48)
        pts.append((x,y,z+dz))
    rings.append(body.loop(pts))
for k in range(len(rings)-1):
    for j in range(N):
        # Three vertical spans and two angular spans form each shoulder opening.
        if 6<=k<9 and j in (3,4,11,12):
            continue
        a,b,c,d=rings[k][j],rings[k][(j+1)%N],rings[k+1][(j+1)%N],rings[k+1][j]
        if k in (1,3,5,6,7,8) and j not in (3,4,11,12):
            if j<8:
                body.face((a,b,c)); body.face((a,c,d))
            else:
                body.face((a,b,d)); body.face((b,c,d))
        else: body.face((a,b,c,d))
body.face(rings[-1])

def opening(k0,k1,j0,j1):
    return ([rings[k0][j] for j in range(j0,j1)] +
            [rings[k][j1] for k in range(k0,k1)] +
            [rings[k1][j] for j in range(j1,j0,-1)] +
            [rings[k][j0] for k in range(k1,k0,-1)])

def tube(name, centers, widths, depths, col, mat, side, n=8):
    # A tapered, jointed closed digit or facial volume.
    s=Surface()
    direction=(Vector(centers[-1])-Vector(centers[0])).normalized()
    u=Vector(side)
    u=(u-direction*u.dot(direction)).normalized()
    v=direction.cross(u).normalized()
    prev=None
    for p,a,b in zip(centers,widths,depths):
        cur=s.loop(oval(Vector(p),u,v,a,b,n))
        if prev is None: s.face(cur[::-1])
        else: s.bridge(prev,cur)
        prev=cur
    s.face(prev)
    return s.object(name,col,mat)

for sign,label,j0 in ((1,"Left",3),(-1,"Right",11)):
    arm=opening(6,9,j0,j0+2)
    axis=V(sign*.66,0,-.75).normalized()
    u=V(0,1,0)
    v=axis.cross(u).normalized()
    sections=[
      (V(sign*.104,0,.692),.029,.026),
      (V(sign*.133,0,.663),.034,.031),
      (V(sign*.168,0,.635),.029,.029),
      (V(sign*.191,0,.610),.024,.024),
      (V(sign*.204,0,.598),.024,.025),
      (V(sign*.226,-.002,.574),.028,.027),
      (V(sign*.251,-.004,.545),.023,.022),
      (V(sign*.281,-.006,.512),.016,.016),
      (V(sign*.294,-.007,.497),.015,.014)]
    end=append_loft(body,arm,sections,u,v,True)
    # Palm perimeter: nine points across each surface and one at each side.
    wrist=V(sign*.294,-.007,.497)
    def palm_ring(distance, width, depth, distal=False):
        center=wrist+axis*distance
        points=[]
        for i in range(9):
            t=-1+i/4
            h=depth*(.86+.14*(1-t*t))
            points.append(center+u*(t*width)+v*h)
        points.append(center+u*width)
        for i in range(8,-1,-1):
            t=-1+i/4
            h=depth*(.86+.14*(1-t*t))
            points.append(center+u*(t*width)-v*h)
        points.append(center-u*width)
        return body.loop(points)
    palm=palm_ring(.014,.020,.014)
    # Join the ten-sided wrist to the twenty-point palm perimeter.
    candidates=[]
    for rev in (False,True):
        for shift in range(10):
            order=[(((-i if rev else i)+shift)%10) for i in range(10)]
            score=sum((Vector(body.v[end[order[i]]])-Vector(body.v[palm[2*i]])).length_squared for i in range(10))
            candidates.append((score,order))
    end=[end[i] for i in min(candidates,key=lambda x:x[0])[1]]
    for i in range(10):
        j=(i+1)%10
        body.face((end[i],end[j],palm[(2*i+2)%20],palm[(2*i+1)%20]))
        body.face((end[i],palm[(2*i+1)%20],palm[2*i]))
    nextp=palm_ring(.027,.023,.012)
    kn=palm_ring(.041,.022,.0085)
    for a,b in ((palm,nextp),(nextp,kn)):
        for j in range(18):
            body.face((a[j],a[j+1],b[j+1],b[j]))
    thumbroot=[palm[18],palm[19],palm[0],nextp[0],kn[0],kn[19],kn[18],nextp[18]]
    thumbaxis=(axis*.72-u*.70).normalized()
    tu=v
    tv=thumbaxis.cross(tu).normalized()
    thumbbase=wrist+axis*.027-u*.020
    thumbend=append_loft(body,thumbroot,[
       (thumbbase+thumbaxis*.008,.008,.008),
       (thumbbase+thumbaxis*.017,.007,.007),
       (thumbbase+thumbaxis*.024+axis*.002,.0055,.0055),
       (thumbbase+thumbaxis*.028+axis*.003,.0025,.0025)],tu,tv)
    body.face(thumbend)
    # Shared knuckle edges form four openings, continuing directly into digits.
    mids=[kn[19]]+[body.vert(wrist+axis*.041+u*(-.022+i*.011)) for i in range(1,4)]+[kn[9]]
    bottom=[kn[18-i] for i in range(9)]
    for idx,length in enumerate((.037,.044,.041,.032)):
        a=2*idx
        root=[kn[a],kn[a+1],kn[a+2],mids[idx+1],
              bottom[a+2],bottom[a+1],bottom[a],mids[idx]]
        p=wrist+axis*.041+u*(-.0165+idx*.011)
        bend=V(-sign*.45,0,-.20)
        rad=(.0052,.0055,.0052,.0045)[idx]
        sec=[(p+axis*length*.23,rad,rad*1.05),
             (p+axis*length*.53+bend*.002,rad*.91,rad*.92),
             (p+axis*length*.80+bend*.006,rad*.78,rad*.78),
             (p+axis*length+bend*.010,rad*.38,rad*.38)]
        tip=append_loft(body,root,sec,u,v)
        body.face(tip)

# Split the pelvis opening into two leg openings using a shared crotch seam.
seam=[body.vert((0,y,z)) for y,z in ((.028,.416),(0,.408),(-.025,.416))]
legloops=[rings[0][0:9]+seam, rings[0][8:]+[rings[0][0]]+list(reversed(seam))]
for sign,loop in zip((1,-1),legloops):
    u=V(1,0,0)
    v=V(0,1,0)
    sections=[
      (V(sign*.049,.005,.402),.043,.050),
      (V(sign*.054,.003,.369),.043,.047),
      (V(sign*.059,0,.318),.035,.038),
      (V(sign*.061,-.003,.273),.028,.029),
      (V(sign*.062,-.006,.245),.027,.031),
      (V(sign*.063,.001,.222),.027,.028),
      (V(sign*.064,.009,.190),.031,.035),
      (V(sign*.066,.012,.147),.027,.030),
      (V(sign*.067,.014,.100),.019,.022),
      (V(sign*.067,.014,.073),.018,.022)]
    end=append_loft(body,loop,sections,u,v,True)
    # Cross sections turn from the ankle toward the toes.
    fu=V(sign,0,0)
    widths=[.013,.010,.009,.008,.007]
    total=sum(widths)
    ts=[-1]
    acc=0
    for w in widths:
        ts.extend([-1+2*(acc+w/2)/total,-1+2*(acc+w)/total])
        acc+=w
    def foot_ring(center,up,width,depth):
        pts=[]
        for t in ts:
            h=depth*(.80+.20*(1-t*t))
            pts.append(center+fu*(t*width)+up*h)
        pts.append(center+fu*width)
        for t in reversed(ts):
            h=depth*(.80+.20*(1-t*t))
            pts.append(center+fu*(t*width)-up*h)
        pts.append(center-fu*width)
        return body.loop([(p.x,p.y,max(0,p.z)) for p in pts])
    heel=foot_ring(V(sign*.067,.022,.035),V(0,-.65,.76),.022,.045)
    candidates=[]
    for rev in (False,True):
        for shift in range(12):
            order=[(((-i if rev else i)+shift)%12) for i in range(12)]
            score=sum((Vector(body.v[end[order[i]]])-Vector(body.v[heel[2*i]])).length_squared for i in range(12))
            candidates.append((score,order))
    end=[end[i] for i in min(candidates,key=lambda x:x[0])[1]]
    for i in range(12):
        j=(i+1)%12
        body.face((end[i],end[j],heel[(2*i+2)%24],heel[(2*i+1)%24]))
        body.face((end[i],heel[(2*i+1)%24],heel[2*i]))
    arch=foot_ring(V(sign*.067,.001,.025),V(0,-.45,.893),.023,.026)
    for vi in arch:
        x,y,z=body.v[vi]
        if z<.018 and sign*x<.067:
            z+=.004*gauss(sign*x-.056,.013)
        body.v[vi]=(x,y,z)
    body.bridge(heel,arch)
    fore=foot_ring(V(sign*.067,-.020,.019),V(0,-.20,.98),.026,.020)
    body.bridge(arch,fore)
    kn=foot_ring(V(sign*.067,-.046,.012),V(0,0,1),total/2,.010)
    body.bridge(fore,kn)
    mids=[kn[23]]
    acc=0
    for w in widths[:-1]:
        acc+=w
        mids.append(body.vert(V(sign*.067,0,0)+fu*(-total/2+acc)+V(0,-.046,.012)))
    mids.append(kn[11])
    bottom=[kn[22-i] for i in range(11)]
    acc=0
    for idx,(w,length) in enumerate(zip(widths,(.028,.027,.023,.019,.015))):
        a=2*idx
        root=[kn[a],kn[a+1],kn[a+2],mids[idx+1],
              bottom[a+2],bottom[a+1],bottom[a],mids[idx]]
        p=V(sign*.067,-.046,.012)+fu*(-total/2+acc+w/2)
        rad=w/2
        taper=.82 if idx>=2 else .94
        tip=append_loft(body,root,[
            (p+V(0,-length*.28,0),rad*taper,.0085),
            (p+V(0,-length*.65,-.001),rad*.90*taper,.0075),
            (p+V(0,-length*.88,-.002),rad*.72*taper,.0058),
            (p+V(0,-length,-.002),rad*.32,.0028)],fu,V(0,0,1))
        body.face(tip)
        acc+=w
body_obj=body.object("Body_Mesh",body_col,skin)

# Skull sections specify width, forward depth and rear depth independently.
head_profile=[
 (.765,.022,.070,.023),(.773,.037,.077,.030),(.787,.050,.080,.039),
 (.805,.061,.079,.052),(.821,.070,.081,.062),(.838,.078,.085,.071),
 (.854,.085,.088,.077),(.870,.086,.088,.081),(.885,.085,.087,.083),
 (.901,.087,.091,.085),(.920,.090,.094,.086),(.941,.0925,.092,.083),
 (.962,.085,.084,.075),(.981,.068,.066,.060),(.994,.038,.039,.034),
 (1.000,.009,.010,.009)]
def profile(z):
    if z<=head_profile[0][0]: return head_profile[0][1:]
    for a,b in zip(head_profile,head_profile[1:]):
        if z<=b[0]:
            t=(z-a[0])/(b[0]-a[0])
            return tuple(a[i]*(1-t)+b[i]*t for i in range(1,4))
    return head_profile[-1][1:]
def headpoint(z,t,extra=0):
    w,f,b=profile(z)
    x=(w+extra)*math.sin(t)*.988
    c=math.cos(t)
    y=(-(f+extra) if c>=0 else (b+extra))*abs(c)**.76
    if c>0:
        y += .010*gauss(abs(x)-.037,.021)*gauss(z-.885,.015)
        y -= .006*gauss(abs(x)-.050,.024)*gauss(z-.856,.018)
        y -= .004*gauss(abs(x)-.037,.027)*gauss(z-.906,.012)
        y -= .004*gauss(x,.026)*gauss(z-.798,.013)
    return V(x,y*.971,z)
def front_y(x,z):
    w,_,_=profile(z)
    t=math.asin(max(-.999,min(.999,x/(w*.988))))
    return headpoint(z,t).y
head=Surface()
prev=None
for k,(z,*_) in enumerate(head_profile):
    pts=[]
    for i in range(24):
        t=TAU*i/24
        p=headpoint(z,t)
        if 2<k<14:
            # Shape the cheek and brow planes around the face.
            p.z += .004*math.sin(3*t)**2*math.sin(k*1.7)
            p.x *= 1+.015*math.sin(k*1.8)*math.sin(t)**2
        pts.append(p)
    cur=head.loop(pts)
    if prev is None: head.face(cur[::-1])
    else:
        for i in range(24):
            j=(i+1)%24
            a,b,c,d=prev[i],prev[j],cur[j],cur[i]
            if 2<=k<=14 and (i+k)%3!=0:
                if i<12:
                    head.face((a,b,c)); head.face((a,c,d))
                else:
                    head.face((a,b,d)); head.face((b,c,d))
            else: head.face((a,b,c,d))
    prev=cur
head.face(prev)
head_obj=head.object("Head_Mesh",face_col,skin)
head_bvh=BVHTree.FromPolygons([v.co for v in head_obj.data.vertices],
                             [list(p.vertices) for p in head_obj.data.polygons])
analytic_front_y=front_y
def front_y(x,z):
    hit=head_bvh.ray_cast(V(x,-.5,z),V(0,1,0))[0]
    return hit.y if hit is not None else analytic_front_y(x,z)

# Head-relative eyes with a shallow, consistently oriented visible surface.
for sign,label in ((1,"Left"),(-1,"Right")):
    cx=sign*.037
    cz=.885
    base=front_y(cx,cz)
    sx=(front_y(cx+.012,cz)-front_y(cx-.012,cz))/.024
    sz=(front_y(cx,cz+.006)-front_y(cx,cz-.006))/.012
    def eye_y(x,z):
        dx=(x-cx)/.0175
        dz=(z-cz)/.0105
        return base+sx*(x-cx)+sz*(z-cz)-.0018-.0010*max(0,1-dx*dx-dz*dz)
    es=Surface()
    columns=[]
    for t in (-1,-.70,-.35,0,.35,.70,1):
        x=cx+.0165*t
        h=.0085*max(.025,1-t*t)**.85
        columns.append([es.vert((x,eye_y(x,cz+h*q),cz+h*q)) for q in (-1,0,1)])
    for a,b in zip(columns,columns[1:]):
        for j in range(2): es.face((a[j],b[j],b[j+1],a[j+1]))
    boundary=[c[0] for c in columns]+columns[-1][1:]+[c[2] for c in reversed(columns[:-1])]+[columns[0][1]]
    back=es.loop([(es.v[i][0],es.v[i][1]+.012,es.v[i][2]) for i in boundary])
    es.bridge(boundary,back)
    es.face(back[::-1])
    es.object(f"Eye_{label}",face_col,eye)
    # The eyelid margins tuck into the head along their outer edges.
    for lname,sgn in (("Upper",1),("Lower",-1)):
        lid=Surface()
        rows=[]
        for t in (-1,-.70,-.35,0,.35,.70,1):
            x=cx+.0165*t
            h=.0085*max(.025,1-t*t)**.85
            z=cz+sgn*h
            rows.append([lid.vert((x,eye_y(x,z)-.0002,z)),
                         lid.vert((x,min(eye_y(x,z),front_y(x,z))-.0008,z+sgn*.0014)),
                         lid.vert((x,front_y(x,z+sgn*.003)+.0005,z+sgn*.003))])
        for a,b in zip(rows,rows[1:]):
            for j in range(2): lid.face((a[j],b[j],b[j+1],a[j+1]))
        edge=[r[0] for r in rows]+rows[-1][1:]+[r[-1] for r in reversed(rows[:-1])]+[rows[0][1]]
        close_patch(lid,edge,.012)
        lid.object(f"{lname}_Lid_{label}",face_col,skin)
    for name,rx,rz,offset,mat in (("Iris",.0068,.0075,.0008,iris),
                                    ("Pupil",.0028,.0048,.0015,pupil)):
        s=Surface()
        rim=s.loop([(cx+rx*math.cos(TAU*i/10),
                     eye_y(cx+rx*math.cos(TAU*i/10),cz+rz*math.sin(TAU*i/10))-offset,
                     cz+rz*math.sin(TAU*i/10)) for i in range(10)])
        c=s.vert((cx,eye_y(cx,cz)-offset-.0002,cz))
        for i in range(10): s.face((rim[i],rim[(i+1)%10],c))
        close_patch(s,rim,.008)
        s.object(f"{name}_{label}",face_col,mat)
    pts=[]
    for x,z in ((.014,.910),(.031,.915),(.050,.915),(.064,.910)):
        xx=sign*x
        pts.append(V(xx,front_y(xx,z)-.002,z))
    tube(f"Eyebrow_{label}",pts,[.002,.005,.0048,.0018],
         [.0018,.0035,.0032,.0015],face_col,hairmat,V(0,0,1),6)

# The nasal surface blends into the head around its perimeter.
nose=Surface()
rows=[]
for z,w,projection in [
    (.836,.008,0),(.842,.016,.004),(.850,.019,.015),
    (.859,.016,.013),(.875,.012,.008),(.891,.010,.003),
    (.905,.008,0)]:
    row=[]
    for t,shape in ((-1,0),(-.65,.50),(-.30,.92),(0,1),(.30,.92),(.65,.50),(1,0)):
        x=t*w
        row.append(nose.vert((x,front_y(x,z)-projection*shape+.0004,z)))
    rows.append(row)
for a,b in zip(rows,rows[1:]):
    for j in range(6):
        nose.face((a[j],a[j+1],b[j+1],b[j]))
boundary=rows[0]+[r[-1] for r in rows[1:]]+list(reversed(rows[-1][:-1]))+[r[0] for r in reversed(rows[1:-1])]
front_count=len(nose.v)
for x,y,z in list(nose.v): nose.vert((x,y+.030,z))
for a,b in zip(rows,rows[1:]):
    for j in range(6):
        nose.face(tuple(i+front_count for i in (b[j],b[j+1],a[j+1],a[j])))
nose.bridge(boundary,[i+front_count for i in boundary])
nose.object("Nose",face_col,skin)
for sign,label in ((1,"Left"),(-1,"Right")):
    ear=Surface()
    outer=[]
    inner=[]
    for i in range(12):
        t=TAU*i/12
        y=.003+.019*math.cos(t)+.002*math.sin(t)
        z=.861+.025*math.sin(t)
        outer.append(V(sign*(.083+.008*math.sin(t)),y,z))
        inner.append(V(sign*.094,.003+.011*math.cos(t),.861+.016*math.sin(t)))
    a=ear.loop(outer); b=ear.loop(inner)
    ear.bridge(a,b)
    c=ear.vert((sign*.088,.003,.861))
    for i in range(12): ear.face((b[i],b[(i+1)%12],c))
    d=ear.vert((sign*.078,.004,.861))
    for i in range(12): ear.face((a[(i+1)%12],a[i],d))
    ear.object(f"Ear_{label}",face_col,skin)

mouth=Surface()
rows=[]
for h,projection in ((.004,0),(.0018,.0022),(0,.0014),(-.0025,.0026),(-.005,0)):
    row=[]
    for t in (-1,-.65,-.30,0,.30,.65,1):
        x=.023*t
        z=.814+h*(1-.96*t*t)+.0012*t*t
        y=front_y(x,z)-projection*(1-t*t)+.0003
        row.append(mouth.vert((x,y,z)))
    rows.append(row)
for a,b in zip(rows,rows[1:]):
    for j in range(6): mouth.face((a[j],a[j+1],b[j+1],b[j]))
boundary=rows[0]+[r[-1] for r in rows[1:]]+list(reversed(rows[-1][:-1]))+[r[0] for r in reversed(rows[1:-1])]
count=len(mouth.v)
for x,y,z in list(mouth.v): mouth.vert((x,y+.008,z))
for a,b in zip(rows,rows[1:]):
    for j in range(6): mouth.face(tuple(i+count for i in (b[j],b[j+1],a[j+1],a[j])))
mouth.bridge(boundary,[i+count for i in boundary])
mouth.object("Mouth",face_col,lip)

# A scalp-following cap with a swept hairline, capped at the crown.
def hairline(t):
    c=math.cos(t)
    return .883 + .052*max(c,0) - .080*max(-c,0) + .005*math.sin(2*t)*max(c,0)
def scalp(z,t,offset):
    if z<=1:
        p=headpoint(z,t,offset)
        p.z += offset*.35
        return p
    return V(0,0,z+offset*.35)
cap=Surface()
prev=None
for f in (0,.20,.40,.61,.80,.93,1):
    pts=[]
    for i in range(24):
        t=TAU*i/24
        z=hairline(t)*(1-f)+.998*f
        pts.append(scalp(z,t,.006+.003*math.sin(math.pi*f)))
    cur=cap.loop(pts)
    if prev is None:
        first=cur
    else:
        for i in range(24):
            j=(i+1)%24
            if f in (.40,.80):
                cap.face((prev[i],prev[j],cur[j]))
                cap.face((prev[i],cur[j],cur[i]))
            else: cap.face((prev[i],prev[j],cur[j],cur[i]))
    prev=cur
top=cap.vert((0,0,1.004))
for i in range(24): cap.face((prev[i],prev[(i+1)%24],top))
inside=cap.loop([headpoint(hairline(TAU*i/24),TAU*i/24,-.001) for i in range(24)])
cap.bridge(first,inside)
cap.face(inside[::-1])
cap.object("Hair_Base",hair_col,hairmat)

# Broad swept locks with a raised ridge and tapered ends.
for idx in range(8):
    t0=TAU*idx/8
    endz=hairline(t0)-(.014 if math.cos(t0)>.35 else .004)
    startz=.991
    s=Surface()
    rows=[]
    for f,width in ((0,.035),(.24,.37),(.52,.44),(.78,.31),(1,.025)):
        z=startz*(1-f)+endz*f
        t=t0+.64*(1-f)
        row=[]
        for a,ridge in ((-1,0),(-.45,.003),(0,.008),(.48,.003),(1,0)):
            row.append(s.vert(scalp(z,t+a*width,.009+ridge*math.sin(math.pi*f))))
        rows.append(row)
    for a,b in zip(rows,rows[1:]):
        for j in range(4):
            if j in (1,2):
                s.face((a[j],a[j+1],b[j+1]))
                s.face((a[j],b[j+1],b[j]))
            else: s.face((a[j],a[j+1],b[j+1],b[j]))
    # Close the underside just inside the scalp.
    boundary=rows[0]+[r[-1] for r in rows[1:]]+list(reversed(rows[-1][:-1]))+[r[0] for r in reversed(rows[1:-1])]
    under=[]
    for vi in boundary:
        p=Vector(s.v[vi])
        under.append(s.vert((p.x*.88,p.y*.88,p.z-.002)))
    s.bridge(boundary,under)
    s.face(under[::-1])
    s.object(f"Hair_Lock_{idx+1:02d}",hair_col,hairmat)

# Fixed inspection cameras and neutral studio workbench rendering.
scene=bpy.context.scene
scene.unit_settings.system="METRIC"
scene.unit_settings.scale_length=1
scene.render.engine="BLENDER_WORKBENCH"
sh=scene.display.shading
sh.light="STUDIO"
sh.studio_light="paint.sl"
sh.color_type="SINGLE"
sh.single_color=(.57,.57,.57)
sh.show_cavity=False
sh.show_shadows=True
scene.world.color=(.18,.18,.18)
scene.render.image_settings.file_format="PNG"
scene.render.resolution_percentage=100
scene.view_settings.view_transform="Standard"
def camera(name,loc,target,scale=None,lens=50):
    data=bpy.data.cameras.new(name)
    obj=bpy.data.objects.new(name,data)
    inspect_col.objects.link(obj)
    obj.location=loc
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat("-Z","Y").to_euler()
    data.type="ORTHO" if scale else "PERSP"
    if scale: data.ortho_scale=scale
    data.lens=lens
    data.clip_start=.001
    data.clip_end=100
    return obj
center=(0,0,.505)
views={
 "front":((0,-2,.505),center,1.12),
 "rear":((0,2,.505),center,1.12),
 "left":((2,0,.505),center,1.12),
 "right":((-2,0,.505),center,1.12),
 "front_three_quarter":((1.45,-1.8,.95),center,1.12),
 "rear_three_quarter":((1.45,1.8,.95),center,1.12),
 "front_perspective":((.65,-1.70,.83),center,None),
 "side_perspective":((1.70,-.50,.80),center,None),
 "face_front":((0,-.75,.884),(0,-.02,.884),.29),
 "face_three_quarter":((.55,-.70,1.02),(0,-.01,.884),.29),
 "hand":((.67,-.55,.51),(.315,-.01,.463),.145),
 "foot":((.44,-.55,.26),(.067,-.015,.035),.17),
}
for name,(loc,target,scale) in views.items():
    camera(name,loc,target,scale,45 if scale is None else 50)
scene.camera=bpy.data.objects["front_three_quarter"]
scene.render.resolution_x=900
scene.render.resolution_y=1100
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=="VIEW_3D":
            area.spaces.active.region_3d.view_perspective="CAMERA"
            area.spaces.active.overlay.show_overlays=False
            area.spaces.active.shading.type="SOLID"
            area.spaces.active.shading.light="STUDIO"
            area.spaces.active.shading.color_type="MATERIAL"

# Audit each mesh. Open eye/lid surfaces are intentional layered patches.
def audit(obj):
    mesh=obj.data
    bm=bmesh.new()
    bm.from_mesh(mesh)
    bm.normal_update()
    bad_edges=sum(not e.is_manifold for e in bm.edges)
    boundaries=sum(e.is_boundary for e in bm.edges)
    degenerate=sum(f.calc_area()<1e-12 for f in bm.faces)
    volume=bm.calc_volume(signed=True) if not bad_edges else None
    bm.free()
    coords=[tuple(round(c,8) for c in v.co) for v in mesh.vertices]
    dupv=len(coords)-len(set(coords))
    faces=[tuple(sorted(p.vertices)) for p in mesh.polygons]
    dupf=len(faces)-len(set(faces))
    tree=BVHTree.FromPolygons([v.co for v in mesh.vertices],
                             [list(p.vertices) for p in mesh.polygons],all_triangles=False)
    intersections=0
    for a,b in tree.overlap(tree):
        if a>=b: continue
        if set(mesh.polygons[a].vertices)&set(mesh.polygons[b].vertices): continue
        intersections+=1
    return dict(vertices=len(mesh.vertices),faces=len(mesh.polygons),
                non_manifold_edges=bad_edges,boundary_edges=boundaries,
                duplicate_vertices=dupv,duplicate_faces=dupf,
                degenerate_faces=degenerate,signed_volume=volume,
                nonadjacent_intersection_pairs=intersections)
meshes=[o for o in scene.objects if o.type=="MESH"]
checks={o.name:audit(o) for o in meshes}
trees={o.name:BVHTree.FromPolygons([v.co for v in o.data.vertices],
        [list(p.vertices) for p in o.data.polygons]) for o in meshes}
contacts=[]
for i,a in enumerate(meshes):
    for b in meshes[i+1:]:
        pairs=trees[a.name].overlap(trees[b.name])
        if pairs:
            contacts.append({"objects":[a.name,b.name],"intersecting_face_pairs":len(pairs)})
allpts=[v.co for o in meshes for v in o.data.vertices]
def bounds(points):
    return [[min(p[i] for p in points),max(p[i] for p in points)] for i in range(3)]
def plane_width(obj,z,max_x=None):
    xs=[]
    for edge in obj.data.edges:
        a,b=(obj.data.vertices[i].co for i in edge.vertices)
        if (a.z-z)*(b.z-z)<0:
            x=a.x+(b.x-a.x)*(z-a.z)/(b.z-a.z)
            if max_x is None or abs(x)<max_x: xs.append(x)
    return max(xs)-min(xs) if xs else None
hb=bounds([v.co for v in head_obj.data.vertices])
footpts=[v.co for o in meshes for v in o.data.vertices if v.co.z<.060 and v.co.x>0]
fb=bounds(footpts)
landmarks={
 "shoulder":V(.105,0,.705),"elbow":V(.204,0,.598),
 "wrist":V(.294,-.007,.497),"hip":V(.049,.005,.430),
 "knee":V(.062,-.006,.245),"ankle":V(.067,.014,.073)}
def distance(a,b): return (landmarks[a]-landmarks[b]).length
proportions={
 "units":"Blender units (1 unit = 1 meter)",
 "skull_height":max(v.co.z for v in head_obj.data.vertices)-min(v.co.z for v in head_obj.data.vertices),
 "skull_width":hb[0][1]-hb[0][0],"skull_depth":hb[1][1]-hb[1][0],
 "height_with_hair":max(p.z for p in allpts)-min(p.z for p in allpts),
 "shoulder_width_at_z_0.705":plane_width(body_obj,.705),
 "pelvis_width_at_z_0.480":plane_width(body_obj,.480,.12),
 "torso_shoulder_to_pelvis":.705-.470,
 "neck_base_to_chin":.765-.735,
 "upper_arm_centerline":distance("shoulder","elbow"),
 "forearm_centerline":distance("elbow","wrist"),
 "hand_centerline_design":.041+.044,
 "upper_leg_centerline":distance("hip","knee"),
 "lower_leg_centerline":distance("knee","ankle"),
 "foot_length_below_z_0.060":fb[1][1]-fb[1][0],
 "foot_width_below_z_0.060":fb[0][1]-fb[0][0],
 "landmarks":{k:list(v) for k,v in landmarks.items()},
 "note":"Joint lengths use design landmarks. Surface dimensions use mesh bounds or plane intersections. Skull excludes hair and nose."}
with open(os.path.join(OUT,"proportions.json"),"w",encoding="utf8") as f:
    json.dump(proportions,f,indent=2)
report={
 "coordinate_system":{"forward":"-Y","up":"+Z","units":"meter","origin":"ground between feet"},
 "targets":{"skull_top":1.0,"head_height":.235,"skull_width":.185,"skull_depth":.175,
            "shoulder_width":.255,"pelvis_width":.185,"upper_arm":.145,"forearm":.135,
            "hand":.085,"upper_leg":.185,"lower_leg":.180,"foot":.125},
 "measurements":{"total_height_with_hair":max(p.z for p in allpts)-min(p.z for p in allpts),
   "skull_height":1-.765,"skull_width":.185,"skull_depth":.175,
   "pelvis_width":.185,"shoulder_joint_z":.705,
   "foot_ground_min_z":min(p.z for p in allpts)},
 "measurement_note":"Skull and pelvis values are construction profile dimensions. Limb lengths are approximate centerline targets. Hair increases height.",
 "mesh_checks":checks,
 "cross_object_contacts":contacts,
 "limitations":["Visual comparison to the reference requires human review.",
   "Separate facial features, fingers, toes and hair intentionally intersect their supporting surfaces.",
   "Intersection audit checks individual meshes, excluding adjacent faces. Cross-object contact requires visual review.",
   "Eyelid and eye patches are open by design. No rig or deformation tests are included."]
}
with open(os.path.join(OUT,"validation.json"),"w",encoding="utf8") as f:
    json.dump(report,f,indent=2)
scene["asset_status"]="Awaiting visual approval"
scene["coordinate_standard"]="Forward -Y | Up +Z | 1 unit = 1 meter"
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT,"child_foundation.blend"))

def render_view(name,cam,res=(900,1100)):
    scene.camera=cam
    scene.render.resolution_x,scene.render.resolution_y=res
    scene.render.filepath=os.path.join(OUT,name+".png")
    bpy.ops.render.render(write_still=True)
for name in views:
    render_view(name,bpy.data.objects[name])

# A second set uses neutral grayscale component values to clarify the face and hair.
sh.color_type="MATERIAL"
for name in ("front_three_quarter","face_front","face_three_quarter"):
    render_view("tonal_"+name,bpy.data.objects[name])
sh.color_type="SINGLE"

# Inspection wire geometry is temporary and never saved into the asset.
wirecol=bpy.data.collections.new("Temporary_Wire")
scene.collection.children.link(wirecol)
wiremat=material("Inspection | wire",(.075,.075,.075))
for obj in meshes:
    dup=obj.copy()
    dup.data=obj.data.copy()
    wirecol.objects.link(dup)
    mod=dup.modifiers.new("Wire inspection","WIREFRAME")
    dup.data.materials.clear()
    dup.data.materials.append(wiremat)
    mod.thickness=.00065
    mod.offset=1
    mod.use_replace=True
    mod.use_even_offset=True
sh.color_type="MATERIAL"
wireviews={
 "wire_full":views["front_three_quarter"],
 "wire_head":views["face_three_quarter"],
 "wire_face":views["face_front"],
 "wire_torso":((.65,-.85,.66),(0,0,.60),.40),
 "wire_shoulder":((.6,-.65,.77),(.11,0,.69),.19),
 "wire_elbow":((.65,-.65,.68),(.205,0,.595),.17),
 "wire_hand":views["hand"],
 "wire_hip":((.5,-.75,.52),(0,0,.44),.25),
 "wire_knee":((.5,-.75,.34),(.062,0,.245),.17),
 "wire_foot":views["foot"],
}
for name,(loc,target,scale) in wireviews.items():
    cam=camera(name+"_camera",loc,target,scale)
    render_view(name,cam,(800,900))
print("FOUNDATION_BUILD_COMPLETE",OUT,flush=True)
