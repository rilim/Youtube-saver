"""Builds the portable Windows release: dist/YT-Saver-v<version>-portable-win64.zip

    .venv\\Scripts\\python.exe -m pip install -r requirements-build.txt
    .venv\\Scripts\\python.exe build.py

Result layout (inside the zip):
    YT Saver/
        YT Saver.exe        <- start this
        bin/                ffmpeg.exe, ffprobe.exe, deno.exe
        _internal/          Python + libraries (do not touch)
        README.txt, LICENSE.txt, THIRD-PARTY-NOTICES.txt
"""
from __future__ import annotations

import hashlib
import io
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
CACHE = BUILD / "cache"
DIST = ROOT / "dist"
NAME = "YT Saver"
VERSION = re.search(r'__version__ = "([^"]+)"', (ROOT / "app.py").read_text("utf-8")).group(1)
DENO_URL = "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip"


def log(msg):
    print(f"\n=== {msg}", flush=True)


def http():
    sys.path.insert(0, str(ROOT))
    import netfix
    netfix.apply()
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = "YTSaver-build"
    return s


def get_deno() -> Path:
    exe = CACHE / "deno.exe"
    if exe.exists():
        return exe
    log("Downloading Deno")
    s = http()
    data = s.get(DENO_URL, timeout=300).content
    m = re.search(r"[0-9a-fA-F]{64}", s.get(DENO_URL + ".sha256sum", timeout=60).text)
    want = m.group(0).lower() if m else ""
    got = hashlib.sha256(data).hexdigest()
    if want != got:
        raise SystemExit(f"Deno checksum mismatch: {got} != {want}")
    CACHE.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        exe.write_bytes(z.read("deno.exe"))
    return exe


def get_ffmpeg() -> tuple[Path, Path]:
    from static_ffmpeg import run
    ffmpeg, ffprobe = run.get_or_fetch_platform_executables_else_raise()
    return Path(ffmpeg), Path(ffprobe)


def version_file() -> Path:
    nums = (list(map(int, re.findall(r"\d+", VERSION))) + [0, 0, 0, 0])[:4]
    t = tuple(nums)
    text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={t}, prodvers={t}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'rilim'),
      StringStruct('FileDescription', 'YT Saver - audio and video saver'),
      StringStruct('FileVersion', '{VERSION}'),
      StringStruct('InternalName', 'YT Saver'),
      StringStruct('LegalCopyright', 'MIT License'),
      StringStruct('OriginalFilename', 'YT Saver.exe'),
      StringStruct('ProductName', 'YT Saver'),
      StringStruct('ProductVersion', '{VERSION}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)"""
    p = BUILD / "version_info.txt"
    p.write_text(text, "utf-8")
    return p


def pyinstaller():
    log(f"PyInstaller ({NAME} {VERSION})")
    import PyInstaller.__main__
    PyInstaller.__main__.run([
        str(ROOT / "app.py"), "--name", NAME, "--onedir", "--windowed", "--noconfirm", "--clean",
        "--icon", str(ROOT / "static" / "icon.ico"), "--version-file", str(version_file()),
        "--add-data", f"{ROOT / 'static'};static",
        "--collect-all", "yt_dlp_ejs", "--copy-metadata", "yt-dlp",
        "--collect-all", "curl_cffi", "--collect-submodules", "webview",
        "--hidden-import", "clr",
        "--exclude-module", "static_ffmpeg", "--exclude-module", "tkinter",
        "--exclude-module", "PyInstaller",
        "--distpath", str(BUILD / "dist"), "--workpath", str(BUILD / "work"), "--specpath", str(BUILD),
    ])


def assemble() -> Path:
    app = BUILD / "dist" / NAME
    log("Adding ffmpeg, Deno and documents")
    bin_dir = app / "bin"
    bin_dir.mkdir(exist_ok=True)
    for f in (*get_ffmpeg(), get_deno()):
        shutil.copy2(f, bin_dir / f.name)
    shutil.copy2(ROOT / "LICENSE", app / "LICENSE.txt")
    shutil.copy2(ROOT / "packaging" / "THIRD-PARTY-NOTICES.txt", app / "THIRD-PARTY-NOTICES.txt")
    shutil.copy2(ROOT / "packaging" / "README.txt", app / "README.txt")

    DIST.mkdir(exist_ok=True)
    out = DIST / f"YT-Saver-v{VERSION}-portable-win64.zip"
    log(f"Zipping {out.name}")
    out.unlink(missing_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(app.rglob("*")):
            if f.is_file():
                z.write(f, Path(NAME) / f.relative_to(app))
    print(f"{out}  ({out.stat().st_size / 1e6:.0f} MB)")
    return out


if __name__ == "__main__":
    get_deno()
    pyinstaller()
    assemble()
