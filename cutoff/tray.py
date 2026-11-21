"""The notification-area (tray) icon: Shell_NotifyIconW via ctypes.

A left click calls `on_click` (the UI opens the usage window). `on_click` runs inside Windows' message
dispatch, which Tk's event loop is driving at that moment: it must be plain Python (e.g. set a flag) and
must NOT call Tk, or Python dies with a GIL/Tcl-lock fatal error. Nothing else is clickable on purpose:
no menu, no quit, no cancel (non-negotiable). The icon's identity is a hidden message-only window
with our own window procedure; Tk's event loop dispatches its messages (same thread), so the click
arrives while Tk is idle. We don't handle Explorer's TaskbarCreated message, so `show` re-adds the
icon whenever a modify fails (e.g. after Explorer restarted).
"""
import ctypes
from ctypes import wintypes

NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x1, 0x2, 0x4
SM_CXSMICON = 49
WM_APP = 0x8000
CALLBACK_MESSAGE = WM_APP + 1          # what the shell sends us for mouse events on the icon
WM_LBUTTONUP = 0x0202
HWND_MESSAGE = -3
CLASS_NAME = "CutoffTrayWindow"

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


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


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


def taskbar_is_dark():
    """True if the taskbar uses the dark theme (Windows' "SystemUsesLightTheme" = 0, the default)."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return winreg.QueryValueEx(key, "SystemUsesLightTheme")[0] == 0
    except OSError:
        return True


def icon_size():
    """Small-icon size in physical pixels (the process is DPI-aware, so this is already scaled)."""
    return ctypes.windll.user32.GetSystemMetrics(SM_CXSMICON) or 16


_handlers = {}   # hwnd -> on_click
_wndproc = None  # the one registered window procedure; must stay referenced for the process lifetime


def _proc(hwnd, msg, wparam, lparam):
    if msg == CALLBACK_MESSAGE and (lparam & 0xFFFF) == WM_LBUTTONUP:
        handler = _handlers.get(hwnd)
        if handler:
            try:
                handler()
            except Exception:  # never let an error escape into Windows' message dispatch
                pass
        return 0
    return ctypes.windll.user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def _register_class():
    global _wndproc
    if _wndproc is not None:
        return
    user32 = ctypes.windll.user32
    user32.DefWindowProcW.restype = LRESULT
    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
    _wndproc = WNDPROC(_proc)
    wc = WNDCLASSW()
    wc.lpfnWndProc = _wndproc
    wc.hInstance = ctypes.windll.kernel32.GetModuleHandleW(None)
    wc.lpszClassName = CLASS_NAME
    user32.RegisterClassW(ctypes.byref(wc))  # 0 if already registered: fine


class Tray:
    """Owns a hidden message-only window as the icon's identity, so Tk re-creating its own windows
    (e.g. when the notice card switches to borderless) can't orphan the icon."""

    def __init__(self, uid=1, on_click=None):
        _register_class()
        user32 = ctypes.windll.user32
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                           ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                           wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        self.hwnd = user32.CreateWindowExW(0, CLASS_NAME, "Cutoff tray", 0, 0, 0, 0, 0, HWND_MESSAGE, None,
                                           ctypes.windll.kernel32.GetModuleHandleW(None), None)
        if on_click:
            _handlers[self.hwnd] = on_click
        self.data = NOTIFYICONDATAW()
        self.data.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        self.data.hWnd = self.hwnd
        self.data.uID = uid
        self.data.uCallbackMessage = CALLBACK_MESSAGE
        self.shown = False
        self._call = ctypes.windll.shell32.Shell_NotifyIconW

    def show(self, hicon, tip):
        """Add the icon, or update it. Never gets stuck: a failed call is retried the other way.

        Shell_NotifyIcon fails transiently when Explorer is busy (e.g. right after logon). The old
        version then set shown=False and only ever retried ADD, which fails while the icon still
        exists, so the icon froze for the rest of the session (seen 2026-11-20: stuck on "29:07 left").
        """
        self.data.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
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
            _handlers.pop(self.hwnd, None)
            ctypes.windll.user32.DestroyWindow(self.hwnd)
            self.hwnd = None
