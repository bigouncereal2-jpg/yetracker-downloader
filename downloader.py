import os
import io
import re
import shutil
import tempfile
import time
import urllib.request
import urllib.parse
import subprocess
from PIL import Image

import mutagen
from mutagen.flac import FLAC, Picture
from mutagen.id3 import ID3, APIC, TIT2, TPE1, TALB, TRCK, TYER
from mutagen.easyid3 import EasyID3
from mutagen.mp4 import MP4, MP4Cover

import app_paths
import cover_art
import library_sync

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

WMP_INCOMPATIBLE_EXTENSIONS = {
    ".wma",
    ".wav",
    ".ogg",
    ".opus",
    ".weba",
    ".webm",
    ".aac",
    ".mka",
    ".ape",
    ".wv",
    ".aif",
    ".aiff"
}

VIDEO_TO_AUDIO_EXTENSIONS = {
    ".mp4",
    ".m4v",
    ".mov",
    ".mkv",
    ".avi",
    ".webm",
    ".flv",
    ".wmv",
    ".mpeg",
    ".mpg",
    ".3gp",
}

NON_MEDIA_EXTENSIONS = {
    ".zip",
    ".rar",
    ".7z",
    ".tar",
    ".gz",
    ".bz2",
    ".xz",
    ".pdf",
    ".txt",
    ".md",
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".gif",
    ".bmp",
    ".svg",
    ".html",
    ".htm",
    ".json",
    ".csv",
}

AUDIO_EXTENSIONS = {
    ".mp3",
    ".m4a",
    ".flac",
    ".alac",
    ".wav",
    ".ogg",
    ".opus",
    ".wma",
    ".aac",
    ".aiff",
    ".aif"
}

def get_ffmpeg_executable():
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.isfile(exe):
            return exe
    except Exception:
        pass
    import shutil
    sys_exe = shutil.which("ffmpeg")
    if sys_exe:
        return sys_exe
    return None

def _hidden_subprocess_kwargs():
    kwargs = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = getattr(subprocess, "SW_HIDE", 0)
        kwargs["startupinfo"] = startupinfo
    return kwargs


def _atomic_publish(src_path, dst_path):
    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    for attempt in range(6):
        try:
            os.replace(src_path, dst_path)
            return
        except PermissionError:
            if os.path.exists(dst_path):
                try:
                    os.chmod(dst_path, 0o666)
                except Exception:
                    pass
            if attempt < 5:
                time.sleep(0.15 * (attempt + 1))
                continue
        except OSError:
            break

    tmp_dst = dst_path + ".ytstage"
    try:
        shutil.copy2(src_path, tmp_dst)
        for attempt in range(6):
            try:
                os.replace(tmp_dst, dst_path)
                break
            except PermissionError:
                if os.path.exists(dst_path):
                    try:
                        os.chmod(dst_path, 0o666)
                    except Exception:
                        pass
                if attempt < 5:
                    time.sleep(0.15 * (attempt + 1))
                else:
                    raise
    finally:
        if os.path.exists(tmp_dst):
            try:
                os.remove(tmp_dst)
            except Exception:
                pass
        if os.path.exists(src_path):
            try:
                os.remove(src_path)
            except Exception:
                pass


def _normalize_cover_bytes(cover_bytes, mime_type="image/jpeg"):
    if not cover_bytes:
        return None, "image/jpeg"
    if cover_bytes.startswith(b"\xff\xd8\xff") and mime_type == "image/jpeg":
        return cover_bytes, "image/jpeg"
    if cover_bytes.startswith(b"\x89PNG\r\n\x1a\n") and mime_type == "image/png":
        return cover_bytes, "image/png"
    try:
        with Image.open(io.BytesIO(cover_bytes)) as img:
            buf = io.BytesIO()
            img.convert("RGB").save(buf, format="JPEG", quality=92)
            return buf.getvalue(), "image/jpeg"
    except Exception:
        if cover_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            return cover_bytes, "image/png"
        return cover_bytes, "image/jpeg"


def convert_audio_to_mp3(file_path, ffmpeg_exe):
    folder = os.path.dirname(file_path)
    base_name = os.path.splitext(os.path.basename(file_path))[0]
    target_mp3 = os.path.join(folder, base_name + ".mp3")
    is_same = os.path.normpath(file_path).lower() == os.path.normpath(target_mp3).lower()

    stage_dir = tempfile.mkdtemp(prefix="yetracker_conv_")
    try:
        source_input = file_path
        temp_cleaned = None
        try:
            with open(file_path, "rb") as f:
                header_sample = f.read(10)
                if header_sample.startswith(b"ID3"):
                    tag_len = (header_sample[6] << 21) | (header_sample[7] << 14) | (header_sample[8] << 7) | header_sample[9]
                    f.seek(tag_len + 10)
                    next_bytes = f.read(64)
                    if b"ftyp" in next_bytes or b"RIFF" in next_bytes or b"OggS" in next_bytes:
                        temp_cleaned = os.path.join(stage_dir, "clean_input.tmp")
                        with open(temp_cleaned, "wb") as out_clean:
                            f.seek(tag_len + 10)
                            shutil.copyfileobj(f, out_clean)
                        source_input = temp_cleaned
        except Exception:
            source_input = file_path

        staged_out = os.path.join(stage_dir, "converted.mp3")
        cmd = [
            ffmpeg_exe,
            "-nostdin",
            "-y",
            "-i", source_input,
            "-vn",
            "-map_metadata", "-1",
            "-c:a", "libmp3lame",
            "-b:a", "320k",
            "-write_xing", "1",
            "-id3v2_version", "3",
            staged_out,
        ]
        subprocess.run(cmd, check=True, **_hidden_subprocess_kwargs())

        if not os.path.isfile(staged_out) or os.path.getsize(staged_out) < 1024:
            raise RuntimeError("FFmpeg produced an empty MP3 output")

        if is_same:
            _atomic_publish(staged_out, file_path)
            return file_path
        _atomic_publish(staged_out, target_mp3)
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception:
                pass
        return target_mp3
    finally:
        shutil.rmtree(stage_dir, ignore_errors=True)

def sanitize_filename(name, max_length=120):
    if not name:
        return "unnamed"
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name)
    clean = re.sub(r'\s+', ' ', clean).strip(' .')
    if len(clean) > max_length:
        clean = clean[:max_length].strip(' .')
    return clean or "unnamed"

def load_custom_cover(image_path):
    if not os.path.isfile(image_path):
        return None, "image/jpeg"
    try:
        with Image.open(image_path) as img:
            img_format = (img.format or "").upper()
            if img_format in ("JPEG", "JPG") and img.mode == "RGB":
                with open(image_path, "rb") as f:
                    return f.read(), "image/jpeg"
            elif img_format == "PNG" and img.mode in ("RGB", "RGBA"):
                with open(image_path, "rb") as f:
                    return f.read(), "image/png"
            else:
                buffer = io.BytesIO()
                rgb_converted = img.convert("RGB")
                rgb_converted.save(buffer, format="JPEG", quality=95)
                return buffer.getvalue(), "image/jpeg"
    except Exception:
        return None, "image/jpeg"

def inject_id3_tags(file_path, title, artist, album, track_num, year=None, cover_bytes=None, mime_type="image/jpeg"):
    if not os.path.exists(file_path):
        return
    ext = os.path.splitext(file_path)[1].lower()
    if ext in NON_MEDIA_EXTENSIONS:
        return
    if cover_bytes:
        cover_bytes, mime_type = _normalize_cover_bytes(cover_bytes, mime_type)
    try:
        if ext == ".flac":
            audio = FLAC(file_path)
            if title:
                audio["title"] = [str(title)]
            if artist:
                audio["artist"] = [str(artist)]
            if album:
                audio["album"] = [str(album)]
            if track_num:
                audio["tracknumber"] = [str(track_num)]
            if year:
                audio["date"] = [str(year)]
            if cover_bytes:
                audio.clear_pictures()
                pic = Picture()
                pic.type = 3
                pic.mime = mime_type
                pic.desc = "Cover"
                pic.data = cover_bytes
                audio.add_picture(pic)
            audio.save()
            return

        if ext in (".m4a", ".mp4", ".alac"):
            audio = MP4(file_path)
            if audio.tags is None:
                audio.add_tags()
            if title:
                audio["\xa9nam"] = [str(title)]
            if artist:
                audio["\xa9ART"] = [str(artist)]
            if album:
                audio["\xa9alb"] = [str(album)]
            if track_num:
                try:
                    audio["trkn"] = [(int(track_num), 0)]
                except Exception:
                    pass
            if year:
                audio["\xa9day"] = [str(year)]
            if cover_bytes:
                fmt = MP4Cover.FORMAT_PNG if mime_type == "image/png" else MP4Cover.FORMAT_JPEG
                audio["covr"] = [MP4Cover(cover_bytes, imageformat=fmt)]
            audio.save()
            return

        try:
            tags = ID3(file_path)
        except Exception:
            tags = ID3()

        if title:
            tags.delall("TIT2")
            tags.add(TIT2(encoding=3, text=[str(title)]))
        if artist:
            tags.delall("TPE1")
            tags.add(TPE1(encoding=3, text=[str(artist)]))
        if album:
            tags.delall("TALB")
            tags.add(TALB(encoding=3, text=[str(album)]))
        if track_num:
            tags.delall("TRCK")
            tags.add(TRCK(encoding=3, text=[str(track_num)]))
        if year:
            tags.delall("TYER")
            tags.add(TYER(encoding=3, text=[str(year)]))
        if cover_bytes:
            tags.delall("APIC")
            tags.add(APIC(
                encoding=3,
                mime=mime_type,
                type=3,
                desc="Cover",
                data=cover_bytes
            ))
        tags.save(file_path, v2_version=3)
    except Exception:
        pass

def get_download_url(track):
    if track.get("pillowcase_id"):
        return f"https://api.pillows.su/api/download/{track['pillowcase_id']}"
    if track.get("direct_url"):
        return track["direct_url"]
    return None

def extract_filename_from_header(content_disposition):
    if not content_disposition:
        return None
    match = re.search(r'filename\*?=(?:UTF-8\'\')?["\']?([^"\';]+)["\']?', content_disposition, re.IGNORECASE)
    if match:
        raw_name = match.group(1).strip()
        try:
            return urllib.parse.unquote(raw_name)
        except Exception:
            return raw_name
    return None

def download_single_track(track, index, total_tracks, output_dir, album_name="", cover_bytes=None, progress_callback=None, cancel_event=None):
    if cancel_event and cancel_event.is_set():
        return False, "Cancelled", None

    recorded_fn = library_sync.is_track_recorded_on_disk(output_dir, track)
    if recorded_fn:
        if progress_callback:
            progress_callback(
                bytes_downloaded=1,
                total_bytes=1,
                track_index=index,
                total_tracks=total_tracks,
                track_name=recorded_fn,
                status="Skipped (already on disk)"
            )
        return True, f"Skipped: {recorded_fn}", recorded_fn

    dl_url = get_download_url(track)
    if not dl_url:
        return False, "No downloadable audio link found", None

    req = urllib.request.Request(dl_url, headers={"User-Agent": USER_AGENT})

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            content_length = resp.headers.get("content-length")
            total_bytes = int(content_length) if content_length and content_length.isdigit() else 0

            cd_header = resp.headers.get("content-disposition", "")
            header_filename = extract_filename_from_header(cd_header)

            if header_filename:
                clean_name = sanitize_filename(header_filename)
            else:
                base_title = sanitize_filename(track.get("name", "track"))
                clean_name = f"{index:02d} - {base_title}.mp3"

            final_path = os.path.join(output_dir, clean_name)

            if os.path.exists(final_path):
                existing_size = os.path.getsize(final_path)
                if total_bytes > 0 and existing_size == total_bytes:
                    library_sync.record_downloaded_track(output_dir, track, clean_name)
                    if progress_callback:
                        progress_callback(
                            bytes_downloaded=total_bytes,
                            total_bytes=total_bytes,
                            track_index=index,
                            total_tracks=total_tracks,
                            track_name=clean_name,
                            status="Skipped (already downloaded)"
                        )
                    return True, f"Skipped: {clean_name}", clean_name

            stem_mp3 = os.path.splitext(clean_name)[0] + ".mp3"
            stem_mp3_path = os.path.join(output_dir, stem_mp3)
            if os.path.splitext(clean_name)[1].lower() != ".mp3" and os.path.isfile(stem_mp3_path) and os.path.getsize(stem_mp3_path) > 10240:
                library_sync.record_downloaded_track(output_dir, track, stem_mp3)
                if progress_callback:
                    progress_callback(
                        bytes_downloaded=1,
                        total_bytes=1,
                        track_index=index,
                        total_tracks=total_tracks,
                        track_name=stem_mp3,
                        status="Skipped (already converted)"
                    )
                return True, f"Skipped: {stem_mp3}", stem_mp3

            stage_dir = tempfile.mkdtemp(prefix="yetracker_dl_")
            try:
                staged_path = os.path.join(stage_dir, clean_name)
                downloaded = 0
                start_time = time.time()
                chunk_size = 65536

                with open(staged_path, "wb") as out_file:
                    while True:
                        if cancel_event and cancel_event.is_set():
                            return False, "Cancelled", None

                        chunk = resp.read(chunk_size)
                        if not chunk:
                            break

                        out_file.write(chunk)
                        downloaded += len(chunk)

                        if progress_callback:
                            elapsed = time.time() - start_time
                            speed = downloaded / elapsed if elapsed > 0 else 0
                            progress_callback(
                                bytes_downloaded=downloaded,
                                total_bytes=total_bytes,
                                track_index=index,
                                total_tracks=total_tracks,
                                track_name=clean_name,
                                speed=speed,
                                status="Downloading"
                            )

                file_ext = os.path.splitext(staged_path)[1].lower()
                if file_ext not in NON_MEDIA_EXTENSIONS:
                    ffmpeg_exe = get_ffmpeg_executable()
                    is_valid_mp3 = False
                    if file_ext == ".mp3":
                        try:
                            probe = mutagen.File(staged_path)
                            if probe is not None and type(probe).__name__ == "MP3":
                                is_valid_mp3 = True
                        except Exception:
                            is_valid_mp3 = False

                    needs_convert = (
                        file_ext in VIDEO_TO_AUDIO_EXTENSIONS
                        or file_ext in WMP_INCOMPATIBLE_EXTENSIONS
                        or (file_ext == ".mp3" and not is_valid_mp3)
                        or (not is_valid_mp3 and file_ext not in {".flac", ".m4a", ".alac"})
                    )
                    if needs_convert and ffmpeg_exe:
                        if progress_callback:
                            progress_callback(
                                bytes_downloaded=downloaded,
                                total_bytes=max(total_bytes, downloaded),
                                track_index=index,
                                total_tracks=total_tracks,
                                track_name=clean_name,
                                status="Converting to 320k MP3"
                            )
                        try:
                            staged_path = convert_audio_to_mp3(staged_path, ffmpeg_exe)
                            clean_name = os.path.basename(staged_path)
                        except Exception:
                            pass

                    track_title = track.get("name", os.path.splitext(clean_name)[0])
                    year_match = re.search(r'\b(19\d\d|20\d\d)\b', str(track.get("leak_date", "")) + " " + str(track.get("file_date", "")))
                    year_val = year_match.group(1) if year_match else None

                    inject_id3_tags(
                        file_path=staged_path,
                        title=track_title,
                        artist="Kanye West",
                        album=album_name,
                        track_num=index,
                        year=year_val,
                        cover_bytes=cover_bytes
                    )

                final_dest = os.path.join(output_dir, clean_name)
                _atomic_publish(staged_path, final_dest)
            finally:
                shutil.rmtree(stage_dir, ignore_errors=True)

            library_sync.record_downloaded_track(output_dir, track, clean_name)
            return True, f"Saved: {clean_name}", clean_name

    except Exception as exc:
        return False, f"Failed: {exc}", None

def write_m3u_playlist(album_name, downloaded_files, output_dir):
    if not downloaded_files:
        return None
    clean_name = sanitize_filename(album_name)
    m3u_path = os.path.join(output_dir, f"00 - {clean_name}.m3u")
    lines = ["#EXTM3U"]
    for f in downloaded_files:
        ext = os.path.splitext(f)[1].lower()
        if ext not in AUDIO_EXTENSIONS:
            continue
        full_path = os.path.join(output_dir, f)
        duration_sec = 0
        if os.path.isfile(full_path):
            try:
                probe = mutagen.File(full_path)
                if probe is not None and getattr(probe, "info", None) and getattr(probe.info, "length", None):
                    duration_sec = max(0, int(round(probe.info.length)))
            except Exception:
                duration_sec = 0
        title = os.path.splitext(f)[0]
        lines.append(f"#EXTINF:{duration_sec},{title}")
        lines.append(f)
    with open(m3u_path, "w", encoding="utf-8") as out:
        out.write("\n".join(lines))
    return m3u_path

def write_album_tracklist(album_name, tracks, output_dir):
    os.makedirs(output_dir, exist_ok=True)
    tracklist_path = os.path.join(output_dir, "tracklist.txt")

    lines = [
        f"Ye Tracker - Album: {album_name}",
        "=" * 60,
        f"Total Tracks in Tracker: {len(tracks)}",
        f"Generated on: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        "=" * 60,
        ""
    ]

    for idx, t in enumerate(tracks, start=1):
        status = "Available" if t.get("is_downloadable") else "Unavailable / External"
        lines.append(f"{idx:02d}. {t.get('name', 'Unknown')}")
        if t.get("length"):
            lines.append(f"    Length: {t['length']}")
        if t.get("quality"):
            lines.append(f"    Quality: {t['quality']}")
        if t.get("leak_date"):
            lines.append(f"    Leak Date: {t['leak_date']}")
        if t.get("notes"):
            lines.append(f"    Notes: {t['notes']}")
        lines.append(f"    Status: {status}")
        lines.append("")

    with open(tracklist_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    return tracklist_path

def download_album(album_name, tracks, base_output_dir, cache_dir=None, custom_cover_path=None, progress_callback=None, status_callback=None, cancel_event=None, full_album_tracks=None):
    clean_album_name = sanitize_filename(album_name)
    target_dir = os.path.join(base_output_dir, clean_album_name)
    os.makedirs(target_dir, exist_ok=True)

    write_album_tracklist(album_name, full_album_tracks if full_album_tracks else tracks, target_dir)

    cover_bytes = None
    if custom_cover_path and os.path.isfile(custom_cover_path):
        img_data, _ = load_custom_cover(custom_cover_path)
        if img_data:
            cover_bytes = img_data
            try:
                with open(os.path.join(target_dir, "cover.jpg"), "wb") as f1:
                    f1.write(img_data)
                with open(os.path.join(target_dir, "Folder.jpg"), "wb") as f2:
                    f2.write(img_data)
            except Exception:
                pass
            if status_callback:
                status_callback(f"Using custom album cover: {os.path.basename(custom_cover_path)}")

    if not cover_bytes:
        if not cache_dir:
            cache_dir = app_paths.cache_root()
        try:
            cover_bytes = cover_art.get_or_create_album_cover(album_name, target_dir, cache_dir=cache_dir, status_callback=status_callback)
        except Exception:
            cover_bytes = None

    downloadable_tracks = [t for t in tracks if t.get("is_downloadable")]
    total_downloadable = len(downloadable_tracks)

    if status_callback:
        status_callback(f"Starting download for {album_name} ({total_downloadable} downloadable / {len(tracks)} total tracks)")

    success_count = 0
    fail_count = 0
    downloaded_filenames = []

    for idx, track in enumerate(downloadable_tracks, start=1):
        if cancel_event and cancel_event.is_set():
            if status_callback:
                status_callback("Download process was stopped by user.")
            break

        if status_callback:
            status_callback(f"[{idx}/{total_downloadable}] {track.get('name')}")

        ok, msg, filename = download_single_track(
            track=track,
            index=idx,
            total_tracks=total_downloadable,
            output_dir=target_dir,
            album_name=album_name,
            cover_bytes=cover_bytes,
            progress_callback=progress_callback,
            cancel_event=cancel_event
        )

        if ok:
            success_count += 1
            if filename:
                downloaded_filenames.append(filename)
        else:
            fail_count += 1

        if status_callback:
            status_callback(f" -> {msg}")

    if downloaded_filenames:
        existing_audio = []
        try:
            existing_audio = sorted(
                f for f in os.listdir(target_dir)
                if os.path.splitext(f)[1].lower() in AUDIO_EXTENSIONS
            )
        except OSError:
            existing_audio = []
        merged = list(downloaded_filenames)
        seen = {f.lower() for f in merged}
        for f in existing_audio:
            if f.lower() not in seen:
                merged.append(f)
                seen.add(f.lower())
        write_m3u_playlist(album_name, merged, target_dir)

    summary = f"Finished {album_name}: {success_count} succeeded, {fail_count} failed."
    if status_callback:
        status_callback(summary)

    return target_dir, success_count, fail_count
