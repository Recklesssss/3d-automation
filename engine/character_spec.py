"""Validated, serializable character specifications for the procedural character library.

This module intentionally contains no Blender dependencies. It is safe to use in
the deterministic middle layer and in ordinary Python unit tests.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Mapping, Sequence

PROFILE_DATA = {
    "child": {
        "reference_height": 1.28,
        "head_radii": (0.116, 0.130, 0.146),
        "landmarks": (0.61, 0.71, 0.83, 0.95, 0.99, 1.02, 1.31),
        "shoulder_hip_width": (0.136, 0.074),
        "elbow_wrist_x": (0.172, 0.185),
        "elbow_wrist_hand_z": (0.79, 0.63, 0.53),
        "knee_ankle_z": (0.34, 0.082),
        "waist_radii": (0.116, 0.088),
        "chest_radii": (0.128, 0.096),
        "limb_radii": (0.042, 0.062),
        "shoe_dimensions": (0.102, 0.215, 0.088),
    },
    "adult_female": {
        "reference_height": 1.66,
        "head_radii": (0.132, 0.140, 0.158),
        "landmarks": (0.89, 1.01, 1.18, 1.34, 1.39, 1.43, 1.70),
        "shoulder_hip_width": (0.178, 0.096),
        "elbow_wrist_x": (0.222, 0.238),
        "elbow_wrist_hand_z": (1.10, 0.87, 0.75),
        "knee_ankle_z": (0.48, 0.092),
        "waist_radii": (0.132, 0.100),
        "chest_radii": (0.165, 0.116),
        "limb_radii": (0.050, 0.076),
        "shoe_dimensions": (0.112, 0.258, 0.098),
    },
    "adult_male": {
        "reference_height": 1.75,
        "head_radii": (0.145, 0.148, 0.168),
        "landmarks": (0.92, 1.05, 1.22, 1.39, 1.44, 1.48, 1.77),
        "shoulder_hip_width": (0.232, 0.112),
        "elbow_wrist_x": (0.278, 0.294),
        "elbow_wrist_hand_z": (1.14, 0.90, 0.77),
        "knee_ankle_z": (0.50, 0.096),
        "waist_radii": (0.160, 0.120),
        "chest_radii": (0.218, 0.148),
        "limb_radii": (0.072, 0.094),
        "shoe_dimensions": (0.134, 0.300, 0.112),
    },
}
HAIR_STYLES = {
    "none", "buzz", "crop", "curly", "swept", "side_part", "long", "ponytail", "bun", "mohawk",
    "short", "short_bangs", "quiff", "sidepart",
}
HAT_STYLES = {"none", "skull_cap"}
FACIAL_HAIR_STYLES = {"none", "stubble", "short_beard", "short_sideburns", "chin_strap", "mustache", "goatee", "full_beard"}
EYEBROW_STYLES = {"none", "normal", "thin", "bushy", "straight"}
AGE_APPEARANCES = {"child", "young", "adult", "elder"}
FACE_PRESETS = {"neutral", "rugged", "long", "round", "fine", "broad", "severe", "soft", "jaw"}

@dataclass(frozen=True)
class CharacterSpec:
    """Complete deterministic input for one reusable character build."""
    archetype: str = "child"
    hair_style: str = "short_bangs"
    hat_style: str = "none"
    shirt_rgb: tuple[float, float, float] = (0.10, 0.40, 0.88)
    trousers_rgb: tuple[float, float, float] = (0.18, 0.28, 0.44)
    shoe_rgb: tuple[float, float, float] = (0.86, 0.16, 0.18)
    sole_rgb: tuple[float, float, float] = (0.94, 0.94, 0.92)
    skin_rgb: tuple[float, float, float] = (0.94, 0.76, 0.63)
    hair_rgb: tuple[float, float, float] = (0.30, 0.18, 0.11)
    height: float | None = None
    proportions: Mapping[str, tuple[float, ...]] = field(default_factory=dict)

    def validated(self) -> "CharacterSpec":
        if self.archetype not in PROFILE_DATA:
            raise ValueError(f"Unsupported character archetype: {self.archetype!r}")
        if self.hair_style not in HAIR_STYLES:
            raise ValueError(f"Unsupported hair style: {self.hair_style!r}")
        if self.hat_style not in HAT_STYLES:
            raise ValueError(f"Unsupported hat style: {self.hat_style!r}")
        if self.height is not None and (not math.isfinite(self.height) or self.height <= 0):
            raise ValueError("Character height must be a positive finite number.")
        for name in ("shirt_rgb", "trousers_rgb", "shoe_rgb", "sole_rgb", "skin_rgb", "hair_rgb"):
            color = getattr(self, name)
            if len(color) != 3 or any(not math.isfinite(float(v)) or not 0.0 <= float(v) <= 1.0 for v in color):
                raise ValueError(f"{name} must contain three finite RGB values in [0, 1].")
        allowed = {
            key for key, default in PROFILE_DATA[self.archetype].items()
            if isinstance(default, tuple)
        }
        for key, values in self.proportions.items():
            if key not in allowed:
                raise ValueError(f"Unknown proportion field {key!r} for {self.archetype}.")
            if not values or any(not math.isfinite(float(v)) or float(v) <= 0 for v in values):
                raise ValueError(f"Proportion override {key!r} must contain positive finite values.")
            if len(values) != len(PROFILE_DATA[self.archetype][key]):
                raise ValueError(f"Proportion override {key!r} has the wrong number of values.")
        return self

    def to_dict(self) -> dict:
        return {
            "archetype": self.archetype, "hair_style": self.hair_style, "hat_style": self.hat_style,
            "shirt_rgb": list(self.shirt_rgb), "trousers_rgb": list(self.trousers_rgb),
            "shoe_rgb": list(self.shoe_rgb), "sole_rgb": list(self.sole_rgb),
            "skin_rgb": list(self.skin_rgb), "hair_rgb": list(self.hair_rgb),
            "height": self.height,
            "proportions": {k: list(v) for k, v in sorted(self.proportions.items())},
        }

    @classmethod
    def from_mapping(cls, value: Mapping) -> "CharacterSpec":
        if not isinstance(value, Mapping):
            raise TypeError("Character specification must be a mapping.")
        data = dict(value)
        if "shorts_rgb" in data and "trousers_rgb" not in data:
            data["trousers_rgb"] = data.pop("shorts_rgb")
        else:
            data.pop("shorts_rgb", None)
        if "proportions" in data:
            data["proportions"] = {k: tuple(v) for k, v in data["proportions"].items()}
        for key in ("shirt_rgb", "trousers_rgb", "shoe_rgb", "sole_rgb", "skin_rgb", "hair_rgb"):
            if key in data:
                data[key] = tuple(data[key])
        return cls(**data).validated()


def resolve_profile(spec: CharacterSpec) -> dict:
    spec.validated()
    profile = dict(PROFILE_DATA[spec.archetype])
    profile.update(spec.proportions)
    height = spec.height if spec.height is not None else profile["reference_height"]
    # Preserve the original archetype geometry scale; requested height is a
    # separate uniform assembly transform so it cannot distort local profiles.
    profile["scale"] = float(profile["reference_height"]) / 1.75
    profile["requested_height_scale"] = float(height) / float(profile["reference_height"])
    return profile
