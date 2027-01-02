# Head model correction (v24)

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
