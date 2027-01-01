"""Pure-Python logic for --inspect-garments (no Blender imports).

Bruk asked to see the shirt and pants NEXT TO the character so he
can inspect the garments alone. The Blender builder duplicates
exactly the objects steps 07_top / 08_bottom built, translates the
top group to the character's right and the bottom group to the
left (same height), and strips rig influence from the copies.

Naming / offsets / modifier policy live here so they are unit
tested without Blender; blender_build.py only executes the plan.
"""

from __future__ import annotations

import argparse

# Metres from the character centreline. Wide enough that a child
# or adult top (sleeves included) clears the character, close
# enough to stay in one viewport frame at normal zoom.
INSPECT_TOP_OFFSET_X = 1.2    # character's right (+X)
INSPECT_BOTTOM_OFFSET_X = -1.2  # character's left (-X)

INSPECT_COLLECTIONS = {
    "top": "INSPECT_Top_Garments",
    "bottom": "INSPECT_Bottom_Garments",
}

# Modifiers that would deform/hide an inspect copy. Solidify (and
# any other shape modifier) is KEPT so the copy shows the real
# cloth thickness Bruk is judging.
INSPECT_REMOVED_MODIFIER_TYPES = frozenset({"ARMATURE", "MASK"})


def parse_build_args(argv):
    """CLI for blender_build.py (kept pure for flag tests)."""
    parser = argparse.ArgumentParser(
        description="Parametric character factory")
    parser.add_argument("--spec", default=None,
                        help="character spec JSON path (with "
                             "--preset: overrides deep-merged "
                             "over the preset)")
    parser.add_argument("--preset", default=None,
                        help="registered preset name from "
                             "character_factory/presets/ "
                             "(e.g. square_jawed_man)")
    parser.add_argument("--out", required=True,
                        help="output directory")
    parser.add_argument(
        "--inspect-garments", action="store_true",
        help="also place unrigged copies of the top garments "
             f"at x={INSPECT_TOP_OFFSET_X:+.1f}m and the bottom "
             f"garments at x={INSPECT_BOTTOM_OFFSET_X:+.1f}m "
             "for inspection (default: off, build unchanged)")
    args = parser.parse_args(argv)
    if not args.spec and not args.preset:
        parser.error("one of --spec or --preset is required")
    return args


def inspect_modifier_kept(modifier_type: str) -> bool:
    """True if a modifier survives onto an inspect copy."""
    return modifier_type not in INSPECT_REMOVED_MODIFIER_TYPES


def _clean_names(names):
    """Dedupe preserving build order; never copy a copy."""
    seen, out = set(), []
    for name in names:
        if name in seen or name.startswith("INSPECT_"):
            continue
        seen.add(name)
        out.append(name)
    return out


def inspect_garment_plan(top_names, bottom_names):
    """[(source, copy_name, group, offset_xyz), ...] to duplicate.

    top_names / bottom_names are the objects steps 07_top and
    08_bottom created (one-piece Tee/Outer/Bottom sewn layers +
    collar/waistband/stitch details, whatever was built).
    Copies keep the source height (z unchanged) so Bruk compares
    garment against garment at true position.
    """
    top = _clean_names(top_names)
    bottom = _clean_names(bottom_names)
    overlap = sorted(set(top) & set(bottom))
    if overlap:
        raise ValueError(
            f"garment objects in both top and bottom: {overlap}")
    plan = []
    for group, names, offset_x in (
            ("top", top, INSPECT_TOP_OFFSET_X),
            ("bottom", bottom, INSPECT_BOTTOM_OFFSET_X)):
        prefix = "INSPECT_Top_" if group == "top" \
            else "INSPECT_Bottom_"
        for name in names:
            plan.append({
                "source": name,
                "name": prefix + name,
                "group": group,
                "collection": INSPECT_COLLECTIONS[group],
                "offset": (offset_x, 0.0, 0.0),
            })
    return tuple(plan)
