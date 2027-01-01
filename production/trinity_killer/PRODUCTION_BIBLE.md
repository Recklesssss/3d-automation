# TRINITY KILLER — Production Bible

Cinematic stylized low-poly 3D short. Blockier angular character
design (our `character_factory`), controlled and unsettling, never
cartoonish. Script: 8 scenes, exact VO in `shot_plan.py`.
This bible is the research + judgment layer Bruk asked for: what
makes this specific video work, and how every choice is executed.

**Deliverable shape:** one `.blend`, one timeline, 27 shots,
**74.6 s at 30 fps**, vertical **1080×1920** primary (Shorts /
Reels / TikTok), `--horizontal` rebuilds at 1920×1080 with the
same shots. Render the timeline and the edit cuts itself
(camera-bound markers).

---

## 1. Research the script is built on

### 1.1 Who Arthur Mitchell actually is (why the script works)
Arthur Mitchell is terrifying because he is *ordinary*: church
deacon, schoolteacher, devoted family man, volunteer with the
homebuilding charity **Four Walls**. His cycle re-enacts his
family's deaths in order, over ~30 years, as self-punishment —
he leaves ashes of his sister at the scenes:

1. **The boy** = Arthur himself at 10: cowboy pajamas, toy train,
   buried in cement at a build site. **First in the cycle.**
2. **The woman** = his sister **Vera** (bathtub).
3. **The mother** = **Marsha** (a fall from height).
4. **The father** = **Henry** (hammer).

The script's order — boy → woman → mother → father — is the true
cycle order, and scene 8 must therefore read as *roles being
cast*, not new characters arriving. Execution rule: each family
member is introduced by a **symbol, never a depiction** —
bathtub + mirror (woman), tall bright window (mother), hammer
resting untouched on a table (father). Nothing graphic, nothing
explained; viewers who know, know; viewers who don't feel the
wrongness anyway. Arthur's ordinariness is a costume/blocking
rule: glasses, neat short hair, cardigan, polite distance, calm
hands. If he ever looks like a villain, the scene is broken.

### 1.2 Format research (Zack-D-style short-form data)
- Median reference video: ~82 words / 31 s ≈ **2.76 words/s**;
  first sentence names the subject; **a new view every ~3 s**;
  camera effectively never stops; no subscribe ask; music sits
  ~19 LU under the voice; 35–50 s performs best, longer works
  when every scene is a pattern interrupt.
- Our VO is **158 words**. At a slightly slower, more unsettling
  **2.6 wps** that is 58 s of speech; with deliberate holds the
  plan lands at **74.6 s** — longer than the median, justified
  because this is a story with 8 pattern interrupts, not a fact
  video. Cutting words would break the script; rushing delivery
  would break the tone. Holds are where dread lives.
- Hook: shot 1 is an ECU face in darkness with the line "You
  have been marked" inside 2.3 s — subject + threat + second
  person, before any title card. No intro, no logo.
- Loop: final fade to black + one train click in darkness loops
  straight into scene 1's darkness. Post it loop-clean (no end
  card) and replays read as intentional.
- Captions: burn in word-by-word captions (most viewing is
  muted); highlight only *marked*, *Arthur*, *plaything*.
  Keep captions in the lower-middle safe zone, never over faces.

### 1.3 YouTube safety
Fictional stylized animation; no gore, no depiction of harm to a
child (danger is implied by narration + cement POV only), no
instructions, no real-person likeness. Title/thumbnail must not
show a child in distress. Expect an age-restriction risk anyway
(serial-killer subject); the mitigation is exactly this tasteful
symbol approach — do not "improve" it with graphic inserts.

### 1.4 Blender/render research applied
Eevee (stylized, fast, practicals read well), **AgX** view
transform + Medium High Contrast look, DOF via focus object
(animated empty) at f/1.8–2.8 for close-ups, f/4–5.6 wides;
lenses restricted to **24/35/50/85 mm** for a consistent optical
language; bloom via compositor Glare (4.2+; guarded for 5.1 API
drift); raytracing/shadow settings set defensively. Local lights
only — **no sun** — because all 8 sets share one scene and must
not light each other.

---

## 2. Timing / retention map (second by second)

27 shots, average 2.7 s per view, longest 4.5 s (the held
two-shot, deliberately). Pattern interrupts: dark→colour (4.7 s),
door-close black cut (23.5 s), pajamas hold (29.5 s), train
circle (32.0 s), concrete match cut (50.7 s), family reveal
(65.3 s).

| # | t (s) | dur | scene | lens | shot |
|---|------:|----:|-------|-----:|------|
| 01 | 0.0 | 2.3 | 1 MARK | 85 | ECU face, slow dolly-in |
| 02 | 2.3 | 2.4 | 1 | 85 | ECU eyes, hold; cut on eye move |
| 03 | 4.7 | 2.1 | 2 ARCADE | 24 | Wide establishing, track right |
| 04 | 6.8 | 1.7 | 2 | 35 | Track past machines to boy |
| 05 | 8.6 | 2.1 | 2 | 50 | Medium: man in background, rack focus |
| 06 | 10.7 | 3.7 | 3 APPROACH | 35 | OTS, Arthur approaches |
| 07 | 14.4 | 3.0 | 3 | 85 | Close-up Arthur speaking |
| 08 | 17.4 | 3.8 | 3 | 50 | Low angle boy looks up; gesture to exit |
| 09 | 21.1 | 2.3 | 3 | 24 | Tracking wide to exit door; door closes |
| 10 | 23.5 | 2.2 | 4 LOCKED ROOM | 85 | ECU eyes opening |
| 11 | 25.7 | 1.8 | 4 | 35 | Pull back, room revealed |
| 12 | 27.5 | 1.9 | 4 | 50 | Locked door; light slit |
| 13 | 29.5 | 2.5 | 4 | 50 | Cowboy pajamas folded; hold |
| 14 | 32.0 | 2.5 | 5 TOY TRAIN | 35 | Low tracking, train circles |
| 15 | 34.5 | 2.6 | 5 | 50 | Reveal Arthur; boy FG soft |
| 16 | 37.1 | 2.7 | 5 | 85 | Boy reaction close-up |
| 17 | 39.8 | 3.7 | 6 PLAYING HOUSE | 50 | Slow dolly-in on Arthur |
| 18 | 43.5 | 2.7 | 6 | 85 | Hands arrange objects |
| 19 | 46.2 | 4.5 | 6 | 35 | Symmetrical two-shot; hold |
| 20 | 50.7 | 2.5 | 7 FOUNDATION | 24 | Wide construction site |
| 21 | 53.2 | 2.6 | 7 | 35 | Crane down to foundation |
| 22 | 55.8 | 3.5 | 7 | 50 | Low POV cement rises; hold |
| 23 | 59.3 | 1.8 | 8 FAMILY | 50 | The woman (bathtub/mirror) |
| 24 | 61.1 | 1.8 | 8 | 50 | The mother (tall window) |
| 25 | 62.9 | 2.3 | 8 | 50 | The father (hammer resting) |
| 26 | 65.3 | 2.7 | 8 | 35 | Staged blocking revealed |
| 27 | 68.0 | 3.9 | 8 | 24 | Dolly-out, boy small; fade to black |

Full per-shot blocking/lighting/transition/SFX: `shot_plan.SHOTS`
(single source of truth; the builder and tests read it too).

**VO direction:** calm, close-mic, second person, slower than
instinct says; pause *before* "Arthur" (shot 15) and before
"plaything" (shot 27). Record at 2.6 wps against the timeline;
if a take runs long, steal from holds, never from shot count.

---

## 3. Characters (continuity is a spec dict)

Same dict = same character in every set (`shot_plan.CHARACTERS`).
Spawned with the real character_factory steps 01–11; posing is
pose-bone rotation only — **hand/finger geometry untouched**.

- **Boy, 10** — arcade clothes (hoodie/shorts) scenes 1–4;
  **cowboy pajamas** (pale blue, brown trim) from scene 5: he has
  been made to change, and the audience must notice without a
  line of dialogue. Expression neutral → sad.
- **Arthur, 52** — glasses, neat short greying hair, cardigan,
  ordinary. Never costumed, never looming; camera treats him
  like a teacher until scene 6's symmetry makes him wrong.
- **Woman 24 / Mother 38 / Father 42** — composed, still,
  introduced by symbol props (above).
- **Arcade BG cast ×6** — varied ages/colours, low detail,
  playing at cabinets; ordinariness is the point.

**Animation rules (global):** breathing (chest, ±0.5–0.9°),
head turns, eye-line via head pitch/yaw, posture. No lip-sync
(VO is narration, mouths stay composed), no exaggerated
expressions, no idle bouncing. Walk = armature translation at
constant speed with linear keys (stylized glide reads fine at
these shot lengths; add bob only if a still looks wrong).

## 4. Environments & props (all procedural, in builder)

Void (S1) · arcade ×2 (11 cabinets, emissive screens + marquee,
flicker keyframes, exit door/sign; S3 colder) · locked room
(bed, locked door + light slit, chair, folded pajamas) ·
table room ×2 (table, chairs, circular track + animated train,
warm practical; S6 adds toy house, photo frame, toy figures) ·
foundation (slab, formwork, rebar, stud frame, gravel, mixer,
rising wet-cement plane) · family room (sofa, rug, photos, floor
lamp, bathtub+mirror, tall window, side table + hammer).

**Lighting grammar:** every set key/fill/rim + practicals;
colour story: darkness → saturated arcade → cold exit → cold
room → warm island → warm/cold contrast → desaturated daylight
→ too-even family warmth. Light *evolves*; never one setup.

## 5. Sound design map (under VO, music ~19 LU below voice)

Room tone + low pulse (S1) → arcade ambience slam (S2) →
ambience muffles, game-over jingle, door latch, dead cut (S3) →
silence, breath, bed creak, house hum (S4) → rhythmic toy-train
clicks as metronome (S5–6, slowing) → wind, gravel, wet cement,
muffled silence (S7) → clock tick that stops, one note, final
train click in darkness (S8). One music bed, minor, sparse
piano/strings; duck under every VO line; no stingers.

## 6. Title / thumbnail / publishing

- Titles (test 3): "You Have Been Marked" · "He Makes You Play
  His Childhood" · "The Trinity Killer's Ritual". First is the
  hook line; avoid "Dexter" in title for IP/search hygiene —
  put it in description/tags only if at all.
- Thumbnail: Arthur's calm face half-lit + toy train circle,
  3 words max ("HE PLANNED THIS"). No child-in-danger imagery.
- Description: one-line premise, fictional/stylized disclaimer,
  chapters not needed at 72 s. Pin a comment asking which scene
  unsettled them (comment velocity > likes here).
- Post vertical first; horizontal is a second upload, not a
  crop. Captions burned in + SRT uploaded.

## 7. Render settings (set by builder)

Eevee, 1080×1920 (or 1920×1080), 30 fps, AgX, DOF on,
compositor glare/bloom, PNG sequence to `frames/frame_####`.
Gate first: `--stills` renders ONE still per scene (8 stills,
mid-shot frames 35/173/476/799/1074/1453/1634/1999) — all 8
must pass before committing to 2,238 frames. Camera distances
are derived from `shot_plan.FRAMING` (subject height + fill of
frame height, vertical sensor fit: frame height = d·24/lens);
f-stop ≥ 4 everywhere, focus on the subject target (eyes for
ECU/CU).

## 8. Risks / honest limits

- **First Blender check (2027-01-01 screenshot):** smooth
  shading + outfit read well; armature bone display spiked
  through the character and camera frustums cluttered the
  viewport — fixed by hiding rigs/empties/cameras/lights in
  viewport + render (meshes only). Stand pose gained a slight
  elbow bend + relaxed wrists, hood mass reduced, jacket
  opening widened low so shorts read connected.
- **First rendered stills (2027-01-01, still_0001/0172):**
  rendering worked; framing/pose did not. (1) S1 ECU camera
  0.62 m at 85 mm framed 0.175 m tall — face cropped, DOF
  blurred everything, 900 W overhead spot blew nose/forehead
  white, hair sheen/specular washed brows grey. Fixed:
  derived distances (ECU now ~2.1 m, full face+hair+shoulders,
  fill 0.72), f/5.6 ECU + focus on eyes, key 240 W moved
  out/side, matte hair material. (2) Arcade wide ~7.5 m made
  people ~18% of frame height between empty floor/ceiling,
  flat backs, dim box machines. Fixed: all 27 shots audited
  for vertical framing (fill bands per shot size in
  `shot_plan.FRAMING`), arcade 3/4 along the row at ~3.1 m,
  boy profile shot, bigger emissive screens/marquees/side
  strips, per-cabinet coloured practicals, neon/floor strips,
  foreground change machine. (3) HAND SPIKES: loft cap-centre
  vertices had empty skin weights, so caps stayed in A-pose
  rest position while posed hands moved — fixed in
  `character_factory/weights.py` (cap weights + nearest-
  neighbour fill safeguard; cuff/wrist/ankle rings rigid to
  their own segment; hand shape untouched). Gate is now 8
  stills, one per scene. Still to verify on Bruk's rebuild:
  all 8 stills, sitting/gesture poses, light energies, glare.
- Walk glide, no lip-sync, pajama pattern is colour/trim only
  (factory has no textures yet), expressions are construction-
  time presets. All acceptable for v1; none block the story.
- 21 character spawns at medium/low detail: build may take a
  few minutes; render is Eevee-fast. Raise heroes to
  `detail_level: high` in `shot_plan.py` only after stills pass.
- Age-restriction risk (subject matter) — mitigated by tasteful
  symbols; do not add graphic detail in revisions.


## Update 2027-01-01 (Bruk stills round 2)

- Walk cycle: procedural gait (thigh/knee/ankle/arm swing, hip
  sway, 2x bob), stride matched to translation speed
  (stride = speed x cycle_time, step = stride/2) on every
  translating move; no more floating/glide.
- Cloth holes fixed: sleeve stations share skin fractions/weights,
  radius = skin + ease at every station (cuff floored), shoulder
  caps overlap torso+sleeve, clavicle sticks removed.
- Face softened: flush matte nostrils, philtrum + eyelid-crease
  detail removed, hair grooves subtler.
- Arcade screens: emission lowered, per-cabinet game content,
  colored side art. Foundation: Arthur silhouette at edge,
  dusk sky bands, grey noise concrete, rebar grid, props
  (wheelbarrow, mixer, planks, cones).
- Script rewritten (SCRIPT.md): 158 words, 74.6 s, 2238 frames,
  hook verbatim, boy-first = Arthur reveal, loopable ending.
  Gate remains: 8 scene stills before full render. Note final
  frames rendered before this round (~150) are from the old
  timing/look and should be re-rendered, not resumed.

## Update 2027-01-01 (Bruk frames 0632/0597)

- Knee skin holes STILL on both knees (frame_0632) despite knee
  ease: pants and skin leg stations differed in fractions and
  weights (pants .82/.94/knee/.10 unsubdivided, .75/.25 above,
  .25/.75 below; skin .76/.92/1.0 subdivided, thigh 1.0 at .92,
  .4/.6 at shin-start), so surfaces sheared under flexion and
  the sparse pants chord cut the bend corner. Fix: shared
  `leg_stations()` in wardrobe.py -- skin and pants lofted from
  identical fractions/weights, dense knee rings (thigh
  .86/.92/.96/1.0, shin 0/.04/.08/.16), pants subdivided like
  skin, KNEE_LEG_EASE 0.014 -> 0.020 plus 8mm forward ring
  offset at the joint (front clearance = ease + offset).
  Bent-knee linear-blend simulation test asserts >= 4mm front
  clearance at 0-60deg flexion.
- Exit shot (frame_0632) was a static wide narrower (~1.9m)
  than the 3.5m walk span, Arthur at the left edge in a black
  void, magenta floor strip dominating. Fix: shot 9 camera
  target tracks the pair toward the door (fill 0.50 -> 0.56),
  exit door dressed (frame trim, push bar, porthole, EXIT
  letter bars, brighter sign), cold exit practicals (path spot,
  sign glow, door rim, fill), floor strips dimmed/thinned.
- Boy fingers splayed stiff in walk (frame_0597): static
  relaxed finger curl (10/14/16/20deg index->pinky) + adduction
  in pose(), pose-bone rotation only, hand shape locked; gait
  still never keys fingers.

## Update 2027-01-01 (walk locked, exit facing)

- **GAIT LOCKED** -- Bruk: "how they walk is perfect now so lock
  it in". Do not change `gait_phase`, stride/cadence, swing
  amplitudes, bob, arm swing or key interpolation without
  Bruk's explicit approval (`GAIT_LOCKED = True` in
  build_scenes.py). Facing/blocking fixes only.
- Backward exit after frame ~660 (shot 9, frames 611-726):
  shot 9 inherited shot 8 facing and turned while translating
  (Arthur 18.5deg, boy 30deg off travel; boy facing.travel dot
  0.865 at shot start). Fix: shot 8/9 boundary facing = facing
  of combined exit travel for both characters, so every
  translating segment keeps dot > 0.9 at start/mid/end
  (AST audit test over all 6 apply_walk segments). Arthur's
  pre-turn Euler keys also made continuous (-360 equivalents)
  so Blender no longer interpolates the long way (+206deg).
