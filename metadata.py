"""Metaduomenų paieška: pavadinimo analizė, Apple Music (iTunes) ir Deezer katalogai,
MusicBrainz ir Discogs, kai tikslaus atitikmens nėra."""
from __future__ import annotations

import difflib
import re
import threading
import time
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


def guess_artist_title_ex(info: dict) -> tuple[str, str, str]:
    """(artist, title, how): how is "pipe" / "dash" when the title was split in two – then the two
    halves may also be the other way round ("Daina | Atlikėjas"), "" otherwise."""
    # YouTube Music, Bandcamp, SoundCloud ir pan. dažnai jau turi tikslius duomenis
    artist = info.get("artist") or ", ".join(info.get("artists") or []) or info.get("creator")
    track = info.get("track")
    if artist and track:
        return artist, track, ""
    raw = info.get("title") or ""
    how = "dash"
    if " | " in raw and not re.search(r" [-–—] ", raw):  # "Atlikėjas | Daina" or "Daina | Atlikėjas"
        raw, how = raw.replace(" | ", " - ", 1), "pipe"
    title = clean_title(raw)
    for sep in (" - ", " – ", " — ", " ~ ", ": "):
        if sep in title:
            a, t = title.split(sep, 1)
            return a.strip(), clean_title(t.strip().strip('"“”')), how
    m = QUOTED_RE.match(title)  # Avicii 'Levels' Skrillex Remix
    if m:
        return m.group(1).strip(), clean_title(f"{m.group(2)} {m.group(3)}".strip()), ""
    return clean_channel(artist or info.get("uploader") or info.get("channel") or ""), title, ""


def guess_artist_title(info: dict) -> tuple[str, str]:
    artist, title, _how = guess_artist_title_ex(info)
    return artist, title


def channel_says_swapped(info: dict, artist: str, title: str) -> bool:
    """The uploader's channel is often the artist: "LAISVĖ | Andrius Mamontovas" on the channel
    "Andrius Mamontovas" means the halves are song | artist."""
    ch = clean_channel(info.get("channel") or info.get("uploader") or "")
    return bool(ch) and _sim(ch, title) >= 0.75 and _sim(ch, title) > _sim(ch, artist) + 0.2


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


FEAT_RE = re.compile(r"[\(\[]\s*(feat|ft|featuring|with|prod)\b[^\)\]]*[\)\]]|\s(feat\.?|ft\.?|featuring)\s.*$", re.I)


def _core(title: str, brackets: bool) -> str:
    t = FEAT_RE.sub("", song_name(title or ""))
    if not brackets:
        t = BRACKET_RE.sub("", t)
    return re.sub(r"\s{2,}", " ", _norm(t)).strip()


def same_song(candidate_title: str, title: str) -> bool:
    """Same song name, any version: "Levitating" = "Levitating (feat. DaBaby) [Remix]",
    "Dreams" = "Dreams (Will Come Alive)", but "Laisvė" != "Laisvė Tavyje"."""
    mine = {x for x in (_core(title, True), _core(title, False)) if x}
    theirs = {x for x in (_core(candidate_title, True), _core(candidate_title, False)) if x}
    if not mine or not theirs:
        return True
    return any(a == b or _sim(a, b) >= 0.9 for a in mine for b in theirs)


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
        if not same_song(c["title"], title):  # a different song of the same artist
            s -= 0.3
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


# ------------------------------------------------- MusicBrainz / Discogs -----
# Community databases: used only when Apple Music and Deezer have no exact match – they often list
# DJ remixes, small-label and old releases that the commercial catalogs lack.
MB_UA = "YTSaver/2.0 ( https://github.com/rilim/Youtube-saver )"  # MusicBrainz asks apps to identify themselves
DISCOGS_TOKEN = ""  # personal access token from Settings (Discogs search needs one)
DISCOGS_ERROR = ""
_MB_LOCK = threading.Lock()
_MB_LAST = [0.0]


def _mb_get(path: str, **params) -> dict:
    with _MB_LOCK:  # MusicBrainz allows 1 request per second
        wait = 1.05 - (time.monotonic() - _MB_LAST[0])
        if wait > 0:
            time.sleep(wait)
        _MB_LAST[0] = time.monotonic()
    r = HTTP.get(f"https://musicbrainz.org/ws/2/{path}", params={**params, "fmt": "json"},
                 headers={"User-Agent": MB_UA}, timeout=10)
    r.raise_for_status()
    return r.json()


def _lucene(s: str) -> str:
    """Plain words for a MusicBrainz query (no Lucene operators or special characters)."""
    return re.sub(r"\s{2,}", " ", re.sub(r"[^\w\s]", " ", s or "")).strip().lower()


def _credit(credits: list) -> str:
    return "".join(a.get("name", "") + a.get("joinphrase", "") for a in credits or []).strip()


def _mb_release_key(rel: dict):
    rg = rel.get("release-group") or {}
    date = (rel.get("date") or "")[:4]
    return (rel.get("status") == "Official", not rg.get("secondary-types"),
            not COMPILATION_RE.search(rel.get("title") or ""), -int(date) if date.isdigit() else -9999)


def _caa_cover(c: dict) -> None:
    """Cover Art Archive: the release's front cover, else its release group's (if there is one)."""
    for kind, mbid in (("release", c.get("_rel")), ("release-group", c.get("_rg"))):
        if not mbid:
            continue
        try:
            r = HTTP.head(f"https://coverartarchive.org/{kind}/{mbid}/front-250", timeout=6, allow_redirects=False)
        except Exception:  # noqa: BLE001
            continue
        if r.status_code in (301, 302, 303, 307, 308):
            c["cover_url"] = f"https://coverartarchive.org/{kind}/{mbid}/front"
            c["cover_thumb"] = f"https://coverartarchive.org/{kind}/{mbid}/front-250"
            return


def musicbrainz_search(term: str, artist: str, title: str) -> list[dict]:
    if artist and title:
        q = f"recording:({_lucene(title)}) AND artist:({_lucene(artist)})"
    else:
        q = _lucene(term)
    if not q:
        return []
    try:
        recs = _mb_get("recording", query=q, limit=10).get("recordings", [])
    except Exception:  # noqa: BLE001
        return []
    out = []
    for rec in recs:
        if int(rec.get("score") or 0) < 60:
            continue
        art = _credit(rec.get("artist-credit"))
        rels = rec.get("releases") or []
        rel = max(rels, key=_mb_release_key) if rels else {}
        media_list = rel.get("media") or [{}]
        media = media_list[0]
        track = re.sub(r"\D", "", str(((media.get("track") or [{}])[0]).get("number") or ""))
        tags = sorted(rec.get("tags") or [], key=lambda t: -int(t.get("count") or 0))
        out.append({
            "source": "MusicBrainz",
            "title": rec.get("title", ""),
            "artist": art,
            "album": rel.get("title", ""),
            "album_artist": _credit(rel.get("artist-credit")) or art,
            "genre": "; ".join(t["name"].title() for t in tags[:2] if t.get("name")),
            "year": (rec.get("first-release-date") or rel.get("date") or "")[:4],
            "track": track, "track_total": media.get("track-count") or "",
            "disc": (media.get("position") or "") if len(media_list) > 1 else "",
            "disc_total": "",
            "cover_url": "", "cover_thumb": "",
            "duration": round((rec.get("length") or 0) / 1000),
            "mbid": rec.get("id", ""),
            "_rel": rel.get("id", ""), "_rg": (rel.get("release-group") or {}).get("id", ""),
        })
    with ThreadPoolExecutor(5) as ex:  # covers live on another server (no 1 request/s limit)
        list(ex.map(_caa_cover, out[:6]))
    for c in out:
        c.pop("_rel", None)
        c.pop("_rg", None)
    return out


def musicbrainz_genre(c: dict) -> None:
    """Fill the genre of a MusicBrainz match: the recording's genres, else its artist's."""
    try:
        rec = _mb_get(f"recording/{c['mbid']}", inc="genres+artists")
        genres = rec.get("genres") or []
        if not genres and rec.get("artist-credit"):
            aid = (rec["artist-credit"][0].get("artist") or {}).get("id")
            if aid:
                genres = _mb_get(f"artist/{aid}", inc="genres").get("genres") or []
        genres.sort(key=lambda g: -int(g.get("count") or 0))
        if genres:
            c["genre"] = "; ".join(g["name"].title() for g in genres[:2])
    except Exception:  # noqa: BLE001
        pass


def _discogs_name(artists: list) -> str:
    """Discogs artist credits: drop the "(2)" disambiguation, keep "&", "feat." joins."""
    out = ""
    for a in artists or []:
        out += re.sub(r"\s\(\d+\)$", "", a.get("anv") or a.get("name") or "")
        join = (a.get("join") or "").strip()
        out += ", " if join == "," else f" {join} " if join else ", "
    return re.sub(r"\s{2,}", " ", out).strip(" ,")


def _discogs_get(url: str, **params):
    return HTTP.get(url, params=params, timeout=10,
                    headers={"Authorization": f"Discogs token={DISCOGS_TOKEN}", "User-Agent": MB_UA})


def _discogs_release(res: dict, artist: str, title: str) -> dict | None:
    try:
        rel = _discogs_get(f"https://api.discogs.com/releases/{res['id']}").json()
    except Exception:  # noqa: BLE001
        return None
    rel_artist = _discogs_name(rel.get("artists"))
    tracks = [t for t in rel.get("tracklist") or [] if (t.get("type_") or "track") == "track"]
    if not tracks:
        return None
    # the release has many tracks – take the one that is our song
    scored = [(_score({"artist": _discogs_name(t.get("artists")) or rel_artist, "title": t.get("title", "")},
                      artist, title), i, t) for i, t in enumerate(tracks)]
    _s, idx, tr = max(scored, key=lambda x: x[0])
    m = re.match(r"^(?:CD)?(\d+)[-.](\d+)$", tr.get("position") or "", re.I)  # "2-05" = disc 2, track 5
    disc, track = (m.group(1), m.group(2).lstrip("0")) if m else ("", str(idx + 1))
    dur = re.match(r"^(\d+):(\d\d)$", tr.get("duration") or "")
    imgs = rel.get("images") or []
    img = next((i for i in imgs if i.get("type") == "primary"), imgs[0] if imgs else {})
    styles, genres = rel.get("styles") or [], rel.get("genres") or []
    year = rel.get("year") or 0
    return {
        "source": "Discogs",
        "title": tr.get("title", ""),
        "artist": _discogs_name(tr.get("artists")) or rel_artist,
        "album": rel.get("title", ""),
        "album_artist": rel_artist,
        "genre": "; ".join((styles or genres)[:2]),
        "year": str(year) if year else (rel.get("released") or "")[:4],
        "track": track, "track_total": len(tracks), "disc": disc, "disc_total": "",
        "cover_url": img.get("uri") or res.get("cover_image", ""),
        "cover_thumb": img.get("uri150") or res.get("thumb", ""),
        "duration": int(dur.group(1)) * 60 + int(dur.group(2)) if dur else 0,
    }


def discogs_search(term: str, artist: str, title: str) -> list[dict]:
    global DISCOGS_ERROR
    if not DISCOGS_TOKEN:
        return []
    params = {"type": "release", "per_page": 8}
    if artist and title:
        params.update(artist=artist, track=_lucene(song_name(title)) or title)
    else:
        params["q"] = term
    try:
        r = _discogs_get("https://api.discogs.com/database/search", **params)
        if r.status_code == 401:
            DISCOGS_ERROR = "token"
            return []
        r.raise_for_status()
        results = r.json().get("results", [])
        DISCOGS_ERROR = ""
    except Exception:  # noqa: BLE001
        return []
    with ThreadPoolExecutor(3) as ex:
        return [c for c in ex.map(lambda x: _discogs_release(x, artist, title), results[:3]) if c]


# ------------------------------------------------------------- combined -----
def _catalogs(term: str, artist: str, title: str) -> list[dict]:
    """Apple Music + Deezer, with the remixer's name and the plain song as extra queries."""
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
    return cands


def _rank(cands: list[dict], artist: str, title: str) -> list[dict]:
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
                    and _sim(c["artist"], best["artist"]) > 0.7 and not c.get("other_version"):
                for k in ("genre", "album_artist", "year", "track", "track_total", "disc", "disc_total"):
                    if not best.get(k) and c.get(k):
                        best[k] = c[k]
                break
    return cands


def is_exact(cands: list[dict]) -> bool:
    return bool(cands and cands[0]["score"] >= 0.7 and not cands[0].get("other_version"))


def _top(cands: list[dict], artist: str, title: str) -> float:
    return max((_score(dict(c), artist, title) for c in cands), default=0.0)


def find(term: str, artist: str = "", title: str = "", swappable: str = "", prefer_swap: bool = False) -> dict:
    """Search all sources. swappable ("pipe"/"dash"): the title was split in two halves that may be
    "song | artist" instead of "artist | song" – the order that matches the catalogs better wins.
    Returns {"candidates", "artist", "title", "swapped"}."""
    cands = _catalogs(term, artist, title)
    swapped = False
    if swappable and artist and title:
        n, s = _top(cands, artist, title), _top(cands, title, artist)
        if swappable == "pipe" or prefer_swap or n < 0.7:
            swapped = s > n + 0.05 or (prefer_swap and s >= n - 0.05)
    if swapped:
        artist, title = title, artist
    ranked = _rank(cands, artist, title)
    if not is_exact(ranked):  # not in Apple Music / Deezer: ask the community databases
        with ThreadPoolExecutor(2) as ex:
            f1 = ex.submit(musicbrainz_search, term, artist, title)
            f2 = ex.submit(discogs_search, term, artist, title)
            # one song sits on many compilations there – keep only the best few of each source
            extra = sorted(f1.result(), key=lambda c: -_score(dict(c), artist, title))[:4] + f2.result()
        if extra:
            ranked = _rank(cands + extra, artist, title)
            best = ranked[0]
            if best["source"] == "MusicBrainz" and best.get("mbid") and not best.get("genre"):
                musicbrainz_genre(best)
    return {"candidates": ranked, "artist": artist, "title": title, "swapped": swapped}


def search_all(term: str, artist: str = "", title: str = "") -> list[dict]:
    """Ieško visuose kataloguose, grąžina sąrašą surikiuotą pagal atitikimą."""
    return find(term, artist, title)["candidates"]
