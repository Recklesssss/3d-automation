
import bpy
import os
import sys
import traceback

# --------------------------------------------------
# Paths and project objects
# --------------------------------------------------

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

PANTS_OBJ = os.path.join(
    ROOT, "assets", "wardrobe_sources", "raw", "Pants.obj"
)

OUTPUT_DIR = os.path.join(
    ROOT, "build_output", "wardrobe_fit_tests"
)

OUTPUT_BLEND = os.path.join(
    OUTPUT_DIR, "clo_pants_fitted_test.blend"
)

os.makedirs(OUTPUT_DIR, exist_ok=True)

BODY_NAME = "AdultMaleBase_BodyBase"
ARMATURE_NAME = "AdultMaleBase"

# CLO export is in centimeters.
SOURCE_SCALE = 0.01

# --------------------------------------------------
# Load adapter
# --------------------------------------------------

sys.path.insert(0, ROOT)

from engine.wardrobe_asset_adapter import fit_wardrobe_mesh

# --------------------------------------------------
# Validate source character
# --------------------------------------------------

body = bpy.data.objects.get(BODY_NAME)
armature = bpy.data.objects.get(ARMATURE_NAME)

if body is None:
    raise RuntimeError(f"Body not found: {BODY_NAME}")

if armature is None:
    raise RuntimeError(f"Armature not found: {ARMATURE_NAME}")

if body.type != "MESH" or armature.type != "ARMATURE":
    raise RuntimeError("Unexpected body or armature object type.")

if len(armature.data.bones) != 19:
    raise RuntimeError(
        f"Expected 19 bones, found {len(armature.data.bones)}"
    )

if not os.path.exists(PANTS_OBJ):
    raise FileNotFoundError(PANTS_OBJ)

# --------------------------------------------------
# Import trousers
# --------------------------------------------------

before = set(bpy.data.objects)

bpy.ops.wm.obj_import(filepath=PANTS_OBJ)

created = [
    obj for obj in bpy.data.objects
    if obj not in before and obj.type == "MESH"
]

if len(created) != 1:
    raise RuntimeError(
        f"Expected one imported pants mesh, found {len(created)}"
    )

pants = created[0]
pants.name = "CLO_Pants_Fitted_Test"

# Preserve the importer's existing axis conversion.
# Apply only the centimeter-to-meter scale.
pants.scale = (
    pants.scale.x * SOURCE_SCALE,
    pants.scale.y * SOURCE_SCALE,
    pants.scale.z * SOURCE_SCALE,
)

bpy.context.view_layer.update()

# --------------------------------------------------
# Isolate test garment in its own collection
# --------------------------------------------------

collection_name = "CLO_WARDROBE_FIT_TEST"

collection = bpy.data.collections.get(collection_name)

if collection is None:
    collection = bpy.data.collections.new(collection_name)
    bpy.context.scene.collection.children.link(collection)

for current_collection in list(pants.users_collection):
    current_collection.objects.unlink(pants)

collection.objects.link(pants)

# --------------------------------------------------
# Fit and bind
# --------------------------------------------------

print("Starting CLO trousers fitting...")
print("Body:", body.name)
print("Armature:", armature.name)
print("Source scale:", SOURCE_SCALE)

fit_wardrobe_mesh(
    pants,
    body,
    armature,
    min_offset=0.006,
    max_offset=0.12,
    preserve_source_ease=True,
    add_armature_modifier=True,
    provenance="CLO Virtual Fashion OBJ, fitting test",
)

bpy.context.view_layer.update()

# --------------------------------------------------
# Save independent test
# --------------------------------------------------

bpy.ops.wm.save_as_mainfile(filepath=OUTPUT_BLEND)

print("CLO TROUSERS FITTING TEST SAVED")
print(OUTPUT_BLEND)
print("Garment vertices:", len(pants.data.vertices))
print("Garment polygons:", len(pants.data.polygons))
print("Vertex groups:", len(pants.vertex_groups))
print("Parent:", pants.parent.name if pants.parent else None)
print(
    "Armature modifiers:",
    sum(mod.type == "ARMATURE" for mod in pants.modifiers)
)
