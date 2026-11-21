"""Anti-aliased drawing through Windows GDI+ (ctypes), returned as Tk images.

tkinter's own canvas shapes are not anti-aliased (jagged curves); GDI+ ships with Windows,
so this keeps the stack dependency-free while giving smooth edges.
"""
import ctypes
import struct
import zlib
from ctypes import byref, c_float as F, c_size_t, c_uint32, c_void_p

PIXEL_FORMAT_32BPP_ARGB = 0x26200A
SMOOTHING_ANTIALIAS = 4
PIXEL_OFFSET_HALF = 4
LINECAP_ROUND = 2
UNIT_WORLD = 0
UNIT_PIXEL = 2
TEXT_ANTIALIAS_GRIDFIT = 3

_gdip = None


class _StartupInput(ctypes.Structure):
    _fields_ = [("version", c_uint32), ("callback", c_void_p), ("no_thread", ctypes.c_int), ("no_codecs", ctypes.c_int)]


class PointF(ctypes.Structure):
    _fields_ = [("x", F), ("y", F)]


class RectF(ctypes.Structure):
    _fields_ = [("x", F), ("y", F), ("w", F), ("h", F)]


def _check(status):
    if status != 0:
        raise OSError(f"GDI+ call failed with status {status}")


def _lib():
    global _gdip
    if _gdip is None:
        lib = ctypes.WinDLL("gdiplus")
        token = c_size_t()
        _check(lib.GdiplusStartup(byref(token), byref(_StartupInput(1, None, 0, 0)), None))
        _gdip = lib
    return _gdip


def argb(color, alpha=255):
    """'#rrggbb' -> 0xAARRGGBB."""
    return c_uint32((alpha << 24) | int(color.lstrip("#"), 16))


class Painter:
    """Draws into a w x h ARGB buffer. Transparent unless `background` is given."""

    def __init__(self, w, h, background=None):
        g = _lib()
        self.w, self.h = int(w), int(h)
        self.buf = (ctypes.c_ubyte * (self.w * self.h * 4))()
        self.bmp, self.gfx = c_void_p(), c_void_p()
        _check(g.GdipCreateBitmapFromScan0(self.w, self.h, self.w * 4, PIXEL_FORMAT_32BPP_ARGB, self.buf, byref(self.bmp)))
        _check(g.GdipGetImageGraphicsContext(self.bmp, byref(self.gfx)))
        _check(g.GdipSetSmoothingMode(self.gfx, SMOOTHING_ANTIALIAS))
        _check(g.GdipSetPixelOffsetMode(self.gfx, PIXEL_OFFSET_HALF))
        _check(g.GdipGraphicsClear(self.gfx, argb(background) if background else c_uint32(0)))

    def translate(self, dx, dy):
        _check(_lib().GdipTranslateWorldTransform(self.gfx, F(dx), F(dy), 0))

    def _brush(self, color, alpha=255):
        brush = c_void_p()
        _check(_lib().GdipCreateSolidFill(argb(color, alpha), byref(brush)))
        return brush

    def _pen(self, color, width):
        g, pen = _lib(), c_void_p()
        _check(g.GdipCreatePen1(argb(color), F(width), UNIT_WORLD, byref(pen)))
        _check(g.GdipSetPenStartCap(pen, LINECAP_ROUND))
        _check(g.GdipSetPenEndCap(pen, LINECAP_ROUND))
        return pen

    def polygon(self, points, color):
        g, brush = _lib(), self._brush(color)
        pts = (PointF * len(points))(*[PointF(x, y) for x, y in points])
        _check(g.GdipFillPolygon(self.gfx, brush, pts, len(points), 0))
        g.GdipDeleteBrush(brush)

    def circle(self, cx, cy, r, color):
        g, brush = _lib(), self._brush(color)
        _check(g.GdipFillEllipse(self.gfx, brush, F(cx - r), F(cy - r), F(2 * r), F(2 * r)))
        g.GdipDeleteBrush(brush)

    def ring(self, cx, cy, r, color, width):
        g, pen = _lib(), self._pen(color, width)
        _check(g.GdipDrawEllipse(self.gfx, pen, F(cx - r), F(cy - r), F(2 * r), F(2 * r)))
        g.GdipDeletePen(pen)

    def line(self, x1, y1, x2, y2, color, width):
        g, pen = _lib(), self._pen(color, width)
        _check(g.GdipDrawLine(self.gfx, pen, F(x1), F(y1), F(x2), F(y2)))
        g.GdipDeletePen(pen)

    def round_rect(self, x, y, w, h, r, fill=None, outline=None, width=0, alpha=255):
        """Rounded rectangle; an outline is drawn inside the bounds. `alpha` applies to the fill."""
        g = _lib()
        if outline:
            x, y, w, h, r = x + width / 2, y + width / 2, w - width, h - width, r - width / 2
        r = max(0.5, min(r, w / 2, h / 2))
        path, d = c_void_p(), 2 * r
        _check(g.GdipCreatePath(0, byref(path)))
        for ax, ay, start in ((x, y, 180), (x + w - d, y, 270), (x + w - d, y + h - d, 0), (x, y + h - d, 90)):
            _check(g.GdipAddPathArc(path, F(ax), F(ay), F(d), F(d), F(start), F(90)))
        _check(g.GdipClosePathFigure(path))
        if fill:
            brush = self._brush(fill, alpha)
            _check(g.GdipFillPath(self.gfx, brush, path))
            g.GdipDeleteBrush(brush)
        if outline:
            pen = self._pen(outline, width)
            _check(g.GdipDrawPath(self.gfx, pen, path))
            g.GdipDeletePen(pen)
        g.GdipDeletePath(path)

    def text(self, x, y, w, h, string, color, family, px, bold=False):
        """Draw `string` centered in the box, anti-aliased (not ClearType: that needs an opaque background)."""
        g = _lib()
        fam, font, fmt = c_void_p(), c_void_p(), c_void_p()
        _check(g.GdipCreateFontFamilyFromName(ctypes.c_wchar_p(family), None, byref(fam)))
        _check(g.GdipCreateFont(fam, F(px), 1 if bold else 0, UNIT_PIXEL, byref(font)))
        _check(g.GdipCreateStringFormat(0, 0, byref(fmt)))
        _check(g.GdipSetStringFormatAlign(fmt, 1))      # center
        _check(g.GdipSetStringFormatLineAlign(fmt, 1))  # middle
        _check(g.GdipSetTextRenderingHint(self.gfx, TEXT_ANTIALIAS_GRIDFIT))
        brush = self._brush(color)
        _check(g.GdipDrawString(self.gfx, ctypes.c_wchar_p(string), -1, font, byref(RectF(x, y, w, h)), fmt, brush))
        for fn, obj in ((g.GdipDeleteBrush, brush), (g.GdipDeleteStringFormat, fmt),
                        (g.GdipDeleteFont, font), (g.GdipDeleteFontFamily, fam)):
            fn(obj)

    def hicon(self):
        """Finish drawing and return a Windows icon handle (keeps alpha). Caller owns it (DestroyIcon)."""
        g, icon = _lib(), c_void_p()
        g.GdipDeleteGraphics(self.gfx)
        self.gfx = None
        _check(g.GdipCreateHICONFromBitmap(self.bmp, byref(icon)))
        g.GdipDisposeImage(self.bmp)
        self.bmp = None
        return icon.value

    def pixels(self):
        """Finish drawing and return the raw BGRA bytes (top-down rows)."""
        g = _lib()
        if self.gfx:
            g.GdipDeleteGraphics(self.gfx)
            self.gfx = None
        if self.bmp:
            g.GdipDisposeImage(self.bmp)
            self.bmp = None
        return bytes(self.buf)

    def ppm(self):
        """Opaque image as binary PPM (Tk reads it natively)."""
        data = self.pixels()
        rgb = bytearray(self.w * self.h * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = data[2::4], data[1::4], data[0::4]
        return b"P6 %d %d 255\n" % (self.w, self.h) + bytes(rgb)

    def png(self):
        """Image with alpha as PNG (Tk 8.6 reads it natively, keeping transparency)."""
        data = self.pixels()
        rgba = bytearray(len(data))
        rgba[0::4], rgba[1::4], rgba[2::4], rgba[3::4] = data[2::4], data[1::4], data[0::4], data[3::4]
        stride = self.w * 4
        raw = b"".join(b"\x00" + rgba[y * stride:(y + 1) * stride] for y in range(self.h))

        def chunk(kind, body):
            return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        header = struct.pack(">IIBBBBB", self.w, self.h, 8, 6, 0, 0, 0)
        return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")

    def photo(self, master, alpha=False):
        import tkinter as tk
        # Raw bytes: Tk 8.6 rejects base64-encoded PPM (verified on 8.6.15), and PPM is much faster than PNG.
        return tk.PhotoImage(master=master, data=self.png() if alpha else self.ppm())
