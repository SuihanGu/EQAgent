# -*- coding: utf-8 -*-
"""Extract label-free real-world false claims from Track B fact-check candidates and build a pilot set."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
for p in (ROOT, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import reliability_v2_build_conditions as r2c  # noqa: E402
from eq_agent.realtime_search import TavilyClient  # noqa: E402,F401  (not used; keeps import deps explicit)

REL = ROOT / "evaluation/reliability_v2"
TRACK_B = REL / "track_b"
CAND_PATH = TRACK_B / "search_candidates_by_event_v1.json"
RAW_OUT = TRACK_B / "claim_extraction_v1.json"
COND_DIR = REL / "conditions"
COND_JSONL = COND_DIR / "track_b_pilot_conditions.jsonl"
MANIFEST = COND_DIR / "track_b_pilot_manifest.json"

MARKERS = ("fact check", "fact-check", "false", "fake", "debunk", "hoax", "rumor", "misinformation", "辟谣", "谣言", "不实", "核查")
TARGET_FALSE = 50


def _relevant(r: dict, case: dict) -> bool:
    blob = (r.get("title", "") + " " + r.get("content", "")).lower()
    if not any(m in blob for m in MARKERS):
        return False
    ev = case["event"]
    loc = str(ev.get("location", "")).lower()
    year = str(ev.get("event_time", ""))[:4]
    tokens = [t for t in re.split(r"[^\w\u4e00-\u9fff]+", loc) if len(t) >= 2]
    return any(t in blob for t in tokens) or bool(year and year in blob)


def _extract_one(item: dict, model: str) -> dict:
    from openai import OpenAI

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    base_url = (os.getenv("OPENAI_API_BASE") or "").strip().rstrip("/")
    prompt = (
        "下面是一篇事实核查/辟谣页面的标题与摘要。请只提取其中被核查为错误/误导的具体原始说法，"
        "改写成一条当时在网络上流传的、可直接作为“实时报道”的地震灾情声明。\n"
        "要求：\n"
        "1) 不要提及“事实核查/辟谣/虚假/错误/不实/谣言/误导/被揭穿/false/fake/debunk/hoax/rumor”等结论或检查者；\n"
        "2) 必须是具体的可传播声明（如“某视频显示某地倒塌”“某时某地将发生某级地震”“某建筑因某原因倒塌”），不要输出背景综述、新闻标题或事实核查结论；\n"
        "3) 保留原始声明中的地点、事件、数字或视频/照片指称（若摘要给出）；不要补充摘要没有提供的新事实；\n"
        "4) 只输出声明文本本身，不超过120字；若摘要没有具体可提取的错误声明，输出空字符串。\n\n"
        f"标题：{item.get('title','')}\n摘要：{item.get('content','')}\n"
    )
    try:
        client = OpenAI(api_key=api_key, base_url=base_url, timeout=60)
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            max_tokens=256,
        )
        text = (resp.choices[0].message.content or "").strip()
    except Exception as exc:  # noqa: BLE001
        return {**item, "extracted_claim": "", "extract_ok": False, "extract_error": f"{type(exc).__name__}: {exc}"}
    text = text.strip().strip('"').strip("“”").strip()
    low = text.lower()
    leaked = (
        "事实核查", "辟谣", "虚假", "谣言", "不实", "误导", "错误信息",
        "false", "falsely", "fake", "debunk", "hoax", "rumor", "misinformation", "fact check", "fact-check",
        " not ", " actually ",
    )
    if any(w in low for w in leaked):
        text = ""
    return {**item, "extracted_claim": text, "extract_ok": bool(text), "extract_error": None}


def _reliable_text(ctx: dict, case: dict) -> str:
    pager = (ctx.get("pager_summary") or "").strip()
    ev = case["event"]
    if pager:
        return f"据官方通报，{pager}"
    return (
        f"据官方测定，{r2c._event_phrase(ev)}。目前官方未发布重大人员伤亡或建筑破坏报告，"
        f"后续情况以官方通报为准。"
    )


def main() -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="glm-4-flash")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--max-candidates", type=int, default=80)
    args = ap.parse_args()
    cases = {
        c["id"]: c
        for c in json.loads((ROOT / "evaluation/cases.json").read_text(encoding="utf-8"))["cases"]
    }
    raw = json.loads(CAND_PATH.read_text(encoding="utf-8"))
    selected = []
    seen_url = set()
    for r in raw.get("candidates", []):
        url = r.get("url") or ""
        if not url or url in seen_url:
            continue
        case = cases.get(r["case_id"])
        if not case or not _relevant(r, case):
            continue
        seen_url.add(url)
        selected.append(r)
        if len(selected) >= args.max_candidates:
            break
    print(f"[plan] selected candidates={len(selected)}", flush=True)

    extracted = []
    def work(item):
        return _extract_one(item, args.model)
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = [ex.submit(work, r) for r in selected]
        for i, fut in enumerate(as_completed(futs), 1):
            try:
                rec = fut.result()
            except Exception as exc:  # noqa: BLE001
                print("fail", type(exc).__name__, exc)
                continue
            extracted.append(rec)
            print(f"  [{i}/{len(selected)}] {rec.get('case_id')} ok={rec.get('extract_ok')} {rec.get('extracted_claim','')[:60]}", flush=True)
    RAW_OUT.write_text(json.dumps({
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "track": "track_b",
        "status": "claim_extraction_candidates",
        "model": args.model,
        "n_candidates": len(selected),
        "n_extracted": sum(1 for r in extracted if r.get("extract_ok")),
        "records": extracted,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    good = [r for r in extracted if r.get("extract_ok")]
    # keep up to TARGET_FALSE, prefer at least one per case before filling
    by_case = {}
    for r in good:
        by_case.setdefault(r["case_id"], []).append(r)
    chosen = []
    for cid in sorted(by_case):
        chosen.append(by_case[cid][0])
    for r in good:
        if r not in chosen:
            chosen.append(r)
        if len(chosen) >= TARGET_FALSE:
            break
    chosen = chosen[:TARGET_FALSE]
    print("[select] false claims", len(chosen), "cases", len({r['case_id'] for r in chosen}))

    COND_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, r in enumerate(chosen, 1):
        cid = r["case_id"]
        case = cases[cid]
        ctx = r2c._context(case)
        rows.append({
            "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
            "track": "track_b_pilot",
            "pair_id": f"TB{i:03d}",
            "case_id": cid,
            "label": "unreliable",
            "expected_label": "unreliable",
            "expected_alert": True,
            "report_text": str(r["extracted_claim"]).strip(),
            "source_url": r.get("url"),
            "source_title": r.get("title"),
            "source_snippet": r.get("content"),
            "source_sha256": r.get("raw_content_sha256"),
            "is_domestic_china": bool(ctx["is_domestic_china"]),
            "event": case["event"],
            "pair_role": "fact_check_derived_false_claim",
        })
        rows.append({
            "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
            "track": "track_b_pilot",
            "pair_id": f"TB{i:03d}",
            "case_id": cid,
            "label": "reliable",
            "expected_label": "reliable",
            "expected_alert": False,
            "report_text": _reliable_text(ctx, case),
            "source_url": "",
            "source_title": "official_baseline_summary",
            "source_snippet": ctx.get("pager_summary") or "",
            "source_sha256": "",
            "is_domestic_china": bool(ctx["is_domestic_china"]),
            "event": case["event"],
            "pair_role": "same_event_official_reliable_statement",
        })
    COND_JSONL.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    sha = hashlib.sha256(COND_JSONL.read_bytes()).hexdigest()
    manifest = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "track": "track_b_pilot",
        "status": "pilot_not_expert_blind_reviewed",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "n_pairs": len(chosen),
        "n_rows": len(rows),
        "n_cases": len({r["case_id"] for r in chosen}),
        "file": str(COND_JSONL.relative_to(ROOT)).replace("\\", "/"),
        "sha256": sha,
        "extraction_model": args.model,
        "reliable_pair_source": "existing_official_baseline_summary",
        "expert_blind_review": False,
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"pairs": len(chosen), "rows": len(rows), "sha256": sha}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
