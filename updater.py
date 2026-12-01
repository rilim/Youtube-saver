"""Atnaujina yt-dlp (komponentą, kuris „moka kalbėtis“ su YouTube ir kitomis svetainėmis).
Paleidžiamas automatiškai kartą per dieną iš start.bat; update.bat – priverstinai (--force)."""
import subprocess
import sys
import time
from pathlib import Path

import netfix

netfix.apply()  # įmonės tinklo sertifikatai ir pip'ui

STAMP = Path(__file__).resolve().parent / ".last_update"
force = "--force" in sys.argv
if not force and STAMP.exists() and time.time() - STAMP.stat().st_mtime < 24 * 3600:
    sys.exit(0)
print("  Checking for updates / Tikrinami atnaujinimai (yt-dlp)...")
cmd = [sys.executable, "-m", "pip", "install", "-U", "--disable-pip-version-check",
       "--cert", str(netfix.BUNDLE),
       "yt-dlp[default,curl-cffi]", "static-ffmpeg"]
if not force:
    cmd.append("-q")
try:
    r = subprocess.run(cmd, timeout=180)
    if r.returncode == 0:
        STAMP.touch()
except Exception as e:  # be interneto ir pan. – tiesiog tęsiam
    print("  Update skipped:", e)
import yt_dlp.version  # noqa: E402
print("  yt-dlp", yt_dlp.version.__version__)
