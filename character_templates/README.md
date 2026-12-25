# Reusable character templates

These are the three editable starting templates for the shared MakeHuman-derived character system:

- `adult_male.json`
- `child.json`
- `adult_female.json`

Each template selects an archetype profile, hair pattern, and independent material colors. The builder applies the profile's body-width, depth, head, limb, and footwear proportions to the source mesh before mapping the preserved 19-bone reference rig. The body, shirt, trousers, shoes, and fitted skull-cap are separate rig-bound components.

The clothing patterns are currently fitted surface shells derived from the actual base-body polygons. They inherit the base vertex weights, use the same 0.06 faceting target, and remain independently editable. The current hat pattern is a skull cap. Brims, collars, sleeves with tailored cuffs, pockets, jacket/dress silhouettes, and accessory patterns are not yet implemented.

The library generator reads these template files and writes editable Blender library projects to `assets/library`:

```powershell
blender --background --factory-startup --python engine/stylized_library.py
```

Review all three outputs in Blender before approving the templates for production use. The build must still be checked for garment fit, intersections, and deformation at shoulders, elbows, hips, knees, ankles, and neck.
