# Changelog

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
