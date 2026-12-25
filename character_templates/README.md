# Reusable character templates

These are the three editable starting templates for the shared MakeHuman-derived character system:

- `adult_male.json`
- `child.json`
- `adult_female.json`

Each template selects an archetype profile and independent material colors. The builder applies the profile's body-width, depth, head, limb, and footwear proportions to the source mesh before mapping the preserved 19-bone reference rig. The body, shirt, trousers, and shoes are separate rig-bound components. A fitted skull-cap is available only when `hat_style` is set to `skull_cap`; the default is `none`.

The clothing patterns are currently fitted surface shells derived from the actual base-body polygons. They inherit the base vertex weights, use the same 0.06 faceting target, and remain independently editable. The current optional hat pattern is a skull cap. The `hair_style` field is retained for the grooming layer, but hair geometry is not yet added by this MakeHuman-base builder. Brims, collars, tailored garment cuts, pockets, jacket/dress silhouettes, and accessory patterns are not yet implemented.

The library generator reads these template files and writes editable Blender library projects to `assets/library`:

```powershell
blender --background --factory-startup --python engine/stylized_library.py
```

Review all three outputs in Blender before approving the templates for production use. The build must still be checked for garment fit, intersections, and deformation at shoulders, elbows, hips, knees, ankles, and neck.
