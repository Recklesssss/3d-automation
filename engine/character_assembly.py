"""Deterministic assembly and manifest validation for reusable characters."""
from __future__ import annotations

import json


def finalize_character_assembly(armature, component_objects, spec):
    """Validate rig parenting and persist a stable component manifest."""
    components = sorted(component_objects, key=lambda obj: obj.name)
    names = [obj.name for obj in components]
    if len(names) != len(set(names)):
        raise ValueError("Character assembly contains duplicate component names.")
    invalid = [
        obj.name for obj in components
        if obj.type != "MESH" or obj.parent != armature
    ]
    if invalid:
        raise ValueError(
            "Character components must be mesh objects parented to the character armature: "
            + ", ".join(invalid)
        )
    armature["character_component_count"] = len(components)
    armature["character_component_names"] = json.dumps(names, separators=(",", ":"))
    armature["character_spec_json"] = json.dumps(
        spec.to_dict(), sort_keys=True, separators=(",", ":")
    )
    armature["character_spec_version"] = "1.0"
    armature["character_assembly"] = "engine.character_assembly.finalize_character_assembly"
    return armature
