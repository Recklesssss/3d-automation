"""Unit tests for whole-body source coordinate and scale calculations."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))

from human_basemesh_math import make_body_transform, map_makehuman_vertex


class HumanBaseMeshMathTests(unittest.TestCase):
    def setUp(self):
        self.mins = (-4.9627, -8.1676, -1.0154)
        self.maxs = (4.9627, 8.4913, 3.2147)

    def test_one_uniform_scale_fits_height_width_and_depth(self):
        transform = make_body_transform(self.mins, self.maxs, 1.75)
        self.assertAlmostEqual(
            transform["source_height"] * transform["uniform_scale"], 1.75
        )
        self.assertAlmostEqual(
            transform["expected_width"] / transform["target_height"],
            (self.maxs[0] - self.mins[0]) / (self.maxs[1] - self.mins[1]),
        )
        self.assertAlmostEqual(
            transform["expected_depth"] / transform["target_height"],
            (self.maxs[2] - self.mins[2]) / (self.maxs[1] - self.mins[1]),
        )

    def test_axis_conversion_centers_and_grounds_complete_body(self):
        transform = make_body_transform(self.mins, self.maxs, 1.75)
        bottom_center = (
            (self.mins[0] + self.maxs[0]) * 0.5,
            self.mins[1],
            (self.mins[2] + self.maxs[2]) * 0.5,
        )
        top_center = (
            bottom_center[0],
            self.maxs[1],
            bottom_center[2],
        )
        self.assertEqual(
            map_makehuman_vertex(bottom_center, transform),
            (0.0, 0.0, 0.0),
        )
        mapped_top = map_makehuman_vertex(top_center, transform)
        self.assertAlmostEqual(mapped_top[0], 0.0)
        self.assertAlmostEqual(mapped_top[1], 0.0)
        self.assertAlmostEqual(mapped_top[2], 1.75)

    def test_positive_makehuman_depth_becomes_negative_blender_y(self):
        transform = make_body_transform(self.mins, self.maxs, 1.75)
        center = (
            (self.mins[0] + self.maxs[0]) * 0.5,
            self.mins[1],
            self.maxs[2],
        )
        mapped = map_makehuman_vertex(center, transform)
        self.assertLess(mapped[1], 0.0)

    def test_archetype_reference_heights_change_only_uniform_scale(self):
        ratios = []
        for target_height in (1.28, 1.66, 1.75):
            transform = make_body_transform(self.mins, self.maxs, target_height)
            ratios.append((
                transform["expected_width"] / target_height,
                transform["expected_depth"] / target_height,
            ))
        for ratio in ratios[1:]:
            self.assertAlmostEqual(ratio[0], ratios[0][0])
            self.assertAlmostEqual(ratio[1], ratios[0][1])

    def test_degenerate_or_invalid_dimensions_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "positive spans"):
            make_body_transform((0, 0, 0), (1, 0, 1), 1.0)
        with self.assertRaisesRegex(ValueError, "positive finite"):
            make_body_transform(self.mins, self.maxs, 0.0)
        with self.assertRaisesRegex(ValueError, "three coordinates"):
            map_makehuman_vertex((1, 2), make_body_transform(self.mins, self.maxs, 1.0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
