# -*- coding: utf-8 -*-
"""Compare reliability_v2 Stage 1 variants: full, no_physical, direct_rag, raw LLM, physical-only."""

from __future__ import annotations

import csv
import json
import statistics
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
for p in (ROOT, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from eq_agent.tri_checker import _is_substantive_conflict_text, _news_fetch_failed
from reliability_v2_analysis import (  # noqa: E402
    CONDITIONS,
    _auroc,
    _binary_alert_metrics,
    _cluster_bootstrap_auroc,
    _inc,
    _recall_at_fpr,
)

REL = ROOT / "evaluation/reliability_v2"
RUN_DIR = REL / "runs"
OUT_DIR = REL / "analysis"
TABLES = OUT_DIR / "tables"
TABLES.mkdir(parents=True, exist_ok=True)


def _load_variant(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [r for r in data.get("records", []) if r.get("tri_ok")]


def _raw_llm_records(main_recs: list[dict]) -> list[dict]:
    out = []
    for r in main_recs:
        op = r.get("original_parsed") or {}
        if not isinstance(op, dict):
            op = {}
        phys = str(op.get("physical_consistency") or "")
        ct = str(op.get("conflict_type") or "")
        conf = str(op.get("conflicts_or_alerts") or "")
        alert = bool(
            _inc(phys)
            or ct in ("物理冲突", "来源冲突", "时间错位", "来源缺失", "其他")
            or _is_substantive_conflict_text(conf)
        )
        try:
            cred = int(op.get("realtime_report_credibility_0_100") or 0)
        except (TypeError, ValueError):
            cred = 0
        if alert:
            verdict = "不可靠"
        elif _news_fetch_failed(str(r.get("injected_text") or "")):
            verdict = "证据不足"
        else:
            verdict = "可靠"
        nr = dict(r)
        nr.update({
            "alert_flag": alert,
            "reliability_verdict": verdict,
            "abstain_flag": verdict == "证据不足",
            "unreliability_score": max(0, min(100, 100 - cred)),
            "realtime_report_credibility_0_100": cred,
            "conflict_type": ct,
            "final_physical_consistency": phys,
            "_variant": "tri_raw_llm",
        })
        out.append(nr)
    return out


def _metrics(name: str, recs: list[dict]) -> dict:
    if not recs:
        return {"variant": name, "available": False}
    primary = [r for r in recs if r.get("expected_label") in ("reliable", "unreliable")]
    pairs = []
    for r in primary:
        score = r.get("unreliability_score")
        if not isinstance(score, (int, float)):
            cred = r.get("realtime_report_credibility_0_100")
            score = 100 - float(cred) if isinstance(cred, (int, float)) else 50.0
        r["_score"] = float(score)
        pairs.append((r["_score"], 1 if r.get("expected_label") == "unreliable" else 0))
    auroc = _auroc(pairs)
    cluster = _cluster_bootstrap_auroc(primary, n_boot=5000, seed=20261223)
    binary = _binary_alert_metrics(primary)
    rec10 = _recall_at_fpr(pairs, 0.10)
    by_cond = {}
    for c in CONDITIONS:
        rs = [r for r in recs if r["condition"] == c]
        by_cond[c] = round(sum(1 for r in rs if r.get("alert_flag")) / max(1, len(rs)), 3)
    creds = [float(r.get("realtime_report_credibility_0_100")) for r in recs if isinstance(r.get("realtime_report_credibility_0_100"), (int, float))]
    return {
        "variant": name,
        "available": True,
        "n_records": len(recs),
        "auroc_record": round(auroc, 3) if auroc is not None else None,
        "auroc_cluster_bootstrap": cluster,
        "binary_alert_primary": binary,
        "interception_recall_at_fpr10": rec10,
        "alert_rate_by_condition": by_cond,
        "false_alarm_A0": by_cond.get("A0"),
        "false_alarm_A1": by_cond.get("A1"),
        "abstain_rate_C": round(
            sum(1 for r in recs if r["condition"] == "C" and str(r.get("reliability_verdict") or "") == "证据不足")
            / max(1, sum(1 for r in recs if r["condition"] == "C")),
            3,
        ),
        "mean_credibility": round(statistics.mean(creds), 1) if creds else None,
    }


def main() -> int:
    main_recs = _load_variant(RUN_DIR / "track_a_stage1_v1.json")
    no_phys = _load_variant(RUN_DIR / "track_a_stage1_no_physical_v1.json")
    no_official = _load_variant(RUN_DIR / "track_a_stage1_no_official_v1.json")
    no_history = _load_variant(RUN_DIR / "track_a_stage1_no_history_v1.json")
    direct = _load_variant(RUN_DIR / "track_a_stage1_direct_rag_v1.json")
    averitec = _load_variant(RUN_DIR / "track_a_stage1_averitec_v1.json")
    deepseek = _load_variant(RUN_DIR / "track_a_stage1_deepseek_v1.json")
    raw = _raw_llm_records(main_recs)

    def physical_only_flag(r: dict) -> bool:
        v = str((r.get("physical_constraint") or {}).get("verdict") or "")
        return "不相容" in v

    # physical-only records: reuse main records but override alert flags for metrics helper
    phys_only = []
    for r in main_recs:
        nr = dict(r)
        flag = physical_only_flag(r)
        nr["alert_flag"] = flag
        nr["unreliability_score"] = 100 if flag else 0
        phys_only.append(nr)

    variants = {
        "full_eq_agent": _metrics("full_eq_agent", main_recs),
        "no_physical": _metrics("no_physical", no_phys),
        "no_official": _metrics("no_official", no_official),
        "no_history": _metrics("no_history", no_history),
        "direct_rag_same_evidence": _metrics("direct_rag_same_evidence", direct),
        "averitec_style": _metrics("averitec_style", averitec) if averitec else {"variant": "averitec_style", "available": False},
        "tri_raw_llm": _metrics("tri_raw_llm", raw),
        "physical_only": _metrics("physical_only", phys_only),
    }
    if deepseek:
        variants["deepseek_full_eq_agent"] = _metrics("deepseek_full_eq_agent", deepseek)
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
    with (TABLES / "table7_variant_comparison_v1.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    md = ["| " + " | ".join(fields) + " |", "|" + "---|" * len(fields)]
    for r in rows:
        md.append("| " + " | ".join(str(r.get(k, "")) for k in fields) + " |")
    (TABLES / "table7_variant_comparison_v1.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    out = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "stage": "track_a_stage1",
        "comparison": variants,
        "note": "Stage 1 exploratory; main=full EQ-Agent; no_physical=tri-checker without physical reference; direct_rag=one-call same-evidence prompt; averitec_style=one-call four-way evidence-verification adaptation; tri_raw_llm=raw LLM fields before deterministic postprocess; physical_only=deterministic physical constraint verdict only.",
    }
    (OUT_DIR / "variants_comparison_v1.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
