"""New YT Saver release check (GitHub) and Windows shortcuts."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from paths import APP_DIR, FROZEN, RES_DIR
from ytdlp_update import vtuple

REPO = "rilim/Youtube-saver"
RELEASES_URL = f"https://github.com/{REPO}/releases/latest"
CHECK_EVERY = 24 * 3600


# YTSAVER_RELEASES_API: a stand-in for GitHub's API, only for testing the updater
API = os.environ.get("YTSAVER_RELEASES_API") or f"https://api.github.com/repos/{REPO}/releases/latest"


def latest_release(http) -> dict | None:
    """{"version", "url" (release page), "asset": {"name", "url", "size", "digest"} or None}."""
    r = http.get(API, timeout=15, headers={"Accept": "application/vnd.github+json"})
    if r.status_code == 404:
        return None
    r.raise_for_status()
    j = r.json()
    asset = next(({"name": a["name"], "url": a["browser_download_url"], "size": a.get("size") or 0,
                   "digest": a.get("digest") or ""}
                  for a in j.get("assets") or [] if a.get("name", "").endswith("-portable-win64.zip")), None)
    return {"version": j["tag_name"].lstrip("v"), "url": j.get("html_url") or RELEASES_URL, "asset": asset}


def newer(latest: dict | None, current: str) -> dict | None:
    if latest and vtuple(latest.get("version", "")) > vtuple(current):
        return latest
    return None


# ------------------------------------------------------------ shortcuts ----
def _target() -> tuple[str, str, str]:
    """(target, arguments, icon) for a shortcut that starts this app."""
    if FROZEN:
        return sys.executable, "", sys.executable
    pyw = Path(sys.executable).with_name("pythonw.exe")
    return str(pyw if pyw.exists() else sys.executable), f'"{APP_DIR / "app.py"}"', str(RES_DIR / "static" / "icon.ico")


def shortcut_dirs() -> list[Path]:
    desktop = Path(os.environ.get("USERPROFILE", Path.home())) / "Desktop"
    try:  # real Desktop location (may be redirected to OneDrive)
        import ctypes
        from ctypes import wintypes
        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, buf) == 0:
            desktop = Path(buf.value)
    except Exception:  # noqa: BLE001
        pass
    start_menu = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    return [desktop, start_menu]


def create_shortcuts() -> list[str]:
    target, args, icon = _target()
    made = []
    for folder in shortcut_dirs():
        lnk = folder / "YT Saver.lnk"
        ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:YTS_LNK);"
              "$s.TargetPath=$env:YTS_TARGET;$s.Arguments=$env:YTS_ARGS;$s.WorkingDirectory=$env:YTS_DIR;"
              "$s.IconLocation=$env:YTS_ICON+',0';$s.Description='YT Saver';$s.Save()")
        env = {**os.environ, "YTS_LNK": str(lnk), "YTS_TARGET": target, "YTS_ARGS": args,
               "YTS_DIR": str(APP_DIR), "YTS_ICON": icon}
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], env=env,
                           capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode == 0 and lnk.exists():
            made.append(str(lnk))
    return made


def remove_shortcuts() -> list[str]:
    """Delete the Desktop and Start menu shortcuts (Windows does not remove them with the app folder)."""
    removed = []
    for folder in shortcut_dirs():
        lnk = folder / "YT Saver.lnk"
        try:
            lnk.unlink()
            removed.append(str(lnk))
        except FileNotFoundError:
            pass
        except OSError:
            pass
    return removed


def shortcuts_exist() -> bool:
    return any((d / "YT Saver.lnk").exists() for d in shortcut_dirs())
