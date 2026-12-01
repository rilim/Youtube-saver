"""Viršelio paruošimas ir žymenų (ID3 / MP4) įrašymas."""
from __future__ import annotations

import base64
import io
from pathlib import Path

from mutagen.id3 import (APIC, COMM, ID3, TALB, TCON, TIT2, TPE1, TPE2, TPOS,
                         TRCK, TYER, ID3NoHeaderError)
from mutagen.mp4 import MP4, MP4Cover
from PIL import Image

from metadata import HTTP


def _to_jpeg(img: Image.Image, square: bool, max_side: int = 1600) -> bytes:
    img = img.convert("RGB")
    if square and abs(img.width - img.height) > 4:  # YouTube 16:9 -> centruotas kvadratas
        s = min(img.size)
        left, top = (img.width - s) // 2, (img.height - s) // 2
        img = img.crop((left, top, left + s, top + s))
    if max(img.size) > max_side:
        img.thumbnail((max_side, max_side), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    return buf.getvalue()


def load_cover(md: dict, square: bool) -> bytes | None:
    """Viršelis iš vartotojo pasirinkto failo (data URL) arba iš nuorodos."""
    try:
        if md.get("cover_data"):
            raw = base64.b64decode(md["cover_data"].split(",", 1)[-1])
            return _to_jpeg(Image.open(io.BytesIO(raw)), square=False)  # savo paveikslėlio nekarpom
        if md.get("cover_url"):
            r = HTTP.get(md["cover_url"], timeout=15)
            r.raise_for_status()
            return _to_jpeg(Image.open(io.BytesIO(r.content)), square=square)
    except Exception:
        return None
    return None


def _num(n, total) -> str:
    n, total = str(n or "").strip(), str(total or "").strip()
    return f"{n}/{total}" if n and total else n


def tag_mp3(path: Path, md: dict, cover: bytes | None, source_url: str):
    try:
        ID3(path).delete(path)  # išvalom ffmpeg įrašytus žymenis
    except ID3NoHeaderError:
        pass
    t = ID3()
    album_artist = md.get("album_artist") or md.get("artist")
    frames = [(TIT2, md.get("title")), (TPE1, md.get("artist")), (TPE2, album_artist),
              (TALB, md.get("album")), (TCON, md.get("genre")), (TYER, md.get("year"))]
    for cls, val in frames:
        if val:
            t.add(cls(encoding=3, text=str(val)))
    if md.get("track"):
        t.add(TRCK(encoding=3, text=_num(md["track"], md.get("track_total"))))
    if md.get("disc"):
        t.add(TPOS(encoding=3, text=_num(md["disc"], md.get("disc_total"))))
    t.add(COMM(encoding=3, lang="eng", desc="", text=source_url))
    if cover:
        t.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=cover))
    t.save(path, v2_version=3)  # ID3v2.3 – geriausias suderinamumas (Windows, automobiliai...)


def tag_mp4(path: Path, md: dict, cover: bytes | None, source_url: str, is_video: bool):
    f = MP4(path)
    if f.tags is None:
        f.add_tags()
    t = f.tags
    mapping = {"\xa9nam": "title", "\xa9ART": "artist", "aART": "album_artist",
               "\xa9alb": "album", "\xa9gen": "genre", "\xa9day": "year"}
    for key, field in mapping.items():
        val = md.get(field) or (md.get("artist") if field == "album_artist" else "")
        if val:
            t[key] = [str(val)]
    for key, (n, tot) in {"trkn": ("track", "track_total"), "disk": ("disc", "disc_total")}.items():
        try:
            if md.get(n):
                t[key] = [(int(md[n]), int(md.get(tot) or 0))]
        except ValueError:
            pass
    t["\xa9cmt"] = [source_url]
    if is_video and md.get("description"):
        t["desc"] = [md["description"][:2000]]
    if cover:
        t["covr"] = [MP4Cover(cover, imageformat=MP4Cover.FORMAT_JPEG)]
    f.save()
