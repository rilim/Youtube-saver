"""One-click update of the portable app.

1. download the release zip from GitHub and check its SHA-256 (GitHub publishes it with the asset)
2. unpack it into "<app folder>\\.update" – the same drive, so swapping files is a quick rename
3. a small hidden PowerShell helper waits until this copy has exited, moves the old files to
   "<app folder>\\.old", moves the new ones in (and puts the old ones back if anything fails),
   then starts the app again
Settings live in %APPDATA% and are not touched.
"""
from __future__ import annotations

import base64
import hashlib
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

from paths import APP_DIR, CACHE_DIR, FROZEN, running_from_temp

UPDATE_DIR = APP_DIR / ".update"
OLD_DIR = APP_DIR / ".old"
LOG = CACHE_DIR / "update.log"
EXE = "YT Saver.exe"
STATE = {"stage": "", "percent": 0, "error": ""}


def can_self_update() -> bool:
    """Only the portable build, extracted to a folder this user may write to."""
    if not FROZEN or running_from_temp():
        return False
    try:
        probe = APP_DIR / ".write-test"
        probe.write_text("")
        probe.unlink()
        return True
    except OSError:
        return False


def leftovers() -> None:
    """Remove what a previous update left behind (e.g. a file that was still locked)."""
    for d in (OLD_DIR, UPDATE_DIR):
        shutil.rmtree(d, ignore_errors=True)


def download(http, asset: dict) -> Path:
    want = (asset.get("digest") or "").lower().removeprefix("sha256:")
    if len(want) != 64:
        raise RuntimeError("the release has no checksum")
    STATE.update(stage="downloading", percent=0, error="")
    zpath = CACHE_DIR / "update.zip"
    h, done, total = hashlib.sha256(), 0, asset.get("size") or 0
    with http.get(asset["url"], stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(zpath, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                if total:
                    STATE["percent"] = min(100, round(done * 100 / total))
    STATE.update(stage="verifying", percent=100)
    if h.hexdigest() != want:
        zpath.unlink(missing_ok=True)
        raise RuntimeError("checksum mismatch – the download is damaged")
    return zpath


def unpack(zpath: Path) -> Path:
    """Extract into UPDATE_DIR; returns the folder that holds the new YT Saver.exe."""
    STATE["stage"] = "unpacking"
    leftovers()
    base = UPDATE_DIR.resolve()
    try:
        with zipfile.ZipFile(zpath) as z:
            for name in z.namelist():  # no "..\" tricks
                if not (base / name).resolve().is_relative_to(base):
                    raise RuntimeError("unsafe file name in the update")
            z.extractall(base)
    finally:
        zpath.unlink(missing_ok=True)
    exe = next(base.rglob(EXE), None)
    if exe is None or not (exe.parent / "_internal").is_dir():
        raise RuntimeError("the update package is incomplete")
    return exe.parent


SWAP_PS = r"""
$ErrorActionPreference = 'Stop'
function Log($m) { try { Add-Content -LiteralPath $env:YTS_LOG -Value ("{0:s} {1}" -f (Get-Date), $m) } catch {} }
try { Wait-Process -Id ([int]$env:YTS_PID) -Timeout 60 -ErrorAction SilentlyContinue } catch {}
Start-Sleep -Milliseconds 800
$src = $env:YTS_SRC; $dst = $env:YTS_DST; $old = $env:YTS_OLD
$names = @(Get-ChildItem -LiteralPath $src -Force | ForEach-Object { $_.Name })
$ok = $false
for ($try = 1; $try -le 10 -and -not $ok; $try++) {
  $out = @(); $in = @()
  try {
    if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old -Recurse -Force }
    New-Item -ItemType Directory -Path $old | Out-Null
    foreach ($n in $names) {
      $p = Join-Path $dst $n
      if (Test-Path -LiteralPath $p) { Move-Item -LiteralPath $p -Destination $old; $out += $n }
    }
    foreach ($n in $names) { Move-Item -LiteralPath (Join-Path $src $n) -Destination $dst; $in += $n }
    $ok = $true
  } catch {
    Log "attempt $try failed: $_"
    foreach ($n in $in) { try { Move-Item -LiteralPath (Join-Path $dst $n) -Destination $src } catch { Log "undo in ${n}: $_" } }
    foreach ($n in $out) { try { Move-Item -LiteralPath (Join-Path $old $n) -Destination $dst } catch { Log "undo out ${n}: $_" } }
    Start-Sleep -Seconds 1
  }
}
if ($ok) { Log "updated"; $arg = '--updated' } else { Log "update failed, old version kept"; $arg = '--update-failed' }
Remove-Item -LiteralPath $env:YTS_UPD -Recurse -Force -ErrorAction SilentlyContinue
if ($ok) { Remove-Item -LiteralPath $old -Recurse -Force -ErrorAction SilentlyContinue }
Start-Process -FilePath (Join-Path $dst $env:YTS_EXE) -ArgumentList '--restarted', $arg -WorkingDirectory $dst
"""


def apply(new_root: Path) -> None:
    """Start the helper; the caller must exit right after this."""
    STATE["stage"] = "restarting"
    env = {**os.environ, "YTS_PID": str(os.getpid()), "YTS_SRC": str(new_root), "YTS_DST": str(APP_DIR),
           "YTS_OLD": str(OLD_DIR), "YTS_UPD": str(UPDATE_DIR), "YTS_EXE": EXE, "YTS_LOG": str(LOG)}
    # -EncodedCommand: an inline command, so a script execution policy does not block it
    enc = base64.b64encode(SWAP_PS.encode("utf-16-le")).decode()
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
                      "-EncodedCommand", enc], env=env, cwd=str(CACHE_DIR), close_fds=True, creationflags=flags)
