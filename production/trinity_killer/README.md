# TRINITY KILLER — production package

8 scenes, 27 shots, 2156 frames, 71.9 s at 30 fps, vertical
1080×1920 (primary; `--horizontal` = 1920×1080). Timing/cameras
live in `shot_plan.py`; `build_scenes.py` builds one `.blend`
with all 8 sets side by side, 27 marker-bound cameras, Eevee +
AgX + DOF + bloom. Read `PRODUCTION_BIBLE.md` for the sound map,
captions, title/thumbnail plan.

All commands: VS Code terminal (PowerShell), repo root.
If `$blender` is empty in a new terminal, re-run the finder first:

```powershell
$blender = (Get-ChildItem "C:\Program Files\Blender Foundation" -Recurse -Filter blender.exe -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1).FullName
$blender
```

## Step 1 — Pull and build WITH proof stills

```powershell
git pull
python -m unittest discover -s tests -v
& $blender --background --factory-startup --python production/trinity_killer/build_scenes.py -- --out build_output/trinity_killer --stills
```

In the output you must see, in order:

1. `RENDER CHECK meshes=... lights_renderable=... cameras_renderable=... active_camera=Cam01 frames=1-2156 resolution=1080x1920 fps=30 film_transparent=False format=PNG/RGB output=//frames/frame_`
2. Eight `STILL scene=N shot=M frame F ...` lines, one per
   scene, writing `stills\still_s1_0035.png` …
   `still_s8_1999.png`
3. `CAMERA CHECK 27 cameras, distances ... f-stop >= 4.0`
4. `BUILD OK`

If any line is missing, stop and send the full terminal output —
do not render the animation yet.

## Step 2 — Check ALL 8 stills (the gate, saves hours)

Open every file in `build_output\trinity_killer\stills\`
(`still_s1_0035.png` … `still_s8_1999.png`, one mid-shot still
per scene). Send all 8 to jeff before the long render. Check:

- **S1 THE MARK** — boy's full face + hair + shoulders in frame,
  sharp (not DOF-blurred), half in darkness, no white hotspot
  on nose/forehead, brows dark. Dark is correct; cropped,
  blurred or blown-out is not.
- **S2 THE ARCADE** — people + machines fill the frame (no tiny
  band between empty floor/ceiling), screens/marquees glowing
  in colour, 3/4 angle with foreground depth, **hands normal —
  no spikes** (the still_0172 hand-spike bug).
- **S3 THE APPROACH** — Arthur close-up sharp, calm, ordinary;
  boy foreground edge, arcade glow behind.
- **S4 THE LOCKED ROOM** — boy sitting up, room revealed, cold
  light, door/pajamas readable.
- **S5 THE TOY TRAIN** — Arthur across the table in warm light,
  boy soft in foreground, train/track on table.
- **S6 PLAYING HOUSE** — symmetrical two-shot, table between
  them, staged objects, boy in pajamas.
- **S7 THE FOUNDATION** — foundation/formwork fills frame,
  desaturated daylight, dark space beneath slab edge.
- **S8 THE FAMILY** — staged family blocking, woman/mother/
  father symbols readable, boy small inside the arrangement.

No still may be a transparent checkerboard, grey, or BW. If any
scene looks wrong, stop — fixing one camera/light and
rebuilding is minutes; re-rendering 2156 frames is not.

## Step 3 — (Optional) Look inside the .blend

```powershell
& $blender build_output/trinity_killer/trinity_killer.blend
```

- Set the viewport to **Material Preview** (the sphere icon,
  third shading mode) — Solid view looks grey/flat, that is
  normal and is not what renders.
- Press `0` on the numpad (View → Cameras → Active Camera) to
  see through the shot camera; scrub the timeline and the
  markers `S1_01`…`S8_27` cut cameras automatically.
- Rigs/empties/cameras/lights are display-hidden on purpose
  (no bone spikes/frustum lines). **Do not re-enable them.**
  Cameras and lights still render — the `RENDER CHECK` line
  proves it. Re-enabling only brings back the clutter.
- Output properties should read: path `//frames/frame_`,
  Media Type **Image**, format **PNG**, Color **RGB**,
  Transparent (Film) **off**. If yours says Video/BW, you opened
  an old build — rebuild (Step 1), don't patch by hand.

## Step 4 — Render the full animation (PNG sequence)

Preferred, command line (no GUI, can't misclick):

```powershell
& $blender --background build_output/trinity_killer/trinity_killer.blend --render-anim
```

Or in the GUI: **Render → Render Animation**, shortcut
`Ctrl+F12`. (`F12` alone renders one frame.)

2156 PNGs land in `build_output\trinity_killer\frames\` as
`frame_0001.png` … `frame_2156.png`. Let it finish; check the
last frame exists before Step 6.

## Step 5 — Voice-over

Record (or generate) the VO exactly as written in `shot_plan.py`
/ the bible sound map — 151 words, ~72 s, calm, music far under
the voice. Save it as:

```
build_output\trinity_killer\vo.wav
```

## Step 6 — Assemble the mp4 with ffmpeg

Check ffmpeg exists: `ffmpeg -version`. If not, install it
(`winget install Gyan.FFmpeg`), reopen the terminal, re-check.

```powershell
ffmpeg -framerate 30 -i build_output\trinity_killer\frames\frame_%04d.png -i build_output\trinity_killer\vo.wav -c:v libx264 -pix_fmt yuv420p -r 30 -c:a aac -b:a 192k -shortest build_output\trinity_killer\trinity_killer.mp4
```

That is: PNG sequence at 30 fps + `vo.wav` → H.264/AAC mp4,
yuv420p (plays everywhere / uploads cleanly). Play
`trinity_killer.mp4` end to end: cuts on narration, train
circles, door closes, cement rises, fade to black + final
train click into darkness (loop point back to frame 1).

## Step 7 — Captions

Make `build_output\trinity_killer\captions.srt` from the VO
text/timing in the bible, then either upload the .srt with the
video (YouTube) or burn it in:

```powershell
ffmpeg -i build_output\trinity_killer\trinity_killer.mp4 -vf "subtitles=build_output/trinity_killer/captions.srt" -c:a copy build_output\trinity_killer\trinity_killer_captioned.mp4
```

(Burned-in captions are the safer default for Shorts/Reels/
TikTok.) Title/thumbnail/publishing checklist: bible §6.

## Troubleshooting: empty / transparent / grey render

Work top to bottom; the first mismatch is the bug.

1. **Old .blend.** The empty-render build is stale. `git pull`,
   rebuild with `--stills` (Step 1), use the new file. Never
   hand-fix the old one.
2. **No `RENDER CHECK` line** in the build output → build did
   not finish; send jeff the terminal output.
3. **Stills are checkerboard** → send jeff the stills + build
   output; do not start the animation render.
4. **Output says Video / BW** in the GUI → old build (see 1).
   Correct is Image / PNG / RGB, Film → Transparent OFF.
5. **Viewport looks grey** → you are in Solid shading. Switch
   to Material Preview; renders use the real lights either way.
6. **S1 still looks dark** → that shot is designed that way
   (face half in darkness). Judge exposure on the arcade still
   (S2), not S1. But S1 must still be sharp, uncropped, with
   dark brows and no white nose/forehead hotspot.
7. **You re-enabled rigs/cameras/lights in the Outliner** →
   close without saving, reopen the .blend. They are hidden on
   purpose and still render (Step 3).
8. **ffmpeg "frame_%04d.png: No such file"** → Step 4 did not
   finish or frames are elsewhere; check
   `build_output\trinity_killer\frames\frame_0001.png` exists.

## Files

- `PRODUCTION_BIBLE.md` — research, retention map, characters,
  sound, captions, title/thumbnail, risks.
- `shot_plan.py` — VO, 27 shots, timing, vertical framing
  (subject/fill per shot), character specs.
  Pure Python: `python production/trinity_killer/shot_plan.py`
  prints the timeline.
- `build_scenes.py` — Blender builder (5.1, defensive API,
  `--stills` proof renders, `RENDER CHECK` asserts).
- `tests/test_trinity_killer.py` — plan/builder validation.
