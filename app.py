"""YT Saver – desktop app for saving audio (MP3 320 kbps / M4A) and video from YouTube and other
sites, with metadata filled in automatically. A local Flask server drives the UI shown in a
native window (pywebview / Edge WebView2).
"""
from __future__ import annotations

__version__ = "2.1.0"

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

import paths
from paths import CONFIG_FILE, FROZEN, RES_DIR, TMP

paths.migrate_old_config()

import netfix  # noqa: E402

netfix.apply()  # corporate TLS inspection: trust the Windows certificate store

import ytdlp_update  # noqa: E402

yt_dlp, YTDLP_SOURCE = ytdlp_update.load()  # newest downloaded yt-dlp, else the bundled one

from flask import Flask, abort, jsonify, request, send_from_directory  # noqa: E402

import cutting  # noqa: E402
import desktop  # noqa: E402
import selfupdate  # noqa: E402
import updates  # noqa: E402
import metadata  # noqa: E402
from metadata import (HTTP, _sim, _version, adopt_spelling, channel_says_swapped, find,  # noqa: E402
                      guess_artist_title_ex, search_all)
from tagging import load_cover, tag_mp3, tag_mp4  # noqa: E402

PORT = int(os.environ.get("YTSAVER_PORT", "5005"))

app = Flask(__name__, static_folder=None)
JOBS: dict[str, dict] = {}
FFMPEG_DIR = ""
DENO = ""
STATE = {"port": PORT, "ytdlp_ready": "", "ytdlp_error": "", "ytdlp_checking": False,
         "app_update": None, "desktop": False, "update_result": "", "app_updating": False}


# ---------------------------------------------------------------- config ----
def load_config() -> dict:
    default_dir = str(Path.home() / "Downloads")
    cfg = {"lang": "lt", "audio_dir": default_dir, "video_dir": default_dir, "cookies": "",
           "first_run_done": False, "ytdlp_checked": 0, "app_checked": 0, "app_latest": None,
           "discogs_token": ""}
    try:
        cfg.update(json.loads(CONFIG_FILE.read_text("utf-8")))
    except (OSError, ValueError):
        pass
    return cfg


CONFIG_LOCK = threading.Lock()


def save_config(**changes) -> dict:
    with CONFIG_LOCK:
        cfg = load_config()
        cfg.update(changes)
        tmp = CONFIG_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), "utf-8")
        os.replace(tmp, CONFIG_FILE)
        return cfg


PICKER_CODE = r"""
import sys, tkinter as tk
from tkinter import filedialog
root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True); root.update()
p = filedialog.askdirectory(parent=root, initialdir=sys.argv[1], title=sys.argv[2], mustexist=False)
sys.stdout.write(p or '')
"""


def pick_folder(initial: str, title: str) -> str:
    """Windows folder dialog: native one of the app window, or tkinter when running in a browser."""
    if desktop.WINDOW is not None:
        return desktop.pick_folder(initial)
    if FROZEN:
        return ""
    r = subprocess.run([sys.executable, "-c", PICKER_CODE, initial, title],
                       capture_output=True, text=True, encoding="utf-8",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return str(Path(r.stdout.strip())) if r.stdout.strip() else ""


# ---------------------------------------------------------------- yt-dlp ----
def ydl_base_opts() -> dict:
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True,
            "ffmpeg_location": FFMPEG_DIR,
            "js_runtimes": {"deno": {"path": DENO}} if DENO else {"deno": {}, "node": {}}}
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
    s = re.sub(r"\s{2,}", " ", re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", s)).strip(" .")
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
        ffmpeg = str(Path(FFMPEG_DIR) / "ffmpeg.exe") if FFMPEG_DIR else "ffmpeg"
        video, exact = mode == "video", bool(opts.get("exact"))

        def tag(path: Path, tags: dict, cover):
            if path.suffix == ".mp3":
                tag_mp3(path, tags, cover, url)
            elif path.suffix in (".m4a", ".mp4"):
                tag_mp4(path, tags, cover, url, is_video=video)

        def file_base(tags: dict) -> str:
            if mode == "audio":
                return " - ".join(x for x in (tags.get("artist"), tags.get("title")) if x)
            return tags.get("title") or "video"

        parts = opts.get("split") or []
        if parts:  # a long mix -> one file per track, in a folder of its own
            job.update(stage="cutting", percent=0, detail="")
            cover = load_cover(md, square=(mode == "audio"))
            folder = unique_path(dest, safe_name(md.get("album") or md.get("title") or "mix"), "")
            folder.mkdir(parents=True)
            total, saved = len(parts), []
            for i, p in enumerate(parts, 1):
                job.update(stage="cutting", percent=round((i - 1) / total * 100, 1), detail=f"{i}/{total}")
                rng = cutting.clean_range(p.get("start"), p.get("end"), None) or (0.0, None)
                piece = workdir / f"part{i}{media.suffix}"
                cutting.cut(ffmpeg, media, piece, *rng, video=video, exact=exact)
                tags = {**md, "title": (p.get("title") or "").strip() or f"Track {i}",
                        "artist": (p.get("artist") or "").strip() or md.get("album_artist") or md.get("artist"),
                        "track": str(i), "track_total": str(total)}
                if mode == "audio":
                    tags["album"] = md.get("album") or md.get("title") or ""
                tag(piece, tags, cover)
                final = unique_path(folder, f"{i:02d} - " + safe_name(file_base(tags)), media.suffix)
                shutil.move(str(piece), final)
                saved.append(final)
            job.update(stage="done", percent=100, done=True, file=str(folder), filename=folder.name,
                       folder=str(folder), count=len(saved), size=sum(f.stat().st_size for f in saved))
            return

        trim = opts.get("trim") or {}
        rng = cutting.clean_range(trim.get("start"), trim.get("end"), opts.get("duration"))
        if rng:
            job.update(stage="cutting", percent=100, detail="")
            piece = workdir / f"cut{media.suffix}"
            cutting.cut(ffmpeg, media, piece, *rng, video=video, exact=exact)
            media = piece

        job.update(stage="tagging", detail="")
        tag(media, md, load_cover(md, square=(mode == "audio")))

        job.update(stage="saving")
        dest.mkdir(parents=True, exist_ok=True)
        final = unique_path(dest, safe_name(file_base(md)), media.suffix)
        shutil.move(str(media), final)
        job.update(stage="done", percent=100, done=True, file=str(final),
                   filename=final.name, folder=str(final.parent), size=final.stat().st_size)
    except Exception as e:  # noqa: BLE001
        job.update(stage="error", error=str(e).replace("ERROR: ", ""), done=True)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)  # laikini failai trinami iškart


# ------------------------------------------------------------------- API ----
@app.before_request
def guard():
    """Only this app may talk to the server: right Host (no DNS rebinding) and, for changes,
    a custom header that web pages cannot send cross-origin without permission."""
    if request.host.split(":")[0] not in ("127.0.0.1", "localhost"):
        abort(403)
    if request.method == "POST" and request.headers.get("X-YTSaver") != "1":
        abort(403)


@app.after_request
def no_cache(resp):
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/")
def index():
    return send_from_directory(RES_DIR / "static", "index.html")


@app.get("/static/<path:p>")
def static_files(p):
    return send_from_directory(RES_DIR / "static", p)


def public_state() -> dict:
    cfg = load_config()
    return {"ytdlp_version": yt_dlp.version.__version__, "ytdlp_source": YTDLP_SOURCE,
            "ytdlp_ready": STATE["ytdlp_ready"], "ytdlp_checking": STATE["ytdlp_checking"],
            "ytdlp_error": STATE["ytdlp_error"], "app_version": __version__,
            "app_update": updates.newer(cfg.get("app_latest"), __version__), "desktop": STATE["desktop"],
            "portable": FROZEN, "from_temp": paths.running_from_temp(),
            "first_run": not cfg.get("first_run_done"), "data_dir": str(paths.DATA_DIR),
            "discogs_error": metadata.DISCOGS_ERROR, "can_self_update": selfupdate.can_self_update(),
            "app_upd": dict(selfupdate.STATE), "update_result": STATE["update_result"], "busy": active_jobs(),
            "protocol_on": updates.protocol_ok()}


@app.get("/api/config")
def api_config():
    return jsonify(load_config() | public_state())


@app.get("/api/status")
def api_status():
    return jsonify(public_state())


@app.post("/api/config")
def api_config_set():
    data = request.json or {}
    allowed = {k: v for k, v in data.items() if k in ("lang", "audio_dir", "video_dir", "cookies", "discogs_token")}
    if "discogs_token" in allowed:
        allowed["discogs_token"] = str(allowed["discogs_token"]).strip()
        metadata.DISCOGS_TOKEN, metadata.DISCOGS_ERROR = allowed["discogs_token"], ""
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

    artist, title, how = guess_artist_title_ex(info)
    # "Daina | Atlikėjas": the order that matches the catalogs (or the channel name) wins
    found = find(f"{artist} {title}", artist, title, swappable=how,
                 prefer_swap=bool(how) and channel_says_swapped(info, artist, title))
    candidates, artist, title = found["candidates"], found["artist"], found["title"]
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
    matched = bool(best and best["score"] >= 0.7 and not best.get("other_version"))
    # only a different recording found (e.g. the radio version of a remix): take what belongs to the
    # song and artist (spelling, genre), keep the release details (title, year, cover) from the source
    partial = False
    if not matched:
        pool = [c for c in candidates if c.get("other_version") and c["score"] >= 0.5]
        if pool:  # prefer the same artist and the normal song over other remixes
            src = max(pool, key=lambda c: (round(_sim(c["artist"], artist), 1), not _version(c["title"]), c["score"]))
            if _sim(src["artist"], artist) >= 0.6:
                best, partial = src, True
    if matched:
        suggested.update({k: str(best[k]) for k in base_md if best.get(k) not in (None, "")})
    elif partial:
        suggested.update({k: str(best[k]) for k in ("artist", "album_artist", "genre") if best.get(k)})
        suggested["title"] = adopt_spelling(title, best["title"])

    return jsonify(
        video={"id": info.get("id"), "title": info.get("title"),
               "channel": info.get("channel") or info.get("uploader") or info.get("extractor_key"),
               "site": info.get("extractor_key"), "duration": info.get("duration"), "thumbnail": thumb,
               "upload_date": info.get("upload_date"), "url": info.get("webpage_url") or url,
               "description": (info.get("description") or "")[:2000]},
        heights=heights, has_video=has_video, youtube_md=base_md, suggested=suggested,
        matched=matched, match_source=best["source"] if (matched or partial) else "", partial=partial,
        partial_title=best["title"] if partial else "", candidates=candidates,
        chapters=cutting.chapter_parts(info, mix_artist(suggested["artist"] or artist, info)))


def mix_artist(artist: str, info: dict) -> str:
    """Artist for the tracks of a mix whose chapter names have none: the guessed artist, unless that
    is clearly a piece of a playlist title ("[Workout] Afrobeat 2026 🔥") – then the channel."""
    odd = any(c in "[]()|" or (ord(c) > 0x2100 and not c.isalpha()) for c in artist)  # brackets, emoji
    if artist and len(artist) <= 40 and not odd:
        return artist
    return info.get("channel") or info.get("uploader") or artist


@app.post("/api/tracklist")
def api_tracklist():
    """A pasted tracklist ("00:00 Artist - Song" per line) -> parts to split a mix into."""
    data = request.json or {}
    try:
        duration = float(data.get("duration") or 0) or None
    except (TypeError, ValueError):
        duration = None
    artist = mix_artist(str(data.get("artist", "")), {"channel": str(data.get("channel", ""))})
    return jsonify(parts=cutting.tracklist_parts(str(data.get("text", ""))[:100_000], duration, artist))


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
    threading.Timer(0.3, quit_app).start()
    return jsonify(ok=True)


@app.post("/api/focus")
def api_focus():
    """A second start of the app (also one started by a ytsaver:// link) asks us to come forward."""
    desktop.focus((request.json or {}).get("url", ""))
    return jsonify(ok=True)


@app.post("/api/first-run")
def api_first_run():
    made = updates.create_shortcuts() if (request.json or {}).get("shortcuts") else []
    save_config(first_run_done=True)
    return jsonify(created=made)


@app.post("/api/shortcuts")
def api_shortcuts():
    return jsonify(created=updates.create_shortcuts())


@app.post("/api/shortcuts-remove")
def api_shortcuts_remove():
    removed = updates.remove_shortcuts()
    if updates.unregister_protocol():
        removed.append("ytsaver://")
    save_config(protocol=False)
    return jsonify(removed=removed)


@app.post("/api/protocol")
def api_protocol():
    """Turn the browser link (ytsaver://) on or off."""
    on = bool((request.json or {}).get("on"))
    ok = updates.register_protocol() if on else (updates.unregister_protocol() or True)
    save_config(protocol=on and ok)
    return jsonify(ok=ok, protocol_on=updates.protocol_ok())


@app.post("/api/open-release")
def api_open_release():
    latest = updates.newer(load_config().get("app_latest"), __version__)
    os.startfile((latest or {}).get("url") or updates.RELEASES_URL)  # noqa: S606 – fixed GitHub URL
    return jsonify(ok=True)


@app.post("/api/app-update")
def api_app_update():
    if not STATE["app_updating"] and selfupdate.can_self_update():
        STATE["app_updating"] = True
        selfupdate.STATE.update(stage="checking", percent=0, error="")
        threading.Thread(target=app_update_run, daemon=True).start()
    return jsonify(public_state())


@app.post("/api/open-url")
def api_open_url():
    """Opens one of a few fixed web pages in the default browser."""
    pages = {"discogs": "https://www.discogs.com/settings/developers"}
    url = pages.get((request.json or {}).get("page"))
    if url:
        os.startfile(url)  # noqa: S606
    return jsonify(ok=bool(url))


@app.post("/api/open-data")
def api_open_data():
    os.startfile(paths.DATA_DIR)  # noqa: S606
    return jsonify(ok=True)


@app.post("/api/ytdlp-update")
def api_ytdlp_update():
    if not STATE["ytdlp_checking"]:
        threading.Thread(target=ytdlp_check, daemon=True).start()
    return jsonify(public_state() | {"ytdlp_checking": True})


@app.post("/api/restart")
def api_restart():
    threading.Timer(0.3, restart_app).start()
    return jsonify(ok=True)


# --------------------------------------------------------- background ----
def ytdlp_check():
    STATE.update(ytdlp_checking=True, ytdlp_error="")
    try:
        res = ytdlp_update.update(HTTP, yt_dlp.version.__version__)
        if res["status"] == "ready":
            STATE["ytdlp_ready"] = res["version"]
        save_config(ytdlp_checked=time.time())
    except Exception as e:  # noqa: BLE001 – offline etc.: the current version keeps working
        STATE["ytdlp_error"] = str(e)[:200]
    finally:
        STATE["ytdlp_checking"] = False


def app_check():
    try:
        latest = updates.latest_release(HTTP)
        save_config(app_checked=time.time(), app_latest=latest)
    except Exception:  # noqa: BLE001
        pass


def app_update_run():
    """Download, verify and unpack the newest release, then let the helper swap the files."""
    try:
        latest = updates.newer(updates.latest_release(HTTP), __version__)
        if not latest or not latest.get("asset"):
            raise RuntimeError("no newer version found")
        save_config(app_checked=time.time(), app_latest=latest)
        root = selfupdate.unpack(selfupdate.download(HTTP, latest["asset"]))
        print(f"Updating to {latest['version']}")
        selfupdate.apply(root)
        time.sleep(1.5)  # let the window show "restarting"
        quit_app()
    except Exception as e:  # noqa: BLE001
        print("App update failed:", e)
        selfupdate.leftovers()
        selfupdate.STATE.update(stage="error", error=str(e)[:200])
    finally:
        STATE["app_updating"] = False


def background_checks():
    time.sleep(3)
    cfg = load_config()
    if ytdlp_update.due():
        ytdlp_check()
    if time.time() - cfg.get("app_checked", 0) > updates.CHECK_EVERY:
        app_check()


def active_jobs() -> bool:
    return any(not j.get("done") for j in JOBS.values())


def cleanup():
    shutil.rmtree(TMP, ignore_errors=True)
    try:
        paths.INSTANCE_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def quit_app():
    cleanup()
    os._exit(0)


def restart_app():
    """Start a fresh copy (it waits for this one to exit) and quit."""
    cmd = [sys.executable] + ([] if FROZEN else [str(Path(__file__).resolve())]) + ["--restarted"]
    subprocess.Popen(cmd, close_fds=True, cwd=str(paths.APP_DIR),
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    quit_app()


def on_window_closing():
    if active_jobs():
        lt = load_config().get("lang", "lt") == "lt"
        msg = ("Vyksta atsisiuntimas. Vis tiek uždaryti YT Saver?" if lt
               else "A download is in progress. Close YT Saver anyway?")
        if desktop.message_box(msg, flags=0x34) != 6:  # MB_YESNO | MB_ICONWARNING -> IDYES
            return False
    return True


# ------------------------------------------------------------------ main ----
def free_port(preferred: int) -> int:
    for port in (preferred, 0):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("no free port")


def setup_logging():
    """Windowed app has no console: send output to paths.LOG_FILE."""
    if sys.stdout is None or sys.stderr is None or FROZEN:
        f = open(paths.LOG_FILE, "w", encoding="utf-8", buffering=1)  # noqa: SIM115
        sys.stdout = sys.stderr = f


def find_tools():
    global FFMPEG_DIR, DENO
    bin_ffmpeg = paths.BIN_DIR / "ffmpeg.exe"
    if bin_ffmpeg.exists():
        FFMPEG_DIR = str(paths.BIN_DIR)
    else:  # running from source
        import static_ffmpeg
        static_ffmpeg.add_paths()
        FFMPEG_DIR = str(Path(shutil.which("ffmpeg")).parent)
    if (paths.BIN_DIR / "deno.exe").exists():
        DENO = str(paths.BIN_DIR / "deno.exe")
    os.environ["PATH"] = FFMPEG_DIR + os.pathsep + os.environ.get("PATH", "")


def main():
    browser_mode = "--browser" in sys.argv or os.environ.get("YTSAVER_BROWSER")
    url_arg = updates.link_from_args(sys.argv[1:])  # a link, also from the browser (ytsaver://open?url=...)

    first = desktop.claim_instance()
    if not first and "--restarted" in sys.argv:
        for _ in range(50):  # the old copy is closing – wait for it
            time.sleep(0.2)
            if desktop.claim_instance():
                first = True
                break
    if not first:
        if not desktop.notify_running(url_arg):
            desktop.message_box("YT Saver is already running. / YT Saver jau paleista.")
        return

    setup_logging()  # only the running copy owns the log
    STATE["update_result"] = "ok" if "--updated" in sys.argv else "failed" if "--update-failed" in sys.argv else ""
    if FROZEN:
        threading.Thread(target=selfupdate.leftovers, daemon=True).start()
    metadata.DISCOGS_TOKEN = load_config().get("discogs_token", "")
    if load_config().get("protocol") and not updates.protocol_ok():
        updates.register_protocol()  # the app folder was moved: point ytsaver:// links to this copy
    cleanup()
    TMP.mkdir(parents=True, exist_ok=True)
    find_tools()
    port = free_port(PORT)
    STATE["port"] = port
    desktop.write_instance(port)

    from werkzeug.serving import make_server
    server = make_server("127.0.0.1", port, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=background_checks, daemon=True).start()

    url = f"http://127.0.0.1:{port}/"
    if url_arg:
        url += "?url=" + __import__("urllib.parse").parse.quote(url_arg, safe="")
    print(f"YT Saver {__version__} on {url} (yt-dlp {yt_dlp.version.__version__}, {YTDLP_SOURCE})")

    if not browser_mode:
        if FROZEN:
            n = desktop.unblock(paths.APP_DIR)
            if n:
                print(f"Removed the downloaded-file mark from {n} app files")
        STATE["desktop"] = True
        if desktop.run_window(url, "YT Saver", on_window_closing):
            quit_app()  # window closed
        STATE["desktop"] = False
    # fallback: no WebView2 – use the default browser (quit with the ⏻ button)
    if not os.environ.get("YTSAVER_NO_BROWSER"):
        webbrowser.open(url)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        quit_app()


if __name__ == "__main__":
    main()
