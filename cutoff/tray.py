"""The notification-area (tray) icon: Shell_NotifyIconW via ctypes, no callbacks.

No click handling on purpose: there is nothing to click (no quit, no cancel; non-negotiable).
Without a callback window we can't hear Explorer's TaskbarCreated message, so `show` re-adds
the icon whenever a modify fails (e.g. after Explorer restarted).
"""
import ctypes
from ctypes import wintypes

NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_ICON, NIF_TIP = 0x2, 0x4
SM_CXSMICON = 49


class GUID(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT), ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON), ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD), ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT), ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", GUID), ("hBalloonIcon", wintypes.HICON),
    ]


def icon_size():
    """Small-icon size in physical pixels (the process is DPI-aware, so this is already scaled)."""
    return ctypes.windll.user32.GetSystemMetrics(SM_CXSMICON) or 16


HWND_MESSAGE = -3


class Tray:
    """Owns a hidden message-only window as the icon's identity, so Tk re-creating its own windows
    (e.g. when the warning chip switches to borderless) can't orphan the icon."""

    def __init__(self, uid=1):
        user32 = ctypes.windll.user32
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                           ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                           wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        self.hwnd = user32.CreateWindowExW(0, "STATIC", "Cutoff tray", 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
        self.data = NOTIFYICONDATAW()
        self.data.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        self.data.hWnd = self.hwnd
        self.data.uID = uid
        self.shown = False
        self._call = ctypes.windll.shell32.Shell_NotifyIconW

    def show(self, hicon, tip):
        """Add the icon, or update it. Never gets stuck: a failed call is retried the other way.

        Shell_NotifyIcon fails transiently when Explorer is busy (e.g. right after logon). The old
        version then set shown=False and only ever retried ADD, which fails while the icon still
        exists, so the icon froze for the rest of the session (seen 2026-11-20: stuck on "29:07 left").
        """
        self.data.uFlags = NIF_ICON | NIF_TIP
        self.data.hIcon = hicon
        self.data.szTip = tip[:127]
        first, second = (NIM_MODIFY, NIM_ADD) if self.shown else (NIM_ADD, NIM_MODIFY)
        if self._call(first, ctypes.byref(self.data)) or self._call(second, ctypes.byref(self.data)):
            self.shown = True
        # Both failed: keep `shown` as it was and try again on the next tick.

    def remove(self):
        self._call(NIM_DELETE, ctypes.byref(self.data))  # always: harmless if it isn't there
        self.shown = False
        if self.hwnd:
            ctypes.windll.user32.DestroyWindow(self.hwnd)
            self.hwnd = None
