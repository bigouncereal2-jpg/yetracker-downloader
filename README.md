<div align="center">
  <img src="assets/app_emblem.png" alt="YeTracker Studio" width="76" height="76" />
  <h1>YeTracker Studio</h1>
  <p>
    <strong>Desktop archival downloader, album-reactive studio UI, local library sync, and HD cover art tagger for Ye Tracker catalogues.</strong>
  </p>
  <p>
    <a href="https://github.com/bigouncereal2-jpg/yetracker-downloader/releases/latest">
      <img src="https://img.shields.io/github/v/release/bigouncereal2-jpg/yetracker-downloader?style=for-the-badge&color=d9a74a&labelColor=141312&label=Release" alt="Latest Release" />
    </a>
    <a href="https://github.com/bigouncereal2-jpg/yetracker-downloader/releases/download/v1.0.0/YeTrackerStudio.exe">
      <img src="https://img.shields.io/badge/Windows-.EXE%20Standalone-e5e5e7?style=for-the-badge&labelColor=141312" alt="Windows EXE" />
    </a>
    <img src="https://img.shields.io/badge/Python-3.10%2B-9ca3af?style=for-the-badge&labelColor=141312" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/UI-PyQt6-9ca3af?style=for-the-badge&labelColor=141312" alt="PyQt6" />
    <a href="LICENSE">
      <img src="https://img.shields.io/badge/License-PolyForm%20Noncommercial%201.0-c89d4e?style=for-the-badge&labelColor=141312" alt="PolyForm Noncommercial 1.0.0" />
    </a>
  </p>
  <p>
    <a href="https://github.com/bigouncereal2-jpg/yetracker-downloader/releases/download/v1.0.0/YeTrackerStudio.exe"><strong>Download YeTrackerStudio.exe (Windows)</strong></a>
    &nbsp;&middot;&nbsp;
    <a href="#showcase">Showcase</a>
    &nbsp;&middot;&nbsp;
    <a href="#features">Features</a>
    &nbsp;&middot;&nbsp;
    <a href="#quick-start">Quick Start</a>
    &nbsp;&middot;&nbsp;
    <a href="#license">License</a>
  </p>
</div>

<br />

<div align="center">
  <img src="docs/screenshots/hero_808s.png" alt="YeTracker Studio Vault Downloader showing 808s & Heartbreak theme" width="100%" />
</div>

<br />

## Showcase

### Album-Reactive Dynamic Themes

Selecting any album smoothly cross-fades the entire studio interface (background vinyl platter lighting, sidebar rail, buttons with automatic luminance-safe text contrast, switches, progress bar, and tracklist highlights) to match that era's palette. Over 46 Ye Tracker eras ship with tailored two-tone themes, plus automatic dominant-color extraction for custom covers.

<div align="center">
  <img src="docs/screenshots/era_themes_grid.png" alt="Four album-reactive studio themes: 808s & Heartbreak, BULLY, Yandhi, and The Life Of Pablo" width="100%" />
</div>

<details>
<summary><strong>Included Era Palettes</strong></summary>

| Era | Palette |
| --- | --- |
| `808s & Heartbreak` | Crimson red & chalk white |
| `BULLY [V1] / [V2]` | Monochrome chrome white & silver on obsidian black |
| `Yandhi [V1] / [V2]` | Electric pink & white |
| `The Life Of Pablo` | Safety orange & warm cream |
| `JESUS IS KING` | Royal cobalt blue & white |
| `Graduation` | Magenta & gold |
| `ye` | Acid green & mountain slate |
| `My Beautiful Dark Twisted Fantasy` | Royal crimson & gilt gold |
| `Yeezus` / `Yeezus 2` | Signal red & metallic chrome |
| `DONDA [V1-V3]` / `DONDA 2` | Pure obsidian monochrome / ember orange |
| `Custom Artwork` | Automatically extracted from any cover image |

</details>

---

### Local Library Sync & Missing-Track Detection

YeTracker Studio checks your local album folders against the live Ye Tracker catalogue using `.yetracker_manifest.json`, audio metadata tags, OG filenames, and track durations. When a locally downloaded album is missing newly leaked or undownloaded tracks, an inline alert strip names the missing songs with one-click **Download Track** / **Download Missing** and a **Missing Only** tracklist filter. When viewing a complete album, cross-library alerts surface other local folders that are missing tracks.

<div align="center">
  <img src="docs/screenshots/local_sync.png" alt="Local Library Sync detecting a single missing track in IN A PERFECT WORLD" width="100%" />
</div>

---

### Auto Cover Match & Official Artwork Engine

Every unreleased era and album copy resolves automatically to cached `1000x1000` official Ye Tracker / iTunes HD artwork, with a compact scrollable dropdown showing rounded album thumbnails and support for permanent custom cover overrides in `assets/custom_covers/`. Batch-tag your entire existing local music library in one click from **Auto Cover Match**.

<div align="center">
  <img src="docs/screenshots/auto_cover_match.png" alt="Auto Cover Match batch-resolving official album covers for 19 local albums" width="100%" />
</div>

---

## Features

| Module | What It Does |
| --- | --- |
| **Vault Downloader** | Browse unreleased eras and full album copies, search/filter by title, quality, or notes, and download full albums, selected rows, or only missing tracks. |
| **Silent Background Transfers** | Runs FFmpeg conversions with Windows hidden-process flags (`CREATE_NO_WINDOW` / `SW_HIDE`) and non-modal completion notices so downloads never pop console windows or steal focus. |
| **Native Tagging & 320k MP3** | Converts stubborn formats (`.wav`, `.wma`, `.ogg`, `.opus`, `.webm`, `.aac`, `.mka`, `.ape`, `.wv`) to WMP11/Spotify-compatible 320k MP3 and writes native ID3v2.3, FLAC Vorbis, and MP4 tags with embedded cover art. |
| **Local Library Sync** | Per-track `On Disk` / `Missing` badges, `Missing Only` filter, sidebar sync counter, cross-library update notices, and safe partial downloads that preserve `tracklist.txt` and `.m3u` playlists. |
| **Auto Cover Match** | Scans any local music root, matches every album folder against Ye Tracker Official Art, iTunes HD, or a local covers folder, and embeds artwork into all audio tracks + `cover.jpg` / `Folder.jpg`. |
| **Cover Studio & Converter** | Manually assign cover art to single folders or bulk-convert local audio folders to 320k MP3. |
| **Spotify Local Files Ready** | One-click Spotify destination preset (`Music\YeTracker`) plus an in-app Local Files sync guide. |

---

## Quick Start

### Option 1: Standalone Windows `.exe` (Recommended)

No Python installation or `.bat` file needed.

1. Download **`YeTrackerStudio.exe`** from the [Latest Release](https://github.com/bigouncereal2-jpg/yetracker-downloader/releases/latest).
2. Double-click `YeTrackerStudio.exe` to launch directly. PyQt6, Pillow, Mutagen, FFmpeg, studio assets, and icons are bundled inside.

### Option 2: Run From Source

Requires Python 3.10+.

```bash
git clone https://github.com/bigouncereal2-jpg/yetracker-downloader.git
cd yetracker-downloader
pip install -r requirements.txt
python main.py
```

For the terminal interface:

```bash
python main.py --cli
```

### Build Your Own `.exe`

```bash
pip install pyinstaller
python build_exe.py
```

Builds a self-contained windowed executable at `dist/YeTrackerStudio.exe`.

---

## Project Structure

```text
yetracker-downloader/
├── gui.py               # Main PyQt6 studio application (Vault Downloader, Sync, Auto Match, Cover Studio, Converter)
├── studio_widgets.py    # Custom 120Hz delta-time animated widgets (VinylSleeve, SmoothComboBox, MachinedCard, NavRail)
├── era_themes.py        # 46+ curated two-tone era palettes + automatic artwork color extraction
├── library_sync.py      # Local folder verification, 4-tier track matcher, and .yetracker_manifest.json engine
├── cover_art.py         # Official Ye Tracker artwork catalog, iTunes HD fallback, disk cache, and custom overrides
├── downloader.py        # Track & album downloader, silent FFmpeg 320k conversion, native ID3/FLAC/MP4 tagging
├── audio_tagger.py      # Batch folder artwork tagger & WMP11 format repair engine
├── tracker.py           # Ye Tracker Google Sheets catalogue parser & local CSV caching
├── app_paths.py         # Frozen PyInstaller bundle vs source-mode resource and %LOCALAPPDATA% path resolver
├── build_exe.py         # Reproducible single-file Windows .exe builder
├── main.py              # GUI + CLI entry point
└── assets/              # Studio backdrop, vinyl disc, icons, and custom cover overrides
```

---

## License

This project is publicly available under the **PolyForm Noncommercial License 1.0.0** ([LICENSE](LICENSE) &middot; [NOTICE](NOTICE)).

| Permitted | Not Permitted |
| --- | --- |
| Inspect, study, and download the source code | Sell the software or modified versions |
| Fork, modify, and share for personal use | Use the code for commercial products or paid services |
| Noncommercial educational, hobby, and research use | Distribute without keeping copyright and license notices |
