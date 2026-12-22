"""Assemble the dance-short scene and editable camera/action controls."""
import bpy
import math
import json
from pathlib import Path
from mathutils import Vector

V=Vector
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"build_output"/"dance_foundation"
PLAN=json.loads((Path(__file__).parent/"shots.json").read_text(encoding="utf8"))
s=bpy.context.scene
rig=bpy.data.objects["Performer"]
asset=bpy.data.collections["Performer Asset"]
studio=bpy.data.collections.get("Inspection Studio")
if studio:
    for ob in list(studio.objects): bpy.data.objects.remove(ob,do_unlink=True)
    bpy.data.collections.remove(studio)
bpy.context.preferences.filepaths.save_version=0

def col(name):
    c=bpy.data.collections.new(name)
    s.collection.children.link(c)
    return c
stage=col("01 | Auditorium")
people=col("02 | Audience")
computer=col("03 | Computer room")
digital=col("04 | Video windows")
cameras=col("05 | Shot cameras")
lights=col("06 | Lighting")
labels=col("07 | Titles")
def material(name,rgb,emit=0):
    m=bpy.data.materials.new(name)
    m.diffuse_color=(*rgb,1)
    m.use_nodes=True
    p=m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value=(*rgb,1)
    p.inputs["Roughness"].default_value=.78
    if emit:
        p.inputs["Emission Color"].default_value=(*rgb,1)
        p.inputs["Emission Strength"].default_value=emit
    return m
floor=material("Auditorium | floor",(.105,.085,.08))
wood=material("Stage | maple",(.38,.20,.09))
curtain=material("Curtain | burgundy",(.25,.035,.055))
trim=material("Stage | trim",(.17,.075,.035))
seat=material("Seats | blue",(.055,.14,.20))
dark=material("Equipment | graphite",(.035,.045,.055))
cream=material("Computer | beige",(.58,.51,.37))
display=material("Display | blue",(.055,.19,.24),.45)
wall=material("Computer | wall",(.25,.31,.29))
space=material("Digital | navy",(.035,.065,.12),.12)
accent=material("Digital | edge",(.13,.43,.52),.3)
white=material("Titles | ivory",(.85,.87,.78),1.2)
skins=[material("Audience skin %d"%i,c) for i,c in enumerate(
    ((.55,.30,.17),(.74,.45,.28),(.30,.15,.085),(.66,.37,.22)))]
shirts=[material("Audience clothing %d"%i,c) for i,c in enumerate(
    ((.12,.29,.35),(.48,.17,.10),(.27,.30,.13),(.22,.18,.35)))]

def move_col(ob,c):
    for old in list(ob.users_collection): old.objects.unlink(ob)
    c.objects.link(ob)
def box(name,loc,dim,mat,c,bevel=0,parent=None):
    bpy.ops.mesh.primitive_cube_add(size=1,location=(0,0,0))
    o=bpy.context.object
    move_col(o,c)
    o.name=name
    o.dimensions=dim
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    o.parent=parent
    o.location=loc
    o.data.materials.append(mat)
    if bevel:
        mod=o.modifiers.new("Cut corners","BEVEL")
        mod.width=bevel
        mod.segments=1
        bpy.context.view_layer.objects.active=o
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return o
def ico(name,loc,scale,mat,c,parent=None):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=1)
    o=bpy.context.object
    move_col(o,c)
    o.name=name
    o.parent=parent
    o.location=loc
    o.scale=scale
    o.data.materials.append(mat)
    return o
def empty(name,loc,c,parent=None):
    o=bpy.data.objects.new(name,None)
    c.objects.link(o)
    o.parent=parent
    o.location=loc
    o.empty_display_size=.12
    return o

# A real stage, auditorium, lectern, curtains and seating.
box("Auditorium floor",(0,-2.5,-.25),(14,13,.15),floor,stage)
box("Stage platform",(0,.15,-.10),(6,4,.20),wood,stage,.035)
box("Stage fascia",(0,-1.87,-.12),(6,.12,.20),trim,stage,.015)
box("Back wall",(0,2.35,1.65),(8,.18,3.7),dark,stage)
for j in range(27):
    x=-3.7+j*.285
    box("Curtain fold %02d"%j,(x,2.19-.035*(j%2),1.62),
        (.30,.15,3.55),curtain,stage,.045)
for x in (-3.05,3.05):
    box("Stage wing",(x,.15,1.52),(.14,4.1,3.25),curtain,stage,.04)
box("Lectern base",(-1.03,.30,.04),(.52,.43,.08),trim,stage,.025)
box("Lectern column",(-1.03,.30,.53),(.25,.24,.95),wood,stage,.025)
top=box("Lectern top",(-1.03,.30,1.02),(.65,.47,.09),wood,stage,.025)
top.rotation_euler.x=math.radians(9)
box("Stage monitor",(.95,-1.26,.15),(.46,.34,.27),dark,stage,.055)
for row in range(4):
    for j in range(5):
        x=(j-2)*.80
        y=-3.0-row*.91
        box("Seat cushion",(x,y,.25),(.58,.50,.12),seat,people,.035)
        box("Seat back",(x,y+.20,.50),(.58,.11,.50),seat,people,.035)
        box("Seat support",(x,y,.015),(.10,.12,.39),dark,people,.015)

def seated_person(name,loc,turn,index,role,c):
    root=empty(name,loc,c)
    root.rotation_euler.z=turn
    root.scale=(.93+.035*(index%3),)*3
    torso=empty(name+" | lean",(0,0,.43),c,root)
    shirt=shirts[index%len(shirts)]
    skin=skins[index%len(skins)]
    ico("Torso",(0,0,.29),(.18,.105,.30),shirt,c,torso)
    head=empty("Head turn",(0,0,.58),c,torso)
    ico("Head",(0,-.012,.125),(.105,.105,.14),skin,c,head)
    ico("Hair",(0,.015,.205),(.112,.105,.078),trim,c,head)
    ico("Nose",(0,-.116,.122),(.032,.039,.042),skin,c,head)
    for sign in (-1,1):
        ico("Eye",(sign*.038,-.105,.15),(.014,.009,.015),dark,c,head)
        thigh=box("Thigh",(sign*.085,-.17,.42),(.13,.37,.13),dark,c,.045,root)
        box("Shin",(sign*.085,-.33,.23),(.105,.105,.36),dark,c,.025,root)
        box("Shoe",(sign*.085,-.39,.055),(.12,.24,.09),trim,c,.025,root)
    arms=[]
    for sign in (-1,1):
        shoulder=empty("Shoulder",(sign*.155,0,.43),c,torso)
        ico("Sleeve",(0,0,-.07),(.070,.070,.12),shirt,c,shoulder)
        elbow=empty("Elbow",(0,0,-.18),c,shoulder)
        ico("Forearm",(0,0,-.09),(.049,.050,.13),skin,c,elbow)
        ico("Hand",(0,0,-.20),(.048,.035,.065),skin,c,elbow)
        arms.append((sign,shoulder,elbow))
    phase=index*.74
    for f in range(1,1158,8):
        t=(f-1)/30
        active=max(0,min(1,(t-(10+index%4*.7))/1.2))
        wave=math.sin(t*math.pi*2*1.65+phase)
        if role=="skeptic":
            torso.rotation_euler=(.04+.17*active,.03*wave,0)
            head.rotation_euler=(.08*active,0,.32*(1-active)+.08*wave)
        elif role=="imitator":
            torso.rotation_euler=(.11*active*wave,.18*active*wave,0)
            head.rotation_euler=(0,.09*wave,.13*wave)
        else:
            torso.rotation_euler=(.09*active*abs(wave),0,.04*wave)
            head.rotation_euler=(.12*active*wave,0,.12*wave)
        torso.keyframe_insert(data_path="rotation_euler",frame=f)
        head.keyframe_insert(data_path="rotation_euler",frame=f)
        for sign,shoulder,elbow in arms:
            if role=="imitator":
                shoulder.rotation_euler=(-.35-active*(.7+.50*wave),sign*-.5*active,0)
                elbow.rotation_euler=(-.5,0,0)
            else:
                shoulder.rotation_euler=(-.25-active*1.00,sign*active*(.32+.15*wave),0)
                elbow.rotation_euler=(-.45-active*.25,0,0)
            shoulder.keyframe_insert(data_path="rotation_euler",frame=f)
            elbow.keyframe_insert(data_path="rotation_euler",frame=f)
    return root

# Front row has distinct reactions. The rear rows use staggered timing.
for row in range(3):
    for j in range(3):
        idx=row*3+j
        seated_person(("Skeptic","Enthusiast","Imitator")[j] if row==0 else "Audience %d"%idx,
            ((j-1)*.80,-3.0-row*.91,-.15),math.pi,idx,
            ("skeptic","enthusiast","imitator")[j],people)

# Slow, continuous movement in the pleated curtain.
for ob in stage.objects:
    if ob.name.startswith("Curtain fold"):
        y=ob.location.y
        for f in range(1,1158,30):
            ob.location.y=y+.013*math.sin(f/30*.7+ob.location.x*2)
            ob.keyframe_insert(data_path="location",frame=f)

# Mid-2000s desktop computer, desk and two students.
box("Room floor",(18,0,-.09),(6,5,.16),floor,computer)
box("Room back wall",(18,-2.1,1.4),(6,.14,2.8),wall,computer)
box("Room side wall",(15.1,0,1.4),(.14,4.4,2.8),wall,computer)
box("Desk",(18,0,.76),(1.65,.85,.09),wood,computer,.025)
for x in (17.32,18.68):
    for y in (-.32,.32):
        box("Desk leg",(x,y,.37),(.07,.07,.74),trim,computer)
box("CRT housing",(18,-.16,1.14),(.56,.43,.52),cream,computer,.045)
box("CRT bezel",(18,.063,1.15),(.53,.055,.47),cream,computer,.018)
box("CRT screen",(18,.094,1.16),(.44,.018,.35),display,computer,.01)
box("Keyboard",(18,.28,.826),(.55,.18,.042),cream,computer,.012)
for j in range(3):
    box("Key row",(18,.22+j*.048,.851),(.47,.014,.008),trim,computer)
mouse=box("Mouse",(18.43,.28,.837),(.10,.15,.06),cream,computer,.018)
box("Computer poster",(16.5,-2.01,1.6),(.58,.035,.76),seat,computer,.012)
box("Computer poster",(19.5,-2.01,1.7),(.62,.035,.82),cream,computer,.012)
seated_person("Student",(17.55,.78,0),0,1,"enthusiast",computer)
seated_person("Friend",(18.25,1.03,0),-.20,2,"imitator",computer)
for x,y in ((17.55,.78),(18.25,1.03)):
    box("Student chair",(x,y,.41),(.46,.45,.10),seat,computer,.025)
    box("Student chair back",(x,y+.20,.64),(.46,.09,.47),seat,computer,.025)
box("Mouse click light",(18.43,.28,.876),(.035,.045,.01),accent,computer)
for f,z in ((1,.837),(round(25.5*30)+1,.825),(round(25.7*30)+1,.837)):
    mouse.location.z=z
    mouse.keyframe_insert(data_path="location",frame=f)

def video_instance(name,loc,scale,c,parent=None,turn=0):
    ob=empty(name,loc,c,parent)
    ob.empty_display_size=.08
    ob.instance_type="COLLECTION"
    ob.instance_collection=asset
    ob.scale=(scale,)*3
    ob.rotation_euler.z=turn
    return ob
video_instance("Performance on CRT",(18,.109,1.002),.17,computer,turn=math.pi)

# Video windows occupy different depths. Each moves on its own path.
box("Digital backdrop",(36,2.8,1.5),(13,.12,6),space,digital)
for i in range(9):
    x=36+(i%3-1)*1.35
    y=(i//3)*.68
    z=1.12+(i//3-1)*.30
    win=empty("Video window %02d"%i,(x,y,z),digital)
    box("Window rim",(0,0,0),(1.03,.06,1.15),accent,digital,.025,win)
    box("Window screen",(0,-.039,0),(.95,.025,1.06),space,digital,.015,win)
    video_instance("Shared performance",(0,-.065,-.50),.55,digital,win)
    for f in range(1,1158,24):
        win.location.x=x+.10*math.sin(f/30*1.4+i)
        win.location.z=z+.07*math.cos(f/30*1.2+i)
        win.keyframe_insert(data_path="location",frame=f)

def area(name,loc,target,color,power,size):
    data=bpy.data.lights.new(name,"AREA")
    data.energy=power
    data.color=color
    data.shape="DISK"
    data.size=size
    ob=bpy.data.objects.new(name,data)
    lights.objects.link(ob)
    ob.location=loc
    ob.rotation_euler=(V(target)-ob.location).to_track_quat("-Z","Y").to_euler()
    return ob
area("Warm stage key",(-2,-3,4.8),(0,0,1.2),(1,.73,.48),650,3)
area("Cool audience fill",(1,-5,3.7),(0,-2,.7),(.56,.74,1),360,4)
area("Stage rim",(1,1.6,3.8),(0,0,1.2),(1,.8,.5),420,2)
area("Computer soft light",(18,-1,3.2),(18,.2,1),(.85,.90,1),350,3)
area("Monitor glow",(18,.17,1.3),(18,.9,1.2),(.45,.73,1),18,.45)
area("Digital fill",(36,-3,4),(36,0,1),(.45,.72,1),480,4)
for i,x in enumerate((-1.7,1.7)):
    data=bpy.data.lights.new("Moving spot","SPOT")
    data.energy=360
    data.color=(1,.70,.40) if i==0 else (.52,.72,1)
    data.spot_size=math.radians(45)
    data.spot_blend=.65
    ob=bpy.data.objects.new("Moving spot",data)
    lights.objects.link(ob)
    ob.location=(x,1.0,3.6)
    target=empty("Spot aim",(x*.4,0,1),lights)
    con=ob.constraints.new("TRACK_TO")
    con.target=target
    con.track_axis="TRACK_NEGATIVE_Z"
    con.up_axis="UP_Y"
    for f in range(1,1158,30):
        target.location=(x*.6*math.sin(f/30*.8+i),.25*math.cos(f/30*.5),.9)
        target.keyframe_insert(data_path="location",frame=f)

fps=PLAN["fps"]
end=round(PLAN["duration"]*fps)
s.render.fps=fps
s.frame_start=1
s.frame_end=end
s.render.engine="BLENDER_EEVEE"
s.render.resolution_x=1080
s.render.resolution_y=1920
s.render.resolution_percentage=100
s.view_settings.view_transform="AgX"
s.world.color=(.12,.12,.12)
s.render.image_settings.file_format="PNG"
s.render.filepath="//frames/frame_"

# Reusable action strips keep the performer in the same location throughout.
rig.animation_data_create()
rig.animation_data.action=None
track=rig.animation_data.nla_tracks.new()
track.name="Performance | edit shot plan to retime"
for a in PLAN["actions"]:
    start=round(a["at"]*fps)+1
    stop=round(a["end"]*fps)+1
    action=bpy.data.actions["Dance | "+a["clip"]]
    strip=track.strips.new(a["clip"],start,action)
    length=action.frame_range[1]-action.frame_range[0]+1
    strip.repeat=(stop-start)/length
    strip.extrapolation="NOTHING"
    strip.blend_type="REPLACE"

views={
 "full":((1.35,-3.30,1.48),(0,0,.91),45),
 "side":((2.45,-2.70,1.40),(0,0,.94),48),
 "face":((.72,-1.45,1.67),(0,0,1.63),62),
 "wide":((2.1,-4.15,1.65),(0,0,.90),40),
 "feet":((1.05,-1.85,.60),(0,0,.28),58),
 "medium":((1.1,-2.30,1.50),(0,0,1.30),48),
 "audience":((1.75,-4.25,1.45),(0,-1.0,.93),40),
 "rear":((2.2,-7.5,1.80),(0,0,.90),38),
 "low":((1.0,-3.25,.67),(0,0,.95),45),
 "over":((19.05,2.0,1.60),(18,0,1.10),48),
 "click":((18.85,1.08,1.30),(18.43,.28,.84),60),
 "friends":((19.25,1.90,1.48),(17.9,.65,1.15),47),
 "digital":((34.7,-2.65,1.35),(36,0,1.12),44),
 "digital_wide":((37.8,-3.2,1.55),(36,.55,1.15),40)}
for i,shot in enumerate(PLAN["shots"]):
    start=round(shot["at"]*fps)+1
    stop=round(PLAN["shots"][i+1]["at"]*fps) if i+1<len(PLAN["shots"]) else end
    loc,target,lens=views[shot["view"]]
    cam=bpy.data.objects.new("Shot %02d | %s"%(i+1,shot["view"]),bpy.data.cameras.new("Lens %02d"%i))
    cameras.objects.link(cam)
    cam.data.lens=lens
    cam.data.clip_start=.03
    for f,u in ((start,0),(max(start+1,stop),1)):
        shift=(0 if shot["set"]=="stage" else 18 if shot["set"]=="computer" else 36)
        p=V(loc)
        q=V(target)
        if shot["set"]=="stage": p.x+=shift; q.x+=shift
        if shot["move"]=="push":
            p=p+(q-p)*(.075*u)
        else:
            p.x+=.24*(u-.5)
        cam.location=p
        cam.rotation_euler=(q-p).to_track_quat("-Z","Y").to_euler()
        cam.keyframe_insert(data_path="location",frame=f)
        cam.keyframe_insert(data_path="rotation_euler",frame=f)
    marker=s.timeline_markers.new("Shot %02d"%(i+1),frame=start)
    marker.camera=cam
    if shot.get("label"):
        # Camera-local lettering sits within the near plane of this shot.
        frame=cam.data.view_frame(scene=s)
        width=max(v.x for v in frame)-min(v.x for v in frame)
        height=max(v.y for v in frame)-min(v.y for v in frame)
        curve=bpy.data.curves.new("Title","FONT")
        curve.body=shot["label"]
        curve.align_x="CENTER"
        curve.size=width*(.040 if i==0 else .065)
        ob=bpy.data.objects.new("Title | "+shot["label"],curve)
        labels.objects.link(ob)
        ob.parent=cam
        ob.location=(0,height*.37,-1)
        ob.data.materials.append(white)
        for f,hidden in ((1,True),(start,False),(stop+1,True)):
            ob.hide_render=hidden
            ob.hide_viewport=hidden
            ob.keyframe_insert(data_path="hide_render",frame=f)
            ob.keyframe_insert(data_path="hide_viewport",frame=f)

s.camera=bpy.data.objects["Shot 01 | full"]
editor=s.sequence_editor_create()
editor.strips.new_sound(name="Approved narration",filepath=str(OUT/"narration.wav"),channel=1,frame_start=1)
editor.strips.new_sound(name="Original backing and effects",filepath=str(OUT/"music.wav"),channel=2,frame_start=1)
s.frame_set(1)
s["shot_plan"]="production/dance_foundation/shots.json"
s["archive_status"]="Stylized ending. No rights-cleared archival clip supplied."
s["scene_control"]="Camera markers, animated camera transforms, NLA actions, moving lights, audience and window controls"
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"dance_scene_template.blend"))
bpy.ops.file.make_paths_relative()
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"dance_scene_template.blend"))

import os
if os.environ.get("DANCE_PREVIEWS")=="1":
    s.render.engine="BLENDER_WORKBENCH"
    s.display.shading.light="STUDIO"
    s.display.shading.studio_light="paint.sl"
    s.display.shading.color_type="MATERIAL"
    s.display.shading.show_shadows=True
    s.view_settings.view_transform="Standard"
    s.render.resolution_x=360
    s.render.resolution_y=640
    preview=OUT/"shots"
    preview.mkdir(exist_ok=True)
    for i,shot in enumerate(PLAN["shots"]):
        stop=PLAN["shots"][i+1]["at"] if i+1<len(PLAN["shots"]) else PLAN["duration"]
        s.frame_set(round((shot["at"]+min(.35,(stop-shot["at"])/2))*fps)+1)
        s.render.filepath=str(preview/("shot_%02d.png"%i))
        bpy.ops.render.render(write_still=True)
print("DANCE_SCENE_READY",OUT,flush=True)
