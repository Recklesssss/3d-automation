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

## Phase 2 — Face identity + expressions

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

## Phase 3 — Real garment patterns + hair styles

**Entry:** Phase 2 exit criteria pass.

Steps, in order:
1. Shirt pattern upgrade: neckline shapes, collar, cuffs, hem
   styles, short/long sleeves — all as wardrobe.py parameters with
   ease constants.
2. Pants pattern upgrade: waistband, fly/seam suggestion, shorts/
   joggers variants, dress/skirt silhouette from hip/waist measures.
3. Shoes: toe box, heel, ankle collar from foot measurements.
4. Hair styles (crop, quiff, ponytail, long, buzz, bald) built from
   hair-cap measurements + style parameters; facial hair.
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
- Wardrobe is always calculated from measurements, never copied
  from body faces.
- The plan in `plan.py` is updated *before* the builder changes;
  build logs must always match the plan.
- Pure-Python logic gets pure-Python tests; Blender steps get a
  validation check in step 12 or its successor.
