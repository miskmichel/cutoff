# Scene and drawing (`cutoff/scene.py`, `cutoff/gdiplus.py`)

The Sunrise art and rounded shapes, drawn anti-aliased with Windows GDI+.

## Why GDI+
tkinter canvas shapes aren't anti-aliased: curves and circles come out jagged, which reads as amateur (CLAUDE.md product taste). GDI+ ships with Windows and is reachable through `ctypes`, so the stack stays dependency-free. Rejected: pure-Python rasterising (seconds per frame); PIL/Pillow (external dependency); pre-made PNG assets (fixed resolution).

### `Painter(w, h, background=None)` (cutoff/gdiplus.py)
- **What it does:** a w×h 32-bit ARGB drawing surface (transparent unless `background`), anti-aliased, half-pixel offset.
- **Inputs / Outputs:** colors as `#rrggbb`. Methods: `translate`, `polygon`, `circle`, `ring`, `line` (round caps), `round_rect` (fill and/or inside outline), `text` (centered in a box, grayscale anti-aliasing because ClearType needs an opaque background), `hicon` (finish as a Windows icon handle, caller destroys it), `pixels`, `ppm`, `png`, `photo(master, alpha=False)`.
- **How it works:** GDI+ draws straight into a ctypes buffer we own (`GdipCreateBitmapFromScan0`). `pixels()` ends drawing (frees the GDI+ objects) and returns BGRA bytes; byte-slicing converts to RGB/RGBA. Opaque images go to Tk as raw PPM (fast); transparent ones as a hand-built PNG (zlib, stdlib). Tk 8.6.15 rejects base64 PPM, so data is passed as raw bytes. GDI+ is started once per process (`_lib`). All REAL parameters are passed as `c_float` (ctypes would otherwise send doubles).

### `argb(color, alpha=255) -> c_uint32` (cutoff/gdiplus.py)
- **What it does:** `#rrggbb` → `0xAARRGGBB`.

### Constants (cutoff/scene.py)
- **What it does:** `ART_W, ART_H = 1600, 900` art space; `HALO`, `SUN` circles; `HILLS` (start, cubic segments, color) copied from the mock's SVG paths; `TURBINES` (x, pole base, hub, blade length, stroke, hub radius, color, seconds per turn); `FRAMES = 24` per 120°.
- **How it works:** the far turbine sits at x=285 (mock: 300) so the two turbines' animation boxes don't overlap (test-enforced).

### `Viewport(w, h)` (cutoff/scene.py)
- **What it does:** maps art coordinates to screen pixels like SVG `xMidYMax slice`: scale to cover, center horizontally, anchor the bottom. `pt(x, y)` maps a point; `s` is the scale.

### `bezier(p0, p1, p2, p3, n=32) -> list` / `hill_points(start, curves) -> list` (cutoff/scene.py)
- **What it does:** sampled cubic curve; a hill outline closed down to the bottom corners (art coordinates).

### `blade_tips(hx, hy, length, angle) -> list` / `turbine_box(t, vp) -> tuple` (cutoff/scene.py)
- **What it does:** three blade ends 120° apart (angle 0 = straight up); integer screen box containing the spinning blades plus stroke.

### `paint(p, vp, blades=None)` (cutoff/scene.py)
- **What it does:** draws halo, sun, back hill, far turbine, mid hill, near turbine, front hill, in that order. `blades` maps turbine index → angle; turbines not listed get pole and hub only.

### `background(master, vp)` / `turbine_frames(master, vp, index)` (cutoff/scene.py)
- **What it does:** full-screen scene without blades; FRAMES small images of the scene under one turbine's box with its blades at successive angles.
- **How it works:** each frame repaints the whole scene translated into the small box (GDI+ clips), so it matches the background pixel for pixel. Animating = swapping one image item, so the prompt costs a few % CPU, not a full redraw per frame.

### `pill(master, w, h, fill=None, outline=None, width=1.0)`, `card(master, w, h, radius, ...)`, `dot(master, d, color)`, `sun_mark(master, d)` (cutoff/scene.py)
- **What it does:** transparent PNG images: a fully rounded button/field shape, a rounded rectangle (the notice card), a filled circle, and the logo (sun dot in a ring).
