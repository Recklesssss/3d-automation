"""Build the directed Numa short from the local character library."""
import bpy
import bmesh
import json
import math
import os
import sys
from pathlib import Path
from mathutils import Vector, Quaternion, Euler

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"engine"))
import stylized_library as lib
OUT=ROOT/"build_output"/"numa_short"
OUT.mkdir(parents=True,exist_ok=True)
FPS=24
DURATION=43.16
END=round(DURATION*FPS)
V=Vector
bpy.context.preferences.filepaths.save_version=0
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
for c in list(bpy.data.collections):
    if c.name!="Collection": bpy.data.collections.remove(c)
root=bpy.data.collections.get("Collection")
root.name="NUMA_SHORT"
def col(name,parent=root):
    c=bpy.data.collections.new(name)
    parent.children.link(c)
    return c
setcol=col("Bedroom")
maincol=col("Protagonist")
audcol=col("Audience")
camcol=col("Cameras")
screen_col=col("Screens")
def mat(name,rgb):
    m=bpy.data.materials.new(name)
    m.diffuse_color=(*rgb,1)
    m.use_nodes=True
    m.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value=(*rgb,1)
    return m
wall=mat("Petrol walls",(.075,.20,.23))
wall2=mat("Warm plaster",(.43,.29,.20))
floor=mat("Floor",(.21,.115,.07))
wood=mat("Desk oak",(.48,.25,.11))
dark=mat("Graphite",(.035,.045,.055))
metal=mat("Steel",(.16,.20,.23))
screen=mat("Screen blue",(.055,.15,.21))
red=mat("Record red",(.86,.045,.035))
cream=mat("Paper",(.78,.66,.44))
blue=mat("Bed blue",(.13,.31,.44))
def box(name,loc,size,material,collection=setcol,bevel=0):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    o=bpy.context.object
    o.name=name
    for c in list(o.users_collection): c.objects.unlink(o)
    collection.objects.link(o)
    o.dimensions=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    o.data.materials.append(material)
    if bevel:
        mod=o.modifiers.new("Cut edges","BEVEL")
        mod.width=bevel
        mod.segments=1
        bpy.context.view_layer.objects.active=o
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return o
def room(x,c,accent):
    box("Floor",(x,-.25,-.08),(5,5,.15),floor,c)
    box("Back wall",(x,2.18,1.48),(5,.12,3),accent,c)
    box("Side wall",(x-2.48,-.2,1.48),(.12,4.8,3),accent,c)
    box("Baseboard",(x,2.09,.09),(5,.08,.18),wood,c)
    box("Window frame",(x-1.65,2.09,1.99),(1.12,.08,.93),dark,c,.03)
    box("Window pane",(x-1.65,2.035,1.99),(1.00,.04,.81),screen,c)
    box("Window mullion",(x-1.65,2.00,1.99),(.035,.05,.84),cream,c)
    box("Window sill",(x-1.65,1.97,1.51),(1.22,.19,.07),wood,c,.015)
    # Framed geometric prints and a small shelf provide scale without competing with the face.
    for px,pz,pm in ((.85,1.99,blue),(1.55,1.78,cream)):
        box("Print frame",(x+px,2.075,pz),(.50,.07,.63),wood,c,.015)
        box("Print field",(x+px,2.03,pz),(.43,.025,.55),pm,c)
        box("Print motif",(x+px-.045,2.008,pz+.035),(.20,.018,.20),wall2,c).rotation_euler.y=.55
    box("Wall shelf",(x+1.02,1.91,1.43),(1.45,.34,.065),wood,c,.012)
    for j in range(4):
        box("Book spine",(x+.53+j*.14,1.88,1.61),(.11,.20,.30+(j%2)*.06),
            (blue,cream,wall2,dark)[j],c,.008)
def desk(x,c):
    box("Desk top",(x,-.90,.77),(1.70,.73,.09),wood,c,.025)
    for dx in (-.69,.69):
        for y in (-1.16,-.64):
            box("Desk leg",(x+dx,y,.37),(.075,.075,.74),dark,c,.01)
    box("Keyboard",(x+.13,-.70,.831),(.57,.19,.035),dark,c,.018)
    for j in range(3):
        box("Key row",(x+.13,-.76+j*.052,.851),(.49,.018,.008),metal,c)
    box("Mouse",(x+.52,-.70,.846),(.10,.15,.055),dark,c,.025)
    box("Chair seat",(x,.02,.87),(.54,.53,.11),blue,c,.045)
    box("Chair back",(x,.29,1.12),(.54,.12,.52),blue,c,.045)
    box("Chair stem",(x,.03,.46),(.09,.09,.76),metal,c,.02)
    box("Chair base",(x,.03,.10),(.61,.48,.07),dark,c,.025)
def monitor(x,c,webcam=False):
    box("Monitor foot",(x,-1.06,.84),(.36,.23,.045),dark,c,.02)
    box("Monitor stand",(x,-1.08,.99),(.07,.07,.30),metal,c,.01)
    box("Monitor frame",(x,-1.08,1.27),(.83,.075,.55),dark,c,.025)
    box("Display",(x,-1.035,1.27),(.76,.015,.47),screen,c,.005)
    if webcam:
        box("Webcam",(x,-1.06,1.57),(.17,.10,.085),dark,c,.025)
        box("Webcam LED",(x+.055,-1.003,1.57),(.025,.014,.025),red,c,.006)
    return (x,-1.015,1.27)
room(0,setcol,wall)
desk(0,setcol)
main_screen=monitor(-.57,setcol,True)
box("Bed base",(-1.65,.95,.28),(1.05,1.85,.48),wood,setcol,.06)
box("Mattress",(-1.65,.95,.55),(1.02,1.81,.22),cream,setcol,.08)
box("Blanket",(-1.65,.76,.68),(1.04,1.32,.12),blue,setcol,.05)
box("Pillow",(-1.65,1.65,.72),(.83,.39,.19),cream,setcol,.08)

def character(name,collection,arch,hair,shirt,skin,haircolor):
    rig=lib.build_stylized_character(name,collection,archetype=arch,hair_style=hair,
        shirt_rgb=shirt,shorts_rgb=(.10,.15,.22),shoe_rgb=(.19,.23,.27),
        skin_rgb=skin,hair_rgb=haircolor,engine_id=name)
    # Small geometric irises make the gaze readable through the glasses.
    s=1 if arch=="adult_male" else 1.66/1.75
    hz=1.625 if arch=="adult_male" else (1.43+1.70)/2
    ry=.124 if arch=="adult_male" else .118
    eyes=bpy.data.objects[name+"_Eyes"]
    for v in eyes.data.vertices:
        sign=1 if v.co.x>0 else -1
        cx=sign*.046*s
        v.co.x=cx+(v.co.x-cx)*1.26
        v.co.z=hz+.008*s+(v.co.z-hz-.008*s)*.69
    ivory=bpy.data.materials.get("Eye ivory") or mat("Eye ivory",(.76,.72,.62))
    iris=bpy.data.materials.get("Iris") or mat("Iris",(.075,.055,.038))
    eyes.data.materials.clear()
    eyes.data.materials.append(ivory)
    bm=bmesh.new()
    for side in (-1,1):
        lib._add_ico(bm,(side*.046*s,-ry*.96-.008*s,hz+.008*s),
                     (.008*s,.004*s,.010*s),subdiv=2)
    lib._weight_single(lib._faceted_obj(name+"_Irises",bm,collection,iris),rig,"head")
    return rig
hero=character("Alex",maincol,"adult_male","quiff",(.10,.42,.48),(.72,.43,.28),(.12,.075,.055))
hero.scale=(1.08,1.05,1)
# Glasses are rigidly weighted to the head.
glass=mat("Glasses frames",(.06,.055,.05))
for side in (-1,1):
    cx=side*.048
    for z in (1.598,1.643):
        o=box("Glasses rim",(cx,-.139,z),(.073,.015,.009),glass,maincol,.003)
        # Convert location into mesh coordinates for the library's rigid weighting.
        bpy.context.view_layer.objects.active=o
        bpy.ops.object.transform_apply(location=True,rotation=False,scale=False)
        lib._weight_single(o,hero,"head")
    for x in (cx-.035,cx+.035):
        o=box("Glasses side",(x,-.139,1.62),(.009,.015,.047),glass,maincol,.003)
        bpy.context.view_layer.objects.active=o
        bpy.ops.object.transform_apply(location=True,rotation=False,scale=False)
        lib._weight_single(o,hero,"head")
o=box("Glasses bridge",(0,-.142,1.63),(.035,.015,.008),glass,maincol,.003)
bpy.context.view_layer.objects.active=o
bpy.ops.object.transform_apply(location=True,rotation=False,scale=False)
lib._weight_single(o,hero,"head")
for side in (-1,1):
    o=box("Glasses temple",(side*.105,-.078,1.63),(.012,.13,.012),glass,maincol,.003)
    bpy.context.view_layer.objects.active=o
    bpy.ops.object.transform_apply(location=True,rotation=False,scale=False)
    lib._weight_single(o,hero,"head")

audiences=[]
screens=[main_screen]
defs=[
 ("Mina","adult_female","ponytail",(.75,.24,.19),(.50,.27,.16),(.09,.06,.04)),
 ("Theo","adult_male","short_bangs",(.54,.32,.10),(.86,.60,.42),(.23,.14,.07)),
 ("Jules","adult_female","bun",(.22,.29,.62),(.32,.17,.10),(.06,.04,.03))]
for i,(name,arch,hair,shirt,skin,hc) in enumerate(defs):
    x=8+8*i
    c=col("Room "+name,audcol)
    room(x,c,[wall2,wall,wall2][i])
    desk(x,c)
    screens.append(monitor(x-.57,c))
    cc=col(name,audcol)
    rig=character(name,cc,arch,hair,shirt,skin,hc)
    rig.location.x=x
    audiences.append(rig)
screen_instances=[]
for i,(x,y,z) in enumerate(screens):
    # Collection instances share Alex's animation on every screen.
    ob=bpy.data.objects.new("Live video "+str(i),None)
    screen_col.objects.link(ob)
    ob.instance_type="COLLECTION"
    ob.instance_collection=maincol
    ob.location=(x,y+.003,z-.225)
    ob.rotation_euler.z=math.pi
    ob.scale=(.235,)*3
    screen_instances.append(ob)

def screen_text(body,loc,size,material):
    curve=bpy.data.curves.new(body,"FONT")
    curve.body=body
    curve.size=size
    obj=bpy.data.objects.new(body,curve)
    screen_col.objects.link(obj)
    obj.location=loc
    obj.rotation_euler=(math.pi/2,0,math.pi)
    obj.data.materials.append(material)
    return obj

sx,sy,sz=main_screen
rec=screen_text("REC",(sx+.34,sy+.019,sz+.16),.052,red)
upload=screen_text("UPLOAD",(sx+.25,sy+.024,sz+.07),.072,cream)
track=box("Upload track",(sx,sy+.020,sz-.08),(.52,.012,.052),dark,screen_col)
fill=box("Upload progress",(sx+.25,sy+.030,sz-.08),(.49,.012,.035),blue,screen_col)
for ob in (upload,track,fill):
    for f,hidden in ((1,True),(frame_upload:=round(27.22*FPS)+1,False)):
        ob.hide_render=hidden
        ob.hide_viewport=hidden
        ob.keyframe_insert(data_path="hide_render",frame=f)
        ob.keyframe_insert(data_path="hide_viewport",frame=f)
for ob in (rec,screen_instances[0]):
    for f,hidden in ((1,False),(frame_upload,True)):
        ob.hide_render=hidden
        ob.hide_viewport=hidden
        ob.keyframe_insert(data_path="hide_render",frame=f)
        ob.keyframe_insert(data_path="hide_viewport",frame=f)
for f,fraction in ((1,.001),(frame_upload,.001),(round(28.25*FPS)+1,1)):
    fill.scale.x=fraction
    fill.location.x=sx+.245-.245*fraction
    fill.keyframe_insert(data_path="scale",frame=f)
    fill.keyframe_insert(data_path="location",frame=f)

# Pose rotations are specified in world rest axes, then converted to bone space.
def pose(rig,frame,angles):
    for b,xyz in angles.items():
        pb=rig.pose.bones.get(b)
        if not pb: continue
        basis=rig.data.bones[b].matrix_local.to_quaternion()
        q=Euler(tuple(math.radians(v) for v in xyz),"XYZ").to_quaternion()
        pb.rotation_mode="QUATERNION"
        pb.rotation_quaternion=basis.inverted() @ q @ basis
        pb.keyframe_insert(data_path="rotation_quaternion",frame=frame,group=b)
def seated():
    d={}
    for side in ("L","R"):
        d["thigh_"+side]=(-89,0,0)
        d["shin_"+side]=(88,0,0)
        d["foot_"+side]=(2,0,0)
    return d
def performance(t,energy):
    beat=2*math.pi*(122/60)*t
    sway=math.sin(beat)
    bounce=math.sin(beat*2+.4)
    d=seated()
    d.update({"hips":(2*energy*bounce,0,3*energy*sway),
        "spine":(-8+6*energy*bounce,4*energy*sway,0),
        "chest":(3*energy*bounce,5*energy*sway,7*energy*sway),
        "neck":(3*energy*bounce,6*energy*sway,0),
        "head":(10*energy*math.sin(beat+.8),12*energy*sway,14*energy*sway),
        "jaw":(2+energy*10*(.5+.5*math.sin(beat*1.5)),0,0)})
    # Phrase-level poses change the gesture while the beat supplies small accents.
    phrases=[
        (10.66,(-62,30,-42),(-62,30,-42)),
        (13.50,(-82,54,-32),(-48,24,-58)),
        (16.56,(-48,20,-55),(-68,50,-34)),
        (19.76,(-64,44,-38),(-64,44,-38)),
        (22.50,(-95,58,-25),(-52,30,-55)),
        (24.70,(-49,25,-55),(-94,60,-28)),
        (27.22,(-60,38,-38),(-60,38,-38))]
    a,b=phrases[0],phrases[-1]
    for lo,hi in zip(phrases,phrases[1:]):
        if lo[0]<=t<=hi[0]:
            a,b=lo,hi
            break
    u=max(0,min(1,(t-a[0])/(b[0]-a[0])))
    u=u*u*(3-2*u)
    for side,s in (("L",1),("R",-1)):
        wave=math.sin(beat/2+(0 if s==1 else math.pi))
        idx=1 if side=="L" else 2
        forward,out,elbow=[a[idx][j]*(1-u)+b[idx][j]*u for j in range(3)]
        d["upper_arm_"+side]=(-35+energy*(forward+35+12*wave),-s*(4+energy*(out-4+8*wave)),0)
        d["forearm_"+side]=(-40+energy*(elbow+40+10*wave),0,0)
        d["hand_"+side]=(8*energy*wave,0,s*8*energy*wave)
    return d
def frame(t): return round(t*FPS)+1
# Facial shapes remain attached to the head through the existing armature modifier.
brows=bpy.data.objects["Alex_Brows"]
brows.shape_key_add(name="Basis")
for side,sign in (("L",1),("R",-1)):
    key=brows.shape_key_add(name="Raise "+side)
    for v in key.data:
        if v.co.x*sign>0:
            v.co.z+=.013
            v.co.y-=.002
    for f in range(1,END+1,3):
        t=(f-1)/FPS
        if t<7.8: value=.12 if side=="L" else .38
        elif t<10.66: value=.78
        elif t<36.36: value=.45+.43*math.sin(2*math.pi*1.5*t+(0 if side=="L" else 2))
        elif t<39.74: value=.18
        elif t<42.42: value=.55+.4*math.sin(2*math.pi*1.5*t+(0 if side=="L" else 2))
        else: value=.90
        key.value=value
        key.keyframe_insert(data_path="value",frame=f)
    key.keyframe_insert(data_path="value",frame=END)
for f in range(1,END+1,3):
    t=(f-1)/FPS
    if t<7.8:
        e=0
        d=seated()
        d.update({"spine":(18+3*math.sin(t*2),0,0),"chest":(8,0,0),
          "head":(8*math.sin(t*1.3),5*math.sin(t),-12+8*math.sin(t)),
          "jaw":(0,0,0)})
        for side,s in (("L",1),("R",-1)):
            d["upper_arm_"+side]=(-28,-s*3,0)
            d["forearm_"+side]=(-55,0,0)
    elif t<10.66:
        d=performance(t,.15)
        d["upper_arm_R"]=(-68,20,0)
        d["forearm_R"]=(-32,0,0)
        d["head"]=(-8,0,-12)
    elif t<27.22:
        energy=min(1,(t-10.66)*2)
        # Breathing spaces between phrases break the dance rhythm.
        energy*=.68 if 16.56<t<19.76 else 1
        d=performance(t,energy)
    elif t<36.36:
        d=performance(t,.85)
    elif t<39.74:
        d=seated()
        d.update({"head":(-4,0,0),"chest":(-3,0,0),"jaw":(3,0,0)})
        for side,s in (("L",1),("R",-1)):
            d["upper_arm_"+side]=(-23,-s*4,0)
            d["forearm_"+side]=(-48,0,0)
    else:
        d=performance(t,1 if t<42.42 else 1)
        if t>=42.42:
            d=seated()
            d.update({"hips":(0,0,0),"spine":(0,0,0),"neck":(0,0,0),
              "head":(-4,0,16),"chest":(-4,0,0),"jaw":(5,0,0),
              "upper_arm_L":(-8,-115,0),"forearm_L":(0,0,0),"hand_L":(0,0,0),
              "upper_arm_R":(-15,72,0),"forearm_R":(-15,0,0),"hand_R":(0,0,0)})
    pose(hero,f,d)
pose(hero,END, d)
pose(hero,frame(42.42),d)
for i,rig in enumerate(audiences):
    for f in range(1,END+1,4):
        t=(f-1)/FPS
        d=seated()
        active=t>=28.9
        pulse=math.sin(2*math.pi*1.6*t+i)
        d.update({"spine":(8 if active else 14,0,0),"head":(4*math.sin(t),0,-8),
                  "jaw":(0,0,0)})
        for sname,s in (("L",1),("R",-1)):
            d["upper_arm_"+sname]=(-30,-s*4,0)
            d["forearm_"+sname]=(-50,0,0)
        if active and i==0:
            d.update({"head":(-12+9*pulse,0,8*pulse),"jaw":(12+6*pulse,0,0),
                      "chest":(10*pulse,0,0)})
            d["upper_arm_L"]=(-55,-18,0)
            d["forearm_L"]=(-65,0,0)
        elif active and i==1:
            d.update({"head":(-16,0,8*pulse),"spine":(-6,0,0),"jaw":(5,0,0)})
            d["upper_arm_R"]=(-42,20,0)
        elif active and i==2:
            d=performance(t+.4,.74)
        pose(rig,f,d)

scene=bpy.context.scene
scene.render.engine="BLENDER_WORKBENCH"
scene.display.shading.light="STUDIO"
scene.display.shading.studio_light="paint.sl"
scene.display.shading.color_type="MATERIAL"
scene.display.shading.show_shadows=True
scene.display.shading.show_cavity=False
scene.world.color=(.075,.105,.13)
scene.view_settings.view_transform="Standard"
scene.render.fps=FPS
scene.frame_start=1
scene.frame_end=END
scene.render.resolution_x=720
scene.render.resolution_y=1280
scene.render.resolution_percentage=100
scene.render.image_settings.file_format="PNG"
scene.render.image_settings.color_mode="RGB"
scene.render.filepath=str(OUT/"frames"/"frame_")
scene.render.use_file_extension=True

shots=[
 (0,"Hook",(2.6,-3.5,1.75),(-.30,-.05,1.02),42),
 (2.95,"Bored",(1.65,-2.65,1.57),(0,0,1.18),48),
 (5.10,"Bored close",(.75,-1.85,1.58),(0,-.02,1.48),55),
 (7.80,"Bedroom",(2.1,-3.35,1.8),(-.25,0,1.12),43),
 (10.66,"Webcam",(.95,-2.25,1.58),(-.22,-.20,1.35),47),
 (12.80,"Dance close",(1.35,-2.15,1.52),(0,0,1.35),51),
 (15.65,"No team",(2.0,-3.0,1.68),(0,-.25,1.12),45),
 (18.20,"No plan",(.8,-2.1,1.52),(0,0,1.37),53),
 (20.75,"Confidence",(1.75,-2.75,1.68),(0,-.02,1.18),45),
 (23.20,"Dance detail",(.92,-2.05,1.59),(0,0,1.38),51),
 (26.40,"Pause",(1.55,-2.65,1.64),(0,-.12,1.22),48),
 (27.22,"Upload",(.32,-.30,1.57),(-.57,-1.02,1.27),51),
 (28.92,"Laugh",(9.6,-2.7,1.62),(8,0,1.35),48),
 (30.45,"Impressed",(17.65,-2.65,1.65),(16,0,1.36),49),
 (31.60,"Imitate",(25.7,-2.8,1.65),(24,0,1.20),46),
 (33.15,"Screens",(18.4,1.55,1.75),(16,-.45,1.22),38),
 (34.30,"Spread",(10.1,1.65,1.75),(8,-.5,1.20),40),
 (36.36,"Lesson",(1.20,-2.1,1.55),(0,0,1.43),53),
 (37.84,"Direct",(0,-2.0,1.56),(0,0,1.48),56),
 (39.74,"Final dance",(1.65,-2.85,1.65),(0,-.03,1.20),45),
 (42.42,"Freeze",(.75,-2.6,1.60),(0,0,1.40),30)]
for t,name,loc,target,lens in shots:
    data=bpy.data.cameras.new(name)
    cam=bpy.data.objects.new(name,data)
    camcol.objects.link(cam)
    cam.location=loc
    cam.rotation_euler=(V(target)-cam.location).to_track_quat("-Z","Y").to_euler()
    data.lens=lens
    data.clip_start=.03
    marker=scene.timeline_markers.new(name,frame=frame(t))
    marker.camera=cam
scene.camera=bpy.data.objects[shots[0][1]]
scene.frame_set(1)
scene["production"]="Fictionalized comedy short"
scene["capabilities_used"]="Existing stylized character library; custom deterministic scene, camera and pose construction"
scene["audio_duration_seconds"]=DURATION
audio=OUT/"narration.wav"
editor=scene.sequence_editor_create()
editor.strips.new_sound(name="Original narration",filepath=str(audio),channel=1,frame_start=1)
editor.strips.new_sound(name="Original electronic backing and effects",filepath=str(OUT/"music.wav"),channel=2,frame_start=1)
for screen_layout in bpy.data.screens:
    for area in screen_layout.areas:
        if area.type=="VIEW_3D":
            area.spaces.active.region_3d.view_perspective="CAMERA"
            area.spaces.active.overlay.show_overlays=False
            area.spaces.active.shading.color_type="MATERIAL"
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"numa_short.blend"))
bpy.ops.file.make_paths_relative()
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"numa_short.blend"))
if os.environ.get("NUMA_PREVIEW")=="1":
    scene.render.resolution_percentage=55
    preview=OUT/"previews"
    preview.mkdir(exist_ok=True)
    for i,(t,*_) in enumerate(shots):
        scene.frame_set(frame(t+.35))
        scene.render.filepath=str(preview/f"shot_{i:02d}.png")
        bpy.ops.render.render(write_still=True)
print("NUMA_SCENE_READY",OUT,flush=True)
