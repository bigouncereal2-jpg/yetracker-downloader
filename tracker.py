import os
import io
import csv
import re
import urllib.request
import urllib.parse
from html.parser import HTMLParser

SPREADSHEET_ID = "1shKl9S-r5d1vgzYGSEyWflyyn0LS_AKJ7Ydjsczbb0Y"
UNRELEASED_GID = "34972268"
ALBUM_COPIES_GID = "1297512832"

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

class HTMLFallbackParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.curr_row = []
        self.curr_cell = []
        self.curr_links = []
        self.in_cell = False

    def handle_starttag(self, tag, attrs):
        if tag in ("td", "th"):
            self.in_cell = True
            self.curr_cell = []
            self.curr_links = []
        elif tag == "a" and self.in_cell:
            for key, val in attrs:
                if key == "href":
                    self.curr_links.append(val)
        elif tag == "tr":
            self.curr_row = []

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self.in_cell = False
            cell_text = "".join(self.curr_cell).strip()
            self.curr_row.append((cell_text, list(self.curr_links)))
        elif tag == "tr":
            if any(cell[0] or cell[1] for cell in self.curr_row):
                self.rows.append(self.curr_row)

    def handle_data(self, data):
        if self.in_cell:
            self.curr_cell.append(data)


def clean_text(text):
    if not text:
        return ""
    text = text.replace("\r", " ").replace("\n", " ")
    return re.sub(r"\s+", " ", text).strip()


def extract_pillowcase_id(url):
    if not url:
        return None
    url = url.strip()
    if "google.com/url" in url:
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        target = qs.get("q", [""])[0]
        if target:
            url = target
    
    match = re.search(r"pillows\.(?:su|zip)/f/([a-f0-9]+)", url, re.IGNORECASE)
    if match:
        return match.group(1)
    match = re.search(r"pillowcase\.(?:su|zip)/f/([a-f0-9]+)", url, re.IGNORECASE)
    if match:
        return match.group(1)
    match = re.search(r"api\.pillows\.su/api/(?:download|get)/([a-f0-9]+)", url, re.IGNORECASE)
    if match:
        return match.group(1)
    return None


def fetch_csv_with_fallback(gid, cache_path=None, force_refresh=False):
    if cache_path and os.path.exists(cache_path) and not force_refresh:
        with open(cache_path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()

    csv_url = f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/export?format=csv&gid={gid}"
    req = urllib.request.Request(csv_url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = resp.read().decode("utf-8", errors="ignore")
            if cache_path:
                os.makedirs(os.path.dirname(cache_path), exist_ok=True)
                with open(cache_path, "w", encoding="utf-8") as f:
                    f.write(data)
            return data
    except Exception:
        fallback_url = f"https://yetracker.net/htmlview/sheet?headers=true&gid={gid}"
        req_fallback = urllib.request.Request(fallback_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req_fallback, timeout=25) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
            parser = HTMLFallbackParser()
            parser.feed(html)
            output = io.StringIO()
            writer = csv.writer(output)
            for row in parser.rows:
                cells = []
                for cell_text, links in row:
                    if links:
                        cells.append(links[0])
                    else:
                        cells.append(cell_text)
                writer.writerow(cells)
            csv_content = output.getvalue()
            if cache_path:
                os.makedirs(os.path.dirname(cache_path), exist_ok=True)
                with open(cache_path, "w", encoding="utf-8") as f:
                    f.write(csv_content)
            return csv_content


def load_unreleased_catalog(cache_dir=None, force_refresh=False):
    cache_path = os.path.join(cache_dir, "unreleased.csv") if cache_dir else None
    csv_raw = fetch_csv_with_fallback(UNRELEASED_GID, cache_path=cache_path, force_refresh=force_refresh)
    
    reader = csv.reader(io.StringIO(csv_raw))
    header = None
    
    eras_dict = {}
    current_era = "Unknown"
    
    blacklisted_terms = [
        "og file", "total links", "tracker guidelines", "update notes",
        "renamed", "removed", "fixed it", "split up", "converted", "combined",
        "missing links"
    ]
    
    for row in reader:
        if not row:
            continue
        if header is None:
            header = [clean_text(h).lower() for h in row]
            continue
        
        era_cell = clean_text(row[0]) if len(row) > 0 else ""
        lower_era = era_cell.lower()
        if era_cell and not any(term in lower_era for term in blacklisted_terms):
            current_era = era_cell
            
        track_name = clean_text(row[1]) if len(row) > 1 else ""
        if not track_name:
            continue
        
        lower_name = track_name.lower()
        if any(term in lower_name for term in blacklisted_terms):
            continue
        
        notes = clean_text(row[2]) if len(row) > 2 else ""
        track_len = clean_text(row[3]) if len(row) > 3 else ""
        file_date = clean_text(row[4]) if len(row) > 4 else ""
        leak_date = clean_text(row[5]) if len(row) > 5 else ""
        avail_len = clean_text(row[6]) if len(row) > 6 else ""
        quality = clean_text(row[7]) if len(row) > 7 else ""
        links_cell = row[8] if len(row) > 8 else ""
        
        urls = re.findall(r"https?://[^\s,;\"]+", links_cell)
        if not urls:
            for cell in row:
                found = re.findall(r"https?://[^\s,;\"]+", cell)
                if found:
                    urls.extend(found)
        
        pillowcase_id = None
        direct_url = None
        
        for u in urls:
            pid = extract_pillowcase_id(u)
            if pid:
                pillowcase_id = pid
                break
            lower_u = u.lower()
            if any(lower_u.endswith(ext) for ext in [".mp3", ".wav", ".m4a", ".flac", ".zip"]):
                direct_url = u
        
        track_item = {
            "era": current_era,
            "name": track_name,
            "length": track_len,
            "file_date": file_date,
            "leak_date": leak_date,
            "available_length": avail_len,
            "quality": quality,
            "notes": notes,
            "pillowcase_id": pillowcase_id,
            "direct_url": direct_url,
            "raw_links": urls,
            "is_downloadable": bool(pillowcase_id or direct_url)
        }
        
        if current_era not in eras_dict:
            eras_dict[current_era] = []
        eras_dict[current_era].append(track_item)
        
    return eras_dict


def load_album_copies_catalog(cache_dir=None, force_refresh=False):
    cache_path = os.path.join(cache_dir, "album_copies.csv") if cache_dir else None
    csv_raw = fetch_csv_with_fallback(ALBUM_COPIES_GID, cache_path=cache_path, force_refresh=force_refresh)
    
    reader = csv.reader(io.StringIO(csv_raw))
    header = None
    
    copies_dict = {}
    current_era = "General"
    
    for row in reader:
        if not row:
            continue
        if header is None:
            header = [clean_text(h).lower() for h in row]
            continue
        
        era_cell = clean_text(row[0]) if len(row) > 0 else ""
        if era_cell and not era_cell.isdigit():
            current_era = era_cell
            
        copy_name = clean_text(row[1]) if len(row) > 1 else ""
        if not copy_name:
            continue
            
        notes = clean_text(row[2]) if len(row) > 2 else ""
        copy_len = clean_text(row[3]) if len(row) > 3 else ""
        file_date = clean_text(row[4]) if len(row) > 4 else ""
        avail_len = clean_text(row[5]) if len(row) > 5 else ""
        quality = clean_text(row[6]) if len(row) > 6 else ""
        links_cell = row[7] if len(row) > 7 else ""
        
        urls = re.findall(r"https?://[^\s,;\"]+", links_cell)
        if not urls:
            for cell in row:
                found = re.findall(r"https?://[^\s,;\"]+", cell)
                if found:
                    urls.extend(found)
                    
        pillowcase_id = None
        direct_url = None
        for u in urls:
            pid = extract_pillowcase_id(u)
            if pid:
                pillowcase_id = pid
                break
            lower_u = u.lower()
            if any(lower_u.endswith(ext) for ext in [".mp3", ".wav", ".m4a", ".flac", ".zip"]):
                direct_url = u
                
        copy_item = {
            "era": current_era,
            "name": copy_name,
            "length": copy_len,
            "file_date": file_date,
            "available_length": avail_len,
            "quality": quality,
            "notes": notes,
            "pillowcase_id": pillowcase_id,
            "direct_url": direct_url,
            "raw_links": urls,
            "is_downloadable": bool(pillowcase_id or direct_url)
        }
        
        key = f"{current_era} - {copy_name}"
        if key not in copies_dict:
            copies_dict[key] = []
        copies_dict[key].append(copy_item)
        
    return copies_dict
