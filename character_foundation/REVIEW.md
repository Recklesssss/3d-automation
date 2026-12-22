# Child foundation review

## Deliverables

The editable project is in `build_output/child_foundation/child_foundation.blend`. The same directory contains the fixed-view PNG inspections, grayscale tonal previews, wire overlays, `validation.json` and `proportions.json`.

The body is a continuous mesh through the neck, limbs, palms, digits and feet. The head, facial features and hair are separate editable objects. Facial patches extend into their supporting surfaces. Hair locks overlap the scalp and one another to form the layered silhouette.

## Inspection

The primary PNGs use a single neutral material. The `tonal_` previews use grayscale material values to clarify the eyes, brows and hair. The `wire_` images overlay dark edges on the solid surface. Cameras are included in the Blender project under INSPECTION.

The body and individual components were checked for non-manifold edges, boundaries, duplicate vertices and faces, degenerate faces, signed volume and nonadjacent self-intersections. The final automated audit reports zero such defects in the body. Consult the per-object entries in `validation.json` for the other meshes. The cross-object contact list records overlapping surfaces for review. It does not establish whether every overlap is visually desirable.

## Deviations and limitations

- The image provides a single perspective of a clothed character. Hidden anatomy and the rear hairstyle were inferred. The resulting face and hair are interpretations of the reference.
- The skull and pelvis dimensions closely follow the specified targets. Shoulder width is approximately 0.254 at the shoulder landmark. The lower-leg joint distance is approximately 0.173 against the 0.180 target. Foot length is approximately 0.125. See `proportions.json` for the measurements and their methods.
- Hair extends the total height to approximately 1.004. The specification gives a neck height of 0.045 and a neck-base-to-chin landmark difference of 0.030. The construction follows the landmark positions.
- Facial features, the head-to-neck junction and hair use overlapping components. They are editable and require contact review after changes. There is no live facial configuration system or rig.
- The anatomical transitions are procedurally constructed. The eyes, hairline, ear attachment and side profile warrant visual review against the reference. The foundation remains awaiting approval.
- No deformation testing was performed because rigging and animation are outside this phase.

## Rebuild

From the workspace root, run the following with Blender 5.1 installed.

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' --background --factory-startup --python-exit-code 1 --python character_foundation/build.py
```

Set `CHARACTER_OUTPUT` to change the output directory. Rebuilding replaces the generated project and inspection files in that directory.
