# Tooling (`tools/`)

### `screenshot.ps1 -Title T | -Hwnd H | -Rect "x,y,w,h" -Out file.png [-Crop "x,y,w,h"]` (tools/screenshot.ps1)
- **What it does:** captures one window (optionally a region of it), or a screen area with `-Rect` (e.g. the tray), at real pixels and prints the delivered image size.
- **Inputs / Outputs:** `-Hwnd` hex handle (Tk: `root.wm_frame()`), or an exact `-Title`; `-Crop` is relative to the window's top-left. Writes a PNG; prints `saved <file> : WxH px (window at X,Y size WxH)`.
- **How it works:** DPI-aware so the sizes are physical pixels. `-Title` can't find Tk windows reliably (verified 2026-11-20); use `-Hwnd`. Captures screen pixels, so the window must be visible.
