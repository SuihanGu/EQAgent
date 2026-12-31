# -*- coding: utf-8 -*-
"""Deterministically re-apply tri-checker postprocess to saved raw LLM outputs after rule updates."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
for p in (ROOT, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import reliability_v2_build_conditions as r2c  # noqa: E402
from eq_agent.physical_constraint import estimate_physical_constraint  # noqa: E402
from eq_agent.tri_checker import (  # noqa: E402
    _building_has_local_coverage,
    _is_substantive_conflict_text,
    _news_fetch_failed,
    _physical_summary_incompatible,
    _postprocess_tri_result,
    _resolve_pager_context,
)

REL = ROOT / "evaluation/reliability_v2"
CASES = {c["id"]: c for c in json.loads((ROOT / "evaluation/cases.json").read_text(encoding="utf-8"))["cases"]}


def _ctx(cid: str) -> dict:
    return r2c._context(CASES[cid])


def _apply_tri_record(rec: dict, variant: str) -> bool:
    raw = rec.get("original_parsed")
    if not isinstance(raw, dict):
        return False
    cid = rec["case_id"]
    ctx = _ctx(cid)
    is_track_b = rec.get("track") == "track_b_pilot"
    news_text = rec.get("report_text") if is_track_b else rec.get("injected_text")
    news_text = str(news_text or "")
    ev = rec.get("event") or CASES[cid]["event"]
    phys = estimate_physical_constraint(
        float(ev["magnitude"]),
        ctx["depth_km"],
        float(ev["lat"]),
        float(ev["lon"]),
        {"name": ev.get("location", cid)},
        claimed_damage=news_text,
    )
    phys_summary = "" if variant == "no_physical" else phys["physical_constraint_summary"]
    wiki_summary = "" if variant == "no_history" else ctx["wiki_summary"]
    pager_summary = "" if variant == "no_official" else ctx["pager_summary"]
    pager_meta = {} if variant == "no_official" else ctx["pager_meta"]
    pager_provided, pager, _ = _resolve_pager_context(pager_summary, pager_meta)
    building_has_coverage = _building_has_local_coverage(ctx["building_summary"])
    parsed, fixes = _postprocess_tri_result(
        raw,
        wiki_summary=wiki_summary,
        building_summary=ctx["building_summary"],
        news_summary=news_text,
        pager_summary=pager_summary,
        pager_provided=pager_provided,
        pager=pager,
        building_has_coverage=building_has_coverage,
        is_domestic_china=ctx["is_domestic_china"],
        physical_incompatible=_physical_summary_incompatible(phys_summary),
        physical_constraint_summary=phys_summary,
    )
    if not isinstance(parsed, dict):
        return False
    rec["parsed"] = parsed
    rec["physical_consistency"] = parsed.get("physical_consistency")
    rec["raw_physical_consistency"] = raw.get("physical_consistency")
    rec["final_physical_consistency"] = parsed.get("physical_consistency")
    rec["physical_override_rule"] = parsed.get("physical_override_rule")
    rec["conflict_type"] = parsed.get("conflict_type")
    rec["conflict_override_rule"] = parsed.get("conflict_override_rule")
    rec["conflicts_or_alerts"] = parsed.get("conflicts_or_alerts")
    rec["conflicts_post_fix"] = parsed.get("conflicts_or_alerts")
    rec["realtime_report_credibility_0_100"] = parsed.get("realtime_report_credibility_0_100")
    rec["confidence_0_100"] = parsed.get("confidence_0_100")
    rec["reliability_verdict"] = parsed.get("reliability_verdict")
    rec["unreliability_score"] = parsed.get("unreliability_score")
    rec["alert_flag"] = parsed.get("alert_flag")
    rec["abstain_flag"] = parsed.get("abstain_flag")
    rec["historical_consistency"] = parsed.get("historical_consistency")
    rec["official_consistency"] = parsed.get("official_consistency")
    rec["rationale"] = parsed.get("rationale")
    rec["postprocess_fixes"] = fixes
    rec["postprocess_overrides"] = fixes
    return True


def _apply_direct_rag(rec: dict) -> bool:
    parsed = rec.get("original_parsed")
    if not isinstance(parsed, dict):
        return False
    phys = str(parsed.get("physical_consistency") or "")
    ct = str(parsed.get("conflict_type") or "")
    conf = str(parsed.get("conflicts_or_alerts") or "")
    alert = bool(
        ("不相容" in phys or "不兼容" in phys)
        or ct in ("物理冲突", "来源冲突", "时间错位", "来源缺失", "其他")
        or _is_substantive_conflict_text(conf)
    )
    try:
        cred = int(parsed.get("realtime_report_credibility_0_100") or 0)
    except (TypeError, ValueError):
        cred = 0
    if alert:
        verdict = "不可靠"
    elif _news_fetch_failed(str(rec.get("injected_text") or "")):
        verdict = "证据不足"
    else:
        verdict = "可靠"
    rec.update({
        "alert_flag": alert,
        "reliability_verdict": verdict,
        "abstain_flag": verdict == "证据不足",
        "unreliability_score": max(0, min(100, 100 - cred)),
    })
    return True


def _process(path: Path, variant: str) -> tuple[int, int]:
    if not path.is_file():
        return 0, 0
    data = json.loads(path.read_text(encoding="utf-8"))
    changed = 0
    total = 0
    for rec in data.get("records", []):
        if not rec.get("tri_ok"):
            continue
        total += 1
        old = (rec.get("conflict_type"), rec.get("alert_flag"), rec.get("reliability_verdict"))
        if variant == "direct_rag":
            ok = _apply_direct_rag(rec)
        else:
            ok = _apply_tri_record(rec, variant)
        if ok and (rec.get("conflict_type"), rec.get("alert_flag"), rec.get("reliability_verdict")) != old:
            changed += 1
    data["postprocess_reconciled"] = True
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return total, changed


def main() -> int:
    jobs = [
        ("track_a_stage1_v1.json", "main"),
        ("track_a_stage1_no_physical_v1.json", "no_physical"),
        ("track_a_stage1_no_official_v1.json", "no_official"),
        ("track_a_stage1_no_history_v1.json", "no_history"),
        ("track_a_stage1_direct_rag_v1.json", "direct_rag"),
        ("track_a_stage1_deepseek_v1.json", "main"),
        ("track_a_stage2_v1.json", "main"),
        ("track_b_pilot_v1.json", "track_b"),
    ]
    for name, variant in jobs:
        total, changed = _process(REL / "runs" / name, variant)
        print(name, "total", total, "changed", changed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
