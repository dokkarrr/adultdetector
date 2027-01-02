#!/usr/bin/env python3
"""Fast resumable scraper for topvid.tv -> dailysitemap/topvid.tv.json (fpo1.json format).

Extracts for every video:
  - no, title, url, scene_id
  - upload_date (e.g. '30 dec 2026'), lastmod ('2026-12-30')
  - duration (seconds string, e.g. '2374')
  - host ('topvid.tv'), main_network, subsite
  - models (list of exact model names)
  - thumbnail
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import json
from pathlib import Path
import re
import time
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
DEFAULT_OUT = ROOT / "dailysitemap" / "topvid.tv.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

MONTHS_LOWER = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def _dur_to_seconds(raw: str) -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    if s.isdigit():
        return s
    # ISO 8601 PT#H#M#S
    m_iso = re.match(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", s, re.I)
    if m_iso:
        h = int(m_iso.group(1) or 0)
        mi = int(m_iso.group(2) or 0)
        sec = int(m_iso.group(3) or 0)
        tot = h * 3600 + mi * 60 + sec
        return str(tot) if tot > 0 else ""
    # HH:MM:SS or MM:SS
    parts = s.split(":")
    if all(p.strip().isdigit() for p in parts) and len(parts) in (2, 3):
        nums = [int(p.strip()) for p in parts]
        tot = nums[0] * 3600 + nums[1] * 60 + nums[2] if len(nums) == 3 else nums[0] * 60 + nums[1]
        return str(tot) if tot > 0 else ""
    return ""


def _parse_iso_date(raw: str) -> tuple[str, str]:
    """Return (upload_date like '30 dec 2026', lastmod like '2026-12-30')."""
    s = str(raw or "").strip()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if not m:
        return "", ""
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        dt = datetime(y, mo, d)
        return f"{dt.day} {MONTHS_LOWER[dt.month - 1]} {dt.year}", f"{dt.year:04d}-{dt.month:02d}-{dt.day:02d}"
    except Exception:
        return "", ""


def _extract_scene_id(thumb: str) -> str:
    m = re.search(r"/images/(\d+)/", thumb or "")
    return m.group(1) if m else ""


def _fetch_listing_page(base_url: str, page: int) -> list[dict]:
    sep = "&" if "?" in base_url else "?"
    url = f"{base_url}{sep}page={page}" if page > 1 else base_url
    try:
        r = requests.get(url, headers=HEADERS, timeout=20)
        if r.status_code != 200:
            return []
    except Exception:
        return []
    soup = BeautifulSoup(r.text, "html.parser")
    cards: list[dict] = []
    for art in soup.select("article.movie-item"):
        a = art.find("a", href=True)
        if not a:
            continue
        vurl = urljoin("https://topvid.tv/", a["href"].strip())
        if not vurl.startswith("https://topvid.tv/"):
            continue
        img = art.select_one("img.main-image") or art.find("img")
        title = (img.get("alt") if img else "") or a.get("title") or ""
        thumb = (img.get("data-src") or img.get("src") or "") if img else ""
        if thumb.startswith("data:"):
            thumb = ""
        dur_el = art.select_one(".duration")
        dur_sec = _dur_to_seconds(dur_el.get_text(strip=True) if dur_el else "")
        cat_el = art.select_one(".title-model-cat")
        subsite = cat_el.get_text(" ", strip=True) if cat_el else ""
        cards.append({
            "title": title.strip(),
            "url": vurl,
            "scene_id": _extract_scene_id(thumb),
            "duration": dur_sec,
            "subsite": subsite,
            "thumbnail": thumb,
        })
    return cards


def _enrich_video_page(card: dict) -> dict:
    vurl = card["url"]
    rec = {
        "no": 0,
        "title": card.get("title", ""),
        "url": vurl,
        "scene_id": card.get("scene_id", ""),
        "upload_date": "",
        "lastmod": "",
        "duration": card.get("duration", ""),
        "host": "topvid.tv",
        "main_network": "",
        "subsite": card.get("subsite", ""),
        "models": [],
        "thumbnail": card.get("thumbnail", ""),
    }
    try:
        r = requests.get(vurl, headers=HEADERS, timeout=20)
        if r.status_code != 200:
            return rec
        soup = BeautifulSoup(r.text, "html.parser")

        # JSON-LD VideoObject
        for ld in soup.find_all("script", type="application/ld+json"):
            try:
                obj = json.loads(ld.string or "")
                if isinstance(obj, list):
                    obj = obj[0] if obj else {}
                if isinstance(obj, dict):
                    if obj.get("name") and not rec["title"]:
                        rec["title"] = str(obj["name"]).strip()
                    if obj.get("thumbnailUrl") and not rec["thumbnail"]:
                        rec["thumbnail"] = str(obj["thumbnailUrl"]).strip()
                    if obj.get("duration") and not rec["duration"]:
                        rec["duration"] = _dur_to_seconds(str(obj["duration"]))
                    dp = obj.get("datePublished") or obj.get("uploadDate") or ""
                    if dp:
                        ud, lm = _parse_iso_date(str(dp))
                        if ud:
                            rec["upload_date"] = ud
                            rec["lastmod"] = lm
            except Exception:
                pass

        # Fallback og:image / og:title
        if not rec["thumbnail"]:
            og_img = soup.find("meta", property="og:image")
            if og_img and og_img.get("content"):
                rec["thumbnail"] = og_img["content"].strip()
        if not rec["scene_id"]:
            rec["scene_id"] = _extract_scene_id(rec["thumbnail"])
        if not rec["title"]:
            h1 = soup.find("h1")
            if h1:
                rec["title"] = h1.get_text(" ", strip=True)

        # Networks: first /network/ link = main_network, second = subsite
        nets: list[str] = []
        for a in soup.select('a[href*="/network/"]'):
            txt = a.get_text(" ", strip=True)
            if txt and txt not in nets:
                nets.append(txt)
        if nets:
            rec["main_network"] = nets[0]
            if len(nets) >= 2:
                rec["subsite"] = nets[1]
            elif not rec["subsite"]:
                rec["subsite"] = nets[0]

        # Models: /model/ links
        models: list[str] = []
        for a in soup.select('a[href*="/model/"]'):
            txt = a.get_text(" ", strip=True)
            if txt and txt not in models:
                models.append(txt)
        rec["models"] = models
    except Exception:
        pass
    return rec


def _load_existing(path: Path) -> dict[str, dict]:
    by_url: dict[str, dict] = {}
    if not path.is_file():
        return by_url
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            for r in data:
                u = str(r.get("url") or "").strip()
                if u:
                    by_url[u] = r
    except Exception:
        pass
    return by_url


def _write_fpo_format(records: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Sort newest lastmod first
    records.sort(key=lambda r: (str(r.get("lastmod") or ""), str(r.get("scene_id") or "")), reverse=True)
    lines = ["["]
    for i, r in enumerate(records, 1):
        r["no"] = i
        comma = "," if i < len(records) else ""
        lines.append(json.dumps(r, ensure_ascii=False) + comma)
    lines.append("]")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Scrape topvid.tv into fpo1.json format")
    ap.add_argument("--source", default="hot", help="Path on topvid.tv (e.g. 'hot' or 'network/naughty-america')")
    ap.add_argument("--start-page", type=int, default=1, help="First listing page (default: 1)")
    ap.add_argument("--max-pages", type=int, default=50, help="Number of listing pages to scrape (24 videos/page)")
    ap.add_argument("--workers", type=int, default=16, help="Concurrent HTTP workers (default: 16)")
    ap.add_argument("--output", type=Path, default=DEFAULT_OUT, help="Output JSON path")
    args = ap.parse_args()

    base_url = f"https://topvid.tv/{args.source.lstrip('/')}"
    existing = _load_existing(args.output)
    print(f"[topvid] Loaded {len(existing)} existing record(s) from {args.output}", flush=True)

    t0 = time.perf_counter()
    pages = list(range(args.start_page, args.start_page + args.max_pages))
    new_cards: list[dict] = []
    seen_new: set[str] = set()

    with ThreadPoolExecutor(max_workers=min(10, args.workers)) as ex:
        futs = {ex.submit(_fetch_listing_page, base_url, p): p for p in pages}
        for fut in as_completed(futs):
            cards = fut.result() or []
            for c in cards:
                u = c["url"]
                if u not in existing and u not in seen_new:
                    seen_new.add(u)
                    new_cards.append(c)

    print(
        f"[topvid] Scanned {len(pages)} listing page(s) from {base_url} -> {len(new_cards)} new video(s) to enrich",
        flush=True,
    )

    enriched = 0
    if new_cards:
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = [ex.submit(_enrich_video_page, c) for c in new_cards]
            for fut in as_completed(futs):
                rec = fut.result()
                existing[rec["url"]] = rec
                enriched += 1
                if enriched % 100 == 0:
                    print(f"[topvid] Enriched {enriched}/{len(new_cards)} ...", flush=True)

    _write_fpo_format(list(existing.values()), args.output)
    dt = round(time.perf_counter() - t0, 2)
    print(f"[topvid] DONE in {dt}s: saved {len(existing)} total record(s) (+{enriched} new) -> {args.output}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
