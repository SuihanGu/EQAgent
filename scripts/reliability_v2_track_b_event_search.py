# -*- coding: utf-8 -*-
"""Search per-event real-world fact-check candidates for the 20 benchmark events."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from tavily import TavilyClient

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evaluation/reliability_v2/track_b/search_candidates_by_event_v1.json"


def main() -> int:
    load_dotenv(ROOT / ".env")
    api_key = os.getenv("TAVILY_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("TAVILY_API_KEY missing")
    cases = json.loads((ROOT / "evaluation/cases.json").read_text(encoding="utf-8"))["cases"]
    client = TavilyClient(api_key=api_key)
    rows = []
    for c in cases:
        ev = c["event"]
        loc = ev.get("location", "")
        year = str(ev.get("event_time", ""))[:4]
        qs = [f"{loc} earthquake rumor false fact check"]
        if c.get("pipeline", {}).get("wiki_mode") == "china" or any("\u4e00" <= ch <= "\u9fff" for ch in loc):
            qs.append(f"{loc} 地震 谣言 辟谣 不实")
        for q in qs:
            try:
                res = client.search(query=q, search_depth="advanced", max_results=8)
            except Exception as exc:  # noqa: BLE001
                print("fail", c["id"], type(exc).__name__)
                continue
            for item in res.get("results") or []:
                title = item.get("title") or ""
                content = item.get("content") or ""
                blob = f"{title} {content} {item.get('url','')}".lower()
                if not any(k in blob for k in ("rumor", "false", "fake", "debunk", "fact check", "fact-check", "hoax", "misinformation", "false", "\u8f9f\u8c23", "\u8c23\u8a00", "\u4e0d\u5b9e")):
                    continue
                rows.append({
                    "case_id": c["id"],
                    "event_location": loc,
                    "event_time": ev.get("event_time"),
                    "query": q,
                    "title": title,
                    "url": item.get("url"),
                    "content": content,
                    "score": item.get("score"),
                    "published_date": item.get("published_date"),
                    "raw_content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
                })
            time.sleep(0.3)
    seen = {}
    for r in rows:
        seen.setdefault((r["case_id"], r["url"]), r)
    out_rows = list(seen.values())
    payload = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "track": "track_b",
        "status": "per_event_candidate_search_only_not_frozen",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "n_cases": len(cases),
        "n_results": len(out_rows),
        "candidates": out_rows,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", OUT, "n_results", len(out_rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
