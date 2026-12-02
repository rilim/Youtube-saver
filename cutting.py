"""Trimming a download and splitting a long mix into tracks (chapters or a pasted tracklist).

The whole file is downloaded first and cut locally with ffmpeg: audio is cut without re-encoding
(no quality loss, accurate to a few hundredths of a second); video either at the nearest keyframe
(fast, may start a few seconds early) or exactly by re-encoding (slow).
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from metadata import guess_artist_title_ex

TIME_RE = re.compile(r"(?<![\d:])((?:\d{1,2}:)?\d{1,3}:\d{2})(?![\d:])")
NUMBERING_RE = re.compile(r"^\s*(?:\d{1,3}\s*[.)\]:-]\s+|\d{1,3}\s+-\s+|\[\d{1,3}\]\s*|#\d{1,3}\s*)")


def seconds(text: str) -> float:
    total = 0.0
    for part in text.split(":"):
        total = total * 60 + float(part)
    return total


def _artist_title(name: str, default_artist: str) -> tuple[str, str]:
    """ "01. Artist - Song" -> (Artist, Song); no separator -> (default artist, name)."""
    name = NUMBERING_RE.sub("", name).strip(" -–—|·:\t")
    artist, title, _how = guess_artist_title_ex({"title": name, "uploader": default_artist})
    return artist or default_artist, title or name


def _finish(parts: list[dict], duration: float | None, default_artist: str) -> list[dict]:
    """Sort, fill in the end times and artist / title of each part, drop empty ones."""
    parts = sorted((p for p in parts if p["start"] is not None), key=lambda p: p["start"])
    out = []
    for i, p in enumerate(parts):
        end = p.get("end") or (parts[i + 1]["start"] if i + 1 < len(parts) else duration)
        if end is not None and end - p["start"] < 1:
            continue
        artist, title = _artist_title(p.get("name") or "", default_artist)
        out.append({"start": round(p["start"], 2), "end": round(end, 2) if end else None,
                    "artist": artist, "title": title or f"Track {len(out) + 1}"})
    return out


def chapter_parts(info: dict, default_artist: str) -> list[dict]:
    """Chapters as yt-dlp reports them (YouTube chapters or timestamps in the description)."""
    chapters = info.get("chapters") or []
    if len(chapters) < 2:
        return []
    return _finish([{"start": float(c.get("start_time") or 0), "end": c.get("end_time"),
                     "name": c.get("title") or ""} for c in chapters], info.get("duration"), default_artist)


def tracklist_parts(text: str, duration: float | None, default_artist: str) -> list[dict]:
    """A pasted tracklist: one track per line with its start time anywhere in the line, e.g.
    "00:00 Artist - Song", "1. Artist - Song 3:25", "[1:02:10] Song" (the first time in a line counts)."""
    parts = []
    for line in (text or "").splitlines():
        m = TIME_RE.search(line)
        if not m:
            continue
        # the time with the brackets around it ("[07:40]", "(3:25)") goes, the rest is the name
        a, b = m.start(), m.end()
        if a and line[a - 1] in "[(" and b < len(line) and line[b] in "])":
            a, b = a - 1, b + 1
        name = re.sub(r"\s+", " ", line[:a] + " " + line[b:])
        name = re.sub(r"^[\s|·:–—-]+|[\s|·:–—-]+$", "", name)
        parts.append({"start": seconds(m.group(1)), "name": name})
    if duration:
        parts = [p for p in parts if p["start"] < duration]
    return _finish(parts, duration, default_artist)


def clean_range(start, end, duration: float | None) -> tuple[float, float | None] | None:
    """Validated (start, end) in seconds or None when the whole file is meant."""
    try:
        start = max(0.0, float(start or 0))
        end = float(end) if end not in (None, "") else None
    except (TypeError, ValueError):
        return None
    if duration and end is not None and end >= duration - 0.05:
        end = None
    if end is not None and end - start < 0.5:
        return None
    if start < 0.05 and end is None:
        return None
    return start, end


def cut(ffmpeg: str, src: Path, dst: Path, start: float, end: float | None, video: bool = False,
        exact: bool = False) -> None:
    """Copy [start, end) of `src` to `dst`. Audio and fast video cuts keep the original streams."""
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(src)]
    if end is not None:
        cmd += ["-t", f"{end - start:.3f}"]
    if not video:
        cmd += ["-map", "0:a:0", "-c", "copy"]
    elif exact:
        cmd += ["-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
    else:
        cmd += ["-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", "-avoid_negative_ts", "make_zero",
                "-movflags", "+faststart"]
    cmd += ["-map_metadata", "-1", str(dst)]
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or not dst.exists() or dst.stat().st_size == 0:
        raise RuntimeError("ffmpeg: " + (r.stderr.strip().splitlines() or ["cutting failed"])[-1])
