#!/usr/bin/env python3
"""Exact-Match Studio URL <-> 3rd-Party URL Detector.

Detects ONLY exact matches (status == "matched" and confidence == "EXACT")
between studio URLs and 3rd-party URLs from dailysitemap/*.json databases,
and saves the results in the exact same JSON format as voedatabase.json.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import match_only_audit as moa  # noqa: E402


def _fmt_rate(val, max_val: float) -> str:
    try:
        num = round(float(val or 0.0), 1)
    except Exception:
        num = 0.0
    return f"{num:.1f}/{max_val:.1f}"


def _extract_subsite(item: dict) -> str:
    sub = str(item.get("subsite") or item.get("studio_subsite") or "").strip()
    if sub:
        return sub
    title = str(item.get("title") or "").strip()
    if " in " in title:
        return title.rsplit(" in ", 1)[1].strip()
    return ""


def _build_voedatabase_entry(slno: int, item: dict) -> dict:
    best = item.get("best_match") or {}
    pts = best.get("pts") or best.get("breakdown") or {}
    score = round(float(best.get("score") or 0.0), 2)
    conf = str(item.get("confidence") or best.get("confidence") or "EXACT").strip().upper()
    return {
        "slno": slno,
        "studio_url": str(item.get("url") or ""),
        "studio_thumbnail": str(item.get("image") or ""),
        "download_url": str(item.get("match_url") or best.get("url") or ""),
        "studio_title": str(item.get("title") or ""),
        "models": list(item.get("models") or []),
        "studio_subsite": _extract_subsite(item),
        "runtime": str(item.get("duration") or ""),
        "match_rates": {
            "models": _fmt_rate(pts.get("models"), 35.0),
            "upload_date": _fmt_rate(pts.get("date"), 30.0),
            "duration": _fmt_rate(pts.get("duration"), 30.0),
            "title": _fmt_rate(pts.get("title"), 30.0),
            "thumbnail": _fmt_rate(pts.get("thumbnail", pts.get("image")), 25.0),
            "total_score": score,
            "confidence": conf,
        },
        "studio_upload_date": str(item.get("date") or ""),
    }


def _format_voedatabase_json(rows: list[dict]) -> str:
    """Format rows to match voedatabase.json style (without file_size, max_resolution, voe_link)."""
    if not rows:
        return "[]\n"
    j = lambda v: json.dumps(v, ensure_ascii=False)
    blocks: list[str] = []
    for r in rows:
        blocks.append(
            "{\n"
            f'  "slno": {j(r["slno"])},\n'
            f'  "studio_url": {j(r["studio_url"])},\n'
            f'  "studio_thumbnail": {j(r["studio_thumbnail"])}, "download_url": {j(r["download_url"])},\n'
            f'  "studio_title": {j(r["studio_title"])},\n'
            f'  "models": {j(r["models"])}, "studio_subsite": {j(r["studio_subsite"])},\n'
            f'  "runtime": {j(r["runtime"])},\n'
            f'  "match_rates": {j(r["match_rates"])},\n'
            f'  "studio_upload_date": {j(r["studio_upload_date"])}\n'
            "}"
        )
    return "[\n" + ",\n".join(blocks) + "\n]\n"


def _load_existing_json_list(path: Path | None) -> list[dict]:
    if path is None or not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def write_exact_matches_json(items: list[dict], output_path: Path, unmatched_path: Path | None = None) -> tuple[int, int]:
    # Preserve existing entries from previous runs
    exact_by_url: dict[str, dict] = {}
    for r in _load_existing_json_list(output_path):
        u = str(r.get("studio_url") or "").strip()
        if u:
            exact_by_url[u] = r

    unmatched_by_url: dict[str, dict] = {}
    if unmatched_path is not None:
        for r in _load_existing_json_list(unmatched_path):
            u = str(r.get("studio_url") or "").strip()
            if u and u not in exact_by_url:
                unmatched_by_url[u] = r

    # Merge new run results
    for it in items:
        conf = str(it.get("confidence") or "").strip().upper()
        studio_url = str(it.get("url") or "").strip()
        if not studio_url:
            continue
        if it.get("status") == "matched":
            exact_by_url[studio_url] = _build_voedatabase_entry(len(exact_by_url) + 1, it)
            unmatched_by_url.pop(studio_url, None)
        else:
            if studio_url in exact_by_url:
                continue
            best = it.get("best_match") or {}
            unmatched_by_url[studio_url] = {
                "slno": len(unmatched_by_url) + 1,
                "studio_url": studio_url,
                "studio_title": str(it.get("title") or ""),
                "models": list(it.get("models") or []),
                "studio_subsite": _extract_subsite(it),
                "runtime": str(it.get("duration") or ""),
                "studio_upload_date": str(it.get("date") or ""),
                "studio_thumbnail": str(it.get("image") or ""),
                "best_match_url": str(best.get("url") or ""),
                "total_score": round(float(best.get("score") or 0.0), 2),
                "confidence": conf or "UNMATCHED",
                "status": str(it.get("status") or "unmatched"),
                "reason": str(it.get("reason") or ""),
            }

    rows = list(exact_by_url.values())
    for idx, r in enumerate(rows, 1):
        r["slno"] = idx

    unmatched_rows = list(unmatched_by_url.values())
    for idx, r in enumerate(unmatched_rows, 1):
        r["slno"] = idx

    output_path.write_text(_format_voedatabase_json(rows), encoding="utf-8")
    if unmatched_path is not None:
        unmatched_path.write_text(json.dumps(unmatched_rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(
            f"[adultdetector] Saved {len(rows)} matched -> {output_path} | "
            f"{len(unmatched_rows)} unmatched -> {unmatched_path}",
            flush=True,
        )
    else:
        print(f"[adultdetector] Saved {len(rows)} matched -> {output_path}", flush=True)
    return len(rows), len(unmatched_rows)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Detect ONLY exact matches between studio URLs and 3rd-party URLs (voedatabase.json format)"
    )
    ap.add_argument("--studio", default="queue", help="Input source: 'queue', single studio name, or 'all'")
    ap.add_argument("--studios", default="", help="Optional comma-separated studios (overrides --studio)")
    ap.add_argument("--urls", default="", help="Optional selected studio URLs (comma/space separated)")
    ap.add_argument("--models", default="", help="Optional comma-separated model filter")
    ap.add_argument("--match-site", default="all", help="Single target site .json database (or 'all')")
    ap.add_argument("--match-sites", default="", help="Optional comma-separated .json databases")
    ap.add_argument("--max-urls", type=int, default=30, help="Max studio scenes to check (0 = up to 5000)")
    ap.add_argument("--batch-size", type=int, default=0, help="0 = single super-fast pass over all sitemaps (default). >0 = split into batches")
    ap.add_argument("--min-score", type=float, default=85.0, help="Strict minimum match score (default: 85.0)")
    ap.add_argument("--top", type=int, default=5, help="Top candidates to evaluate per scene (default: 5 for speed)")
    ap.add_argument("--skip-uploaded", action="store_true", help="Skip URLs in completed_voe_uploaded_urls.txt")
    ap.add_argument("--no-thumbs", action="store_true", help="Skip live thumbnail comparison (super fast)")
    ap.add_argument("--dir", type=Path, default=ROOT, help="Repository root containing dailysitemap/ and _adultinfo/")
    ap.add_argument("--output", type=Path, default=ROOT / "exact_matches.json", help="Output JSON file path for exact matches")
    ap.add_argument("--unmatched-output", type=Path, default=ROOT / "unmatche.json", help="Output JSON file path for unmatched scenes")
    args = ap.parse_args()

    raw_sites = args.match_sites.strip() or args.match_site.strip() or "all"
    match_sites = [s.strip() for s in raw_sites.split(",") if s.strip()]

    queries, scope_label = moa.collect_audit_queries(
        studio_single=args.studio,
        studios_multi=args.studios,
        custom_urls=args.urls,
        filter_models=args.models,
        max_urls=args.max_urls if args.max_urls > 0 else 5000,
        skip_uploaded=args.skip_uploaded,
        root=args.dir,
    )
    total_q = len(queries)
    if total_q == 0:
        write_exact_matches_json([], args.output, args.unmatched_output)
        print("[adultdetector] No studio scenes to check.", flush=True)
        return 0

    bsz = total_q if int(args.batch_size or 0) <= 0 else max(10, int(args.batch_size))
    print(
        f"[adultdetector] Collected {total_q} scene(s) | Scope: {scope_label} | "
        f"mode={'SINGLE-PASS' if bsz >= total_q else f'batch={bsz}'} | "
        f"thumbs={'OFF (fast)' if args.no_thumbs else 'ON'} | top_k={args.top}",
        flush=True,
    )

    all_items: list[dict] = []
    t_all = time.perf_counter()
    for start in range(0, total_q, bsz):
        batch = queries[start : start + bsz]
        b_no = (start // bsz) + 1
        b_tot = (total_q + bsz - 1) // bsz
        if b_tot > 1:
            print(f"\n========== BATCH {b_no}/{b_tot} ({start + 1}-{start + len(batch)} of {total_q}) ==========", flush=True)
        b_items, b_sum = moa.run_batch_match_audit(
            queries=batch,
            json_dir=args.dir,
            match_sites=match_sites,
            strict_min_score=args.min_score,
            top_k=args.top,
            fetch_thumbs=not args.no_thumbs,
            check_streams=False,
        )
        all_items.extend(b_items)
        exact_cnt, unm_cnt = write_exact_matches_json(all_items, args.output, args.unmatched_output)
        print(
            f"[pass {b_no}/{b_tot}] done in {b_sum['elapsed_sec']}s | exact={exact_cnt}, unmatched={unm_cnt}",
            flush=True,
        )

    total_elapsed = round(time.perf_counter() - t_all, 2)
    final_exact, final_unm = write_exact_matches_json(all_items, args.output, args.unmatched_output)
    print(
        f"\n[adultdetector] DONE: {len(all_items)} scene(s) checked in {total_elapsed}s -> "
        f"{final_exact} EXACT saved to {args.output}, {final_unm} unmatched saved to {args.unmatched_output}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
