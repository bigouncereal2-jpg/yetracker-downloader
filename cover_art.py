import concurrent.futures
import hashlib
import io
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from PIL import Image, ImageDraw, ImageFont

SPREADSHEET_ID = "1shKl9S-r5d1vgzYGSEyWflyyn0LS_AKJ7Ydjsczbb0Y"
ART_GID = "1219860820"
ART_CACHE_TTL_SECONDS = 1800
OFFICIAL_COVERS_DIRNAME = "official_covers"
import app_paths

CUSTOM_COVERS_DIR = os.path.join(app_paths.resource_root(), "assets", "custom_covers")
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

BUNDLED_ERA_COVERS: dict[str, tuple[str, str]] = {
    "hitler": ("hitler.jpg", "Hitler"),
}


def get_bundled_cover(album_name: str) -> tuple[str | None, str]:
    era_low = _normalize_key(_extract_era_candidate(album_name))
    bundled = BUNDLED_ERA_COVERS.get(era_low)
    if bundled is not None:
        path = os.path.join(CUSTOM_COVERS_DIR, bundled[0])
        if os.path.isfile(path):
            return path, bundled[1]
    return None, ""

_CATALOG_REFRESH_LOCK = threading.Lock()
_LAST_CATALOG_REFRESH_TS = 0.0

CANONICAL_ERA_RULES: dict[str, dict] = {
    "before the college dropout": {"era": "Before The College Dropout", "prefer": ["world record holders"]},
    "the college dropout": {"era": "The College Dropout", "prefer": ["the college dropout"]},
    "late registration": {"era": "Late Registration", "prefer": ["late registration"]},
    "graduation": {"era": "Graduation", "prefer": ["graduation"]},
    "808s & heartbreak": {"era": "808s & Heartbreak", "prefer": ["808s & heartbreak [cover 1]", "808s & heartbreak"]},
    "good ass job": {"era": "Good Ass Job", "prefer": ["good ass job"]},
    "good ass job (2018)": {"era": "Good Ass Job (2018)", "prefer": ["good ass job [promo]", "good ass job"]},
    "my beautiful dark twisted fantasy": {"era": "My Beautiful Dark Twisted Fantasy", "prefer": ["my beautiful dark twisted fantasy"]},
    "watch the throne": {"era": "Watch The Throne", "prefer": ["watch the throne"]},
    "cruel summer": {"era": "Cruel Summer", "prefer": ["cruel summer"]},
    "cruel winter [v1]": {"era": "Cruel Winter [V2]", "prefer": ["champions"]},
    "cruel winter [v2]": {"era": "Cruel Winter [V2]", "prefer": ["champions"]},
    "cruel winter": {"era": "Cruel Winter [V2]", "prefer": ["champions"]},
    "yeezus": {"era": "Yeezus", "prefer": ["yeezus"]},
    "thank god for drugs": {"era": "Yeezus", "prefer": ["thank god for drugs [cover idea]", "thank god for drugs"]},
    "yeezus 2": {"era": "Yeezus 2", "prefer": ["yeezus 2 [rough draft cover 1]", "yeezus 2"]},
    "so help me god": {"era": "So Help Me God", "prefer": ["so help me god [rough draft cover 5]", "so help me god [rough draft cover 3]", "so help me god [rough draft cover 1]"]},
    "swish": {"era": "SWISH", "prefer": ["swish [rough draft cover 1]", "swish"]},
    "the life of pablo": {"era": "The Life Of Pablo", "prefer": ["the life of pablo"]},
    "turbo grafx 16": {"era": "Turbo Grafx 16", "prefer": ["calabasas is the new abu dhabi [promo]"]},
    "hitler": {"era": "Hitler", "prefer": ["love everyone [cover idea]", "love everyone"]},
    "love everyone": {"era": "Hitler", "prefer": ["love everyone [cover idea]", "love everyone"]},
    "daytona": {"era": "DAYTONA", "prefer": ["daytona"]},
    "ye": {"era": "ye", "prefer": ["ye"]},
    "kids see ghosts": {"era": "KIDS SEE GHOSTS", "prefer": ["kids see ghosts"]},
    "nasir": {"era": "NASIR", "prefer": ["nasir"]},
    "k.t.s.e.": {"era": "K.T.S.E.", "prefer": ["k.t.s.e."]},
    "yandhi [v1]": {"era": "Yandhi [V1]", "prefer": ["yandhi"]},
    "yandhi [v2]": {"era": "Yandhi [V1]", "prefer": ["yandhi"]},
    "yandhi": {"era": "Yandhi [V1]", "prefer": ["yandhi"]},
    "jesus is king": {"era": "JESUS IS KING", "prefer": ["jesus is king"]},
    "jesus is king: the dr. dre version": {"era": "JESUS IS KING: The Dr. Dre Version", "prefer": ["jesus is king: the dr. dre version"]},
    "god's country": {"era": "God's Country", "prefer": ["god's country [rough draft cover 3]", "god's country [rough draft cover 1]"]},
    "donda [v1]": {"era": "DONDA [V1]", "prefer": ["donda"], "index": 0},
    "donda [v2]": {"era": "Donda [V2]", "prefer": ["donda [rough draft cover 6]", "donda [rough draft cover 1]"]},
    "donda [v3]": {"era": "Donda [V3]", "prefer": ["donda"], "index": 0},
    "donda": {"era": "Donda [V3]", "prefer": ["donda"], "index": 0},
    "donda 2 [v1]": {"era": "DONDA 2 [V1]", "prefer": ["donda 2"], "index": 0},
    "donda 2 [v2]": {"era": "DONDA 2 [V1]", "prefer": ["donda 2"], "index": 0},
    "donda 2": {"era": "DONDA 2 [V1]", "prefer": ["donda 2"], "index": 0},
    "war": {"era": "WAR", "prefer": ["war"]},
    "yebu": {"era": "YEBU", "prefer": ["someday we'll all be free"]},
    "¥$": {"era": "¥$", "prefer": ["¥$"], "index": 0},
    "vultures 1": {"era": "VULTURES 1", "prefer": ["vultures 1"], "index": 1},
    "vultures 2": {"era": "VULTURES 2", "prefer": ["vultures 2"], "index": 0},
    "vultures 3": {"era": "VULTURES 3", "prefer": ["vultures vol. 3", "vultures 3"]},
    "bully [v1]": {"era": "BULLY [V1]", "prefer": ["bully"], "index": 0},
    "bully [v2]": {"era": "BULLY [V2]", "prefer": ["bully"], "index": 0},
    "bully": {"era": "BULLY [V1]", "prefer": ["bully"], "index": 0},
    "carti ye": {"era": "CARTI YE", "prefer": ["carti ye"]},
    "cuck": {"era": "CUCK", "prefer": ["cuck"]},
    "never stop": {"era": "NEVER STOP", "prefer": ["never stop"]},
    "in a perfect world": {"era": "IN A PERFECT WORLD", "prefer": ["in a perfect world"]},
    "ongoing": {"era": "Ongoing", "prefer": ["gemini season"]},
}


class ArtHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.curr_row = []
        self.curr_cell = []
        self.curr_imgs = []
        self.in_cell = False

    def handle_starttag(self, tag, attrs):
        if tag in ("td", "th"):
            self.in_cell = True
            self.curr_cell = []
            self.curr_imgs = []
        elif tag == "img" and self.in_cell:
            for k, v in attrs:
                if k == "src":
                    self.curr_imgs.append(v)
        elif tag == "tr":
            self.curr_row = []

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self.in_cell = False
            text = "".join(self.curr_cell).strip()
            self.curr_row.append((text, list(self.curr_imgs)))
        elif tag == "tr":
            if any(c[0] or c[1] for c in self.curr_row):
                self.rows.append(self.curr_row)

    def handle_data(self, data):
        if self.in_cell:
            self.curr_cell.append(data)


def _normalize_key(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _extract_era_candidate(album_name: str) -> str:
    clean = (album_name or "").strip()
    if " - " in clean:
        prefix = clean.split(" - ", 1)[0].strip()
        if prefix:
            return prefix
    return clean


def official_cover_cache_path(album_name: str, cache_dir: str) -> str:
    covers_dir = os.path.join(cache_dir, OFFICIAL_COVERS_DIRNAME)
    os.makedirs(covers_dir, exist_ok=True)
    era_key = _normalize_key(_extract_era_candidate(album_name))
    digest = hashlib.md5(era_key.encode("utf-8")).hexdigest()[:10]
    slug = re.sub(r"[^a-z0-9]+", "_", era_key).strip("_")[:40] or "album"
    return os.path.join(covers_dir, f"{slug}_{digest}.jpg")


def build_or_load_art_catalog(cache_dir=None, force_refresh=False):
    global _LAST_CATALOG_REFRESH_TS
    cache_path = os.path.join(cache_dir, "art_covers.json") if cache_dir else None

    cached_data = None
    if cache_path and os.path.exists(cache_path):
        try:
            age = time.time() - os.path.getmtime(cache_path)
            with open(cache_path, "r", encoding="utf-8") as f:
                cached_data = json.load(f)
            if not force_refresh and cached_data and age < ART_CACHE_TTL_SECONDS:
                return cached_data
        except Exception:
            cached_data = None

    url = f"https://yetracker.net/htmlview/sheet?headers=true&gid={ART_GID}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    catalog = {}

    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
            parser = ArtHTMLParser()
            parser.feed(html)

            for r in parser.rows[1:]:
                if len(r) < 3:
                    continue
                era = r[1][0].strip()
                name = r[2][0].strip()
                imgs = [img for cell in r for img in cell[1] if "sheets-images-rt" in img]
                if not imgs or not era or era.isdigit():
                    continue

                high_res_url = re.sub(r"=w\d+-h\d+", "=s1000", imgs[0])
                if era not in catalog:
                    catalog[era] = []
                catalog[era].append({
                    "name": name,
                    "url": high_res_url,
                })

        if catalog and cache_path:
            os.makedirs(os.path.dirname(cache_path), exist_ok=True)
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(catalog, f, indent=2)
            _LAST_CATALOG_REFRESH_TS = time.time()
            return catalog
    except Exception:
        pass

    return catalog if catalog else (cached_data or {})


def _find_era_bucket(era_query: str, catalog: dict) -> tuple[str | None, list]:
    if not catalog or not era_query:
        return None, []
    if era_query in catalog:
        return era_query, catalog[era_query]

    low = _normalize_key(era_query)
    for era, covers in catalog.items():
        if _normalize_key(era) == low:
            return era, covers

    clean_low = re.sub(r"\[.*?\]|\(.*?\)", "", low).strip()
    if clean_low:
        for era, covers in catalog.items():
            clean_era = re.sub(r"\[.*?\]|\(.*?\)", "", _normalize_key(era)).strip()
            if clean_low == clean_era:
                return era, covers

    for era, covers in catalog.items():
        era_low = _normalize_key(era)
        if len(low) >= 4 and (low in era_low or era_low in low):
            return era, covers

    if clean_low and len(clean_low) >= 4:
        for era, covers in catalog.items():
            clean_era = re.sub(r"\[.*?\]|\(.*?\)", "", _normalize_key(era)).strip()
            if clean_era and (clean_low in clean_era or clean_era in clean_low):
                return era, covers

    return None, []


def _score_entry_for_era(entry_name: str, era_name: str) -> int:
    en = _normalize_key(entry_name)
    er = _normalize_key(era_name)
    er_clean = re.sub(r"\[.*?\]|\(.*?\)", "", er).strip()
    score = 0

    if en == er or (er_clean and en == er_clean):
        score += 1000
    elif er_clean and en.startswith(er_clean):
        score += 550
    elif er_clean and er_clean in en:
        score += 320

    if "release ready" in en:
        score += 120
    if "cover 1" in en:
        score += 80
    if "rough draft" in en:
        score -= 90
    if "alternate" in en:
        score -= 70
    if "animated" in en:
        score -= 80
    if any(bad in en for bad in ("booklet", "back cover", "sampler", "promo billboard", "feat.", "remix", "review copy", "cd", "vinyl")):
        score -= 220

    return score


def resolve_canonical_cover_entry(album_name: str, catalog: dict) -> dict | None:
    if not catalog or not album_name:
        return None

    candidate = _extract_era_candidate(album_name)
    low = _normalize_key(candidate)
    clean_low = re.sub(r"\[.*?\]|\(.*?\)", "", low).strip()

    rule = CANONICAL_ERA_RULES.get(low) or CANONICAL_ERA_RULES.get(clean_low)
    era_key = None
    entries = []

    if rule is not None:
        era_key, entries = _find_era_bucket(rule["era"], catalog)
    if not entries:
        era_key, entries = _find_era_bucket(candidate, catalog)
    if not entries:
        return None

    if rule is not None:
        preferred_names = [_normalize_key(p) for p in rule.get("prefer", [])]
        preferred_idx = rule.get("index")
        if preferred_idx is not None and 0 <= preferred_idx < len(entries):
            chosen = entries[preferred_idx]
            if not preferred_names or _normalize_key(chosen.get("name", "")) in preferred_names:
                return {"era": era_key, "name": chosen.get("name", era_key), "url": chosen["url"]}
        for pref in preferred_names:
            for e in entries:
                if _normalize_key(e.get("name", "")) == pref:
                    return {"era": era_key, "name": e.get("name", era_key), "url": e["url"]}
        for pref in preferred_names:
            for e in entries:
                if pref in _normalize_key(e.get("name", "")):
                    return {"era": era_key, "name": e.get("name", era_key), "url": e["url"]}

    best = max(entries, key=lambda e: _score_entry_for_era(e.get("name", ""), era_key or candidate))
    return {"era": era_key or candidate, "name": best.get("name", era_key or candidate), "url": best["url"]}


def find_covers_for_album(album_name, catalog):
    if not catalog or not album_name:
        return []

    canonical = resolve_canonical_cover_entry(album_name, catalog)
    candidate = _extract_era_candidate(album_name)
    low = _normalize_key(candidate)
    rule = CANONICAL_ERA_RULES.get(low)
    target_era = rule["era"] if rule else candidate
    _era_key, entries = _find_era_bucket(target_era, catalog)
    if not entries:
        _era_key, entries = _find_era_bucket(candidate, catalog)
    if not entries:
        return [canonical] if canonical else []

    if canonical is None:
        return list(entries)

    ordered = [canonical]
    for e in entries:
        if e.get("url") != canonical.get("url") or e.get("name") != canonical.get("name"):
            ordered.append(e)
    return ordered


def _tokenize_title(text: str) -> set[str]:
    cleaned = re.sub(r"\[.*?\]|\(.*?\)", " ", (text or "").lower())
    cleaned = re.sub(r"[^a-z0-9\s]", " ", cleaned)
    stop = {"the", "a", "an", "deluxe", "edition", "version", "explicit", "clean", "single", "ep", "remastered", "explicit"}
    return {t for t in cleaned.split() if t and t not in stop}


def search_itunes_cover(album_name: str, artist_hint: str = "Kanye West") -> dict | None:
    clean_name = re.sub(r"\[.*?\]|\(.*?\)", "", (album_name or "")).strip()
    if not clean_name or len(clean_name) < 2:
        return None
    target_tokens = _tokenize_title(clean_name)
    if not target_tokens:
        return None

    queries = [
        (f"{artist_hint} {clean_name}", "album"),
        (f"{artist_hint} {clean_name}", "song"),
        (clean_name, "album"),
    ]

    best_match = None
    best_score = 0.0

    banned_markers = (
        "karaoke", "in the style of", "tribute", "lullaby", "made famous",
        "piano cover", "8-bit", "ringtone", "workout", "fitness", "bpm",
        "cover version", "instrumental version", "backing track",
    )

    for term, entity in queries:
        params = urllib.parse.urlencode({"term": term, "entity": entity, "limit": 12})
        url = f"https://itunes.apple.com/search?{params}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        except Exception:
            continue

        for item in data.get("results", []):
            art_u = item.get("artworkUrl100") or item.get("artworkUrl60")
            if not art_u:
                continue
            title_field = item.get("collectionName") if entity == "album" else (item.get("trackName") or item.get("collectionName"))
            artist_field = (item.get("artistName") or "").lower()
            coll_field = (item.get("collectionName") or "").lower()
            if not title_field:
                continue

            combined_low = f"{title_field.lower()} {coll_field} {artist_field}"
            if any(b in combined_low for b in banned_markers):
                continue

            cand_tokens = _tokenize_title(title_field)
            if not cand_tokens:
                continue

            overlap = len(target_tokens & cand_tokens)
            recall = overlap / max(1, len(target_tokens))
            precision = overlap / max(1, len(cand_tokens))
            if recall < 0.75:
                continue

            is_ye = (
                any(k in artist_field for k in ("kanye west", "¥$", "kids see ghosts", "g.o.o.d. music", "good music", "jay-z"))
                or artist_field.strip() == "ye"
            )
            if term.startswith(artist_hint) and not is_ye:
                continue

            score = recall * 0.65 + precision * 0.35 + (0.45 if is_ye else 0.0)
            if entity == "album":
                score += 0.08

            if score > best_score:
                best_score = score
                hi_res = re.sub(r"\d+x\d+bb", "1000x1000bb", art_u)
                best_match = {
                    "name": item.get("collectionName") or title_field,
                    "artist": item.get("artistName", ""),
                    "url": hi_res,
                    "source": "ITUNES HD",
                }
        if best_match and best_score >= 1.25:
            break

    return best_match if best_score >= 0.85 else None


def download_single_cover_image(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


def _normalize_to_jpeg(raw_bytes: bytes, max_dim: int = 1000) -> bytes:
    with Image.open(io.BytesIO(raw_bytes)) as img:
        rgb = img.convert("RGB")
        if rgb.width > max_dim or rgb.height > max_dim:
            rgb.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=93, optimize=True)
        return buf.getvalue()


def fetch_and_cache_canonical_cover(
    album_name: str,
    cache_dir: str,
    art_catalog: dict | None = None,
    allow_itunes: bool = True,
    force_redownload: bool = False,
) -> tuple[str | None, str, str]:
    global _LAST_CATALOG_REFRESH_TS
    if not album_name or not cache_dir:
        return None, "", ""

    era_low = _normalize_key(_extract_era_candidate(album_name))
    bundled = BUNDLED_ERA_COVERS.get(era_low)
    if bundled is not None:
        bundled_file = os.path.join(CUSTOM_COVERS_DIR, bundled[0])
        if os.path.isfile(bundled_file):
            dest_path = official_cover_cache_path(album_name, cache_dir)
            try:
                if not os.path.isfile(dest_path) or os.path.getsize(dest_path) != os.path.getsize(bundled_file):
                    with open(bundled_file, "rb") as src_f, open(dest_path, "wb") as dst_f:
                        dst_f.write(src_f.read())
                return dest_path, bundled[1], "CUSTOM COVER"
            except Exception:
                return bundled_file, bundled[1], "CUSTOM COVER"

    dest_path = official_cover_cache_path(album_name, cache_dir)
    catalog = art_catalog if art_catalog is not None else build_or_load_art_catalog(cache_dir=cache_dir)
    entry = resolve_canonical_cover_entry(album_name, catalog)

    if os.path.isfile(dest_path) and os.path.getsize(dest_path) > 1200 and not force_redownload:
        label = entry["name"] if entry else album_name
        src = "YE TRACKER" if entry else "ITUNES HD"
        return dest_path, label, src

    if entry is not None:
        raw = None
        try:
            raw = download_single_cover_image(entry["url"])
        except urllib.error.HTTPError as err:
            if err.code in (401, 403, 404, 410):
                with _CATALOG_REFRESH_LOCK:
                    if time.time() - _LAST_CATALOG_REFRESH_TS > 15.0:
                        refreshed = build_or_load_art_catalog(cache_dir=cache_dir, force_refresh=True)
                    else:
                        refreshed = build_or_load_art_catalog(cache_dir=cache_dir, force_refresh=False)
                if refreshed:
                    if art_catalog is not None:
                        art_catalog.clear()
                        art_catalog.update(refreshed)
                    retry_entry = resolve_canonical_cover_entry(album_name, refreshed)
                    if retry_entry is not None:
                        entry = retry_entry
                        try:
                            raw = download_single_cover_image(entry["url"])
                        except Exception:
                            raw = None
        except Exception:
            raw = None

        if raw:
            try:
                jpg = _normalize_to_jpeg(raw)
                with open(dest_path, "wb") as f:
                    f.write(jpg)
                return dest_path, entry.get("name", album_name), "YE TRACKER"
            except Exception:
                pass

    if allow_itunes:
        it = search_itunes_cover(album_name)
        if it is not None:
            try:
                raw = download_single_cover_image(it["url"])
                jpg = _normalize_to_jpeg(raw)
                with open(dest_path, "wb") as f:
                    f.write(jpg)
                return dest_path, it.get("name", album_name), "ITUNES HD"
            except Exception:
                pass

    return None, "", ""


def prefetch_all_official_covers(
    album_names: list[str],
    cache_dir: str,
    art_catalog: dict | None = None,
    progress_callback=None,
    max_workers: int = 8,
) -> dict[str, tuple[str | None, str, str]]:
    unique_names = list(dict.fromkeys(a for a in album_names if a))
    catalog = art_catalog if art_catalog is not None else build_or_load_art_catalog(cache_dir=cache_dir)
    results: dict[str, tuple[str | None, str, str]] = {}
    total = len(unique_names)
    done = 0

    def _work(name: str):
        return name, fetch_and_cache_canonical_cover(name, cache_dir, catalog, allow_itunes=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = [ex.submit(_work, n) for n in unique_names]
        for fut in concurrent.futures.as_completed(futures):
            try:
                name, res = fut.result()
            except Exception:
                continue
            results[name] = res
            done += 1
            if progress_callback:
                progress_callback(done, total, name, res[0], res[1], res[2])

    return results


def sanitize_filename(name, max_length=100):
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name)
    clean = re.sub(r'\s+', ' ', clean).strip(' .')
    if len(clean) > max_length:
        clean = clean[:max_length].strip(' .')
    return clean or "cover"


def download_all_album_artwork(album_name, target_dir, cache_dir=None, status_callback=None):
    os.makedirs(target_dir, exist_ok=True)
    cover_path = os.path.join(target_dir, "cover.jpg")

    bundled_path, _bundled_lbl = get_bundled_cover(album_name)
    if bundled_path and os.path.isfile(bundled_path):
        try:
            with open(bundled_path, "rb") as f:
                bundled_bytes = _normalize_to_jpeg(f.read())
            with open(cover_path, "wb") as out:
                out.write(bundled_bytes)
            return bundled_bytes
        except Exception:
            pass

    if os.path.exists(cover_path):
        try:
            with open(cover_path, "rb") as f:
                raw = f.read()
            with Image.open(io.BytesIO(raw)) as im:
                is_good_size = min(im.size) >= 400
                is_rgb_jpg = (im.format or "").upper() in ("JPEG", "JPG") and im.mode == "RGB"
            if is_good_size:
                if is_rgb_jpg:
                    return raw
                fixed = _normalize_to_jpeg(raw)
                with open(cover_path, "wb") as out:
                    out.write(fixed)
                return fixed
        except Exception:
            pass

    catalog = build_or_load_art_catalog(cache_dir=cache_dir)
    primary_cover_bytes = None

    if cache_dir:
        cached_jpg, label, src = fetch_and_cache_canonical_cover(album_name, cache_dir, catalog, allow_itunes=True)
        if cached_jpg and os.path.isfile(cached_jpg):
            with open(cached_jpg, "rb") as f:
                primary_cover_bytes = _normalize_to_jpeg(f.read())
            with open(cover_path, "wb") as out:
                out.write(primary_cover_bytes)
            if status_callback:
                status_callback(f"Resolved canonical cover '{label}' ({src}) for '{album_name}'.")

    cover_entries = find_covers_for_album(album_name, catalog)
    if cover_entries:
        artwork_dir = os.path.join(target_dir, "artwork")
        os.makedirs(artwork_dir, exist_ok=True)

        if status_callback:
            status_callback(f"Downloading {min(len(cover_entries), 8)} official album cover variants (1000x1000)...")

        for idx, entry in enumerate(cover_entries[:8], start=1):
            url = entry.get("url")
            name = entry.get("name", f"Cover_{idx}")
            safe_name = sanitize_filename(f"{idx:02d} - {name}") + ".jpg"
            dest_file = os.path.join(artwork_dir, safe_name)

            try:
                img_data = download_single_cover_image(url)
                with open(dest_file, "wb") as out:
                    out.write(img_data)

                if primary_cover_bytes is None:
                    primary_cover_bytes = _normalize_to_jpeg(img_data)
                    with open(cover_path, "wb") as out:
                        out.write(primary_cover_bytes)
            except Exception as exc:
                if status_callback:
                    status_callback(f"Skipped variant {name}: {exc}")

    if primary_cover_bytes is not None:
        return primary_cover_bytes

    fallback_bytes = generate_fallback_cover(album_name)
    with open(cover_path, "wb") as out:
        out.write(fallback_bytes)
    return fallback_bytes


def generate_fallback_cover(album_name):
    size = (1000, 1000)
    img = Image.new("RGB", size, color=(20, 20, 24))
    draw = ImageDraw.Draw(img)

    accent = (212, 175, 55)
    draw.rectangle([45, 45, 955, 955], outline=accent, width=4)
    draw.rectangle([55, 55, 945, 945], outline=accent, width=1)

    try:
        title_font = ImageFont.truetype("arialbd.ttf", 52)
        artist_font = ImageFont.truetype("arialbd.ttf", 32)
        sub_font = ImageFont.truetype("arial.ttf", 22)
    except Exception:
        title_font = ImageFont.load_default()
        artist_font = ImageFont.load_default()
        sub_font = ImageFont.load_default()

    clean_title = album_name.upper()
    if len(clean_title) > 28:
        clean_title = clean_title[:28] + "..."

    draw.text((500, 480), clean_title, fill=(255, 255, 255), font=title_font, anchor="mm")
    draw.text((500, 560), "KANYE WEST", fill=accent, font=artist_font, anchor="mm")
    draw.text((500, 610), "YE TRACKER ARCHIVE", fill=accent, font=sub_font, anchor="mm")

    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=92)
    return buffer.getvalue()


def get_or_create_album_cover(album_name, output_dir, cache_dir=None, status_callback=None):
    return download_all_album_artwork(
        album_name=album_name,
        target_dir=output_dir,
        cache_dir=cache_dir,
        status_callback=status_callback,
    )
