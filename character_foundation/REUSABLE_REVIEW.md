# Reusable foundation review

## Files

The project is `build_output/humanoid_foundation/humanoid_foundation.blend`. The output directory also contains neutral inspection views, close-ups, wire overlays, a grayscale facial preview, and the validation reports.

The body is one connected mesh through the neck, arms, hands, legs and feet. The skull and facial parts remain separate. Facial objects are parented to the skull and have head-relative attachment metadata. INSPECTION contains the cameras.

## Checks

The mesh audit found no non-manifold edges, duplicate vertices or faces, degenerate faces, or nonadjacent self-intersections in the generated meshes. The saved project was reopened and facial parenting and head contacts were checked. See `validation.json`, `proportions.json` and `saved_scene_validation.json`.

A construction-time test changed head width, depth, jaw and cheek shape alongside shoulder width, pelvis width, torso depth and limb lengths. The test passed the same mesh checks and retained head contact for facial parts. This is one tested parameter combination. It does not establish validity across the full parameter ranges.

## Construction controls

`build_reusable.py` contains the default `HEAD_SHAPE`, `BODY_SHAPE` and vertical landmarks. Optional JSON overrides can be passed through `CHARACTER_HEAD_SHAPE` and `CHARACTER_BODY_SHAPE`. Set `CHARACTER_VALIDATE_ONLY=1` to audit a construction without saving a project or rendering.

From the workspace root, build the default project with

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' --background --factory-startup --python-exit-code 1 --python character_foundation/build_reusable.py
```

Set `CHARACTER_OUTPUT` to use another output directory. To verify the saved project, open it in Blender and run `character_foundation/verify_saved.py`.

## Limitations

The base uses a chosen stylized proportion. The reference supplies the artistic language, and the particular hairstyle is omitted. Facial details and the head-to-neck junction use intersecting components. Contact checks do not prove that every transition is visually satisfactory.

The controls operate during construction. Live editing of all proportions and reusable expressions remain future work. A separate provisional rig and deformation review are documented in `FEATURE_AND_RIG_REVIEW.md`. Visual approval is pending, particularly for the eye margins, nose, pelvis transition and foot profiles.
