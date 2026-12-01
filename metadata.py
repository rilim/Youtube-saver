"""Metaduomenų paieška: pavadinimo analizė, Apple Music (iTunes) ir Deezer katalogai."""
from __future__ import annotations

import difflib
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor

import requests

HTTP = requests.Session()
HTTP.headers["User-Agent"] = "YTSaver/2.0"

# ------------------------------------------------------ title parsing ------
JUNK_WORDS = (
    r"official|video|audio|lyrics?|lyric video|visuali[sz]er|hd|hq|4k|8k|remaster(ed)?|"
    r"m/?v|clip|videoclip|music video|full album|topic|explicit|color coded|"
    r"premiere|live session|oficialus|vaizdo klipas"
)
COMPILATION_RE = re.compile(r"soundtrack|hits|best of|greatest|collection|compilation|"
                            r"anthology|club|vol\.|volume|essentials|\bnow\b|kollektiv|mix", re.I)
BRACKET_RE = re.compile(r"[\(\[\{【]([^\)\]\}】]*)[\)\]\}】]")


def clean_title(t: str) -> str:
    def repl(m):
        return "" if re.search(JUNK_WORDS, m.group(1), re.I) else m.group(0)

    t = BRACKET_RE.sub(repl, t)
    t = re.sub(r"\s*\|\s*.*$", "", t)  # " | Kanalas" uodegos
    t = re.sub(r"\s+(official\s+)?(music\s+)?video\s*$", "", t, flags=re.I)
    return re.sub(r"\s{2,}", " ", t).strip(" -–—")


def clean_channel(c: str) -> str:
    c = re.sub(r"\s*-\s*Topic$", "", c or "")
    c = re.sub(r"VEVO$", "", c)
    c = re.sub(r"\s*(official|oficialus)$", "", c, flags=re.I)
    return c.strip()


def guess_artist_title(info: dict) -> tuple[str, str]:
    # YouTube Music, Bandcamp, SoundCloud ir pan. dažnai jau turi tikslius duomenis
    artist = info.get("artist") or ", ".join(info.get("artists") or []) or info.get("creator")
    track = info.get("track")
    if artist and track:
        return artist, track
    raw = info.get("title") or ""
    if " | " in raw and not re.search(r" [-–—] ", raw):  # "Atlikėjas | Daina"
        raw = raw.replace(" | ", " - ", 1)
    title = clean_title(raw)
    for sep in (" - ", " – ", " — ", " ~ ", ": "):
        if sep in title:
            a, t = title.split(sep, 1)
            return a.strip(), clean_title(t.strip().strip('"“”'))
    return clean_channel(artist or info.get("uploader") or info.get("channel") or ""), title


# ------------------------------------------------------ catalog search -----
def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]", "", s.lower())


def _sim(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio()


VERSION_IGNORE = re.compile(r"\b(feat|ft|featuring|with|prod|mixed|explicit|remaster(ed)?|\d{4})\b.*", re.I)


def _version(title: str) -> str:
    """Skliaustuose esanti versija, pvz. „Miss Cyanna Deep Remix“, be „feat. …“."""
    parts = [VERSION_IGNORE.sub("", p).strip() for p in re.findall(r"[\(\[]([^\)\]]*)[\)\]]", title or "")]
    return _norm(" ".join(p for p in parts if p))


def _score(c: dict, artist: str, title: str) -> float:
    s = ((_sim(c["artist"], artist) if artist else 0.5) * 0.45
         + (_sim(c["title"], title) if title else 0.5) * 0.55)
    if title:
        v1, v2 = _version(title), _version(c["title"])
        if (v1 or v2) and _sim(v1, v2) < 0.6:  # kitas remiksas / versija
            s -= 0.25
    return round(max(s, 0), 3)


def itunes_search(term: str, limit: int = 8) -> list[dict]:
    try:
        r = HTTP.get("https://itunes.apple.com/search",
                     params={"term": term, "entity": "song", "limit": limit, "media": "music"},
                     timeout=10)
        results = r.json().get("results", [])
    except Exception:
        return []
    out = []
    for it in results:
        art = it.get("artworkUrl100", "")
        out.append({
            "source": "Apple Music",
            "title": it.get("trackName", ""),
            "artist": it.get("artistName", ""),
            "album": it.get("collectionName", ""),
            "album_artist": it.get("collectionArtistName") or it.get("artistName", ""),
            "genre": it.get("primaryGenreName", ""),
            "year": (it.get("releaseDate") or "")[:4],
            "track": it.get("trackNumber") or "",
            "track_total": it.get("trackCount") or "",
            "disc": it.get("discNumber") or "",
            "disc_total": it.get("discCount") or "",
            "cover_url": art.replace("100x100bb", "1400x1400bb") if art else "",
            "cover_thumb": art,
            "duration": round((it.get("trackTimeMillis") or 0) / 1000),
        })
    return out


def _deezer_details(t: dict) -> dict:
    alb = t.get("album") or {}
    c = {
        "source": "Deezer",
        "title": t.get("title", ""),
        "artist": (t.get("artist") or {}).get("name", ""),
        "album": alb.get("title", ""),
        "album_artist": "", "genre": "", "year": "",
        "track": "", "track_total": "", "disc": "", "disc_total": "",
        "cover_url": alb.get("cover_xl", ""),
        "cover_thumb": alb.get("cover_small") or alb.get("cover", ""),
        "duration": t.get("duration") or 0,
    }
    try:
        tr = HTTP.get(f"https://api.deezer.com/track/{t['id']}", timeout=8).json()
        contrib = [x.get("name") for x in tr.get("contributors") or [] if x.get("name")]
        if len(contrib) > 1:
            c["artist"] = ", ".join(dict.fromkeys(contrib))
        c["track"] = tr.get("track_position") or ""
        c["disc"] = tr.get("disk_number") or ""
        c["year"] = (tr.get("release_date") or "")[:4]
        if alb.get("id"):
            al = HTTP.get(f"https://api.deezer.com/album/{alb['id']}", timeout=8).json()
            c["genre"] = "; ".join(g["name"] for g in (al.get("genres") or {}).get("data", []))
            c["album_artist"] = (al.get("artist") or {}).get("name", "")
            c["track_total"] = al.get("nb_tracks") or ""
            c["year"] = (al.get("release_date") or "")[:4] or c["year"]
    except Exception:
        pass
    c["album_artist"] = c["album_artist"] or c["artist"]
    return c


def deezer_search(term: str, artist: str, title: str, detailed: int = 4) -> list[dict]:
    try:
        data = HTTP.get("https://api.deezer.com/search", params={"q": term, "limit": 10},
                        timeout=10).json().get("data", [])
    except Exception:
        return []
    quick = [{"t": t, "s": _score({"artist": (t.get("artist") or {}).get("name", ""),
                                   "title": t.get("title", "")}, artist, title)} for t in data]
    quick.sort(key=lambda x: x["s"], reverse=True)
    with ThreadPoolExecutor(4) as ex:
        return list(ex.map(_deezer_details, [q["t"] for q in quick[:detailed]]))


def search_all(term: str, artist: str = "", title: str = "") -> list[dict]:
    """Ieško abiejuose kataloguose lygiagrečiai, grąžina sąrašą surikiuotą pagal atitikimą."""
    def both(q):
        with ThreadPoolExecutor(2) as ex:
            f1 = ex.submit(itunes_search, q)
            f2 = ex.submit(deezer_search, q, artist, title)
            return f1.result() + f2.result()

    cands = both(term)
    simple = re.sub(r"\s{2,}", " ", BRACKET_RE.sub("", term)).strip()
    if len(cands) < 3 and simple != term:  # pvz. neoficialus remiksas -> ieškom originalo
        cands += both(simple)
    for c in cands:
        c["score"] = _score(c, artist, title)
        # tarp vienodų – pirmenybė originaliam albumui, o ne rinkiniui ar vėlesniam leidimui
        c["_rank"] = (round(c["score"], 2), -bool(COMPILATION_RE.search(c["album"] or "")),
                      -int(c["year"] or 9999))
    cands.sort(key=lambda c: c.pop("_rank"), reverse=True)
    best = cands[0] if cands else None
    # trūkstamus geriausio atitikmens laukus papildom iš kito šaltinio (ta pati daina)
    if best:
        for c in cands[1:]:
            if c["source"] != best["source"] and _sim(c["title"], best["title"]) > 0.85 \
                    and _sim(c["artist"], best["artist"]) > 0.7:
                for k in ("genre", "album_artist", "year", "track", "track_total", "disc", "disc_total"):
                    if not best.get(k) and c.get(k):
                        best[k] = c[k]
                break
    return cands
