# Parametric Character Factory

MakeHuman's **idea**, rebuilt on our own terms.

## Why not just use MakeHuman?

MakeHuman is rigid in exactly the way that hurts automation: the
proportions live inside a base mesh plus morph targets. You can move
a slider, but you cannot ask *"how wide is this character's waist in
metres, and which formula produced it?"* — and without that answer,
wardrobe can only be faked by copying body faces and pushing them
outward.

This factory inverts that:

1. **`measurements.py`** — every dimension is a named field produced
   by a visible formula from `gender / age_years / muscle / weight /
   height_m`. No mesh, no morphs, no hidden numbers.
2. **`plan.py`** — the build is an explicit ordered plan, 13 steps,
   each declaring dependencies/inputs/outputs. `validate_plan()`
   proves nothing is skipped or out of order.
3. **`wardrobe.py` + `cloth.py`** — every garment dimension is
   `body measurement + named ease allowance`, and garment bodies
   are reusable CLOTH made the artist way (v12, Sebastian Lague
   RPG E06): select skin faces, Shift+D/P duplicate-separate,
   Alt+S fatten along normals, smooth vertices, flatten
   hem/waist/neck/cuff rings, extrude rim inward to bridge to
   the body, local ease at armpit/shoulder/front/back/crotch,
   inherited weights with retargeted brim weights (hip 1.0,
   leg 0.25), covered body shrunk by shape key and masked.
   v13 sews each layer into ONE continuous mesh: armhole/
   leghole cut in the torso/pelvis cloth, quad-strip bridge to
   the sleeve/leg ring, seam smoothed, weights blended
   chest/clavicle -> upper arm across the bridge -- no separate
   arm tube stuck through the shirt. No shoulder-yoke lumps,
   no box pockets. If the waist grows,
   the shirt grows, by a formula you can read.
4. **`blender_build.py`** — executes the plan step by step in Blender,
   printing `STEP nn <id>` as it goes. Stylized-realism style **by
   construction** (lofted elliptical rings, density by
   `detail_level`, smooth-by-angle shading) — no decimation.

**Honest status: v9.1 — deferred-rig crash fix (Blender 5.1 step-02 KeyError), board proportions.**
v1–v7 built on Bruk's machine; each screenshot studied against a
reference (`REFERENCE.md` G1–G56) before the next build. Bruk
approved the hands/fingers (locked, unchanged) and v5's face
(kept); v6 hair is one continuous loft. Bruk then said "the top
and pants are not it" — v7 rebuilds clothing as the board's
layered outfits: `top_style` tee (short sleeves, integrated crew
collar, hip hem, optional `tucked`) / jacket_tee / hoodie /
cardigan (open front panels + lapel/front band over an inner tee,
measured layer offset, cuff/hood), `bottom_style` jeans
(waistband, belt + buckle when tucked, fly, pocket arcs, tapered
legs, cuff) / shorts / skirt (A-line, `skirt_length`
knee/midi/long), and sneakers (contrasting sole, toe cap, ankle
collar). Colours: `top`/`inner_top`/`bottom`/`belt`/`shoes`/
`sole`/`trim` (legacy `shirt`/`pants` still map). Also fixed:
skin patch poking through the back of the hair, floating choker
collar + skin ring, flared skirt hem. Bruk approved that base and
asked to increase poly/details from the reference — v8 adds
`detail_level` (low/medium/high; examples high, default medium):
denser lofts (32-side torso/head/hair at high), smooth-by-angle
shading, hair strand grooves, face micro-detail (nostrils, iris
ring/pupil/highlight, eyelid crease), clothing stitch/seams/
zipper/buttons/belt loops/rivets/drawstrings, shoe laces/eyelets,
and a step-12 poly-count report. v9: the v8 screenshot exposed a
module-level crash that meant v8 never built (old .blend opened) —
fixed with an AST regression test; shading is now plain smooth +
Smooth-by-Angle (no WeightedNormal). Also: inner tee hem at belt
line above the jacket hem, opening curves in at the waist, collar
ends tucked to the panel, belt/stitch only when visible, pocket
stitch flush on the ellipse, rolled jacket sleeves, straight-leg
jeans, chunky sneakers, `proportion_style` stylized (6.8 heads,
examples) vs realistic (7.5), bigger quiff/fringe, angular face.
Hand shape locked; nails skipped deliberately. Shape-key expressions,
pose-space garment validation, more variants and animation remain
Phases 2–4 — see `PLAN.md`.

## The measurement model (summary)

| Input | Range | Effect |
|---|---|---|
| `gender` | 0.0 female … 1.0 male | shoulder/chest vs hip balance, derived height |
| `age_years` | 2 … 90 | height (if not given), head-unit ratio, leg proportion |
| `height_m` | 0.75 … 2.20, optional | overall scale; derived from age/gender if absent |
| `muscle` | 0 … 1 | chest, shoulders, limb radii |
| `weight` | 0 … 1 | waist, hips, torso depth, limb radii |
| `overrides` | 0.70 … 1.40 | `head_scale`, `shoulder_scale`, `hip_scale`, `arm_length_scale`, `leg_length_scale` |
| `colors` | hex strings | `skin`, `top`, `inner_top`, `bottom`, `belt`, `shoes`, `sole`, `trim`, `hair`, `eyes`, `eye_white`, `lips`, `glasses`, `cap` (legacy `shirt`/`pants` map to `top`/`bottom`) |
| `hair_style` | `swept`/`short`/`ponytail`/`bun`/`bald` | continuous hair loft (v6) |
| `facial_hair` | `none`/`moustache`/`beard`/`goatee` | jaw-following facial hair (v4) |
| `accessory` | `none`/`glasses`/`cap` | modular accessory (v4) |
| `expression` | `neutral`/`smile`/`angry`/`sad`/`surprised` | brow/eyelid/mouth preset (v4) |
| `top_style` | `tee`/`jacket_tee`/`hoodie`/`cardigan` | layered top outfit (v7) |
| `bottom_style` | `jeans`/`shorts`/`skirt` | bottom outfit (v7) |
| `tucked` | true/false | tee ends inside waistband, belt shows (v7) |
| `skirt_length` | `knee`/`midi`/`long` | skirt hem (v7) |
| `detail_level` | `low`/`medium`/`high` | poly density + micro-detail (v8; default medium, examples high) |
| `proportion_style` | `realistic`/`stylized` | 7.5 vs 6.8 adult head units (v9; examples stylized) |
| `outer_sleeve` | `full`/`rolled` | jacket/hoodie sleeve to wrist or rolled below elbow (v9) |

Proportions use the classical **head-unit system**: height ÷ head
height is ~5.0 at age 4, ~5.75 at 7, ~7.5 for an adult — so a child
is *not* a scaled-down adult (bigger head, shorter legs). Landmarks
(ankle/knee/hip/waist/chest/shoulder/neck/chin/crown), torso
widths/depths, limb lengths/radii and A-pose joint positions
(arms 35° below horizontal) are all explicit fields on
`Measurements`. Full formulas and reasoning are commented in
`measurements.py`; every build also writes them to
`measurements.json` so you can audit any character after the fact.

## The build plan (13 steps, in order)

`01_measure → 02_body → 03_head_face → 04_hands_feet → 05_rig →
06_skin_weights → 07_top → 08_bottom → 09_shoes → 10_hair →
11_materials → 12_validate → 13_save`

Wardrobe steps depend on `01_measure`, **not** on the body mesh —
that is the whole point. Step 12 validates built height against
measured height and proves garment clearance > 0 from the specs
before anything is saved.

## Try it — Windows / VS Code (PowerShell)

Open your repo folder in VS Code, open the integrated terminal
(`` Ctrl+` ``), then:

```powershell
# 1. Get this branch (or update it if you already have it)
git fetch origin
git checkout jeff/parametric-character-factory
git pull

# 2. Run the pure-Python tests (no Blender needed)
python -m unittest discover -s tests -v

# 3. Build a character headless in Blender
blender --background --factory-startup --python character_factory/blender_build.py -- --spec character_factory/example_spec.json --out build_output/hero

# 4. Open the result in Blender GUI to inspect
blender build_output/hero/character.blend
```

To inspect the shirt and pants alone next to the character, add
`--inspect-garments`: unrigged copies of everything the top step
built appear at x=+1.2m (`INSPECT_Top_*`, collection
`INSPECT_Top_Garments`) and the bottom garments at x=-1.2m
(`INSPECT_Bottom_*`), same height, materials and Solidify kept.
The shirt/hoodie and pants copies are one-piece sewn meshes
(`INSPECT_Top_Tee`, `INSPECT_Top_Outer`, `INSPECT_Bottom_Bottom`)
plus small detail (collar, stitch, waistband). Default off — the
normal build is unchanged.

```powershell
& $blender --background --factory-startup --python character_factory/blender_build.py -- --spec character_factory/example_child.json --out build_output/inspect_child --inspect-garments
& $blender build_output/inspect_child/character.blend
```

Try the other examples the same way — they are the board outfits:
`character_factory/example_female.json` (tucked tee, belt, jeans,
ponytail), `character_factory/example_child.json` (red hoodie,
shorts), `character_factory/example_elder.json` (brown jacket,
beard, glasses), `character_factory/example_elder_female.json`
(purple cardigan, long skirt, bun, glasses) — change `--out` too.
Edit `top_style`/`bottom_style`/`tucked`/`hair_style`/
`facial_hair`/`accessory`/`expression` in any spec to mix options.

**If `blender` is not on your PATH**, use the full path instead, e.g.:

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.1\blender.exe" --background --factory-startup --python character_factory/blender_build.py -- --spec character_factory/example_spec.json --out build_output/hero
& "C:\Program Files\Blender Foundation\Blender 5.1\blender.exe" build_output/hero/character.blend
```

(Adjust the version folder to your installed Blender.)

What to inspect in the GUI: Outliner shows `Character` collection
(Torso, Head, arms/legs, Tee, OuterPanel, Bottom, Belt, Shoe, Hair, CharacterRig);
select the rig, switch to Pose Mode, rotate `upper_arm.L` /
`thigh.L` / `head` and watch the outfit follow; check
`build_output/hero/measurements.json` and `build_report.json` for
the exact numbers behind what you're looking at.

## Try it — macOS / Linux

```bash
git fetch origin
git checkout jeff/parametric-character-factory
python3 -m unittest discover -s tests -v
blender --background --factory-startup --python character_factory/blender_build.py -- --spec character_factory/example_spec.json --out build_output/hero
blender build_output/hero/character.blend
```

If Blender isn't on PATH on macOS:
`/Applications/Blender.app/Contents/MacOS/Blender` in place of
`blender`.

## Files

| File | What it is |
|---|---|
| `measurements.py` | The measurement model (pure Python) |
| `plan.py` | The 13-step ordered build plan + validator |
| `wardrobe.py` | Facade re-exporting wardrobe_core/garments/extract (split, <90KB each) |
| `library.py` | Board palettes, material presets, studio lighting plans + panel audit |
| `cloth.py` | Reusable artist cloth pipeline (pure Python) |
| `blender_build.py` | Blender executor for the plan (entry point; garments/shoes/materials/validate/save) |
| `build_parts.py` | Mesh helpers + steps 01–06/10 + mobility builders, re-exported by `blender_build.py` |
| `inspect_garments.py` | Pure `--inspect-garments` naming/offset/modifier logic |
| `presets.py` + `presets/*.json` | Modular preset registry + composition |
| `MODULES.md` | Module socket contract + head params |
| `example_*.json` | Board outfits: adult male/female, child, elder, elder female |
| `../tests/test_character_factory.py` | Pure-Python test suite |
| `PLAN.md` | Phased roadmap, nothing skipped |
| `REFERENCE.md` | Reference study, gap tables G1–G64, verification + purpose checks |

## Modular presets

Characters are data: a preset JSON names modules
(`head/square`, `hair/swept`, `top/jacket_tee`, ...) plus
parameter values. Copy a preset, tweak numbers, done — no
copied code. Presets: `square_jawed_man`, `round_face_woman`,
`elder_man`, `child_hoodie`, `elder_woman`, `wheelchair_man`,
`cane_woman`, `board_man` (Customization Board hero).
Mobility is a module slot too:
`spec["mobility"]` = `none|wheelchair|cane` (seated pose +
wheelchair prop, or cane + slight lean; pose only, gait/hands
locked — see `mobility.py` / `MODULES.md`).

```powershell
& $blender --background --factory-startup --python character_factory/blender_build.py -- --preset square_jawed_man --out build_output/square_jawed_man
& $blender build_output/square_jawed_man/character.blend
```

`--preset X --spec overrides.json` deep-merges the spec file
over the preset (e.g. only `{"expression": "angry",
"head": {"jaw": 1.25}}`). Head shape params `head.jaw/chin/
cheek/brow` are bounded scale factors — see `MODULES.md` for
the contract, bounds, and how to add a character/module.

## Customization Board library (v17)

Every panel of the Low-Poly Character Customization Board
is selectable in the spec / preset modules: `face_type`
square/oval/round/long, `nose_type` x6, `brow_type` x4,
`eye_type` x6, `hair_style` +quiff/curly/wavy/side_part/
slick/long, `facial_hair` +stubble/short_beard/full_beard/
boxed_beard/chinstrap, `accessory` +sunglasses/headphones/
beanie, `expression` +fear/disgust/determined, `body_type`
slim/average/athletic/heavy, `top_style` +open_shirt/
flannel/suit/puffer, `bottom_style` +trousers, `palette`,
`material_preset`, `lighting_preset` warm_key/blue_rim/
dramatic/golden. Build the board hero:

```powershell
& $blender --background --factory-startup --python character_factory/blender_build.py -- --preset board_man --out build_output/board_man
& $blender build_output/board_man/character.blend
```

180cm, blue open shirt (rolled) over white tee, black
trousers, belt, white sneakers, studio key/fill/rim +
camera in the .blend. See MODULES.md / REFERENCE.md v17
for the panel map and honest approximations.

## Board style mode (v18)

`style_mode: "board"` (all character presets) builds the board
look itself, not just its panels: 14-side torso/garment, 12-side
head/hair, 10-side limbs, flat shading, planar head, head 1/7
of height, matte flat colour. `style_mode: "smooth"` (default
for raw specs) keeps the legacy dense smooth-shaded build.
Rebuild `board_man` and compare front/side/back + head close-up
against the board: facets should read as flat planes.


## v23 YouTube procedure

Lague modelling steps written as procedural execution in `YOUTUBE_PROCEDURE.md`; ops in `procedure.py`; board head/torso/limbs routed through them. Hands/gait/cloth/rig untouched.
