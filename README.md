# YeTracker Studio

Desktop archival downloader, library sync tool, and album artwork tagger for Ye Tracker catalogues, built with Python and PyQt6.

## Download (Windows `.exe`)

No Python installation or `.bat` launcher required:

1. Download **`YeTrackerStudio.exe`** from the [Latest Release](https://github.com/bigouncereal2-jpg/yetracker-downloader/releases/latest).
2. Double-click `YeTrackerStudio.exe` to launch directly (PyQt6, Pillow, Mutagen, FFmpeg, studio assets, and icons are all bundled inside).

## Features

- **Vault Downloader**: Browse unreleased eras and full album copies from Ye Tracker, search and filter tracklists, and download full albums or selected tracks straight to your local music folder or Spotify Local Files directory.
- **Album-Reactive Dynamic Themes**: The studio palette, vinyl platter lighting, sidebar accents, controls, and table highlights smoothly cross-fade to match the selected album (for example, red & chalk white for `808s & Heartbreak`, monochrome black & white for `BULLY`, pink & white for `Yandhi`, orange & cream for `The Life Of Pablo`, cobalt blue & white for `JESUS IS KING`, plus automatic artwork color extraction for custom covers).
- **Automatic Cover Art Engine**: Fetches and caches high-resolution `1000x1000` official Ye Tracker / iTunes artwork for eras and album copies, with support for custom per-album overrides (`assets/custom_covers/`).
- **Local Library Sync & Missing-Track Alerts**: Compares your downloaded folders against the tracker catalogue using manifests, audio tags, OG filenames, and track durations. Surfaces an inline sync banner naming missing tracks with one-click **Download Track** / **Download Missing** and a **Missing Only** tracklist filter.
- **Silent Background Audio Conversion**: Automatically converts WMP11-incompatible formats (`.wav`, `.wma`, `.ogg`, `.opus`, `.webm`, `.aac`, etc.) to 320k MP3 via FFmpeg completely silently with no console popups or focus stealing, and injects native ID3 / FLAC / MP4 metadata and embedded cover art.
- **Auto Cover Match, Cover Studio & Folder Converter**: Batch-match covers for existing local album folders, manually apply artwork to single folders, or bulk-convert local directories to 320k MP3.
- **Interactive CLI Mode**: Run `python main.py --cli` from source for a lightweight terminal interface.

## Run From Source

Requires Python 3.10+.

```bash
git clone https://github.com/bigouncereal2-jpg/yetracker-downloader.git
cd yetracker-downloader
pip install -r requirements.txt
python main.py
```

## Build Standalone `.exe`

```bash
pip install pyinstaller
python build_exe.py
```

Outputs `dist/YeTrackerStudio.exe`.

## License

This project is publicly available under the **PolyForm Noncommercial License 1.0.0** ([LICENSE](LICENSE) · [NOTICE](NOTICE)).

- You **may** view, fork, modify, and share the source code for personal and other noncommercial purposes, keeping the copyright and license notices intact.
- You **may not** sell this software, sell modified versions of it, or use it for commercial purposes.
