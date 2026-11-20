<#
Capture one window (by exact title), optionally cropped to a region inside it,
and print the delivered image size, so visual checks look at real pixels.

  powershell -File tools/screenshot.ps1 -Title Cutoff -Out shot.png [-Crop "x,y,w,h"]
  powershell -File tools/screenshot.ps1 -Hwnd 0x1A2B3C -Out shot.png   (Tk: root.wm_frame())
  powershell -File tools/screenshot.ps1 -Rect "x,y,w,h" -Out shot.png  (a screen area, e.g. the tray)

-Crop is in window pixels, relative to the window's top-left corner.
#>
param(
    [string] $Title,
    [string] $Hwnd,
    [string] $Rect,
    [Parameter(Mandatory)] [string] $Out,
    [string] $Crop
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class Win {
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindow(string cls, string title);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
}
'@
[Win]::SetProcessDPIAware() | Out-Null
$r = New-Object Win+RECT
if ($Rect) {
    $v = $Rect.Split(',') | ForEach-Object { [int]$_ }
    $r.Left = $v[0]; $r.Top = $v[1]; $r.Right = $v[0] + $v[2]; $r.Bottom = $v[1] + $v[3]
} else {
    if ($Hwnd) { $h = [IntPtr][Convert]::ToInt64($Hwnd, 16) } else { $h = [Win]::FindWindow($null, $Title) }
    if ($h -eq [IntPtr]::Zero) { throw "No window found (Title='$Title' Hwnd='$Hwnd')" }
    [Win]::GetWindowRect($h, [ref]$r) | Out-Null
}
$x = $r.Left; $y = $r.Top; $w = $r.Right - $r.Left; $hgt = $r.Bottom - $r.Top
if ($Crop) {
    $c = $Crop.Split(',') | ForEach-Object { [int]$_ }
    $x += $c[0]; $y += $c[1]; $w = $c[2]; $hgt = $c[3]
}
$bmp = New-Object System.Drawing.Bitmap $w, $hgt
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($x, $y, 0, 0, $bmp.Size)
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
"saved $Out : ${w}x${hgt} px (window at $($r.Left),$($r.Top) size $($r.Right - $r.Left)x$($r.Bottom - $r.Top))"
