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
    r"premiere|live session|oficialus|vaizdo klipas|\bfull\b"
)
COMPILATION_RE = re.compile(r"soundtrack|hits|best of|greatest|collection|compilation|"
                            r"anthology|club|vol\.|volume|essentials|\bnow\b|kollektiv|mix|workout|fitness|\bbpm\b|"
                            r"running|karaoke|tribute|party|in the style of", re.I)
BRACKET_RE = re.compile(r"[\(\[\{【]([^\)\]\}】]*)[\)\]\}】]")


QUOTED_RE = re.compile(r"^(.+?)\s+['\"“‘„](.+?)['\"”’“]\s*(.*)$")
# a remix named without brackets at the end of a title: "Levels Skrillex Remix"
TRAILING_REMIX_RE = re.compile(r"((?:\S+\s+){0,2}\S+\s+(?:re-?mix|rmx|bootleg|rework|flip|edit))\s*$", re.I)


def clean_title(t: str) -> str:
    def repl(m):
        return "" if re.search(JUNK_WORDS, m.group(1), re.I) else m.group(0)

    t = re.sub(r"\[([^\[\]()]*)\)", r"[\1]", t)  # mismatched "[DJ Vegas Remix)" -> "[DJ Vegas Remix]"
    t = re.sub(r"\(([^\[\]()]*)\]", r"(\1)", t)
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
    m = QUOTED_RE.match(title)  # Avicii 'Levels' Skrillex Remix
    if m:
        return m.group(1).strip(), clean_title(f"{m.group(2)} {m.group(3)}".strip())
    return clean_channel(artist or info.get("uploader") or info.get("channel") or ""), title


# ------------------------------------------------------ catalog search -----
def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]", "", s.lower())


def _sim(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio()


VERSION_IGNORE = re.compile(r"\b(feat|ft|featuring|with|prod|mixed|explicit|remaster(ed)?|\d{4})\b.*", re.I)


# words that mark a different recording of the same song (remix, live, acoustic …)
VERSION_WORDS = re.compile(
    r"\b(re-?mix|rmx|mix|edit|version|rework|re-?work|bootleg|flip|live|acoustic|unplugged|instrumental|"
    r"extended|vip|cover|sped[ -]?up|slowed|reverb|nightcore|dub|mash-?up|demo|karaoke|a ?cappella|session)\b", re.I)
# versions made by someone else, usually named after them ("DJ Vegas Remix")
REMIX_WORDS = re.compile(r"\b(re-?mix|rmx|mix|edit|rework|re-?work|bootleg|flip|vip|dub|mash-?up)\b", re.I)
# versions that are the "normal" song – treated the same as no version at all
NEUTRAL_VERSION = re.compile(
    r"^(radio|single|album|original|main|clean|dirty|explicit|short|full)( (edit|version|mix|cut))?$")


def _version_parts(title: str) -> list[str]:
    """Version texts of a title: bracketed parts and trailing " - … Remix" parts that contain a
    version word. Plain words in brackets – e.g. "(Will Come Alive)" – are part of the song name."""
    title = title or ""
    parts = re.findall(r"[\(\[]([^\)\]]*)[\)\]]", title)
    parts += [p for p in re.split(r"\s[-–—]\s", BRACKET_RE.sub("", title))[1:]]
    if not any(VERSION_WORDS.search(p) for p in parts):
        m = TRAILING_REMIX_RE.search(BRACKET_RE.sub("", title).strip())
        if m:
            parts.append(m.group(1))
    out = []
    for p in parts:
        p = VERSION_IGNORE.sub("", p).strip()
        if p and VERSION_WORDS.search(p):
            out.append(p)
    return out


def _version(title: str) -> str:
    """Normalized version of a title, e.g. "dj vegas remix"; "" for the normal song."""
    v = _norm(" ".join(_version_parts(title))).strip()
    return "" if NEUTRAL_VERSION.match(v) else v


def song_name(title: str) -> str:
    """Title without its version parts: "Dreams (Will Come Alive) [Radio Version]" -> "Dreams (Will Come Alive)"."""
    parts = _version_parts(title)
    t = re.sub(r"[\(\[]([^\)\]]*)[\)\]]", lambda m: "" if VERSION_IGNORE.sub("", m.group(1)).strip() in parts
               else m.group(0), title or "")
    t = re.split(r"\s[-–—]\s", t)[0] if any(p in t for p in parts) else t
    return re.sub(r"\s{2,}", " ", t).strip(" -–—")


def adopt_spelling(title: str, catalog_title: str) -> str:
    """Use the catalog's capitalization of the song name, keep the source's version:
    "Dreams (Will come alive) [DJ Vegas Remix]" + "Dreams (Will Come Alive) [Radio Version]"
    -> "Dreams (Will Come Alive) [DJ Vegas Remix]"."""
    mine, theirs = song_name(title), song_name(catalog_title)
    if mine and _norm(mine) == _norm(theirs) and mine in title:
        return title.replace(mine, theirs, 1)
    return title


def remixer_query(title: str) -> str:
    """For "Dreams (Will Come Alive) [DJ Vegas Remix]" -> "Dreams (Will Come Alive) DJ Vegas"."""
    parts = [p for p in _version_parts(title) if REMIX_WORDS.search(p) and p in title]
    names = [VERSION_WORDS.sub("", p).strip(" -&,") for p in parts]
    names = [n for n in names if len(n) > 1 and not NEUTRAL_VERSION.match(_norm(n))]
    if not names:
        return ""
    base = title
    for p in parts:
        base = base.replace(p, "")
    base = re.sub(r"[\(\[]\s*[\)\]]|\s[-–—]\s*$", "", base)
    return re.sub(r"\s{2,}", " ", f"{base} {' '.join(names)}").strip()


def _version_key(v: str) -> str:
    """What distinguishes a version: the remixer's name if there is one ("dj vegas" vs "klaas"),
    otherwise the version words themselves ("acoustic", "extended mix")."""
    name = re.sub(r"\s{2,}", " ", VERSION_WORDS.sub("", v)).strip()
    return name or v


def _score(c: dict, artist: str, title: str) -> float:
    """0…1 how well a catalog entry matches. Sets c["other_version"] when it is a different
    recording (remix/live/… vs. the normal song, or two different remixes)."""
    s = ((_sim(c["artist"], artist) if artist else 0.5) * 0.45
         + (_sim(c["title"], title) if title else 0.5) * 0.55)
    c["other_version"] = False
    if title:
        v1, v2 = _version(title), _version(c["title"])
        if (v1 or v2) and _sim(_version_key(v1), _version_key(v2)) < 0.6:  # a different remix / version
            c["other_version"] = True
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
    rq = remixer_query(title)
    if rq:  # the remix may be listed under the remixer's name
        cands += both(rq)
    simple = re.sub(r"\s{2,}", " ", BRACKET_RE.sub("", term)).strip()
    if len(cands) < 3 and simple != term:  # pvz. neoficialus remiksas -> ieškom originalo
        cands += both(simple)
    seen, unique = set(), []
    for c in cands:
        key = (c["source"], _norm(c["title"]), _norm(c["artist"]), _norm(c["album"] or ""))
        if key not in seen:
            seen.add(key)
            unique.append(c)
    cands = unique
    for c in cands:
        c["score"] = _score(c, artist, title)
        # tarp vienodų – pirmenybė originaliam albumui, o ne rinkiniui ar vėlesniam leidimui
        # and to the single/EP named after the song
        c["_rank"] = (round(c["score"], 2), -bool(COMPILATION_RE.search(c["album"] or "")),
                      _norm(song_name(c["title"])) in _norm(c["album"] or ""), -int(c["year"] or 9999))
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
