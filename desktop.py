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
    if _mutex:
        return True
    k32 = ctypes.windll.kernel32
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = k32.CreateMutexW(None, False, MUTEX_NAME)
    if k32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS – another copy owns it
        k32.CloseHandle(handle)  # don't keep it alive ourselves (matters when waiting after a restart)
        return False
    _mutex = handle
    return True


def single_instance(argv: list[str]) -> None:
    """Called first thing at start, before the heavy imports: a second start (a shortcut, or a
    ytsaver:// link from the browser) hands its link over to the running copy and quits at once."""
    import sys
    import time
    first = claim_instance()
    if not first and "--restarted" in argv:
        for _ in range(50):  # the old copy is closing – wait for it
            time.sleep(0.2)
            if claim_instance():
                first = True
                break
    if not first:
        if not notify_running(link_from_args(argv[1:])):
            message_box("YT Saver is already running. / YT Saver jau paleista.")
        sys.exit(0)


def link_from_args(argv: list[str]) -> str:
    """The web link to open: a plain http(s) argument or one inside ytsaver://open?url=..."""
    from urllib.parse import parse_qs, urlsplit
    for a in argv:
        if a.startswith(("http://", "https://")):
            return a[:4000]
        if a.lower().startswith("ytsaver:"):
            url = (parse_qs(urlsplit(a).query).get("url") or [""])[0].strip()
            if url.startswith(("http://", "https://")):
                return url[:4000]
    return ""


def write_instance(port: int) -> None:
    INSTANCE_FILE.write_text(json.dumps({"port": port}), "utf-8")


def notify_running(url: str = "") -> bool:
    """Ask the already running copy to show its window (and open `url`). Retries for a while: that
    copy may still be starting (its port not written yet)."""
    import time
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never via a proxy
    for _ in range(20):
        try:
            port = json.loads(INSTANCE_FILE.read_text("utf-8"))["port"]
            req = urllib.request.Request(f"http://127.0.0.1:{port}/api/focus", method="POST",
                                         data=json.dumps({"url": url}).encode(),
                                         headers={"Content-Type": "application/json", "X-YTSaver": "1"})
            opener.open(req, timeout=5).read()
            return True
        except Exception:  # noqa: BLE001
            time.sleep(0.5)
    return False


def message_box(text: str, title: str = "YT Saver", flags: int = 0x40) -> int:
    return ctypes.windll.user32.MessageBoxW(None, text, title, flags | 0x10000)  # MB_SETFOREGROUND


# ------------------------------------------------------------------ window ----
_FOCUS_LOCK = threading.Lock()
_LAST_LINK = {"url": "", "at": 0.0}


def focus(url: str = "") -> None:
    """Bring the window forward (and open `url`) without making the caller wait. Calls are done one
    at a time: two at once (a bookmark clicked twice) could otherwise hang the window."""
    threading.Thread(target=_focus, args=(url,), daemon=True).start()


def _focus(url: str) -> None:
    """Runs on the window's own (UI) thread without waiting for it: touching the window from other
    threads, or waiting for the page's answer, could hang the app when links come in quickly."""
    import time
    with _FOCUS_LOCK:
        w = WINDOW
        form = getattr(w, "native", None)
        if form is None:
            return
        script = ""
        # the same link twice within a few seconds is one click handed over twice
        if url and (url != _LAST_LINK["url"] or time.time() - _LAST_LINK["at"] > 5):
            _LAST_LINK.update(url=url, at=time.time())
            script = f"window.openUrl && window.openUrl({json.dumps(url)})"
        try:
            import System.Windows.Forms as WinForms
            from System import Action

            def bring():
                try:
                    if form.WindowState == WinForms.FormWindowState.Minimized:
                        form.WindowState = WinForms.FormWindowState.Normal
                    form.Show()
                    form.TopMost = True  # bring to front, then behave normally again
                    form.TopMost = False
                    form.Activate()
                    if script:
                        form.webview.ExecuteScriptAsync(script)
                except Exception:  # noqa: BLE001
                    traceback.print_exc()

            form.BeginInvoke(Action(bring))
        except Exception:  # noqa: BLE001
            traceback.print_exc()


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
