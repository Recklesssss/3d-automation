# Character Factory — Phased Roadmap

Rule of this roadmap (Bruk's rule): **plan by plan, step by step,
nothing jumped over.** Each phase has entry criteria (what must
already be true) and exit criteria (how we know it's done). A phase
does not start until the previous phase's exit criteria pass.

---

## Phase 1 — Measurements + body + rig + wardrobe shells ✅ (this branch)

**Entry:** decision to own the measurement model instead of
MakeHuman's mesh/morphs.

Steps, in order:
1. `measurements.py` — explicit anthropometric model (gender, age,
   muscle, weight, height; head-unit proportions; landmarks, widths,
   depths, radii, A-pose joints; bounded overrides).
2. `plan.py` — 13-step ordered build plan with dependency validation.
3. `wardrobe.py` — shirt/pants/shoes/hair specs as body dims + named
   ease allowances.
4. `blender_build.py` — lofted low-poly body/head/hands/feet, face
   features, 33-bone rig (clavicles, fingers, toes, jaw), vertex
   weights with joint blending, garment lofts, flat-colour materials,
   validation (height + clearance), save `.blend` + JSON reports.
5. Pure-Python tests: monotonicity, child/adult ratios, wardrobe
   ease, plan validity, bounds errors.
6. Example specs: adult male, adult female, child.

**Exit criteria:**
- [ ] `python -m unittest discover -s tests -v` passes.
- [ ] Headless Blender build of all 3 examples prints all 13 steps
      and `BUILD OK`; `build_report.json` shows `height_ok` and
      `clearance_ok` true.
- [ ] Bruk inspects `character.blend` in Blender GUI and approves
      silhouette/proportions (or lists measurement tweaks — which are
      one-line changes in `measurements.py`).
- [ ] Pose smoke test: rotate shoulder/hip/head in Pose Mode;
      garments follow without exploding or detaching.

## Phase 1.5 — v2 reference-driven proportion fix (this iteration)

**Entry:** v1 built on Bruk's machine; screenshot reviewed against
reference (`REFERENCE.md` gap table G1–G12). Bruk's process:
reference → plan → verify plan/what is left → compare with purpose.

Ordered fixes (measurement/formula first, construction second,
wardrobe follows from measurements — nothing jumped over):

1. **Head/neck (G1, G3, G12):** `HEAD_WIDTH_RATIO 0.68 -> 0.76`,
   `HEAD_DEPTH_RATIO 0.82 -> 0.87`; neck radius tied to head height
   (`0.20 x head_height`, blended with height fraction); head loft
   profile with stronger chin/jaw taper; face fractions eyes 0.55,
   mouth 0.18, shorter nose, add ears.
2. **Shoulder slope (G4):** landmark fractions shoulder
   `0.815 -> 0.800`, neck_base `0.835 -> 0.838` (adult drop
   0.038 x height); torso loft gains trapezius slope ring; deltoid
   cap section at shoulder joint; shoulder width fraction
   male `0.270 -> 0.262` (deltoid supplies the rest).
3. **Arm taper + sleeve fit (G5):** radii upper_arm `0.030 -> 0.026`,
   forearm `0.024 -> 0.020` (fractions of height); new measured
   `elbow_radius` (0.76 x upper-arm) and `wrist_radius`
   (0.62 x forearm); arm lofts gain mid/elbow/wrist sections;
   `SLEEVE_EASE 0.010 -> 0.005`; sleeve gets its own elbow radius
   from measurements instead of an average.
4. **Hands (G6):** `HAND_FRACTION 0.105 -> 0.114` of height
   (hand/head-height ≈ 0.86 adult); palm width 0.48 x length,
   thicker fingers.
5. **Torso taper (G7):** waist width fraction male `0.155 -> 0.146`,
   female `0.145 -> 0.134`; `SHIRT_EASE 0.012 -> 0.008`; shirt
   shoulder ring narrows and drops with the shoulder slope instead
   of duplicating the chest ring.
6. **Leg taper (G9):** radii thigh `0.052 -> 0.047`,
   shin/calf `0.034 -> 0.032`; new measured `knee_radius`
   (0.64 x thigh) and `ankle_radius` (0.60 x calf); leg lofts gain
   above-knee/knee/calf-belly/ankle sections; pants knee/calf/ankle
   radii from those measurements; `PANTS_LEG_EASE 0.012 -> 0.007`.
7. **Pants crotch (G8):** `PantsSpec` gains `crotch_z` and shaped
   seat/crotch rings (narrower, shallower); leg lofts start inside
   the pelvis above the hip joint and overlap it, so no centre
   panel hangs between the legs.
8. **Shoes (G10):** `foot_height = 0.62 x z_ankle`;
   `SHOE_HEIGHT_EASE 0.012 -> 0.006`, `SOLE_THICKNESS 0.018 -> 0.012`;
   shoe built as tapered loft (heel collar -> mid -> low toe)
   instead of a uniform box.
9. **Hair (G2):** `HAIR_OFFSET 0.008 -> 0.005`; hairline front
   0.78 of head height; cap generated with angle-dependent edge
   (front high, sides mid, back low) instead of a horizontal ring.
10. **Viewport colour (G11):** step 11 sets material
    `diffuse_color` and object `color` from the same hex, so Solid
    view inspection shows skin/shirt/pants/shoes/hair colours.
11. **Tests:** head w/h range, arm taper ordering
    (upper > elbow, forearm > wrist), leg taper ordering
    (thigh > calf > knee > ankle), sleeve ease bound, hand/head
    ratio, shoulder drop range, chest/waist taper, shoe height
    ratio. Pure-Python tests + py_compile; Blender run is Bruk's.

**Coverage checklist (every gap row has a planned fix):**
- [x] G1 head -> fix 1 · G2 hair -> fix 9 · G3 neck -> fix 1
- [x] G4 shoulders -> fix 2 · G5 arms/sleeves -> fix 3
- [x] G6 hands -> fix 4 · G7 torso/shirt -> fix 5
- [x] G8 crotch block -> fix 7 · G9 legs -> fix 6
- [x] G10 shoes -> fix 8 · G11 grey viewport -> fix 10
- [x] G12 face/ears -> fix 1

**Exit criteria:**
- [ ] Pure-Python tests pass incl. new ratio tests; py_compile clean.
- [ ] Bruk pulls branch, rebuilds, screenshots: head wider/shorter,
      sloped shoulders, tapered arms/legs with visible elbow/knee,
      no crotch block, lower shoes, colours visible in Solid view.
- [ ] `REFERENCE.md` verification + purpose sections completed
      honestly (fixed / partial / left for later phase).

## Phase 1.6 — v3 fixes from Bruk's v2 screenshot (this iteration)

**Entry:** v2 built on Bruk's machine; screenshot reviewed against
reference (`REFERENCE.md` gaps G13–G19). V2 wins kept: colours, head
shape, shoulder slope, arm/leg taper, ears, crotch block gone.

Ordered fixes (measurement/formula first, construction second):

1. **Hands (G13):** `HAND_WIDTH_RATIO 0.48 -> 0.44`,
   `HAND_THICKNESS_RATIO 0.20 -> 0.13` (named constants); palm
   becomes tapered loft (wrist/palm/knuckle), fingers tapered lofts
   with gaps and varied lengths (0.38/0.44/0.42/0.32), angled thumb.
2. **Waist coverage (G14):** pelvis bottom becomes measured fields;
   pants seat/crotch depth factors raised so front depth covers
   pelvis bottom; shirt hem flare (`SHIRT_HEM_FLARE`) outside pants;
   waistband band (`PANTS_WAISTBAND_HEIGHT`); `PANTS_EASE 0.008 ->
   0.006`; step 12 validates hem overlap + front coverage.
3. **Neckline (G15):** `NECKLINE_CLEARANCE 0.018 -> 0.010`; shirt
   gains slope + collar rings (`COLLAR_CLEARANCE/HEIGHT`); torso
   slope ring depth reduced under shirt slope depth.
4. **Shoes/feet (G16):** foot becomes tapered loft inside shoe
   dims; `FOOT_WIDTH_FRACTION 0.055 -> 0.052`,
   `SHOE_WIDTH_EASE 0.008 -> 0.004`/side, sole 4-section taper,
   toe tip closes small.
5. **Elbow bend (G17):** `FOREARM_EXTRA_ANGLE_DEG = 7`; arm segment
   lengths verified reference-correct and unchanged.
6. **Torso curve (G18):** landmarks verified (hip 0.53H, waist
   0.60H) and locked by test, unchanged; shirt gains rib ring.
7. **Hairline (G19):** front 0.78 -> 0.74 of head height.
8. **Tests:** hand ratios, hem/waistband overlap, pants front
   coverage, neckline/collar bounds, shoe ratios (all 3 examples),
   elbow bend, landmark lock, hairline fraction.

**Coverage checklist:**
- [x] G13 hands -> fix 1 · G14 waist gap -> fix 2
- [x] G15 neckline -> fix 3 · G16 shoes -> fix 4
- [x] G17 arms -> fix 5 · G18 torso/legs -> fix 6 · G19 hair -> fix 7

**Exit criteria:**
- [ ] Pure-Python tests pass incl. V3ProportionTests; py_compile clean.
- [ ] Bruk pulls, rebuilds, screenshots: hands proportionate, no
      skin at waist/crotch front, collar closes neckline shelf,
      shoes contain feet with no discs.
- [ ] `REFERENCE.md` v3 verification + purpose sections honest.


## Phase 2 STARTED — v4 head/face/hair reconstruction (this iteration)

**Entry:** Bruk's design board (stylized realism, expressive faces,
modular features) vs v3 close-up ("muppet"). Gaps G20–G27 in
`REFERENCE.md`.

Ordered fixes (reference -> measurements -> construction -> verify):
1. **Face measurements (G26):** landmark fields (eye/brow/nose/
   mouth/cheek/jaw/ear) from head dims + age/gender; expression
   presets (neutral/smile/angry/sad/surprised) as named parameters;
   validated spec enums hair_style/facial_hair/accessory/expression.
2. **Head planes (G20):** superellipse sections, 11 levels
   chin->crown, cheek/jaw measured widths, brow ridge level.
3. **Eyes/brows (G21):** inset eye white + iris (protrusion <=2mm,
   tested <=4mm), eyelid wedge, tapered brow on ridge angled by
   expression.
4. **Nose/mouth/ears (G22–G24):** integrated nose wedge, curved
   lip lofts + mouth line + open interior, shaped ear + inner form.
5. **Hair volume + modular (G25):** swept/short/ponytail/bun/bald
   masses from measured volume; moustache/beard/goatee; glasses/cap.
6. **Shoulder coverage (G27):** sleeve cap overlaps torso slope.
7. **Examples + tests:** male swept/neutral, female ponytail/smile,
   child short/smile, elder beard+glasses+grey; V4FaceTests.

**Coverage checklist:**
- [x] G20 head -> 2 · G21 eyes/brows -> 3 · G22 nose -> 4
- [x] G23 mouth -> 4 · G24 ears -> 4 · G25 hair/modular -> 5
- [x] G26 expressions/spec -> 1 · G27 shoulder -> 6

**Exit criteria (v4 slice):**
- [ ] Pure-Python tests pass incl. V4FaceTests; py_compile clean.
- [ ] Bruk rebuilds + close-up screenshot: no ball eyes/floating
      features, hair reads as volume, no shoulder skin patch.
- [ ] REFERENCE.md v4 verification + purpose honest.

**Phase 2 remaining after v4:** shape-key expressions (blink,
smile, jaw) instead of construction-time only; face identity
sliders (eye spacing, jaw angle, cheek depth as spec overrides);
gaze; teeth/tongue for open mouth; age skin/posture cues.


---

## Phase 2 continued — v5 hair masses + bolder face (this iteration)

**Entry:** Bruk's v4 side/front screenshots vs design board.
Hands/fingers approved by Bruk — LOCKED, untouched. Gaps G28-G35
in `REFERENCE.md`.

Ordered fixes:
1. **Hair masses (G28):** wardrobe mass parameters (fringe
   asymmetry, quiff height/forward, side taper, sideburn, back
   drop) -> overlapping faceted masses top/fringe/sides/back,
   shared sculpted base for swept/short/ponytail/bun.
2. **Face proportions (G29-G33):** bigger almond eyes + iris,
   alert neutral, thick angled brows close to eyes, shorter/wider
   nose with bridge break, wider fuller mouth, wider head/jaw/
   chin, tucked ears. Age/gender adjustments + expressions kept.
3. **Crew neck + hem + shoulder (G34-G35):** low crew rib, wider
   opening; straight hem band; rounded sleeve cap; 16-side torso/
   garment lofts.
4. **Tests:** V5StyleTests (hair params, eye/brow/nose/mouth/jaw/
   ear ratios, collar height, hem band); V4 bounds updated to v5.

**Coverage:** G28->1 · G29-G33->2 · G34-G35->3 · tests->4.
**Exit:** 53 tests pass, py_compile clean; Bruk rebuilds and
screenshots face close-up + side profile (fringe/quiff/eyes/crew).

---

## Phase 2 continued — v6 continuous hair + coverage (this iteration)

**Entry:** Bruk's v5 front + top/side screenshots vs board. Face
improved — kept. Hands LOCKED. Gaps G36-G40 in `REFERENCE.md`.
v5's overlapping hair masses read as a chunky helmet: rejected.

Ordered fixes:
1. **Hair profile (G36/G40):** pure-Python `hair_edge_profile` /
   `hair_surface_points` in `wardrobe.py` — angle-varying edge
   (diagonal fringe swept/ponytail only, temple recess, sideburn
   dip, nape drop), crown rings forward/up at front (quiff),
   width 1.065x head, volume 0.16 HH swept. Builder lofts ONE
   continuous faceted mesh + tucked underside; tail/bun add-ons
   unchanged. Darker hair, lower specular (G37).
2. **Collar skin ring (G38):** neckline clearance 16->7mm, collar
   rib 12->5mm, collar-base ring overlapping shirt slope; torso
   top ring 1.45->1.22x neck and open top (no skin cap disc).
3. **Hem/hip coverage (G39):** shirt hip ring (straight side
   hem->hip); pants leg top factor 0.96->1.0 so pants leg clears
   thigh skin by >=3mm; step-12 validations for collar clearance,
   hem-over-pants, pants-leg-over-thigh.
4. **Tests:** V6HairCoverageTests (profile asymmetry/continuity/
   width/height/side/back, collar clearance, hip coverage);
   V3/V5 bounds updated to v6 semantics.

**Coverage:** G36/G37/G40->1 · G38->2 · G39->3 · tests->4.
**Exit:** all tests pass, py_compile clean; Bruk rebuilds and
screenshots front + side/top (hair silhouette, collar, hips).

---


## Phase 3 STARTED — v7 outfit redesign (this iteration)

**Entry:** v6 screenshots; Bruk: "also the top and pants are not
it." Reference = board outfits (REFERENCE.md G41-G48). Hands
locked, face kept.

Ordered build (nothing skipped):
1. **Spec (G47):** `top_style` (tee/jacket_tee/hoodie/cardigan),
   `bottom_style` (jeans/shorts/skirt), `tucked`, `skirt_length`
   (knee/midi/long) as validated enums in measurements.py; colours
   top/inner_top/bottom/belt/shoes/sole/trim with legacy
   shirt/pants mapping in the builder.
2. **Wardrobe specs (G41/G44/G45):** TeeSpec/OuterSpec/TopSpec/
   BottomSpec/ShoeSpec in wardrobe.py — every dim body + named
   ease; panel opening, lapel, belt/buckle/fly/pocket, cuff,
   shorts/skirt lengths, sneaker sole/toe-cap/collar all measured.
3. **Tee (G42/G43):** short sleeves mid-upper-arm, integrated crew
   collar in the tee loft, hem at hip, no flare; tucked variant
   ends inside the waistband.
4. **Outer layer (G41):** open front panels + lapel/front band +
   collar arc; jacket/hoodie long sleeves + cuff, cardigan 3/4;
   hood mass for hoodie. Layer offset tested > tee (no z-fight).
5. **Bottoms (G44):** jeans waistband/belt/buckle/fly/pockets/
   taper/cuff; shorts above knee + hem band; skirt A-line.
6. **Sneakers (G45):** contrasting sole, toe cap, ankle collar.
7. **Hair back patch (G46):** back radius up, gentler upper-ring
   shrink, quiff shift frontness-weighted; back-extent test.
8. **Plan/examples/docs (G48):** steps 07_top/08_bottom/09_shoes
   (still 13); examples = board outfits + elder female; README,
   REFERENCE verification + purpose; V7 tests; old bounds updated
   to v7 semantics where construction changed.

**Coverage checklist:** every board outfit element maps to a spec
field + builder object + test or step-12 check (see REFERENCE.md
v7 verification). Remaining Phase 3 after v7: pose-space garment
validation, more variants (joggers/dress/V-neck), long/buzz hair.

## Phase 2 (remaining) — Face identity + expressions

**Entry:** Phase 1 exit criteria all pass; canonical base approved.

Steps, in order:
1. Extend `measurements.py` with face parameters (eye spacing/size,
   nose width/length, mouth width, jaw width/angle, brow height,
   cheek depth) as named fields with bounds — same rule: formulas,
   not morph targets.
2. Rebuild face construction from those parameters (eyeballs with
   iris/pupil, eyelids, lips with mouth interior, ears).
3. Expression shape keys generated from parameters (blink, smile,
   frown, jaw open) with named, bounded controls.
4. Face-focused validation: feature placement vs head measurements,
   symmetry checks, close-up inspection renders.
5. Tests for face-parameter monotonicity and bounds.

**Exit criteria:** two specs differing only in face parameters
produce visibly different, non-broken faces; blink/smile/jaw poses
deform cleanly; tests pass.

## Phase 3 — Real garment patterns + hair styles (STARTED in v7, above)

**Entry:** Phase 2 exit criteria pass.

Steps, in order:
1. Shirt pattern upgrade: neckline shapes, collar, cuffs, hem
   styles, short/long sleeves — all as wardrobe.py parameters with
   ease constants.
2. Pants pattern upgrade: waistband, fly/seam suggestion, shorts/
   joggers variants, dress/skirt silhouette from hip/waist measures.
3. Shoes: toe box, heel, ankle collar from foot measurements.
4. More hair styles (long, buzz, hat, headphones) + layered jacket
   outfit (board: jacket over shirt, belt, rolled sleeves);
   v4 already delivered swept/short/ponytail/bun/bald + facial hair.
5. Pose-space garment validation: bend elbow/knee/shoulder/hip to
   defined angles, check garment-body intersection numerically.
6. Tests: ease/clearance for every new garment parameter.

**Exit criteria:** at least 3 shirt, 3 pants, 2 shoe, 4 hair
variants build from specs alone; pose-space clearance check passes;
tests pass.

## Phase 4 — Animation, retargeting, engine integration

**Entry:** Phase 3 exit criteria pass.

Steps, in order:
1. Rig controls: IK/FK arms and legs, foot roll, spine controls,
   twist bones, corrective shape keys at shoulder/hip/elbow/knee.
2. Motion clips (walk, run, sit, reach, wave, talk) authored against
   joint positions from measurements, with foot-contact locking.
3. Retargeting: map external BVH/FBX motion onto the rig by bone
   names + measured segment lengths.
4. Facial animation: blink/gaze/lip-sync driven by Phase 2 controls.
5. Engine integration: register the factory as the ONE canonical
   character capability in the 3-layer engine (registry schema =
   spec schema; retire/legacy-freeze the competing character paths);
   full resolved spec + measurements stored in the assembly manifest.
6. Determinism gate: same spec → same geometry fingerprint; golden
   fingerprint + inspection renders in CI.

**Exit criteria:** AI supplies one JSON spec → engine returns a
dressed, rigged character performing a named motion clip, with
validation report; no competing character model reachable from the
public capability; tests + determinism gate pass.

---

## Standing rules for every phase

- Every new dimension is a named measurement with a formula. No
  magic numbers without a named constant and a reason.
- Wardrobe is calculated from measurements; garment shells are
  offset copies of OUR OWN skin stations (v10 pro workflow),
  never a foreign body mesh.
- The plan in `plan.py` is updated *before* the builder changes;
  build logs must always match the plan.
- Pure-Python logic gets pure-Python tests; Blender steps get a
  validation check in step 12 or its successor.

---

## Phase 3 continued — v8 detail pass (this iteration)

**Entry:** Bruk approved the v7 base: "now you have done the base
increase the poly and details, use the reference!" Gaps G49-G56.
Hands LOCKED (nails skipped deliberately, documented).

Ordered build: 1. detail_level spec + DETAIL_DENSITY table
(measurements) + detail_features sizes (wardrobe). 2. Density
through builder (torso/head/limbs/garments/hair/panels/tubes/
ellipsoids, ring subdiv, shaping sections). 3. Smooth-by-angle
shading + material detail (subsurface/sheen/gloss). 4. Face
micro-detail. 5. Hair grooves on the continuous surface.
6. Clothing seams/stitch/hardware. 7. Shoe laces/detail.
8. Examples detail_level=high, step-12 poly report, V8 tests,
docs. **Exit:** 78 tests pass; Bruk rebuilds high examples and
screenshots face/hair/outfit close-ups.

---

## Phase 3 continued — v9 polish (this iteration)

**Entry:** v8 screenshot defects + board resent (rolled sleeves,
stylized proportions). Gaps G57-G64. Hands LOCKED.

Ordered build: 1. Diagnose shading (module-level crash found —
v8 never built; WeightedNormal removed, shading policy table,
AST regression test). 2. Hem order + opening curve + lapels.
3. Collar ends tucked. 4. belt_visible() gating + flush pocket/
fly stitch. 5. Rolled sleeves + straight jeans + chunky sneakers.
6. proportion_style stylized (6.8 heads) in examples.
7. Hair fringe/volume/grooves + face angular push. 8. Panel/tee/
bottom/sleeve row subdiv, step-12 v9 report, V9 tests, docs.
**Exit:** 89 tests pass; Bruk rebuilds (confirm BUILD OK) and
screenshots full body + face in Material Preview.

---

## v9.1 — deferred-rig crash fix

**Entry:** Blender 5.1.0 traceback at STEP 02 (KeyError
'armature' via _detail/apply_rig; detail objects predate the
step-05 rig). Ordered fix: 1. Audit all _detail/apply_rig calls
vs step order. 2. rig_queue_action pure decision + pending_rig
queue (weights preserved), step 06 drains, step 12 unrigged
check. 3. Fix latent LIMB_SIDES NameError. 4. Blender 5.x API
hardening (materials by node type, input-name fallbacks,
shade_smooth_by_angle getattr). 5. V91 tests + docs.
**Exit:** 92 tests pass; Bruk rebuild shows BUILD OK.

## v10 — garment shells (pro workflow, procedural)

Entry: Bruk asked how Blender artists make clothes normally
(duplicate covered body faces, normal-offset ease 5-10mm fitted /
10-20mm jacket, Solidify 2-4mm, transfer body weights, hide
covered skin keeping one ring under edges, verify stress poses),
then to recreate it in our style. Gaps G65-G70 in REFERENCE.md.
Gait/hands/timing locked; evolution, not rewrite.

Ordered build: 1. GARMENT_EASE table + MASK_KEEP_RING +
SKIN_TORSO_WEIGHTS/skin_torso_stations/torso_skin_weights_at
(one weight source). 2. bottom_shell_rings + shorts_leg_stations
from skin stations (sleeve/pants already shared). 3. Builder:
torso/garment weights transferred, pelvis/shorts from shells,
_solidify() one thickness, covered-skin Mask modifiers.
4. garment_shell_audit + pose_stress_audit; step 12 fails on
clearance/weight/mask violations. 5. GarmentShellTests + docs.
Exit: 164 tests pass; Bruk rebuilds and screenshots arms-down
close-up + full body (mask/shell visual gate).

## v10.1 — covered-skin mask inversion fix

Entry: Bruk v10 screenshot — grey-cone forearms, missing
shins. Mask modifier shows its vertex group by default; group
= covered skin, so invert_vertex_group must be True.
covered_skin_mask_audit pins keep-rings + exposed limb lengths;
step 12 gates. Exit: 165 tests; Bruk rebuild full-body shot.

## v11 — true artist extraction (duplicate skin faces)

Entry: Bruk inspected shirt/pants beside the character
(--inspect-garments) and said they were not made how Blender
artists make clothes. Correct: v10 shells were calculated
lofts mimicking the numbers. Gaps G71-G76 in REFERENCE.md.
Gait/hands/timing locked; object names unchanged so
inspect-garments/materials/Trinity keep working.

Ordered build: 1. Pure extraction contract in wardrobe.py:
garment_extraction_plan (pieces/sources/regions/ease),
face_centroid_in_region (torso z-band + side + front-opening
wedge; limb joint fraction), offset_along_normal,
copy_vertex_weights, leg_extraction_ease (knee profile),
garment_extraction_audit. 2. Builder _extract_garment:
select skin polygons by centroid region, duplicate into new
object, offset verts along skin normals by ease, Solidify
3mm, copy skin vertex groups verbatim, loud failure on
empty selection. 3. Tee/OuterPanel/Sleeve/Bottom/BottomLeg
all extracted; collar/yoke/lapel/waistband/belt/pockets/
stitch/hood/skirt remain measured detail lofts (honest
leftovers). 4. Step 12 reports + gates extraction face
counts; GarmentExtractionTests + docs.
Exit: 175 tests pass; Bruk rebuilds --inspect-garments and
screenshots shirt/pants beside character (visual gate).

---

## v12 — reusable cloth system (artist workflow, literal)

Entry: Bruk inspected the v11 extracted shirt and said it was still
the same garment, not made the artist way. Reference: Sebastian
Lague RPG E06 "Clothes" steps (select body region -> Shift+D ->
P separate -> material -> Alt+S fatten -> smooth vertices ->
flatten top ring S/Z -> extrude ring + scale in to bridge to body
-> manually fix armpit/shoulder/front/back intersections ->
inherited weights with brim retarget hip 1.0 / leg 0.2-0.3 ->
shape-key shrink of covered body). Board target: child red hoodie
(hip length, relaxed waist, rolled sleeves, small flat hood) +
shorts above knee.

Ordered build:
1. Docs first: REFERENCE.md v12 video steps + board reference +
   gaps G77-G84; this plan entry before builder changes.
2. New reusable pure module `character_factory/cloth.py`:
   skin-face selection, normal fatten with local intersection ease
   bumps (armpit/shoulder/crotch/front/back/waist/chest),
   Laplacian vertex smoothing, boundary-loop detection, ring
   flattening, inward rim extrusion/bridge, brim weight retarget,
   covered-body shrink points, cloth audit.
3. Builder integration: `_extract_garment` delegates mesh finishing
   to cloth.py (duplicate actual skin polygons -> fatten -> smooth
   -> flatten/extrude rim -> Solidify -> inherited + brim weights);
   covered skin gets inverted Mask plus `ClothShrink` shape key.
4. Remove loft dominance from the inspected silhouette: no shoulder
   yoke objects, no box pockets, hood smaller/flat, outer hem at
   hip, waist relaxed by ease, inner tee shaped by ease/smoothing
   and a narrower opening. Collar/waistband/stitch remain small
   detail, not garment bodies.
5. Step 12 reports cloth audit + extracted piece finishing stats
   (faces, smoothed verts, rim verts/loops, shrink verts) and gates
   on them. `--inspect-garments` copies show the finished cloth.
6. Tests: cloth pipeline identity (skin vert -> offset -> smoothed),
   curvature reduction, rim flatten/extrude, brim weights, shrink
   key logic + builder source wiring, silhouette bounds (hem/hood/
   opening/no yoke/no box pockets). All tests pass.

Exit: Bruk rebuilds child with `--inspect-garments`; shirt right and
shorts left read as relaxed hip-length hoodie + shorts made from the
body, not a pinched coat with pads/boxes. Gait/hands/timing locked.

## v13 — connected cloth (one sewn mesh per layer)

Entry: Bruk -- arm cloth separate from torso cloth, not smoothly
connected, unnatural. v12 pieces were separate closed tubes
intersecting at the armhole.

Ordered build:
1. `wardrobe.garment_layer_plan`: Tee (torso + sleeves, inner
   short sleeves under an outer layer), Outer (panels + sleeves),
   Bottom (pelvis + legs); seams named per layer. Skirt loft
   unchanged.
2. `cloth.build_connected_cloth`: merge raw extracted pieces,
   weld shared skin verts (outer-panel back centre), cut
   armhole/leghole openings + limb cap fans (never cutting faces
   that touch a pre-existing boundary vertex), bridge torso loop
   -> limb ring with a quad strip over 2 interpolated rings,
   blend seam weights chest/clavicle -> upper arm (hips -> thigh
   at legholes), Laplacian-smooth across the seam, then extrude
   remaining rims inward. Elbow/knee segment junctions sewn the
   same way.
3. Builder: one object per layer (`Tee`/`Outer`/`Bottom`);
   sleeve/lapel/pocket detail stays detail. Step 12 gates
   components == 1, bridge faces, weight step <= 0.30, seam
   curvature reduction. `--inspect-garments` shows one-piece
   shirt/pants.
4. Tests: layer-plan coverage, synthetic-skin layer builds
   (single component from faces, bridge quads, curvature,
   weight continuity) incl. low-detail female/adult armhole
   regressions; builder/inspect wiring.

Exit: Bruk rebuilds child with `--inspect-garments`; shirt right
reads as one sewn hoodie (sleeves joined at the armhole, no step),
shorts left one piece. Gait/hands/timing locked.

## v14 armhole notch fix

Smaller/lower armhole cut, 3 bridge rings bowed to target
radius + side bow, post-smoothing outward projection. Step 12
also gates surface_deviation_m <= 0.0015,
armhole_boundary_loops == 0, max_bridge_edge_m <= 0.085.
Exit: Bruk inspect screenshot, armhole flush, no notch/sliver.

## v15 — modular preset system

Entry: Bruk -- make things modular, copy e.g. square-jawed
man head code and paste it; systematic version welcome.
Ordered build:
1. `presets.py` registry: `presets/*.json` is the registry
   (drop a file in, it is listed); `MODULES` contract registry
   generated from measurement enums + head module types;
   module selection must agree with spec fields or load fails.
2. Composition: `compose_spec(name, overrides)` deep-merges
   overrides over the preset spec, `extends` for preset
   inheritance (cycles rejected), result validated by
   `measure()` in pure Python. Unknown preset errors list
   what exists; names are path-safe.
3. Head module params `spec["head"]` {jaw, chin, cheek, brow}
   bounded scale factors in `measurements.HEAD_SHAPE_BOUNDS`,
   applied to jaw/chin/cheek/brow measurements with silhouette
   caps; builder unchanged (already consumed those dims).
4. First presets: square_jawed_man, round_face_woman,
   elder_man, child_hoodie (board examples as data).
5. CLI `--preset name` in blender_build (alone, or with
   `--spec overrides.json` deep-merged over it); legacy
   `--spec` alone unchanged. Contract doc: MODULES.md.
6. Tests (`tests/test_presets.py`): registry/load, unknown
   preset, deep-merge + no mutation, extends, bad override
   fails pure, square jaw wider than round (normalised),
   head bounds/defaults, CLI parsing + builder wiring.

Exit: Bruk builds `--preset square_jawed_man`, screenshot;
new HUNTED predator = new preset JSON, zero new code.
Gait/hands/timing locked.


## v16 — mobility modules + elder woman

Entry: Bruk -- lineup needs one more old woman, a disabled man
in a wheelchair, and a woman with a cane.
1. `spec["mobility"]` none/wheelchair/cane in measurements
   (validated enum, default none); registered as modules
   `mobility/none|wheelchair|cane` driving the spec field.
2. `mobility.py` (pure): seated/cane joint targets via two-bone
   IK (segment lengths preserved), wheelchair dims (seat under
   pelvis, wheels/casters on ground, footrests under feet,
   hands on push rims), cane dims (handle at hip, tip grounded).
3. Builder step 10: pose bones to targets (torso drop+lean as
   rigid rest-matrix transform, limbs parent-first), build
   stylized props; step 12 gates `mobility_audit`, props exempt
   from rigged check. Gait/hand geometry untouched.
4. Presets: `elder_woman` (bun, glasses, purple cardigan, long
   skirt -- board), `wheelchair_man`, `cane_woman`.
Exit: Bruk builds the three presets, screenshots seated pose /
cane grip / elder woman; 200 tests.

## v17 — Customization Board library (face/nose/brow/eye/hair/
facial-hair/accessory/expression/body/clothing/palette/
material/lighting)

Entry: Bruk sent Low-Poly Character Customization Board --
copy the style without leaving a detail, adopt library/presets
for everything in the picture. Process: reference study +
gap table G91-G102 (REFERENCE.md) -> this plan -> build ->
verify (tests + Bruk board_man screenshot gate).
Ordered build:
1. measurements.py: enums + bounded param tables face_type,
   nose_type, brow_type, eye_type, expanded hair/facial_hair/
   accessory/expression/top/bottom, body_type, palette,
   material_preset, lighting_preset; all echoed on
   Measurements; defaults preserve every existing build.
2. library.py (pure): PALETTES, MATERIAL_PRESETS,
   LIGHTING_PRESETS + lighting_plan(m), board_library_audit()
   proving every board panel count is registered.
3. wardrobe: outer_spec/extraction/mask/audits for
   open_shirt/flannel/suit/puffer (puffer ease+quilt) and
   trousers; hair profiles for new styles. Connected cloth
   unchanged (one sewn mesh per layer).
4. Builder: brow arch, teeth/nose-wrinkle, hair extras,
   facial-hair variants, sunglasses/headphones/beanie,
   top style detail, palette/material application, studio
   lighting helper. Gait/hands locked.
5. presets.py MODULES: register every new slot/style;
   board_man preset (180cm blue open shirt) naming modules
   for every panel slot.
6. Split wardrobe.py (>90KB) into core/garments/extract +
   facade; name-audit + full tests; docs MODULES/README.
Exit: Bruk `--preset board_man` front/side/back + close-up
vs board; tell me what to improve panel by panel.

## v18 — STYLE_PLAN execution (board look = low segments + flat facets)

Entry: Bruk resent the Customization Board: v17 changed the
library, not the style. Research + detailed STYLE_PLAN with
exact modifications: REFERENCE.md v18 (S1-S10). Execute in
procedure, in order:
1. S1 measurements: style_mode board/smooth (default smooth =
   legacy/Trinity untouched), echoed on Measurements.
2. S2 BOARD_DENSITY + style_density(m); route builder step 01,
   wardrobe detail_features + hair sides through it.
3. S3 style_shading_policy; step 11 flat-shades board mode
   (use_smooth False everywhere, no smooth-by-angle op).
4. S4 cloth smoothing counts by style (piece 1, seam 2 in
   board); cloth.py seam iterations parameterised.
5. S5/S6 planar head sections + stronger superellipse in board
   mode; hair/brow/eye density falls out of S2+S3.
6. S7 board head-units table (adult 7.0); S8 trouser crease
   strip in board mode; S9 matte material floor in board mode.
7. Presets: all 8 character presets style_mode=board +
   style/board module (presets.py registers style slot);
   board_man detail_level stays recorded but density is board.
8. tests/test_style_mode.py + full suite + name audit; cloth
   realistic-skin sweep must pass at board density for every
   preset. Docs MODULES/README.
Exit: Bruk rebuilds board_man, front/side/back + head close-up
vs board; facets must read as flat planes, not smooth tubes.

## v19 — Bone-first board head (face structure correction)

Entry: Bruk -- face is not a front silhouette extruded; the
rectangular outline emerges from jaw/cheek/brow bone structure.
Research: Loomis (shaved cranium sides + face/jaw wedges),
Asaro planes. REFERENCE.md v19.
1. character_factory/head.py (pure): FACE_BONE_PARAMS per
   face_type, head_planes(m) 11 rings x 12 bone-landmark
   stations + landmarks + front profile, front_y_at, head_audit.
2. Builder board mode: _board_head_mesh lofts landmark rings;
   _face_front_y seats features on bone profile; ears on temple
   plane; glasses on socket plane. Smooth legacy untouched.
3. tests/test_head_bones.py + test_style_mode wiring update;
   full suite + name audit; docs REFERENCE/PLAN/MODULES.
Exit: Bruk board_man head close-up front + side vs board;
profile steps (brow/socket/muzzle/chin/jaw angle) must read.

## v20 — Board head rebuild (more sides, bone proportions)

Entry: Bruk screenshots -- blocky, slab chin, vertical jaw
wall, flat front wall, diamond eyes, helmet hair.
1. measurements: BOARD_DENSITY up (18/18/18/12, hair 18x7),
   board shading smooth-by-angle 55deg, cloth smoothing 2/3,
   board-only feature factors (mouth/nose/brow/eye/chin).
2. head.py: FRONT_SILHOUETTE + SIDE_PROFILE tables, 18
   stations x 15 rings, oblique cheek fullness, jaw diagonal,
   small chin box, staged front step-back.
3. build_parts: jaw weights for new rings, almond eye curve,
   thinner tapered brows, narrower nose wedge, muzzle-curved
   slimmer lips. Hairline raised/shaped, swept narrower.
4. tests test_head_bones/test_style_mode v20 + full suite.
Exit: Bruk board_man front/side/three-quarter vs board;
facets small with soft steps, jaw diagonal, no slab/wall.

## v21 — Subdivided-cube head (Lague method)

Entry: Bruk v20 "worse now, watch youtube". Lague: new cube,
subdiv applied, subdiv again, proportional drags front+side,
mirror. Rings/lofts abandoned for the board head.
1. head.py: pure Catmull-Clark (98-vert cage), plane
   flattening, 15 mirrored proportional landmark pulls
   (face_type bone params = strengths), final subdiv
   386v/384f, exact symmetry, surface_y_at sampling.
2. build_parts/wardrobe_extract: board head from mesh
   verts/faces + jaw weights; eyes/brows/glasses sample the
   deformed surface at their own x; ears on temple landmark.
   Smooth legacy + Trinity untouched.
3. tests test_head_bones rewritten v21 (subdiv counts,
   symmetry, chin<cheek, profile landmarks, sampling) +
   test_style_mode wiring; docs REFERENCE/PLAN/MODULES.
Exit: Bruk board_man front/side/three-quarter vs board;
head must read as one shaped blob, not stacked blocks.

## v22 — Faceted cage + layer clearance

Entry: Bruk v21 screenshots (smooth blob/helmet, tiny mouth,
wedge nose, white shoulder patches, weak jaw).
1. head.py FINAL_SUBDIV=0 (98/96 cage), stronger pulls +
   side_taper; measurements flat_objects head/hair, hair
   12x5, nose/brow factors up.
2. build_parts lips seat at own-x surface, fuller; nose
   sections wider. blender_build flat head/hair only.
3. wardrobe_extract inner sleeve ease down, outer up;
   layer_clearance_audit + step-12 gate.
Exit: Bruk board_man front/side; facets read, mouth full
width, no white patches on shoulders.


## v23 YouTube procedure

Lague modelling steps written as procedural execution in `YOUTUBE_PROCEDURE.md`; ops in `procedure.py`; board head/torso/limbs routed through them. Hands/gait/cloth/rig untouched.
