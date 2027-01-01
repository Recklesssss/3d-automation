# TRINITY KILLER — production package

8 scenes, 27 shots, 1860 frames, 62.0 s at 30 fps (re-fit to
Bruk's actual 60.23 s VO take + 1.77 s tail; VO_TIMING.md), vertical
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

1. `RENDER CHECK meshes=... lights_renderable=... cameras_renderable=... active_camera=Cam01 frames=1-1860 resolution=1080x1920 fps=30 film_transparent=False format=PNG/RGB output=//frames/frame_`
2. Eight `STILL scene=N shot=M frame F ...` lines, one per
   scene, writing `stills\still_s1_0018.png` …
   `still_s8_1721.png`
3. `CAMERA CHECK 27 cameras, distances ... f-stop >= 4.0`
4. `BUILD OK`

If any line is missing, stop and send the full terminal output —
do not render the animation yet.

## Step 2 — Check ALL 8 stills (the gate, saves hours)

Open every file in `build_output\trinity_killer\stills\`
(`still_s1_0018.png` … `still_s8_1721.png`, one mid-shot still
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
rebuilding is minutes; re-rendering 1860 frames is not.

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

## Step 4 — Render: PREVIEW first, then FINAL (speed presets)

Do NOT go straight to the full-quality render. Two presets are
baked into the .blend at build time:

| | `--preview` | `--final` (default) |
|---|---|---|
| Resolution | 50% = 540×960 | 100% = 1080×1920 |
| Eevee samples | 16 | 64 |
| Raytracing / fast GI | off | on |
| Shadow maps | 512 | 1024 |
| Compositor glare (bloom) | off | on |
| DOF | kept, stopped to f/8 | as shot (f/4+) |
| Output folder | `frames_preview\` | `frames\` |

Preview is roughly **4–10× faster** (1/4 the pixels, 1/4 the
samples, no raytracing/glare). Use it to check motion, cuts and
timing end to end; only the final pass needs to look perfect.
Preview frames go to a **separate folder** — they never
overwrite or mix into final frames.

### 4a. Build + render the preview

```powershell
& $blender --background --factory-startup --python production/trinity_killer/build_scenes.py -- --out build_output/trinity_killer_preview --preview
& $blender --background build_output/trinity_killer_preview/trinity_killer.blend --render-anim
```

Build output must show `RENDER PRESET preview resolution=540x960
(50%) samples=16 raytracing=False glare=False ...`. Preview PNGs
land in `build_output\trinity_killer_preview\frames_preview\`.
Assemble a preview mp4 exactly like Step 6, pointing ffmpeg at
`frames_preview\frame_%04d.png`.

Estimate before committing: time the first ~30 frames, then
`total ≈ seconds-per-frame × 1860`. If preview is still slow,
see "Speed checklist" below before blaming the scene.

### 4b. Build + render the final

```powershell
& $blender --background --factory-startup --python production/trinity_killer/build_scenes.py -- --out build_output/trinity_killer --final --stills
& $blender --background build_output/trinity_killer/trinity_killer.blend --render-anim
```

(`--final` is the default; it is written out so the intent is
clear. Or in the GUI: **Render → Render Animation**, `Ctrl+F12`;
`F12` alone renders one frame.) 1860 PNGs land in
`build_output\trinity_killer\frames\` as `frame_0001.png` …
`frame_1860.png`.

### 4c. Resume an interrupted render (do not re-render done frames)

Frames already on disk are finished work — never throw them
away. If the render stopped around frame 150:

1. Check the last complete file in `frames\` (e.g.
   `frame_0150.png`). Delete it only if it is corrupt/partial
   (0 KB or won't open) and resume from that number instead.
2. Resume from the next frame with `-s` (start) and `-e` (end),
   **before** `--render-anim`:

```powershell
& $blender --background build_output/trinity_killer/trinity_killer.blend -s 151 -e 1860 --render-anim
```

Replace `151` with your last-complete-frame + 1. Same trick for
a single test frame: `-f 476` renders only frame 476; a range
check is `-s 460 -e 490 --render-anim`. Note: do not mix
preview (540×960) and final (1080×1920) frames in one ffmpeg
assembly — resume the final sequence with the final .blend.

### Speed checklist

- **GPU:** Eevee renders on the GPU automatically — there is no
  Cycles-style device toggle to set for Eevee. Still check
  Blender **Edit → Preferences → System** and make sure your
  real GPU (not a software/basic display adapter) is listed;
  update its driver if Blender only sees a generic device.
- Close other heavy apps (browser with many tabs, games,
  editors) — they compete for GPU/VRAM.
- Render to an **internal SSD**, not a USB stick/slow HDD;
  1860 PNGs is a lot of small writes.
- Laptop: plug in, set Windows power mode to Best performance,
  and disable sleep for the render duration.
- Persistent Data is already on in both presets (geometry is
  kept between frames); motion blur is off (never part of the
  look).

## Step 5 — Voice-over

The final script is `SCRIPT.md` (same text as `shot_plan.py`
`VOICE_OVER`): **169 words as spoken, 60.23 s actual take** (timing re-fit,
VO_TIMING.md; picture 62.0 s with tail hold/fade), calm and cold, music far under the
voice. For Google AI Studio, paste the **clean block** in
`SCRIPT.md` §1 with the voice-direction prompt in §2. Do not
paste the directed version (§3) blind — its `[pause]` markers
may be read aloud; test the first line first.

Save the take as:

```
build_output\trinity_killer\vo.wav
```

(or send the audio to jeff). Timing has been re-fit to Bruk's actual take (60.23 s):
scene starts come from its silence gaps (VO_TIMING.md), shot
proportions within scenes are preserved, total 62.0 s /
1860 frames. Don't time-stretch the voice. Frame 1 lines up
with the first word: "You have been marked, and you know it."

## Step 6 — Assemble the mp4 with ffmpeg

Check ffmpeg exists: `ffmpeg -version`. If not, install it
(`winget install Gyan.FFmpeg`), reopen the terminal, re-check.

```powershell
ffmpeg -framerate 30 -i build_output\trinity_killer\frames\frame_%04d.png -i build_output\trinity_killer\vo.wav -af "loudnorm=I=-16:TP=-1.5:LRA=11,apad" -t 62 -c:v libx264 -pix_fmt yuv420p -r 30 -c:a aac -b:a 192k build_output\trinity_killer\trinity_killer.mp4
```

That is: PNG sequence at 30 fps + `vo.wav` → H.264/AAC mp4,
yuv420p (plays everywhere / uploads cleanly). `loudnorm`
normalizes the take (mean −25.2 dB — quiet) to −16 LUFS;
`apad` + `-t 62` pads audio with silence through the 1.77 s
tail hold/fade instead of `-shortest` cutting it off. Save
Bruk's take as `build_output\trinity_killer\vo.wav` first. Play
`trinity_killer.mp4` end to end: cuts on narration, train
circles, door closes, cement rises, fade to black + final
train click into darkness (loop point back to frame 1).

## Step 7 — Captions

`production/trinity_killer/captions.srt` is timed to the
actual take (VO_TIMING.md). Copy it to
`build_output\trinity_killer\captions.srt`, then either upload
the .srt with the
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
  `--stills` proof renders, `--preview`/`--final` speed
  presets, `RENDER CHECK` asserts).
- `tests/test_trinity_killer.py` — plan/builder validation.


## Script / voiceover

Final VO is in `SCRIPT.md` (169 words as spoken, hook verbatim:
"You have been marked, and you know it."). Copy-paste block for
Google AI Studio + voice direction are there. If Bruk sends an
audio file instead, save it as `build_output/trinity_killer/vo.wav`
timing is already re-fit to that take (VO_TIMING.md).

## Walk fix (frame_0429)

Bruk: smoothness/idea right, animation wrong (legs crossed,
stiff arms, knee skin hole, glasses offset in profile). Causes:
walk facing angles were sign-flipped vs travel direction
(sideways walk), and gait pose-bone resets decomposed children
against stale parent matrices. Fixed: facing derived from
travel (`facing_deg_for_direction`, east = +90), pre-turns
before exit walks, lateral-axis swing quaternion helpers with
per-bone depsgraph updates, chest counter-yaw/roll + bent
elbows, knee bend ease in pants stations, glasses temple arms
angled out to the ears. Rebuild + preview; check a mid-walk
frame from shot 6 (Arthur approach) before any final render.

## Knee / exit / fingers fix (frames 0632/0597)

Knee holes persisted because pants and skin leg stations had
different fractions/weights; both now loft from shared
`leg_stations()` (identical fractions/weights, dense knee
rings, pants subdivided like skin, knee ease 20mm + 8mm forward
offset). Shot 9 is now a tracking wide to the exit door with
cold exit practicals and a dressed door/sign; floor strips
dimmed. Fingers get a static relaxed curl in pose() (shape
locked). Rebuild preview + stills; check frames ~597 (boy walk,
fingers) and ~632 (exit walk, knees/framing) before final.
