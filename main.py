import os
import sys
import argparse

import tracker
import downloader

def run_cli():
    print("\n" + "=" * 60)
    print("        YE TRACKER ALBUM DOWNLOADER (CLI MODE)")
    print("=" * 60)
    
    base_dir = os.path.dirname(os.path.abspath(__file__))
    cache_dir = os.path.join(base_dir, "cache")
    
    print("\n[+] Fetching latest catalogue from yetracker.net / Google Sheets...")
    unreleased = tracker.load_unreleased_catalog(cache_dir=cache_dir)
    copies = tracker.load_album_copies_catalog(cache_dir=cache_dir)

    print("\nSelect Source:")
    print("  1. Unreleased Eras / Albums (e.g. Yandhi, Donda, Turbo Grafx 16, SWISH, etc.)")
    print("  2. Full Album Copies (Complete leaked zip archives & tapes)")
    
    choice = input("\nEnter choice [1/2] (default 1): ").strip()
    source = copies if choice == "2" else unreleased
    source_name = "Album Copies" if choice == "2" else "Unreleased Eras"

    available_albums = []
    for name, track_list in source.items():
        dl_count = sum(1 for t in track_list if t.get("is_downloadable"))
        if dl_count > 0:
            available_albums.append((name, dl_count, len(track_list)))

    available_albums.sort(key=lambda x: x[0].lower())

    if not available_albums:
        print("\n[!] No downloadable albums found in catalogue.")
        return

    print(f"\nAvailable {source_name} ({len(available_albums)} total):")
    for idx, (name, dl_count, total) in enumerate(available_albums, start=1):
        print(f"  [{idx:2d}] {name} ({dl_count} audio files / {total} entries)")

    selected_album = None
    selected_tracks = None

    while True:
        user_input = input(f"\nEnter album number [1-{len(available_albums)}] or search keyword (or 'q' to quit): ").strip()
        if user_input.lower() == "q":
            print("Exiting.")
            return

        if user_input.isdigit():
            num = int(user_input)
            if 1 <= num <= len(available_albums):
                selected_album = available_albums[num - 1][0]
                selected_tracks = source[selected_album]
                break
            else:
                print(f"[!] Please enter a valid number between 1 and {len(available_albums)}.")
        else:
            matches = [item for item in available_albums if user_input.lower() in item[0].lower()]
            if len(matches) == 1:
                selected_album = matches[0][0]
                selected_tracks = source[selected_album]
                break
            elif len(matches) > 1:
                print(f"\nMultiple matches found for '{user_input}':")
                for m_idx, (m_name, m_dl, m_tot) in enumerate(matches, start=1):
                    print(f"    {m_idx}. {m_name} ({m_dl} files)")
                sub_choice = input("Enter match number [1-N]: ").strip()
                if sub_choice.isdigit() and 1 <= int(sub_choice) <= len(matches):
                    selected_album = matches[int(sub_choice) - 1][0]
                    selected_tracks = source[selected_album]
                    break
            else:
                print(f"[!] No albums matched '{user_input}'. Try again.")

    default_dest = os.path.join(os.path.expanduser("~"), "Downloads", "YeTracker")
    dest_input = input(f"\nEnter download directory (default: {default_dest}): ").strip()
    target_dir = dest_input if dest_input else default_dest

    print(f"\n[+] Selected Album: {selected_album}")
    downloadable = [t for t in selected_tracks if t.get("is_downloadable")]
    print(f"[+] Downloadable tracks: {len(downloadable)} / {len(selected_tracks)} entries")
    print(f"[+] Destination: {target_dir}")
    
    confirm = input("\nProceed with download? [Y/n]: ").strip().lower()
    if confirm in ("n", "no"):
        print("Cancelled.")
        return

    print("\n" + "-" * 60)
    
    def on_progress(bytes_downloaded, total_bytes, track_index, total_tracks, track_name, speed=0, status=""):
        if total_bytes > 0:
            pct = (bytes_downloaded / total_bytes) * 100
            speed_mb = speed / (1024 * 1024) if speed else 0
            sys.stdout.write(f"\r[{track_index}/{total_tracks}] {pct:5.1f}% ({bytes_downloaded/(1024*1024):.2f}/{total_bytes/(1024*1024):.2f} MB) {speed_mb:.1f} MB/s - {track_name[:30]}")
            sys.stdout.flush()

    def on_status(msg):
        print(f"\n[STATUS] {msg}")

    saved_dir, succ, fail = downloader.download_album(
        album_name=selected_album,
        tracks=selected_tracks,
        base_output_dir=target_dir,
        cache_dir=cache_dir,
        progress_callback=on_progress,
        status_callback=on_status
    )

    print("\n" + "=" * 60)
    print(f"Download complete for '{selected_album}'!")
    print(f"  Successfully downloaded: {succ} track(s)")
    print(f"  Failed / Unavailable:   {fail}")
    print(f"  Saved to: {saved_dir}")
    print("=" * 60 + "\n")


def main():
    parser = argparse.ArgumentParser(description="Ye Tracker Album Downloader")
    parser.add_argument("-c", "--cli", action="store_true", help="Launch in interactive command-line mode instead of GUI")
    parser.add_argument("-r", "--refresh", action="store_true", help="Force refresh tracker sheet data from Google Sheets")
    args = parser.parse_args()

    if args.cli:
        run_cli()
    else:
        try:
            import gui
            gui.run_gui()
        except Exception as e:
            if sys.stdin is not None and sys.stdin.isatty():
                print(f"[!] GUI failed to start: {e}. Falling back to CLI mode...")
                run_cli()
            else:
                raise

if __name__ == "__main__":
    main()
