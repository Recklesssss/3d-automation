"""Customization Board library data — pure Python, no bpy.

v17 (Bruk's Low-Poly Character Customization Board): the
panels that are DATA, not geometry — Color Palette swatches,
Materials Style spheres, Lighting Setup (Studio) x4 — plus
the audit that proves every board panel is registered in the
modular library (presets.MODULES). Geometry panels (face /
nose / brow / eye / hair / facial hair / accessory /
expression / body / clothing) live as bounded param tables
in measurements.py + builder geometry; this module holds
their colour/material/light counterparts.

Spec wiring: ``palette`` / ``material_preset`` /
``lighting_preset`` are validated enums in measurements;
the builder (step 11) applies palette colours UNDER explicit
spec["colors"] (explicit always wins), material preset
roughness/metallic/sheen adjustments over its base table,
and creates the studio lights/camera from lighting_plan().
"""

from __future__ import annotations

from character_factory.measurements import (
    ACCESSORIES, BODY_TYPES, BOTTOM_STYLES, BROW_TYPES,
    EXPRESSIONS, EYE_TYPES, FACE_TYPES, FACIAL_HAIR_STYLES,
    HAIR_STYLES, LIGHTING_PRESETS, MATERIAL_PRESETS,
    NOSE_TYPES, PALETTE_NAMES, TOP_STYLES)

# Board Color Palette: skin swatches (light -> deep) and
# clothing swatches (charcoal/black, blues, greys) read off
# the board's bottom-left panel.
SKIN_TONES = ("#e8b48f", "#d99e73", "#c98e6a", "#a96b45",
              "#7c4a2d", "#54301e")
CLOTHING_SWATCHES = ("#3a3d42", "#1e2023", "#7d8aa0",
                     "#4a6b96", "#2c4a73", "#565b61")

# Named palettes: full colour sets for spec["colors"] keys.
# board_blue is the board man himself (blue open shirt, white
# tee, black trousers, white sneakers).
PALETTES = {
    "none": {},
    "board_blue": {
        # v36 darker warm tan: #a96b45 rendered pale
        # pink under review/studio lights (Bruk v35).
        "skin": "#935735", "hair": "#120a06",
        "top": "#365f92", "inner_top": "#f2f0ea",
        "bottom": "#232428", "belt": "#17181a",
        "shoes": "#f4f2ec", "sole": "#d8d4ca",
        "trim": "#b9bcc2", "cap": "#4a6b96",
        "glasses": "#1c1c22", "lips": "#6e3f30",
        "eyes": "#120a06", "eye_white": "#d8d2c8",
    },
    "board_warm": {
        "skin": "#d99e73", "hair": "#3a2413",
        "top": "#8a4a32", "inner_top": "#efe6d8",
        "bottom": "#4a3a2c", "belt": "#54301e",
        "shoes": "#e8e0d0", "sole": "#c9bda6",
        "trim": "#c98a3d", "cap": "#8a4a32",
        "glasses": "#2c1c10", "lips": "#b06a5a",
        "eyes": "#2a1c12",
    },
    "board_dark": {
        "skin": "#c98e6a", "hair": "#14100c",
        "top": "#232428", "inner_top": "#3a3d42",
        "bottom": "#17181a", "belt": "#0f1012",
        "shoes": "#2c2e33", "sole": "#1e2023",
        "trim": "#7d8aa0", "cap": "#232428",
        "glasses": "#0f1012", "lips": "#96524e",
        "eyes": "#14100c",
    },
    "board_earth": {
        "skin": "#a96b45", "hair": "#1f140d",
        "top": "#5c6248", "inner_top": "#e6ddc8",
        "bottom": "#4a4034", "belt": "#3a2c1e",
        "shoes": "#d8cbb2", "sole": "#b3a284",
        "trim": "#a98a5a", "cap": "#5c6248",
        "glasses": "#241a10", "lips": "#9c5a4a",
        "eyes": "#201409",
    },
}

# Board Materials Style spheres: matte skin, dark fabric,
# grey semi-gloss, light metal. Presets adjust the builder's
# per-key roughness table multiplicatively + metallic/sheen.
MATERIAL_PRESET_DATA = {
    # Board default: matte skin, fabric clothes, soft sheen.
    "board_matte": {"roughness_scale": 1.0, "metallic": 0.0,
                    "sheen": 0.08, "specular": 0.35},
    "soft_fabric": {"roughness_scale": 1.12, "metallic": 0.0,
                    "sheen": 0.35, "specular": 0.22},
    "glossy": {"roughness_scale": 0.55, "metallic": 0.0,
               "sheen": 0.15, "specular": 0.65},
    "metallic": {"roughness_scale": 0.45, "metallic": 0.85,
                 "sheen": 0.0, "specular": 0.8},
}

# Board Lighting Setup (Studio) x4. Positions are relative to
# a 1.8m character facing -Y (front = -Y): key front-left,
# fill front-right low, rim back. Energies are Eevee/Cycles
# area-light starting points, scaled by height in the plan.
_LIGHTING = {
    "none": {"world": None, "lights": ()},
    # Warm key panel: amber key, soft cool fill, faint rim.
    "warm_key": {
        "world": "#2a2622",
        "lights": (
            {"name": "StudioKey", "kind": "AREA",
             "offset": (-1.6, -2.2, 1.15), "color": "#ffb36b",
             "energy": 650.0, "size": 1.4},
            {"name": "StudioFill", "kind": "AREA",
             "offset": (1.8, -1.8, 0.55), "color": "#bcd0e8",
             "energy": 180.0, "size": 1.8},
            {"name": "StudioRim", "kind": "AREA",
             "offset": (0.9, 1.6, 1.35), "color": "#ffd9a8",
             "energy": 420.0, "size": 1.0},
        )},
    # Blue rim panel: cool blue back/rim, neutral key.
    "blue_rim": {
        "world": "#101722",
        "lights": (
            {"name": "StudioKey", "kind": "AREA",
             "offset": (-1.5, -2.2, 1.1), "color": "#e8ecf4",
             "energy": 520.0, "size": 1.4},
            {"name": "StudioFill", "kind": "AREA",
             "offset": (1.8, -1.6, 0.5), "color": "#8fb4e8",
             "energy": 140.0, "size": 1.8},
            {"name": "StudioRim", "kind": "AREA",
             "offset": (0.0, 1.8, 1.45), "color": "#4a7dff",
             "energy": 900.0, "size": 1.2},
        )},
    # Dramatic panel: hard side key, near-black fill.
    "dramatic": {
        "world": "#0c0d10",
        "lights": (
            {"name": "StudioKey", "kind": "AREA",
             "offset": (-2.2, -1.2, 1.25), "color": "#f4e8d8",
             "energy": 900.0, "size": 0.7},
            {"name": "StudioFill", "kind": "AREA",
             "offset": (2.0, -1.4, 0.45), "color": "#5a6a82",
             "energy": 45.0, "size": 2.0},
            {"name": "StudioRim", "kind": "AREA",
             "offset": (1.2, 1.7, 1.3), "color": "#c8d4e8",
             "energy": 650.0, "size": 0.8},
        )},
    # Golden panel: low warm sun-like key, amber rim.
    "golden": {
        "world": "#2e2114",
        "lights": (
            {"name": "StudioKey", "kind": "AREA",
             "offset": (-1.9, -2.0, 0.75), "color": "#ff9a3c",
             "energy": 800.0, "size": 1.1},
            {"name": "StudioFill", "kind": "AREA",
             "offset": (1.7, -1.7, 0.6), "color": "#ffd9b0",
             "energy": 160.0, "size": 1.8},
            {"name": "StudioRim", "kind": "AREA",
             "offset": (0.6, 1.7, 1.2), "color": "#ffb36b",
             "energy": 700.0, "size": 1.0},
        )},
}


def palette_colors(name: str) -> dict:
    """Colour set for a palette name (copy; loud on typos)."""
    if name not in PALETTES:
        raise ValueError(
            f"palette must be one of {', '.join(PALETTE_NAMES)}, "
            f"got {name!r}")
    return dict(PALETTES[name])


def material_preset_data(name: str) -> dict:
    if name not in MATERIAL_PRESET_DATA:
        raise ValueError(
            f"material_preset must be one of "
            f"{', '.join(MATERIAL_PRESETS)}, got {name!r}")
    return dict(MATERIAL_PRESET_DATA[name])


def lighting_plan(m) -> dict:
    """Studio lighting for this character (pure; builder adds).

    Light positions scale with height (offsets are for a 1.8m
    board man, z offset relative to chest height), each light
    aimed at the chest/face. Camera: front three-quarter at
    eye height, board hero angle. ``none`` = empty plan, the
    pre-v17 build (Trinity sets own their lighting).
    """
    preset = _LIGHTING[m.lighting_preset]
    scale = m.height_m / 1.8
    target = (0.0, 0.0, m.z_chest + m.head_height * 0.35)
    lights = []
    for light in preset["lights"]:
        ox, oy, oz = light["offset"]
        lights.append({
            "name": light["name"], "kind": light["kind"],
            "location": (ox * scale, oy * scale,
                         m.z_chest + oz * scale),
            "target": target, "color": light["color"],
            "energy": light["energy"] * scale * scale,
            "size": light["size"] * scale,
        })
    camera = None
    if lights:
        camera = {
            "name": "StudioCamera",
            "location": (0.85 * scale, -3.4 * scale,
                         m.z_chin + m.head_height * 0.45),
            "target": (0.0, 0.0, m.height_m * 0.52),
            "lens_mm": 50.0,
        }
    return {"preset": m.lighting_preset,
            "world": preset["world"], "lights": tuple(lights),
            "camera": camera}


def board_library_audit() -> dict:
    """Every board panel count vs the registered library.

    Board counts exclude legacy aliases (standard face,
    custom body, beard, jacket_tee/cardigan, short/bun/bald
    hair kept for earlier presets/Trinity).
    """
    panels = {
        "face_types": (4, len(FACE_TYPES) - 1),
        "nose_types": (6, len(NOSE_TYPES)),
        "brow_types": (4, len(BROW_TYPES)),
        "eye_types": (6, len(EYE_TYPES)),
        "hair_types": (7, len([
            h for h in HAIR_STYLES if h in (
                "swept", "quiff", "curly", "wavy",
                "side_part", "slick", "long")])),
        "facial_hair_types": (8, len(FACIAL_HAIR_STYLES) - 1),
        "accessories": (5, len(ACCESSORIES) - 1),
        "expressions": (8, len(EXPRESSIONS)),
        "body_types": (4, len(BODY_TYPES) - 1),
        "clothing_options": (6, len([
            t for t in TOP_STYLES if t in (
                "open_shirt", "hoodie", "flannel",
                "suit", "puffer", "tee")])),
        "bottom_styles": (None, len(BOTTOM_STYLES)),
        "palettes": (None, len(PALETTE_NAMES) - 1),
        "skin_tones": (6, len(SKIN_TONES)),
        "material_presets": (4, len(MATERIAL_PRESETS)),
        "lighting_presets": (4, len(LIGHTING_PRESETS) - 1),
    }
    return {
        "panels": {k: {"board": b, "library": n}
                   for k, (b, n) in panels.items()},
        "complete": all(b is None or n >= b
                        for b, n in panels.values()),
    }
