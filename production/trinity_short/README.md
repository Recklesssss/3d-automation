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

## Build through the existing engine CLI

Run these commands from the repository root in PowerShell. The approval record must be created before the build command because the CLI verifies it before execution.

Approve the construction:

```powershell
python -m engine.cli approve `
  --construction examples/trinity_killer_short.json `
  --approved-by "Brook" `
  --output build_output/trinity_killer_short.approval.json
```

Build and verify the scene:

```powershell
python -m engine.cli build `
  --construction examples/trinity_killer_short.json `
  --approval build_output/trinity_killer_short.approval.json `
  --output-dir build_output/trinity_killer_short
```

The CLI writes the editable `.blend`, a verification report, and the requested review still under `build_output/trinity_killer_short/`. The scene uses the registered `library.spawn_stylized_character` capability, now wired through the Middle Layer and Blender Output Layer, and checks the shared character's exact 19-bone rig.

## Audio and editorial handoff

No narration or music is fabricated or embedded. Add the approved narration during editorial assembly, then adjust shot timing and holds against the recorded performance. The 76-second scene duration is a staging target, not a claim that the final narration has been locked to picture. Adjust the timing against the final recorded read before rendering the finished short.

## Verification boundary

The source scripts can be syntax-checked without Blender. The scene validator runs inside Blender after the `.blend` is built and checks the existing 19-bone rigs, animation actions, first-person hand components, camera markers, train path, timeline, and vertical render settings. A rendered visual review is still required for facial performance, framing, and deformation quality.
