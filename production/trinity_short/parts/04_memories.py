def create_foundation():
    x = 30.0
    cube("House foundation slab", (x, 0, -.12), (5.0, 4.3, .24), M["concrete"], foundation_col)
    for px, py in ((-2.42, 0), (2.42, 0), (0, -2.05), (0, 2.05)):
        size = ( .18, 4.15, .42) if px else (4.95, .18, .42)
        cube("Raised foundation edge", (x+px, py, .12), size, M["concrete"], foundation_col)
    for px, py in ((-1.7,-1.1),(1.7,-1.1),(-1.7,1.1),(1.7,1.1)):
        cube("House starter post", (x+px, py, 1.18), (.16,.16,2.15), M["wood"], foundation_col)
    for py in (-1.1, 1.1):
        cube("House starter beam", (x, py, 2.20), (3.55,.16,.18), M["wood"], foundation_col)
    cube("Construction dirt", (x, 0, -.28), (6.6, 5.8, .12), M["room_floor"], foundation_col)
    # A narrow dark cutaway beneath the front edge lets the camera read the space
    # under the foundation without showing a body or a graphic burial.
    cube("Foundation underside cutaway", (x, -2.19, -.15), (1.20, .035, .22),
         M["memory_dark"], foundation_col)


def silhouette(name, loc, scale, target, female=False):
    """Simple dark faceted human silhouette for brief, non-graphic memory images."""
    parent = bpy.data.objects.new(name, None)
    target.objects.link(parent)
    parts = [
        ico(name+" head", (0,0,1.52), (.16,.15,.19), M["memory_dark"], target),
        cylinder(name+" torso", (0,0,1.04), .19 if female else .22,
                 .66, M["memory_dark"], target),
    ]
    for sign in (-1,1):
        parts.append(cylinder(name+" arm", (sign*.25,0,1.04), .065,
                              .58, M["memory_dark"], target, rotation=(0,math.pi/2,sign*.20)))
        parts.append(cylinder(name+" leg", (sign*.10,0,.38), .075,
                              .76, M["memory_dark"], target))
    for p in parts:
        p.parent = parent
    parent.location = loc
    parent.scale = scale
    return parent


def create_memories():
    # 1) Bathtub: keep the image oblique and fragmentary rather than graphic.
    x = 42.0
    bath_col = collection("Memory 1 | bathtub", memory_col)
    cube("Bathroom floor", (x,0,-.10), (5,4,.20), M["memory_wall"], bath_col)
    cube("Bathroom wall", (x,1.92,1.5), (5,.12,3), M["memory_wall"], bath_col)
    cube("Bathtub outer shell", (x,-.10,.42), (2.55,1.32,.80), M["porcelain"], bath_col, .16)
    cube("Bathtub interior", (x,-.10,.73), (2.20,1.02,.11), M["water"], bath_col, .10)
    ico("Bathtub shadow | head", (x-.48,-.20,.91), (.15,.15,.16), M["memory_dark"], bath_col)
    cube("Bathtub shadow | shoulder", (x-.24,-.20,.88), (.72,.30,.12), M["memory_dark"], bath_col, .06)
    cube("Bath tile light", (x,1.82,1.8), (2.6,.025,.04), M["porcelain"], bath_col)
    # 2) Stairwell: a figure is glimpsed at the landing; the cut arrives before impact.
    sx = 52.0
    stair_col = collection("Memory 2 | stairwell", memory_col)
    cube("Stairwell floor", (sx,0,-.10), (5,5,.20), M["memory_wall"], stair_col)
    cube("Stairwell rear wall", (sx,2.3,1.9), (5,.14,3.8), M["room_wall_alt"], stair_col)
    for i in range(7):
        cube(f"Stair step {i+1}", (sx-1.40+i*.39, .92-i*.28, .15+i*.245),
             (.42,1.15,.18), M["wood_light"], stair_col, .015)
    for i in range(5):
        cylinder(f"Stair baluster {i+1}", (sx-.95+i*.46,.30-i*.28,.70+i*.245),
                 .025, .75, M["wood"], stair_col)
    mother = silhouette("Mother shadow", (sx+.52,-.02,1.43), (1,1,1), stair_col, female=True)
    mother.rotation_euler.y = math.radians(12)
    mother.keyframe_insert(data_path="location", frame=frame(62.0))
    mother.location = (sx+.78,-.02,.80)
    mother.keyframe_insert(data_path="location", frame=frame(62.75))
    mother.location = (sx+.78,-.02,.80)
    mother.keyframe_insert(data_path="location", frame=frame(64.0))
    # 3) Father: young Arthur and a seated shadow in a dark room, then a chair turned aside.
    fx = 62.0
    father_col = collection("Memory 3 | father", memory_col)
    cube("Father room floor", (fx,0,-.10), (5,4,.20), M["memory_wall"], father_col)
    cube("Father room rear wall", (fx,1.9,1.5), (5,.12,3), M["memory_dark"], father_col)
    chair = cube("Father chair seat", (fx+.70,.65,.66), (.85,.72,.14), M["wood"], father_col)
    cube("Father chair back", (fx+.70,1.00,1.15), (.85,.12,.95), M["wood"], father_col)
    father = silhouette("Father shadow", (fx+.70,.60,.72), (1,1,1), father_col)
    chair.keyframe_insert(data_path="rotation_euler", frame=frame(63.6))
    chair.rotation_euler.y = math.radians(-9)
    chair.keyframe_insert(data_path="rotation_euler", frame=frame(64.5))


def camera(seconds, name, loc, target, lens=42, move_to=None, collection_ref=camera_col):
    data = bpy.data.cameras.new(name)
    cam = bpy.data.objects.new(name, data)
    collection_ref.objects.link(cam)
    cam.location = loc
    cam.rotation_euler = (V(target)-cam.location).to_track_quat("-Z", "Y").to_euler()
    data.lens = lens
    data.clip_start = .03
    marker = bpy.context.scene.timeline_markers.new(name, frame=frame(seconds))
    marker.camera = cam
    if move_to:
        cam.location = loc
        cam.keyframe_insert(data_path="location", frame=frame(seconds))
        cam.location = move_to
        cam.keyframe_insert(data_path="location", frame=frame(seconds+2.0))
        linearize_action(cam)
    return cam
