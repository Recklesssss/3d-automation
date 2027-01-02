"""Modular preset registry — characters as data, not copied code.

Bruk's idea (2027-01-01): "copy a code, example for the head
square jawed man, then you just copy and paste it" — made
systematic. A character is a PRESET: a small JSON file naming
modules (head/square, hair/swept, top/jacket_tee, ...) plus the
parameter values those modules take. Copying a character means
copying ~20 lines of JSON and tweaking numbers; a new predator
for HUNTED is a new preset file, zero new code. New part TYPES
are one new module; every preset reuses it.

Composition (the only way specs are built from presets)::

    spec = compose_spec("square_jawed_man",
                        {"expression": "angry",
                         "head": {"jaw": 1.25},
                         "colors": {"top": "#101010"}})

Overrides deep-merge over the preset spec (dicts merge key by
key, everything else replaces). A preset may also ``extends``
another preset; the child deep-merges over the parent.

Module contract: see MODULES.md. Every module id in a preset
must exist in MODULES below, and the module selection must agree
with the spec fields it drives (top/jacket_tee <=>
spec["top_style"] == "jacket_tee") — a preset that lies about
what it builds fails loudly at load, not in Blender.

Pure Python, no bpy. Preset files live in presets/*.json next
to this module; the registry is the directory, so dropping a
new JSON file in registers it.
"""

from __future__ import annotations

import copy
import json
import os
import re

from character_factory.measurements import (
    ACCESSORIES, BODY_TYPES, BOTTOM_STYLES, BROW_TYPES,
    EXPRESSIONS, EYE_TYPES, FACE_TYPES, FACIAL_HAIR_STYLES,
    HAIR_STYLES, HEAD_SHAPE_BOUNDS, LIGHTING_PRESETS,
    MATERIAL_PRESETS, MOBILITY_STYLES, NOSE_TYPES,
    PALETTE_NAMES, STYLE_MODES, TOP_STYLES, measure)

PRESET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "presets")
_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")

# ---------------------------------------------------------------------------
# Module registry: id -> contract. ``spec_field`` is the spec key
# the module selection drives (None for head modules, which drive
# the bounded head-shape params instead). ``requires`` /
# ``provides`` are the socket contract from MODULES.md: what the
# module needs from measurements, what it guarantees the builder.
# ---------------------------------------------------------------------------

_HEAD_MODULES = {
    "head/square": "broad jaw, strong chin, heavy brow",
    "head/round": "narrow jaw, small chin, full cheeks",
    "head/elder": "leaner cheeks, heavy brow, age proportions",
    "head/child": "full cheeks, small jaw/chin, light brow",
    "head/standard": "measurement-model default face",
}


def _module(kind, description, spec_field=None, params=()):
    return {"kind": kind, "description": description,
            "spec_field": spec_field, "params": tuple(params),
            "requires": ("measurements",),
            "provides": (f"{kind} geometry", "rig weights")}


MODULES = {}
for _id, _desc in _HEAD_MODULES.items():
    MODULES[_id] = _module("head", _desc,
                           params=tuple(HEAD_SHAPE_BOUNDS))
for _kind, _styles, _field in (
        ("hair", HAIR_STYLES, "hair_style"),
        ("facial_hair", FACIAL_HAIR_STYLES, "facial_hair"),
        ("accessory", ACCESSORIES, "accessory"),
        ("expression", tuple(EXPRESSIONS), "expression"),
        ("top", TOP_STYLES, "top_style"),
        ("bottom", BOTTOM_STYLES, "bottom_style"),
        ("mobility", MOBILITY_STYLES, "mobility"),
        # v17 Customization Board panels.
        ("face", tuple(FACE_TYPES), "face_type"),
        ("nose", tuple(NOSE_TYPES), "nose_type"),
        ("brow", tuple(BROW_TYPES), "brow_type"),
        ("eye", tuple(EYE_TYPES), "eye_type"),
        ("body", tuple(BODY_TYPES), "body_type"),
        ("palette", PALETTE_NAMES, "palette"),
        ("material", MATERIAL_PRESETS, "material_preset"),
        ("lighting", LIGHTING_PRESETS, "lighting_preset"),
        # v18 style switch (board flat facets / smooth legacy).
        ("style", STYLE_MODES, "style_mode")):
    for _style in _styles:
        MODULES[f"{_kind}/{_style}"] = _module(
            _kind, f"{_kind} style {_style!r}", spec_field=_field)


def list_modules(kind: str | None = None) -> tuple[str, ...]:
    """Registered module ids, optionally filtered by kind."""
    return tuple(sorted(
        mid for mid, mod in MODULES.items()
        if kind is None or mod["kind"] == kind))


def list_presets(preset_dir: str = PRESET_DIR) -> tuple[str, ...]:
    """Registered preset names (the presets/ directory is the
    registry — drop a JSON file in and it is listed)."""
    if not os.path.isdir(preset_dir):
        return ()
    return tuple(sorted(
        fname[:-5] for fname in os.listdir(preset_dir)
        if fname.endswith(".json")
        and _NAME_RE.match(fname[:-5])))


def deep_merge(base: dict, overrides: dict) -> dict:
    """New dict: overrides deep-merged over base.

    Dicts merge key by key (so {"head": {"jaw": 1.25}} keeps the
    preset's chin/cheek/brow); any other value replaces. Neither
    input is mutated — presets are shared, immutable data.
    """
    if not isinstance(base, dict) or not isinstance(overrides, dict):
        raise ValueError("deep_merge needs two dicts")
    out = copy.deepcopy(base)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _check_name(name: str) -> str:
    if not isinstance(name, str) or not _NAME_RE.match(name):
        raise ValueError(
            f"preset name must match [a-z][a-z0-9_]*, got {name!r}")
    return name


def load_preset(name: str, preset_dir: str = PRESET_DIR) -> dict:
    """Load + validate one preset document (extends resolved).

    Returns {"name", "description", "modules", "spec"} with the
    spec fully composed from any parent preset. Unknown names
    raise with the available list — never a silent default.
    """
    _check_name(name)
    path = os.path.join(preset_dir, f"{name}.json")
    if not os.path.isfile(path):
        raise ValueError(
            f"unknown preset {name!r}; available: "
            f"{', '.join(list_presets(preset_dir)) or '(none)'}")
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    return _resolve(doc, preset_dir, seen=(name,))


def _resolve(doc: dict, preset_dir: str, seen: tuple) -> dict:
    if not isinstance(doc, dict):
        raise ValueError("preset must be a JSON object")
    parent_name = doc.get("extends")
    if parent_name is not None:
        if parent_name in seen:
            raise ValueError(
                f"preset extends cycle: {' -> '.join(seen + (parent_name,))}")
        _check_name(parent_name)
        parent_path = os.path.join(preset_dir, f"{parent_name}.json")
        if not os.path.isfile(parent_path):
            raise ValueError(f"unknown preset {parent_name!r} "
                             f"(extends of {seen[-1]!r})")
        with open(parent_path, encoding="utf-8") as f:
            parent = _resolve(json.load(f), preset_dir,
                              seen + (parent_name,))
        # Merge parent under child (child wins, deep).
        merged = deep_merge(
            {k: parent[k] for k in ("modules", "spec")},
            {k: doc[k] for k in ("modules", "spec") if k in doc})
        doc = {**doc, **merged}
    for key in ("name", "modules", "spec"):
        if key not in doc:
            raise ValueError(f"preset missing {key!r}: {doc.get('name')!r}")
    _validate_modules(doc["modules"], doc["spec"])
    # The composed spec must measure cleanly (bounds, enums,
    # head-shape params) before anyone opens Blender.
    measure(doc["spec"])
    return {"name": doc["name"],
            "description": doc.get("description", ""),
            "modules": dict(doc["modules"]),
            "spec": copy.deepcopy(doc["spec"])}


def _validate_modules(modules: dict, spec: dict) -> None:
    if not isinstance(modules, dict) or not modules:
        raise ValueError("preset modules must be a non-empty object")
    for slot, module_id in modules.items():
        mod = MODULES.get(module_id)
        if mod is None:
            raise ValueError(
                f"unknown module {module_id!r} in slot {slot!r}; "
                f"known: {', '.join(list_modules())}")
        if mod["kind"] != slot:
            raise ValueError(
                f"module {module_id!r} is kind {mod['kind']!r}, "
                f"not slot {slot!r}")
        field = mod["spec_field"]
        if field is not None:
            style = module_id.split("/", 1)[1]
            if spec.get(field) != style:
                raise ValueError(
                    f"preset module {module_id!r} disagrees with "
                    f"spec {field}={spec.get(field)!r}")


def compose_spec(preset: str | dict,
                 overrides: dict | None = None,
                 preset_dir: str = PRESET_DIR) -> dict:
    """Full character spec from a preset + overrides.

    ``preset`` is a registered name or an already-loaded preset
    document. Overrides deep-merge over the preset spec and the
    result is validated by measure() so a bad override fails
    here, in pure Python, not mid-Blender-build.
    """
    doc = load_preset(preset, preset_dir) \
        if isinstance(preset, str) else preset
    spec = deep_merge(doc["spec"], overrides or {})
    measure(spec)
    return spec
