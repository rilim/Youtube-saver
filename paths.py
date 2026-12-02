r"""Where YT Saver keeps its files.

- APP_DIR   – folder of YT Saver.exe (portable) or of the source code
- RES_DIR   – bundled read-only resources (static/ UI)
- BIN_DIR   – bundled ffmpeg.exe, ffprobe.exe, deno.exe (portable build only)
- DATA_DIR  – %APPDATA%\YT Saver: settings, yt-dlp updates (survive app updates)
- CACHE_DIR – %LOCALAPPDATA%\YT Saver: temporary downloads, log, certificate bundle
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
APP_DIR = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent
RES_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
BIN_DIR = APP_DIR / "bin"

DATA_DIR = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "YT Saver"
CACHE_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "YT Saver"
CONFIG_FILE = DATA_DIR / "config.json"
YTDLP_DIR = DATA_DIR / "yt-dlp"
INSTANCE_FILE = CACHE_DIR / "instance.json"
TMP = CACHE_DIR / "tmp"
LOG_FILE = CACHE_DIR / "log.txt"
CA_BUNDLE = CACHE_DIR / "ca_bundle.pem"

for _d in (DATA_DIR, CACHE_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def _v1_folder() -> Path | None:
    """v1 lived in its own folder; its Desktop shortcut "YT Saver.lnk" pointed to start.bat there."""
    import subprocess
    ps = ("$d=[Environment]::GetFolderPath('Desktop');$l=Join-Path $d 'YT Saver.lnk';"
          "if(Test-Path $l){(New-Object -ComObject WScript.Shell).CreateShortcut($l).TargetPath}")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                           text=True, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        target = Path(r.stdout.strip())
        return target.parent if target.name.lower() == "start.bat" else None
    except Exception:  # noqa: BLE001
        return None


def migrate_old_config() -> None:
    """v1 kept config.json next to its code – copy it to %APPDATA% once (first start of v2)."""
    if CONFIG_FILE.exists():
        return
    candidates = [APP_DIR / "config.json", APP_DIR.parent / "config.json"]
    v1 = _v1_folder()
    if v1:
        candidates.insert(0, v1 / "config.json")
    for old in candidates:
        if old.is_file():
            try:
                shutil.copy2(old, CONFIG_FILE)
                return
            except OSError:
                pass


def running_from_temp() -> bool:
    """True when the exe was started from inside a zip (Windows extracts it to %TEMP%)."""
    try:
        app = str(APP_DIR).lower()
        temps = {str(Path(tempfile.gettempdir()).resolve()).lower()}
        if os.environ.get("TEMP"):
            temps.add(str(Path(os.environ["TEMP"]).resolve()).lower())
        return any(app.startswith(t) for t in temps) or "\temp1_" in app or ".zip\\" in app
    except OSError:
        return False
