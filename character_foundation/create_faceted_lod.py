"""Create a non-destructive, faceted low-poly LOD from selected humanoid mesh objects.

Run inside Blender 5.1 with all mesh components of the source character selected.
The original objects and mesh datablocks are preserved; a separate editable LOD
copy is created in CHARACTER_FACETED_LOD.
"""

import json
import bpy

# Approximate starting budget: about half the visual detail of the supplied reference.
# The reference is an image, not a mesh, so this is a tunable first-pass target.
TARGET_TOTAL_FACES = 1200
LOD_COLLECTION_NAME = "CHARACTER_FACETED_LOD"


def evaluated_face_count(obj):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated_obj = obj.evaluated_get(depsgraph)
    evaluated_mesh = evaluated_obj.to_mesh()
    try:
        return len(evaluated_mesh.polygons)
    finally:
        evaluated_obj.to_mesh_clear()


def get_or_create_collection(name):
    collection = bpy.data.collections.get(name)
    if collection is None:
        collection = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(collection)
    return collection


def move_decimate_before_armature(obj, decimate):
    """Keep reduction before skin deformation so the duplicate remains riggable."""
    for _ in range(len(obj.modifiers) + 1):
        armature_indices = [
            i for i, modifier in enumerate(obj.modifiers)
            if modifier.type == "ARMATURE"
        ]
        if not armature_indices:
            return
        decimate_index = list(obj.modifiers).index(decimate)
        if decimate_index < min(armature_indices):
            return

        bpy.context.view_layer.objects.active = obj
        with bpy.context.temp_override(
            object=obj,
            active_object=obj,
            selected_objects=[obj],
            selected_editable_objects=[obj],
        ):
            result = bpy.ops.object.modifier_move_up(modifier=decimate.name)
        if "FINISHED" not in result:
            raise RuntimeError(
                f"Could not move {decimate.name} before the armature modifier "
                f"on {obj.name}."
            )


def main():
    sources = [
        obj for obj in bpy.context.selected_objects
        if obj.type == "MESH"
    ]
    if not sources:
        raise RuntimeError(
            "Select the humanoid source mesh object(s) before running this script."
        )

    if not isinstance(TARGET_TOTAL_FACES, int) or TARGET_TOTAL_FACES < 100:
        raise ValueError("TARGET_TOTAL_FACES must be an integer of at least 100.")

    collection = get_or_create_collection(LOD_COLLECTION_NAME)
    original_selection = list(bpy.context.selected_objects)
    original_active = bpy.context.view_layer.objects.active

    source_face_counts = {obj: evaluated_face_count(obj) for obj in sources}
    total_source_faces = sum(source_face_counts.values())
    reduction_ratio = min(1.0, TARGET_TOTAL_FACES / max(total_source_faces, 1))
    duplicates = {}

    # Duplicate all selected meshes first so parent links can be remapped safely.
    for source in sources:
        duplicate = source.copy()
        duplicate.data = source.data.copy()
        duplicate.name = f"{source.name}_FACETED_LOD"
        duplicate.data.name = f"{source.data.name}_FACETED_LOD"
        collection.objects.link(duplicate)
        duplicates[source] = duplicate

    # Preserve world transforms and connect duplicated child meshes to duplicated
    # parents when those parents are part of the selected character meshes.
    for source, duplicate in duplicates.items():
        world_matrix = source.matrix_world.copy()
        duplicate.parent = duplicates.get(source.parent, source.parent)
        duplicate.matrix_world = world_matrix

        decimate = duplicate.modifiers.new(
            name="Faceted LOD | target ~1200 faces",
            type="DECIMATE",
        )
        decimate.decimate_type = "COLLAPSE"
        decimate.ratio = reduction_ratio
        decimate.use_collapse_triangulate = True
        move_decimate_before_armature(duplicate, decimate)

        # Flat faces expose the larger polygon planes. The viewport wire overlay
        # makes the topology easy to inspect without changing the render mesh.
        for polygon in duplicate.data.polygons:
            polygon.use_smooth = False
        duplicate.show_wire = True
        duplicate.show_all_edges = True

        duplicate["asset_role"] = "faceted_low_poly_character_lod"
        duplicate["source_object"] = source.name
        duplicate["target_total_faces"] = TARGET_TOTAL_FACES
        duplicate["applied_decimate_ratio"] = reduction_ratio
        duplicate["reduction_method"] = "live_decimate_collapse_triangulated"
        source["preserved_original_for"] = duplicate.name

    # Hide originals rather than deleting or modifying them. They can be restored
    # at any time by unhiding the source objects.
    for source in sources:
        source.hide_set(True)
        source.hide_render = True

    bpy.ops.object.select_all(action="DESELECT")
    for duplicate in duplicates.values():
        duplicate.hide_set(False)
        duplicate.hide_render = False
        duplicate.select_set(True)

    first_duplicate = next(iter(duplicates.values()))
    bpy.context.view_layer.objects.active = first_duplicate
    bpy.context.view_layer.update()

    report = []
    for source, duplicate in duplicates.items():
        before = source_face_counts[source]
        after = evaluated_face_count(duplicate)
        achieved = (after / before) if before else None
        duplicate["source_evaluated_faces"] = before
        duplicate["lod_evaluated_faces"] = after
        duplicate["achieved_face_ratio"] = achieved
        report.append({
            "source": source.name,
            "lod_object": duplicate.name,
            "source_evaluated_faces": before,
            "lod_evaluated_faces": after,
            "target_total_faces": TARGET_TOTAL_FACES,
            "applied_decimate_ratio": reduction_ratio,
            "achieved_face_ratio": achieved,
        })

    achieved_total_faces = sum(item["lod_evaluated_faces"] for item in report)
    bpy.context.scene["character_visual_style"] = (
        "faceted low-poly; flat shaded; visible polygon edges"
    )
    bpy.context.scene["character_lod_target_faces"] = TARGET_TOTAL_FACES
    bpy.context.scene["character_lod_actual_faces"] = achieved_total_faces
    bpy.context.scene["character_lod_report"] = json.dumps(report, indent=2)

    print("FACETED_CHARACTER_LOD_RESULT")
    print(json.dumps(report, indent=2))
    print(
        f"Original meshes preserved. Target: {TARGET_TOTAL_FACES} faces; "
        f"actual: {achieved_total_faces}. Inspect {LOD_COLLECTION_NAME}. "
        "Adjust TARGET_TOTAL_FACES to tune density."
    )

    # Restore active source selection context only if no duplicates were created.
    # The generated LOD duplicates intentionally remain selected for inspection.
    if not duplicates:
        for obj in original_selection:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = original_active


main()
