# HANNIBAL — production package

HUNTED episode 2. Bruk-approved script (SCRIPT.md, verbatim),
8 scenes / 26 shots, vertical 1080x1920, **proven smooth style**
(`style_mode="smooth"` in every character spec — the Trinity
look; board experiment not used). Gait and hand/finger geometry
locked. Timing ~61 s is a placeholder until the VO take exists.

Files: `SCRIPT.md` (recording copy), `shot_plan.py` (timing,
cameras, framing, character specs — pure Python, tested),
`build_scenes.py` (Blender builder: 8 dining-room sets, one
timeline, 26 marker-bound cameras, warm candle key + cold rim).

## Step 1 — pull + tests (PowerShell, repo root)

```powershell
git pull
python -m unittest discover -s tests
$blender = (Get-ChildItem "C:\Program Files\Blender Foundation" -Recurse -Filter blender.exe -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1).FullName
```

## Step 2 — preview build + stills gate (do this first)

```powershell
& $blender --background --factory-startup --python production/hannibal/build_scenes.py -- --out build_output/hannibal_preview --preview --stills
```

Log must show `CAMERA CHECK 26 cameras`, `RENDER CHECK`,
`BUILD OK`. Check the 8 stills in
`build_output\hannibal_preview\stills\` (one per scene) before
any full render. `--preview` = 540x960, frames in
`frames_preview\`, never mixes with final frames.

## Step 3 — voice-over

Paste SCRIPT.md §1 into Google AI Studio with the §2 direction.
Save/send the take as `vo.wav`. Timing then gets re-fit to the
actual audio (scene starts on first spoken words); do not
time-stretch the voice.

## Step 4 — preview render + assembly check

```powershell
& $blender --background build_output/hannibal_preview/hannibal.blend --render-anim
ffmpeg -framerate 30 -i build_output\hannibal_preview\frames_preview\frame_%04d.png -i build_output\hannibal_preview\vo.wav -af "loudnorm=I=-16:TP=-1.5:LRA=11,apad" -t 61 -c:v libx264 -pix_fmt yuv420p -r 30 -c:a aac -b:a 192k build_output\hannibal_preview\preview.mp4
```

Adjust `-t` to the re-fit total once VO timing lands.

## Step 5 — final render (only after stills + preview pass)

```powershell
& $blender --background --factory-startup --python production/hannibal/build_scenes.py -- --out build_output/hannibal --final --stills
& $blender --background build_output/hannibal/hannibal.blend --render-anim
ffmpeg -framerate 30 -i build_output\hannibal\frames\frame_%04d.png -i build_output\hannibal\vo.wav -af "loudnorm=I=-16:TP=-1.5:LRA=11,apad" -t 61 -c:v libx264 -pix_fmt yuv420p -r 30 -c:a aac -b:a 192k build_output\hannibal\hannibal.mp4
```

If a render stops, resume from the last good frame:
`& $blender --background build_output/hannibal/hannibal.blend -s START -e END --render-anim`
(check/delete a partial last frame first).

## Step 6 — subtitles, SFX, upload

Burned captions 3-5 words/line, bottom 18% + right 15% clear;
highlight DINNER / MOTHER / RUDE / YES. SFX under voice:
candle/room tone, coat fabric, laugh in quiet room, wine pour,
clock tick, knife sharpening (scene 5, the anchor), dome tick,
final pulse. No jump scares, no copyrighted music. Manual
upload by Bruk, schedule 19:00 EAT, category Entertainment,
pinned comment: "Which fictional predator should hunt you
next? 👁"
