"""Native app window (pywebview + Edge WebView2) and single-instance handling."""
from __future__ import annotations

import ctypes
import json
import os
import threading
import traceback
import urllib.request
from pathlib import Path

from paths import INSTANCE_FILE

WINDOW = None  # webview.Window while the desktop window is open
MUTEX_NAME = "Local\\YTSaver.SingleInstance"
_mutex = None


# ---------------------------------------------------------- single instance ----
def claim_instance() -> bool:
    """True if this is the first running copy of YT Saver for this user."""
    global _mutex
    k32 = ctypes.windll.kernel32
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = k32.CreateMutexW(None, False, MUTEX_NAME)
    if k32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS – another copy owns it
        k32.CloseHandle(handle)  # don't keep it alive ourselves (matters when waiting after a restart)
        return False
    _mutex = handle
    return True


def write_instance(port: int) -> None:
    INSTANCE_FILE.write_text(json.dumps({"port": port}), "utf-8")


def notify_running(url: str = "") -> bool:
    """Ask the already running copy to show its window (and open `url`)."""
    try:
        port = json.loads(INSTANCE_FILE.read_text("utf-8"))["port"]
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/focus", method="POST",
                                     data=json.dumps({"url": url}).encode(),
                                     headers={"Content-Type": "application/json", "X-YTSaver": "1"})
        urllib.request.urlopen(req, timeout=5).read()
        return True
    except Exception:  # noqa: BLE001
        return False


def message_box(text: str, title: str = "YT Saver", flags: int = 0x40) -> int:
    return ctypes.windll.user32.MessageBoxW(None, text, title, flags | 0x10000)  # MB_SETFOREGROUND


# ------------------------------------------------------------------ window ----
def focus(url: str = "") -> None:
    w = WINDOW
    if w is None:
        return
    try:
        w.restore()
        w.show()
        w.on_top = True  # bring to front, then behave normally again
        threading.Timer(0.4, lambda: setattr(w, "on_top", False)).start()
        if url:
            w.evaluate_js(f"window.openUrl && window.openUrl({json.dumps(url)})")
    except Exception:  # noqa: BLE001
        pass


def pick_folder(initial: str) -> str:
    import webview
    try:
        res = WINDOW.create_file_dialog(webview.FileDialog.FOLDER, directory=initial or "")
    except Exception:  # noqa: BLE001
        return ""
    if not res:
        return ""
    return res[0] if isinstance(res, (list, tuple)) else str(res)


def unblock(folder: Path) -> int:
    """Files extracted from a downloaded zip carry Windows' "from the internet" mark
    (Zone.Identifier). .NET then refuses to load the window's DLLs (pythonnet, WebView2),
    so remove the mark from the app's own files. Returns how many files were unblocked."""
    probe = next(folder.glob("_internal/pythonnet/runtime/Python.Runtime.dll"), None)
    if probe is None or not os.path.exists(str(probe) + ":Zone.Identifier"):
        return 0
    n = 0
    for root, _dirs, files in os.walk(folder):
        for f in files:
            try:
                os.remove(os.path.join(root, f) + ":Zone.Identifier")
                n += 1
            except OSError:
                pass
    return n


def run_window(url: str, title: str, on_closing) -> bool:
    """Show the app window; blocks until it is closed. False if WebView2 is unavailable."""
    global WINDOW
    try:
        import webview
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        return False
    WINDOW = webview.create_window(title, url, width=1120, height=900, min_size=(760, 600),
                                   background_color="#0f1115", text_select=True)
    WINDOW.events.closing += on_closing
    try:
        webview.start(gui="edgechromium", private_mode=True)
    except Exception:  # noqa: BLE001
        print("App window could not start, falling back to the browser:")
        traceback.print_exc()
        WINDOW = None
        return False
    return True
