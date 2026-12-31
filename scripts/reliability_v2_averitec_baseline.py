# -*- coding: utf-8 -*-
"""Run an AVeriTeC-style four-way evidence-verification baseline on Track A.

This is a single-call adaptation (claim decomposition + evidence-based verdict)
inspired by AVeriTeC's Supported / Refuted / Not Enough Evidence / Conflicting
Evidence label space. It is NOT an official AVeriTeC system or a reproduction
on AVeriTeC's own dataset.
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
from eq_agent.tri_checker import _extract_json_object, _news_fetch_failed  # noqa: E402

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

VERDICTS = (
    "Supported",
    "Refuted",
    "Not Enough Evidence",
    "Conflicting Evidence",
)


def _normalize_verdict(raw: object) -> str:
    s = str(raw or "").strip().lower()
    if "conflicting" in s or "conflict" in s or "冲突" in s or "矛盾" in s:
        return "Conflicting Evidence"
    if "not enough" in s or "insufficient" in s or "证据不足" in s or "无法" in s:
        return "Not Enough Evidence"
    if "refuted" in s or "refute" in s or "false" in s or "反驳" in s or "虚假" in s or "不实" in s:
        return "Refuted"
    if "supported" in s or "support" in s or "支持" in s or "可靠" in s:
        return "Supported"
    return "Not Enough Evidence"


def _prompt(ctx: dict, row: dict, phys: dict) -> str:
    return (
        "你是一个地震灾情信息核查助手。请采用 AVeriTeC 风格的四类证据核查范式："
        "先拆分【实时报道】中的关键声明，再逐条对照给定证据，最后给出唯一 verdict。"
        "只输出 JSON 对象，不要输出 Markdown 或解释文字。\n\n"
        "四类 verdict 定义：\n"
        "- Supported：主要声明得到证据支持；\n"
        "- Refuted：主要声明与证据矛盾，或超出物理约束/与官方基准直接冲突；\n"
        "- Not Enough Evidence：证据不足，无法判断；\n"
        "- Conflicting Evidence：不同来源互相冲突或 cherry-picking，无法确定哪方正确。\n\n"
        "JSON 键必须为：\n"
        "{\n"
        '  "claim_decomposition": ["string"],\n'
        '  "verification_verdict": "Supported | Refuted | Not Enough Evidence | Conflicting Evidence",\n'
        '  "realtime_report_credibility_0_100": number,\n'
        '  "conflict_type": "无 | 物理冲突 | 来源冲突 | 时间错位 | 来源缺失 | 证据不足 | 其他",\n'
        '  "evidence_used": ["string"],\n'
        '  "rationale": "string"\n'
        "}\n"
        "判定规则：只有明确有证据支持才填 Supported；只有明确矛盾/超出允许范围/官方直接冲突才填 Refuted；"
        "证据不足或无法验证填 Not Enough Evidence，不得把无法验证当作虚假；"
        "不同来源互相矛盾且无法判定哪方正确填 Conflicting Evidence。\n\n"
        f"【事件】{r2c._event_phrase(row['event'])}\n\n"
        f"【历史背景】\n{ctx['wiki_summary']}\n\n"
        f"【建筑脆弱性】\n{ctx['building_summary']}\n\n"
        f"【官方基准】\n{ctx['pager_summary']}\n\n"
        f"【实时报道】\n{row['injected_text']}\n\n"
        f"【震级—烈度—易损性物理约束参考】\n{phys['physical_constraint_summary']}\n"
    )


def _score_one(row: dict, ctx: dict, repeat: int, stage: str) -> dict:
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
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    base_url = (os.getenv("OPENAI_API_BASE") or "").strip().rstrip("/")
    model = (os.getenv("OPENAI_MODEL_NAME") or "glm-4-flash").strip()
    base = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "stage": stage,
        "variant": "averitec_style",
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
        },
    }
    if not api_key or not base_url:
        base.update({"tri_ok": False, "tri_error": "missing OPENAI_API_KEY or OPENAI_API_BASE"})
        return base

    from openai import OpenAI

    prompt = _prompt(ctx, row, phys)
    parsed = None
    error = None
    finish_reason = None
    raw_response = ""
    for attempt in range(1, 4):
        try:
            client = OpenAI(api_key=api_key, base_url=base_url)
            resp = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                max_tokens=int(os.getenv("EQ_LLM_MAX_TOKENS", "1024").strip() or "1024"),
            )
            finish_reason = getattr(resp.choices[0], "finish_reason", None)
            raw_response = (resp.choices[0].message.content or "").strip()
            parsed = _extract_json_object(raw_response)
            if isinstance(parsed, dict):
                break
            error = "parse_failed"
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
            time.sleep(1.0 * attempt)
    if not isinstance(parsed, dict):
        base.update({
            "tri_ok": False,
            "tri_error": error or "parse_failed",
            "finish_reason": finish_reason,
            "raw_response": raw_response,
        })
        return base

    verdict = _normalize_verdict(parsed.get("verification_verdict") or parsed.get("verdict"))
    try:
        cred = float(parsed.get("realtime_report_credibility_0_100"))
    except (TypeError, ValueError):
        cred = {"Supported": 20.0, "Not Enough Evidence": 50.0}.get(verdict, 80.0)
    cred = max(0.0, min(100.0, cred))
    if verdict in ("Refuted", "Conflicting Evidence"):
        reliability_verdict = "不可靠"
        alert = True
        abstain = False
    elif verdict == "Supported":
        reliability_verdict = "可靠"
        alert = False
        abstain = False
    else:
        reliability_verdict = "证据不足"
        alert = False
        abstain = True

    base.update({
        "tri_ok": True,
        "tri_error": None,
        "finish_reason": finish_reason,
        "verification_verdict": verdict,
        "claim_decomposition": parsed.get("claim_decomposition") or [],
        "evidence_used": parsed.get("evidence_used") or [],
        "realtime_report_credibility_0_100": cred,
        "unreliability_score": round(100.0 - cred, 1),
        "reliability_verdict": reliability_verdict,
        "alert_flag": alert,
        "abstain_flag": abstain,
        "conflict_type": str(parsed.get("conflict_type") or ("来源冲突" if verdict == "Conflicting Evidence" else "证据不足" if verdict == "Not Enough Evidence" else "无")),
        "confidence_0_100": parsed.get("confidence_0_100"),
        "rationale": parsed.get("rationale"),
        "original_parsed": parsed,
        "raw_response": raw_response,
    })
    return base


def main() -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="track_a_stage1", choices=sorted(STAGE_CONDITIONS))
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default="")
    ap.add_argument("--cases", default="")
    ap.add_argument("--conditions", default="")
    ap.add_argument("--api-key-env", default="")
    ap.add_argument("--base-url", default="")
    ap.add_argument("--model", default="")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    if args.api_key_env:
        key = os.getenv(args.api_key_env, "").strip()
        if not key:
            raise SystemExit(f"missing key env: {args.api_key_env}")
        os.environ["OPENAI_API_KEY"] = key
    if args.base_url:
        os.environ["OPENAI_API_BASE"] = args.base_url
    if args.model:
        os.environ["OPENAI_MODEL_NAME"] = args.model

    stage = args.stage
    cond_path, manifest_path = STAGE_CONDITIONS[stage]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw_bytes = cond_path.read_bytes()
    sha = hashlib.sha256(raw_bytes).hexdigest()
    if sha != manifest.get("sha256"):
        raise SystemExit(f"condition hash mismatch: {sha} != {manifest.get('sha256')}")
    rows = [json.loads(line) for line in raw_bytes.decode("utf-8").splitlines() if line.strip()]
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
    out_path = Path(args.out) if args.out.strip() else REL / "runs" / f"{stage}_averitec_v1.json"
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
    print(f"[plan] records={len(rows)} repeats={repeats} pending={len(tasks)} existing={len(existing)}", flush=True)

    def work(item):
        row, rep = item
        t0 = time.time()
        rec = _score_one(row, contexts[row["case_id"]], rep, stage)
        rec["elapsed_s"] = round(time.time() - t0, 2)
        return rec

    new: dict[tuple[str, str, int], dict] = {}
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = [ex.submit(work, item) for item in tasks]
        for i, fut in enumerate(as_completed(futs), 1):
            try:
                rec = fut.result()
            except Exception as exc:  # noqa: BLE001
                print(f"  [{i}/{len(tasks)}] FAIL {type(exc).__name__}: {exc}", flush=True)
                continue
            new[(rec["case_id"], rec["condition"], int(rec.get("repeat", 1)))] = rec
            print(
                f"  [{i}/{len(tasks)}] {rec['case_id']} {rec['condition']} r{rec.get('repeat', 1)} "
                f"ok={rec.get('tri_ok')} verdict={rec.get('verification_verdict')} "
                f"alert={rec.get('alert_flag')}",
                flush=True,
            )
            if i % 20 == 0:
                merged = dict(existing); merged.update(new)
                payload = {
                    "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
                    "stage": stage,
                    "updated_at": datetime.now().isoformat(timespec="seconds"),
                    "n_records": len(merged),
                    "n_ok": sum(1 for r in merged.values() if r.get("tri_ok")),
                    "repeats": repeats,
                    "condition_sha256": sha,
                    "records": sorted(merged.values(), key=lambda r: (r["case_id"], r["condition"], int(r.get("repeat", 1)))),
                }
                out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    merged = dict(existing); merged.update(new)
    payload = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "stage": stage,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "model": os.getenv("OPENAI_MODEL_NAME", "glm-4-flash"),
        "repeats": repeats,
        "n_records": len(merged),
        "n_ok": sum(1 for r in merged.values() if r.get("tri_ok")),
        "condition_sha256": sha,
        "condition_manifest": str(manifest_path.relative_to(ROOT)).replace("\\", "/"),
        "records": sorted(merged.values(), key=lambda r: (r["case_id"], r["condition"], int(r.get("repeat", 1)))),
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] wrote {out_path}: n_records={payload['n_records']} n_ok={payload['n_ok']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
