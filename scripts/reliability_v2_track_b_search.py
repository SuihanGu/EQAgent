# -*- coding: utf-8 -*-
"""Collect Track B candidate fact-check pages via Tavily (raw, pre-verification)."""

from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from tavily import TavilyClient

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evaluation/reliability_v2/track_b/search_candidates_v1.json"
OUT.parent.mkdir(parents=True, exist_ok=True)

QUERIES = [
    "地震 谣言 辟谣 2023",
    "地震 谣言 辟谣 2024",
    "地震 假消息 不实信息 官方辟谣",
    "地震 灾情 谣言 核查 事实核查",
    "earthquake false rumor fact check 2023",
    "earthquake fake news fact check 2024",
    "earthquake misinformation debunked 2025",
    "earthquake rumor debunked AFP fact check",
    "earthquake false claim Reuters fact check",
    "earthquake false report Snopes fact check",
    "地震 预警 谣言 辟谣 官方",
    "earthquake prediction hoax debunked",
]


def main() -> int:
    load_dotenv(ROOT / ".env")
    import os

    api_key = os.getenv("TAVILY_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("TAVILY_API_KEY missing")
    client = TavilyClient(api_key=api_key)
    all_results = []
    for q in QUERIES:
        try:
            res = client.search(
                query=q,
                search_depth="advanced",
                max_results=10,
                include_raw_content=False,
            )
        except Exception as exc:  # noqa: BLE001
            print("query failed", q, type(exc).__name__, exc)
            continue
        results = res.get("results") or []
        print(q, len(results))
        for item in results:
            title = item.get("title") or ""
            content = item.get("content") or ""
            url = item.get("url") or ""
            blob = f"{title} {content} {url}"
            if not any(k in blob.lower() for k in ("earthquake", "地震", "rumor", "false", "fake", "debunk", "fact check", "辟谣", "谣言", "不实")):
                continue
            all_results.append({
                "query": q,
                "title": title,
                "url": url,
                "content": content,
                "score": item.get("score"),
                "published_date": item.get("published_date"),
                "raw_content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            })
        time.sleep(0.5)
    # dedupe by url
    seen = {}
    for r in all_results:
        seen.setdefault(r["url"], r)
    rows = list(seen.values())
    payload = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "track": "track_b",
        "status": "candidate_search_only_not_frozen",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "n_queries": len(QUERIES),
        "n_results": len(rows),
        "results": rows,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", OUT, "n_results", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
