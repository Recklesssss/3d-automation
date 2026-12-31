"""The explicit, ordered character build plan — pure Python, no bpy.

Bruk's requirement: build "plan by plan, step by step, without jumping
over anything". This module is that contract. Every build runs these
13 steps in this order; each step declares what it depends on, what it
consumes and what it produces. :func:`validate_plan` proves the plan
is sound (no step depends on a later or missing step), and
blender_build.py executes exactly this list, printing each step as it
runs, so a build log can be audited against the plan line by line.

Wardrobe steps (07-09, v7 outfit system) depend only on 01_measure, not on the body
mesh: garment dimensions are calculated from measurements, never
copied from body faces. That is the whole point of owning the
measurement model.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    id: str
    title: str
    depends_on: tuple[str, ...]
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]


PLAN: tuple[Step, ...] = (
    Step("01_measure", "Compute measurements from spec",
         depends_on=(),
         inputs=("spec dict (gender/age/muscle/weight/height/overrides)",),
         outputs=("Measurements (every landmark, width, radius, joint)",)),
    Step("02_body", "Build torso, neck, arms, legs (lofted low-poly rings)",
         depends_on=("01_measure",),
         inputs=("Measurements",),
         outputs=("Torso/Neck/UpperArm/Forearm/Thigh/Shin meshes",)),
    Step("03_head_face", "Build head and face features",
         depends_on=("01_measure", "02_body"),
         inputs=("Measurements (head size, chin/crown landmarks)",),
         outputs=("Head, Eyes, Brows, Nose, Mouth meshes",)),
    Step("04_hands_feet", "Build hands (palm + fingers) and feet",
         depends_on=("01_measure", "02_body"),
         inputs=("Measurements (hand/foot size, wrist/ankle joints)",),
         outputs=("Hand/Finger/Foot meshes",)),
    Step("05_rig", "Build armature from joint positions",
         depends_on=("01_measure",),
         inputs=("Measurements (joint positions, landmarks)",),
         outputs=("Armature: root/hips/spine/chest/neck/head/jaw, "
                  "clavicles, arms+hands+fingers, legs+feet+toes",)),
    Step("06_skin_weights", "Assign vertex groups / skin weights",
         depends_on=("02_body", "03_head_face", "04_hands_feet", "05_rig"),
         inputs=("Body/head/hand/foot meshes", "Armature bone names"),
         outputs=("Vertex groups with joint blending, armature modifiers",)),
    Step("07_top", "Build top outfit (tee + open outer layer panels)",
         depends_on=("01_measure", "05_rig"),
         inputs=("TopSpec from wardrobe.py (body dims + ease/layer offset)",),
         outputs=("Tee/outer panel/sleeve meshes, weighted to torso/arm bones",)),
    Step("08_bottom", "Build bottom outfit (jeans/shorts/skirt + belt)",
         depends_on=("01_measure", "05_rig"),
         inputs=("BottomSpec from wardrobe.py (body dims + ease)",),
         outputs=("Bottom/belt/leg or skirt meshes, weighted to hips/leg bones",)),
    Step("09_shoes", "Build sneakers from wardrobe spec (sole/toe cap/collar)",
         depends_on=("01_measure", "05_rig"),
         inputs=("ShoeSpec from wardrobe.py (foot dims + ease)",),
         outputs=("Sneaker meshes, weighted to foot bones",)),
    Step("10_hair", "Build hair cap from wardrobe spec",
         depends_on=("01_measure", "03_head_face", "05_rig"),
         inputs=("HairSpec from wardrobe.py (head radii + offset)",),
         outputs=("Hair mesh, weighted to head bone",)),
    Step("11_materials", "Apply flat-colour materials from spec",
         depends_on=("02_body", "03_head_face", "07_top", "08_bottom",
                     "09_shoes", "10_hair"),
         inputs=("Spec colours (hex) with defaults", "All meshes"),
         outputs=("Skin/Top/InnerTop/Bottom/Belt/Shoes/Sole/Hair/Eye materials",)),
    Step("12_validate", "Validate build against measurements",
         depends_on=("06_skin_weights", "07_top", "08_bottom", "09_shoes",
                     "10_hair", "11_materials"),
         inputs=("Measurements", "Wardrobe specs", "Built objects/armature"),
         outputs=("build_report dict (objects, bones, height check, "
                  "garment clearance check)",)),
    Step("13_save", "Save .blend + measurements.json + build_report.json",
         depends_on=("12_validate",),
         inputs=("Validated scene", "Measurements", "Build report"),
         outputs=("character.blend", "measurements.json", "build_report.json")),
)


def validate_plan(plan: tuple[Step, ...] = PLAN) -> list[str]:
    """Return a list of plan defects; empty list means the plan is sound.

    Checks: unique ids, every dependency exists, every dependency
    appears strictly earlier in the order (nothing skipped, no cycles
    possible), and ids are numbered in execution order.
    """
    problems: list[str] = []
    seen: dict[str, int] = {}
    for index, step in enumerate(plan):
        if step.id in seen:
            problems.append(f"duplicate step id: {step.id}")
        seen[step.id] = index
    for index, step in enumerate(plan):
        for dep in step.depends_on:
            if dep not in seen:
                problems.append(f"{step.id} depends on missing step {dep}")
            elif seen[dep] >= index:
                problems.append(
                    f"{step.id} depends on {dep}, which does not run before it")
        expected_prefix = f"{index + 1:02d}_"
        if not step.id.startswith(expected_prefix):
            problems.append(
                f"step at position {index + 1} should start with "
                f"{expected_prefix!r}, got {step.id!r}")
    return problems


def plan_as_text(plan: tuple[Step, ...] = PLAN) -> str:
    """Human-readable rendering of the plan, for docs and build logs."""
    lines = []
    for step in plan:
        deps = ", ".join(step.depends_on) if step.depends_on else "-"
        lines.append(f"{step.id}  {step.title}")
        lines.append(f"    depends_on: {deps}")
        lines.append(f"    inputs:     {'; '.join(step.inputs)}")
        lines.append(f"    outputs:    {'; '.join(step.outputs)}")
    return "\n".join(lines)
