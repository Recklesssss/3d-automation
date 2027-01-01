# YouTube procedure → procedural execution (v23)

Source: Sebastian Lague, *Blender Character Creation:
Modelling* (YouTube). Bruk's instruction (2027-01-01):
"turn the youtube video into procedural execution and write
it down and then apply it to ours."

Rule: every hand operation in the video is ONE pure function
in `procedure.py`. No step is mimicked by a formula that
merely resembles it; the operation itself is executed on
verts/faces or on the ring profile, with measured parameters
instead of mouse drags. Deterministic: same spec → same mesh.

## Artist step → procedural equivalent (in video order)

| # | Artist step (video) | Procedural equivalent | Inputs / params | Applied where |
|---|---|---|---|---|
| 1 | Front + side reference images, orthographic | `measure(spec)` + board preset proportions (7-head, measured widths/depths) | spec JSON / preset; `Measurements` | step 01; all pulls sized from `m` |
| 2 | Add cube, loop cut (Ctrl+R) centre | `loop_cut_rings(profile, cuts)` inserts interpolated cage rings; cube start = `subdiv_cube(...)` | profile tuples, cuts=1..2 | `_subdivide` ring insertion (builder); head cage |
| 3 | Delete half, Mirror modifier + clipping | `mirror_half(verts, faces)` keep +x half, mirror, plane verts shared; `symmetrise(verts)` exact cleanup | axis=0, eps | head pulls mirrored; final head symmetrised |
| 4 | Move verts to front/side silhouette | `proportional_pull` / `mirrored_pull` landmark drags | centre, displacement (m), radius, span, scale | head 16 pulls; torso chest/waist/pelvis/shoulder; limb bellies |
| 5 | Extrude top verts up to shoulders | `extrude_profile(profile, offset)` / `extrude_ring(verts, ring, offset)` | offset vector | torso ring stack pelvis→shoulder slope (measured offsets) |
| 6 | Loop cut at base of arms; vertical loop cut | `loop_cut_rings` at armhole/shoulder stations | cuts, station fractions | dense shoulder/knee stations in wardrobe profiles |
| 7 | Scale Y on loops to round the form | ring half-depths + `shrink_fatten` small + `edge_slide_smooth` | amount (m), factor | board torso/limb shaping (v23) |
| 8 | Extrude down to groin, even out | `extrude_profile` downward + slide smooth | offset, iterations | pelvis rings; torso shaping pinned caps |
| 9 | Face-select extrude leg, rotate/scale front+side to boot tip | limb loft along joint axis (`limb_sections`) + `shape_board_limb` quad/calf drag | joint points, radii, pull ≤3mm | thigh/shin board shaping |
| 10 | Loop cut at knee (+ one above, remove bulge) | dense knee stations (`leg_stations`) + edge-slide smooth | station fracs | skin+pants shared stations (knee-hole fix) |
| 11 | Alt+S shrink/fatten leg to round it | `shrink_fatten(verts, faces, amount, weights)` along vertex normals | amount m (board limbs +1mm, torso +1.5mm) | `shape_board_torso/limb` |
| 12 | Edge slide loops to smooth transitions | `edge_slide_smooth(verts, faces, iterations, factor, pinned)` Laplacian, caps pinned | factor 0.06–0.08 | board torso/limbs after pulls |
| 13 | Shift+Alt+S to-sphere 1 rounds leg bottom | `to_sphere_round(verts, centre, radius, amount)` | centre, radius, amount 0..1 | available op; caps already rounded by profile |
| 14 | Boots: flatten (S Z 0), delete faces, extrude ring, scale out, extrude down, ctrl-click extrude toe, fill sides (F) | shoe loft sections (sole/toe cap) + `extrude_ring(cap=True)` equivalent sections | shoe dims from measurements | step 09 shoes (measured sections) |
| 15 | Arms: arrange verts in circle, extrude face out, rotate/scale | arm loft along shoulder→elbow→wrist axis, circular sections | joints, arm radii profile | step 02 arms |
| 16 | Loop cut elbow + shoulder transition, edge slide, top-view smooth | elbow stations in `UPPER_ARM_PROFILE` + `shape_board_limb` deltoid drag + slide | pull ≤3mm | board upper arm/forearm |
| 17 | Hand extrude, thinner extrude for fingers | palm/finger lofts — **locked** (Bruk approved hands; not reshaped) | hand dims | step 04, untouched by v23 |
| 18 | Thumb: smooth faces, extrude out twice, to-sphere | thumb loft — **locked** with hands | thumb dims | step 04, untouched |
| 19 | Head: new cube object at head position, scale | `subdiv_cube(hw, hd, height, z_chin, levels=2)` | measured head box | `head.cube_cage` |
| 20 | Subdivision Surface 1, apply; add another, apply | `catmull_clark_subdivide` ×2 → 98v/96f cage | levels=2 | head cage (faceted, no final subdiv) |
| 21 | Proportional editing (O), drag verts to shape head blob | `mirrored_pull` ×16 landmark drags (chin, jaw, cheek, brow, socket, muzzle…) | face_type pull strengths | `head._pulls` via procedure |
| 22 | Delete half, mirror + clipping, shape front | `symmetrise` exact; pulls mirrored by construction | — | head final |
| 23 | Join head to body, delete neck faces, fill around neck (F) | neck loft overlaps head underside; jaw weights fade | neck rings, jaw_weights | steps 02–03 (overlap join, rig-safe) |
| 24 | Hat/accessory: circle, extrude up/in, loop cuts, fill | accessory lofts (cap/beanie/headphones) measured sections | accessory dims | step 10 |
| 25 | Extra loops for arm muscle | `loop_cut_rings` + belly pulls (step 16) | — | board arms |

## What changed in ours (v23)

- `procedure.py` (new): `mirror_half`, `symmetrise`,
  `loop_cut_rings`, `extrude_profile`, `extrude_ring`,
  `vertex_normals`, `shrink_fatten`, `edge_slide_smooth`,
  `to_sphere_round`, `proportional_pull`, `mirrored_pull`,
  `catmull_clark_subdivide`, `subdiv_cube`,
  `shape_board_torso`, `shape_board_limb`. Pure Python.
- `head.py`: cage, Catmull-Clark, pulls and symmetrise now
  call procedure.py (identical maths, one implementation).
- `build_parts.py` step 02: board torso + limbs are shaped
  after the measured loft by `shape_board_torso/limb` —
  proportional drags (chest forward, waist tuck, pelvis,
  shoulder slope; deltoid/forearm/quad/calf bellies),
  shrink/fatten, edge-slide smooth, caps pinned. Vertex
  order/count unchanged → ring weights, cloth extraction,
  rig and gait unaffected. Displacements ≤5mm, inside
  garment ease.
- Smooth legacy/Trinity: no shaping (style_mode gate).
  Hands/fingers/thumb: locked, untouched. Gait: untouched.

## Honest limits

- The artist drags by eye against a drawing; ours drags by
  measured landmark with fixed millimetre displacements.
  Facet placement will differ from any hand model.
- Torso/limbs still start as measured lofts (the extrude
  stack), then get artist drags — not a single cube sculpted
  whole. Head is the literal cube method.
- Boots/hands/accessories use measured sections equivalent
  to the extrude/fill steps, not literal face extrusion.
