<p align="center"><img src="static/icon-128.png" width="96" alt="YT Saver"></p>

<h1 align="center">YT Saver</h1>

<p align="center">
Save audio and video from YouTube and ~1800 other sites — <b>MP3 320 kbps</b>, <b>M4A</b> or <b>MP4</b> —
with album, artists, genre, year, track number and cover art filled in automatically.<br>
A small local web app for Windows. Interface in English and Lithuanian.
</p>

<p align="center"><a href="#-lietuviškai">🇱🇹 Lietuviškai žemiau</a></p>

---

## Features

- **Audio:** MP3 320 kbps or M4A (original quality, no re-encoding).
- **Video:** MP4 up to 4K, optional H.264 "plays everywhere" mode.
- **Automatic metadata** from the **Apple Music** and **Deezer** catalogs: title, artists, album artist, album,
  genre, year, track/disc numbers and high-resolution cover art (up to 1400×1400). The source link goes into the comment field.
- Pick a different match from the list, search manually, or edit any field yourself.
- **Your own cover art:** choose an image file, drag & drop it, or paste with Ctrl+V.
- **Choose the save folder** (remembered separately for audio and video), then "Open folder" when done.
- Works with YouTube, SoundCloud, Bandcamp, Facebook, Instagram, TikTok, X, Mixcloud, Dailymotion and
  [many more](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md) thanks to [yt-dlp](https://github.com/yt-dlp/yt-dlp).
- **Updates itself** once a day (yt-dlp), so it keeps working when sites change.
- Works behind corporate networks with TLS inspection (uses the Windows certificate store).
- Runs only on your computer (`127.0.0.1`); nothing is uploaded anywhere.

## Installation (Windows 10/11)

1. Download **`YT-Saver-vX.Y.Z.zip`** from [Releases](https://github.com/rilim/Youtube-saver/releases/latest).
2. Unzip it to a permanent folder, e.g. `C:\Users\<you>\YT-Saver` (not into Downloads/Temp).
3. Double-click **`install.bat`**. It will:
   - find Python 3.10+ (or offer to install it with `winget`),
   - check for a JavaScript runtime needed by YouTube — Deno or Node.js (or offer to install Deno),
   - create a private Python environment in `.venv` and install the components,
   - download `ffmpeg`,
   - create a **"YT Saver"** shortcut with an icon on your Desktop and in the app folder.
4. Start it with the **YT Saver** shortcut. Your browser opens at `http://127.0.0.1:5005`.

> If Windows SmartScreen warns about `install.bat`, choose *More info → Run anyway*.
> Nothing needs administrator rights.

## Usage

1. Paste a link — the lookup starts automatically.
2. **Audio** tab: check the suggested metadata, pick another match or edit fields; change the cover if you like.
3. **Video** tab: choose the quality.
4. Choose **Save to** folder → **Convert and save** → **Open folder**.
5. To quit, click **⏻ Quit** (top right) or close the YT Saver window on the taskbar.

**Sites that require sign-in** (e.g. Vimeo, private posts): in **⚙ Settings** pick the browser you are signed in with.
Firefox works best; Chrome/Edge must be closed while downloading.

## Updating

- **yt-dlp** (the part that talks to the websites) updates automatically once a day when you start the app.
  To force it right away, run **`update.bat`**.
- **YT Saver itself:** download the new release zip, unzip it over the old folder (your `config.json` settings stay),
  and run `install.bat` again.

## Good to know

- YouTube stores audio at ~128–160 kbps (AAC/Opus). MP3 320 kbps guarantees no further loss and plays everywhere,
  but it cannot add quality that is not in the source. For a bit-exact copy choose **M4A**.
- Temporary files live in `tmp\` only while downloading and are removed right after the file is saved.
- Playlists are not supported yet — paste a link to a single video/track.

## Troubleshooting

| Problem | Fix |
|---|---|
| A site worked before but fails now | Run `update.bat` |
| "Sign in to confirm you're not a bot" / "logged-in" errors | ⚙ Settings → choose your browser |
| `CERTIFICATE_VERIFY_FAILED` | Already handled via the Windows certificate store; make sure your company's root certificate is installed in Windows |
| Port 5005 is busy | Set the environment variable `YTSAVER_PORT` to another port |
| Start does nothing | Run `install.bat` again |

## Project structure

| File | Purpose |
|---|---|
| `install.bat` / `install.ps1` | one-time setup |
| `start.bat` | launcher (used by the shortcut) |
| `update.bat` / `updater.py` | yt-dlp update (forced / daily) |
| `app.py` | local web server: download (yt-dlp), convert (ffmpeg), save |
| `metadata.py` | title parsing, Apple Music + Deezer search |
| `tagging.py` | ID3v2.3 / MP4 tags and cover art |
| `netfix.py` | combines certifi + Windows certificate store |
| `static/` | user interface, translations, icon |

## Legal

This tool is meant for content you have the right to download — your own uploads, Creative Commons / public-domain
material, or personal copies where your local law allows it. Many sites' Terms of Service (including YouTube's)
prohibit downloading without permission. You are responsible for how you use it.

Released under the [MIT License](LICENSE).

---

## 🇱🇹 Lietuviškai

**YT Saver** – vietinė programa, kuri iš YouTube ir ~1800 kitų svetainių išsaugo **MP3 320 kbps**, **M4A** arba **MP4**
ir automatiškai užpildo metaduomenis: albumą, atlikėjus, žanrą, metus, takelio numerį, viršelį.

### Diegimas

1. Atsisiųskite **`YT-Saver-vX.Y.Z.zip`** iš [Releases](https://github.com/rilim/Youtube-saver/releases/latest).
2. Išarchyvuokite į nuolatinį aplanką (pvz. `C:\Users\<jūs>\YT-Saver`, ne į „Atsisiuntimai“).
3. Dukart spustelėkite **`install.bat`** – jis suras arba pasiūlys įdiegti Python ir Deno, įdiegs komponentus,
   atsisiųs `ffmpeg` ir sukurs **„YT Saver“** nuorodą su ikona darbalaukyje.
4. Paleiskite per **„YT Saver“** nuorodą – atsidarys naršyklė.

### Naudojimas

1. Įklijuokite nuorodą – paieška prasideda automatiškai.
2. **Audio:** patikrinkite metaduomenis, pasirinkite kitą atitikmenį arba pataisykite ranka. Viršelį galite pakeisti
   („Pasirinkti paveikslėlį…“, nutempti failą arba Ctrl+V).
3. **Video:** pasirinkite kokybę.
4. **Išsaugoti į** → **Konvertuoti ir išsaugoti** → **Atidaryti aplanką**.
5. Išjungti – **⏻ Išjungti** viršuje arba uždarykite programos langą užduočių juostoje.

Svetainėms, kurioms reikia prisijungimo (pvz. Vimeo), ⚙ Nustatymuose pasirinkite naršyklę, kurioje esate prisijungę.

### Atnaujinimai

- **yt-dlp** (komponentas, kuris „kalbasi“ su svetainėmis) atsinaujina pats kartą per dieną paleidžiant programą;
  `update.bat` – atnaujina iškart.
- **Pati programa:** atsisiųskite naują zip, išarchyvuokite ant seno aplanko (nustatymai išliks) ir paleiskite `install.bat`.

### Svarbu

- YouTube garsas yra ~128–160 kbps. MP3 320 kbps nieko neprarandate, bet kokybės neprideda; tiksliausias – **M4A**.
- Laikini failai `tmp\` aplanke ištrinami iškart po išsaugojimo.
- Naudokite turiniui, kurį turite teisę išsisaugoti. Daugelio svetainių (ir YouTube) taisyklės atsisiuntimą be leidimo draudžia.
