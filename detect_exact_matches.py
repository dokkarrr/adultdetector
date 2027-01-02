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

STUDIO_BY_NUM: dict[int, str] = {
    1: "naughtyamerica",
    2: "brazzers",
    3: "vixen",
    4: "bellesa",
    5: "bellesahouse",
    6: "nubilefilms",
    7: "nubilesporn",
    8: "blacked",
    9: "blackedraw",
    10: "tushy",
    11: "tushyraw",
    12: "deeper",
    13: "slayed",
    14: "milfy",
    15: "wifey",
    16: "realitykings",
    17: "mofos",
    18: "twistys",
    19: "babes",
    20: "digitalplayground",
    21: "fakehub",
    22: "sexyhub",
    23: "teamskeet",
    24: "momsteachsex",
    25: "nfbusty",
    26: "girlsonlyporn",
    27: "hotcrazymess",
    28: "thatsitcomshow",
}

SITE_BY_NUM: dict[int, str] = {
    1: "fpo.xxx",
    2: "xmegadrive.com",
    3: "pornhd3x.tv",
    4: "freepornvideos.xxx",
    5: "4kporno.xxx",
    6: "eporner.com",
    7: "xozilla.com",
    8: "fullvideosporn.com",
    9: "porntrex.com",
    10: "watchporn.to",
    11: "pornx.to",
    12: "youjizz.com",
    13: "topvid.tv",
}


def _resolve_numbered_selection(raw: str, mapping: dict[int, str]) -> str:
    """Resolve '1', '1,2,5', '1-5', '1 - naughtyamerica', or plain names into comma-separated names."""
    if not raw or not raw.strip():
        return ""
    out: list[str] = []
    for part in raw.split(","):
        tok = part.strip()
        if not tok:
            continue
        low = tok.lower()
        if low in ("all", "queue"):
            out.append(low)
            continue
        # Dropdown label like "1 - naughtyamerica"
        if " - " in tok:
            left = tok.split(" - ", 1)[0].strip()
            if left.isdigit() and int(left) in mapping:
                out.append(mapping[int(left)])
                continue
        # Range like "1-5"
        if "-" in tok and tok.count("-") == 1:
            a, b = tok.split("-", 1)
            if a.strip().isdigit() and b.strip().isdigit():
                lo, hi = int(a.strip()), int(b.strip())
                for n in range(min(lo, hi), max(lo, hi) + 1):
                    if n in mapping:
                        out.append(mapping[n])
                continue
        # Single number like "1"
        if tok.isdigit() and int(tok) in mapping:
            out.append(mapping[int(tok)])
            continue
        out.append(tok)
    return ",".join(dict.fromkeys(out))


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


from urllib.parse import urlparse


def _host_key(url: str) -> str:
    host = (urlparse(url or "").hostname or "").lower()
    for pfx in ("www.", "www9.", "www2.", "www3.", "m."):
        if host.startswith(pfx):
            host = host[len(pfx):]
    return host or (url or "").strip().lower()


def _dedupe_tp_list(tp_list: list[dict]) -> list[dict]:
    """Deduplicate by exact 3rd-party URL (same domain with different URLs is allowed)."""
    by_url: dict[str, dict] = {}
    for tp in tp_list:
        u = str(tp.get("3rdparty_url") or "").strip()
        if not u:
            continue
        uk = u.rstrip("/").lower()
        sc = float((tp.get("match_rates") or {}).get("total_score") or 0.0)
        cur = by_url.get(uk)
        if cur is None or sc > float((cur.get("match_rates") or {}).get("total_score") or 0.0):
            by_url[uk] = tp
    return sorted(
        by_url.values(),
        key=lambda x: float((x.get("match_rates") or {}).get("total_score") or 0.0),
        reverse=True,
    )


def _extract_existing_scene(row: dict) -> tuple[str, dict, list[dict]]:
    """Extract (studio_url, studio_info, tp_list) from any format (new studio-once, -1/-2, or legacy)."""
    studio_url = str(row.get("studio_url") or row.get("studio_url-1") or "").strip()
    studio_info = {
        "studio_url": studio_url,
        "studio_thumbnail": row.get("studio_thumbnail", row.get("studio_thumbnail-1", "")),
        "studio_title": row.get("studio_title", row.get("studio_title-1", "")),
        "studio_models": row.get("studio_models") or row.get("studio_models-1") or row.get("models") or [],
        "studio_subsite": row.get("studio_subsite", row.get("studio_subsite-1", "")),
        "studio_duration": row.get("studio_duration", row.get("studio_duration-1", row.get("runtime", ""))),
        "studio_upload_date": row.get("studio_upload_date", row.get("studio_upload_date-1", "")),
    }
    tp_list: list[dict] = []
    i = 1
    while f"3rdparty_url-{i}" in row:
        tp_list.append({
            "3rdparty_url": row.get(f"3rdparty_url-{i}", ""),
            "3rdparty_models": row.get(f"3rdparty_models-{i}") or [],
            "3rdparty_title": row.get(f"3rdparty_title-{i}", ""),
            "3rdparty_thumbnail": row.get(f"3rdparty_thumbnail-{i}", ""),
            "3rdparty_duration_upload_date": row.get(f"3rdparty_duration_upload_date-{i}", ""),
            "match_rates": row.get(f"match_rates-{i}") or {},
        })
        i += 1
    if not tp_list and row.get("download_url"):
        tp_list.append({
            "3rdparty_url": row.get("download_url", ""),
            "3rdparty_models": [],
            "3rdparty_title": "",
            "3rdparty_thumbnail": "",
            "3rdparty_duration_upload_date": "",
            "match_rates": row.get("match_rates") or {},
        })
    return studio_url, studio_info, _dedupe_tp_list(tp_list)


def _assemble_row(slno: int, studio_info: dict, tp_list: list[dict]) -> dict:
    out: dict = {
        "slno": slno,
        "studio_url": studio_info.get("studio_url", ""),
        "studio_thumbnail": studio_info.get("studio_thumbnail", ""),
        "studio_title": studio_info.get("studio_title", ""),
        "studio_models": studio_info.get("studio_models") or [],
        "studio_subsite": studio_info.get("studio_subsite", ""),
        "studio_duration": studio_info.get("studio_duration", ""),
        "studio_upload_date": studio_info.get("studio_upload_date", ""),
    }
    for idx, tp in enumerate(_dedupe_tp_list(tp_list), 1):
        out[f"3rdparty_url-{idx}"] = tp.get("3rdparty_url", "")
        out[f"3rdparty_models-{idx}"] = tp.get("3rdparty_models") or []
        out[f"3rdparty_title-{idx}"] = tp.get("3rdparty_title", "")
        out[f"3rdparty_thumbnail-{idx}"] = tp.get("3rdparty_thumbnail", "")
        out[f"3rdparty_duration_upload_date-{idx}"] = tp.get("3rdparty_duration_upload_date", "")
        out[f"match_rates-{idx}"] = tp.get("match_rates") or {}
    return out


def _format_voedatabase_json(rows: list[dict]) -> str:
    """Format rows with studio info once + numbered 3rdparty_url-1, 3rdparty_url-2, ..."""
    if not rows:
        return "[]\n"
    j = lambda v: json.dumps(v, ensure_ascii=False)
    blocks: list[str] = []
    for r in rows:
        parts = [
            f'  "slno": {j(r["slno"])},\n'
            f'  "studio_url": {j(r["studio_url"])},\n'
            f'  "studio_thumbnail": {j(r["studio_thumbnail"])},\n'
            f'  "studio_title": {j(r["studio_title"])},\n'
            f'  "studio_models": {j(r["studio_models"])}, "studio_subsite": {j(r["studio_subsite"])},\n'
            f'  "studio_duration": {j(r["studio_duration"])}, "studio_upload_date": {j(r["studio_upload_date"])}'
        ]
        i = 1
        while f"3rdparty_url-{i}" in r:
            parts.append(
                f'  "3rdparty_url-{i}": {j(r[f"3rdparty_url-{i}"])},\n'
                f'  "3rdparty_models-{i}": {j(r[f"3rdparty_models-{i}"])},\n'
                f'  "3rdparty_title-{i}": {j(r[f"3rdparty_title-{i}"])},\n'
                f'  "3rdparty_thumbnail-{i}": {j(r[f"3rdparty_thumbnail-{i}"])},\n'
                f'  "3rdparty_duration_upload_date-{i}": {j(r[f"3rdparty_duration_upload_date-{i}"])},\n'
                f'  "match_rates-{i}": {j(r[f"match_rates-{i}"])}'
            )
            i += 1
        blocks.append("{\n" + ",\n\n".join(parts) + "\n}")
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
    # Preserve existing entries from previous runs (studio_url -> (studio_info, tp_list))
    exact_by_url: dict[str, tuple[dict, list[dict]]] = {}
    for r in _load_existing_json_list(output_path):
        u, s_info, tp_list = _extract_existing_scene(r)
        if u and tp_list:
            if u in exact_by_url:
                exact_by_url[u] = (s_info, _dedupe_tp_list(exact_by_url[u][1] + tp_list))
            else:
                exact_by_url[u] = (s_info, tp_list)

    unmatched_by_url: dict[str, dict] = {}
    if unmatched_path is not None:
        for r in _load_existing_json_list(unmatched_path):
            u = str(r.get("studio_url") or "").strip()
            if u and u not in exact_by_url:
                unmatched_by_url[u] = r

    # Merge new run results (studio stored ONCE, 1 best match per 3rd-party host)
    for it in items:
        conf = str(it.get("confidence") or "").strip().upper()
        studio_url = str(it.get("url") or "").strip()
        if not studio_url:
            continue
        if it.get("status") == "matched":
            cands = [c for c in (it.get("candidates") or []) if c.get("strict_ok") and c.get("url")]
            if not cands and it.get("best_match"):
                cands = [it["best_match"]]
            s_info = {
                "studio_url": studio_url,
                "studio_thumbnail": str(it.get("image") or ""),
                "studio_title": str(it.get("title") or ""),
                "studio_models": list(it.get("models") or []),
                "studio_subsite": _extract_subsite(it),
                "studio_duration": str(it.get("duration") or ""),
                "studio_upload_date": str(it.get("date") or ""),
            }
            existing_tps = exact_by_url[studio_url][1] if studio_url in exact_by_url else []
            new_tps: list[dict] = []
            for cand in cands:
                tp_url = str(cand.get("url") or "").strip()
                if not tp_url:
                    continue
                pts = cand.get("pts") or cand.get("breakdown") or {}
                score = round(float(cand.get("score") or 0.0), 2)
                c_conf = str(cand.get("confidence") or conf or "EXACT").strip().upper()
                tp_dur = str(cand.get("duration") or "").strip()
                tp_date = str(cand.get("upload_date") or "").strip()
                new_tps.append({
                    "3rdparty_url": tp_url,
                    "3rdparty_models": list(cand.get("models") or []),
                    "3rdparty_title": str(cand.get("title") or ""),
                    "3rdparty_thumbnail": str(cand.get("thumbnail") or ""),
                    "3rdparty_duration_upload_date": " / ".join(x for x in (tp_dur, tp_date) if x),
                    "match_rates": {
                        "models": _fmt_rate(pts.get("models"), 35.0),
                        "upload_date": _fmt_rate(pts.get("date"), 30.0),
                        "duration": _fmt_rate(pts.get("duration"), 30.0),
                        "title": _fmt_rate(pts.get("title"), 30.0),
                        "thumbnail": _fmt_rate(pts.get("thumbnail", pts.get("image")), 25.0),
                        "total_score": score,
                        "confidence": c_conf,
                    },
                })
            merged_tps = _dedupe_tp_list(existing_tps + new_tps)
            if merged_tps:
                exact_by_url[studio_url] = (s_info, merged_tps)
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

    rows = [_assemble_row(idx, s_info, tps) for idx, (s_info, tps) in enumerate(exact_by_url.values(), 1)]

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
    ap.add_argument("--max-urls", type=int, default=0, help="Max studio scenes to check (0 = ALL / unlimited)")
    ap.add_argument("--batch-size", type=int, default=0, help="0 = single super-fast pass over all sitemaps (default). >0 = split into batches")
    ap.add_argument("--min-score", type=float, default=85.0, help="Strict minimum match score (default: 85.0)")
    ap.add_argument("--top", type=int, default=5, help="Top candidates to evaluate per scene (default: 5 for speed)")
    ap.add_argument("--skip-uploaded", action="store_true", help="Skip URLs in completed_voe_uploaded_urls.txt")
    ap.add_argument("--no-thumbs", action="store_true", help="Skip live thumbnail comparison (super fast)")
    ap.add_argument("--dir", type=Path, default=ROOT, help="Repository root containing dailysitemap/ and _adultinfo/")
    ap.add_argument("--output", type=Path, default=ROOT / "exact_matches.json", help="Output JSON file path for exact matches")
    ap.add_argument("--unmatched-output", type=Path, default=ROOT / "unmatche.json", help="Output JSON file path for unmatched scenes")
    args = ap.parse_args()

    resolved_studio = _resolve_numbered_selection(args.studio, STUDIO_BY_NUM) or "queue"
    resolved_studios = _resolve_numbered_selection(args.studios, STUDIO_BY_NUM)
    raw_sites = _resolve_numbered_selection(args.match_sites.strip() or args.match_site.strip() or "all", SITE_BY_NUM) or "all"
    match_sites = [s.strip() for s in raw_sites.split(",") if s.strip()]

    queries, scope_label = moa.collect_audit_queries(
        studio_single=resolved_studio,
        studios_multi=resolved_studios,
        custom_urls=args.urls,
        filter_models=args.models,
        max_urls=args.max_urls if args.max_urls > 0 else 10_000_000,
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
