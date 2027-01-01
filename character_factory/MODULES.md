# Module contract — modular character system

Bruk's idea, made systematic: characters are **presets**
(data), parts are **modules** (code, written once). Copying a
character = copying a preset JSON and tweaking numbers. A new
HUNTED predator is a new preset file, zero new code. A new part
*type* is one new module; every preset can then use it.

## Presets (`presets/*.json`, registry = the directory)

```json
{
  "name": "square_jawed_man",
  "description": "Broad square jaw, strong chin, heavy brow.",
  "modules": {"head": "head/square", "hair": "hair/swept",
              "top": "top/jacket_tee", "bottom": "bottom/jeans"},
  "spec": { "...full character spec..." }
}
```

- `name` must match the filename (`[a-z][a-z0-9_]*`).
- `modules` selects one module per slot; the selection must
  agree with the spec fields it drives or loading fails.
- `spec` is a normal character spec (see `example_*.json`),
  plus the bounded `head` params below.
- Optional `"extends": "<preset>"`: parent preset deep-merges
  under this one (child wins). Cycles are rejected.
- Composition: `compose_spec(name, overrides)` deep-merges
  overrides over the preset spec (dicts merge key by key) and
  validates with `measure()` before Blender ever opens.
- CLI: `--preset square_jawed_man` alone, or `--preset X
  --spec overrides.json` to tweak a preset per build.

First presets: `square_jawed_man`, `round_face_woman`,
`elder_man`, `child_hoodie` (board outfits), plus
`elder_woman` (bun/glasses/cardigan/long skirt),
`wheelchair_man`, `cane_woman` (mobility modules below).

## Modules (registry: `presets.MODULES`)

| Slot | Module ids | Drives |
|---|---|---|
| `head` | `head/square`, `head/round`, `head/elder`, `head/child`, `head/standard` | `spec["head"]` params |
| `hair` | `hair/swept|short|ponytail|bun|bald` | `hair_style` |
| `facial_hair` | `facial_hair/none|moustache|beard|goatee` | `facial_hair` |
| `accessory` | `accessory/none|glasses|cap` | `accessory` |
| `expression` | `expression/neutral|smile|angry|sad|surprised` | `expression` |
| `top` | `top/tee|jacket_tee|hoodie|cardigan` | `top_style` |
| `bottom` | `bottom/jeans|shorts|skirt` | `bottom_style` |
| `mobility` | `mobility/none|wheelchair|cane` | `mobility` |

Style modules are generated from the measurement enums, so the
registry can never drift from what the builder accepts.

### Socket contract (every module)

- **Requires:** the frozen `Measurements` for the composed
  spec. Modules never read raw spec numbers for dimensions —
  measurements are the single source, so body, rig, cloth and
  wardrobe can never disagree.
- **Provides:** its geometry in the plan step that owns the
  slot (head/face step 03, top step 07, bottom step 08, hair
  step 10), rig weights for every vertex it creates, and
  materials named in `spec["colors"]`.
- **Guarantees:** connects at the measured sockets (neck ring,
  armhole/leghole seams, waistband line) — the connected-cloth
  seam work is the top/bottom instance of this rule. No module
  may move a socket; it may only shape between sockets.
- **Params are bounded** and validated in pure Python. A typo
  or out-of-range value fails at load/compose, never mid-build.

### Head module params (`spec["head"]`, scale factors, 1.0 = default)

| Param | Bounds | Scales |
|---|---|---|
| `jaw` | 0.65–1.25 | `jaw_half_width` (capped ≤ 0.52 × head width) |
| `chin` | 0.60–1.40 | `chin_half_width` (≤ 0.85 × jaw) + `chin_projection` |
| `cheek` | 0.80–1.20 | `cheek_half_width` (capped ≤ 0.54 × head width) |
| `brow` | 0.50–1.60 | `brow_thickness` + `brow_width` (≤ 0.38 × head width) |

The builder already consumed jaw/chin/cheek/brow measurements
for the head rings and brow geometry, so scaling them in
`measure()` is the whole wiring — no builder fork per face.

## Adding things

- **New character:** copy a preset JSON, rename, tweak
  modules/params/colors. Done — it is registered by existing.
- **New module style** (e.g. `hair/long`): add the style to
  the measurement enum + builder geometry for its slot; the
  registry picks it up automatically.
- **New head type:** add `head/<name>` to `_HEAD_MODULES` in
  `presets.py` with its param character; presets select it and
  set the numbers.

### Mobility modules (`mobility.py`, pose + prop)

`spec["mobility"]` = `none` (default) / `wheelchair` / `cane`,
validated like every enum. `mobility.py` computes prop
dimensions and pose joint targets from Measurements (pure,
unit-tested); the builder (step 10) rotates pose bones to those
targets and builds the stylized prop. Pose only — gait and
hand/finger geometry stay locked.

- `mobility/wheelchair`: seated — thigh horizontal, shin
  vertical, feet on footrests, hands on push rims, hips dropped
  onto the seat; prop = seat/back/armrests, rear wheels + push
  rims + spokes, front casters, frame, footrests, push handles.
- `mobility/cane`: standing, slight forward lean, cane in the
  right hand (handle at hip height, crook handle, tip on the
  ground), other arm relaxed.
- Props are unrigged scene objects (`prop_objects` in the build
  report, exempt from the rigged check); step 12 gates
  `mobility_audit` (segment lengths preserved, wheels/cane tip
  on the ground, seat under pelvis, hand on handle).
- Colours: `colors.mobility_frame`, `colors.mobility_seat`,
  `colors.cane_wood`.
