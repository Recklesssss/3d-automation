"""Parametric character factory.

MakeHuman's idea, rebuilt on our own terms: explicit measurements
(measurements.py), an explicit ordered build plan (plan.py), wardrobe
derived from the same measurements (wardrobe.py), and a Blender
builder that executes the plan step by step (blender_build.py).
Low-poly faceted style by construction — no borrowed base mesh.
"""

from character_factory.head import (head_audit, head_mesh,
                                     head_planes, nose_mesh,
                                     surface_y_at)
from character_factory.measurements import (
    Measurements, measure, style_density, style_shading_policy)
from character_factory import procedure
from character_factory.plan import PLAN, plan_as_text, validate_plan
from character_factory.presets import (
    MODULES, compose_spec, list_modules, list_presets, load_preset)
from character_factory.library import (
    board_library_audit, lighting_plan, palette_colors)
from character_factory.wardrobe import Wardrobe, wardrobe_for

__all__ = [
    "Measurements", "measure", "style_density",
    "style_shading_policy", "head_planes", "head_audit",
    "head_mesh", "nose_mesh", "surface_y_at",
    "PLAN", "plan_as_text", "validate_plan", "procedure",
    "Wardrobe", "wardrobe_for",
    "MODULES", "compose_spec", "list_modules", "list_presets",
    "load_preset",
    "board_library_audit", "lighting_plan", "palette_colors",
]
