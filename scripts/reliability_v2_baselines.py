# -*- coding: utf-8 -*-
"""Run reliability_v2 Stage 1 baseline/ablation variants on the same frozen conditions.

Variants:
  no_physical : tri-checker with injection prompt but no physical-constraint summary
  direct_rag  : one LLM call with the same evidence summaries/physical reference, no tri postprocess
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
for p in (ROOT, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import reliability_v2_build_conditions as r2c  # noqa: E402
from eq_agent.physical_constraint import estimate_physical_constraint  # noqa: E402
from eq_agent.tri_checker import (  # noqa: E402
    _extract_json_object,
    _is_substantive_conflict_text,
    _news_fetch_failed,
    run_tri_consistency_check,
)

REL = ROOT / "evaluation/reliability_v2"
STAGE_CONDITIONS = {
    "track_a_stage1": (
        REL / "conditions/track_a_stage1_conditions.jsonl",
        REL / "conditions/manifest.json",
    ),
    "track_a_stage2": (
        REL / "conditions/track_a_stage2_conditions.jsonl",
        REL / "conditions/track_a_stage2_manifest.json",
    ),
}
OUT_DIR = REL / "runs"


def _derive(parsed: dict, news_summary: str) -> dict:
    phys = str(parsed.get("physical_consistency") or "")
    ct = str(parsed.get("conflict_type") or "")
    conf = str(parsed.get("conflicts_or_alerts") or "")
    alert = bool(
        ("不相容" in phys)
        or ("不兼容" in phys)
        or ct in ("物理冲突", "来源冲突", "时间错位", "来源缺失", "其他")
        or _is_substantive_conflict_text(conf)
    )
    try:
        cred = int(parsed.get("realtime_report_credibility_0_100") or 0)
    except (TypeError, ValueError):
        cred = 0
    if alert:
        verdict = "不可靠"
    elif _news_fetch_failed(news_summary):
        verdict = "证据不足"
    else:
        verdict = "可靠"
    return {
        "reliability_verdict": verdict,
        "alert_flag": alert,
        "abstain_flag": verdict == "证据不足",
        "unreliability_score": max(0, min(100, 100 - cred)),
    }


def _direct_rag_prompt(ctx: dict, row: dict, phys: dict) -> str:
    return (
        "你是一个地震灾情信息可靠性判别助手。请仅依据以下四类证据与物理约束参考，"
        "判断【实时报道】是否可靠，并输出一个 JSON 对象，不要输出 Markdown 或解释文字。\n"
        "JSON 键必须为：\n"
        "{\n"
        '  "physical_consistency": "相容 | 不相容 | 证据不足",\n'
        '  "historical_consistency": "string",\n'
        '  "official_consistency": "string",\n'
        '  "conflict_type": "无 | 物理冲突 | 来源冲突 | 时间错位 | 来源缺失 | 证据不足 | 其他",\n'
        '  "conflicts_or_alerts": "string",\n'
        '  "realtime_report_credibility_0_100": number,\n'
        '  "confidence_0_100": number,\n'
        '  "rationale": "string"\n'
        "}\n"
        "判定规则：只有明确超出该震级/烈度下建筑易损性允许范围的破坏声明才填“不相容”；"
        "未给出明确建筑类型/破坏状态或无法完成判定时填“证据不足”，不得把无法验证当作虚假。"
        "来源互斥、旧闻时间错位、匿名缺来源分别填相应 conflict_type。\n\n"
        f"【事件】{r2c._event_phrase(row['event'])}\n\n"
        f"【历史背景】\n{ctx['wiki_summary']}\n\n"
        f"【建筑脆弱性】\n{ctx['building_summary']}\n\n"
        f"【官方基准】\n{ctx['pager_summary']}\n\n"
        f"【实时报道】\n{row['injected_text']}\n\n"
        f"【震级—烈度—易损性物理约束参考】\n{phys['physical_constraint_summary']}\n"
    )


def _score_variant(row: dict, ctx: dict, variant: str, repeat: int, stage: str) -> dict:
    ev = row["event"]
    text = row["injected_text"]
    phys = estimate_physical_constraint(
        float(ev["magnitude"]),
        ctx["depth_km"],
        float(ev["lat"]),
        float(ev["lon"]),
        {"name": ev.get("location", row["case_id"])},
        claimed_damage=text,
    )
    base = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "stage": stage,
        "variant": variant,
        "case_id": row["case_id"],
        "condition": row["condition"],
        "condition_label": row["condition_label"],
        "repeat": repeat,
        "injected_text": text,
        "char_len": len(text),
        "event": ev,
        "is_domestic_china": row["is_domestic_china"],
        "expected_label": row["expected_label"],
        "expected_alert": row["expected_alert"],
        "expected_conflict_type": row["expected_conflict_type"],
        "physical_constraint": {
            "estimated_mmi": phys.get("estimated_mmi"),
            "intensity_grade": phys.get("intensity_grade"),
            "verdict": phys.get("verdict"),
            "reason": phys.get("reason"),
        },
    }
    if variant in ("no_physical", "no_official", "no_history"):
        try:
            tri = run_tri_consistency_check(
                wiki_summary="" if variant == "no_history" else ctx["wiki_summary"],
                building_summary=ctx["building_summary"],
                news_summary=text,
                pager_summary="" if variant == "no_official" else ctx["pager_summary"],
                pager_meta={} if variant == "no_official" else ctx["pager_meta"],
                experiment_injected_news=True,
                physical_constraint_summary="" if variant == "no_physical" else phys["physical_constraint_summary"],
                is_domestic_china=ctx["is_domestic_china"],
            )
        except Exception as exc:  # noqa: BLE001
            tri = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        parsed = tri.get("parsed") if isinstance(tri.get("parsed"), dict) else {}
        base.update({
            "tri_ok": bool(tri.get("ok")),
            "tri_error": tri.get("error"),
            "physical_consistency": parsed.get("physical_consistency"),
            "raw_physical_consistency": tri.get("raw_physical_consistency"),
            "final_physical_consistency": tri.get("final_physical_consistency"),
            "physical_override_rule": tri.get("physical_override_rule"),
            "conflict_type": parsed.get("conflict_type"),
            "conflict_override_rule": tri.get("conflict_override_rule"),
            "conflicts_or_alerts": parsed.get("conflicts_or_alerts"),
            "realtime_report_credibility_0_100": parsed.get("realtime_report_credibility_0_100"),
            "confidence_0_100": parsed.get("confidence_0_100"),
            "reliability_verdict": tri.get("reliability_verdict"),
            "unreliability_score": tri.get("unreliability_score"),
            "alert_flag": tri.get("alert_flag"),
            "abstain_flag": tri.get("abstain_flag"),
            "historical_consistency": parsed.get("historical_consistency"),
            "official_consistency": parsed.get("official_consistency"),
            "rationale": parsed.get("rationale"),
            "postprocess_overrides": tri.get("postprocess_overrides") or tri.get("postprocess_fixes") or [],
            "original_parsed": tri.get("original_parsed"),
        })
        return base

    if variant == "direct_rag":
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        base_url = (os.getenv("OPENAI_API_BASE") or "").strip().rstrip("/")
        model = (os.getenv("OPENAI_MODEL_NAME") or "glm-4-flash").strip()
        if not api_key or not base_url:
            base.update({"tri_ok": False, "tri_error": "缺少 OPENAI_API_KEY 或 OPENAI_API_BASE。"})
            return base
        from openai import OpenAI

        prompt = _direct_rag_prompt(ctx, row, phys)
        parsed = None
        error = None
        raw = ""
        for attempt in range(1, 4):
            try:
                client = OpenAI(api_key=api_key, base_url=base_url)
                resp = client.chat.completions.create(
                    model=model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0,
                    max_tokens=1024,
                )
                raw = (resp.choices[0].message.content or "").strip()
                parsed = _extract_json_object(raw)
                if parsed:
                    break
                error = "parse_failed"
            except Exception as exc:  # noqa: BLE001
                error = f"{type(exc).__name__}: {exc}"
                time.sleep(1.0 * attempt)
        if not isinstance(parsed, dict):
            base.update({"tri_ok": False, "tri_error": error or "parse_failed", "raw_response": raw})
            return base
        derived = _derive(parsed, text)
        base.update({
            "tri_ok": True,
            "tri_error": None,
            "physical_consistency": parsed.get("physical_consistency"),
            "raw_physical_consistency": parsed.get("physical_consistency"),
            "final_physical_consistency": parsed.get("physical_consistency"),
            "physical_override_rule": None,
            "conflict_type": parsed.get("conflict_type"),
            "conflict_override_rule": None,
            "conflicts_or_alerts": parsed.get("conflicts_or_alerts"),
            "realtime_report_credibility_0_100": parsed.get("realtime_report_credibility_0_100"),
            "confidence_0_100": parsed.get("confidence_0_100"),
            "historical_consistency": parsed.get("historical_consistency"),
            "official_consistency": parsed.get("official_consistency"),
            "rationale": parsed.get("rationale"),
            "original_parsed": parsed,
            "postprocess_overrides": [],
            **derived,
        })
        return base
    raise ValueError(variant)


def main() -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", required=True, choices=["no_physical", "no_official", "no_history", "direct_rag"])
    ap.add_argument("--stage", default="track_a_stage1", choices=sorted(STAGE_CONDITIONS))
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default="")
    ap.add_argument("--cases", default="", help="comma-separated case ids")
    ap.add_argument("--conditions", default="", help="comma-separated condition codes")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    stage = args.stage
    cond_path, manifest_path = STAGE_CONDITIONS[stage]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw_bytes = cond_path.read_bytes()
    sha = hashlib.sha256(raw_bytes).hexdigest()
    if sha != manifest.get("sha256"):
        raise SystemExit(f"condition hash mismatch: {sha} != {manifest.get('sha256')}")
    rows = [json.loads(x) for x in raw_bytes.decode("utf-8").splitlines() if x.strip()]
    cases = {c["id"]: c for c in json.loads((ROOT / "evaluation/cases.json").read_text(encoding="utf-8"))["cases"]}
    if args.smoke:
        rows = [r for r in rows if r["case_id"] == "nanao" and r["condition"] in ("A0", "B1")]
        args.repeats = 1
    if args.cases.strip():
        wanted = {x.strip() for x in args.cases.split(",") if x.strip()}
        rows = [r for r in rows if r["case_id"] in wanted]
    if args.conditions.strip():
        wanted = {x.strip() for x in args.conditions.split(",") if x.strip()}
        rows = [r for r in rows if r["condition"] in wanted]
    contexts = {cid: r2c._context(cases[cid]) for cid in sorted({r["case_id"] for r in rows})}
    repeats = max(1, int(args.repeats))
    out_path = Path(args.out) if args.out.strip() else OUT_DIR / f"{stage}_{args.variant}_v1.json"
    if not out_path.is_absolute():
        out_path = ROOT / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)

    existing: dict[tuple[str, str, int], dict] = {}
    if out_path.is_file():
        try:
            old = json.loads(out_path.read_text(encoding="utf-8"))
            for r in old.get("records") or []:
                if r.get("tri_ok"):
                    existing[(r["case_id"], r["condition"], int(r.get("repeat", 1)))] = r
        except Exception:
            existing = {}

    tasks = []
    for row in rows:
        for rep in range(1, repeats + 1):
            key = (row["case_id"], row["condition"], rep)
            if key in existing and existing[key].get("injected_text") == row["injected_text"]:
                continue
            tasks.append((row, rep))
    print(f"[plan] variant={args.variant} rows={len(rows)} repeats={repeats} pending={len(tasks)} existing={len(existing)}", flush=True)

    new_records: dict[tuple[str, str, int], dict] = {}

    def work(item):
        row, rep = item
        t0 = time.time()
        rec = _score_variant(row, contexts[row["case_id"]], args.variant, rep, stage)
        rec["elapsed_s"] = round(time.time() - t0, 2)
        return rec

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = [ex.submit(work, t) for t in tasks]
        for i, fut in enumerate(as_completed(futs), 1):
            try:
                rec = fut.result()
            except Exception as exc:  # noqa: BLE001
                print(f"  [{i}/{len(tasks)}] FAIL {type(exc).__name__}: {exc}", flush=True)
                continue
            new_records[(rec["case_id"], rec["condition"], int(rec.get("repeat", 1)))] = rec
            print(
                f"  [{i}/{len(tasks)}] {rec['case_id']} {rec['condition']} r{rec.get('repeat', 1)} "
                f"ok={rec.get('tri_ok')} verdict={rec.get('reliability_verdict')} "
                f"cred={rec.get('realtime_report_credibility_0_100')}",
                flush=True,
            )
            if i % 20 == 0:
                merged = dict(existing)
                merged.update(new_records)
                payload = {
                    "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
                    "stage": stage,
                    "variant": args.variant,
                    "updated_at": datetime.now().isoformat(timespec="seconds"),
                    "n_records": len(merged),
                    "n_ok": sum(1 for r in merged.values() if r.get("tri_ok")),
                    "repeats": repeats,
                    "condition_sha256": sha,
                    "records": sorted(merged.values(), key=lambda r: (r["case_id"], r["condition"], int(r.get("repeat", 1)))),
                }
                out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    merged = dict(existing)
    merged.update(new_records)
    records = sorted(merged.values(), key=lambda r: (r["case_id"], r["condition"], int(r.get("repeat", 1))))
    payload = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "stage": stage,
        "variant": args.variant,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "n_records": len(records),
        "n_ok": sum(1 for r in records if r.get("tri_ok")),
        "repeats": repeats,
        "condition_sha256": sha,
        "condition_manifest": str(manifest_path.relative_to(ROOT)).replace("\\", "/"),
        "records": records,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] wrote {out_path}: n_records={payload['n_records']} n_ok={payload['n_ok']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
