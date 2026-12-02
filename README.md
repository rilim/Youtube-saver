<p align="center"><img src="static/icon-128.png" width="96" alt="YT Saver"></p>

<h1 align="center">YT Saver</h1>

<p align="center">
Save audio and video from YouTube and ~1800 other sites — <b>MP3 320 kbps</b>, <b>M4A</b> or <b>MP4</b> —
with album, artists, genre, year, track number and cover art filled in automatically.<br>
A portable desktop app for Windows 10/11 — nothing to install, everything included. Interface in English and Lithuanian.
</p>

<p align="center"><a href="#-lietuviškai">🇱🇹 Lietuviškai žemiau</a></p>

---

## Features

- **Audio:** MP3 320 kbps or M4A (original quality, no re-encoding).
- **Video:** MP4 up to 4K, optional H.264 "plays everywhere" mode.
- **Automatic metadata** from the **Apple Music** and **Deezer** catalogs: title, artists, album artist, album,
  genre, year, track/disc numbers and high-resolution cover art (up to 1400×1400). The source link goes into the comment field.
- Without an exact match there, the community databases **MusicBrainz** and **Discogs** are searched too: they often list
  DJ remixes, small-label and old releases. Discogs needs a free personal token (⚙ Settings → *Metadata sources*).
- Recognises both "Artist | Song" and "Song | Artist" titles.
- Pick a different match from the list, search manually, or edit any field yourself.
- **Your own cover art:** choose an image file, drag & drop it, or paste with Ctrl+V.
- **Choose the save folder** (remembered separately for audio and video), then "Open folder" when done.
- **Trim:** keep only a part (e.g. skip a long intro). Audio is cut without re-encoding.
- **Split a long mix into tracks** by its chapters or a pasted tracklist (`00:00 Artist - Song`): one tagged file per track.
- **Send from the browser:** a "⬇ YT Saver" bookmark opens the video you are watching in the app (`ytsaver://` link).
- Works with YouTube, SoundCloud, Bandcamp, Facebook, Instagram, TikTok, X, Mixcloud, Dailymotion and
  [many more](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md) thanks to [yt-dlp](https://github.com/yt-dlp/yt-dlp).
- **Its own window**, with no browser and no console window. Starting it again just brings the open window to the front.
- **Portable:** one folder, nothing to install, no administrator rights. Python, ffmpeg and Deno are included.
- **Keeps itself working:** the download engine (yt-dlp) is checked once a day and can be updated with one click.
  A banner tells you when a new YT Saver version is out.
- Works behind corporate networks with TLS inspection (uses the Windows certificate store).
- Everything runs on your computer. Nothing is uploaded anywhere.

## Download and start

1. Download **`YT-Saver-vX.Y.Z-portable-win64.zip`** from [Releases](https://github.com/rilim/Youtube-saver/releases/latest).
2. **Extract it first:** right-click the zip → **Extract All…** → choose a permanent folder, e.g. `Documents\YT Saver`.
   Do not start the app from inside the zip.
3. Open the folder and double-click **`YT Saver.exe`**.
4. On the first start the app offers to create shortcuts on the **Desktop** and in the **Start menu**.

> **"Windows protected your PC"** (SmartScreen): click **More info → Run anyway**. The app is not code-signed.
> It needs no administrator rights and installs nothing.
> The window uses Microsoft Edge WebView2, which is part of Windows 10/11. If it is missing, the app opens in your browser instead.

## Usage

1. Paste a link — the lookup starts automatically.
2. **Audio** tab: check the suggested metadata, pick another match or edit fields; change the cover if you like.
3. **Video** tab: choose the quality.
4. Optional – **✂ Cut**: *Trim* (From / To) or *Split into tracks* (chapters or a pasted tracklist; each track
   becomes a separate file in a folder named after the album).
5. Choose **Save to** folder → **Convert and save** → **Open folder**.

**Send from the browser:** in **⚙ Settings → Send from the browser** click **Enable**, then **Copy bookmark code**.
In your browser, bookmark any page (Ctrl+D), edit that bookmark and paste the code as its address (URL); name it
"⬇ YT Saver". On a video page click that bookmark; the first time the browser asks whether to open YT Saver.

**Sites that require sign-in** (e.g. Vimeo, private posts): in **⚙ Settings** pick the browser you are signed in with.
Firefox works best; Chrome/Edge must be closed while downloading.

## Updating

- **Download engine (yt-dlp)** is the part that talks to the websites. The app checks for a new version once a day
  and downloads it in the background; click **Restart** in the banner to start using it. To check right away:
  **⚙ Settings → Update now**. If an update ever fails to load, the bundled version is used.
- **YT Saver itself:** when a new version is out, a banner appears. Click **Update**: the app downloads the new
  version, checks its checksum, replaces its files and restarts. Your settings are kept. If the files cannot be
  replaced, the previous version keeps working. (You can still update by hand: close the app and extract the new zip
  over the old folder.)

## Where are my files?

| What | Where |
|---|---|
| The app | the folder you extracted (`YT Saver.exe`, `bin\`, `_internal\`) |
| Settings and yt-dlp updates | `%APPDATA%\YT Saver` (⚙ Settings → *Settings folder*) |
| Temporary downloads and log | `%LOCALAPPDATA%\YT Saver` |

To remove the app: **⚙ Settings → Remove shortcuts**, then delete its folder and (optionally) the two folders above.
Windows does not remove the shortcuts on its own when the folder is deleted.

## Good to know

- YouTube stores audio at ~128–160 kbps (AAC/Opus). MP3 320 kbps guarantees no further loss and plays everywhere,
  but it cannot add quality that is not in the source. For a bit-exact copy choose **M4A**.
- Temporary files exist only while downloading. They are removed right after the file is saved,
  and again at every start in case the app was closed mid-download.
- Playlists are not supported yet — paste a link to a single video/track.

## Troubleshooting

| Problem | Fix |
|---|---|
| A site worked before but fails now | ⚙ Settings → **Update now**, then **Restart** |
| "Sign in to confirm you're not a bot" / "logged-in" errors | ⚙ Settings → choose your browser |
| Red banner "started directly from the zip file" | Close the app, *Extract All…* the zip, start `YT Saver.exe` from the extracted folder |
| SmartScreen or antivirus blocks `YT Saver.exe` | *More info → Run anyway*. On a work computer, IT may need to allow it |
| `CERTIFICATE_VERIFY_FAILED` | Already handled via the Windows certificate store; make sure your company's root certificate is installed in Windows |
| Anything else | Look at the log: `%LOCALAPPDATA%\YT Saver\log.txt` |

## For developers

Run from source (Python 3.11+):

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

Add `--browser` to use the default browser instead of the app window.

Build the portable zip into `dist\` (downloads Deno; takes ffmpeg from `static-ffmpeg`):

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.venv\Scripts\python.exe build.py
```

| File | Purpose |
|---|---|
| `app.py` | local server (Flask): download (yt-dlp), convert (ffmpeg), save; start-up |
| `desktop.py` | app window (pywebview / WebView2), single instance, folder dialog |
| `ytdlp_update.py` | yt-dlp self-update from PyPI into `%APPDATA%` |
| `updates.py` | new-release check (GitHub), Desktop / Start menu shortcuts |
| `paths.py` | where files live (app folder, `%APPDATA%`, `%LOCALAPPDATA%`) |
| `metadata.py` | title parsing, Apple Music + Deezer search, MusicBrainz + Discogs fallback |
| `selfupdate.py` | one-click app update (download, verify, swap files, restart) |
| `tagging.py` | ID3v2.3 / MP4 tags and cover art |
| `netfix.py` | combines certifi + Windows certificate store |
| `static/` | user interface, translations, icon |
| `build.py`, `packaging/` | portable build (PyInstaller) and the files added to the zip |

## Legal

This tool is meant for content you have the right to download — your own uploads, Creative Commons / public-domain
material, or personal copies where your local law allows it. Many sites' Terms of Service (including YouTube's)
prohibit downloading without permission. You are responsible for how you use it.

Released under the [MIT License](LICENSE). The portable build bundles third-party components under their own licenses;
see `THIRD-PARTY-NOTICES.txt` in the zip.

---

## 🇱🇹 Lietuviškai

**YT Saver** – programa Windows 10/11 kompiuteriui, kuri iš YouTube ir ~1800 kitų svetainių išsaugo **MP3 320 kbps**,
**M4A** arba **MP4** ir automatiškai užpildo metaduomenis: albumą, atlikėjus, žanrą, metus, takelio numerį, viršelį.
Nieko diegti nereikia: viskas viename aplanke.

### Atsisiuntimas ir paleidimas

1. Atsisiųskite **`YT-Saver-vX.Y.Z-portable-win64.zip`** iš [Releases](https://github.com/rilim/Youtube-saver/releases/latest).
2. **Pirmiausia išskleiskite:** dešiniu pelės mygtuku spustelėkite zip → **Išskleisti viską…** (*Extract All…*) →
   pasirinkite nuolatinį aplanką, pvz. `Dokumentai\YT Saver`. Nepaleiskite programos iš zip vidaus.
3. Atidarykite aplanką ir dukart spustelėkite **`YT Saver.exe`**.
4. Pirmą kartą programa pasiūlys sukurti nuorodas **darbalaukyje** ir **Start meniu**.

> **„Windows apsaugojo jūsų kompiuterį“** (SmartScreen): spauskite **Daugiau informacijos → Vis tiek paleisti**.
> Programa nepasirašyta skaitmeniniu parašu. Administratoriaus teisių nereikia, niekas nediegiama.
> Viskas jau viduje (Python, ffmpeg, Deno), todėl nieko papildomai siųstis nereikia.

### Naudojimas

1. Įklijuokite nuorodą – paieška prasideda automatiškai.
2. **Audio:** patikrinkite metaduomenis, pasirinkite kitą atitikmenį arba pataisykite ranka. Viršelį galite pakeisti
   („Pasirinkti paveikslėlį…“, nutempti failą arba Ctrl+V).
3. **Video:** pasirinkite kokybę.
4. Jei reikia – **✂ Iškirpimas**: *Iškirpti dalį* (Nuo / Iki) arba *Skaidyti į takelius* (pagal skyrius arba
   įklijuotą takelių sąrašą `00:00 Atlikėjas - Daina`; kiekvienas takelis – atskiras failas aplanke albumo vardu).
5. **Išsaugoti į** → **Konvertuoti ir išsaugoti** → **Atidaryti aplanką**.

**Siuntimas iš naršyklės:** ⚙ Nustatymuose → *Siųsti iš naršyklės* spauskite **Įjungti**, tada **Kopijuoti žymės kodą**.
Naršyklėje pažymėkite bet kurį puslapį (Ctrl+D), redaguokite šią žymę ir į jos adreso (URL) lauką įklijuokite kodą;
pavadinkite „⬇ YT Saver“. Vaizdo įrašo puslapyje spustelėkite šią žymę – pirmą kartą naršyklė paklaus, ar leisti atidaryti YT Saver.

Paleidus programą dar kartą, kai ji jau veikia, tiesiog parodomas jau atidarytas langas.
Svetainėms, kurioms reikia prisijungimo (pvz. Vimeo), ⚙ Nustatymuose pasirinkite naršyklę, kurioje esate prisijungę.

### Atnaujinimai

- **Atsisiuntimo variklis (yt-dlp)** – komponentas, kuris „kalbasi“ su svetainėmis. Programa kartą per dieną patikrina,
  ar yra nauja versija, ir ją parsisiunčia; juostelėje spauskite **Paleisti iš naujo**.
  Patikrinti iškart: **⚙ Nustatymai → Atnaujinti dabar**.
- **Pati programa** – kai išeina nauja versija, programoje atsiranda juostelė. Spauskite **Atnaujinti**: programa
  atsisiųs naują versiją, patikrins jos kontrolinę sumą, pakeis savo failus ir pasileis iš naujo. Nustatymai išliks.
  Jei failų pakeisti nepavyksta, toliau veikia ankstesnė versija. (Galima ir ranka: išjunkite programą ir
  išskleiskite naują zip ant seno aplanko.)

### Kur mano failai?

- Nustatymai ir yt-dlp atnaujinimai: `%APPDATA%\YT Saver` (⚙ Nustatymai → *Nustatymų aplankas*).
- Laikini failai ir žurnalas (log): `%LOCALAPPDATA%\YT Saver`.
- Pašalinimas: **⚙ Nustatymai → Pašalinti nuorodas**, tada ištrinkite programos aplanką ir (jei norite) abu aukščiau
  minėtus aplankus. Ištrynus aplanką, Windows nuorodų pati nepašalina.

### Svarbu

- YouTube garsas yra ~128–160 kbps. Su MP3 320 kbps nieko neprarandate, bet kokybės neprideda; tiksliausias – **M4A**.
- Laikini failai ištrinami iškart po išsaugojimo.
- Naudokite turiniui, kurį turite teisę išsisaugoti. Daugelio svetainių (ir YouTube) taisyklės atsisiuntimą be leidimo draudžia.
