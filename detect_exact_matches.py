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


def _build_pair_fields(idx: int, item: dict, cand: dict) -> dict:
    pts = cand.get("pts") or cand.get("breakdown") or {}
    score = round(float(cand.get("score") or 0.0), 2)
    conf = str(cand.get("confidence") or item.get("confidence") or "EXACT").strip().upper()
    tp_dur = str(cand.get("duration") or "").strip()
    tp_date = str(cand.get("upload_date") or "").strip()
    tp_dur_date = " / ".join(x for x in (tp_dur, tp_date) if x)
    return {
        f"studio_url-{idx}": str(item.get("url") or ""),
        f"studio_thumbnail-{idx}": str(item.get("image") or ""),
        f"studio_title-{idx}": str(item.get("title") or ""),
        f"studio_models-{idx}": list(item.get("models") or []),
        f"studio_subsite-{idx}": _extract_subsite(item),
        f"studio_duration-{idx}": str(item.get("duration") or ""),
        f"studio_upload_date-{idx}": str(item.get("date") or ""),
        f"3rdparty_url-{idx}": str(cand.get("url") or ""),
        f"3rdparty_models-{idx}": list(cand.get("models") or []),
        f"3rdparty_title-{idx}": str(cand.get("title") or ""),
        f"3rdparty_thumbnail-{idx}": str(cand.get("thumbnail") or ""),
        f"3rdparty_duration_upload_date-{idx}": tp_dur_date,
        f"match_rates-{idx}": {
            "models": _fmt_rate(pts.get("models"), 35.0),
            "upload_date": _fmt_rate(pts.get("date"), 30.0),
            "duration": _fmt_rate(pts.get("duration"), 30.0),
            "title": _fmt_rate(pts.get("title"), 30.0),
            "thumbnail": _fmt_rate(pts.get("thumbnail", pts.get("image")), 25.0),
            "total_score": score,
            "confidence": conf,
        },
    }


def _extract_existing_pairs(row: dict) -> tuple[str, list[dict]]:
    """Extract (studio_url, list_of_pair_dicts) from either new (-1/-2) or legacy row format."""
    pairs: list[dict] = []
    # Check numbered format: studio_url-1, studio_url-2, ...
    i = 1
    while f"studio_url-{i}" in row or f"3rdparty_url-{i}" in row:
        pairs.append({
            "studio_url": row.get(f"studio_url-{i}", ""),
            "studio_thumbnail": row.get(f"studio_thumbnail-{i}", ""),
            "studio_title": row.get(f"studio_title-{i}", ""),
            "studio_models": row.get(f"studio_models-{i}") or [],
            "studio_subsite": row.get(f"studio_subsite-{i}", ""),
            "studio_duration": row.get(f"studio_duration-{i}", ""),
            "studio_upload_date": row.get(f"studio_upload_date-{i}", ""),
            "3rdparty_url": row.get(f"3rdparty_url-{i}", ""),
            "3rdparty_models": row.get(f"3rdparty_models-{i}") or [],
            "3rdparty_title": row.get(f"3rdparty_title-{i}", ""),
            "3rdparty_thumbnail": row.get(f"3rdparty_thumbnail-{i}", ""),
            "3rdparty_duration_upload_date": row.get(f"3rdparty_duration_upload_date-{i}", ""),
            "match_rates": row.get(f"match_rates-{i}") or {},
        })
        i += 1
    if pairs:
        return str(pairs[0].get("studio_url") or "").strip(), pairs
    # Legacy single-entry format fallback
    u = str(row.get("studio_url") or "").strip()
    if u:
        pairs.append({
            "studio_url": u,
            "studio_thumbnail": row.get("studio_thumbnail", ""),
            "studio_title": row.get("studio_title", ""),
            "studio_models": row.get("models") or [],
            "studio_subsite": row.get("studio_subsite", ""),
            "studio_duration": row.get("runtime", ""),
            "studio_upload_date": row.get("studio_upload_date", ""),
            "3rdparty_url": row.get("download_url", ""),
            "3rdparty_models": [],
            "3rdparty_title": "",
            "3rdparty_thumbnail": "",
            "3rdparty_duration_upload_date": "",
            "match_rates": row.get("match_rates") or {},
        })
    return u, pairs


def _assemble_row(slno: int, pairs: list[dict]) -> dict:
    out: dict = {"slno": slno}
    for idx, p in enumerate(pairs, 1):
        out[f"studio_url-{idx}"] = p.get("studio_url", "")
        out[f"studio_thumbnail-{idx}"] = p.get("studio_thumbnail", "")
        out[f"studio_title-{idx}"] = p.get("studio_title", "")
        out[f"studio_models-{idx}"] = p.get("studio_models") or []
        out[f"studio_subsite-{idx}"] = p.get("studio_subsite", "")
        out[f"studio_duration-{idx}"] = p.get("studio_duration", "")
        out[f"studio_upload_date-{idx}"] = p.get("studio_upload_date", "")
        out[f"3rdparty_url-{idx}"] = p.get("3rdparty_url", "")
        out[f"3rdparty_models-{idx}"] = p.get("3rdparty_models") or []
        out[f"3rdparty_title-{idx}"] = p.get("3rdparty_title", "")
        out[f"3rdparty_thumbnail-{idx}"] = p.get("3rdparty_thumbnail", "")
        out[f"3rdparty_duration_upload_date-{idx}"] = p.get("3rdparty_duration_upload_date", "")
        out[f"match_rates-{idx}"] = p.get("match_rates") or {}
    return out


def _format_voedatabase_json(rows: list[dict]) -> str:
    """Format rows in clean grouped -1 / -2 ... JSON format."""
    if not rows:
        return "[]\n"
    j = lambda v: json.dumps(v, ensure_ascii=False)
    blocks: list[str] = []
    for r in rows:
        lines = [f'  "slno": {j(r["slno"])}']
        i = 1
        while f"studio_url-{i}" in r:
            lines.append(
                f'  "studio_url-{i}": {j(r[f"studio_url-{i}"])},\n'
                f'  "studio_thumbnail-{i}": {j(r[f"studio_thumbnail-{i}"])},\n'
                f'  "studio_title-{i}": {j(r[f"studio_title-{i}"])},\n'
                f'  "studio_models-{i}": {j(r[f"studio_models-{i}"])}, "studio_subsite-{i}": {j(r[f"studio_subsite-{i}"])},\n'
                f'  "studio_duration-{i}": {j(r[f"studio_duration-{i}"])}, "studio_upload_date-{i}": {j(r[f"studio_upload_date-{i}"])},\n'
                f'  "3rdparty_url-{i}": {j(r[f"3rdparty_url-{i}"])},\n'
                f'  "3rdparty_models-{i}": {j(r[f"3rdparty_models-{i}"])},\n'
                f'  "3rdparty_title-{i}": {j(r[f"3rdparty_title-{i}"])},\n'
                f'  "3rdparty_thumbnail-{i}": {j(r[f"3rdparty_thumbnail-{i}"])},\n'
                f'  "3rdparty_duration_upload_date-{i}": {j(r[f"3rdparty_duration_upload_date-{i}"])},\n'
                f'  "match_rates-{i}": {j(r[f"match_rates-{i}"])}'
            )
            i += 1
        blocks.append("{\n" + ",\n\n".join(lines) + "\n}")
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
    # Preserve existing entries from previous runs (grouped by studio_url -> list of 3rd-party pairs)
    exact_pairs_by_url: dict[str, list[dict]] = {}
    for r in _load_existing_json_list(output_path):
        u, pairs = _extract_existing_pairs(r)
        if u and pairs:
            exact_pairs_by_url[u] = pairs

    unmatched_by_url: dict[str, dict] = {}
    if unmatched_path is not None:
        for r in _load_existing_json_list(unmatched_path):
            u = str(r.get("studio_url") or "").strip()
            if u and u not in exact_pairs_by_url:
                unmatched_by_url[u] = r

    # Merge new run results (supporting multiple 3rd-party matches per studio scene)
    for it in items:
        conf = str(it.get("confidence") or "").strip().upper()
        studio_url = str(it.get("url") or "").strip()
        if not studio_url:
            continue
        if it.get("status") == "matched":
            cands = [c for c in (it.get("candidates") or []) if c.get("strict_ok") and c.get("url")]
            if not cands and it.get("best_match"):
                cands = [it["best_match"]]
            existing_pairs = exact_pairs_by_url.get(studio_url, [])
            by_tp = {str(p.get("3rdparty_url") or "").strip(): p for p in existing_pairs if p.get("3rdparty_url")}
            for cand in cands:
                tp_url = str(cand.get("url") or "").strip()
                if not tp_url:
                    continue
                pf = _build_pair_fields(1, it, cand)
                by_tp[tp_url] = {
                    "studio_url": pf["studio_url-1"],
                    "studio_thumbnail": pf["studio_thumbnail-1"],
                    "studio_title": pf["studio_title-1"],
                    "studio_models": pf["studio_models-1"],
                    "studio_subsite": pf["studio_subsite-1"],
                    "studio_duration": pf["studio_duration-1"],
                    "studio_upload_date": pf["studio_upload_date-1"],
                    "3rdparty_url": pf["3rdparty_url-1"],
                    "3rdparty_models": pf["3rdparty_models-1"],
                    "3rdparty_title": pf["3rdparty_title-1"],
                    "3rdparty_thumbnail": pf["3rdparty_thumbnail-1"],
                    "3rdparty_duration_upload_date": pf["3rdparty_duration_upload_date-1"],
                    "match_rates": pf["match_rates-1"],
                }
            if by_tp:
                exact_pairs_by_url[studio_url] = list(by_tp.values())
                unmatched_by_url.pop(studio_url, None)
        else:
            if studio_url in exact_pairs_by_url:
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

    rows = [_assemble_row(idx, pairs) for idx, pairs in enumerate(exact_pairs_by_url.values(), 1)]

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

    raw_sites = args.match_sites.strip() or args.match_site.strip() or "all"
    match_sites = [s.strip() for s in raw_sites.split(",") if s.strip()]

    queries, scope_label = moa.collect_audit_queries(
        studio_single=args.studio,
        studios_multi=args.studios,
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
