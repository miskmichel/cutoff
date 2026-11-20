import math
import unittest

from cutoff import scene
from cutoff.gdiplus import Painter


def pixel(data, w, x, y):
    i = (y * w + x) * 4
    b, g, r, a = data[i:i + 4]
    return r, g, b, a


class GeometryTest(unittest.TestCase):
    def test_viewport_covers_and_anchors_bottom(self):
        vp = scene.Viewport(1366, 768)
        self.assertAlmostEqual(vp.s, max(1366 / 1600, 768 / 900))
        x0, y0 = vp.pt(0, scene.ART_H)
        x1, _ = vp.pt(scene.ART_W, scene.ART_H)
        self.assertAlmostEqual(y0, 768)               # art bottom on screen bottom
        self.assertAlmostEqual((x0 + x1) / 2, 683)    # centered
        self.assertLessEqual(x0, 0)
        self.assertGreaterEqual(x1, 1366)             # covers the width

    def test_viewport_taller_screen_crops_sides(self):
        vp = scene.Viewport(1920, 1200)
        self.assertAlmostEqual(vp.s, 1200 / 900)
        self.assertLess(vp.pt(0, 0)[0], 0)

    def test_bezier_hits_endpoints(self):
        pts = scene.bezier((0, 0), (10, 50), (90, 50), (100, 0), n=10)
        self.assertEqual(len(pts), 11)
        self.assertEqual(pts[0], (0, 0))
        self.assertAlmostEqual(pts[-1][0], 100)
        self.assertAlmostEqual(pts[-1][1], 0)

    def test_hill_closes_at_bottom_corners(self):
        start, curves, _ = scene.HILLS["back"]
        pts = scene.hill_points(start, curves)
        self.assertEqual(pts[0], start)
        self.assertEqual(pts[-2:], [(scene.ART_W, scene.ART_H), (0, scene.ART_H)])

    def test_blade_tips_are_120_degrees_apart(self):
        tips = scene.blade_tips(0, 0, 10, 0)
        self.assertAlmostEqual(tips[0][0], 0)
        self.assertAlmostEqual(tips[0][1], -10)       # first blade straight up
        for x, y in tips:
            self.assertAlmostEqual(math.hypot(x, y), 10)
        angles = sorted(math.degrees(math.atan2(x, -y)) % 360 for x, y in tips)
        self.assertAlmostEqual(angles[1] - angles[0], 120)
        self.assertAlmostEqual(angles[2] - angles[1], 120)

    def test_turbine_boxes_contain_blades_and_dont_overlap(self):
        vp = scene.Viewport(1366, 768)
        boxes = [scene.turbine_box(t, vp) for t in scene.TURBINES]
        for t, (x0, y0, x1, y1) in zip(scene.TURBINES, boxes):
            for angle in range(0, 120, 10):
                for tx, ty in scene.blade_tips(t["x"], t["hub"], t["blade"], angle):
                    sx, sy = vp.pt(tx, ty)
                    self.assertTrue(x0 <= sx <= x1 and y0 <= sy <= y1)
        self.assertLess(boxes[0][2], boxes[1][0])


class PainterTest(unittest.TestCase):
    def test_fill_and_antialiased_edge(self):
        p = Painter(40, 40, background="#ffffff")
        p.circle(20, 20, 12.5, "#000000")
        data, w = p.pixels(), 40
        self.assertEqual(pixel(data, w, 20, 20)[:3], (0, 0, 0))        # inside
        self.assertEqual(pixel(data, w, 1, 1)[:3], (255, 255, 255))    # outside
        edge = [pixel(data, w, x, 20)[0] for x in range(5, 10)]
        self.assertTrue(any(0 < v < 255 for v in edge), edge)          # partial coverage = smooth edge

    def test_transparent_png_and_ppm_headers(self):
        p = Painter(10, 6)
        p.round_rect(0, 0, 10, 6, 3, fill="#2f5d50")
        self.assertTrue(p.png().startswith(b"\x89PNG"))
        q = Painter(4, 3, background="#f6f1e4")
        ppm = q.ppm()
        self.assertTrue(ppm.startswith(b"P6 4 3 255\n"))
        self.assertEqual(ppm[-3:], bytes.fromhex("f6f1e4"))


if __name__ == "__main__":
    unittest.main()
