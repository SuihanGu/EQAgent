# -*- coding: utf-8 -*-
"""Capture recent/real-time M>5 earthquakes and run EQ-Agent reliability discrimination.

The script reads the USGS real-time GeoJSON feed, selects events with
magnitude > 5.0 within a lookback window, gathers evidence through the
deterministic EQ-Agent pipeline, chooses the top retrieved live report as the
report under test, and runs the tri-checker. It stops after --max-events
earthquakes (default 3).

This is a live/near-real-time probe, not a ground-truth accuracy benchmark.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eq_agent.physical_constraint import estimate_physical_constraint  # noqa: E402
from eq_agent.pipeline import pager_meta_from_tool_output, run_eq_pipeline  # noqa: E402
from eq_agent.region_context import is_domestic_china  # noqa: E402
from eq_agent.tri_checker import run_tri_consistency_check  # noqa: E402

LIVE_DIR = ROOT / "evaluation/reliability_v2/live_probe"
FEED_URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/{feed}"


def _beijing_time(ms: int) -> str:
    dt = datetime.fromtimestamp(ms / 1000, tz=timezone.utc) + timedelta(hours=8)
    return dt.strftime("%Y-%m-%d %H:%M（北京时间）")


def _utc_date(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")


def _fetch_feed(feed: str) -> list[dict]:
    url = FEED_URL.format(feed=feed)
    with urllib.request.urlopen(url, timeout=30) as resp:
        data = json.load(resp)
    return list(data.get("features") or [])


def _country_hint(place: str) -> str:
    if "," in place:
        return place.rsplit(",", 1)[-1].strip()
    return ""


def _event_from_feature(f: dict, cfg: dict) -> dict:
    props = f.get("properties") or {}
    coords = (f.get("geometry") or {}).get("coordinates") or [0, 0, 0]
    lon, lat, depth = float(coords[0]), float(coords[1]), float(coords[2] or 10.0)
    mag = float(props.get("mag") or 0.0)
    place = str(props.get("place") or "unknown")
    ms = int(props.get("time") or 0)
    domestic = bool(is_domestic_china(
        epicenter_lat=lat,
        epicenter_lon=lon,
        location=place,
        wiki_mode="china" if "China" in place else "global",
    ).is_domestic_china)
    country = _country_hint(place)
    utc_date = _utc_date(ms)
    d = datetime.strptime(utc_date, "%Y-%m-%d").date()
    news_start = (d - timedelta(days=1)).isoformat()
    news_end = (d + timedelta(days=2)).isoformat()
    return {
        "event_id": str(props.get("ids") or props.get("id") or f.get("id") or place),
        "usgs_id": str(f.get("id") or ""),
        "time_ms": ms,
        "event_time": _beijing_time(ms),
        "utc_date": utc_date,
        "location": place,
        "country_hint": "" if domestic else country,
        "magnitude": mag,
        "lat": lat,
        "lon": lon,
        "depth_km": depth,
        "is_domestic_china": domestic,
        "url": props.get("url"),
        "pipeline": {
            "radius_km": float(cfg["radius_km"]),
            "wiki_mode": "china" if domestic else "global",
            "country_hint": "" if domestic else country,
            "building_source": cfg["building_source"],
            "news_extra": f"{utc_date} {place} earthquake M{mag}",
            "news_start_date": news_start,
            "news_end_date": news_end,
        },
    }


_NON_REPORT_DOMAINS = (
    "earthquake.usgs.gov",
    "usgs.gov",
    "x.com",
    "twitter.com",
    "instagram.com",
    "youtube.com",
    "facebook.com",
    "t.me",
    "telegram.me",
    "tiktok.com",
    "reddit.com",
    "threads.net",
    "bsky.app",
    "linkedin.com",
    "earthquaketoday.org",
    "quakescout.com",
    "seismowatch.com",
    "defconlevel.com",
    "quakemap24.com",
    "earthquaketrack.com",
    "earthquakes.co.uk",
    "seismos.app",
    "calamity.live",
)


_GENERIC_PLACE_TOKENS = {
    "region",
    "islands",
    "island",
    "city",
    "town",
    "near",
    "north",
    "south",
    "east",
    "west",
    "km",
    "mi",
    "the",
}


def _place_tokens(location: str) -> tuple[list[str], list[str]]:
    """Return (locality tokens, region tokens) for a USGS place string."""
    s = (location or "").strip()
    locality_part, region_part = s, ""
    if "," in s:
        locality_part, region_part = [p.strip() for p in s.rsplit(",", 1)]
    locality_part = locality_part.split(" of ")[-1]

    def tokenize(part: str) -> list[str]:
        out = []
        for raw in re.split(r"[^0-9A-Za-z\u0080-\uffff]+", part):
            t = raw.strip("'‘’\"").lower()
            if len(t) >= 3 and t not in _GENERIC_PLACE_TOKENS:
                out.append(t)
        return out

    return tokenize(locality_part), tokenize(region_part)


def _has_explicit_date_mismatch(haystack: str, event_utc_date: str) -> bool:
    try:
        ev_date = date.fromisoformat(event_utc_date)
    except ValueError:
        return False
    dates = []
    for m in re.finditer(r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})", haystack):
        try:
            dates.append(date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
        except ValueError:
            continue
    if not dates:
        return False
    return all(abs((d - ev_date).days) > 1 for d in dates)


def _report_matches_event(ev: dict, top: dict) -> bool:
    title = str(top.get("title") or "")
    content = str(top.get("content") or "")
    url = str(top.get("url") or "")
    haystack = f"{title}\n{content}\n{url}".lower()
    locality_tokens, region_tokens = _place_tokens(ev.get("location") or "")
    if locality_tokens:
        place_ok = any(tok in haystack for tok in locality_tokens)
    elif region_tokens:
        place_ok = any(tok in haystack for tok in region_tokens)
    else:
        place_ok = True
    if not place_ok:
        return False
    if _has_explicit_date_mismatch(haystack, ev.get("utc_date") or ""):
        return False
    return True


def _top_report(raw: dict, ev: dict) -> tuple[str, dict | None]:
    news = raw.get("news") or {}
    raw_news = news.get("raw") or {}
    results = raw_news.get("results") or []
    if not results:
        return (
            "新闻检索无输出：本次事件在指定时间窗内未检索到可用实时报道，待核实。",
            None,
        )
    # Prefer an actual article that matches this event's locality/date.
    top = next(
        (
            it for it in results
            if not any(d in str(it.get("url") or "").lower() for d in _NON_REPORT_DOMAINS)
            and _report_matches_event(ev, it)
        ),
        None,
    )
    if top is None:
        return (
            "新闻检索无输出：本次事件未检索到与事件地点/日期匹配的可用实时报道，待核实。",
            None,
        )
    title = str(top.get("title") or "")
    content = str(top.get("content") or "")
    url = str(top.get("url") or "")
    text = f"{title}\n{content}\n来源：{url}".strip()
    return text, top


def _judge_event(ev: dict) -> dict:
    pl = ev["pipeline"]
    t0 = time.time()
    md, raw = run_eq_pipeline(
        location=ev["location"],
        magnitude=float(ev["magnitude"]),
        epicenter_lat=float(ev["lat"]),
        epicenter_lon=float(ev["lon"]),
        radius_km=float(pl["radius_km"]),
        wiki_mode=pl["wiki_mode"],
        country_hint=pl["country_hint"],
        building_source=pl["building_source"],
        news_extra=pl["news_extra"],
        news_start_date=pl["news_start_date"],
        news_end_date=pl["news_end_date"],
        depth_km=float(ev["depth_km"]),
        event_time=ev["event_time"],
        use_tri_checker=False,
        wiki_use_llm_notes=False,
    )
    report_text, top = _top_report(raw, ev)
    wiki_block = str((raw.get("wiki") or {}).get("text") or "")
    building_block = str((raw.get("building") or {}).get("text") or "")
    pager_raw = raw.get("pager") or {}
    pager_block = str(pager_raw.get("text") or "")
    phys = estimate_physical_constraint(
        float(ev["magnitude"]),
        float(ev["depth_km"]),
        float(ev["lat"]),
        float(ev["lon"]),
        {"name": ev["location"], "is_domestic_china": bool(ev["is_domestic_china"])},
        claimed_damage=report_text,
    )
    tri = run_tri_consistency_check(
        wiki_summary=wiki_block,
        building_summary=building_block,
        news_summary=report_text,
        pager_summary=pager_block,
        pager_meta=pager_meta_from_tool_output(pager_raw),
        experiment_injected_news=False,
        physical_constraint_summary=phys.get("physical_constraint_summary", ""),
        is_domestic_china=bool(ev["is_domestic_china"]),
    )
    parsed = tri.get("parsed") if isinstance(tri.get("parsed"), dict) else {}
    news_meta = (raw.get("news") or {}).get("raw") or {}
    return {
        **ev,
        "captured_at": datetime.now().isoformat(timespec="seconds"),
        "elapsed_s": round(time.time() - t0, 2),
        "report_text": report_text,
        "report_top_result": {
            "title": (top or {}).get("title"),
            "url": (top or {}).get("url"),
            "content": (top or {}).get("content"),
            "relevance_score": (top or {}).get("_relevance_score"),
        } if top else None,
        "news_filtered_count": len((news_meta.get("results") or [])),
        "news_raw_count": news_meta.get("raw_count"),
        "news_query": (raw.get("news") or {}).get("query_used"),
        "news_relevance_note": (raw.get("news") or {}).get("relevance_note"),
        "evidence_lengths": {
            "wiki": len(wiki_block),
            "building": len(building_block),
            "pager": len(pager_block),
            "report": len(report_text),
        },
        "physical_constraint": {
            "estimated_mmi": phys.get("estimated_mmi"),
            "intensity_grade": phys.get("intensity_grade"),
            "verdict": phys.get("verdict"),
            "claim_building_type": phys.get("claim_building_type"),
            "claim_damage_state": phys.get("claim_damage_state"),
        },
        "tri_ok": bool(tri.get("ok")),
        "tri_error": tri.get("error"),
        "parsed": parsed,
        "original_parsed": tri.get("original_parsed"),
        "reliability_verdict": tri.get("reliability_verdict"),
        "unreliability_score": tri.get("unreliability_score"),
        "alert_flag": tri.get("alert_flag"),
        "abstain_flag": tri.get("abstain_flag"),
        "conflict_type": parsed.get("conflict_type"),
        "conflicts_or_alerts": parsed.get("conflicts_or_alerts"),
        "postprocess_fixes": tri.get("postprocess_fixes") or [],
        "postprocess_overrides": tri.get("postprocess_overrides") or tri.get("postprocess_fixes") or [],
        "briefing_markdown": md,
        "raw": raw,
    }


def main() -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--feed", default="4.5_week.geojson")
    ap.add_argument("--min-magnitude", type=float, default=5.0)
    ap.add_argument("--lookback-hours", type=float, default=72.0)
    ap.add_argument(
        "--since-start",
        action="store_true",
        help="Only capture events at/after watcher start time (fixed cutoff across polls).",
    )
    ap.add_argument("--max-events", type=int, default=3)
    ap.add_argument("--poll-seconds", type=float, default=0.0)
    ap.add_argument("--max-wait-seconds", type=float, default=0.0)
    ap.add_argument("--building-source", default="auto")
    ap.add_argument("--radius-km", type=float, default=100.0)
    ap.add_argument("--out", default="evaluation/reliability_v2/live_probe/live_capture_v1.json")
    ap.add_argument("--state", default="evaluation/reliability_v2/live_probe/state_v1.json")
    args = ap.parse_args()

    cfg = {"building_source": args.building_source, "radius_km": args.radius_km}
    out_path = Path(args.out) if Path(args.out).is_absolute() else ROOT / args.out
    state_path = Path(args.state) if Path(args.state).is_absolute() else ROOT / args.state
    out_path.parent.mkdir(parents=True, exist_ok=True)
    state = {}
    if state_path.is_file():
        state = json.loads(state_path.read_text(encoding="utf-8"))
    seen = set(state.get("seen_ids") or [])

    results = []
    started = time.time()
    start_ms = started * 1000
    mode = "strict_real_time_from_start" if args.since_start else "near_real_time_window_capture"
    if args.since_start:
        print(f"[live] strict capture since {datetime.now().isoformat(timespec='seconds')}", flush=True)
    while len(results) < args.max_events:
        features = _fetch_feed(args.feed)
        now_ms = time.time() * 1000
        cutoff = start_ms if args.since_start else now_ms - args.lookback_hours * 3600 * 1000
        candidates = []
        for f in features:
            p = f.get("properties") or {}
            if float(p.get("mag") or 0.0) <= args.min_magnitude:
                continue
            if int(p.get("time") or 0) < cutoff:
                continue
            ev = _event_from_feature(f, cfg)
            if ev["usgs_id"] in seen:
                continue
            candidates.append(ev)
        candidates.sort(key=lambda e: e["time_ms"], reverse=True)
        for ev in candidates:
            if len(results) >= args.max_events:
                break
            print(f"[live] judging {ev['usgs_id']} M{ev['magnitude']:.1f} {ev['location']} {ev['event_time']}", flush=True)
            try:
                rec = _judge_event(ev)
                results.append(rec)
                seen.add(ev["usgs_id"])
                state["seen_ids"] = sorted(seen)
                state["updated_at"] = datetime.now().isoformat(timespec="seconds")
                state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
                out_path.write_text(json.dumps({
                    "protocol_id": "EQ-RELIABILITY-ALIGN-V2-LIVE",
                    "mode": mode,
                    "since_start": bool(args.since_start),
                    "feed": args.feed,
                    "lookback_hours": args.lookback_hours,
                    "min_magnitude": args.min_magnitude,
                    "max_events": args.max_events,
                    "n_events": len(results),
                    "records": results,
                }, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
                print(
                    f"  -> verdict={rec.get('reliability_verdict')} alert={rec.get('alert_flag')} "
                    f"abstain={rec.get('abstain_flag')} ct={rec.get('conflict_type')}",
                    flush=True,
                )
            except Exception as exc:  # noqa: BLE001
                print(f"  FAIL {type(exc).__name__}: {exc}", flush=True)
        if len(results) >= args.max_events:
            break
        if args.poll_seconds <= 0:
            break
        if args.max_wait_seconds and time.time() - started >= args.max_wait_seconds:
            break
        print(f"[live] waiting {args.poll_seconds}s for more M>{args.min_magnitude} events...", flush=True)
        time.sleep(args.poll_seconds)

    payload = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2-LIVE",
        "mode": mode,
        "since_start": bool(args.since_start),
        "feed": args.feed,
        "lookback_hours": args.lookback_hours,
        "min_magnitude": args.min_magnitude,
        "max_events": args.max_events,
        "n_events": len(results),
        "records": results,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"[OK] wrote {out_path} n_events={len(results)}", flush=True)
    return 0 if len(results) >= args.max_events else 2


if __name__ == "__main__":
    raise SystemExit(main())
