"""v23: YouTube procedure ops + board shaping wiring."""
import math
import pathlib
import unittest

from character_factory import procedure as pr
from character_factory.measurements import measure
from character_factory.presets import compose_spec


def _box():
    return pr.subdiv_cube(0.1, 0.1, 0.2, 0.0, levels=0)


class ProcedureOpsTests(unittest.TestCase):
    def test_subdiv_cube_counts(self):
        v, f = pr.subdiv_cube(0.1, 0.1, 0.2, 0.0, levels=2)
        self.assertEqual((len(v), len(f)), (98, 96))

    def test_mirror_half_symmetric_and_shared_plane(self):
        v, f = pr.subdiv_cube(0.1, 0.1, 0.2, 0.0, levels=1)
        v2, f2 = pr.mirror_half(v, f)
        keys = {(round(x, 9), round(y, 9), round(z, 9))
                for x, y, z in v2}
        for x, y, z in v2:
            self.assertIn((round(-x, 9), round(y, 9), round(z, 9)),
                          keys)
        plane = [p for p in v2 if abs(p[0]) < 1e-9]
        self.assertTrue(plane)
        self.assertEqual(len(plane), len(set(plane)))

    def test_loop_cut_rings_interpolates(self):
        out = pr.loop_cut_rings([(0.0, 1.0), (1.0, 3.0)], cuts=1)
        self.assertEqual(out, [(0.0, 1.0), (0.5, 2.0), (1.0, 3.0)])

    def test_extrude_ring_and_profile(self):
        v, f = _box()
        ring = [0, 1, 2, 3]
        v2, faces, new = pr.extrude_ring(v, ring, (0, 0, -0.1),
                                         cap=True)
        self.assertEqual(len(new), 4)
        self.assertTrue(all(v2[i][2] == -0.1 for i in new))
        orig, ext = pr.extrude_profile([(0, 0, 0)], (0, 0, 1))
        self.assertEqual(ext, [(0, 0, 1)])

    def test_shrink_fatten_moves_along_normal(self):
        v, f = pr.subdiv_cube(0.1, 0.1, 0.2, 0.0, levels=1)
        fat = pr.shrink_fatten(v, f, 0.01)
        self.assertGreater(max(abs(p[0]) for p in fat),
                           max(abs(p[0]) for p in v))
        thin = pr.shrink_fatten(v, f, -0.01)
        self.assertLess(max(abs(p[0]) for p in thin),
                        max(abs(p[0]) for p in v))

    def test_edge_slide_smooth_reduces_spike_pinned_stays(self):
        v, f = pr.subdiv_cube(0.1, 0.1, 0.2, 0.0, levels=1)
        v = list(v)
        v[0] = (v[0][0] + 0.05, v[0][1], v[0][2])
        out = pr.edge_slide_smooth(v, f, iterations=2, factor=0.5,
                                   pinned=[1])
        self.assertLess(out[0][0], v[0][0])
        self.assertEqual(out[1], v[1])

    def test_to_sphere_round(self):
        out = pr.to_sphere_round([(2.0, 0.0, 0.0)], (0, 0, 0),
                                 1.0, amount=1.0)
        self.assertAlmostEqual(out[0][0], 1.0)

    def test_proportional_pull_falloff_and_mirror(self):
        verts = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0),
                 (-1.0, 0.0, 0.0)]
        out = pr.mirrored_pull(verts, (0.5, 0, 0), (0.1, 0, 0),
                               radius=0.6)
        self.assertGreater(out[1][0], 1.0)   # dragged out
        self.assertLess(out[2][0], -1.0)      # mirrored drag
        far = pr.proportional_pull(verts, (5, 0, 0), (1, 0, 0),
                                   radius=0.5)
        self.assertEqual(far, verts)


class BoardShapingTests(unittest.TestCase):
    def _m(self):
        return measure(compose_spec("board_man"))

    def test_torso_shaping_bounded_and_caps_pinned(self):
        m = self._m()
        # Synthetic torso loft: 5 rings x 8 sides.
        verts, faces = [], []
        for zi, z in enumerate((m.z_hip - 0.1, m.z_waist,
                                m.z_chest, m.z_shoulder)):
            for i in range(8):
                a = 2 * math.pi * i / 8
                verts.append((math.cos(a) * 0.18,
                              math.sin(a) * 0.12, z))
        for r in range(3):
            for i in range(8):
                j = (i + 1) % 8
                faces.append((r * 8 + i, r * 8 + j,
                              (r + 1) * 8 + j, (r + 1) * 8 + i))
        out = pr.shape_board_torso(verts, faces, m)
        self.assertEqual(len(out), len(verts))
        for a, b in zip(verts, out):
            self.assertLess(math.dist(a, b), 0.012)
        # Chest front moved forward or waist tucked: shape changed.
        self.assertTrue(any(math.dist(a, b) > 0.001
                            for a, b in zip(verts, out)))

    def test_limb_shaping_bounded(self):
        m = self._m()
        verts, faces = [], []
        for r, z in enumerate((0.4, 0.7, 1.0)):
            for i in range(8):
                a = 2 * math.pi * i / 8
                verts.append((0.1 + math.cos(a) * 0.07,
                              math.sin(a) * 0.07, z))
        for r in range(2):
            for i in range(8):
                j = (i + 1) % 8
                faces.append((r * 8 + i, r * 8 + j,
                              (r + 1) * 8 + j, (r + 1) * 8 + i))
        out = pr.shape_board_limb(verts, faces, "Thigh.L", m)
        for a, b in zip(verts, out):
            self.assertLess(math.dist(a, b), 0.008)

    def test_builder_wiring_and_doc(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        src = (root / "character_factory/build_parts.py") \
            .read_text(encoding="utf-8")
        self.assertIn("shape_board_torso", src)
        self.assertIn("shape_board_limb", src)
        self.assertIn('_procedure_shape(ctx, obj, "torso")', src)
        doc = (root / "character_factory/YOUTUBE_PROCEDURE.md") \
            .read_text(encoding="utf-8")
        for op in pr.__all__:
            self.assertIn(op, doc, op)
        head = (root / "character_factory/head.py").read_text(encoding="utf-8")
        self.assertIn("from character_factory.procedure import",
                      head)


if __name__ == "__main__":
    unittest.main()
