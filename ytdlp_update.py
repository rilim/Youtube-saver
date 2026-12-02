"""yt-dlp self-update without reinstalling YT Saver.

The app ships with a bundled yt-dlp. Newer versions (yt-dlp + its yt-dlp-ejs helper, both pure
Python) are downloaded from PyPI into %APPDATA%\\YT Saver\\yt-dlp\\<version>\\ and preferred at the
next start. If an update cannot be imported, the bundled version is used instead.
"""
from __future__ import annotations

import hashlib
import importlib.machinery
import importlib.metadata
import io
import json
import re
import shutil
import sys
import time
import zipfile
from pathlib import Path

from paths import CONFIG_FILE, YTDLP_DIR

PACKAGES = ("yt_dlp", "yt_dlp_ejs")
CHECK_EVERY = 24 * 3600
OK_MARK = ".complete"


def vtuple(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or "")) or (0,)


# ------------------------------------------------------------- loading ----
class _UpdateFinder:
    """Serves yt_dlp / yt_dlp_ejs from the update folder, ahead of the bundled copy."""

    def __init__(self, root: Path):
        self.root = str(root)

    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] not in PACKAGES:
            return None
        return importlib.machinery.PathFinder.find_spec(name, path if "." in name else [self.root])


def installed_updates() -> list[tuple[tuple, Path]]:
    if not YTDLP_DIR.is_dir():
        return []
    out = [(vtuple(p.name), p) for p in YTDLP_DIR.iterdir() if (p / OK_MARK).exists()]
    return sorted(out, reverse=True)


def _bundled_version() -> str:
    """Version of the yt-dlp shipped with the app (read from package metadata, without importing it)."""
    try:
        return importlib.metadata.version("yt-dlp")
    except Exception:  # noqa: BLE001
        return "0"


def load():
    """Import yt_dlp, preferring a newer downloaded copy. Returns (module, source)."""
    bundled = _bundled_version()
    for ver, folder in installed_updates():
        if ver <= vtuple(bundled):
            break
        finder = _UpdateFinder(folder)
        sys.meta_path.insert(0, finder)
        try:
            import yt_dlp  # noqa: F401
            import yt_dlp.version
            return sys.modules["yt_dlp"], "update"
        except Exception:  # noqa: BLE001 – broken update: fall back to the bundled one
            sys.meta_path.remove(finder)
            for m in [m for m in sys.modules if m.split(".")[0] in PACKAGES]:
                del sys.modules[m]
            (folder / OK_MARK).unlink(missing_ok=True)
    import yt_dlp  # noqa: F401
    import yt_dlp.version
    return sys.modules["yt_dlp"], "bundled"


# ------------------------------------------------------------ updating ----
def _pypi(http, name: str, version: str = "") -> dict:
    url = f"https://pypi.org/pypi/{name}/{version + '/' if version else ''}json"
    r = http.get(url, timeout=20)
    r.raise_for_status()
    return r.json()


def _wheel(http, meta: dict) -> bytes:
    files = [u for u in meta["urls"] if u["packagetype"] == "bdist_wheel" and u["filename"].endswith("-none-any.whl")]
    if not files:
        raise RuntimeError("no universal wheel on PyPI")
    f = files[0]
    data = http.get(f["url"], timeout=120).content
    if hashlib.sha256(data).hexdigest() != f["digests"]["sha256"]:
        raise RuntimeError("checksum mismatch")
    return data


def _extract(data: bytes, dest: Path, top: str):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for n in z.namelist():
            if n.split("/")[0] == top:
                z.extract(n, dest)


def latest_version(http) -> str:
    return _pypi(http, "yt-dlp")["info"]["version"]


def update(http, current: str) -> dict:
    """Download the newest yt-dlp if it is newer than `current`. Returns a status dict."""
    meta = _pypi(http, "yt-dlp")
    latest = meta["info"]["version"]
    if vtuple(latest) <= vtuple(current):
        return {"status": "up_to_date", "version": current}
    if any(v == vtuple(latest) for v, _ in installed_updates()):
        return {"status": "ready", "version": latest}

    tmp = YTDLP_DIR / f"{latest}.part"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    whl = _wheel(http, meta)
    _extract(whl, tmp, "yt_dlp")
    # the YouTube challenge solver version pinned by this yt-dlp release
    ejs = ""
    with zipfile.ZipFile(io.BytesIO(whl)) as z:
        meta_name = next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))
        m = re.search(r"Requires-Dist:\s*yt-dlp-ejs\s*==\s*([\w.]+)", z.read(meta_name).decode("utf-8", "replace"))
        ejs = m.group(1) if m else ""
    ejs_meta = _pypi(http, "yt-dlp-ejs", ejs)
    _extract(_wheel(http, ejs_meta), tmp, "yt_dlp_ejs")
    (tmp / OK_MARK).write_text(latest)

    final = YTDLP_DIR / latest
    shutil.rmtree(final, ignore_errors=True)
    tmp.rename(final)
    # keep only the newest download
    for _v, old in installed_updates()[1:]:
        shutil.rmtree(old, ignore_errors=True)
    return {"status": "ready", "version": latest}


def due() -> bool:
    try:
        last = json.loads(CONFIG_FILE.read_text("utf-8")).get("ytdlp_checked", 0)
    except (OSError, ValueError):
        last = 0
    return time.time() - last > CHECK_EVERY
