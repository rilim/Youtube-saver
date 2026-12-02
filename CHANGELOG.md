# Changelog

## v2.1.1 — 2026-12-02

- **Fix:** clicking the browser bookmark while the app was open could show "YT Saver is already running" and leave the
  window unresponsive (most often when the link arrived twice, e.g. a double click). A second start now hands its link
  over at once, before loading anything, and the window is brought forward without waiting on it.
- Switching the language now also translates the track list, status messages and download progress that were
  already shown.
- ⚙ Settings: each group is a card of its own with an icon; status and version are shown next to the heading.
- The "drag this button" bookmark (dragging out of the app window does not work) is replaced by **Copy bookmark code**.

## v2.1.0 — 2026-12-02

- **Trim:** ✂ *Trim* keeps only a part of the video (From / To, or drag the handles). Audio is cut without
  re-encoding; video is cut at the nearest keyframe, or exactly with *Exact cut* (re-encodes, slower).
  A start time in the link (`&t=90`) is filled in.
- **Split a long mix into tracks:** ✂ *Split into tracks* lists the video's chapters (or a pasted tracklist such as
  `00:00 Artist - Song`). Each ticked track is saved as its own file, numbered and tagged (artist, title, track n/N,
  album, cover), in a folder named after the album. The video is downloaded once.
- **Send from the browser:** ⚙ Settings → *Send from the browser* registers `ytsaver://` links for this user (no
  administrator rights) and gives a "⬇ YT Saver" bookmark that opens the current page in the app. The link is only
  put in the box and looked up – nothing is downloaded without you. *Remove shortcuts* removes it too, and it follows
  the app folder when that is moved.
- The file size is shown like Windows Explorer shows it (1 MB = 1024 × 1024 bytes).
- A link handed over while a download is running no longer interrupts its progress display.

## v2.0.3 — 2026-12-02

- **One-click app update:** the new-version banner now has an **Update** button. The app downloads the new zip,
  checks its SHA-256 checksum, replaces its own files and restarts. Settings are kept. If the files cannot be replaced,
  the previous version is put back and keeps working.
- **More metadata sources:** when Apple Music and Deezer have no exact match, MusicBrainz and Discogs are searched too.
  They often list DJ remixes, small-label and old releases. Discogs needs a free personal token
  (⚙ Settings → *Metadata sources*).
- Titles written as **"Song | Artist"** (e.g. *LAISVĖ | Andrius Mamontovas*) are recognised: the order that matches
  the catalogs, or the channel name, wins.
- A different song by the same artist (e.g. *Laisvė Tavyje* for *Laisvė*) is no longer shown as "✓ Found".
- **⚙ Settings → Remove shortcuts** removes the Desktop and Start menu shortcuts (Windows keeps them when the app
  folder is deleted).

## v2.0.2 — 2026-12-02

Better handling of remixes and other versions.

- **Fix:** a different version was shown as "✓ Found", e.g. *Dreams (Will Come Alive) [Radio Version]* for a
  *[DJ Vegas Remix]* video. Words in brackets that are part of the song name ("Will Come Alive") no longer count
  as a version, and remixes by different people ("Klaas Remix" vs "DJ Vegas Remix") are told apart.
- A catalog entry of a different version is never applied automatically. When only another version exists,
  the badge turns yellow ("≈ Only a different version found") and only the artist (correct spelling) and genre
  are taken from the catalog. Title with the remix name, year and cover stay from the video, and album/track stay empty.
- Other versions are marked "other version" in the list of matches; clicking one still applies all its data.
- The catalogs are also searched by the remixer's name, so remixes that are listed there are found more often.
- Recognises titles like `Avicii 'Levels' Skrillex Remix` (quoted song name, remix without brackets) and fixes
  mismatched brackets such as `[DJ Vegas Remix)`.
- Prefers the single/EP named after the song over workout/party compilations.

## v2.0.1 — 2026-12-02

- **Fix:** v2.0.0 opened in the browser instead of its own window when the zip had been downloaded from the internet.
  Windows marks extracted files as "downloaded", and .NET refused to load the window's components. The app now
  removes that mark from its own files at start.
- If the app window cannot start, the reason is written to the log (`%LOCALAPPDATA%\YT Saver\log.txt`).
- v1 settings are found via the old v1 Desktop shortcut, even when v2 is extracted to a different folder.

## v2.0.0 — 2026-12-02

YT Saver is now a portable desktop app.

- **Own app window** (Edge WebView2) with icon and title, with no browser tab and no console window.
  Starting the app again brings the open window to the front.
- **Portable zip with everything included:** Python, ffmpeg and Deno are bundled. Nothing to install, no admin rights.
  `install.bat`, `start.bat` and `update.bat` are gone.
- **Settings moved to `%APPDATA%\YT Saver`**, so they survive app updates. Settings from v1 are migrated automatically.
  Temporary files and the log now live in `%LOCALAPPDATA%\YT Saver`.
- **In-app yt-dlp updates:** a daily background check downloads newer versions from PyPI (checksum-verified),
  then click **Restart** to use them. **⚙ Settings → Update now** checks right away. If an update fails to load,
  the bundled version is used.
- **New-version banner** when a newer YT Saver release is published on GitHub.
- **First-start help:** the app offers to create Desktop and Start menu shortcuts, and warns if it was started from inside the zip.
- Native Windows folder dialog.
- The local server accepts requests only from the app itself.

## v1.0.0 — 2026-12-01

First public release.

- MP3 320 kbps and M4A (original quality) audio, MP4 video up to 4K (optional H.264 compatibility mode).
- Automatic metadata from Apple Music and Deezer: title, artists, album artist, album, genre, year,
  track/disc numbers, cover art up to 1400×1400; source URL in the comment field.
- Smart matching: ignores "(Official Video)" etc., distinguishes remixes/versions, prefers original albums over compilations.
- Custom cover art from a file (picker, drag & drop, Ctrl+V).
- Save-to folder picker, remembered separately for audio and video; "Open folder" after saving.
- Works with ~1800 sites via yt-dlp (YouTube, SoundCloud, Bandcamp, Facebook, TikTok…); optional browser sign-in (cookies).
- English and Lithuanian interface.
- Daily automatic yt-dlp update; `update.bat` for a forced update.
- Corporate network support (Windows certificate store).
- One-click `install.bat`, Desktop shortcut with app icon.
