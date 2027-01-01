import math
import unittest

from pmx_toolkit import boundary_loops, p95, resample_closed, triangle_plane

from _synth import box_geometry


class SectionKernelTests(unittest.TestCase):
    def test_box_slice_perimeter_and_extents_match_analytic_truth(self):
        width, height, depth = 3.0, 10.0, 2.5
        positions, faces = box_geometry(1.0, 1.0 + width, -5.0, -5.0 + height, 0.25, 0.25 + depth)
        cut_y = -5.0 + 4.3
        segments = triangle_plane(positions, faces, axis=1, value=cut_y)
        self.assertTrue(segments)
        for p0, p1 in segments:
            self.assertAlmostEqual(p0[1], cut_y, places=10)
            self.assertAlmostEqual(p1[1], cut_y, places=10)
        total_length = sum(math.dist(p0, p1) for p0, p1 in segments)
        self.assertAlmostEqual(total_length, 2.0 * (width + depth), places=9)
        xs = [p[0] for seg in segments for p in seg]
        zs = [p[2] for seg in segments for p in seg]
        self.assertAlmostEqual(max(xs) - min(xs), width, places=9)
        self.assertAlmostEqual(max(zs) - min(zs), depth, places=9)

    def test_plane_angles_and_coplanar_and_invalid_axis(self):
        single = [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]
        self.assertEqual(triangle_plane(single, [(0, 1, 2)], axis=2, value=0.0), [])
        seg = triangle_plane(single, [(0, 1, 2)], axis=0, value=0.25)
        self.assertEqual(len(seg), 1)
        expected_pts = [(0.25, 0.0, 0.0), (0.25, 0.75, 0.0)]
        for got, exp in zip(sorted(seg[0], key=lambda p: p[1]), expected_pts):
            for a, b in zip(got, exp):
                self.assertAlmostEqual(a, b, places=12)
        with self.assertRaises(ValueError):
            triangle_plane(single, [(0, 1, 2)], axis=3, value=0.0)

    def test_boundary_loops_closed_open_and_nonmanifold(self):
        quad = [(0, 1, 2), (0, 2, 3)]
        loops = boundary_loops(quad)
        self.assertEqual(len(loops), 1)
        self.assertEqual(len(loops[0]), 4)
        self.assertEqual(set(loops[0]), {0, 1, 2, 3})

        _, closed_box_faces = box_geometry()
        self.assertEqual(boundary_loops(closed_box_faces), [])

        two_quads = quad + [(4, 5, 6), (4, 6, 7)]
        self.assertEqual(len(boundary_loops(two_quads)), 2)

        with self.assertRaises(ValueError):
            boundary_loops([(0, 1, 2), (0, 3, 4)])

    def test_resample_closed_square_exact_spacing_start_and_winding(self):
        square = [(0.0, 0.0, 0.0), (4.0, 0.0, 0.0), (4.0, 4.0, 0.0), (0.0, 4.0, 0.0)]
        sampled = resample_closed(square, count=64)
        self.assertEqual(len(sampled), 64)
        for i in range(64):
            dist = math.dist(sampled[i], sampled[(i + 1) % 64])
            self.assertAlmostEqual(dist, 0.25, places=10)
        self.assertAlmostEqual(sampled[0][0], 4.0, places=12)
        self.assertAlmostEqual(sampled[0][1], 0.0, places=12)
        self.assertAlmostEqual(sampled[1][0], 4.0, places=12)
        self.assertAlmostEqual(sampled[1][1], 0.25, places=12)

        cw_square = [(0.0, 0.0, 0.0), (0.0, 4.0, 0.0), (4.0, 4.0, 0.0), (4.0, 0.0, 0.0)]
        flipped = resample_closed(cw_square, count=32)
        area2 = sum(
            flipped[i][0] * flipped[(i + 1) % 32][1] - flipped[(i + 1) % 32][0] * flipped[i][1]
            for i in range(32)
        )
        self.assertGreater(area2, 0.0)
        self.assertAlmostEqual(flipped[0][0], max(p[0] for p in flipped), places=10)

        with self.assertRaises(ValueError):
            resample_closed(square, count=0)
        with self.assertRaises(ValueError):
            resample_closed([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0)], count=8)
        with self.assertRaises(ValueError):
            resample_closed([(1.0, 1.0, 1.0), (1.0, 1.0, 1.0), (1.0, 1.0, 1.0)], count=8)

    def test_p95(self):
        self.assertEqual(p95([0, 1, 2, 3]), 2.85)
        self.assertAlmostEqual(p95([10.0]), 10.0, places=12)
        with self.assertRaises(ValueError):
            p95([])


if __name__ == "__main__":
    unittest.main()
