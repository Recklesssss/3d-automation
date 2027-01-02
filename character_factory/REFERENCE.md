# Character reference study — v2

Bruk's required process, applied literally:

1. **See a reference first** (this document).
2. **Plan how to build** (`PLAN.md`, v2 section).
3. **Verify the plan** — what is left, what can be added from the
   reference (final section of this document).
4. **Compare with the purpose** (final section).
5. Only then done.

## Reference sources studied

- The v1 build screenshot from Bruk's machine (adult male example,
  A-pose, Solid viewport) — the evidence for the gap table below.
- Project reference docs (read as text only):
  `assets/reference/README.md` (MakeHuman base, CC0, -Y forward,
  +Z up, whole-body faceting), `assets/reference/ASSET_SOURCES.md`
  (faceted storybook style, 0.06 faceting target, fit before rig
  binding, deformation checks at shoulder/elbow/hip/knee/ankle/neck),
  `character_templates/README.md` (separate rig-bound body/shirt/
  trousers/shoes, garment fit + intersection review),
  `character_foundation/PLAN.md` (shaped skull sections: forehead,
  orbital, cheek, jaw, chin; tapered upper arms/elbows/forearms/
  wrists; thighs/knees/calves/ankles; heel/arch/forefoot; scalp-
  following hair), `character_foundation/REUSABLE_PLAN.md`
  (symmetrical A-pose, ground origin, joint sections, flat shading,
  face/hand/foot/joint close inspection).
- Standard anthropometric proportion reference (head-unit system and
  segment ratios, as already encoded in `measurements.py`).

## (a) Reference traits we adopt, with target numbers

All targets are ratios so they hold for child/female/male specs, not
just the adult male example (height 1.78 m, muscle 0.6, weight 0.45).

### Proportions and silhouette breaks

| Trait | Reference target | Why it reads correctly |
|---|---|---|
| Adult head units | 7.5 heads (child ~5–6) | Already correct in v1; keep |
| Head width / head height | **0.74–0.80** adult | Real head breadth ≈ 0.75× head height; below 0.70 reads as a long narrow skull |
| Head depth / head height | 0.85–0.90 | Skull is deeper than wide, but not by 20%+ |
| Jaw width / cheek width | 0.68–0.78 | Jaw tapers in from cheekbones; a near-parallel jaw reads as a long face |
| Chin-to-mouth / head height | mouth at ~0.18, nose base ~0.32, eyes ~0.55 | Classical face thirds; features clustered low = long forehead/jaw |
| Neck radius / head width | ≥ 0.36 (diameter ≥ 0.72× head width is too much; radius target ≈ 0.20× head height) | Neck must visibly support the head; thin neck = bobblehead |
| Shoulder joint below neck base | **0.030–0.045 × height** | Trapezius slope; level shoulders = square shelf |
| Shoulder width / height | 0.25–0.27 adult male incl. deltoids | v1 outer width was fine; the *joint height* was the problem |
| Chest width / waist width | ≥ 1.28 male, ≥ 1.22 female | Visible waist taper even under a shirt |
| Waist width / hip width | ≤ 0.95 male, ≤ 0.82 female | Shirt hem and pants waistband must not be the widest torso line |
| Upper-arm radius / height | ~0.026 (diameter ≈ 9.3 cm at 1.78 m) | Deltoid/biceps mass without tube arms |
| Elbow radius / upper-arm radius | 0.72–0.80 | Joint narrowing is the main "not a tube" cue |
| Wrist radius / forearm radius | 0.58–0.68 | Same cue at the cuff |
| Sleeve radius − arm radius (ease) | ≤ 0.006 m | A fitted sleeve follows taper; 1 cm ease on a 5 cm radius = +20% tube |
| Hand length / head height | **0.82–0.92** | Hand ≈ face length (chin to hairline+); tiny hands read doll-like |
| Thigh radius / height | ~0.047 | Thigh mass without trouser tubes |
| Knee radius / thigh radius | 0.62–0.72 | Knee is a joint, narrower than both muscle bellies |
| Calf radius vs knee/ankle | calf > knee > ankle, calf/knee ≈ 1.10–1.20 | Calf belly below knee, then taper to ankle |
| Ankle radius / shin(calf) radius | 0.55–0.65 | Trouser hem must narrow visibly |
| Pants crotch | No garment surface hanging below the leg-loft junction at centre front; rise shaped, leg tubes meet pelvis | The v1 rectangular block is the single worst artefact |
| Shoe height / foot length | ≤ 0.24 incl. sole; toe lower than heel/ankle collar | Tall uniform box = boot block, not shoe |
| Hair cap offset | ≤ 0.006 m, hairline front ~0.78 of head height, lower at sides/back | Helmet = uniform offset + straight horizontal edge |

### Style conventions adopted

- Faceted low-poly by construction (10–12 ring sides, flat shading),
  matching the project's accepted faceted storybook style — but
  generated from our measurements, not decimated from a source mesh.
- Separate rig-bound components (body, shirt, pants, shoes, hair),
  fitted from measurements before rig binding.
- Joint sections at shoulder/elbow/wrist/hip/knee/ankle with
  narrowing, per the foundation plans' "joint sections" rule.
- A-pose, ground origin, -Y forward, +Z up, symmetrical.
- Colours must be visible in Solid viewport (material diffuse +
  object colour), because inspection happens there.

## (b) Gap table — v1 screenshot vs reference

Measured on the adult male example spec. "Root cause" names the exact
constant/formula/construction that produced the flaw.

| # | Flaw in v1 screenshot | v1 number | Reference target | Root cause |
|---|---|---|---|---|
| G1 | Head too long/narrow, long jaw | head w/h = 0.70; jaw ring 0.78× head width at 0.18 height, chin ring 0.60 | w/h 0.74–0.80; jaw/cheek 0.68–0.78 | `HEAD_WIDTH_RATIO=0.68`; head profile rings in `blender_build.step_03` too parallel-sided |
| G2 | Hair helmet cap | offset 0.008 m, straight ring edge at 0.72 head height, full-width lower ring | offset ≤0.006, shaped hairline front high / back low | `HAIR_OFFSET=0.008`; 3 horizontal loft rings, no hairline shaping |
| G3 | Neck thin | neck radius 0.054 m vs head width 0.166 (diameter 0.65× head width, visually pinched by jaw) | radius ≈0.20× head height | `_RADIUS_FRACTIONS["neck"]=0.030` of height, no relation to head size |
| G4 | Shoulders square shelf | shoulder joint only 0.020×height below neck base; torso top ring at shoulder height, 0.92× shoulder width | drop 0.030–0.045×height, trapezius slope ring | `_LANDMARK_FRACTIONS shoulder 0.815 / neck_base 0.835`; torso loft top rings level and wide; no deltoid cap |
| G5 | Arms/sleeves huge uniform tubes, no elbow | upper-arm radius 0.055, sleeve 0.065 (13 cm diameter); sleeve only 3 rings shoulder/elbow/wrist with averaged elbow | upper-arm r ≈0.026×height; elbow 0.72–0.80×; sleeve ease ≤0.006 | `_RADIUS_FRACTIONS upper_arm 0.030, forearm 0.024`; `SLEEVE_EASE=0.010`; sleeve elbow radius = average of top/cuff, erasing the joint |
| G6 | Hands tiny | hand length 0.187 = 0.79× head height, thin box palm/fingers | 0.82–0.92× head height | `HAND_FRACTION=0.105` of height, unrelated to head; palm thickness 0.18× length |
| G7 | Torso shirt boxy, weak waist taper | chest/waist width = 0.342/0.272 = 1.26 body, shirt rings same ratio but shoulder ring = chest ring (vertical wall chest→shoulder) | chest/waist ≥1.28 and shoulder slope breaks the wall | waist fraction male 0.155 too wide; shirt ring 4 duplicates chest ring at shoulder height |
| G8 | Rectangular crotch block between legs | pelvis loft bottom ring at z_hip−0.05×height, 0.88× hip width, flat front panel; leg tubes start at hip joint, leaving centre panel exposed | shaped rise, leg lofts overlap pelvis, no hanging panel | `step_08` pelvis rings + leg tube start point; `PantsSpec` has no crotch/rise shape fields |
| G9 | Legs uniform wide tubes, no knee/calf/ankle | thigh r 0.094, pants thigh 0.106, knee 0.089 (average), ankle 0.061; only 3 leg rings | thigh r ≈0.047×height; knee 0.62–0.72×thigh; calf>knee>ankle | `_RADIUS_FRACTIONS thigh 0.052, shin 0.034`; pants knee = average(thigh, shin); no calf/ankle/knee radii in measurements; 3-ring leg lofts |
| G10 | Shoes tall boxes | shoe height 0.076 + sole 0.018 = 0.094 (0.33× shoe length), uniform box | ≤0.24× length, toe slope | `foot_height = z_ankle×0.9`; `SHOE_HEIGHT_EASE=0.012`, `SOLE_THICKNESS=0.018`; box construction |
| G11 | Everything grey in Solid view | materials set Principled base colour only | diffuse + object colour set | `step_11` never sets `mat.diffuse_color` or `obj.color` |
| G12 | Face features small/high, no ears | eyes at 0.58, mouth 0.20, nose box long; no ear geometry | eyes ~0.55, mouth ~0.18, ears at eye–nose band | `step_03` placement fractions; ears absent (foundation plan requires them) |

## (c) What the reference has that we will NOT copy

- **MakeHuman base mesh / morph targets** — copying them reintroduces
  exactly the rigidity Bruk rejected: proportions hidden in topology,
  wardrobe forced into face-copying. We adopt the *idea* (sliders →
  proportions) and the *style* (faceted), not the geometry.
- **MakeHuman Community garment/hair meshes** — audited in
  `ASSET_SOURCES.md`, but importing them binds fit to a foreign
  topology. Our wardrobe stays calculated from measurements; external
  assets remain a possible later phase only through the intake gate.
- **19-bone reference rig** — ours is already 33 bones with clavicles,
  fingers, toes, jaw; going backwards to 19 loses deformation quality.
- **Decimation as a style step** — low-poly by construction gives the
  same faceted read with authored joint rings, which decimation
  destroys.

## (d) Plan verification — what is left, what was added

Checked after implementing `PLAN.md` Phase 1.5 fixes 1–11.
"Fixed" = formula/construction changed and a pure-Python ratio test
passes; visual confirmation still requires Bruk's Blender rebuild
(no Blender on the build machine — tests + py_compile only).

| Gap | Status | Evidence / what remains |
|---|---|---|
| G1 head long/narrow | Fixed (numbers) | head w/h 0.70 -> 0.78 adult male, 0.74 female; jaw/chin profile taper strengthened. Visual check pending. |
| G2 hair helmet | Partially fixed | Offset 0.008 -> 0.005, shaped angle-dependent hairline (front 0.78 / side 0.62 / back 0.48). Still ONE cap style; real hairstyles remain Phase 3. |
| G3 neck thin | Fixed (numbers) | Neck radius now max(height fraction, 0.20 x head height): 0.054 -> 0.061 m adult male. |
| G4 square shoulders | Fixed (numbers) | Shoulder drop 0.020 -> 0.038 x height; trapezius slope ring + deltoid cap section added. Pose deformation at shoulder still untested visually. |
| G5 arm/sleeve tubes | Fixed (numbers) | Upper-arm r 0.055 -> 0.048, elbow 0.036, wrist 0.023; sleeve ease 0.010 -> 0.005 with measured elbow radius; 5-section sleeve. |
| G6 hands tiny | Fixed adult, partial child | Hand/head-height 0.79 -> 0.86 adult. Child 0.66 (bigger head is correct for age; revisit if screenshot disagrees). Fingers still boxes — Phase 2/4. |
| G7 boxy shirt | Fixed (numbers) | Chest/waist 1.26 -> 1.33 male; shirt ease 0.012 -> 0.008; shoulder ring sloped/narrowed. No collar/cuffs yet — Phase 3. |
| G8 crotch block | Fixed by construction, visual pending | Shaped seat/crotch rings + leg lofts starting inside pelvis. This is the fix most needing Bruk's screenshot: overlap seams could still show at some angles. |
| G9 leg tubes | Fixed (numbers) | Thigh/knee/calf/ankle radii 0.085/0.054/0.058/0.035 (was thigh 0.094, knee averaged 0.089 pants); ordering thigh > calf > knee > ankle tested. |
| G10 shoe boxes | Fixed (numbers) | Height+sole / length 0.33 -> 0.22; tapered heel->toe loft. Still no toe-box/heel/ankle-collar detail — Phase 3. |
| G11 grey viewport | Fixed by construction | Material diffuse_color + object color set in step 11. Bruk to confirm colours show in Solid view. |
| G12 face/ears | Partially fixed | Eyes 0.58 -> 0.55, mouth 0.20 -> 0.18, nose shortened, ears added. Face identity/expressions remain Phase 2. |

Left for later phases (not jumped over, explicitly queued):
face identity + expressions (Phase 2); garment patterns, collars/
cuffs, hairstyles, pose-space clearance (Phase 3); IK/twist/
correctives, animation, engine integration (Phase 4).

## (e) Purpose comparison

Purpose: a deterministic, AI-callable character factory on Bruk's
own terms — own measurements, wardrobe auto-built from them,
low-poly faceted style, inspectable in Blender.

| Purpose | v1 | v2 |
|---|---|---|
| Own measurements, no MakeHuman rigidity | Yes, but several ratios were wrong vs reference | Same model, ratios now reference-checked and test-locked |
| Wardrobe auto-built step by step | Yes, but ease/radii made tubes and a crotch block | Ease bounded by tests; every garment radius traces to a named body radius + ease |
| Low-poly faceted style | Yes, but silhouette breaks missing (tubes, shelf, block) | Joint narrowing + slope + taper restore silhouette breaks within the same ring budget |
| Deterministic / AI-callable | 13-step plan, JSON spec | Unchanged contract; new fields are additive in measurements.json |
| Inspectable in Blender | Grey in Solid view; flaws visible but colours not | Colours in Solid view; gap table gives Bruk a checklist to inspect against |

Verdict: v2 serves the purpose better on every axis without changing
the architecture. It is still a foundation, not a hero character:
the remaining distance is face identity, garment pattern detail,
hairstyles, and animation (Phases 2–4), plus Bruk's visual approval
of this silhouette — which is the Phase 1 exit gate.

---

# v3 — reference check against Bruk's v2 screenshot

Process repeated: reference (v2 wins kept: colours, head shape,
shoulder slope, arm/leg taper, ears, crotch block gone) -> gap
table -> plan (`PLAN.md` Phase 1.6) -> build -> verify -> purpose.

## Gap table G13–G19 (adult male example unless noted)

| # | Flaw in v2 screenshot | v2 number | Reference target | Root cause |
|---|---|---|---|---|
| G13 | Hands oversized brown blocks, chunky slab fingers | hand 0.203 long (0.86x head, correct) but width 0.097 (0.48x length), thickness 0.041 (0.20x); finger thickness 0.033, gaps ~0.006 | width ~0.44x length, palm thickness ~0.13x, fingers tapered/separated, varied lengths | `hand_width=0.48x`, `hand_thickness=0.20x` length; palm/fingers were uniform boxes |
| G14 | Skin triangle at front crotch between shirt hem and pants | Shirt hem z 0.903 already overlapped waistband z 1.068 by 0.165 — NOT a z gap. Torso bottom ring half-depth 0.079 vs pants crotch ring 0.064: skin poked through pants front in depth | Hem overlaps waistband AND pants front depth > pelvis depth at every height | Torso bottom ring (0.42x hip_depth) deeper than pants crotch ring (0.30x hip_depth); shirt hem no flare over pants |
| G15 | Wide skin shelf at neckline/chest | Neckline clearance 0.018; torso slope ring half-depth 0.110 vs shirt shoulder ring 0.094 — skin poked through shirt slope | Neckline clearance <=0.012, collar band hugging neck, shirt depth > torso slope depth | `NECKLINE_CLEARANCE=0.018`; shirt shoulder ring depth 0.44x chest_depth; no slope/collar rings |
| G16 | Shoes brown boxes with dark discs on top | Shoe width/length 0.40; skin foot box top z 0.044 vs shoe forefoot top ~0.041 — foot poked through upper; sole 2-section loft flat caps read as discs | Width/length <=0.38, foot fully inside shoe, sole tapered heel->toe | Foot was a full-size box; `FOOT_WIDTH_FRACTION=0.055`, `SHOE_WIDTH_EASE=0.008`/side; sole loft 2 sections |
| G17 | Arms long straight sticks | Verified: upper 0.170H + forearm 0.145H + hand 0.114H; fingertip z ~0.55H vs hip 0.53H — lengths are reference-correct. Straightness was the flaw | Slight natural elbow bend in A-pose; lengths unchanged | Upper arm and forearm collinear at 35 degrees |
| G18 | Legs look long vs torso; shirt torso straight | Verified: hip 0.53H, waist 0.60H, chest 0.72H, shoulder 0.80H — landmarks reference-correct, unchanged. Shirt had only waist/chest rings (straight walls) | Keep landmarks; add rib ring so taper curves | Perception from dark pants + hem overlap; shirt ring count |
| G19 | Forehead tall under hair cap | Front hairline 0.78 of head height | ~0.74 | `hairline_z` fraction 0.78 (cheap fix, not Phase 2 scope creep) |

## v3 verification — what is left

"Fixed" = formula/construction changed + pure-Python test passes;
visual confirmation still requires Bruk's Blender rebuild
(no Blender on the build machine).

| Gap | Status | Evidence / what remains |
|---|---|---|
| G13 hands | Fixed (numbers), visual pending | Hand 0.203 x 0.089 x 0.026 (width 0.44x, thickness 0.13x length); tapered palm loft, tapered fingers with gaps, varied lengths, angled thumb. Finger articulation still Phase 4. |
| G14 waist gap | Fixed (numbers), visual pending | Hem overlaps waistband top by 0.190 m; hem flares outside pants hip; pants crotch depth exceeds pelvis-bottom depth by 0.017 m; waistband band added; step 12 now validates overlap + front coverage. |
| G15 neckline shelf | Fixed (numbers), visual pending | Clearance 0.018 -> 0.010; slope + collar rings added; shirt slope depth > torso slope depth (tested). Real collar styles remain Phase 3. |
| G16 shoes/discs | Fixed by construction, visual pending | Foot is now a tapered loft inside shoe dims; shoe width/length 0.40 -> 0.354; sole 4-section taper, toe tip closes small. Toe-box/heel detail Phase 3. |
| G17 straight arms | Fixed (numbers) | Forearm 7 degrees steeper (`FOREARM_EXTRA_ANGLE_DEG`); segment lengths and landmarks unchanged. |
| G18 torso/legs | Verified, no landmark change | Hip 0.53H / waist 0.60H locked by test; rib ring added, shirt taper monotonic waist->rib->chest. |
| G19 hairline | Fixed (numbers) | Front hairline 0.78 -> 0.74 of head height. Hairstyles still Phase 3; face identity Phase 2. |

Tests: 37 pure-Python tests pass (8 new V3ProportionTests, all three
example specs checked for hand/overlap/coverage/shoe ratios);
py_compile clean. Blender build NOT run here — Bruk's screenshot is
the visual gate, especially hands, front crotch coverage, neckline
collar, and shoe/foot containment.

## v3 purpose comparison

| Purpose | v2 | v3 |
|---|---|---|
| Own measurements | Yes; hand/pelvis dims implicit in builder | Hand ratios + pelvis-bottom are named measured fields; wardrobe coverage proven from them |
| Wardrobe auto-built | Yes; but hem/neckline/front coverage unproven | Overlap, front coverage, neckline clearance are spec fields + step-12 validation + tests |
| Low-poly faceted | Silhouette breaks restored | Hands/feet/shoes join the tapered-loft language; no boxes left except face features |
| Deterministic / AI-callable | 13-step plan | Unchanged contract; new spec fields additive |
| Inspectable | Colours in Solid view | Same, plus gap table G13-G19 as inspection checklist |

Verdict: v3 closes the garment-coverage and extremity flaws without
touching the verified landmarks or architecture. Remaining distance
is unchanged in kind: face identity/expressions (Phase 2), garment
patterns/hairstyles (Phase 3), animation/engine integration
(Phase 4), and Bruk's visual approval of this silhouette.

---

# v4 — design board vs "muppet" close-up (head/face/hair)

Reference: Bruk's Low-Poly Character Design Board — stylized realism
between Zack D Films and low-poly story YouTubers. Current: v3
close-up screenshot. Bruk's verdict: "like muppet". Process:
reference traits -> gap table -> plan (`PLAN.md` Phase 2 start) ->
build -> verify -> purpose.

## Reference traits extracted (with ratios)

- **Face is planes, not an ellipsoid:** forehead slope, brow shelf,
  temple, cheekbone, cheek hollow, jaw angle, chin — large flat
  facets, features set INTO the planes.
- **Eyes inset and angular:** eye width ~0.19x head width, centre
  offset ~0.215x head width, eye line ~0.53 of head height; dark
  iris inside a pale eye shape, upper lid line, brow ridge above.
  Nothing protrudes like a ball.
- **Brows are thick tapered wedges** on the ridge (~0.24x head
  width long), angled per expression: inner-down angry, inner-up sad.
- **Nose integrated:** bridge from between brows (0.60), tip 0.39,
  base 0.33 of head height; base width ~0.21x head width, wider
  than bridge; projection ~0.16x head depth.
- **Mouth is a curved line with lips:** width ~0.36x head width at
  0.20 of head height; smile/angry/sad change corner curve + open.
- **Jaw/cheek:** cheek half-width > jaw half-width (adult jaw
  ~0.83x cheek); child jaw much narrower, eyes bigger.
- **Ears** ~0.30x head height, centre ~0.50, flat against skull
  with inner shadow shape.
- **Hair is sculpted volume:** swept mass rises ~0.16x head height
  above crown with raised front, sides taper above ears, nape
  coverage; ponytail/bun are masses, facial hair wraps the jaw.
- **Modular:** hair styles, moustache/beard/goatee, glasses/cap,
  age progression child->elderly (grey, beard, glasses, bun),
  body types slim/average/muscular, layered outfits.

## Gap table G20–G27 (v3 close-up vs board)

| # | Flaw | Root cause | v4 fix |
|---|---|---|---|
| G20 | Head is smooth ellipsoid, no face planes | Elliptical loft rings, uniform profile | Superellipse sections (flattened front/sides), 11 levels: chin/jaw/hollow/cheekbone/eye/brow-ridge/forehead/skull, widths from measured cheek/jaw |
| G21 | Protruding black ball eyes, floating bar brows | Eye ellipsoid centred ON face plane, all-dark; brow = box | Inset eye white + iris <=2mm proud (`eye_protrusion`, tested <=4mm), eyelid wedge; brow tapered tube on ridge, expression angle/height |
| G22 | Block nose stuck on face | Single box, uniform width | Integrated wedge loft bridge->tip->base, base wider, root sunk flush |
| G23 | Floating mouth slab below nose | Single box at fixed y, no curve | Curved upper/lower lip lofts following face curvature + mouth line; expression curve/width/open + interior |
| G24 | Disc ears | Plain ellipsoid, no inner form | Shaped ear + inner shadow form at measured z/size |
| G25 | Hair cap/helmet, one style | Offset cap shell, +5mm | Hair VOLUME per style: swept quiff (+0.16 HH), short crop, ponytail tail, bun, bald; facial hair moustache/beard/goatee; glasses/cap accessories |
| G26 | No expressions / modularity in spec | Spec had no face/style fields | Validated spec enums `hair_style/facial_hair/accessory/expression`; 5 expression presets as named parameters (construction-time) |
| G27 | Skin deltoid patch exposed at shoulder | Sleeve started at shoulder joint, torso slope showed beside it | Sleeve cap section starts inside torso slope, medial+above joint, overlapping shirt body |

Adult male numbers now: head 0.237 high x 0.186 wide; eye 0.035
wide (0.19 HW) inset with 2mm iris protrusion; mouth 0.067
(0.36 HW); nose base 0.039, projection 0.033; cheek half 0.087 >
jaw half 0.077; ear 0.071 high; swept hair volume 0.038 above crown.

## v4 verification — what is left

"Fixed" = formula/construction changed + pure-Python test passes;
visual confirmation requires Bruk's Blender rebuild (no Blender
here). 44 tests pass (7 new V4FaceTests), py_compile clean.

| Gap | Status | What remains |
|---|---|---|
| G20 head planes | Fixed by construction, visual pending | Facet layout is ours, not board-identical; identity variation (face shape sliders) still to come |
| G21 eyes/brows | Fixed (numbers), visual pending | No gaze/blink animation; eyelid is static wedge |
| G22 nose | Fixed by construction, visual pending | No nostril detail (style-appropriate at this poly level) |
| G23 mouth | Fixed (numbers), visual pending | No teeth/tongue; open mouth is dark interior shape |
| G24 ears | Fixed, visual pending | Inner ear is shadow shape, not carved |
| G25 hair/facial/accessories | Fixed for 5 hair + 3 facial + glasses/cap | More styles (long, buzz, hat, headphones), hair dynamics later |
| G26 expressions/modularity | Partial: construction-time presets | Shape-key/blink/lip-sync animation is Phase 4; layered jacket outfit Phase 3 |
| G27 shoulder patch | Fixed by construction, visual pending | Pose-space shoulder coverage test still Phase 3 |

## v4 purpose comparison

| Purpose | v3 | v4 |
|---|---|---|
| Own measurements | Body only; face implicit in builder | Face landmarks, expression params, style enums are named measured fields |
| Wardrobe auto-built | Garments from measurements | Hair volume/tail/bun also calculated from head dims |
| Stylized realism (board) | Muppet close-up | Plane head, inset features, hair volume — board language, own construction |
| Deterministic / AI-callable | 13-step plan | Same contract; spec gains validated style/expression fields |
| Inspectable | Gap checklist | G20–G27 checklist + elder example (beard+glasses+grey) |

Verdict: v4 attacks the muppet problem at its root — features were
stuck ON an ellipsoid; now the head has planes and features sit IN
them, with hair as volume and modular options from the board.
Remaining: shape-key expressions, layered outfits, more hairstyles,
age skin/posture, animation (Phases 2–4), and Bruk's visual gate.

---

# v5 — v4 screenshots vs board (hair masses + bolder face)

Evidence: Bruk's v4 side + front screenshots vs the design board.
Bruk's verdict: "the finger and hand is good" — hand/finger
geometry is LOCKED, unchanged in v5. The grey diamond on the v4
palm is the hand bone (octahedral display) showing through the
selected hand, not a material bug: `Palm` material is `skin` in
step 04, applied in step 11. No material fix needed or made.

## Gap table G28–G35 (v4 screenshots vs board)

| # | Flaw | Root cause | v5 fix |
|---|---|---|---|
| G28 | Hair reads as straight-edged cap/band: horizontal hairline, flat sides, skull silhouette, no quiff/fringe | One angle-dependent ring loft; hairline symmetric by construction | Overlapping faceted masses (top/fringe/sides/back) from measured mass parameters: fringe asymmetry 0.11 HH (diagonal sweep), quiff +0.20 HH pushed 0.17 HD forward, side taper + sideburn points, back mass to nape. Same construction all styles, parameters differ |
| G29 | Eyes small, droopy/half-closed in neutral; brows thin/straight | Eye 0.19 HW x 0.060 HH, eyelid wedge covering eye top, brow 0.63 HH thin | Eye 0.23 HW x 0.085 HH almond prism, iris 0.58x eye width, neutral openness 0.95 with lid line ABOVE opening; brows 0.27 HW, thickness 0.055 HH (male), line lowered to 0.605, resting slope + expression angle |
| G30 | Nose long narrow straight wedge brow->mouth | Bridge 0.60 to base 0.33 (0.27 HH), width 0.21 HW | Bridge break 0.575, tip 0.415, base 0.36 (length 0.215 HH), width 0.26 HW, projection 0.18 HD, tip/base wide, bridge narrow+recessed |
| G31 | Mouth narrow/thin/straight | Width 0.36 HW, lip stack 0.045 HH | Width 0.43 HW, lip stack 0.065 HH male / 0.075 female, fuller corners |
| G32 | Face long/rectangular, jaw narrow, chin flat/small | Head width ratio 0.76, jaw 0.83x cheek, chin 0.52x jaw | Head ratio 0.79, cheek 0.97, jaw 0.85 factor (jaw/cheek 0.90), chin half-width + projection measured fields, forehead narrower than cheekbones |
| G33 | Ears oval discs protruding | Ear 0.30 HH, offset +4mm proud | Ear 0.26 HH x 0.16 HD, tucked 9mm into skull line, inner form smaller |
| G34 | Collar turtleneck-high | Neckline 35% up neck + 20mm band | Crew neck: neckline 10% up neck, 8mm rib, wider opening (clearance 0.016), 38mm of neck visible |
| G35 | Shirt front hem pointed flap; shoulder caps pointed epaulettes; torso armor facets | Hem flare + taper to waist; sleeve cap high/medial radius spike; 12-side lofts | Straight 28mm hem band (duplicate hem ring), flare halved (still outside pants); rounded 2-step sleeve cap lower; torso/garment lofts 16 sides |

Adult male numbers before -> after: head 0.237x0.186 -> 0.237x0.193;
eye 0.035x0.014 -> 0.044x0.020, iris 0.026 wide; brow thickness
0.0095 -> 0.013, brow-eye gap 0.10 -> 0.075 HH; nose length
0.27 -> 0.215 HH, width 0.039 -> 0.050; mouth 0.067x0.011 ->
0.083x0.015; jaw/cheek 0.88 -> 0.90 with wider head; ear
0.071 -> 0.062; hair volume 0.038 -> 0.047 with 0.026 fringe
asymmetry and 0.035 quiff forward; collar band 20mm -> 8mm.

## v5 verification — what is left

"Fixed" = formula/construction changed + pure-Python test passes;
visual confirmation requires Bruk's Blender rebuild (no Blender
here). 53 tests pass (9 new V5StyleTests), py_compile clean.
Hand/finger code untouched (Bruk-approved); V3 hand ratio tests
still lock it.

| Gap | Status | What remains |
|---|---|---|
| G28 hair masses | Fixed by construction, visual pending | Mass overlaps may show seams at some angles; long/buzz styles, hair strand facets still Phase 3 |
| G29 eyes/brows | Fixed (numbers), visual pending | Almond eye is flat prism; gaze/blink still Phase 4 shape keys |
| G30 nose | Fixed (numbers), visual pending | No nostril detail (style-appropriate) |
| G31 mouth | Fixed (numbers), visual pending | Teeth/tongue still to come |
| G32 jaw/chin | Fixed (numbers), visual pending | Face identity sliders still Phase 2 remaining |
| G33 ears | Fixed, visual pending | Inner ear still shadow shape |
| G34 crew neck | Fixed (numbers), visual pending | Collar styles (V/henley/jacket) Phase 3 |
| G35 hem/shoulder/facets | Fixed by construction, visual pending | Pose-space shoulder/hem coverage Phase 3 |

## v5 purpose comparison

| Purpose | v4 | v5 |
|---|---|---|
| Own measurements | Face landmarks | + iris, chin, brow slope, hair-mass parameters as named fields |
| Wardrobe auto-built | Hair volume/tail/bun | + fringe/quiff/taper/sideburn/back-drop calculated per style; crew collar + hem band from ease constants |
| Stylized realism (board) | Features inset but undersized; hair cap | Board-bold features; hair silhouette breaks from skull measurably (asymmetry/quiff tests) |
| Deterministic / AI-callable | 13-step plan | Unchanged contract; spec unchanged |
| Inspectable | G20–G27 checklist | G28–G35 checklist; step 12 reports fringe/quiff/collar/hem numbers |

Verdict: v5 keeps everything Bruk approved (hands, proportions,
coverage) and attacks the remaining cap-hair + timid-face problem.
Remaining: shape-key expressions, layered jacket outfit, more
hairstyles, age skin/posture, animation (Phases 2–4), and Bruk's
visual gate — especially fringe diagonal, quiff silhouette, eye
alertness, and crew neck.

---

# v6 — v5 screenshots vs board (continuous hair, collar/hem coverage)

Evidence: Bruk's v5 front + top/side screenshots vs the design
board. Face improved (alert eyes, brows, mouth, jaw — kept as-is).
Hands LOCKED, untouched. Hair got WORSE: the v5 overlapping masses
read as a grey boxy helmet/hat with visible chunk seams, side/back
chunks protruding, too tall/wide, fringe a slab. Board hair is ONE
continuous sculpted surface: width only ~1.06x head width, height
above crown ~0.14-0.18 head height, front volume ahead of the
forehead, sides close to the head, diagonal swept hairline,
temples recessed, sideburn points, back dropping to the nape.

## Gap table G36-G40 (v5 screenshots vs board)

| # | Flaw | Root cause (measured) | v6 fix |
|---|---|---|---|
| G36 | Hair = boxy helmet with chunk seams; side/back chunks protrude | 5 overlapping masses (top/fringe/2 sides/back), each capped; seams + silhouette steps where chunks intersect; quiff 0.20 HH too tall | ONE continuous lofted mesh: angle-varying rings hairline->crown from a pure-Python profile function; volume 0.16 HH; width 1.065x head; underside tucked into head; no chunk objects |
| G37 | Fringe slab; front facets washed grey | Fringe wedge front plane 9mm+ ahead of forehead, flat; hair #2b1d12 with default specular under viewport light | Fringe is the loft's front edge (diagonal via angle profile, ~2mm proud); darker hair default #1f140d, roughness up / specular down on hair material |
| G38 | Skin ring visible inside collar | Neckline clearance 16mm + collar 12mm over neck; torso top cap disc radius 1.45x neck at neck base poked through shirt slope | Neckline clearance 7mm, collar rib 5mm, collar-base ring (neck+22mm) low overlapping shirt slope; torso top ring 1.22x neck, torso loft open at top (no skin disc) |
| G39 | Shirt hem side points; skin patches at hips | Hem band corner + steep taper; thigh skin outer (hip_x + 1.04 thigh_r = 0.172) coincided with pants-leg outer (0.96x pants thigh_r -> 0.172) and exceeded shirt hem (0.161) — thigh poked through pants leg top | Hip ring in shirt (side runs straight hem->hip, taper hip->waist); pants leg top radius factor 1.0 (outer 0.176, +4mm over thigh skin); validations: hem outside pants hip, pants leg outside thigh, shirt outside waistband at its top |
| G40 | Hair silhouette oversized vs board | Cap width 1.088x head, volume 0.20 HH, quiff forward 0.17 HD | Width 1.065x, volume swept 0.16 / short 0.07 / ponytail 0.11 / bun 0.12 HH, quiff forward 0.13 HD; profile tests bound width/height/continuity |

## v6 hair profile (the construction, wardrobe.py)

`hair_edge_profile(style, theta)` — theta 0 = front centre,
+/-90deg = sides, 180deg = back — returns (edge height as
fraction of head height above chin, edge radius factor) via
smoothstep interpolation over control angles: front 0.80,
temple recessed 0.72 at 50deg, sideburn dip 0.64 at 65deg,
above-ear 0.67 at 85deg, back/nape 0.48. Diagonal fringe =
asymmetric offset `-asym/2 * sin(theta) * frontness` (swept and
ponytail only; short/bun symmetric, edge higher/tighter).
`hair_surface_points(m, hair)` lofts 16 angles x rings
(edge -> crown, crown rings offset forward/up at front for quiff,
flattening to back) + tucked underside ring. Adjacent-angle
deltas are bounded by construction and tested — no chunk jumps.
Same continuous base for swept/short/ponytail (+tail)/bun (+bun).

## v6 verification — what is left

"Fixed" = formula/construction changed + pure-Python test passes;
visual confirmation requires Bruk's Blender rebuild (no Blender
here). 60 tests pass (7 new V6HairCoverageTests), py_compile
clean. Hair mesh topology verified in pure Python by replicating
the builder faces: 114 verts, 128 faces, closed manifold (every
edge paired), positive signed volume, for all 4 hair styles.
Hand/finger code untouched (locked); v5 face untouched.

Adult swept numbers: hair width 1.066x head width, height 0.16
HH above crown, fringe asymmetry 13.4mm at +/-45deg, front edge
1mm ahead of head half-depth plane (was 9mm+ slab). Collar:
neckline clearance 7mm, rib 5mm (was 16/12mm). Coverage: hem
5mm outside pants hip, pants leg 3.6mm outside thigh skin
(was 0.0 — coincident). Child collar clamp fixed (collar was
above the chin; now 12mm below, ring heights ordered).

| Gap | Status | What remains |
|---|---|---|
| G36 hair chunks/helmet | Fixed by construction (one continuous loft), visual pending | Facet flow is ours; strand/clump detail, long/buzz styles Phase 3 |
| G37 fringe slab/grey | Fixed (edge fringe, darker matte hair), visual pending | Viewport lighting still Bruk-side; check front facets |
| G38 collar skin ring | Fixed (numbers + torso disc removed), visual pending | Pose-space neck/collar intersection Phase 3 |
| G39 hem points/hip skin | Fixed (hip ring + pants leg clearance), visual pending | Pose-space hem coverage Phase 3 |
| G40 hair oversized | Fixed (1.066x width, 0.16 HH), visual pending | Per-character hair identity sliders later |

## v6 purpose comparison

| Purpose | v5 | v6 |
|---|---|---|
| Own measurements | Hair-mass parameters | + angle profile function; spec asymmetry is measured from the profile the mesh uses |
| Wardrobe auto-built | Masses from parameters | Hair surface points calculated in pure Python, builder only lofts them |
| Stylized realism (board) | Chunky helmet hair (worse) | One continuous sculpted surface at board ratios; face kept |
| Deterministic / AI-callable | 13-step plan | Unchanged contract; step 12 reports hair width/objects + collar clearance |
| Inspectable | G28-G35 checklist | G36-G40 checklist; continuity/width/coverage proven by tests before Blender |

Verdict: v6 admits the v5 hair approach failed and replaces it
with the board's actual construction — a single continuous
surface — at board size, plus the two coverage leaks the
screenshots exposed. Remaining: shape-key expressions, layered
jacket outfit, more hairstyles, age skin/posture, animation
(Phases 2-4), and Bruk's visual gate (front + side/top).

---

# v7 — outfit redesign (board outfits vs v6 screenshots)

Evidence: Bruk's v6 front + back screenshots vs the design board.
Bruk: "also the top and pants are not it." Hands LOCKED, face kept.
Board outfits are LAYERED and specific: adult male = open dark
jacket (lapels, long sleeves, cuff) over white tee + blue jeans +
white sneakers; adult female = white tee TUCKED + belt with buckle
+ blue jeans + white sneakers; child = open red hoodie over tee +
blue shorts above knee + sneakers; older male = brown jacket over
dark top + brown trousers; older female = purple open cardigan
(3/4 sleeves) over dark top + long dark skirt + flats. Common
construction cues: short tee sleeves end mid-upper-arm (skin
forearm), crew collar is a band ON the shirt, jacket front is two
open panels with the inner tee visible centre-front, jeans have
waistband + belt + buckle + fly + pocket arcs + tapered legs +
cuff, sneakers are white with a contrasting sole + toe cap.

## Gap table G41-G48 (v6 screenshots vs board)

| # | Flaw | Root cause (measured) | v7 fix |
|---|---|---|---|
| G41 | Top = long-sleeve armor torso, one garment, no layering | Single ShirtSpec: long sleeves to wrist, one colour; no top_style in spec | Outfit system: top_style tee/jacket_tee/hoodie/cardigan; tee = short sleeves mid-upper-arm; outer = open front panels (measured opening + lapel/front band) over inner tee, layer offset > tee (no z-fight), long sleeves + cuff (jacket/hoodie) or 3/4 (cardigan), hood mass (hoodie) |
| G42 | Floating choker collar ring + skin ring inside it | Collar rings shrink neck+22mm -> neck+7 -> neck+5 while torso top ring is 1.22x neck at neck_base: shirt cone crosses inside the torso top ring, skin pokes through as a ring; collar reads detached | Integrated crew collar: tee loft slope -> neckline (neck+6mm) -> collar band (neck+8 -> neck+6, 14mm tall) in ONE mesh; torso top ring reduced to 1.08x neck and lowered; collar clearance tested 4-10mm |
| G43 | Flared skirt hem | Hem 40mm below hip at hip width + flare, waist far narrower: steep cone to a wide band over narrower pants | Hem at hip -15mm, no flare, ease 6mm, straight side hem->hip->waist; jacket hem at hip; tucked option (tee disappears into waistband, belt visible — board female) |
| G44 | Pants = plain tubes, no waistband/belt/pockets/taper detail | PantsSpec has pelvis + leg radii only; waistband is a hidden ring under the shirt | bottom_style jeans/shorts/skirt; jeans: waistband + belt band + buckle + fly strip + pocket arcs + thigh->knee->calf->ankle taper + cuff band; shorts above knee + hem band; skirt A-line waist->hip->hem, length param knee/midi/long |
| G45 | Shoes plain dark blobs | One colour upper+sole, no toe cap/collar | Sneakers: upper + contrasting sole + toe-cap overlay + ankle collar band; colours top/inner_top/bottom/belt/shoes/sole/trim, legacy shirt/pants colours mapped |
| G46 | Skin patch poking through back of hair (v6 back shot) | Hair ring t=0.55->0.78 shrinks radius 0.97->0.73 of head half-depth while head back extent at z 0.86-0.95 HH is 0.96->0.77; quiff centre-forward shift also pulls back points forward: interpolated hair surface crosses inside skull at back-upper quadrant | Back edge radius controls up (1.06-1.08), upper-ring shrink gentler (0.98/0.80/0.48), quiff forward shift applied per-point by frontness only (back points unshifted); pure-Python test: hair back extent > head back extent at every ring height |
| G47 | No outfit choice in spec; examples all same blue top/dark pants | Spec has colours only | top_style/bottom_style/tucked/skirt_length validated enums in measurements; examples rebuilt as board outfits (hero jacket+jeans, female tucked tee+belt+jeans, child hoodie+shorts, elder brown jacket, + elder female cardigan+skirt) |
| G48 | Plan steps named for old garments | 07_shirt/08_pants | 07_top/08_bottom/09_shoes, still 13 steps, wardrobe still depends on 01_measure only |

## v7 outfit construction (wardrobe.py)

Every garment is a pure-Python spec of measured dims + named ease:
`TeeSpec` (rings hem->hip->waist->rib->chest->shoulder->slope->
neckline->collar, short-sleeve length/radii), `OuterSpec` (panel
rings = tee rings + LAYER_OFFSET, opening half-width per ring,
lapel width, sleeve length/radii/cuff, hood dims), `TopSpec`
(style + inner + outer), `BottomSpec` (waist/hip/seat/crotch,
waistband/belt/buckle/fly/pocket dims, leg radii + cuff, shorts
hem, skirt rings + length), `ShoeSpec` (+ sole/toe-cap/collar).
Builder only lofts/panels these numbers. Coverage validations:
outer offset > tee everywhere, collar clearance bounded, hem
overlap or tucked-inside-waistband, belt outside waistband,
jeans taper ordering, shorts hem above knee, skirt hem below
knee, no skin gap at waist/hip.

## v7 verification — what is left

"Fixed" = formula/construction changed + pure-Python test passes;
visual confirmation requires Bruk's Blender rebuild (no Blender
here). 71 tests pass (11 new V7OutfitTests), py_compile clean.
Hand/finger and face code untouched.

Adult hero numbers: tee sleeve 0.167m (55% upper arm), jacket
sleeve 0.546m to wrist, panel opening 50-85mm half-width by ring,
layer offset 11mm, collar clearance 6/8mm, hem at hip-15mm
(jacket hip-5mm), jeans thigh/knee/calf/ankle radii
93/63/66/51mm, belt 24mm + 45mm buckle, fly/pocket strips,
sneaker sole 13mm + toe cap 32% length. Child hoodie+shorts:
shorts hem 80mm above knee. Elder female cardigan sleeve 0.388m
(3/4), long skirt hem 60mm above ankle. Hair back extent now
outside skull back extent at every ring + interpolated sample
(pure-Python replication of head profile, G46 test).

| Gap | Status | What remains |
|---|---|---|
| G41 layered tops | Built (tee/jacket/hoodie/cardigan panels), visual pending | Panel drape is rigid loft; pose-space panel/arm intersection Phase 3 remaining |
| G42 choker/skin ring | Fixed by construction (integrated collar, torso top shrunk), visual pending | Neck bend intersection later |
| G43 skirt hem | Fixed (hip hem, no flare, tucked option), visual pending | Hem swing in pose later |
| G44 bottoms detail | Built (jeans/shorts/skirt + belt/fly/pockets/cuff), visual pending | Belt only built when tucked (hidden otherwise); stitching is trim strips, not texture |
| G45 sneakers | Built (sole/toe cap/collar), visual pending | Laces not modelled (style-appropriate) |
| G46 hair back patch | Fixed (back radius/shrink/frontness shift + test), visual pending | Strand/clump detail later |
| G47 outfit spec/examples | Done (validated enums, 5 board examples) | More variants (joggers/dress/V-neck) Phase 3 remaining |
| G48 plan steps | Done (07_top/08_bottom/09_shoes, 13 steps) | — |

## v7 purpose comparison

| Purpose | v6 | v7 |
|---|---|---|
| Own measurements | Body/face/hair profile | + outfit style selections as validated spec fields |
| Wardrobe auto-built | Shirt/pants/shoe shells + ease | Layered garment specs: tee/outer panels/bottoms/sneakers, every dim body + named ease/offset |
| Stylized realism (board) | Armor top + tube pants ("not it") | Board outfits: open jacket/hoodie/cardigan over tee, belted jeans, shorts, long skirt, sneakers |
| Deterministic / AI-callable | 13-step plan | Same contract; outfit = 4 spec fields + colours, legacy specs still build |
| Inspectable | G36-G40 checklist | G41-G48 checklist; step 12 reports outfit styles, sleeve/hem, layer/belt/tuck clearances |

Verdict: v7 replaces the single-shell clothing with the board's
actual outfit construction, calculated from the same measurements,
and fixes the three v6 screenshot leaks (hair back patch, choker
collar, skirt hem). Remaining: Bruk's visual gate (all 5 example
outfits), shape-key expressions, pose-space garment validation,
more garment/hair variants, age skin/posture, animation.

---

# v8 — detail pass (Bruk: "increase the poly and details, use the reference!")

Evidence: v7 base approved as the base; design board zoomed:
smooth-shaded stylized realism (not flat facets), hair with strand
groove flow, modelled eyes (iris/pupil/highlight, eyelid crease),
nose/lips/ears with inner detail, clothing with seams, stitching,
buttons/zipper, belt loops, pockets, shoe laces/eyelets/sole
detail. Hands/fingers LOCKED — shape unchanged at every level;
nails deliberately SKIPPED (surface detail on the locked shape
risks reading as a shape change; revisit only with Bruk's OK).

## Gap table G49-G56 (v7 base vs board detail)

| # | Flaw | Root cause | v8 fix |
|---|---|---|---|
| G49 | Flat-shaded facets everywhere; board is smooth | use_smooth=False on every mesh | Smooth polygons + WeightedNormal smooth-by-angle (38-50deg by level, defensive try/except); hems/lapels stay crisp |
| G50 | Low ring/side counts (16/10) silhouette steps | Fixed TORSO/GARMENT/LIMB constants | detail_level low/medium/high -> DETAIL_DENSITY table: torso/garment/head/hair 16->24/32 sides, limbs 10->16/20, hair rings 6->9/12, panel cols 9->13/17, ring subdiv 1/2/3; examples high, default medium |
| G51 | Face features plain (iris disc, no nostrils/crease) | v5 bold shapes, no micro-detail | Iris ring+pupil+highlight, eyelid crease, nostrils, philtrum ridges, ear helix (high), collarbones; extra head levels chin/jaw/cheek |
| G52 | Hair one smooth cap surface, no strand flow | Continuous loft, no surface detail | 5-7 darker groove strips following hair_surface_points with sweep drift; ponytail grooves, bun twist; hair sheen material |
| G53 | Clothing flat colour shells | Panels/jeans without seams/hardware | Jacket zipper teeth+chest pocket+seam strips, tee hem/sleeve stitch, jeans orange stitch (waistband/outseam/hem)+belt loops+rivets, hoodie drawstrings+aglets, cardigan buttons, skirt/shorts stitch |
| G54 | Shoes plain upper/sole | No laces/eyelets/tread | Cross laces+eyelets, heel counter, tread strip, toe stitch |
| G55 | Limbs/torso sparse rings, joint shaping weak | 4 sections per limb | 6 shaping sections per limb (deltoid/biceps/elbow, forearm belly/wrist, thigh/knee, calf/ankle) + subdiv; torso rib/upper-chest rings; neck taper rings |
| G56 | Materials one roughness; no poly budget | Single 0.85 roughness, no counts | Per-material roughness, skin subsurface, hair sheen, glossy eyes/metal; step 12 reports detail_level, density, per-object verts/faces + totals |

## v8 verification — what is left

78 tests pass (7 new V8DetailTests: validation/default, density
monotonic + board targets, poly estimate growth, feature counts/
scale, hair density flow, examples high, measurements unchanged
by detail level incl. locked hand dims). py_compile clean.
Estimated main-loft faces (pure-Python estimate): low ~1,280 ->
medium ~3,624 -> high ~6,896 (~5.4x low->high) before micro-detail
objects (grooves/stitch/laces/buttons add ~100 small objects at
high); step 12 reports ACTUAL per-object counts in build_report.
Visual pending Bruk's rebuild: smooth-by-angle quality, groove/
stitch placement, lace fit. Left: nails (skipped, locked hands),
texture-level stitching, shape keys, pose-space validation.

## v8 purpose comparison

| Purpose | v7 | v8 |
|---|---|---|
| Own measurements | Body/face/outfit | + detail_level as validated spec field; density table is the poly budget formula |
| Wardrobe auto-built | Layered garment specs | + measured micro-detail (stitch/groove/button/lace sizes scale with body) |
| Stylized realism (board) | Correct base, flat facets | Smooth-shaded, denser, strand/seam/hardware detail like the board |
| Deterministic | 13 steps | Same; step 12 poly report makes density auditable |

---

# v9 — polish (v8 screenshot + board resent as emphasis)

Evidence: v8 screenshot (jacket+tee+jeans reads, but flat facets,
tee to crotch, collar chunks, floating stitch line, orange pocket
sticks, cap hair) and the board resent: rolled jacket sleeves,
stylized ~6.5-7 head proportions with substantial quiff, straight
jeans, chunky sneakers, angular eyes/very thick brows/strong jaw.
Hands LOCKED.

## Gap table G57-G64

| # | Flaw | Root cause (diagnosed) | v9 fix |
|---|---|---|---|
| G57 | Smooth shading not reading; big flat facets at detail high | **v8 never built**: stray module-level `_density(ctx)["garment_sides"]=16` crashed blender_build at import (ctx and _density undefined there), so the opened .blend was the previous v7 build. Secondary: WeightedNormal keep_sharp + FACE_AREA_WITH_ANGLE at 38deg can re-facet | Line removed; AST regression test (no module-level _density/ctx). Shading policy table (measurements.SHADING_POLICY): all polys use_smooth, clear custom split normals, Blender 4.1+ shade_smooth_by_angle defensive with plain-smooth fallback, NO WeightedNormal; boxes stay flat. Panel/tee/bottom/sleeve rows subdivided |
| G58 | Tee hangs below jacket to crotch, white panel too long/wide | Inner tee used plain-tee hem (hip-15mm), jacket hem hip-5mm: tee below jacket | Inner tee hem at belt line (waist-5mm, waist dims, no hip ring), jacket/hoodie hem hip-25mm: inner above outer by ~145mm (hero). Opening factors curve in at waist (0.22 chest-half) and V to neck (0.48); lapel 28->38mm |
| G59 | Black collar chunks floating at neck sides | Collar arc ends at 55/305deg, radius neck+20mm, 16mm tube, over the tee slope inside the opening | outer_collar_points(): ends land on panel slope front edge (opening[-1], slope z), slimmer tapered tube (10mm ends) |
| G60 | Blue stitch line floating across tee waist; buckle on tee front | Waistband stitch band radius waist+8.5mm > tee waist ring waist+6mm: poked through tee front. Fly trim tube 18mm wide read as buckle/stick | belt_visible() gates belt/buckle/waistband stitch/belt loops/rivets (tucked or hem above waistband only; hero false). Fly 8mm flush stitch material. Tee stitch at actual hem, stitch_light |
| G61 | Orange pocket sticks poking diagonally | Pocket tube (12mm, trim) at fixed depth factors up to ~11mm proud of pelvis ellipse | pocket_points() solves ellipse y at each x (+1.2mm), 7mm stitch tube flush |
| G62 | Hair short cap, fringe/grooves invisible | Swept volume 0.16 HH, asym 0.09 HH, groove radius 1.6mm | Volume 0.18 HH, asym 0.13 HH (fringe ~20mm at +-45deg), width 1.075x, groove radius 2.6mm/offset 2.8mm |
| G63 | Board proportions/sleeves not matched: 7.5 heads, full sleeves, skinny-ish jeans | Realistic head units; jacket sleeve to wrist; ankle 0.78x calf | proportion_style realistic/stylized (adult 7.5/6.8 heads, child table scaled; landmarks/face/hair recompute, examples stylized). outer_sleeve full/rolled: rolled = below elbow + 45mm cuff, forearms show (hero+child). Jeans straight: knee 0.74x thigh, ankle 0.88x calf. Chunky sneakers: sole 20mm, wider/taller |
| G64 | Face softer than board | Brow 0.055 HH, eye 0.23 HW roundish, nose 0.26 HW trapezoid, neutral mouth slit | Brow thickness 0.066 HH / width 0.29 HW, eye 0.24 HW x flatter rectangle, nose 0.24 HW + refined tip section, jaw 0.88, neutral mouth corner lift 0.18 |

## v9 verification — what is left

89 tests pass (11 new V9PolishTests: AST crash regression, shading
policy, hem order/opening curve, collar ends, belt/stitch
visibility, pocket ellipse flush, rolled sleeve/straight jeans,
proportion styles both + hand ratios locked, hair fringe/volume/
grooves, face board read, examples stylized/rolled). py_compile
clean. Hero numbers (stylized, rolled): 6.8 heads, head 262mm,
tee hem z1.063 vs jacket hem z0.918, openings 46/44/38/44/55/68/
82mm, sleeve 349mm rolled (vs ~546 full), belt_visible=False.
Visual pending Bruk's rebuild — FIRST confirm the build actually
runs (STEP lines + BUILD OK; v8 crashed silently into old blend):
smooth shading, rolled cuff, tee/jacket hem order, collar ends,
no floating stitch/pocket sticks, bigger head/quiff read.
Left: shape keys, pose-space validation, nails (locked hands).

## v9 purpose comparison

| Purpose | v8 | v9 |
|---|---|---|
| Own measurements | + detail_level | + proportion_style + outer_sleeve as validated fields; shading policy is a table |
| Wardrobe auto-built | Layered + micro-detail | Hem order/opening curve/collar ends/belt visibility/pocket ellipse all measured functions |
| Stylized realism (board) | Base approved, detail unseen (build crash) | Board proportions (6.8 heads), rolled sleeves, straight jeans, chunky sneakers, angular face, substantial quiff |
| Deterministic | 13 steps, poly report | Same; step 12 reports proportion/sleeve/belt_visible/hem_order/shading policy |

---

# v9.1 — builder crash fix (Blender 5.1.0 traceback)

Bruk's build reached STEP 02 and crashed:
`step_02_body -> _detail(Collarbone) -> apply_rig ->
ctx["armature"] KeyError`. Root cause: v8 micro-detail objects
(collarbones step 02; iris ring/pupil/highlight/crease/helix/
nostril/philtrum step 03) call `_detail` -> `apply_rig`, but the
armature is only created in step 05. Pre-v8, steps 02-04 only
recorded weight plans and step 06 rigged them; `_detail` broke
that contract. Audit of all `_detail`/`apply_rig` calls: steps
02-03 pre-rig (crash), steps 07-10 post-rig (fine), step 06
drains plans.

Fix (deferred rigging, no silent unrigged objects):
`apply_rig` consults pure `measurements.rig_queue_action` —
no armature yet => queue in `ctx["pending_rig"]` with the weight
plan PRESERVED (not popped); step 06 rigs queue then remaining
plans and raises if anything is left; step 12 verifies every
mesh has an Armature modifier pointing at the rig and raises
listing any unrigged objects (`unrigged_objects` in report).
Duplicate calls are no-ops (`already_queued`/`already_rigged`).

Also fixed/audited for Blender 5.1:
- Latent `LIMB_SIDES` NameError in step 04 (palm/foot) — would
  have been the next crash; now `_density(ctx)["limb_sides"]`.
- Materials: Principled node found by type (`BSDF_PRINCIPLED`),
  inputs set via `_set_bsdf_input` trying current + legacy names
  (Subsurface Weight/Subsurface, Specular IOR Level/Specular,
  Sheen Weight/Sheen), `use_nodes` guarded, material assignment
  guarded — cosmetic failures never crash the build.
- `shade_smooth_by_angle` checked with `getattr` (absent <4.1)
  with plain-smooth fallback; no WeightedNormal.
- Armature/edit-bone/vertex-group/modifier/save APIs reviewed:
  stable in 5.1, left as essential (fail loud, not cosmetic).

Verification: 92 tests pass (3 new V91RigOrderTests: decision
matrix, simulated step order 02->06 with weights preserved and
queue drained, AST/source audit of apply_rig/step06/step12 +
API hardening). py_compile clean. Blender not available here —
Bruk's rebuild must show STEP 01-13 + BUILD OK.

---

# v10 — pro clothing workflow, recreated procedurally

Bruk asked how Blender artists normally make clothes, then to
watch how they do it and recreate it in our style. Reference
workflow (standard character-art practice):

1. Duplicate the body faces the garment covers.
2. Offset along normals by ease: fitted 5-10mm, jacket 10-20mm.
3. Solidify 2-4mm for cloth thickness/rim at openings.
4. Copy/transfer the body weights exactly, so cloth and skin
   deform together; hand-fix only at joints.
5. Hide covered body faces (mask), keeping one ring of skin
   under collar/cuff/hem so openings never show a hole.
6. Verify in stress poses (arms down, elbow/knee bend, walk);
   fix poke-through with ease, weights, or masking.

## Gap table G65-G70 (our loft wardrobe vs pro workflow)

| # | Gap | Root cause | v10 fix |
|---|---|---|---|
| G65 | Torso garment weights disagreed with skin | Coarse z-band `_torso_weights` vs skin ring weights | `SKIN_TORSO_WEIGHTS` one source; garment rings take `torso_skin_weights_at(z)`, exact at skin stations |
| G66 | Pelvis shell rings at invented heights | crotch/seat/hip/waist rings shared no skin station | `bottom_shell_rings`: skin stations pelvis->waist + BOTTOM_EASE, crotch/waistband boundary rings |
| G67 | Shorts leg invented points/weights | 4 points, top weights thigh .8/hips .2 | `shorts_leg_stations` from shared thigh skin stations, identical fractions/weights, skin + LEG_EASE |
| G68 | Covered skin still rendered under cloth | No masking; every poke-through showed | `covered_skin_mask` spec + Mask modifier per skin object, MASK_KEEP_RING (15mm) of skin kept inside collar/cuff/hem/skirt edges |
| G69 | Ease/thickness scattered literals | Solidify 0.003 hardcoded in 9 places; ease ranges unproven | `GARMENT_EASE` table (tee 6, sleeve 8.5, jacket 17, bottom 6, leg 7mm), `_solidify()` one CLOTH_THICKNESS (3mm) |
| G70 | No pose-space garment proof | Phase 3 step 5 queued since v7 | `pose_stress_audit`: arms down, elbow 120, knee flexion 46 (gait), hip swing 25, torso bend/twist, shoulder yoke — clearance = ease - thickness - sag - bend chord loss, all > 0 |

Already pro-shaped before v10 (kept): sleeve and pants legs
shared skin stations/weights (v9.2/frame_0632 fixes), shoulder
yoke + graduated cap weights, lapels/pockets/stitch as detail
layer on the shell.

## v10 verification — what is left

164 tests pass (4 new GarmentShellTests: ease table in pro
ranges + equals the constants used; shells for every top x
bottom x 5 bodies — clearance > thickness, weight diff exactly
0, pelvis shell heights are skin station heights, stress poses
> 0; mask keeps edge ring per style; builder source audit for
shell/mask/solidify/step-12 wiring). py_compile clean. Blind
build: no Blender here, so Mask modifier behaviour + shell look
need Bruk's rebuild screenshot (arms-down close-up + full body).
Left: cloth drape/wrinkle sculpting, corrective shape keys,
Marvelous-style pattern simulation — style-appropriate to skip
for low-poly story characters; shells + masking remove the
poke-through class those tools also fight.

## v10 purpose comparison

| Purpose | Before | v10 |
|---|---|---|
| Own measurements | Garment dims = body + ease | Same, plus shells derived from our own skin stations — still no foreign mesh |
| Wardrobe auto-built | Lofts per garment | Offset-shell system: duplicate stations, ease table, thickness, weight transfer, mask, stress audit |
| Stylized realism | Detail layer on lofts | Detail layer unchanged on shells; covered skin hidden like pro builds |
| Deterministic | 13 steps | Same; step 12 reports garment_shell + pose_stress + masked verts and fails if any clearance <= 0 |

## v10.1 — mask inversion (Bruk screenshot)

Chest/shoulders good, but forearms were grey cones to tiny
hands and shins/ankles missing. Root cause was NOT the mask
bounds: Blender's Mask modifier SHOWS its vertex group by
default and hides everything else. Our group is the covered
skin, and `invert_vertex_group` was never set — so covered
skin stayed and exposed forearm/shin skin was hidden, exactly
backwards. Fix: `mod.invert_vertex_group = True`, plus
`covered_skin_mask_audit` proving every mask boundary stops
exactly MASK_KEEP_RING (15mm) inside cuff/hem/collar/crotch
and exposed forearm/shin length > 0 for every top x sleeve x
bottom x skirt-length x body; step 12 gates on it. Child
rolled-hoodie/shorts case: 90% of forearm exposed, whole shin
exposed. 165 tests pass. Visual gate: Bruk rebuild full body.

---

# v11 — TRUE artist extraction (Bruk inspection)

Bruk used `--inspect-garments`, looked at the shirt and pants
beside the character, and said they were not made using the
method Blender artists use to create clothes. He was right:
v10 "shells" were calculated lofts whose rings mimicked the
duplicate-faces numbers. Reference workflow (same as v10
research): select the body faces a garment covers, duplicate
them into a separate object, offset along normals by ease
(Alt+S), Solidify 2-4mm, copy/transfer the body vertex
weights, hide covered skin keeping one ring under edges,
verify in stress poses. v11 does that literally to our own
skin meshes; no foreign mesh, measurements still drive every
region/ease.

## Gap table G71-G76 (v10 shells vs artist method)

| # | Gap | Root cause | v11 fix |
|---|---|---|---|
| G71 | Shirt body was a calculated ring loft | `_torso_rings` invented rings at landmarks + ease | `Tee` extracted: Torso skin faces hem->neckline duplicated, normal-offset TEE_EASE+2mm (overlap clearance vs bottom), weights copied from torso skin; neckline/hem openings are region boundaries, collar band detail over rim |
| G72 | Outer panels were an angle-grid loft | Panel grid from OuterSpec rings/openings | `OuterPanel.L/R` extracted: this side's torso faces at jacket ease (17mm), front-opening wedge faces NOT selected = the V cut; lapel/front band remains detail strip |
| G73 | Sleeves were station lofts | sleeve_stations radius = skin + ease, rebuilt geometry | `Sleeve.L/R` extracted: UpperArm (+Forearm) faces shoulder->cuff fraction incl. shoulder cap faces, normal-offset sleeve ease, arm weights copied |
| G74 | Pelvis/shorts/jeans legs were shell lofts | bottom_shell_rings / shorts+pants leg stations | `Bottom` extracted torso faces crotch->waist (incl. bottom cap = crotch closure); `BottomLeg.L/R` extracted thigh (+shin) faces hip->hem, LEG_EASE with KNEE_LEG_EASE near knee per vertex, leg weights copied |
| G75 | Weights "transferred" by formula | torso_skin_weights_at interpolation, station matching | `_skin_vertex_weights` reads actual skin vertex groups; `copy_vertex_weights` duplicates them verbatim per duplicated vertex (diff exactly 0) |
| G76 | No proof extraction happened | Step 12 audited spec numbers only | `_extract_garment` records duplicated face/vert counts per piece, fails loudly on empty selection (no loft fallback); step 12 reports garment_extraction + extracted_garments and gates on it; inspect-garments copies are the extracted pieces |

## v11 verification — what is left

175 tests pass (5 new GarmentExtractionTests: plan pieces/
sources/ease for every top x bottom x 5 bodies; region
selection cuts neckline/hem/jacket-V/cuff/pants-hem;
synthetic skin-face selection non-empty for every outfit and
panel < tee; normal offset + weight-copy identity + knee
ease profile; builder source audit for polygon duplication,
normal offset, weight copy, step-12 gate, inspect tracking).
py_compile clean. Blind build: no Blender here, so Bruk's
`--inspect-garments` rebuild screenshot is the visual proof —
shirt/pants beside the character should now show skin-face
topology (same rings/sides as the body) pushed out by ease.
Simulation of torso face selection (synthetic rings): e.g.
child hoodie/shorts Tee 576 faces, OuterPanel 389/side,
Bottom 448; adult jacket/jeans Tee 576, panel 371/side.

Honest loft leftovers (detail/style pieces with no skin
surface under them, modelled separately by artists too):
collar band, shoulder-yoke bridge (trapezius/deltoid
junction; torso skin has no armhole topology, so armhole =
torso/sleeve overlap bridged by the yoke), lapel/front band,
waistband/belt/buckle, pockets/fly, stitch strips,
hood/drawstrings, skirt flare, shoes. Still skipped by
design: cloth drape/wrinkle sculpting, corrective shape
keys, Marvelous pattern sim.

## v11 purpose comparison

| Purpose | v10 | v11 |
|---|---|---|
| Artist method | Mimicked numbers with lofts | Duplicate actual skin faces, normal offset, Solidify, copy weights, mask |
| Own measurements | Garment dims = body + ease | Regions/ease still measured; geometry is our own skin, auto-fits every body |
| Wardrobe auto-built | Shell lofts per garment | Extraction plan per outfit; detail layer unchanged on top |
| Deterministic | 13 steps, spec audits | Same; step 12 also gates duplicated-face counts |

---

# v12 — reusable cloth, Sebastian Lague artist workflow

Bruk inspected the v11 shirt beside the character and rejected it
again: extraction alone still read as the same long, pinched coat
with shoulder-pad yokes, box pockets, a hood lump and a flat inner
tee slab. The missing part was not another loft. It was the rest of
the artist's hand-finishing workflow.

Reference watched for this iteration: Sebastian Lague, RPG E06
"Clothes" (transcript supplied in the task brief). The artist steps
that matter, in order:

1. Select the body vertices/faces the garment region covers.
2. `Shift+D` duplicate, `P` separate into a new garment object.
3. Give the separated cloth its own material.
4. `Alt+S` fatten along normals so cloth sits off the body.
5. Smooth vertices — duplicated body topology is relaxed into cloth,
   not left as a hard offset copy of the skin silhouette.
6. Flatten the top ring (`S`, `Z`) so waist/neck/hem edges are level.
7. Extrude the top ring and scale it inward, bridging cloth back
   toward the body instead of leaving a floating open shell edge.
8. Manually fix intersections where cloth and body fight: armpit,
   shoulder, front/back, crotch. Ease is local there, not uniform.
9. Weights are inherited from the body; only the brim is retargeted
   by hand (hip weight 1.0 with leg weights around 0.2-0.3) so the
   waistband/brim follows the pelvis instead of tearing with a leg.
10. Add a shape key that shrinks the covered body under the clothes,
    so remaining intersections disappear under the garment.

Board reference for the inspected build: child in a red hoodie and
shorts. The hoodie is hip-length, relaxed through the waist, sleeves
rolled below the elbow, hood resting small and flat behind the neck;
shorts end above the knee. It is not a coat, has no shoulder pads,
no protruding box pockets, and the light inner tee has a shaped
chest/waist rather than reading as a grey slab.

## Gap table G77-G84 (v11 extraction vs artist cloth)

| # | Gap | Root cause | v12 fix |
|---|---|---|---|
| G77 | Garment was a hard offset copy of skin | Extraction + uniform ease, no vertex smoothing | `cloth.laplacian_smooth`: duplicated verts relaxed over garment adjacency, boundary lightly pinned |
| G78 | Open shell edges floated | No flattened ring, no inward rim bridge | Boundary loops detected; ring-like loops flattened on the garment axis; rim extruded inward to a skin bridge point |
| G79 | Intersections fixed with loft lumps | Shoulder yoke/pocket boxes/hood ellipsoid dominated silhouette | Local ease bumps at armpit/shoulder/crotch/front/back; yoke and box pockets removed; hood smaller/flatter |
| G80 | Coat length + pinched waist | Outer hem below hip; uniform ease preserved child waist pinch | Outer hem at hip; waist ease bump relaxes silhouette; opening narrowed |
| G81 | Inner tee read as slab | Flat front, uniform ease, wide opening | Chest/waist-shaped ease + smoothing + narrower front opening |
| G82 | Brim weights purely inherited | Waist/hem rim tore with nearest limb weights | Rim/brim weight retarget: hips 1.0, leg 0.25 on bottom brims; analogous anchored rims elsewhere |
| G83 | Covered body still intersected cloth | Mask only hid covered skin | `ClothShrink` shape key shrinks covered skin inward, retained with inverted mask |
| G84 | Cloth logic scattered in wardrobe/builder | Extraction contract and mesh finishing were separate ideas | New reusable `character_factory/cloth.py`: pure selection/fatten/smooth/flatten/rim/weights/shrink pipeline used by builder |

Verification target: pure tests prove garment vertices start as skin
vertices offset along normals and then smoothed, smoothing reduces
curvature energy, flattened rim loops exist and extrude inward,
brim weights are retargeted, and covered-body shrink moves only
covered vertices inward. Blender visual gate remains Bruk's
`--inspect-garments` child screenshot: shirt right, pants/shorts
left, character centre.

# v13 — connected cloth: one sewn mesh per layer

Bruk inspected the v12 shirt and pointed at the arm: the arm cloth
was separate from the torso cloth and not smoothly connected, so
the garment read as pieces stuck together, not one shirt. He was
right about the construction: v11/v12 extracted each piece as its
own object (torso tube, sleeve tubes closed by a shoulder cap fan,
outer panels, pelvis, leg tubes), so at the armhole two closed
surfaces merely intersected. A real shirt is one sewn mesh: torso
and sleeves joined at the armhole seam; pants are pelvis and legs
joined at the leg seam.

## Gap table G85-G90 (v12 pieces vs sewn garment)

| # | Gap | Root cause | v13 fix |
|---|---|---|---|
| G85 | Sleeve tube separate from torso cloth, step at armhole | Sleeve cap fan closed the tube; torso cloth had no armhole cut | Cut a real armhole in the torso cloth, remove the sleeve cap fan, bridge armhole loop -> sleeve ring with a quad strip (2 interpolated rings, slight outward bow) |
| G86 | Outer panels separate at back centre | Panels extracted per side, shared skin verts smoothed apart | Weld verts sharing skin source identity + ease, average position, blend weights |
| G87 | Pants legs separate from pelvis; thigh/shin and upper-arm/forearm tubes separate at knee/elbow | Segment tubes met at cap fans | Same sewing at legholes and at elbow/knee junctions: cut cap fans, bridge rings |
| G88 | Weight cliff chest -> upper arm at the seam | Torso weights vs sleeve weights met unblended | Seam loops lean toward the other side (chest/clavicle <-> upper arm; hips <-> thigh), bridge rings interpolate; max weight step <= 0.30 gated |
| G89 | Crease/step where bridge meets cloth | Bridge strip unsmoothed | Laplacian smoothing across the seam, pinned by distance from bridge; seam curvature after < before gated |
| G90 | Low-detail armhole cut merged into neckline/front opening | Ellipse reaches shoulder slope / front-top corner at coarse density | Never cut faces touching a pre-existing boundary vertex (shoulder-seam strip remains); pinch-vertex split only kept when it truly separates loops |

Layer plan (`wardrobe.garment_layer_plan`): `Tee` = torso +
sleeves (own short inner sleeves under an outer layer, ease nested
below the outer sleeve), `Outer` = panels + sleeves, `Bottom` =
pelvis + legs. Skirt stays a loft (flare has no skin surface to
bridge). Builder creates one object per layer, so
`--inspect-garments` shows a one-piece shirt and one-piece pants.
Step 12 gates every layer: single connected component, bridge
faces present, seam weight step and curvature bounds.

Verification: synthetic-skin tests build every layer for child/
adult/elder/female specs across detail levels and assert one
component from the faces themselves; a 180-combination sweep
(5 bodies x 4 tops x 3 bottoms x 3 detail levels) builds clean,
worst seam weight step 0.252, worst bridge edge 0.061m. Blender
visual gate remains Bruk's `--inspect-garments` screenshot,
specifically the armhole/shoulder join and leg/crotch join.
Honest leftovers unchanged: no cloth drape/wrinkle sculpting, no
corrective shape keys; seam is a smooth slope, not a tailored
armhole curve with easing.

## v14 armhole notch fix (2027-01-01, Bruk screenshot)

Bruk: "perfect but only that part is wrong" -- a notch/hole at
the top of the sleeve join, sleeve inset with a step, inner tee
showing as a white sliver. Root cause: the v13 armhole ellipse
(0.98/0.96 x deltoid+ease, centre drop 0.46) cut too large/high,
and seam smoothing pulled the bridge inside the torso slope.
Fix: armhole cut smaller/lower (0.88/0.85, drop 0.54) so torso
cloth overlaps the shoulder; 3 bridge rings bowed out to a
target radius (loop-radius interpolation + 7.5mm bulge, plus
4mm side bow on top/front/back sectors); bridge verts projected
back out to target radius after seam smoothing. Audit per seam:
surface_deviation_m (inward dip below target, gated <= 1.5mm),
max_bridge_edge_m (<= 0.085m, low-detail loop spacing), and
armhole_boundary_loops == 0 (only neck/hem/cuff/front/waist rim
loops remain open). 180-combination sweep: 435 layers, 0
failures, worst bridge edge 0.077m, deviation 0. Visual gate:
Bruk's inspect screenshot of the armhole join.

## v15 modular presets (2027-01-01, Bruk)

Bruk: modular so you can copy e.g. square-jawed-man head code
and paste it; systematic version welcome. Reference = his
own factory vision (own measurement model, AI-callable):
presets are data naming modules + params, modules are code
written once with a socket contract (MODULES.md: requires
frozen Measurements, provides geometry in its plan step +
weights, connects at measured sockets, bounded params).
Gap closed: character identity was copy-paste spec JSON with
no registry, no composition, no head-shape params (jaw/chin/
cheek/brow were formula-only). Now: `presets/*.json` registry
(square_jawed_man, round_face_woman, elder_man, child_hoodie),
`compose_spec` deep-merge + extends, `--preset` CLI, bounded
`spec["head"]` {jaw 0.65-1.25, chin 0.60-1.40, cheek
0.80-1.20, brow 0.50-1.60} applied in measure() with
silhouette caps (jaw <= 0.52 head width etc.). Verification:
193 tests pass; square jaw/head-width > round, chin likewise,
round cheek wider; unknown preset/module and bad overrides
fail in pure Python. Visual gate: Bruk `--preset
square_jawed_man` screenshot. Leftovers: no new head geometry
types yet (params reshape the existing head), expression
shape keys still later phase.

## Mobility lineup (Bruk, 2027-01-01)

Reference: Bruk's modular lineup picture + "it needs one more
old women and disabled man and women in wheel chair and in
cane". Board elder female (purple cardigan, long skirt, bun,
glasses) = `elder_woman` preset. Wheelchair/cane are mobility
MODULES, not new character code: `mobility/wheelchair` seated
pose (thigh horizontal, shin vertical, feet on footrests,
hands on push rims) + stylized chair prop; `mobility/cane`
standing slight lean, cane in right hand. Pose only — gait
and hand geometry locked. Verified pure: segment lengths
preserved by IK targets, wheels/casters/cane tip on ground,
seat below hip, hand exactly on cane handle (mobility_audit,
step-12 gate). Visual gate: Bruk builds the three presets.

## v17 — Low-Poly Character Customization Board (Bruk, 2027-01-01)

Reference studied panel by panel
(`Low-Poly_Character_Customization_Board.png`): 180cm standard
man, front/side/back + head close-up. Silhouette: ~7-head
stylized realism, faceted planes with smooth shading, blue open
shirt (collar, chest pocket, sleeves rolled below elbow) over
white tee, black belted trousers, white sneakers. Head: dark
swept hair with faceted volume/fringe, very thick straight
brows close to angular eyes, straight nose, strong square jaw,
small straight mouth, ears tucked. Panels: Face Types x4,
Nose Types x6, Eyebrow Types x4, Eye Types x6, Hair Types x7
(swept/quiff/curly/wavy/side-part/slick/long-ponytail),
Facial Hair x8, Accessories x5 (glasses/cap/sunglasses/
headphones/beanie), Expressions x8, Body Types x4
(slim/average/athletic/heavy), Clothing x6 (open shirt/
hoodie jacket/flannel/suit/puffer/tee), skin+clothing colour
palette swatches, material spheres (matte skin, fabric, grey
metal-ish), studio lighting x4 (warm key, blue rim, dramatic,
golden).

### Gap table G91-G102 (board vs factory before v17)

| # | Gap | Root cause | v17 fix |
|---|---|---|---|
| G91 | Only square/round/elder/child/standard head params; no named face types | Face identity was raw head numbers | `face_type` square/oval/round/long (+standard legacy) mapping to bounded jaw/chin/cheek/brow params, explicit `head` overrides win |
| G92 | One nose, one brow, one eye shape | Face features formula-only | `nose_type` x6, `brow_type` x4, `eye_type` x6: bounded param tables in measurements (width/projection/tip, thickness/arch/angle, size/iris/inset/lid), builder consumes measured dims |
| G93 | Hair swept/short/ponytail/bun/bald only | Board hair panel not adopted | + quiff/curly/wavy/side_part/slick/long: continuous-loft profiles + procedural extras (curl bumps, quiff mass, part groove, long back/side panels) |
| G94 | Facial hair none/moustache/beard/goatee only | Board panel x8 not adopted | + stubble/short_beard/full_beard/boxed_beard/chinstrap (legacy beard kept): jaw-shell wrap/length/thickness variants |
| G95 | Accessories glasses/cap only | Board panel x5 | + sunglasses (dark lenses), headphones (band+cups), beanie (banded crown, no brim) |
| G96 | Expressions x5 | Board panel x8 | + fear/disgust/determined; teeth strip on grin, nose-wrinkle strips on disgust |
| G97 | Body build only muscle/weight sliders | Board body panel x4 | `body_type` slim/average/athletic/heavy (+custom legacy) deriving muscle/weight when not explicit |
| G98 | Tops tee/jacket/hoodie/cardigan; bottoms jeans/shorts/skirt | Board clothing x6 + black trousers | + open_shirt/flannel/suit/puffer outer layers (connected cloth, style detail: shirt collar/buttons/pocket, plaid strips, tie+lapels, quilt bands+bigger ease) and `trousers` bottom (belted, no jeans cuff/stitch) |
| G99 | Colours ad-hoc per spec | Board palette swatches | `library.py` PALETTES (skin tones + clothing sets) + spec `palette`, builder applies under explicit colors |
| G100 | Materials fixed roughness table | Board material spheres | `material_preset` board_matte/soft_fabric/glossy/metallic adjusting roughness/metallic/sheen in step 11 |
| G101 | No studio lighting in character build | Board lighting x4 | `lighting_preset` warm_key/blue_rim/dramatic/golden (+none default): pure `lighting_plan` + builder lights/camera, report-gated |
| G102 | wardrobe.py 107KB, unpushable | Growth | Split into wardrobe_core/garments/extract + facade re-export, each <90KB, behaviour identical |

Honest approximation (procedural, no sculpt): board facets are
hand-placed planes; ours are measured superellipse sections +
smooth-by-angle, so plane breaks land close, not identical.
Curly hair = bump clusters on the continuous loft, not strand
sculpt; plaid = raised strips, not woven texture; stubble =
thin shell, not alpha texture; expressions construction-time,
not shape keys; lighting energies are studio starting points.
Visual gate: Bruk builds `--preset board_man` (180cm, blue
open shirt rolled, white tee, black trousers, belt, white
sneakers) front/side/back + head close-up vs board.

## v18 — STYLE_PLAN: why the board look did not happen, and the fix

Bruk (2027-01-01, resent board): "no change on style". Correct.
v17 adopted the board's PANELS (face/nose/brow/eye/hair/clothing
library) but kept the v8/v9 rendering recipe underneath, and the
v17 note above even misread the board as "faceted planes with
smooth shading". Re-studying the board close-up/front/side/back:

### How the board look actually comes to be (research conclusion)

1. **Low segment counts.** Count silhouette breaks: torso/shirt
   front is ~5-6 large planes across, sleeves ~6-8 around, trouser
   legs ~6-8 around, hair mass ~10-14 large facets total across
   the front. Nothing is a 32-side tube.
2. **Flat shading.** Adjacent planes hold ONE value each; value
   steps happen AT edges (forehead vs temple, cheek vs jaw,
   shirt front vs side, trouser front vs crease). No gradient
   across a plane. Smooth shading would erase exactly this.
3. **Planar construction.** Head = forehead plane, brow shelf,
   cheek planes, jaw plane, chin plane; hair = angular mass with
   facet breaks, not strands; shirt = few large fold planes;
   trousers straight with a front crease plane.
4. **Flat matte colour** per garment/skin/hair; detail is
   silhouette + a few modelled lines (collar, pocket, belt),
   not micro-texture (no stitch rows/laces/grooves at this scale).
5. **Studio light** (key/fill/rim) makes the flat planes separate
   by value; lighting_preset already covers this (v17).

Our factory was the opposite recipe: detail_level=high =
32-side torso/garment/head lofts, 20-side limbs, ring/head
subdivision x3, smooth-by-angle 38deg, cloth Laplacian smoothing
x3 + seam smoothing x6, micro-detail on. Result: smooth tubes.
Adding board panels on top could never change the style.

### STYLE_PLAN — each change, why, exact modification

| # | Change | Why (board evidence) | Exact modification |
|---|---|---|---|
| S1 | `style_mode` spec field: `board` / `smooth` | Style must be one switch, not scattered numbers; legacy/Trinity builds must not silently change | measurements.STYLE_MODES, validated enum, echoed on Measurements; default `smooth` (legacy), all 8 character presets opt into `board` + module `style/board` |
| S2 | Board density table | Board segment counts (point 1) | BOARD_DENSITY: torso/garment 14 sides, head 12, limbs 10, hair 12 sides x 5 rings, panel 7 cols, tube 6, ellipsoid 10x6, ring/head subdiv 1, hair grooves/stitch/laces/face micro-detail 0. `style_density(m)` overrides detail_level in board mode; every density consumer (builder step 01, wardrobe detail_features, hair spec) goes through it |
| S3 | Flat shading in board mode | Value steps at edges (point 2) | style_shading_policy: board = use_smooth False on every polygon, NO smooth-by-angle op (it would re-smooth), clear split normals, no WeightedNormal. Smooth mode = v9 policy unchanged |
| S4 | Reduced cloth smoothing | Laplacian x3 + seam x6 rounds garment planes into tubes | cloth_smooth_iterations: board piece smoothing 1 (was 3), seam smoothing 2 (was 6, parameterised in cloth.py); seam still bridged/welded/weight-blended, audits unchanged |
| S5 | Planar head | Forehead/cheek/jaw/chin planes (point 3) | Board head = 7 section rings (chin, jaw angle, cheekbone, brow ridge, forehead, skull, crown) instead of 11xsubdiv; superellipse exponent 0.55/0.65 (was 0.78/0.85) flattening front/side planes; flat shading (S3) makes each section band one value |
| S6 | Angular hair/brows/eyes | Hair facet breaks; thick straight brows; angular eyes | Hair 12 sides x 5 rings + flat shading + grooves off; brow tube 6 sides (tube_sides) flat; eye almond prism already angular, iris ellipsoid drops to 10x6 flat |
| S7 | Board proportions | 180cm standard, head ~1/7, slim torso, straight trousers | Board head-units table (adult 7.0, age-graded below); board_man stays 1.80m/open shirt rolled/trousers; proportion_style still recorded but board table wins in board mode |
| S8 | Clothing planes + crease | Shirt fold planes, trouser crease plane | 14-side garment extraction + flat shading + S4 = large cloth planes; board trousers/jeans get a modelled front crease strip per leg (step 08, board mode only) |
| S9 | Flat matte materials | Point 4 | Board mode forces material_preset effect to matte: roughness floor 0.85 (eyes/highlight/metal exempt), sheen/specular zeroed, subsurface off; flat palette colours unchanged |
| S10 | Keep everything else | Rig/weights/cloth/gait/hands are approved | No rig, weight, gait, hand-geometry, seam-bridge or coverage-audit changes. Low density must still pass connected-cloth + coverage audits for all presets (float32 realistic-skin sweep) — if an audit bound was secretly density-dependent, fix the bound honestly and say so |

Verification: tests/test_style_mode.py (density/shading policy,
head-units/proportions, preset opt-in, cloth smoothing counts,
builder wiring) + full suite + name audit. Visual gate: Bruk
rebuilds board_man; front/side/back + head close-up vs board.
Honest limit: procedural planes approximate hand-placed board
facets; counts/shading/proportions are now the board recipe,
exact facet placement is not a sculpt copy.

## v19 — Face structure: bone-first head, not extruded silhouette

Bruk (2027-01-01): "you see the front view of the picture then
you push that picture in front then fit other part to fit it,
but that is not how it works. Yes the face is rectangular but
that is the general shape surrounding the face; when you move
from jaw to nose it is completely different bone and shape that
is associated with the shape of jaw, which gives the general
shape of the face."

Correct, and v18 S5 was exactly that mistake in milder form:
7 superellipse SECTION rings (one width + one depth per height)
is a front outline extruded through depth, however flat the
shading. A section cannot put jaw width at the BACK, recess a
socket behind a brow, or shave a temple flat while the
cheekbone turns forward -- width and depth were locked together
per height.

### How the structure actually works (research)

- **Loomis**: cranium is a sphere with the sides SHAVED FLAT
  (temporal planes); the face is a wedge hung below/front of it;
  the jaw is a separate wedge whose angle sits back and out,
  underside plane running forward to the chin.
- **Asaro planes**: each value step is a named bone plane --
  forehead, temple, brow shelf, recessed socket, cheekbone
  turn, maxilla (muzzle) barrel, masseter plane, jaw underside,
  chin box, nose wedge (bridge/sides/base).
- "Rectangular" is an EMERGENT outline: square = wide low
  posterior jaw angles + wide temples + strong chin box; oval =
  cheekbone turn is widest, jaw angles tuck in and up. Same
  topology, different skeleton -- face_type must move bones,
  not scale an outline.

### Exact modification (character_factory/head.py, pure)

`head_planes(m)` returns 11 rings x 12 stations; every station
is a bone landmark (front_center, front_edge, side_front =
cheekbone turn/temple corner/masseter edge, side_mid = temple
flat/zygomatic arch/jaw angle, side_back, back_edge,
back_center, mirrored), so width and depth vary independently
per bone. Rings chin->crown: chin_box, chin_top, jaw_angle
(angle posterior, front of ring is the narrow chin column),
muzzle (maxilla barrel, cheek hollow, ramus tuck), cheekbone
(turn depth is a bone parameter), socket (front plane recessed
~9-12mm behind brow shelf, temple flat begins), brow_ridge
(shelf forward of socket AND forehead, same temple x), forehead
(steps back), cranium, skull_upper, crown (top = z_crown).

`FACE_BONE_PARAMS[face_type]`: jaw_angle_x/z, masseter,
cheek_turn_y, temple_x, chin_box_x, chin_forward, brow_shelf,
socket_recess, muzzle, cranium_x. Square jaw angle wider AND
lower than oval; oval/round cheekbone wider than jaw angle;
oval/round cheek turn further forward; square temple wider
than long. Measured jaw/cheek/chin dims (spec["head"] scales)
still feed the landmarks, capped as before.

Builder (board mode only; smooth legacy section loft byte-for-
byte unchanged): `_board_head_mesh` lofts the landmark rings,
jaw-underside cap fan, weights by bone ring (chin/jaw ride jaw
bone, muzzle blends). Features seat on the bone front profile
(`head.front_y_at` via `_face_front_y`): eyes in the recessed
socket, brows on the shelf, nose wedge off the glabella, lips
on the muzzle barrel. Ears seat on the temple plane; glasses
frame sits proud of the socket plane (wardrobe_extract).
`head_audit(m)` proves the relationships numerically (socket
recess, temple flat spread = 0, chin forward of jaw underside,
jaw front narrower than jaw angle).

Verification: tests/test_head_bones.py (socket<brow depth,
oval cheek>jaw, square jaw wider+lower, temple flat, chin
forward, profile order nose<brow<muzzle<socket<jaw angle<
occiput, face_type moves bones, ring topology/bounds for all
presets, glasses seating, builder wiring + smooth legacy kept)
+ full suite + name audit. Visual gate: Bruk rebuilds board_man
head close-up front AND side -- side profile must show brow
shelf step, recessed eye, muzzle barrel, chin box, jaw angle
back; front must read rectangular from the jaw angles/temples,
not from a flat front wall.

## v20 — More sides, corrected bone proportions (Bruk screenshots)

Entry: Bruk board_man front/side -- too blocky, not enough
sides, bone structure wrong: slab chin, wide flat mouth, block
nose, diamond eyes, oversized brows, hair helmet, vertical jaw
wall, flat front wall. YouTube shape-first method: front + side
silhouettes merged, three-quarter cheekbone transition, loop
cuts around eyes/mouth, jaw extruded down/in, cheek fullness on
the oblique face, mirror symmetry, broad forms before detail.

Exact modifications:
- Density/shading: BOARD_DENSITY torso/garment/head/hair 18,
  limbs 12, hair rings 7, tube 8, ellipsoid 14x8, face_detail
  1, hair grooves 3. Board shading = smooth-by-angle 55deg
  Cloth smoothing piece 2 / seam 3.
- Head (head.py): 18 stations (adds front_inner, oblique_front
  cheek fullness, back_oblique) x 15 rings (adds jaw_body on
  the chin->angle diagonal, muzzle_low, cheek_hollow,
  infraorbital). FRONT_SILHOUETTE + SIDE_PROFILE landmark
  tables drive widths/depths (shape-first volume-second).
  Jaw angle raised (square z 0.155, oval 0.210) so the jaw
  line diagonals chin->angle->ear; chin box narrowed
  (chin factor 0.80 board + 0.88 box); front stations step
  back in stages (no flat front wall); lips forward of chin,
  forehead slopes back from brow shelf.


## v21 — Subdivided-cube head (Lague)

Bruk v20 "worse, watch youtube". Lague: cube, subdiv applied,
subdiv, proportional drags, mirror. Rings abandoned.
- head.py: Catmull-Clark (8/6 -> 26/24 -> 98/96 cage),
  front/side planes flattened, 15 mirrored proportional pulls
  (chin, jaw, masseter, cheekbone, temple, cranium, brow,
  socket, forehead, philtrum, muzzle, occiput, underside,
  crown), final subdiv 386v/384f, exact symmetry.
- Features sample deformed mesh (surface_y_at). Smooth-by-
  angle 55deg. Legacy/Trinity/gait/hands untouched. Audit
  board_man: symmetry 0, cheek 0.104, jaw 0.093, chin 0.027.

## v22 — Faceted cage head + shoulder layer fix

Bruk v21: smooth blob, tiny mouth, wedge nose, helmet
hair, white shoulder patches, weak jaw.
- Head = 98v/96f cage, NO final subdiv; flat shading head/
  hair only (flat_objects), cloth smooth-by-angle 55deg.
  Stronger jaw/masseter/cheek/brow/socket/muzzle pulls,
  side_taper hollow, chin box wider (0.32x cheek).
- Mouth 0.40x head but corners were buried 7mm (centre-y
  seating): lips now sample surface at own x, fuller.
  Nose base 0.245x head, wider sections; brows thicker.
- Hair 12 sides x 5 rings, flat, grooves 2: large facets.
- Shoulder patches root cause: inner sleeve ease 6.5mm vs
  outer 10mm = 0.5mm clearance after Solidify. Inner 4.5mm,
  outer 13mm; layer_clearance_audit gates >=3mm layer
  clearance in step 12 (sleeve 5.5mm, torso >=3mm).

## v33 — Hair topology guide (large triangulated planes)

Bruk guide: front/three-quarter/side/back + hair top and
side close-ups, hair types/features/variations panels.
Geometry tips on the guide: use large planes, keep clear
silhouette, define hairline, avoid soft curves, maintain
style. Current board hair (24 sides x 7 smoothstep rings,
quad loft + 2 groove strips) is exactly the soft shell
the guide rejects.

Plan (full text in HEAD_CORRECTION.md v33): 4 deliberate
bands instead of 7 smooth rings, consistent diagonal
triangulation following the sweep, angular vertex drift
above a fixed hairline edge (temple recess/sideburn/arch
over ear/nape kept from v30-v32), proud-only sector
plane offsets for flat-shaded plane separation, quiff
front volume, board groove strips removed. Coverage
audit must stay zero-outside on the exact triangulated
mesh for every preset and hair style; smooth legacy
hair untouched. Swept (board_man) is the guide match;
other styles keep working on the same topology.

v33 executed: board hair 4 large triangulated bands
(24 edge vertices, diagonal sweep flow, angular drift
above fixed hairline, proud-only sector plane offsets,
quiff front volume, grooves off). Coverage audit zero
outside all presets/styles on the shared builder
triangulation; 304 tests. Guide match UNVERIFIED
pending Bruk renders. Detail in HEAD_CORRECTION.md.
