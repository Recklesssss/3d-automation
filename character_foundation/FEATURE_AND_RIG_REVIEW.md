# Feature controls and deformation review

## Character construction

The JSON builder selects exactly the features listed in `features`. Available names are eyes, brows, nose, mouth, ears, hair, moustache and goatee. Omitting the list uses the neutral facial base. Hair currently has one cropped geometric construction.

The builder uses flat-shaded geometry throughout. Skin, hair, iris, lip and sclera colors accept sRGB hex values. Brows and facial hair share the hair color. Skin color is independent of facial structure. No ethnicity-specific anatomy or texture is assigned automatically. There are no image textures.

The capability descriptor and JSON schema are in this directory. The command-line interface is available for an AI to call. It has not been integrated into the workspace's existing engine registry.

```powershell
python character_foundation/build_character.py --spec character_foundation/example_character.json --output build_output/my_character
```

The CLI returns one compact JSON line and skips renders by default. Use `--renders` for the full inspection set, `--validate-only` for a mesh audit without saving a project, or `--preview-only` for three color previews. Blender logs are captured and saved on failure. Use `--verbose` to show them.

Partial overrides can be supplied with `--base-spec`. For example, the following patch keeps the base and enables hair.

```json
{"features":{"hair":true},"colors":{"skin":"#D6A17D"}}
```

Pass the patch with `--spec patch.json --base-spec character_foundation/minimal_character.json`. Use `--spec -` to read JSON from stdin. A feature list replaces the selection, while a feature object changes individual switches.

The minimal example selects eyes and nose only. Run the repeatability and CLI tests with `RUN_BLENDER_TESTS=1` and `python -m unittest discover -s character_foundation -p test_build_character.py`. On PowerShell set the environment variable with `$env:RUN_BLENDER_TESTS='1'`.

## Feature inspection

The example color previews are in `build_output/humanoid_feature_review`. The example uses an independent brown skin color with hair, moustache and goatee enabled. The generated meshes passed the individual mesh checks. Visual review still matters for the hairline and facial hair contacts.

## Rig review

The separate `build_output/deformation_review/deformation_review.blend` contains a provisional skeleton and smoothed distance-based weights. It is saved in the rest pose. The folder contains pose renders, joint close-ups and `deformation_report.json`.

Tests covered rest, shoulder raise, elbow flexion, wrist bend, hip flexion, knee flexion, ankle flexion, neck turn and finger curl. Each tested pose had zero nonadjacent body intersection pairs and retained head-to-body contact. Across the tests, the largest edge ratio was about 1.437 and the smallest was about 0.643. These measurements cover the whole body and do not establish local volume preservation.

The shoulder and hip still show angular creasing. Finger curl and wrist bending need further inspection with more poses. The test uses one side for limb poses and does not establish production compatibility, retargeting or animation quality. The review rig has no animation library.
