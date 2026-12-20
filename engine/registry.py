"""Capability Registry loader, schema validator, and compatibility checker."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Tuple

from jsonschema import Draft202012Validator


def _parse_version(version_str: str) -> tuple[int, int, int]:
    match = re.match(r"^(\d+)\.(\d+)(?:\.(\d+))?", version_str.strip())
    if not match:
        raise ValueError(f"Invalid version string: {version_str!r}")
    return (
        int(match.group(1)),
        int(match.group(2)),
        int(match.group(3) or 0),
    )


class CapabilityRegistry:
    def __init__(self, entries: list[dict[str, Any]], entry_schema: dict[str, Any]):
        self._entry_validator = Draft202012Validator(entry_schema)
        self._by_id: dict[str, dict[str, Any]] = {}
        for entry in entries:
            self._entry_validator.validate(entry)
            cap_id = entry["id"]
            if cap_id in self._by_id:
                raise ValueError(f"Duplicate capability ID in registry: {cap_id}")
            self._by_id[cap_id] = entry

    @classmethod
    def from_files(cls, registry_path: str | Path, schema_path: str | Path) -> "CapabilityRegistry":
        with open(registry_path, encoding="utf-8") as f:
            data = json.load(f)
        entries = data["capabilities"] if isinstance(data, dict) else data
        with open(schema_path, encoding="utf-8") as f:
            schema = json.load(f)
        return cls(entries, schema)

    def get(self, capability_id: str) -> dict[str, Any] | None:
        return self._by_id.get(capability_id)

    def all_entries(self) -> list[dict[str, Any]]:
        return list(self._by_id.values())

    def check_executable(
        self, capability_id: str, blender_version: str
    ) -> Tuple[bool, str]:
        entry = self._by_id.get(capability_id)
        if entry is None:
            return False, f"Capability '{capability_id}' is not registered."
        status = entry["status"]
        if status not in ("registered", "validated"):
            return (
                False,
                f"Capability '{capability_id}' has status '{status}' and is not executable.",
            )
        compat = entry.get("compatibility", {})
        current = _parse_version(blender_version)
        b_min = compat.get("blender_min")
        b_max = compat.get("blender_max")
        if b_min and current < _parse_version(b_min):
            return (
                False,
                f"Capability '{capability_id}' requires Blender >= {b_min}, found {blender_version}.",
            )
        if b_max and current > _parse_version(b_max):
            return (
                False,
                f"Capability '{capability_id}' requires Blender <= {b_max}, found {blender_version}.",
            )
        return True, "OK"

    def validate_parameters(
        self, capability_id: str, parameters: dict[str, Any]
    ) -> Tuple[bool, str]:
        entry = self._by_id.get(capability_id)
        if entry is None:
            return False, f"Capability '{capability_id}' is not registered."
        validator = Draft202012Validator(entry["parameters_schema"])
        errors = sorted(validator.iter_errors(parameters), key=lambda e: list(e.path))
        if errors:
            return False, f"Invalid parameters for '{capability_id}': {errors[0].message}"
        return True, "OK"
