"""Pure-Python tests for the deterministic character specification."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))

from character_spec import CharacterSpec, resolve_profile


class CharacterSpecTests(unittest.TestCase):
    def test_default_spec_is_stable_and_serializable(self):
        spec = CharacterSpec().validated()
        self.assertEqual(spec.to_dict(), CharacterSpec.from_mapping(spec.to_dict()).to_dict())

    def test_profiles_use_named_reference_dimensions(self):
        child = resolve_profile(CharacterSpec(archetype="child"))
        male = resolve_profile(CharacterSpec(archetype="adult_male"))
        self.assertAlmostEqual(child["scale"], 1.28 / 1.75)
        self.assertAlmostEqual(male["scale"], 1.0)
        self.assertEqual(male["head_radii"], (0.145, 0.148, 0.168))
        self.assertEqual(child["shoe_dimensions"], (0.102, 0.215, 0.088))

    def test_height_scales_profile_deterministically(self):
        profile = resolve_profile(CharacterSpec(archetype="adult_male", height=1.90))
        self.assertAlmostEqual(profile["scale"], 1.0)
        self.assertAlmostEqual(profile["requested_height_scale"], 1.90 / 1.75)

    def test_named_proportion_override_is_applied(self):
        spec = CharacterSpec(
            archetype="adult_male",
            proportions={"head_radii": (0.12, 0.13, 0.15)},
        ).validated()
        self.assertEqual(resolve_profile(spec)["head_radii"], (0.12, 0.13, 0.15))

    def test_unknown_proportion_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unknown proportion"):
            CharacterSpec(proportions={"mystery": (1.0,)}).validated()

    def test_scalar_profile_metadata_cannot_be_overridden_as_a_proportion(self):
        with self.assertRaisesRegex(ValueError, "Unknown proportion"):
            CharacterSpec(
                archetype="adult_male",
                proportions={"reference_height": (1.80,)},
            ).validated()

    def test_invalid_color_and_height_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "RGB"):
            CharacterSpec(shirt_rgb=(1.2, 0.2, 0.3)).validated()
        with self.assertRaisesRegex(ValueError, "height"):
            CharacterSpec(height=0.0).validated()

    def test_invalid_archetype_and_hair_are_rejected(self):
        with self.assertRaises(ValueError):
            CharacterSpec(archetype="unknown").validated()
        with self.assertRaises(ValueError):
            CharacterSpec(hair_style="unknown").validated()

    def test_legacy_shorts_color_alias_migrates_to_trousers(self):
        spec = CharacterSpec.from_mapping({
            "archetype": "adult_male",
            "shorts_rgb": [0.12, 0.24, 0.48],
        })
        self.assertEqual(spec.trousers_rgb, (0.12, 0.24, 0.48))
        self.assertIn("trousers_rgb", spec.to_dict())
        self.assertNotIn("shorts_rgb", spec.to_dict())

    def test_explicit_trousers_color_takes_precedence_over_legacy_alias(self):
        spec = CharacterSpec.from_mapping({
            "archetype": "adult_male",
            "trousers_rgb": [0.10, 0.20, 0.30],
            "shorts_rgb": [0.90, 0.80, 0.70],
        })
        self.assertEqual(spec.trousers_rgb, (0.10, 0.20, 0.30))



if __name__ == "__main__":
    unittest.main(verbosity=2)
