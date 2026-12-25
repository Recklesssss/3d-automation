# ---------------------------------------------------------------------------
# Cinematography: each cut is a camera assigned to a timeline marker.
# ---------------------------------------------------------------------------
scene = bpy.context.scene
shots = [
    (0.0,  "Arcade | across the room",       (0,-5.0,1.18),   (0,.55,1.25), 38),
    (3.8,  "Arcade | he approaches",         (0,-3.0,1.12),   (0,-.10,1.30), 45),
    (5.8,  "Arcade | the badge",             (.0,-2.05,1.34), (.25,-.35,1.27), 62),
    (8.3,  "Arcade | toward the exit",       (2.65,-2.80,1.28), (4.35,.12,1.22), 42, (4.05,-1.65,1.25)),
    (10.5, "Room | waking up",               (15,-3.05,.95),  (15,.25,.86), 37),
    (14.0, "Room | the pajamas",             (16.15,-1.20,.90),(16.78,.72,.73), 58),
    (17.0, "Room | train and Arthur",        (15,-3.00,1.08), (15,.90,1.05), 39),
    (22.5, "Room | Arthur playing",          (14.45,-1.75,1.38),(15,1.02,1.52), 54),
    (28.2, "Room | calling you Arthur",      (15.05,-1.38,1.45),(15,1.02,1.56), 62),
    (35.5, "Room | the invitation",          (15.65,-1.40,1.18),(15,1.06,1.10), 48),
    (43.5, "Room | playing house",           (15,-3.00,1.02), (15,1.10,1.12), 40),
    (49.5, "Room | the pleasant face",       (15,-1.05,1.55), (15,1.00,1.61), 65),
    (54.0, "Foundation | beneath the house", (30,-5.2,3.6),   (30,0,.55), 37),
    (59.2, "Memory | the bathtub",           (42,-2.9,3.2),   (42,-.1,.62), 42),
    (62.0, "Memory | the stairwell",         (52,-4.3,2.8),   (52,.25,1.55), 43),
    (65.0, "Memory | the father",            (62,-3.5,1.55),  (62,.55,1.15), 45),
    (68.0, "Room | back to the train",       (15,-3.00,.98),  (15,.18,.62), 45),
    (71.8, "Room | you are his plaything",   (15,-1.00,1.50), (15,1.02,1.58), 65),
]
for item in shots:
    camera(*item)
scene.camera = bpy.data.objects.get(shots[0][1])

# Lighting: one soft key per set, restrained fill, and no horror-gimmick lighting.
def area_light(name, loc, target, energy, size, color, target_col):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.shape = "DISK"
    data.size = size
    data.color = color
    obj = bpy.data.objects.new(name, data)
    target_col.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = (V(target)-obj.location).to_track_quat("-Z", "Y").to_euler()
    return obj

area_light("Arcade | ceiling wash", (0,1,4.8), (0,0,0), 430, 5.0, (0.70,.82,1.0), light_col)
area_light("Room | soft ceiling light", (15,.4,3.1), (15,.2,.8), 300, 3.2, (1.0,.82,.62), light_col)
area_light("Foundation | overcast", (30,-2,5), (30,0,0), 520, 5.5, (.82,.86,1.0), light_col)
area_light("Memory | narrow overhead", (52,0,4.5), (52,0,0), 180, 2.2, (.70,.78,.85), light_col)

# Render settings match the vertical Shorts pipeline already used in this repository.
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.studio_light = "paint.sl"
scene.display.shading.color_type = "MATERIAL"
scene.display.shading.show_shadows = True
scene.display.shading.show_cavity = True
scene.display.shading.cavity_type = "BOTH"
scene.display.shading.curvature_ridge_factor = 1.15
scene.display.shading.curvature_valley_factor = 1.0
scene.display.shading.background_type = "WORLD"
scene.world.color = (.035,.045,.055)
scene.view_settings.view_transform = "Standard"
scene.render.fps = FPS
scene.frame_start = 1
scene.frame_end = END
scene.render.resolution_x = 720
scene.render.resolution_y = 1280
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.filepath = str(OUT / "frames" / "frame_")
scene.render.use_file_extension = True
scene["production"] = "Would You Survive? | Trinity Killer"
scene["visual_style"] = "Existing faceted low-poly stylized character library"
scene["viewer_perspective"] = "First-person cameras in the arcade and locked room"
scene["rig_constraint"] = "Existing 19-bone rig preserved"
scene["duration_seconds"] = DURATION
scene["fps"] = FPS
scene["shot_count"] = len(shots)

# Save an editable project; audio is deliberately not fabricated or attached.
scene.frame_set(1)
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "VIEW_3D":
            area.spaces.active.region_3d.view_perspective = "CAMERA"
            area.spaces.active.overlay.show_overlays = False
            area.spaces.active.shading.color_type = "MATERIAL"
project_path = OUT / "trinity_short.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(project_path))
bpy.ops.file.make_paths_relative()
bpy.ops.wm.save_as_mainfile(filepath=str(project_path))

manifest = {
    "title": "Trinity Killer | Would You Survive?",
    "duration_seconds": DURATION,
    "fps": FPS,
    "resolution": [720, 1280],
    "characters": ["Arthur", "Scott (first-person hands only)", "YoungArthur"],
    "rig_bones": 19,
    "shots": [{"time_seconds": s[0], "camera": s[1]} for s in shots],
    "audio": "Not included; add the approved narration during final assembly.",
}
(OUT / "shot_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

if os.environ.get("TRINITY_PREVIEW") == "1":
    preview_dir = OUT / "previews"
    preview_dir.mkdir(exist_ok=True)
    scene.render.resolution_percentage = 45
    for i, item in enumerate(shots):
        scene.frame_set(frame(item[0] + .25))
        scene.render.filepath = str(preview_dir / f"shot_{i:02d}.png")
        bpy.ops.render.render(write_still=True)

print(f"TRINITY_SCENE_READY: {project_path}", flush=True)
