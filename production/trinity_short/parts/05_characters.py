# ---------------------------------------------------------------------------
# Build character assets using the repository's established low-poly rig.
# ---------------------------------------------------------------------------
arthur, arthur_col = add_rig(
    "Arthur", "adult_male", "short_bangs",
    (.55,.57,.52), (.12,.13,.15), (.12,.12,.13),
    (.78,.63,.49), (.12,.075,.045), (1.7,.75,0),
)
arthur.scale = (1.06, 1.04, 1.0)
add_trousers(arthur, arthur_col, "Arthur", material("Arthur | dark trousers", (.105,.12,.13)))
# A restrained tie, a folded cuff, and a wallet badge make the false-police approach legible.
tie_mesh = bpy.data.meshes.new("Arthur tie mesh")
tie_mesh.from_pydata(
    [(-.025,-.128,1.39),(.025,-.128,1.39),(.035,-.125,1.20),(0,-.133,1.13),(-.035,-.125,1.20)],
    [], [(0,1,2,3,4)],
)
tie = bpy.data.objects.new("Arthur muted tie", tie_mesh)
arthur_col.objects.link(tie)
tie.data.materials.append(material("Arthur | muted burgundy tie", (.25,.085,.08)))
lib._weight_single(tie, arthur, "chest")
badge = attach_box_to_bone("Arthur wallet badge", (-.255,-.055,.82), (.12,.025,.085),
                           M["lock"], arthur_col, arthur, "hand_R")

# Shape-keyed brows keep Arthur's expression pleasant, then faintly fixed.
brows = bpy.data.objects.get("Arthur_Brows")
if brows:
    brows.shape_key_add(name="Basis")
    key = brows.shape_key_add(name="Arthur restrained brow")
    for vertex in key.data:
        vertex.co.z -= .004
    for sec, value in ((0,.18),(8,.24),(12,.30),(20,.22),(45,.28),(52,.20),(72,.34),(76,.34)):
        key.value = value
        key.keyframe_insert(data_path="value", frame=frame(sec))

# Scott supplies the hidden body and visible first-person hands for the present-day scenes.
scott, scott_col = add_rig(
    "Scott", "child", "short_bangs",
    (.48,.68,.78), (.42,.66,.76), (.28,.32,.34),
    (.80,.66,.52), (.22,.13,.075), (15,-2.5,0),
)
add_pajamas(scott, scott_col, "Scott")

# A small, dark young-Arthur figure is used only in the final childhood memory.
young_arthur, young_col = add_rig(
    "YoungArthur", "child", "short_bangs",
    (.09,.10,.11), (.035,.04,.045), (.035,.04,.045),
    (.19,.17,.15), (.035,.03,.025), (61,-.2,0),
)
# Make the hair and clothing read as a silhouette in the memory shot.
add_pajamas(young_arthur, young_col, "YoungArthur")

# Keep only the viewer's pajama sleeves, forearms and hands visible in POV shots.
# The remaining child mesh is hidden so the camera never becomes a third-person child shot.
pov_parts = {
    f"Scott_Hand_{side}" for side in ("L", "R")
} | {
    f"Scott_Forearm_{side}" for side in ("L", "R")
} | {
    f"Scott_PajamaSleeve_{side}" for side in ("L", "R")
}
for obj in scott_col.objects:
    if obj.type == "ARMATURE":
        continue
    obj.hide_render = obj.name not in pov_parts

# Quiet, low-held hands keep the boy present at the bottom of selected POV frames.
pov_hand_pose = {
    "upper_arm_L":(-24,-12,0), "forearm_L":(-24,0,0), "hand_L":(0,0,-4),
    "upper_arm_R":(-24,12,0), "forearm_R":(-24,0,0), "hand_R":(0,0,4),
}
for sec in (10.5, 14.0, 17.0, 35.5, 43.5, 68.0, 71.8):
    pose(scott, frame(sec), pov_hand_pose)
linearize_action(scott)
