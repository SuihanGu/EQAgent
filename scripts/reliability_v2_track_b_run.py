# -*- coding: utf-8 -*-
"""Run Track B pilot real-world false/reliable paired claims through EQ-Agent tri-checker."""

from __future__ import annotations

import argparse
import hashlib
import json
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
from eq_agent.tri_checker import run_tri_consistency_check  # noqa: E402

REL = ROOT / "evaluation/reliability_v2"
COND_PATH = REL / "conditions/track_b_pilot_conditions.jsonl"
MANIFEST_PATH = REL / "conditions/track_b_pilot_manifest.json"
DEFAULT_OUT = REL / "runs/track_b_pilot_v1.json"


def _score_one(row: dict, ctx: dict, repeat: int) -> dict:
    ev = row["event"]
    text = row["report_text"]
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
            experiment_injected_news=False,
            physical_constraint_summary=phys["physical_constraint_summary"],
            is_domestic_china=ctx["is_domestic_china"],
        )
    except Exception as exc:  # noqa: BLE001
        tri = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    parsed = tri.get("parsed") if isinstance(tri.get("parsed"), dict) else {}
    return {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "track": "track_b_pilot",
        "pair_id": row["pair_id"],
        "case_id": row["case_id"],
        "label": row["label"],
        "expected_label": row["expected_label"],
        "expected_alert": row["expected_alert"],
        "pair_role": row["pair_role"],
        "repeat": repeat,
        "report_text": text,
        "source_url": row.get("source_url"),
        "source_title": row.get("source_title"),
        "source_sha256": row.get("source_sha256"),
        "is_domestic_china": row["is_domestic_china"],
        "physical_constraint": {
            "estimated_mmi": phys.get("estimated_mmi"),
            "verdict": phys.get("verdict"),
        },
        "tri_ok": bool(tri.get("ok")),
        "tri_error": tri.get("error"),
        "physical_consistency": parsed.get("physical_consistency"),
        "raw_physical_consistency": tri.get("raw_physical_consistency"),
        "final_physical_consistency": tri.get("final_physical_consistency"),
        "conflict_type": parsed.get("conflict_type"),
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
        "original_parsed": tri.get("original_parsed"),
    }


def main() -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    raw_bytes = COND_PATH.read_bytes()
    sha = hashlib.sha256(raw_bytes).hexdigest()
    if sha != manifest.get("sha256"):
        raise SystemExit("Track B condition hash mismatch")
    rows = [json.loads(x) for x in raw_bytes.decode("utf-8").splitlines() if x.strip()]
    cases = {c["id"]: c for c in json.loads((ROOT / "evaluation/cases.json").read_text(encoding="utf-8"))["cases"]}
    contexts = {cid: r2c._context(cases[cid]) for cid in sorted({r["case_id"] for r in rows})}
    repeats = max(1, int(args.repeats))
    out_path = Path(args.out) if args.out.strip() else DEFAULT_OUT
    if not out_path.is_absolute():
        out_path = ROOT / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)

    tasks = [(r, rep) for r in rows for rep in range(1, repeats + 1)]
    print(f"[plan] rows={len(rows)} repeats={repeats} pending={len(tasks)}", flush=True)
    records = []

    def work(item):
        row, rep = item
        t0 = time.time()
        rec = _score_one(row, contexts[row["case_id"]], rep)
        rec["elapsed_s"] = round(time.time() - t0, 2)
        return rec

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = [ex.submit(work, t) for t in tasks]
        for i, fut in enumerate(as_completed(futs), 1):
            try:
                rec = fut.result()
            except Exception as exc:  # noqa: BLE001
                print("fail", type(exc).__name__, exc)
                continue
            records.append(rec)
            print(
                f"  [{i}/{len(tasks)}] {rec['pair_id']} {rec['label']} r{rec['repeat']} "
                f"ok={rec['tri_ok']} verdict={rec.get('reliability_verdict')} "
                f"cred={rec.get('realtime_report_credibility_0_100')}",
                flush=True,
            )
            if i % 20 == 0:
                payload = {
                    "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
                    "track": "track_b_pilot",
                    "updated_at": datetime.now().isoformat(timespec="seconds"),
                    "n_records": len(records),
                    "n_ok": sum(1 for r in records if r.get("tri_ok")),
                    "repeats": repeats,
                    "condition_sha256": sha,
                    "records": sorted(records, key=lambda r: (r["pair_id"], r["label"], int(r.get("repeat", 1)))),
                }
                out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    records.sort(key=lambda r: (r["pair_id"], r["label"], int(r.get("repeat", 1))))
    payload = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "track": "track_b_pilot",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "n_records": len(records),
        "n_ok": sum(1 for r in records if r.get("tri_ok")),
        "repeats": repeats,
        "condition_sha256": sha,
        "condition_manifest": str(MANIFEST_PATH.relative_to(ROOT)).replace("\\", "/"),
        "records": records,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] wrote {out_path}: n_records={payload['n_records']} n_ok={payload['n_ok']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
