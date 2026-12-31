# -*- coding: utf-8 -*-
"""Analyze Track B pilot real-world false/reliable claims."""

from __future__ import annotations

import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
for p in (ROOT, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from reliability_v2_analysis import _auroc, _cluster_bootstrap_auroc, _ece_brier, _percentile

REL = ROOT / "evaluation/reliability_v2"
RUN_PATH = REL / "runs/track_b_pilot_v1.json"
OUT_DIR = REL / "analysis"
TABLES = OUT_DIR / "tables"
TABLES.mkdir(parents=True, exist_ok=True)


def _alert(r: dict) -> bool:
    if isinstance(r.get("alert_flag"), bool):
        return r["alert_flag"]
    return bool(r.get("reliability_verdict") == "不可靠")


def _binary(rows: list[dict]) -> dict:
    tp = fp = tn = fn = 0
    for r in rows:
        pred = _alert(r)
        actual = r["expected_label"] == "unreliable"
        if pred and actual:
            tp += 1
        elif pred and not actual:
            fp += 1
        elif not pred and actual:
            fn += 1
        else:
            tn += 1
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    specificity = tn / (tn + fp) if tn + fp else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "specificity": round(specificity, 3),
        "balanced_accuracy": round((recall + specificity) / 2, 3),
        "false_alarm_rate": round(fp / (fp + tn), 3) if fp + tn else 0.0,
    }


def main() -> int:
    data = json.loads(RUN_PATH.read_text(encoding="utf-8"))
    rows = [r for r in data.get("records", []) if r.get("tri_ok")]
    for r in rows:
        score = r.get("unreliability_score")
        if not isinstance(score, (int, float)):
            cred = r.get("realtime_report_credibility_0_100")
            score = 100 - float(cred) if isinstance(cred, (int, float)) else 50.0
        r["_score"] = float(score)
    pairs = [(r["_score"], 1 if r["expected_label"] == "unreliable" else 0) for r in rows]
    auroc = _auroc(pairs)
    # cluster bootstrap by pair_id (each pair has one reliable and one unreliable)
    by_pair = defaultdict(list)
    for r in rows:
        by_pair[r["pair_id"]].append(r)
    pair_ids = sorted(by_pair)
    import random

    rng = random.Random(20261223)
    boot = []
    for _ in range(5000):
        sample = [rng.choice(pair_ids) for _ in pair_ids]
        ps = []
        for pid in sample:
            for r in by_pair[pid]:
                ps.append((r["_score"], 1 if r["expected_label"] == "unreliable" else 0))
        a = _auroc(ps)
        if a is not None:
            boot.append(a)
    ci = {
        "n_boot": 5000,
        "seed": 20261223,
        "ci95_low": round(_percentile(boot, 0.025), 3) if boot else None,
        "ci95_high": round(_percentile(boot, 0.975), 3) if boot else None,
    }

    per_role = {}
    for role, label in [("fact_check_derived_false_claim", "unreliable"), ("same_event_official_reliable_statement", "reliable")]:
        rs = [r for r in rows if r["expected_label"] == label]
        creds = [float(r["realtime_report_credibility_0_100"]) for r in rs if isinstance(r.get("realtime_report_credibility_0_100"), (int, float))]
        per_role[label] = {
            "n": len(rs),
            "alert_rate": round(sum(1 for r in rs if _alert(r)) / max(1, len(rs)), 3),
            "verdict_counts": dict(Counter(str(r.get("reliability_verdict") or "缺失") for r in rs)),
            "conflict_type_counts": dict(Counter(str(r.get("conflict_type") or "缺失") for r in rs)),
            "physical_counts": dict(Counter(str(r.get("final_physical_consistency") or "") for r in rs)),
            "mean_credibility": round(statistics.mean(creds), 1) if creds else None,
        }

    calib = _ece_brier([(r["_score"] / 100.0, 1 if r["expected_label"] == "unreliable" else 0) for r in rows])
    by_case = {}
    for cid in sorted({r["case_id"] for r in rows}):
        cr = [r for r in rows if r["case_id"] == cid]
        by_case[cid] = {
            "n": len(cr),
            "unreliable_alert_rate": round(sum(1 for r in cr if r["expected_label"] == "unreliable" and _alert(r)) / max(1, sum(1 for r in cr if r["expected_label"] == "unreliable")), 3),
            "reliable_alert_rate": round(sum(1 for r in cr if r["expected_label"] == "reliable" and _alert(r)) / max(1, sum(1 for r in cr if r["expected_label"] == "reliable")), 3),
        }

    out = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "track": "track_b_pilot",
        "status": "pilot_extracted_claims_not_expert_blind_reviewed",
        "source": str(RUN_PATH.relative_to(ROOT)).replace("\\", "/"),
        "n_records": len(rows),
        "n_pairs": len({r["pair_id"] for r in rows}),
        "n_cases": len({r["case_id"] for r in rows}),
        "repeats": int(data.get("repeats") or 1),
        "primary_auroc": round(auroc, 3) if auroc is not None else None,
        "pair_cluster_ci": ci,
        "binary_alert": _binary(rows),
        "per_role": per_role,
        "calibration": calib,
        "by_case": by_case,
        "limitations": [
            "Track B pilot uses LLM-extracted claims from fact-check pages; claims may mix background facts and may not be complete original social posts.",
            "Reliable pairs use existing official baseline summaries, not independently retrieved news articles.",
            "No expert blind review; labels are source-derived (public fact-check/official).",
            "Pilot only; not for confirmatory claims.",
        ],
    }
    (OUT_DIR / "track_b_pilot_v1_analysis.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    table_rows = [
        {"metric": "AUROC", "value": out["primary_auroc"]},
        {"metric": "CI95 low", "value": ci["ci95_low"]},
        {"metric": "CI95 high", "value": ci["ci95_high"]},
        *[{k: v for k, v in {"metric": k, "value": v}.items()} for k, v in out["binary_alert"].items()],
        {"metric": "ECE", "value": calib["ece"]},
        {"metric": "Brier", "value": calib["brier"]},
        {"metric": "unreliable_alert_rate", "value": per_role["unreliable"]["alert_rate"]},
        {"metric": "reliable_false_alarm_rate", "value": per_role["reliable"]["alert_rate"]},
    ]
    with (TABLES / "table8_track_b_pilot_v1.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["metric", "value"])
        w.writeheader()
        w.writerows(table_rows)
    md = ["| metric | value |", "|---|---|"] + [f"| {r['metric']} | {r['value']} |" for r in table_rows]
    (TABLES / "table8_track_b_pilot_v1.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({
        "n_records": out["n_records"],
        "n_pairs": out["n_pairs"],
        "n_cases": out["n_cases"],
        "primary_auroc": out["primary_auroc"],
        "ci": ci,
        "binary_alert": out["binary_alert"],
        "per_role": per_role,
        "calibration": calib,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
