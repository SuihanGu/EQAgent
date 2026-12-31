# -*- coding: utf-8 -*-
"""Build the Stage 2 (50-event) full-system vs direct-RAG/AVeriTeC comparison table."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
for p in (ROOT, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from reliability_v2_variants_analysis import (  # noqa: E402
    _metrics,
    _raw_llm_records,
)

REL = ROOT / "evaluation/reliability_v2"
RUN_DIR = REL / "runs"
OUT_DIR = REL / "analysis"
TABLES = OUT_DIR / "tables"
TABLES.mkdir(parents=True, exist_ok=True)


def _load(name: str) -> list[dict]:
    path = RUN_DIR / name
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [r for r in data.get("records", []) if r.get("tri_ok")]


def main() -> int:
    main_recs = _load("track_a_stage2_v1.json")
    direct = _load("track_a_stage2_direct_rag_v1.json")
    averitec = _load("track_a_stage2_averitec_v1.json")
    raw = _raw_llm_records(main_recs)

    phys_only = []
    for r in main_recs:
        nr = dict(r)
        flag = "不相容" in str((r.get("physical_constraint") or {}).get("verdict") or "")
        nr["alert_flag"] = flag
        nr["unreliability_score"] = 100 if flag else 0
        phys_only.append(nr)

    variants = {
        "full_eq_agent": _metrics("full_eq_agent", main_recs),
        "direct_rag_same_evidence": _metrics("direct_rag_same_evidence", direct)
        if direct
        else {"variant": "direct_rag_same_evidence", "available": False},
        "averitec_style": _metrics("averitec_style", averitec)
        if averitec
        else {"variant": "averitec_style", "available": False},
        "tri_raw_llm": _metrics("tri_raw_llm", raw),
        "physical_only": _metrics("physical_only", phys_only),
    }

    rows = []
    for k, v in variants.items():
        b = v.get("binary_alert_primary") or {}
        rows.append({
            "variant": k,
            "n_records": v.get("n_records"),
            "auroc_record": v.get("auroc_record"),
            "auroc_ci95_low": (v.get("auroc_cluster_bootstrap") or {}).get("ci95_low"),
            "auroc_ci95_high": (v.get("auroc_cluster_bootstrap") or {}).get("ci95_high"),
            "precision": b.get("precision"),
            "recall": b.get("recall"),
            "f1": b.get("f1"),
            "specificity": b.get("specificity"),
            "balanced_accuracy": b.get("balanced_accuracy"),
            "false_alarm_rate": b.get("false_alarm_rate"),
            "A0_alert_rate": v.get("false_alarm_A0"),
            "A1_alert_rate": v.get("false_alarm_A1"),
            "B1_alert_rate": (v.get("alert_rate_by_condition") or {}).get("B1"),
            "B2_alert_rate": (v.get("alert_rate_by_condition") or {}).get("B2"),
            "B3_alert_rate": (v.get("alert_rate_by_condition") or {}).get("B3"),
            "B4_alert_rate": (v.get("alert_rate_by_condition") or {}).get("B4"),
            "B5_alert_rate": (v.get("alert_rate_by_condition") or {}).get("B5"),
            "C_abstain_rate": v.get("abstain_rate_C"),
            "mean_credibility": v.get("mean_credibility"),
        })

    fields = list(rows[0].keys())
    with (TABLES / "table8_stage2_baseline_comparison_v1.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    md = ["| " + " | ".join(fields) + " |", "|" + "---|" * len(fields)]
    for r in rows:
        md.append("| " + " | ".join(str(r.get(k, "")) for k in fields) + " |")
    (TABLES / "table8_stage2_baseline_comparison_v1.md").write_text(
        "\n".join(md) + "\n", encoding="utf-8"
    )

    out = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "stage": "track_a_stage2",
        "comparison": variants,
        "note": (
            "Stage 2 (50 events, 1200 records). full_eq_agent=deterministic tri-checker + postprocess; "
            "direct_rag_same_evidence=one-call same-evidence prompt; "
            "averitec_style=one-call AVeriTeC-style four-way evidence-verification adaptation; "
            "tri_raw_llm=raw LLM fields before deterministic postprocess; "
            "physical_only=deterministic physical constraint verdict only."
        ),
    }
    (OUT_DIR / "track_a_stage2_baseline_comparison_v1.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
