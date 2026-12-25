# Trinity Killer | Would You Survive?

The supported scene construction is `examples/trinity_killer_short.json`, executed through the repository's existing AI-to-3D Translation Engine.

## Engine integration

The existing registry already contained `library.spawn_stylized_character`, but the Middle Layer and Blender Output Layer did not execute it. This branch now wires that registered capability into both layers:

- `engine/middle.py` translates `type: "stylized_character"` into the registered capability.
- `engine/output_blender.py` calls `engine/stylized_library.py` and preserves the shared 19-bone rig.
- The Middle Layer verifies that each generated stylized character has exactly 19 bones.

No existing rig bones are added, removed, or renamed.

## Build through the existing engine CLI

Run from the repository root in PowerShell. Create the approval record first, then build. The CLI verifies the approval record before execution.

Approve:

```powershell
python -m engine.cli approve `
  --construction examples/trinity_killer_short.json `
  --approved-by "Brook" `
  --output build_output/trinity_killer_short.approval.json
```

Build:

```powershell
python -m engine.cli build `
  --construction examples/trinity_killer_short.json `
  --approval build_output/trinity_killer_short.approval.json `
  --output-dir build_output/trinity_killer_short
```

The construction requests an editable `.blend` and a review still. The CLI also emits its normal verification report and diagnostics in the output directory.

## Current scope and review limits

The construction uses parametric set geometry, two instances of Arthur from the shared stylized library, a toy-train tableau, and a continuous camera path through the arcade, locked room, foundation, and memory fragments.

The current registry does not expose camera-cut switching, IK, a dedicated first-person hand rig, or MP4 animation rendering. Arthur's room performance is therefore a restrained pose approximation, and the camera travels continuously between set areas. Review the saved Blender scene before treating the animation as final.

Narration and music remain separate editorial assets. Final shot timing must be aligned to the approved recorded narration.
