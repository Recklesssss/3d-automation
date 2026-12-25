# External wardrobe asset intake

This folder is reserved for selected MakeHuman Community garment meshes. Do not bulk-import entire packs.

## First test assets

1. **Men's long-sleeve shirt:** `elvs_male_shirt_untucked_bd1`, from [Shirts 02](https://static.makehumancommunity.org/assets/assetpacks/shirts02.html). CC-BY, author Elvaerwyn. Preserve the author credit in the asset manifest.
2. **Men's trousers:** `toigo_wool_pants`, from [Pants 01](https://static.makehumancommunity.org/assets/assetpacks/pants01.html). CC0.
3. **Men's footwear:** `toigo_ankle_boots_male`, from [Shoes 01](https://static.makehumancommunity.org/assets/assetpacks/shoes01.html). CC0.
4. **Optional CC0 comparison shirt:** `namuhekam_male_polo_shirt`, from [Shirts 01](https://static.makehumancommunity.org/assets/assetpacks/shirts01.html). This is a polo-style comparison, not the long-sleeve target.

Download only the relevant asset packs from their official pages, then extract the individual asset files into this folder. Keep the original `.mhclo`, `.obj`, `.mhmat`, thumbnail, and license/provenance files together. Do not commit an entire pack.

## Fit workflow

The project uses its own adapter in `engine/wardrobe_asset_adapter.py`. It does not require MPFB2 to be installed. MPFB2's ClothesService is a useful technical reference, but its MHCLO fitting maps clothing vertices to a corresponding basemesh topology. Our production body is decimated and archetype-morphed, so the project adapter instead:

- imports the garment OBJ in the source coordinate convention;
- converts MakeHuman Y-up / +Z-forward coordinates to project Z-up / -Y-forward coordinates when requested;
- finds the nearest body triangle with Blender's BVH tree;
- retains the garment's source normal offset within configured bounds, preserving some ease instead of flattening it onto the skin;
- transfers the body's vertex-group weights by barycentric interpolation;
- parents the garment to the existing 19-bone armature and adds an Armature modifier;
- records provenance and fit metrics on the garment object.

Example call from a Blender Python build script:

```python
from engine.wardrobe_asset_adapter import import_and_fit_obj

garment, report = import_and_fit_obj(
    "assets/wardrobe_sources/raw/elvs_male_shirt_untucked_bd1.obj",
    body,
    armature,
    wardrobe_collection,
    object_name="Male_Shirt_External",
    source_axis="makehuman",
    min_offset=0.008,
    max_offset=0.12,
    provenance="Elvaerwyn, MakeHuman Community Shirts 02, CC-BY",
)
print(report)
```

The example filename is illustrative. Use the exact OBJ filename supplied by the downloaded asset.

## Acceptance gate

The adapter is implemented but not yet Blender-runtime-tested. External assets are not wired into the production character generator yet.

For each candidate, inspect front, side, back, and close-up views before acceptance. Check neck/collar placement, wrist coverage, torso ease, underarm and crotch intersections, ankle/foot coverage, polygon density, normals, and deformation at shoulders, elbows, hips, knees, and ankles. Reject a candidate if it only fits the original MakeHuman body but fails on the project's male/female/child profiles. Keep the current fitted-shell fallback unchanged until a candidate passes.
