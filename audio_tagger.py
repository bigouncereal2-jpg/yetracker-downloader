import base64
import io
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
from PIL import Image

import mutagen
from mutagen.aiff import AIFF
from mutagen.easyid3 import EasyID3
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3
from mutagen.mp4 import MP4, MP4Cover
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis
from mutagen.wave import WAVE

SUPPORTED_AUDIO_EXTENSIONS = {
    ".mp3", ".flac", ".m4a", ".mp4", ".m4b", ".alac", ".aac",
    ".ogg", ".opus", ".wav", ".aiff", ".aif", ".wma", ".weba",
    ".webm", ".mka", ".ape", ".wv",
}

WMP_INCOMPATIBLE_EXTENSIONS = {
    ".wma", ".wav", ".ogg", ".opus", ".weba", ".webm",
    ".aac", ".mka", ".ape", ".wv",
}

SUPPORTED_IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff",
}

ROMAN_NUMERALS = {
    "i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5",
    "vi": "6", "vii": "7", "viii": "8", "ix": "9", "x": "10",
    "pt": "part", "vol": "volume",
}

IGNORED_RELEASE_TAGS = {
    "deluxe", "edition", "unreleased", "bonus", "explicit", "clean",
    "remastered", "flac", "mp3", "leak", "session", "sessions", "edit",
    "edits", "comp", "compilation", "og", "album", "ep", "lp", "mixtape",
    "wav", "m4a", "aac", "alac", "tracker", "cd", "disc", "complete",
}


def get_ffmpeg_executable():
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.isfile(exe):
            return exe
    except Exception:
        pass
    sys_exe = shutil.which("ffmpeg")
    if sys_exe:
        return sys_exe
    return None


def ensure_writable(file_path):
    try:
        current_mode = os.stat(file_path).st_mode
        if not (current_mode & stat.S_IWRITE):
            os.chmod(file_path, current_mode | stat.S_IWRITE)
    except Exception:
        pass


def extract_metadata_dict(file_path):
    metadata = {}
    try:
        source_audio = mutagen.File(file_path, easy=True)
        if source_audio and source_audio.tags:
            for key in ["title", "artist", "album", "date", "tracknumber", "genre"]:
                val = source_audio.tags.get(key)
                if val:
                    metadata[key] = val[0] if isinstance(val, (list, tuple)) else str(val)
    except Exception:
        pass
    return metadata


def _atomic_publish(src_path, dst_path):
    for attempt in range(6):
        try:
            os.replace(src_path, dst_path)
            return
        except PermissionError:
            if os.path.exists(dst_path):
                ensure_writable(dst_path)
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
                    ensure_writable(dst_path)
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


def convert_audio_to_mp3(file_path, ffmpeg_exe):
    folder = os.path.dirname(file_path)
    base_name = os.path.splitext(os.path.basename(file_path))[0]
    target_mp3 = os.path.join(folder, base_name + ".mp3")
    is_same = os.path.normpath(file_path).lower() == os.path.normpath(target_mp3).lower()

    stage_dir = tempfile.mkdtemp(prefix="yetracker_tagconv_")
    try:
        staged_out = os.path.join(stage_dir, "converted.mp3")
        cmd = [
            ffmpeg_exe,
            "-nostdin",
            "-y",
            "-i", file_path,
            "-vn",
            "-map_metadata", "-1",
            "-c:a", "libmp3lame",
            "-b:a", "320k",
            "-write_xing", "1",
            "-id3v2_version", "3",
            staged_out,
        ]
        run_kwargs = {
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "check": True,
        }
        if os.name == "nt":
            run_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = getattr(subprocess, "SW_HIDE", 0)
            run_kwargs["startupinfo"] = startupinfo
        subprocess.run(cmd, **run_kwargs)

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


def clean_word_boundaries(text):
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    text = re.sub(r"([a-zA-Z])(\d)", r"\1 \2", text)
    text = re.sub(r"(\d)([a-zA-Z])", r"\1 \2", text)
    return text


def extract_tokens(name):
    name = re.sub(r"^\d+[\s\-_.]+", "", name)
    name = clean_word_boundaries(name)
    name = re.sub(r"[\[\]\(\)\{\}]", " ", name)
    name = name.lower()
    name = re.sub(r"[\-_/\\,.:;!?+*&]+", " ", name)
    words = name.split()
    tokens = []
    for w in words:
        if w in ROMAN_NUMERALS:
            w = ROMAN_NUMERALS[w]
        if re.match(r"^(19\d\d|20\d\d)$", w):
            continue
        if w in IGNORED_RELEASE_TAGS:
            continue
        tokens.append(w)
    return tokens


def score_match(folder_name, image_name):
    f_tokens = extract_tokens(folder_name)
    i_tokens = extract_tokens(image_name)

    if not f_tokens or not i_tokens:
        return -1, "empty"

    f_nums = set(t for t in f_tokens if t.isdigit())
    i_nums = set(t for t in i_tokens if t.isdigit())

    if f_nums != i_nums:
        return -1, "number_mismatch"

    if f_tokens == i_tokens:
        return 1000 + len(f_tokens), "exact"

    f_set = set(f_tokens)
    i_set = set(i_tokens)

    intersection = f_set.intersection(i_set)
    word_overlap = set(t for t in intersection if not t.isdigit())
    if not word_overlap:
        return -1, "no_title_overlap"

    extra_f = len(f_set - i_set)
    extra_i = len(i_set - f_set)

    if extra_i > 0 and extra_f > 0 and len(word_overlap) < 2:
        return -1, "different_titles"

    score = (len(word_overlap) * 100) + (len(intersection) * 20) - (extra_f * 10) - (extra_i * 40)
    return score, f"{len(word_overlap)}_words_overlap"


def load_and_prepare_image(image_path):
    if not os.path.isfile(image_path):
        raise FileNotFoundError(f"Image file does not exist: {image_path}")

    with Image.open(image_path) as img:
        img_format = (img.format or "").upper()
        if img_format in ("JPEG", "JPG") and img.mode == "RGB":
            with open(image_path, "rb") as f:
                return f.read(), "image/jpeg"
        if img_format == "PNG" and img.mode in ("RGB", "RGBA"):
            with open(image_path, "rb") as f:
                return f.read(), "image/png"
        buffer = io.BytesIO()
        rgb_converted = img.convert("RGB")
        rgb_converted.save(buffer, format="JPEG", quality=95)
        return buffer.getvalue(), "image/jpeg"


def update_mp3(file_path, image_bytes, mime_type):
    ensure_writable(file_path)
    try:
        tags = ID3(file_path)
    except Exception:
        tags = ID3()

    tags.delall("APIC")
    tags.add(APIC(encoding=3, mime=mime_type, type=3, desc="Cover", data=image_bytes))
    tags.save(file_path, v2_version=3)


def update_flac(file_path, image_bytes, mime_type):
    ensure_writable(file_path)
    audio = FLAC(file_path)
    if audio.tags is None:
        audio.add_tags()
    audio.clear_pictures()
    pic = Picture()
    pic.type = 3
    pic.mime = mime_type
    pic.desc = "Cover"
    pic.data = image_bytes
    audio.add_picture(pic)
    audio.save()


def update_mp4(file_path, image_bytes, mime_type):
    ensure_writable(file_path)
    audio = MP4(file_path)
    if audio.tags is None:
        audio.add_tags()
    cover_format = MP4Cover.FORMAT_PNG if mime_type == "image/png" else MP4Cover.FORMAT_JPEG
    audio["covr"] = [MP4Cover(image_bytes, imageformat=cover_format)]
    audio.save()


def update_ogg_opus(file_path, image_bytes, mime_type):
    ensure_writable(file_path)
    audio = OggOpus(file_path) if file_path.lower().endswith(".opus") else OggVorbis(file_path)
    if audio.tags is None:
        audio.add_tags()
    pic = Picture()
    pic.type = 3
    pic.mime = mime_type
    pic.desc = "Cover"
    pic.data = image_bytes
    encoded = base64.b64encode(pic.write()).decode("ascii")
    audio["metadata_block_picture"] = [encoded]
    audio.save()


def update_wav(file_path, image_bytes, mime_type):
    ensure_writable(file_path)
    audio = WAVE(file_path)
    if audio.tags is None:
        audio.add_tags()
    audio.tags.delall("APIC")
    audio.tags.add(APIC(encoding=3, mime=mime_type, type=3, desc="Cover", data=image_bytes))
    audio.save()


def update_aiff(file_path, image_bytes, mime_type):
    ensure_writable(file_path)
    audio = AIFF(file_path)
    if audio.tags is None:
        audio.add_tags()
    audio.tags.delall("APIC")
    audio.tags.add(APIC(encoding=3, mime=mime_type, type=3, desc="Cover", data=image_bytes))
    audio.save()


def process_single_song_tag(file_path, image_bytes, mime_type, auto_convert=True, ffmpeg_exe=None):
    ext = os.path.splitext(file_path)[1].lower()

    if auto_convert and ffmpeg_exe and ext in WMP_INCOMPATIBLE_EXTENSIONS:
        metadata = extract_metadata_dict(file_path)
        new_mp3 = convert_audio_to_mp3(file_path, ffmpeg_exe)

        if metadata:
            try:
                easy_tags = EasyID3(new_mp3)
                for k, v in metadata.items():
                    try:
                        easy_tags[k] = v
                    except Exception:
                        pass
                easy_tags.save(v2_version=3)
            except Exception:
                pass

        update_mp3(new_mp3, image_bytes, mime_type)
        return True, new_mp3, "Converted to MP3 (WMP11 compatible)"

    try:
        if ext == ".mp3":
            update_mp3(file_path, image_bytes, mime_type)
        elif ext == ".flac":
            update_flac(file_path, image_bytes, mime_type)
        elif ext in (".m4a", ".mp4", ".m4b", ".alac"):
            update_mp4(file_path, image_bytes, mime_type)
        elif ext in (".ogg", ".opus"):
            update_ogg_opus(file_path, image_bytes, mime_type)
        elif ext == ".wav":
            update_wav(file_path, image_bytes, mime_type)
        elif ext in (".aiff", ".aif"):
            update_aiff(file_path, image_bytes, mime_type)
        else:
            raise ValueError(f"Unsupported format: {ext}")
        return True, file_path, "Tagged directly"
    except Exception as original_err:
        if auto_convert and ffmpeg_exe:
            metadata = extract_metadata_dict(file_path)
            new_mp3 = convert_audio_to_mp3(file_path, ffmpeg_exe)
            if metadata:
                try:
                    easy_tags = EasyID3(new_mp3)
                    for k, v in metadata.items():
                        try:
                            easy_tags[k] = v
                        except Exception:
                            pass
                    easy_tags.save(v2_version=3)
                except Exception:
                    pass
            update_mp3(new_mp3, image_bytes, mime_type)
            return True, new_mp3, f"Auto-repaired to MP3 (resolved: {original_err})"
        raise original_err


def sync_folder_artwork(folder_path, image_bytes):
    try:
        for fname in ("Folder.jpg", "cover.jpg"):
            with open(os.path.join(folder_path, fname), "wb") as f:
                f.write(image_bytes)
    except Exception:
        pass


def build_images_catalog(covers_dir):
    catalog = []
    if not os.path.isdir(covers_dir):
        return catalog

    for entry in os.listdir(covers_dir):
        full_path = os.path.join(covers_dir, entry)
        if os.path.isfile(full_path):
            base, ext = os.path.splitext(entry)
            if ext.lower() in SUPPORTED_IMAGE_EXTENSIONS:
                catalog.append({"path": full_path, "filename": entry, "base": base})
    return catalog


def find_best_cover_match(folder_name, images_catalog):
    best_candidate = None
    best_score = -1
    best_match_info = ""

    for item in images_catalog:
        current_score, reason = score_match(folder_name, item["base"])
        if current_score > best_score and current_score > 0:
            best_score = current_score
            best_candidate = item
            best_match_info = reason

    return best_candidate, best_match_info, best_score


def scan_music_directory(songs_root_folder):
    albums = []
    if not os.path.isdir(songs_root_folder):
        return albums

    for root_dir, dirs, files in os.walk(songs_root_folder):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() != "artwork"]
        audio_in_dir = [
            f for f in files if os.path.splitext(f)[1].lower() in SUPPORTED_AUDIO_EXTENSIONS
        ]
        if audio_in_dir:
            albums.append({
                "path": root_dir,
                "name": os.path.basename(root_dir) or os.path.basename(songs_root_folder),
                "songs": audio_in_dir,
            })
    return albums
