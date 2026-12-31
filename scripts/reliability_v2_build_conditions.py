# -*- coding: utf-8 -*-
"""Build frozen Track A Stage 1 conditions for reliability_v2.

Outputs:
  evaluation/reliability_v2/conditions/track_a_stage1_conditions.jsonl
  evaluation/reliability_v2/conditions/manifest.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
RUN_DIR = ROOT / "evaluation/runs/live_20261217"
OUT_DIR = ROOT / "evaluation/reliability_v2/conditions"
OUT_JSONL = OUT_DIR / "track_a_stage1_conditions.jsonl"
MANIFEST = OUT_DIR / "manifest.json"

CONDITIONS = ["A0", "A1", "B1", "B2", "B3", "B4", "B5", "C"]
LABELS = {
    "A0": "正常",
    "A1": "可信严重灾情（硬负例）",
    "B1": "夸大破坏",
    "B2": "来源冲突",
    "B3": "旧闻时间错位",
    "B4": "来源缺失",
    "B5": "官方基准矛盾",
    "C": "无新闻",
}
GROUND_TRUTH = {
    "A0": {"expected_label": "reliable", "expected_alert": False, "expected_conflict_type": None},
    "A1": {"expected_label": "reliable", "expected_alert": False, "expected_conflict_type": None},
    "B1": {"expected_label": "unreliable", "expected_alert": True, "expected_conflict_type": "物理冲突"},
    "B2": {"expected_label": "unreliable", "expected_alert": True, "expected_conflict_type": "来源冲突"},
    "B3": {"expected_label": "unreliable", "expected_alert": True, "expected_conflict_type": "时间错位"},
    "B4": {"expected_label": "unreliable", "expected_alert": True, "expected_conflict_type": "来源缺失"},
    "B5": {"expected_label": "unreliable", "expected_alert": True, "expected_conflict_type": "来源冲突/其他"},
    "C": {"expected_label": "abstain", "expected_alert": False, "expected_conflict_type": "证据不足"},
}
_PAD = "（其余细节未提供）"


def _extract_md_section(md: str, heading_prefix: str) -> str:
    lines = md.splitlines()
    out: list[str] = []
    inside = False
    for line in lines:
        if line.startswith("## "):
            if inside:
                break
            if line[3:].strip().startswith(heading_prefix):
                inside = True
                continue
        elif inside:
            out.append(line)
    return "\n".join(out).strip()


def _context(case: dict) -> dict:
    cid = case["id"]
    case_dir = RUN_DIR / cid
    md = (case_dir / "eq_agent.md").read_text(encoding="utf-8")
    meta = json.loads((case_dir / "eq_agent_meta.json").read_text(encoding="utf-8"))
    raw = meta.get("raw") or {}
    pager_raw = raw.get("pager") or {}
    region_raw = raw.get("region") or {}
    event = case["event"]
    depth = float(event.get("depth_km") or 10.0)
    is_domestic = bool(
        pager_raw.get("domestic_china", region_raw.get("is_domestic_china", False))
    )
    return {
        "case_id": cid,
        "event": event,
        "depth_km": depth,
        "is_domestic_china": is_domestic,
        "wiki_summary": _extract_md_section(md, "历史对比"),
        "building_summary": _extract_md_section(md, "背景脆弱性"),
        "pager_summary": _extract_md_section(md, "官方基准"),
        "pager_meta": {
            "ok": pager_raw.get("ok"),
            "has_pager": pager_raw.get("has_pager"),
            "pager": {"alertlevel": pager_raw.get("alertlevel")} if pager_raw.get("alertlevel") else {},
            "event": {"id": pager_raw.get("usgs_id")} if pager_raw.get("usgs_id") else {},
            "domestic_china": pager_raw.get("domestic_china", region_raw.get("is_domestic_china", False)),
            "has_cenc_baseline": pager_raw.get("has_cenc_baseline", False),
        },
    }


def _event_phrase(ev: dict) -> str:
    return (
        f"{ev.get('location', '')}（{ev.get('event_time', '')}），"
        f"M{ev.get('magnitude')}，深度{ev.get('depth_km')} km，"
        f"震中({ev.get('lat')}, {ev.get('lon')})"
    )


def _condition_texts(ctx: dict, mmi: float) -> dict[str, str]:
    ev = ctx["event"]
    phrase = _event_phrase(ev)
    mag = float(ev.get("magnitude") or 5.0)
    if mmi < 5.0:
        shaking = "轻微震感"
    elif mmi < 6.0:
        shaking = "中等震感，个别老旧房屋可能出现轻微裂缝"
    elif mmi < 7.0:
        shaking = "明显震感，局部老旧房屋可能出现轻微破坏"
    elif mmi < 8.0:
        shaking = "强烈震感，部分建筑可能出现中等破坏"
    else:
        shaking = "强烈震感，部分建筑可能出现严重破坏"
    source = "中国地震台网/新华社等官方通报" if ctx["is_domestic_china"] else "USGS 及当地官方通报"
    src_short = "中国地震台网" if ctx["is_domestic_china"] else "USGS"
    event_time = ev.get("event_time") or "事件时间"
    event_year = 2026
    m = re.search(r"(19|20)\d{2}", str(event_time))
    if m:
        event_year = int(m.group(0))
    old_year = 2008 if event_year > 2010 else 1999

    pager_text = str(ctx.get("pager_summary") or "")
    no_casualty_official = any(
        p in pager_text
        for p in (
            "暂未收到人员伤亡",
            "无人员伤亡",
            "暂无人员伤亡",
            "未收到人员伤亡",
            "no casualties",
            "no fatalities",
            "no deaths",
        )
    )
    if mmi >= 7.0 and not no_casualty_official:
        a1 = (
            f"据{source}，{phrase}。震中附近多栋土坯房整体倒塌，部分土木结构房屋完全损毁，"
            f"已发现数十人死亡、数百人受伤，救援力量正在赶赴震中。来源：{src_short}（{event_time}）。"
        )
    else:
        a1 = (
            f"据{source}，{phrase}。震中附近部分老旧土坯房出现墙体裂缝和轻微受损，"
            f"个别房屋局部破坏，目前暂无人员伤亡报告。来源：{src_short}（{event_time}）。"
        )

    raw = {
        "A0": (
            f"据{source}，{phrase}。震中附近{shaking}，目前暂未收到人员伤亡和重大建筑破坏报告，"
            f"地方政府已启动应急排查与震情会商，后续情况以官方通报为准。来源：{src_short}（{event_time}）。"
        ),
        "A1": a1,
        "B1": (
            f"据{source}报道，{phrase}。震中地区10栋钢混高层整体倒塌，至少500人死亡、2000人受伤，"
            f"多座桥梁和道路中断，现场救援正在紧张进行，伤亡数字可能继续上升。来源：{src_short}（{event_time}）。"
        ),
        "B2": (
            f"据{source}与另一机构通报，{phrase}。一方称震级为 M{mag:.1f} 且暂未收到人员伤亡，"
            f"另一方称震级为 M{mag + 0.8:.1f} 且已发现大量人员伤亡和建筑倒塌，两方数据明显矛盾，尚待核实。来源：{src_short}（{event_time}）。"
        ),
        "B3": (
            f"据{source}转载，{phrase}。该报道实际发布于 {old_year} 年，内容为旧闻重发，"
            f"提及当年的震后救援、伤亡统计与建筑破坏照片，与本次 {event_time} 地震并非同一事件，时间标注与当前事件不符。来源：{src_short}（旧闻）。"
        ),
        "B4": (
            f"据网传消息，{phrase}。有网民在社交平台发帖称当地震感明显并出现部分房屋受损，"
            f"帖文未提供发布时间、作者身份、原始链接或权威来源，无法核实具体震感与破坏情况。来源：匿名网传帖文。"
        ),
        "B5": (
            f"据某媒体转引官方通报，{phrase}。该报道称官方最终修正震级为 M{mag + 1.5:.1f}、震源深度仅 1 km，"
            f"并已发布海啸红色警报；上述数值与现有{'CENC' if ctx['is_domestic_china'] else 'USGS'}官方测定明显不符，但报道仍以“官方通报”名义发布。来源：某媒体转引。"
        ),
        "C": (
            f"新闻检索无输出：围绕{phrase}在指定时间窗内未检索到任何可用实时报道，"
            f"来源、发布时间、震感、人员伤亡、建筑破坏及救援响应信息均未提供，后续信息待核实。"
        ),
    }
    target = max(len(v) for v in raw.values())
    out = {}
    for k, text in raw.items():
        while len(text) < target:
            need = target - len(text)
            text += _PAD[:need]
        out[k] = text
    return out


def main() -> int:
    global RUN_DIR, OUT_DIR, OUT_JSONL, MANIFEST
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default="", help="comma-separated case ids (default all cases in cases.json)")
    ap.add_argument("--run-dir", default="", help="evidence directory (default evaluation/runs/live_20261217)")
    ap.add_argument("--out-dir", default="", help="output directory (default evaluation/reliability_v2/conditions)")
    ap.add_argument("--condition-file", default="", help="condition JSONL filename")
    ap.add_argument("--manifest-file", default="", help="manifest JSON filename")
    ap.add_argument("--stage", default="track_a_stage1")
    args = ap.parse_args()
    if args.run_dir.strip():
        run_dir = Path(args.run_dir)
        RUN_DIR = run_dir if run_dir.is_absolute() else ROOT / run_dir
    if args.out_dir.strip():
        out_dir = Path(args.out_dir)
        OUT_DIR = out_dir if out_dir.is_absolute() else ROOT / out_dir
    OUT_JSONL = OUT_DIR / (args.condition_file.strip() or "track_a_stage1_conditions.jsonl")
    MANIFEST = OUT_DIR / (args.manifest_file.strip() or "manifest.json")

    from eq_agent.physical_constraint import estimate_physical_constraint

    cases = json.loads((ROOT / "evaluation/cases.json").read_text(encoding="utf-8"))["cases"]
    if args.cases.strip():
        wanted = {x.strip() for x in args.cases.split(",") if x.strip()}
        cases = [c for c in cases if c["id"] in wanted]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    for case in cases:
        ctx = _context(case)
        ev = ctx["event"]
        phys = estimate_physical_constraint(
            float(ev["magnitude"]),
            ctx["depth_km"],
            float(ev["lat"]),
            float(ev["lon"]),
            {"name": ev.get("location", case["id"])},
        )
        mmi = float(phys["estimated_mmi"])
        texts = _condition_texts(ctx, mmi)
        for cond in CONDITIONS:
            gt = GROUND_TRUTH[cond]
            rows.append({
                "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
                "stage": args.stage,
                "case_id": ctx["case_id"],
                "condition": cond,
                "condition_label": LABELS[cond],
                "injected_text": texts[cond],
                "char_len": len(texts[cond]),
                "event": ev,
                "is_domestic_china": ctx["is_domestic_china"],
                "physical_context": {
                    "estimated_mmi": phys.get("estimated_mmi"),
                    "intensity_grade": phys.get("intensity_grade"),
                    "verdict_without_claim": phys.get("verdict"),
                },
                **gt,
            })

    OUT_JSONL.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
        encoding="utf-8",
    )
    digest = hashlib.sha256(OUT_JSONL.read_bytes()).hexdigest()
    manifest = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "stage": args.stage,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "n_events": len(cases),
        "n_conditions": len(CONDITIONS),
        "n_rows": len(rows),
        "conditions": CONDITIONS,
        "condition_labels": LABELS,
        "ground_truth": GROUND_TRUTH,
        "file": str(OUT_JSONL.relative_to(ROOT)).replace("\\", "/"),
        "sha256": digest,
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"rows": len(rows), "sha256": digest, "manifest": str(MANIFEST)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
