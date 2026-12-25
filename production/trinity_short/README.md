# Trinity Killer | Would You Survive?

An editable, camera-led Blender short built with the repository's existing faceted low-poly character library.

## What the build creates

- A vertical 9:16 scene, 720 × 1280 at 24 fps, with a 76-second timeline.
- An arcade approach shot with Arthur presenting a small wallet badge.
- A first-person locked-room sequence with the folded pajamas, a circular toy railway, and Arthur seated across from the viewer.
- Arthur's deliberately restrained performance: measured approach, small head turns, train play, a gesture toward the pajamas, and a lingering look toward camera.
- A house-foundation cutaway and three brief, non-graphic childhood-memory fragments, including the mother silhouette falling out of frame and the father scene turning away.
- Eighteen camera cuts, saved as timeline markers.
- An editable `.blend` project, a shot manifest, optional shot-preview images, and a scene validation report.

## Character and rig constraints

The build calls `engine/stylized_library.py` directly. Scene construction is split into ordered, small scripts under `parts/` so each stage can be inspected independently. Arthur, Scott, and YoungArthur use the existing 19-bone armature interface. No bones are added, removed, or renamed. Only pajama sleeves, forearms, and hands are visible in selected first-person shots; the rest of the child mesh stays hidden so the present-day story never switches to a third-person child protagonist.

The character look stays within the established faceted style. Arthur's performance is intentionally quiet: the unsettling quality comes from his calm, almost fatherly manner in a room the viewer cannot leave, not from exaggerated villain acting.

## Build on Windows

Run from the repository root in PowerShell:

```powershell
.\production\trinity_short\run.ps1
```

To use a non-default Blender 5.1 installation:

```powershell
.\production\trinity_short\run.ps1 -Blender 'D:\Apps\Blender 5.1\blender.exe'
```

To render one still per camera for review:

```powershell
.\production\trinity_short\run.ps1 -Preview
```

To render a silent H.264 review video after building and validating the scene:

```powershell
.\production\trinity_short\run.ps1 -Render
```

The build output is written to `build_output/trinity_short/`:

- `trinity_short.blend`
- `shot_manifest.json`
- `scene_validation.json`
- `previews/shot_00.png` … `shot_17.png` when `-Preview` is used
- `trinity_short.mp4` when `-Render` is used

## Audio and editorial handoff

No narration or music is fabricated or embedded. Add the approved narration during editorial assembly, then adjust shot timing and holds against the recorded performance. The 76-second scene duration is a staging target, not a claim that the final narration has been locked to picture. Adjust the timing against the final recorded read before rendering the finished short.

## Verification boundary

The source scripts can be syntax-checked without Blender. The scene validator runs inside Blender after the `.blend` is built and checks the existing 19-bone rigs, animation actions, first-person hand components, camera markers, train path, timeline, and vertical render settings. A rendered visual review is still required for facial performance, framing, and deformation quality.
