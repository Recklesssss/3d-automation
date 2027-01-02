# Head model correction (v24 volumes, v25 taper, v26 jawline/hair)

Reference: Low-Poly Character Customization Board (head close-up,
face/nose/brow/eye panels). Failure: Bruk's Blender screenshot —
narrow head, cap hair, features on a front plane, wide mouth slab.
One visual gate: front + profile + three-quarter review renders
(`character_factory/review_head.py`). **Board match is UNVERIFIED
until Bruk reviews those renders.** Tests pin anatomical
relationships only.

## Root cause (inspected, v21/v22 code)

1. `_flatten_planes()` in the old `head.py` pulled every front cage
   vertex 60% toward one front plane (`y=-0.92*half-depth`) across
   the chin-to-forehead band, and side vertices 40% toward one
   side plane. Brow, socket, cheekbone, muzzle and chin therefore
   shared a common front plane before any pull ran.
2. The 98-vertex subdivided cage has ~5 vertex rows over the face,
   so proportional pulls could not separate brow shelf / socket /
   infraorbital rim / cheekbone / cheek hollow / jaw angle.
   Measured on board_man: socket recess 2.5mm, jaw-angle landmark
   at z-frac 0.12 (below the ear line), no cheek hollow transition.
3. Bounds normalisation stretched the flattened cage to the
   measured box, preserving the flattening. Feature placement
   sampled that surface, and the eye white / brow tube / nose loft
   each used a single front-plane y for all their points.
4. Hair edge was raised + tightened (v20), reading as a cap;
   mouth was 40% of head width with 1.30x lip radius (slab).

## Construction now (v24)

Named anatomical columns (front centre, front inner, eye/socket,
infraorbital, cheekbone turn, temple front, side mid = ear/jaw
angle, side back, back oblique, back edge, back centre; mirrored
= 20 stations) crossed with 18 anatomical rings (chin underside,
chin box, jaw body, jaw angle, mouth/muzzle, upper jaw, cheek
hollow, nose base/maxilla, cheekbone, lower socket, eye, upper
socket, brow shelf, forehead low, forehead, cranium, skull top,
crown). Every vertex carries its own x and y:

- Skull: temple/cranium columns; forehead front+side planes step
  back from the brow shelf.
- Brow shelf row forward; eye column recessed in a socket hollow
  between upper/lower socket rings (board_man recess ~15.7mm).
- Cheekbone column projects at its ring; cheek hollow tucks in
  below; infraorbital rim between socket and cheek.
- Upper jaw/muzzle barrel: centre forward, mouth corners wrap
  back (~11mm curvature on board_man).
- Mandible: jaw angle posterior near the ear column (z-frac 0.16),
  jaw body diagonal forward/down to a narrow chin box.
- Rectangular silhouette emerges from jaw/cheekbone/temple
  widths; it is not an extruded outline.
- Nose is an integrated volume (`head.nose_mesh`): bridge, side
  walls, tip, wings widest at base, underside tucking back over
  the philtrum, root sunk into the maxilla.
- Eyes wrap the socket (each almond point samples the surface at
  its own x/z) with shaped upper + lower eyelid rims; brows follow
  the shelf per-point and are bolder; mouth ~35% head width with
  slimmer lips on the muzzle barrel; hair is a fuller swept mass
  (proud edge, fuller mid-height, stronger sweep offset).
- Flat shading keeps angular planes. Body, rig, gait, hand
  geometry and the smooth legacy head are untouched.

Research basis: Asaro/Proko head planes (forehead front+side,
brow shelf shadow, hollow sockets, nose wedge, cheekbone
front-to-side turn, muzzle barrel, jaw side+underside+chin box),
thirds brow/nose-base/chin, near-square head depth in profile.

## Verification status

- No `.github/workflows` exists in the repo (checked locally;
  no Blender rendering in CI). Review renders must be produced
  on Bruk's machine:
  `blender --background --factory-startup --python character_factory/review_head.py`
  -> `build_output/head_review/head_{front,profile,three_quarter}.png`
- Pure-Python tests pin: socket recess, cheekbone wider/forward
  of cheek hollow, jaw angle posterior + diagonal to chin, nose
  underside recess + wings widest, mouth curvature, symmetry,
  board proportions, builder wiring, smooth legacy kept.

## Remaining visual differences (expected, to judge from renders)

- Facet placement is procedural (20x18 grid), not the board's
  hand-placed planes; plane sizes/angles will differ in detail.
- Socket is a hollow in the surface, not a true orbital cavity
  with separate eyelid topology; lids are rim tubes.
- Nose wings/nostrils are suggested by the volume + inset
  nostrils, not carved alar grooves.
- Hair grooves/sweep are loft functions, not sculpted strands;
  fringe shape is the main thing to judge.
- Expressions remain construction-time feature placement, not
  shape keys; age/skin detail unchanged.
- Do not claim the head matches the board until profile and
  three-quarter views have been reviewed by Bruk.

## v25 shape taper (Bruk review PNGs, 2027-01-02)

v24 renders reviewed: front jaw/chin slab, pink mouth slab,
nose cone, iris at outer corners, brow slabs, brown cap hair,
washed pale skin; profile flat side wall, horizontal jaw
underside, floating ear oval, skin gap at back of hair.
One visual gate, head SHAPE only (body/rig/gait/hands/smooth
legacy untouched):

- Jaw taper: chin half-width 38.9->29.0mm, jaw capped at
  0.92x cheekbone (was 0.99x), lower rings narrowed
  (side-mid widths chin 58.6 < jaw body 83.4 < jaw angle
  94.8 < cheekbone 96.2 < forehead 98.3mm); jaw angle raised
  z-frac 0.130->0.185 so the underside slopes up to the ear
  (diagonal rise 18->32mm); back column rounds in below the
  occiput (lower occiput y 91.7 vs occiput 115.2mm) instead
  of a vertical wall; ear seated into the tapered side wall.
- Hair: near-black brown (#191008, was #241610), edge lowered
  at sides/back and back radius proud of the occiput
  (`_board_hair_edge`) so no back skin gap; front hairline
  unchanged.
- Eyes: iris seats on the forward socket surface at its
  inner edge (socket curvature buried the inner half, reading
  as outer-corner gaze), slightly smaller; brows 0.62x
  thickness with stronger inner-high/outer-low angle.
- Mouth ~31% head width (was ~35%), lips 0.82x radius,
  darker lips (#8a4a42); nose tip section 0.72->0.58 and
  wings 1.00->0.88 (narrower tip, wings still widest).
- Skin: board tan deepened (#bf855c); review script lights
  260+180W -> 95+65W, world 1.0->0.55, AgX Medium High
  Contrast, exposure -0.35 (v24 washout was exposure, the
  palette skin was already tan).

Remaining differences to judge from the next renders: facet
placement still procedural; socket/lids, nostril grooves and
hair sweep as listed above; chin/jaw taper strength and hair
side height are the v25 variables if it still reads slab/cap.
Board match remains UNVERIFIED until Bruk reviews the new
front/profile/three-quarter renders.

## v26 jawline + hair (Bruk v25 verdict, 2027-01-02)

Bruk: "almost there the jaw line is not defined the hair
line isn't normal and there no hair in some parts and the
hair look like a ridiculous wig". One gate, jaw + hair only
(body/rig/gait/hands/smooth legacy untouched):

- Defined jawline: new `jaw_crease` ring (head now
  20 stations x 19 rings, 382v/400f). Underside rings tuck
  sharply in below the crease (board_man crease 93.8mm
  half-width vs jaw_body 77.7mm, tuck 16.2mm), masseter
  plane leans in above the jaw-angle corner (corner drop
  9.4mm to mouth side), angle stays the posterior corner.
  Facet-normal break across the crease ~108deg -- flat
  shading breaks light along angle->chin, no smooth blend.
- Normal hairline: board hairline controls replace the cap
  edge -- front level with slight centre dip (z 0.812),
  temples recessed (0.848 at 42deg, highest), sideburn
  point tapering down (0.655 at 72deg), above-ear side
  0.700, nape 0.502. Sweep asymmetry gentled (0.22x) so
  the fringe is not a straight diagonal cap line. Edge
  radius close to the skull at front/side (1.012-1.026,
  thin hairline, no floating rim/shadow gap); back edge
  prouder (1.068-1.072) for coverage where it is unseen.
- No skin through hair: root cause of the back-top patch
  was geometry, not colour -- the skull's back corners are
  boxy (diagonal radial ~1.10) and the 12x5 ellipse hair
  loft chorded inside them. Board hair is now 18 sides x
  7 rings (still flat-shaded facets), superellipse
  cross-section (exponent 0.72, fattened diagonals =
  facet planes), slower upper close, width ratio floored
  so narrow styles cannot shrink below the skull.
  `hair_coverage_audit()` proves every covered skull
  vertex (above the hairline at its own angle) lies
  inside the closed hair mesh: all 8 presets + all 10
  hair styles outside=0, min clearance >=1.8mm on presets.
- Not a wig: tapered thickness (thin at hairline, volume
  builds above it: ring factor 1.0 -> 1.05 mid -> slow
  close), underside tuck thin (0.93 scale / 0.028 drop,
  was 0.80/0.07 rim band), side/back taper into the head,
  swept ridge lift on the front-left sector, grooves
  unchanged (2, subtle).

Remaining differences to judge from the next renders:
facet placement still procedural; hair is a shaped shell,
not sculpted strands (fringe/sweep read is the variable);
socket/lids and nostril grooves as listed above; jawline
strength and temple recess depth are the v26 variables if
either still reads weak. Board match remains UNVERIFIED
until Bruk reviews the new front/profile/three-quarter
renders.

## v27 diagonal jawline + real hairline (Bruk v26 review)

Bruk: still not satisfied, did not do what was discussed.
He was right; v26 numbers existed but did not read:

- Jawline: v26 rings were HORIZONTAL, so the crease was a
  shadow stripe at one z, never a line. v27 lower rings
  TILT (z rises toward the ear column): the crease ring
  itself is now the straight diagonal silhouette edge
  ear->chin (side z-frac 0.185, front 0.097, rise 22.6mm),
  proud of the masseter above by ~15mm and of the tucked
  underside below by ~26mm, facet break 114-142deg across
  it. Chin defined at the low/narrow front end.
- Hairline: v26 recess was 0.036 HH and its 42/72deg
  controls fell between the 18 sampled loft angles, so
  temple/sideburn never reached a vertex. Board hair is
  now 24 sides (15deg steps, controls on sampled angles):
  centre 0.788 low, temple 0.882 recessed at 45deg,
  sideburn triangle point 0.598 at 75deg in front of the
  ear, above-ear 0.698, nape 0.498. Edge radius flush
  front/side (1.006-1.026), tuck 0.95/0.020 (no rim line).
- Not a wig: side/back shell hugs the skull (side max
  radius 1.043 vs v26 ~1.08; excess over edge scaled by
  sector, sides ~half), volume kept at the swept top/
  front, back shell prouder only where coverage needs it
  (back-top skull corners), nape taper kept.
- Coverage audit still zero outside, all 8 presets + all
  10 hair styles, min clearance >=1.29mm on presets.

Board match remains UNVERIFIED until Bruk reviews the
v27 front/profile/three-quarter renders. Variables if
still weak: jawline tilt/tuck, temple recess depth,
sideburn length, top sweep volume.

## v28 red outline: hair wrap + no jaw spikes (Bruk v27)

Bruk drew the outline on the v27 profile/three-quarter:
hair wraps down the sides/back around the ear, jawline
is the diagonal chin->ear line with cheek plane above.
v27 hair edge sat at 0.65-0.70 HH round the side/back
(huge bare side wall, ear floating on it) and the jaw
crease stood proud as pointed spikes at the front jaw
sides (temple_front 0.92, side_mid 1.02x jaw).

- Hair edge: sideburn 0.32 HH in front of the ear
  (toward jaw-angle level), arch 0.60 over the ear top
  so the ear emerges, behind-ear 0.34, side-back 0.31,
  back 0.30, nape 0.29 taper. Temple recess kept.
  Shell bulge/sector and slower upper close keep the
  low wrap clear of the skull; coverage audit zero
  outside, min clearance >=2.07mm on presets, all
  10 hair styles pass. Audit exempts the ear-emergence
  window (72-108deg, below 0.66 HH): cheek/ear column
  there is intentionally exposed under the arch facet,
  panels either side stay audited.
- Jawline: crease widths smoothed into the diagonal
  (temple_front 0.92->0.86, side_mid 1.02->0.99x jaw,
  infraorbital/cheekbone likewise); spike excess over
  the ring above now <1mm (was ~4.7mm), diagonal rise
  22.6mm, silhouette 12.3mm, plane break ~113deg kept.

Board match remains UNVERIFIED until Bruk reviews the
v28 front/profile/three-quarter renders.

## v29 guide planes (Bruk guide images + instructions)

Keep upper skull/hair/eyes/nose/mouth/ear; reshape cheek/
lower face/jaw/chin/neck; large deliberate planes, no
horizontal bands, no cubes, no Pixar softness.

- Lower face bands collapsed: cheek_hollow, upper_jaw and
  jaw_body rings removed (19->16 rings, 382v->322v). Below
  the cheekbone there are now single large facets:
  cheekbone->nose-base->mouth (angular cheek plane,
  cheekbone station widened at mouth ring), mouth->jaw
  angle->crease (jaw plane, diagonal chin->under-ear),
  crease->chin box (chin/throat plane).
- Neck (board): 4 rings, no subdiv bands, top ring wider
  tucking up inside the jaw, trapezius flare at base --
  solid neck-head connection, throat plane under jaw.
- Hair per guide (v28 low wrap was too low): short sides,
  arch 0.66 HH above the ear, sideburn point 0.48 in
  front of ear, behind-ear 0.50, nape 0.40. Ear emerges
  cleanly below the arch. Coverage audit zero outside.
- Upper head, eyes, nose, mouth unchanged.

Board/guide match UNVERIFIED until Bruk reviews renders.

## v30 guide silhouette (Bruk v29: "didn't change")

v29 PNGs vs guide: sideburn huge triangle spike, jaw
underside slab, neck step ring, cheek horizontal bands,
profile not the red/green outline. Root causes were
structural: ring topology forced the back column down to
chin height at full occiput depth (slab over a narrow
neck), stacked jaw/mouth/nose-base rings banded the side
wall, hair edge dropped 0.72->0.48 in one 15deg step,
neck rings flared 1.18->1.00->0.97->1.04.

- Lower head is now 4 rings (13 total, 262v/280f):
  chin underside/throat, chin box, jawline, cheekbone.
  Ring z rises front->side->back along the guide
  outline: chin front point low (behind lips), diagonal
  jawline to jaw angle under the ear (z-frac 0.35, ear
  0.36-0.62), back column ends at the nape (0.38),
  throat diagonal chin->neck front. Jaw-angle/mouth/
  nose-base rings merged: ONE cheek facet band
  jawline->cheekbone, mouth/nose seat by sampling.
- Hair green outline: gradual diagonal temple recess
  (0.858) -> narrow sideburn point 0.56 in front of ear
  top-third -> arch 0.64 over ear -> behind ear 0.52 ->
  nape 0.40. Max edge step 0.158 HH (was 0.24 + jump).
  Coverage audit zero outside, all presets/styles.
- Neck: 3 rings, one gentle taper (1.10->1.08->1.04 x
  neck radius, wider toward jaw width), shifted back,
  top tucked inside jaw underside -- no step ring,
  neck back vertical under the nape.
- Upper skull/eyes/nose/mouth/ear kept.

Board/guide match UNVERIFIED until Bruk reviews renders.

## v31 close fixes (Bruk v30: "indeed little close")

Remaining vs guide: profile back spike at nape, chin
narrow/pointed with steep front diagonal, neck wide
smooth cylinder + flat throat, sideburn triangle point.
Cheek plane / upper / eyes / nose / mouth kept.

- Nape/jaw back: jaw angle moved under the ear
  (depth 42.5 -> 32.4mm), jawline back stations tapered
  in (nape y 85 -> 74.9mm, taper from occiput 40.3mm),
  back ring tilt eased so the nape rounds down to the
  neck instead of a pointed wedge behind the ear.
- Chin/jaw: chin half-width 29.0 -> 33.8mm
  (chin/jaw 0.31 -> 0.35), jaw angle squarer
  (jaw/cheek 0.91 -> 0.935, flush with cheek plane top),
  jawline tilt 0.260 -> 0.235 (rise 58.8 -> 53.2mm,
  less steep front diagonal). Mouth corners still wrap
  the muzzle (curvature 8.1mm).
- Neck: narrower than jaw (top half-width 57.6mm vs
  jaw 96.3mm), shifted back (throat diagonal), 8 sides
  = large angular planes, no step ring.
- Hair: sideburn dip softened (0.560 -> 0.585, flush
  radius), arch 0.65, behind-ear 0.54; max edge step
  0.148 HH. Coverage audit zero outside, all presets.

Board/guide match UNVERIFIED until Bruk reviews renders.

## v32 underside band + back wedge (Bruk v31 red marks)

v31 profile: jaw underside visible as a separate strip
below the jawline, pointed wedge behind the jaw. Guide:
clean silhouette diagonal chin->angle under ear,
underside/throat hidden behind, neck back vertical
inset from jaw angle, no wedge. Cheek plane / upper /
eyes / nose / mouth / ear kept.

- Underside tuck: chin-box side column 0.80 -> 0.62 x
  jaw width (tuck 19 -> 37mm), underside 0.48x, back
  stations recessed (throat recess 15.7mm), lower ring
  tilts raised so band height 31 -> 22mm and the throat
  sits behind the jawline diagonal.
- Back wedge: jawline back column tapered to neck
  (nape y 74.9 -> 62.6mm, inset 5.9mm from neck back,
  taper from occiput 52.6mm), back tilt raised so the
  nape junction (z-frac 0.384) sits just under the hair
  nape edge (0.40), throat back z-frac 0.213.
- Jaw angle corner under ear + one cheek plane kept;
  plane break across jawline 59deg. Hair coverage
  audit still zero outside.

Board/guide match UNVERIFIED until Bruk reviews renders.

## v33 hair topology plan (Bruk hair guide, "until it finish")

Guide read (front/three-quarter/side/back + top/side
close-ups): hair is NOT a smooth loft shell. It is a
small number of LARGE deliberate flat planes, mostly
triangles, whose edges flow with the sweep: quiff volume
high at the front sweeping back/side, defined hairline
(temple recess, narrow sideburn), short tapered sides
arching over the ear, back made of a few large planes
running down to a tapered nape. No soft curves, clear
silhouette, flat shading. Head v32 is kept as-is.

Plan, executed in order:
1. Topology: board hair drops the 7 smoothstep loft
   rings for 4 deliberate bands (edge -> mid -> upper
   -> crown ring -> top fan). 24 edge vertices stay --
   they are the hairline definition (temple 45deg,
   sideburn 75deg controls on vertices) -- but the
   surface above is triangulated with one consistent
   diagonal direction so edges flow diagonally with
   the sweep instead of horizontal/vertical bands.
2. Flow: upper-ring vertices drift angularly (front
   toward the swept side, sides toward the back) so
   facet edges lean front->back like the guide's top
   close-up; edge ring never drifts (hairline fixed).
3. Plane breaks: deterministic proud-only radial
   offsets per 2-vertex sector group x band, so
   neighbouring large planes sit at different depths
   and flat shading separates them. Proud-only: the
   base shell that passes coverage is never recessed.
4. Silhouette: quiff/swept front lift + forward crown
   (volume front, slope to back), sides hug/taper
   (arch over ear kept), back planes to nape taper
   (edge 0.40 HH kept). Groove strips off in board
   mode -- facet flow replaces drawn-on strands.
5. Proof: hair_coverage_audit on the exact builder
   triangulation (shared face builder), zero outside
   + clearance, all presets + all hair styles; audit
   reports bands/triangles/diagonal flow. Smooth
   legacy hair unchanged.

v33 executed (blind build, Bruk renders are the gate):
- Board hair: 24 edge vertices x 5 ring levels = 4 large
  bands, every loft quad triangulated on one consistent
  flow diagonal (192 diagonal triangles + crown fan;
  288 triangles closed). Builder and coverage audit
  share hair_mesh_faces()/hair_rings_t(), so the audit
  proves the exact mesh that builds.
- Flow drift above the fixed hairline (sides rotate
  toward the back, front toward the swept side),
  straight band segments (no smoothstep), proud-only
  sector plane offsets (12 plane groups), quiff front
  lift/forward crown for swept+quiff, board groove
  strips and board quiff ellipsoid removed.
- Hairline/silhouette kept: temple recess, sideburn
  point, arch over ear, nape 0.40 HH; side shell radius
  1.051 (hugs, not a wig); mean visible facet edge
  ~43mm on board_man.
- Coverage: zero outside on all 8 presets (min
  clearance 1.19mm child_hoodie, 3.65mm board_man) and
  all 10 hair styles on board_man. 304 tests pass.
  Smooth legacy hair topology unchanged (quad loft).

Guide match UNVERIFIED until Bruk reviews front/
profile/three-quarter (+ back/top if possible) renders.

## v34 reference match (Bruk v33: "nowhere close")

New reference (front/three-quarter/profile): warm tan skin
with strong plane shading, near-black brown large-facet
hair, swept quiff with pointed fringe planes, sides
covering down behind the ear to a low nape, sideburn in
front of the ear, large prominent detailed ear at jaw
level, very thick straight horizontal black brows, smaller
dark deep eyes, straight angular smaller nose, thin
straight mouth line, square jaw diagonal chin->angle under
ear with NO dark underside band, flat chin, thick neck
with throat diagonal + trapezius, large cheek/temple
planes. v33 gaps: pale pink skin + medium-brown hair under
review lights, hair arch high with bare side wall, ear a
small sunk oval, thin sloped sad brows, huge glossy eyes,
pink lip slab, dark underside strip in profile, narrow
neck cylinder.

Plan vs reference, executed board-only (smooth legacy,
gait, hands untouched):
1. Colour: board_blue + board_man skin #bf855c -> #a96b45
   (warm tan albedo; v33 albedo rendered pale pink), hair
   #191008 -> #120a06 near-black, lips #8a4a42 -> #6e3f30,
   eyes near-black, eye_white dimmed #d8d2c8, shirt deeper
   blue #365f92. Flat matte board material kept, so plane
   values separate by facet angle.
2. Hair: edge wraps the ear -- sideburn 0.46 HH in front
   of the ear, arch notch 0.635 over the ear top, behind
   ear 0.40, side-back 0.35, back 0.315, nape 0.285;
   temple recess 0.875, pointed fringe front. Underside
   closure centre drops to 0.32 HH so the low wrap's fan
   does not cut the jaw back. Coverage zero outside, all
   presets + styles, min clearance >=1.0mm.
3. Ear: measurement 1.22x height / 1.30x width (board),
   seated proud of the side wall (temple+2mm, 10mm thick),
   inner ear + helix rim enlarged (5mm rim tube).
4. Brows/eyes: brow base angle ~0 (straight horizontal),
   thickness up, builder bar thick with squared ends and
   no inner-high slope; eyes 0.72x width / 0.82x height,
   iris 0.80x, thinner lids -- small, dark, deep.
5. Nose/mouth: nose 0.88x width/projection, tip/wings
   narrower in nose_mesh; mouth 0.82x measurement x 0.72
   builder, lip factor 0.38, curve flattened -- a thin
   straight dark line, minimal lips.
6. Jaw/neck: jaw 0.96x cheek (square, flush cheek plane),
   chin wider/flat (cap 0.36 HW); chin_box ring rises to
   just under the jawline at sides/back (underside band
   22mm -> ~9mm in throat shadow, plane break ~72deg),
   throat recessed; neck radius 1.10x board + trapezius
   base flare 1.18, 8 angular sides kept.

308 tests pass. Guide match UNVERIFIED until Bruk reviews
front/profile/three-quarter renders.

## v35 wireframe topology (Bruk: "very close")

Wireframe turnaround is the topology target; v34 palette/
features/silhouette kept. Executed board-only:
- Face grid: vertical columns front_center (centre),
  front_inner (nose side), cheekbone, temple_front (plus
  socket/infraorbital/side columns) crossed with horizontal
  levels chin_box / mouth_level (0.21 HH) / nose_base_level
  (0.36) / eye_socket / brow_shelf. Mouth/nose rows are
  interpolated on the v34 cheek surface (topology lines,
  silhouette unmoved). Every head loft quad triangulated
  on one diagonal: 282v / 560 triangles, 14 rings.
- Jaw underside: chin_underside ring deleted; the single
  chin_box -> jaw_crease band is the one diagonal underside
  plane chin->jaw angle. Throat recessed, band ~9mm.
- Hair back grid: 20 sides (was 24) x 4 bands = ~5 large
  plane columns across the back x 4 rows, mean facet edge
  ~50mm board_man, crown fan = radial top facets, sides
  still wrap the ear (v34 edge kept), nape line flat
  (135deg = 180deg = 0.300 HH). Coverage zero outside,
  all 8 presets + 10 styles, min clearance >=1.0mm.
- Ear: head.ear_mesh planar loops (outer -> proud helix
  rim -> recessed cavity -> centre), triangulated, one
  mesh; board ellipsoid ear/inner/helix removed, smooth
  legacy ellipsoids kept.
- Neck: 8 vertical columns, triangulated, back exactly
  vertical (y+depth = 1.12r all rings, inset under nape),
  throat front diagonals in rising.

Guide match UNVERIFIED until Bruk reviews front/profile/
three-quarter (+ back/top) renders vs the wireframe.

## v36 screenshot fix (Bruk v35: worse)

v35 screenshot: face triangulated/crumpled, pale skin,
hair huge, ear folded, jaw brown box. Root causes and
fixes, v34 features kept:
- Face: every head quad had been split on a diagonal;
  flat shading gave each half its own normal. Head and
  neck are large QUAD planes again (260 head quads +
  40 cap triangles). Hair diagonals only back sector
  (108-252deg) and top band (88 diagonal triangles);
  front/side hair bands are quads.
- Skin: review added its lights ON TOP of the built
  warm_key studio rig (650+180+420W), washing tan
  pale pink. Review now disables built lights, uses
  55W key / 35W rim, world 0.35, AgX exposure -0.55;
  board_blue/board_man albedo #a96b45 -> #935735.
  Material conversion was already sRGB->linear and
  board subsurface/specular already zero.
- Hair: swept/quiff board volume factor 0.85 -> 0.58
  (top 1.188 -> 1.116 HH), quiff lift/ridge reduced,
  shell factors and nape radii closer; back crown
  closure raised so coverage stays zero outside,
  min clearance >1mm all presets/styles.
- Ear: four folded triangulated loops replaced by
  three gentle oval loops (outer/rim/inner) joined by
  quads, recessed inner oval, prominent rim.
- Jaw brown box: chin cap fan centre sat at chin
  bottom/front, making a huge dark downward plane.
  Centre moved up/back inside neck (0.17 HH, +0.28 HD),
  chin_box front at z-frac 0, side/back tucked just
  under jawline (band ~6mm, tuck ~28mm); same skin
  material, throat closure hidden behind jawline.

Guide match UNVERIFIED until Bruk reviews renders.
