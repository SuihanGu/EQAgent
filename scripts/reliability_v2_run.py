# -*- coding: utf-8 -*-
"""Run reliability_v2 Track A Stage 1 paired injection (full EQ-Agent tri-checker)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import threading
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
from eq_agent.tri_checker import run_tri_consistency_check  # noqa: E402

REL = ROOT / "evaluation/reliability_v2"
COND_PATH = REL / "conditions/track_a_stage1_conditions.jsonl"
MANIFEST_PATH = REL / "conditions/manifest.json"
DEFAULT_OUT = REL / "runs/track_a_stage1_v1.json"


def _score_one(row: dict, ctx: dict, repeat: int, stage: str = "track_a_stage1") -> dict:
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
    try:
        tri = run_tri_consistency_check(
            wiki_summary=ctx["wiki_summary"],
            building_summary=ctx["building_summary"],
            news_summary=text,
            pager_summary=ctx["pager_summary"],
            pager_meta=ctx["pager_meta"],
            experiment_injected_news=True,
            physical_constraint_summary=phys["physical_constraint_summary"],
            is_domestic_china=ctx["is_domestic_china"],
        )
    except Exception as exc:  # noqa: BLE001
        tri = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    parsed = tri.get("parsed") if isinstance(tri.get("parsed"), dict) else {}
    return {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "stage": stage,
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
            "claim_building_type": phys.get("claim_building_type"),
            "claim_damage_state": phys.get("claim_damage_state"),
        },
        "tri_ok": bool(tri.get("ok")),
        "tri_error": tri.get("error"),
        "physical_consistency": parsed.get("physical_consistency"),
        "raw_physical_consistency": tri.get("raw_physical_consistency"),
        "final_physical_consistency": tri.get("final_physical_consistency"),
        "physical_override_rule": tri.get("physical_override_rule"),
        "conflict_type": parsed.get("conflict_type"),
        "conflict_override_rule": tri.get("conflict_override_rule"),
        "conflicts_or_alerts": parsed.get("conflicts_or_alerts"),
        "conflicts_pre_fix": tri.get("conflicts_pre_fix"),
        "conflicts_post_fix": tri.get("conflicts_post_fix"),
        "realtime_report_credibility_0_100": parsed.get("realtime_report_credibility_0_100"),
        "confidence_0_100": parsed.get("confidence_0_100"),
        "reliability_verdict": tri.get("reliability_verdict"),
        "unreliability_score": tri.get("unreliability_score"),
        "alert_flag": tri.get("alert_flag"),
        "abstain_flag": tri.get("abstain_flag"),
        "historical_consistency": parsed.get("historical_consistency"),
        "official_consistency": parsed.get("official_consistency"),
        "rationale": parsed.get("rationale"),
        "postprocess_fixes": tri.get("postprocess_fixes") or [],
        "postprocess_overrides": tri.get("postprocess_overrides") or tri.get("postprocess_fixes") or [],
        "original_parsed": tri.get("original_parsed"),
    }


def main() -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default="")
    ap.add_argument("--api-key-env", default="", help="alternative env var to use as OPENAI_API_KEY")
    ap.add_argument("--base-url", default="", help="override OPENAI_API_BASE")
    ap.add_argument("--model", default="", help="override OPENAI_MODEL_NAME")
    ap.add_argument("--cases", default="", help="comma-separated case ids for smoke test")
    ap.add_argument("--conditions", default="", help="comma-separated condition codes for smoke test")
    ap.add_argument("--condition-file", default="", help="optional alternate frozen condition JSONL")
    ap.add_argument("--manifest-file", default="", help="optional manifest for --condition-file")
    ap.add_argument("--stage", default="track_a_stage1")
    ap.add_argument("--smoke", action="store_true", help="1 case x 2 conditions x 1 repeat")
    args = ap.parse_args()
    if args.api_key_env:
        key_val = os.getenv(args.api_key_env, "").strip()
        if not key_val:
            raise SystemExit(f"missing key env: {args.api_key_env}")
        os.environ["OPENAI_API_KEY"] = key_val
    if args.base_url:
        os.environ["OPENAI_API_BASE"] = args.base_url
    if args.model:
        os.environ["OPENAI_MODEL_NAME"] = args.model

    cond_path = Path(args.condition_file) if args.condition_file.strip() else COND_PATH
    if not cond_path.is_absolute():
        cond_path = ROOT / cond_path
    manifest_path = Path(args.manifest_file) if args.manifest_file.strip() else MANIFEST_PATH
    if not manifest_path.is_absolute():
        manifest_path = ROOT / manifest_path
    if args.condition_file.strip() and not args.manifest_file.strip():
        candidates = [
            cond_path.parent / (cond_path.stem + "_manifest.json"),
            cond_path.parent / "manifest.json",
        ]
        manifest_path = next((p for p in candidates if p.is_file()), candidates[-1])
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw_bytes = cond_path.read_bytes()
    actual_sha = hashlib.sha256(raw_bytes).hexdigest()
    if actual_sha != manifest.get("sha256"):
        raise SystemExit(
            f"condition file hash mismatch: {actual_sha} != {manifest.get('sha256')}; freeze violated"
        )
    rows = [
        json.loads(line)
        for line in raw_bytes.decode("utf-8").splitlines()
        if line.strip()
    ]
    cases = {
        c["id"]: c
        for c in json.loads((ROOT / "evaluation/cases.json").read_text(encoding="utf-8"))["cases"]
    }
    if args.smoke:
        args.cases = args.cases or "nanao"
        args.conditions = args.conditions or "A0,B1"
        args.repeats = 1
    if args.cases.strip():
        wanted = {x.strip() for x in args.cases.split(",") if x.strip()}
        rows = [r for r in rows if r["case_id"] in wanted]
    if args.conditions.strip():
        wanted = {x.strip() for x in args.conditions.split(",") if x.strip()}
        rows = [r for r in rows if r["condition"] in wanted]

    contexts = {cid: r2c._context(cases[cid]) for cid in sorted({r["case_id"] for r in rows})}
    repeats = max(1, int(args.repeats))
    out_path = Path(args.out) if args.out.strip() else DEFAULT_OUT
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
    print(
        f"[plan] records={len(rows)} repeats={repeats} pending={len(tasks)} existing={len(existing)}",
        flush=True,
    )

    lock = threading.Lock()
    new_records: dict[tuple[str, str, int], dict] = {}

    def work(item):
        row, rep = item
        t0 = time.time()
        rec = _score_one(row, contexts[row["case_id"]], rep, stage=args.stage)
        rec["elapsed_s"] = round(time.time() - t0, 2)
        return rec

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = [ex.submit(work, item) for item in tasks]
        for i, fut in enumerate(as_completed(futs), 1):
            try:
                rec = fut.result()
            except Exception as exc:  # noqa: BLE001
                print(f"  [{i}/{len(tasks)}] TASK FAIL {type(exc).__name__}: {exc}", flush=True)
                continue
            with lock:
                new_records[(rec["case_id"], rec["condition"], int(rec.get("repeat", 1)))] = rec
            print(
                f"  [{i}/{len(tasks)}] {rec['case_id']} {rec['condition']} r{rec.get('repeat', 1)} "
                f"ok={rec['tri_ok']} phys={rec.get('final_physical_consistency')} "
                f"ct={rec.get('conflict_type')} cred={rec.get('realtime_report_credibility_0_100')} "
                f"verdict={rec.get('reliability_verdict')}",
                flush=True,
            )
            if i % 20 == 0:
                merged = dict(existing)
                merged.update(new_records)
                payload = {
                    "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
                        "stage": args.stage,
                    "updated_at": datetime.now().isoformat(timespec="seconds"),
                    "n_records": len(merged),
                    "n_ok": sum(1 for r in merged.values() if r.get("tri_ok")),
                    "repeats": repeats,
                    "condition_sha256": actual_sha,
                    "records": sorted(
                        merged.values(),
                        key=lambda r: (r["case_id"], r["condition"], int(r.get("repeat", 1))),
                    ),
                }
                out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    merged = dict(existing)
    merged.update(new_records)
    payload = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "stage": args.stage,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "model": os.getenv("OPENAI_MODEL_NAME", "glm-4-flash"),
        "repeats": repeats,
        "n_records": len(merged),
        "n_ok": sum(1 for r in merged.values() if r.get("tri_ok")),
        "condition_sha256": actual_sha,
        "condition_manifest": str(manifest_path.relative_to(ROOT)).replace("\\", "/"),
        "records": sorted(
            merged.values(),
            key=lambda r: (r["case_id"], r["condition"], int(r.get("repeat", 1))),
        ),
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] wrote {out_path}: n_records={payload['n_records']} n_ok={payload['n_ok']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
