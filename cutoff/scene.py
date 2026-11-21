"""The Sunrise scene (sun, hills, wind turbines) and rounded UI shapes, drawn anti-aliased.

Shapes use the mock's 1600x900 art coordinates (design/solarpunk.html, G1) and are mapped to the
screen like CSS `preserveAspectRatio="xMidYMax slice"`: cover the screen, centered, bottom-anchored.
"""
import math

from . import theme
from .gdiplus import Painter

ART_W, ART_H = 1600, 900
HALO = (1290, 640, 215)
SUN = (1290, 640, 150)
# start point, then cubic segments (control 1, control 2, end), as in the mock's SVG paths
HILLS = {
    "back": ((0, 640), [((300, 560), (520, 610), (800, 646)), ((1080, 682), (1300, 575), (1600, 605))], theme.HILL_BACK),
    "mid": ((0, 722), [((260, 652), (560, 694), (820, 732)), ((1080, 770), (1340, 684), (1600, 704))], theme.HILL_MID),
    "front": ((0, 808), [((320, 748), (640, 786), (900, 806)), ((1160, 826), (1400, 776), (1600, 786))], theme.HILL_FRONT),
}
# x, pole base y, hub y, blade length, stroke width, hub radius, color, seconds per full turn
TURBINES = (
    dict(x=285, base=605, hub=470, blade=70, width=5, hub_r=7, color=theme.TURBINE_FAR, period=13.0),
    dict(x=470, base=700, hub=520, blade=92, width=6, hub_r=9, color=theme.MOSS, period=9.0),
)
FRAMES = 24  # animation frames per 120 degrees (the blades repeat every third of a turn); 36 cost ~5% CPU


class Viewport:
    """Maps art coordinates to screen pixels (cover, centered, bottom-anchored)."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.s = max(w / ART_W, h / ART_H)
        self.ox = (w - ART_W * self.s) / 2
        self.oy = h - ART_H * self.s

    def pt(self, x, y):
        return self.ox + x * self.s, self.oy + y * self.s


def bezier(p0, p1, p2, p3, n=32):
    """n+1 points along a cubic Bezier, including both ends."""
    out = []
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def hill_points(start, curves):
    """Closed outline in art coordinates: the curve, then down to the bottom corners."""
    pts, cur = [start], start
    for c1, c2, end in curves:
        pts += bezier(cur, c1, c2, end)[1:]
        cur = end
    return pts + [(ART_W, ART_H), (0, ART_H)]


def blade_tips(hx, hy, length, angle):
    """Three blade ends, 120 degrees apart; angle 0 = first blade straight up."""
    tips = []
    for i in range(3):
        a = math.radians(angle + 120 * i)
        tips.append((hx + length * math.sin(a), hy - length * math.cos(a)))
    return tips


def turbine_box(t, vp):
    """Integer screen box (x0, y0, x1, y1) that contains the turbine's spinning blades."""
    hx, hy = vp.pt(t["x"], t["hub"])
    r = (t["blade"] + t["width"]) * vp.s + 2
    return int(hx - r), int(hy - r), int(math.ceil(hx + r)), int(math.ceil(hy + r))


def paint(p, vp, blades=None):
    """Draw the scene back to front. `blades` maps turbine index -> angle; others get no blades."""
    blades = blades or {}
    s = vp.s
    for (cx, cy, r), color in ((HALO, theme.HALO), (SUN, theme.SUN)):
        p.circle(*vp.pt(cx, cy), r * s, color)
    layers = (("back", 0), ("mid", 1), ("front", None))
    for name, turbine_after in layers:
        start, curves, color = HILLS[name]
        p.polygon([vp.pt(x, y) for x, y in hill_points(start, curves)], color)
        if turbine_after is not None:
            t = TURBINES[turbine_after]
            hx, hy = vp.pt(t["x"], t["hub"])
            p.line(hx, hy, *vp.pt(t["x"], t["base"]), t["color"], t["width"] * s)
            if turbine_after in blades:
                for tx, ty in blade_tips(t["x"], t["hub"], t["blade"], blades[turbine_after]):
                    p.line(hx, hy, *vp.pt(tx, ty), t["color"], t["width"] * s)
            p.circle(hx, hy, t["hub_r"] * s, t["color"])


def background(master, vp):
    """Full-screen scene without blades (they are animated separately)."""
    p = Painter(vp.w, vp.h, background=theme.CREAM)
    paint(p, vp)
    return p.photo(master)


def turbine_frames(master, vp, index):
    """FRAMES small images of the scene under one turbine's box, its blades at successive angles."""
    x0, y0, x1, y1 = turbine_box(TURBINES[index], vp)
    frames = []
    for k in range(FRAMES):
        p = Painter(x1 - x0, y1 - y0, background=theme.CREAM)
        p.translate(-x0, -y0)
        paint(p, vp, {index: k * 120 / FRAMES})
        frames.append(p.photo(master))
    return frames


def pill(master, w, h, fill=None, outline=None, width=1.0):
    """Transparent image of a fully rounded button/field shape."""
    p = Painter(w, h)
    p.round_rect(0, 0, w, h, h / 2, fill=fill, outline=outline, width=width)
    return p.photo(master, alpha=True)


# Low hills along the bottom of the usage screen, in the usage plate's 1366x768 coordinates (y 680-768).
BAND = (
    ((0, 716), [((300, 690), (520, 708), (800, 718)), ((1080, 728), (1300, 700), (1366, 704))], theme.HILL_BACK),
    ((0, 738), [((260, 716), (560, 730), (820, 742)), ((1080, 754), (1300, 728), (1366, 734))], theme.HILL_MID),
    ((0, 756), [((320, 742), (640, 752), (900, 758)), ((1160, 764), (1360, 750), (1366, 752))], theme.HILL_FRONT),
)


def hills_band(master, w, k):
    """Transparent image, full screen width, of the low hills and a setting sun; k = screen scale vs 1366x768."""
    h = round(88 * k)
    sx = w / 1366
    p = Painter(w, h)
    pt = lambda x, y: (x * sx, (y - 680) * k)
    p.circle(*pt(1250, 768), 66 * k, theme.HALO)
    p.circle(*pt(1250, 768), 44 * k, theme.SUN)
    for start, curves, color in BAND:
        pts, cur = [start], start
        for c1, c2, end in curves:
            pts += bezier(cur, c1, c2, end)[1:]
            cur = end
        p.polygon([pt(x, y) for x, y in pts + [(1366, 768), (0, 768)]], color)
    return p.photo(master, alpha=True)


def card(master, w, h, radius, fill=None, outline=None, width=1.0):
    """Transparent image of a rounded rectangle (the notice card)."""
    p = Painter(w, h)
    p.round_rect(0, 0, w, h, radius, fill=fill, outline=outline, width=width)
    return p.photo(master, alpha=True)


def dot(master, d, color):
    p = Painter(d, d)
    p.circle(d / 2, d / 2, d / 2 - 0.5, color)
    return p.photo(master, alpha=True)


def tray_painter(label, notice, size, fraction, dark):
    """The tray icon (plate C · Glyph of design/tray-icons.html): the number in the taskbar's own ink,
    a thin bar underneath filled by `fraction` (time left of the total). Terracotta during the notice."""
    p = Painter(size, size)
    ink = theme.TRAY_INK_DARK if dark else theme.TRAY_INK_LIGHT
    px = size * (0.74 if len(label) <= 1 else 0.58 if len(label) == 2 else 0.44)
    p.text(-size * 0.15, -size * 0.1, size * 1.3, size, label, theme.TERRACOTTA if notice else ink,
           theme.TRAY_FONT, px, bold=True)
    bh = max(1.6, size * 0.12)
    y = size - bh - 0.5
    p.round_rect(1, y, size - 2, bh, bh / 2, fill=ink, alpha=70)
    p.round_rect(1, y, max(bh, (size - 2) * min(1.0, max(0.0, fraction))), bh, bh / 2,
                 fill=theme.TERRACOTTA if notice else theme.SUN)
    return p


def tray_icon(label, notice, size, fraction, dark):
    """Windows icon handle for `tray_painter` (caller destroys it)."""
    return tray_painter(label, notice, size, fraction, dark).hicon()


def sun_mark(master, d):
    """The small logo: a sun dot inside a thin ring."""
    p = Painter(d, d)
    p.circle(d / 2, d / 2, d * 0.26, theme.SUN)
    p.ring(d / 2, d / 2, d * 0.44, theme.SUN, max(1.0, d * 0.08))
    return p.photo(master, alpha=True)
