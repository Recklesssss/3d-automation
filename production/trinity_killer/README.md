# TRINITY KILLER — production package

8 scenes, 27 shots, 71.9 s, vertical 1080×1920 (primary).
Read `PRODUCTION_BIBLE.md` first; timing/cameras live in
`shot_plan.py`; `build_scenes.py` builds one `.blend` with all
8 sets side by side, 27 marker-bound cameras, animated train /
door / cement / flicker / breathing, Eevee + AgX + DOF + bloom.

## Build (VS Code terminal, repo root)

```powershell
git pull
python -m unittest discover -s tests -v
& $blender --background --factory-startup --python production/trinity_killer/build_scenes.py -- --out build_output/trinity_killer
```

Expect `STEP`-style set logs, then **`BUILD OK`** and
`build_output/trinity_killer/trinity_killer.blend`.
(If `$blender` is empty in a new terminal, re-run the finder
line from the character_factory README first.)
Horizontal version: add `--horizontal` to the build command.

## Check first (before rendering anything long)

```powershell
& $blender build_output/trinity_killer/trinity_killer.blend
```

1. **Scene 1 still** (frame 1, Material Preview): boy's face
   half in darkness, narrow overhead key, rim separating head
   from black. If the face is fully lit or fully black, light
   energies need one adjustment pass — screenshot it.
2. **Arcade still** (frame ~150): cabinets glowing, boy at a
   machine, Arthur ordinary in background, BG cast alive.
3. **No bone spikes / frustum lines:** rigs, empties, cameras
   and lights are hidden in viewport + render (meshes only).
   If you see armature bones, the build is stale — re-pull.
4. Scrub the timeline: markers `S1_01`…`S8_27` cut cameras;
   train circles (S5), door closes (end S3), cement rises (S7),
   fade to black (end S8).

## Render

Preview stills first (fast sanity):

```powershell
& $blender --background build_output/trinity_killer/trinity_killer.blend --render-output build_output/trinity_killer/preview_ --render-frame 1,150,1000,2000
```

Full animation (PNG sequence, then edit/VO/captions in your
editor — sound map is in the bible §5):

```powershell
& $blender --background build_output/trinity_killer/trinity_killer.blend --render-anim
```

Frames land in `build_output/trinity_killer/frames/tk_####.png`.

## Files

- `PRODUCTION_BIBLE.md` — research, retention map, characters,
  sound, title/thumbnail, risks.
- `shot_plan.py` — VO, 27 shots, timing model, character specs.
  Pure Python: `python production/trinity_killer/shot_plan.py`
  prints the timeline.
- `build_scenes.py` — Blender builder (5.1, defensive API).
- `tests/test_trinity_killer.py` — plan/builder validation.
