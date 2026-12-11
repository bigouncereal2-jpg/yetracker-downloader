from dataclasses import dataclass, field
import json
import os
import re
import threading
import mutagen
from mutagen.id3 import ID3


MANIFEST_FILENAME = ".yetracker_manifest.json"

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
    ".aif",
}

_STOPWORDS = {
    "the", "and", "for", "with", "feat", "ft", "prod", "ref", "kanye", "west",
    "mix", "ruff", "rough", "master", "mastered", "demo", "edit", "snippet",
    "audio", "track", "unknown", "ver", "version", "alt", "new", "old",
    "final", "main", "clean", "explicit", "og", "mp3", "wav", "flac", "m4a",
    "hq", "cdq", "lq", "v1", "v2", "v3", "v4", "v5", "v6", "v7", "v8", "v9",
    "v10", "v11", "v12", "ye", "kw", "bpm",
}

_MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}

_MANIFEST_LOCK = threading.Lock()


@dataclass
class AlbumSyncReport:
    album_name: str
    folder_path: str
    folder_exists: bool
    local_audio_count: int
    total_downloadable: int
    have_count: int
    missing_count: int
    downloaded_indices: set[int] = field(default_factory=set)
    missing_tracks: list[dict] = field(default_factory=list)


def sanitize_folder_name(name: str, max_length: int = 120) -> str:
    if not name:
        return "unnamed"
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
    clean = re.sub(r"\s+", " ", clean).strip(" .")
    if len(clean) > max_length:
        clean = clean[:max_length].strip(" .")
    return clean or "unnamed"


def normalize_text(text: str) -> str:
    s = (text or "").lower()
    s = re.sub(r"['’`]", "", s)
    s = re.sub(r"[_\W]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def core_track_title(name: str) -> str:
    s = re.sub(r"\((?:prod|feat|ft|ref|with|dir)\.?[^)]*\)", "", name or "", flags=re.I)
    return normalize_text(s)


def display_track_title(name: str, max_len: int = 44) -> str:
    s = (name or "Unknown Track").strip()
    s = re.sub(r"^[^\w\"'(\[]+", "", s).strip()
    s = re.sub(r"\s*\((?:prod|ref|dir)\.?[^)]*\)", "", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        s = (name or "Unknown Track").strip()
    if len(s) > max_len:
        s = s[: max_len - 3].rstrip() + "..."
    return s


def track_identity_key(track: dict) -> str:
    pc_id = str(track.get("pillowcase_id") or "").strip()
    if pc_id:
        return f"pc:{pc_id}"
    direct_url = str(track.get("direct_url") or "").strip()
    if direct_url:
        return f"url:{direct_url}"
    return f"name:{normalize_text(track.get('name', ''))}"


def parse_length_seconds(length_str: str) -> int | None:
    m = re.match(r"^(\d+):(\d{2})$", (length_str or "").strip())
    if not m:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))


def parse_leak_date_sort_key(track: dict) -> tuple[int, int, int]:
    raw = str(track.get("leak_date") or track.get("file_date") or "").strip()
    if not raw:
        return (0, 0, 0)
    m = re.search(r"([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})", raw)
    if m:
        mon = _MONTH_MAP.get(m.group(1).lower()[:4], _MONTH_MAP.get(m.group(1).lower()[:3], 0))
        return (int(m.group(3)), mon, int(m.group(2)))
    m2 = re.search(r"\b(19\d\d|20\d\d)\b", raw)
    if m2:
        return (int(m2.group(1)), 0, 0)
    return (0, 0, 0)


def _base_song_tokens(name: str) -> set[str]:
    s = re.sub(r"\((?:prod|feat|ft|ref|with|dir)\.?[^)]*\)", "", name or "", flags=re.I)
    s = re.sub(r"\[v\d+[^\]]*\]", "", s, flags=re.I)
    return {
        w for w in normalize_text(s).split()
        if len(w) >= 2 and not w.isdigit() and w not in _STOPWORDS
    }


def _og_filename_from_notes(notes: str) -> str:
    m = re.search(r"OG Filename:\s*([^\n]+)", notes or "", flags=re.I)
    return normalize_text(m.group(1)) if m else ""


def load_manifest(album_dir: str) -> dict:
    path = os.path.join(album_dir, MANIFEST_FILENAME)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("tracks"), dict):
            return data["tracks"]
    except Exception:
        pass
    return {}


def record_downloaded_track(album_dir: str, track: dict, filename: str) -> None:
    if not album_dir or not filename:
        return
    os.makedirs(album_dir, exist_ok=True)
    path = os.path.join(album_dir, MANIFEST_FILENAME)
    key = track_identity_key(track)
    with _MANIFEST_LOCK:
        payload = {"version": 1, "tracks": {}}
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict) and isinstance(loaded.get("tracks"), dict):
                    payload = loaded
            except Exception:
                pass
        payload["tracks"][key] = {
            "filename": filename,
            "name": str(track.get("name") or ""),
            "pillowcase_id": str(track.get("pillowcase_id") or ""),
            "direct_url": str(track.get("direct_url") or ""),
        }
        tmp = path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
            os.replace(tmp, path)
        except Exception:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except Exception:
                pass


def is_track_recorded_on_disk(album_dir: str, track: dict) -> str | None:
    manifest = load_manifest(album_dir)
    if not manifest:
        return None
    entry = manifest.get(track_identity_key(track))
    if not isinstance(entry, dict):
        return None
    fn = entry.get("filename")
    if fn and os.path.isfile(os.path.join(album_dir, fn)):
        return fn
    return None


def _inspect_local_audio_files(folder_path: str) -> list[dict]:
    items = []
    try:
        entries = sorted(os.listdir(folder_path))
    except OSError:
        return items

    for fname in entries:
        ext = os.path.splitext(fname)[1].lower()
        if ext not in AUDIO_EXTENSIONS:
            continue
        full_path = os.path.join(folder_path, fname)
        if not os.path.isfile(full_path):
            continue
        try:
            if os.path.getsize(full_path) < 1024:
                continue
        except OSError:
            continue

        title = ""
        dur = None
        try:
            probe = mutagen.File(full_path, easy=True)
            if probe is not None:
                if getattr(probe, "info", None) and getattr(probe.info, "length", None):
                    dur = int(round(probe.info.length))
                if probe.tags and probe.tags.get("title"):
                    title = str(probe.tags["title"][0])
        except Exception:
            pass

        if not title:
            try:
                id3 = ID3(full_path)
                if "TIT2" in id3:
                    title = str(id3["TIT2"])
            except Exception:
                pass

        stem = os.path.splitext(fname)[0]
        items.append({
            "file": fname,
            "file_lower": fname.lower(),
            "stem_norm": normalize_text(stem),
            "title_norm": normalize_text(title),
            "core_norm": core_track_title(title),
            "dur": dur,
            "used": False,
        })
    return items


def check_album_sync(album_name: str, tracks: list[dict], dest_root: str) -> AlbumSyncReport:
    downloadable_pairs = [
        (idx, t) for idx, t in enumerate(tracks) if t.get("is_downloadable")
    ]
    total_dl = len(downloadable_pairs)
    if not album_name or not dest_root:
        return AlbumSyncReport(
            album_name=album_name or "",
            folder_path="",
            folder_exists=False,
            local_audio_count=0,
            total_downloadable=total_dl,
            have_count=0,
            missing_count=0,
        )

    folder_path = os.path.join(dest_root, sanitize_folder_name(album_name))
    if not os.path.isdir(folder_path):
        return AlbumSyncReport(
            album_name=album_name,
            folder_path=folder_path,
            folder_exists=False,
            local_audio_count=0,
            total_downloadable=total_dl,
            have_count=0,
            missing_count=0,
        )

    locals_info = _inspect_local_audio_files(folder_path)
    if not locals_info:
        return AlbumSyncReport(
            album_name=album_name,
            folder_path=folder_path,
            folder_exists=False,
            local_audio_count=0,
            total_downloadable=total_dl,
            have_count=0,
            missing_count=0,
        )

    manifest = load_manifest(folder_path)
    locals_by_lower = {item["file_lower"]: item for item in locals_info}

    downloaded_indices: set[int] = set()
    rem_after_manifest: list[tuple[int, dict]] = []

    for idx, t in downloadable_pairs:
        key = track_identity_key(t)
        entry = manifest.get(key) if manifest else None
        matched_local = None
        if isinstance(entry, dict) and entry.get("filename"):
            cand = locals_by_lower.get(str(entry["filename"]).lower())
            if cand is not None and not cand["used"]:
                matched_local = cand
        if matched_local is not None:
            matched_local["used"] = True
            downloaded_indices.add(idx)
        else:
            rem_after_manifest.append((idx, t))

    rem_after_exact: list[tuple[int, dict]] = []
    for idx, t in rem_after_manifest:
        tn = normalize_text(t.get("name", ""))
        found = next(
            (l for l in locals_info if not l["used"] and l["title_norm"] and l["title_norm"] == tn),
            None,
        )
        if found is not None:
            found["used"] = True
            downloaded_indices.add(idx)
        else:
            rem_after_exact.append((idx, t))

    rem_after_core: list[tuple[int, dict]] = []
    for idx, t in rem_after_exact:
        tc = core_track_title(t.get("name", ""))
        found = next(
            (l for l in locals_info if not l["used"] and l["core_norm"] and tc and l["core_norm"] == tc),
            None,
        )
        if found is not None:
            found["used"] = True
            downloaded_indices.add(idx)
        else:
            rem_after_core.append((idx, t))

    missing_pairs: list[tuple[int, dict]] = []
    for idx, t in rem_after_core:
        t_dur = parse_length_seconds(t.get("length", ""))
        t_toks = _base_song_tokens(t.get("name", ""))
        og = _og_filename_from_notes(t.get("notes", ""))
        best_local = None
        best_score = 0

        for l in locals_info:
            if l["used"]:
                continue
            l_text = f"{l['stem_norm']} {l['title_norm']}"
            l_toks = {
                w for w in l_text.split()
                if len(w) >= 2 and not w.isdigit() and w not in _STOPWORDS
            }
            score = 0
            if og and l["stem_norm"] and (l["stem_norm"] in og or (len(og) >= 12 and og[:18] in l["stem_norm"])):
                score += 65
            overlap = t_toks & l_toks
            if overlap:
                score += len(overlap) * 24
                if t_toks and len(overlap) == len(t_toks):
                    score += 20
            if t_dur is not None and l["dur"] is not None:
                diff = abs(t_dur - l["dur"])
                if diff <= 2:
                    score += 35
                elif diff <= 5:
                    score += 15
                elif diff > 18 and score < 65:
                    score -= 35
            if score >= 34 and score > best_score:
                best_score = score
                best_local = l

        if best_local is not None:
            best_local["used"] = True
            downloaded_indices.add(idx)
        else:
            missing_pairs.append((idx, t))

    missing_tracks = [t for _idx, t in missing_pairs]
    return AlbumSyncReport(
        album_name=album_name,
        folder_path=folder_path,
        folder_exists=True,
        local_audio_count=len(locals_info),
        total_downloadable=total_dl,
        have_count=len(downloaded_indices),
        missing_count=len(missing_tracks),
        downloaded_indices=downloaded_indices,
        missing_tracks=missing_tracks,
    )


def scan_downloaded_library(catalog: dict, dest_root: str) -> dict[str, AlbumSyncReport]:
    reports: dict[str, AlbumSyncReport] = {}
    if not catalog or not dest_root or not os.path.isdir(dest_root):
        return reports
    try:
        existing_dirs = {
            entry.lower()
            for entry in os.listdir(dest_root)
            if os.path.isdir(os.path.join(dest_root, entry))
        }
    except OSError:
        return reports

    for album_name, tracks in catalog.items():
        clean_dir = sanitize_folder_name(album_name).lower()
        if clean_dir not in existing_dirs:
            continue
        rep = check_album_sync(album_name, tracks, dest_root)
        if rep.folder_exists and rep.local_audio_count > 0:
            reports[album_name] = rep
    return reports


def pick_highlighted_missing_tracks(report: AlbumSyncReport, limit: int = 3) -> list[dict]:
    ranked = sorted(
        report.missing_tracks,
        key=lambda t: parse_leak_date_sort_key(t),
        reverse=True,
    )
    return ranked[:limit]


def format_missing_prompt(report: AlbumSyncReport, is_current_album: bool = True) -> tuple[str, str]:
    count = report.missing_count
    album = report.album_name
    picks = pick_highlighted_missing_tracks(report, limit=3)

    if count == 1 and picks:
        t = picks[0]
        title = display_track_title(t.get("name", ""), max_len=46)
        leak_date = str(t.get("leak_date") or "").strip()
        date_bit = f" ({leak_date})" if leak_date else ""
        if is_current_album:
            head = "1 TRACK MISSING FROM LOCAL FOLDER"
            body = f'"{title}"{date_bit} is on the tracker but not in your local {album} folder yet.'
        else:
            head = f"LOCAL SYNC · {album.upper()}"
            body = f'Missing 1 track locally: "{title}"{date_bit}. Grab it to complete this album.'
        return head, body

    names = [f'"{display_track_title(t.get("name", ""), max_len=34)}"' for t in picks]
    if count <= 3 and names:
        joined = f"{names[0]} and {names[1]}" if len(names) == 2 else f"{', '.join(names[:-1])}, and {names[-1]}"
        if is_current_album:
            head = f"{count} TRACKS NOT YET ON DISK"
            body = f"Your local {album} folder is missing {joined}."
        else:
            head = f"LOCAL SYNC · {album.upper()} ({count} MISSING)"
            body = f"Missing {joined} from your local copy ({report.have_count}/{report.total_downloadable} on disk)."
        return head, body

    first_two = ", ".join(names[:2])
    others = max(0, count - 2)
    if is_current_album:
        head = f"{count} MISSING TRACKS · {report.have_count}/{report.total_downloadable} ON DISK"
        body = f"Not in your local folder yet: {first_two}, and {others} more."
    else:
        head = f"LOCAL SYNC · {album.upper()} ({count} MISSING)"
        body = f"You have {report.have_count}/{report.total_downloadable} tracks. Missing {first_two}, and {others} more."
    return head, body
