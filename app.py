"""YT Saver – vietinė programa audio (MP3 320 kbps / M4A) ir video atsisiuntimui iš YouTube
ir kitų svetainių, su automatiškai užpildomais metaduomenimis.

Paleidimas: „YT Saver“ nuoroda darbalaukyje arba start.bat
"""
from __future__ import annotations

__version__ = "1.0.0"

import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from pathlib import Path

import netfix  # noqa: E402

netfix.apply()  # įmonės tinklo sertifikatai (prieš importuojant tinklo bibliotekas)

import static_ffmpeg  # noqa: E402
import yt_dlp  # noqa: E402
from flask import Flask, abort, jsonify, request, send_from_directory  # noqa: E402

from metadata import guess_artist_title, search_all
from tagging import load_cover, tag_mp3, tag_mp4

BASE = Path(__file__).resolve().parent
TMP = BASE / "tmp"
CONFIG_FILE = BASE / "config.json"
PORT = int(os.environ.get("YTSAVER_PORT", "5005"))

app = Flask(__name__, static_folder=None)
JOBS: dict[str, dict] = {}
FFMPEG_DIR = ""


# ---------------------------------------------------------------- config ----
def load_config() -> dict:
    default_dir = str(Path.home() / "Downloads")
    cfg = {"lang": "lt", "audio_dir": default_dir, "video_dir": default_dir, "cookies": ""}
    try:
        cfg.update(json.loads(CONFIG_FILE.read_text("utf-8")))
    except (OSError, ValueError):
        pass
    return cfg


def save_config(**changes) -> dict:
    cfg = load_config()
    cfg.update(changes)
    CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), "utf-8")
    return cfg


PICKER_CODE = r"""
import sys, tkinter as tk
from tkinter import filedialog
root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True); root.update()
p = filedialog.askdirectory(parent=root, initialdir=sys.argv[1], title=sys.argv[2], mustexist=False)
sys.stdout.write(p or '')
"""


def pick_folder(initial: str, title: str) -> str:
    """Atidaro Windows aplanko pasirinkimo langą (atskirame procese – patikimiausia)."""
    r = subprocess.run([sys.executable, "-c", PICKER_CODE, initial, title],
                       capture_output=True, text=True, encoding="utf-8",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return str(Path(r.stdout.strip())) if r.stdout.strip() else ""


# ---------------------------------------------------------------- yt-dlp ----
def ydl_base_opts() -> dict:
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True,
            "ffmpeg_location": FFMPEG_DIR, "js_runtimes": {"deno": {}, "node": {}}}
    browser = load_config().get("cookies")
    if browser in ("firefox", "edge", "chrome"):  # prisijungimas prie svetainių per naršyklę
        opts["cookiesfrombrowser"] = (browser,)
    return opts


def best_thumbnail(info: dict) -> str:
    thumbs = [t for t in (info.get("thumbnails") or []) if t.get("url")]
    thumbs.sort(key=lambda t: ((t.get("width") or 0) * (t.get("height") or 0), t.get("preference") or 0),
                reverse=True)
    for t in thumbs:
        if not t["url"].split("?")[0].endswith(".webp") or "maxresdefault" in t["url"]:
            return t["url"]
    return info.get("thumbnail") or (thumbs[0]["url"] if thumbs else "")


# ------------------------------------------------------------------ jobs ----
def safe_name(s: str) -> str:
    import re
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", s).strip(" .")
    return s[:150] or "file"


def unique_path(folder: Path, name: str, ext: str) -> Path:
    p = folder / f"{name}{ext}"
    n = 2
    while p.exists():
        p = folder / f"{name} ({n}){ext}"
        n += 1
    return p


def run_job(job_id: str, url: str, mode: str, opts: dict, md: dict, dest: Path):
    job = JOBS[job_id]
    workdir = TMP / job_id
    workdir.mkdir(parents=True, exist_ok=True)

    def hook(d):
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            pct = d.get("downloaded_bytes", 0) / total * 100 if total else 0
            job.update(stage="downloading", percent=round(pct, 1), detail=(d.get("_speed_str") or "").strip())
        elif d["status"] == "finished":
            job.update(stage="processing", percent=100, detail="")

    def pp_hook(d):
        if d["status"] == "started":
            names = {"FFmpegExtractAudio": "converting_" + opts.get("audio_format", "mp3"),
                     "FFmpegMerger": "merging", "FFmpegVideoRemuxer": "remuxing"}
            job.update(stage=names.get(d.get("postprocessor"), "processing"), detail="")

    ydl_opts = {**ydl_base_opts(), "outtmpl": str(workdir / "media.%(ext)s"),
                "progress_hooks": [hook], "postprocessor_hooks": [pp_hook]}
    try:
        if mode == "audio":
            if opts.get("audio_format", "mp3") == "mp3":
                ydl_opts.update(format="bestaudio/best", postprocessors=[{
                    "key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "320"}])
            else:  # m4a – originali AAC kokybė be perkodavimo (jei šaltinis AAC)
                ydl_opts.update(format="bestaudio[ext=m4a]/bestaudio/best", postprocessors=[{
                    "key": "FFmpegExtractAudio", "preferredcodec": "m4a"}])
        else:
            h = str(opts.get("height", "best"))
            hf = "" if h == "best" else f"[height<={h}]"
            if opts.get("compat"):
                fmt = f"bestvideo{hf}[vcodec^=avc1]+bestaudio[ext=m4a]/best{hf}[ext=mp4]/best{hf}"
            else:
                fmt = f"bestvideo{hf}+bestaudio/best{hf}"
            ydl_opts.update(format=fmt, merge_output_format="mp4")

        job.update(stage="starting", percent=0)
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.extract_info(url, download=True)

        files = [p for p in workdir.iterdir() if p.stem == "media" and p.suffix not in (".part", ".ytdl")]
        if not files:
            raise RuntimeError("Downloaded file not found")
        media = files[0]

        job.update(stage="tagging", detail="")
        cover = load_cover(md, square=(mode == "audio"))
        if media.suffix == ".mp3":
            tag_mp3(media, md, cover, url)
        elif media.suffix in (".m4a", ".mp4"):
            tag_mp4(media, md, cover, url, is_video=(mode == "video"))

        job.update(stage="saving")
        if mode == "audio":
            base = " - ".join(x for x in (md.get("artist"), md.get("title")) if x)
        else:
            base = md.get("title") or "video"
        dest.mkdir(parents=True, exist_ok=True)
        final = unique_path(dest, safe_name(base), media.suffix)
        shutil.move(str(media), final)
        job.update(stage="done", percent=100, done=True, file=str(final),
                   filename=final.name, folder=str(final.parent), size=final.stat().st_size)
    except Exception as e:  # noqa: BLE001
        job.update(stage="error", error=str(e).replace("ERROR: ", ""), done=True)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)  # laikini failai trinami iškart


# ------------------------------------------------------------------- API ----
@app.get("/")
def index():
    return send_from_directory(BASE / "static", "index.html")


@app.get("/static/<path:p>")
def static_files(p):
    return send_from_directory(BASE / "static", p)


@app.get("/api/config")
def api_config():
    return jsonify(load_config() | {"ytdlp_version": yt_dlp.version.__version__, "app_version": __version__})


@app.post("/api/config")
def api_config_set():
    data = request.json or {}
    allowed = {k: v for k, v in data.items() if k in ("lang", "audio_dir", "video_dir", "cookies")}
    return jsonify(save_config(**allowed))


@app.post("/api/pick-folder")
def api_pick_folder():
    data = request.json or {}
    kind = "video_dir" if data.get("kind") == "video" else "audio_dir"
    cfg = load_config()
    title = data.get("title") or "Choose folder"
    path = pick_folder(data.get("current") or cfg[kind], title)
    if path:
        save_config(**{kind: path})
    return jsonify(path=path)


@app.post("/api/info")
def api_info():
    url = (request.json or {}).get("url", "").strip()
    if not url:
        return jsonify(error_key="err_no_url"), 400
    try:
        with yt_dlp.YoutubeDL({**ydl_base_opts(), "skip_download": True}) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:  # noqa: BLE001
        return jsonify(error_key="err_fetch", error=str(e).replace("ERROR: ", "")), 400
    if info.get("_type") == "playlist" or info.get("entries"):
        return jsonify(error_key="err_playlist"), 400

    artist, title = guess_artist_title(info)
    candidates = search_all(f"{artist} {title}", artist, title)
    thumb = best_thumbnail(info)
    year = info.get("release_year") or (info.get("release_date") or info.get("upload_date") or "")[:4]
    formats = info.get("formats") or [info]
    heights = sorted({f.get("height") for f in formats
                      if f.get("height") and f.get("vcodec") not in (None, "none")}, reverse=True)
    has_video = bool(heights) or any(f.get("vcodec") not in (None, "none") and f.get("vcodec")
                                     for f in formats)

    base_md = {
        "title": title, "artist": artist, "album_artist": info.get("album_artist") or artist,
        "album": info.get("album") or "", "genre": "; ".join(info.get("genres") or [info.get("genre") or ""]).strip("; "),
        "year": str(year or ""), "track": str(info.get("track_number") or ""), "track_total": "",
        "disc": str(info.get("disc_number") or ""), "disc_total": "", "cover_url": thumb,
    }
    suggested = dict(base_md)
    best = candidates[0] if candidates else None
    matched = bool(best and best["score"] >= 0.7)
    if matched:
        suggested.update({k: str(best[k]) for k in base_md if best.get(k) not in (None, "")})

    return jsonify(
        video={"id": info.get("id"), "title": info.get("title"),
               "channel": info.get("channel") or info.get("uploader") or info.get("extractor_key"),
               "site": info.get("extractor_key"), "duration": info.get("duration"), "thumbnail": thumb,
               "upload_date": info.get("upload_date"), "url": info.get("webpage_url") or url,
               "description": (info.get("description") or "")[:2000]},
        heights=heights, has_video=has_video, youtube_md=base_md, suggested=suggested,
        matched=matched, match_source=best["source"] if matched else "", candidates=candidates)


@app.get("/api/search")
def api_search():
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify(candidates=[])
    a, _, t = q.partition(" - ")
    return jsonify(candidates=search_all(q.replace(" - ", " "), a if t else "", t or q))


@app.post("/api/download")
def api_download():
    data = request.json or {}
    url, mode = data.get("url", "").strip(), data.get("mode", "audio")
    dest = (data.get("dest") or "").strip()
    if not url or mode not in ("audio", "video"):
        return jsonify(error_key="err_bad_request"), 400
    if not dest or not Path(dest).is_absolute():
        return jsonify(error_key="err_folder"), 400
    save_config(**{f"{mode}_dir": dest})
    job_id = uuid.uuid4().hex[:12]
    JOBS[job_id] = {"stage": "queued", "percent": 0, "done": False}
    threading.Thread(target=run_job, daemon=True,
                     args=(job_id, url, mode, data.get("options", {}), data.get("metadata", {}),
                           Path(dest))).start()
    return jsonify(job=job_id)


@app.get("/api/progress/<job_id>")
def api_progress(job_id):
    job = JOBS.get(job_id)
    if not job:
        abort(404)
    return jsonify(job)


@app.post("/api/open-folder/<job_id>")
def api_open_folder(job_id):
    job = JOBS.get(job_id)
    if not job or not job.get("file"):
        abort(404)
    subprocess.Popen(["explorer", "/select,", job["file"]])
    return jsonify(ok=True)


@app.post("/api/shutdown")
def api_shutdown():
    threading.Timer(0.3, lambda: os._exit(0)).start()
    return jsonify(ok=True)


# ------------------------------------------------------------------ main ----
def port_in_use(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


if __name__ == "__main__":
    url = f"http://127.0.0.1:{PORT}"
    if port_in_use(PORT):  # programa jau veikia – tiesiog atidarom naršyklę
        webbrowser.open(url)
        sys.exit(0)
    shutil.rmtree(TMP, ignore_errors=True)  # likučiai po netikėto išjungimo
    TMP.mkdir(exist_ok=True)
    static_ffmpeg.add_paths()
    FFMPEG_DIR = str(Path(shutil.which("ffmpeg")).parent)
    if not os.environ.get("YTSAVER_NO_BROWSER"):
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    print(f"\n  YT Saver: {url}\n  Close this window to stop / Uždarykite langą, kad sustabdytumėte\n")
    app.run(host="127.0.0.1", port=PORT, debug=False, threaded=True)
