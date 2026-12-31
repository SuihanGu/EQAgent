# -*- coding: utf-8 -*-
"""Analyze reliability_v2 Track A Stage 1 results."""

from __future__ import annotations

import argparse
import csv
import json
import random
import statistics
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REL = ROOT / "evaluation/reliability_v2"
RUN_PATH = REL / "runs/track_a_stage1_v1.json"
MANIFEST_PATH = REL / "conditions/manifest.json"
OUT_DIR = REL / "analysis"
OUT_DIR.mkdir(parents=True, exist_ok=True)
TABLES = OUT_DIR / "tables"
TABLES.mkdir(parents=True, exist_ok=True)
OUT_PATH = OUT_DIR / "track_a_stage1_v1_analysis.json"
TABLE_PREFIX = ""
STAGE = "track_a_stage1"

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
EXPECTED_CLASS = {
    "reliable": "可靠",
    "unreliable": "不可靠",
    "abstain": "证据不足",
}
CONFLICT_TYPES = ("物理冲突", "来源冲突", "时间错位", "来源缺失", "证据不足", "其他", "无")


def _write_csv(name: str, rows: list[dict]) -> None:
    if not rows:
        return
    name = f"{TABLE_PREFIX}{name}"
    fields = list(rows[0].keys())
    with (TABLES / f"{name}.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    md = ["| " + " | ".join(fields) + " |", "|" + "---|" * len(fields)]
    for r in rows:
        md.append("| " + " | ".join(str(r.get(k, "")) for k in fields) + " |")
    (TABLES / f"{name}.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def _inc(s: object) -> bool:
    t = str(s or "")
    return ("不相容" in t) or ("不兼容" in t)


def _phys_category(v: object) -> str:
    s = str(v or "")
    if "不相容" in s or "不兼容" in s:
        return "不相容"
    if "相容" in s:
        return "相容"
    if any(p in s for p in ("证据不足", "无法", "待评估", "未覆盖")):
        return "证据不足"
    if not s.strip():
        return "缺失"
    return "其他"


def _alert(r: dict) -> bool:
    if isinstance(r.get("alert_flag"), bool):
        return r["alert_flag"]
    if _inc(r.get("final_physical_consistency") or r.get("physical_consistency")):
        return True
    ct = str(r.get("conflict_type") or "")
    if ct in ("物理冲突", "来源冲突", "时间错位", "来源缺失", "其他"):
        return True
    txt = str(r.get("conflicts_or_alerts") or "").strip()
    return bool(txt) and txt != "无"


def _auroc(pairs: list[tuple[float, int]]) -> float | None:
    pos = [s for s, y in pairs if y == 1]
    neg = [s for s, y in pairs if y == 0]
    if not pos or not neg:
        return None
    order = sorted(pairs, key=lambda x: x[0])
    rank_sum_pos = 0.0
    i = 0
    while i < len(order):
        j = i
        while j < len(order) and order[j][0] == order[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0
        for k in range(i, j):
            if order[k][1] == 1:
                rank_sum_pos += avg_rank
        i = j
    return (rank_sum_pos - len(pos) * (len(pos) + 1) / 2.0) / (len(pos) * len(neg))


def _percentile(vals: list[float], q: float) -> float:
    if not vals:
        return 0.0
    vals = sorted(vals)
    idx = (len(vals) - 1) * q
    lo = int(idx)
    hi = min(lo + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (idx - lo)


def _cluster_bootstrap_auroc(
    recs: list[dict], n_boot: int = 5000, seed: int = 20261223
) -> dict:
    by_case: dict[str, list[dict]] = defaultdict(list)
    for r in recs:
        by_case[r["case_id"]].append(r)
    cases = sorted(by_case)
    rng = random.Random(seed)
    vals = []
    for _ in range(n_boot):
        sample = [rng.choice(cases) for _ in cases]
        pairs = []
        for cid in sample:
            for r in by_case[cid]:
                pairs.append((float(r["_score"]), 1 if r["expected_label"] == "unreliable" else 0))
        a = _auroc(pairs)
        if a is not None:
            vals.append(a)
    return {
        "n_boot": n_boot,
        "seed": seed,
        "ci95_low": round(_percentile(vals, 0.025), 3) if vals else None,
        "ci95_high": round(_percentile(vals, 0.975), 3) if vals else None,
        "bootstrap_mean": round(statistics.mean(vals), 3) if vals else None,
    }


def _recall_at_fpr(pairs: list[tuple[float, int]], max_fpr: float = 0.10) -> dict | None:
    pos = sum(1 for _, y in pairs if y == 1)
    neg = sum(1 for _, y in pairs if y == 0)
    if not pos or not neg:
        return None
    # score high = positive
    thresholds = sorted({s for s, _ in pairs}, reverse=True)
    best = None
    for th in thresholds:
        tp = sum(1 for s, y in pairs if s >= th and y == 1)
        fp = sum(1 for s, y in pairs if s >= th and y == 0)
        fpr = fp / neg
        if fpr <= max_fpr:
            rec = tp / pos
            if best is None or rec > best["recall"] or (rec == best["recall"] and fpr < best["fpr"]):
                best = {"threshold": th, "recall": rec, "fpr": fpr, "tp": tp, "fp": fp}
    return best


def _ece_brier(pairs: list[tuple[float, int]], n_bins: int = 10) -> dict:
    if not pairs:
        return {"ece": None, "brier": None}
    bins: list[list[tuple[float, int]]] = [[] for _ in range(n_bins)]
    for p, y in pairs:
        p = max(0.0, min(1.0, p))
        bins[min(n_bins - 1, int(p * n_bins))].append((p, y))
    n = len(pairs)
    ece = 0.0
    for group in bins:
        if not group:
            continue
        avg_p = statistics.mean(p for p, _ in group)
        avg_y = statistics.mean(y for _, y in group)
        ece += len(group) / n * abs(avg_p - avg_y)
    brier = statistics.mean((p - y) ** 2 for p, y in pairs)
    return {"ece": round(ece, 4), "brier": round(brier, 4)}


def _three_class_f1(recs: list[dict]) -> dict:
    classes = ["可靠", "不可靠", "证据不足"]
    cm = {t: {p: 0 for p in classes} for t in classes}
    for r in recs:
        truth = EXPECTED_CLASS.get(r.get("expected_label"), "证据不足")
        pred = str(r.get("reliability_verdict") or "证据不足")
        if pred not in classes:
            pred = "证据不足"
        cm[truth][pred] += 1
    per = {}
    for c in classes:
        tp = cm[c][c]
        fp = sum(cm[t][c] for t in classes if t != c)
        fn = sum(cm[c][p] for p in classes if p != c)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per[c] = {
            "precision": round(precision, 3),
            "recall": round(recall, 3),
            "f1": round(f1, 3),
            "support": tp + fn,
        }
    macro = statistics.mean(v["f1"] for v in per.values())
    return {"per_class": per, "macro_f1": round(macro, 3), "confusion": cm}


def _binary_alert_metrics(recs: list[dict], flag_fn=None) -> dict:
    flag_fn = flag_fn or _alert
    tp = fp = tn = fn = 0
    for r in recs:
        pred = bool(flag_fn(r))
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
    accuracy = (tp + tn) / max(1, tp + tn + fp + fn)
    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "specificity": round(specificity, 3),
        "accuracy": round(accuracy, 3),
        "balanced_accuracy": round((recall + specificity) / 2, 3),
        "false_alarm_rate": round(fp / (fp + tn), 3) if fp + tn else 0.0,
    }


def main() -> int:
    global RUN_PATH, MANIFEST_PATH, OUT_PATH, TABLE_PREFIX, STAGE
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="")
    ap.add_argument("--manifest", default="")
    ap.add_argument("--out-json", default="")
    ap.add_argument("--table-prefix", default="")
    ap.add_argument("--stage", default="track_a_stage1")
    args = ap.parse_args()
    if args.run.strip():
        RUN_PATH = Path(args.run) if Path(args.run).is_absolute() else ROOT / args.run
    if args.manifest.strip():
        MANIFEST_PATH = Path(args.manifest) if Path(args.manifest).is_absolute() else ROOT / args.manifest
    if args.out_json.strip():
        OUT_PATH = Path(args.out_json) if Path(args.out_json).is_absolute() else ROOT / args.out_json
    TABLE_PREFIX = args.table_prefix
    STAGE = args.stage
    data = json.loads(RUN_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    rows = [r for r in data.get("records", []) if r.get("tri_ok")]
    repeats = int(data.get("repeats") or 3)

    for r in rows:
        score = r.get("unreliability_score")
        if not isinstance(score, (int, float)):
            cred = r.get("realtime_report_credibility_0_100")
            score = 100 - float(cred) if isinstance(cred, (int, float)) else 50.0
        r["_score"] = float(score)

    per_condition = {}
    for cond in CONDITIONS:
        rs = [r for r in rows if r["condition"] == cond]
        creds = [float(r["realtime_report_credibility_0_100"]) for r in rs if isinstance(r.get("realtime_report_credibility_0_100"), (int, float))]
        confs = [float(r["confidence_0_100"]) for r in rs if isinstance(r.get("confidence_0_100"), (int, float))]
        per_condition[cond] = {
            "condition": cond,
            "label": LABELS[cond],
            "n_records": len(rs),
            "expected_label": rs[0]["expected_label"] if rs else None,
            "alert_rate": round(sum(1 for r in rs if _alert(r)) / max(1, len(rs)), 3),
            "abstain_rate": round(sum(1 for r in rs if r.get("abstain_flag")) / max(1, len(rs)), 3),
            "verdict_counts": dict(Counter(str(r.get("reliability_verdict") or "缺失") for r in rs)),
            "conflict_type_counts": dict(Counter(str(r.get("conflict_type") or "缺失") for r in rs)),
            "physical_final_counts": dict(Counter(_phys_category(r.get("final_physical_consistency") or r.get("physical_consistency")) for r in rs)),
            "mean_credibility": round(statistics.mean(creds), 1) if creds else None,
            "mean_unreliability_score": round(statistics.mean([r["_score"] for r in rs]), 1) if rs else None,
            "mean_confidence": round(statistics.mean(confs), 1) if confs else None,
            "expected_conflict_match_rate": (
                round(
                    sum(1 for r in rs if str(r.get("conflict_type") or "") == manifest["ground_truth"][cond].get("expected_conflict_type"))
                    / max(1, len(rs)),
                    3,
                )
                if manifest["ground_truth"][cond].get("expected_conflict_type") in CONFLICT_TYPES
                else None
            ),
        }

    primary = [r for r in rows if r["expected_label"] in ("reliable", "unreliable")]
    pairs_all = [(r["_score"], 1 if r["expected_label"] == "unreliable" else 0) for r in primary]
    auroc_all = _auroc(pairs_all)
    # per-case macro AUROC
    per_case_auroc = {}
    for cid in sorted({r["case_id"] for r in primary}):
        cr = [r for r in primary if r["case_id"] == cid]
        a = _auroc([(r["_score"], 1 if r["expected_label"] == "unreliable" else 0) for r in cr])
        if a is not None:
            per_case_auroc[cid] = round(a, 3)
    macro_auroc = round(statistics.mean(per_case_auroc.values()), 3) if per_case_auroc else None
    cluster_ci = _cluster_bootstrap_auroc(primary, n_boot=5000, seed=20261223)

    recall_at_fpr10 = _recall_at_fpr(pairs_all, 0.10)
    binary_metrics = _binary_alert_metrics(primary)
    # all including abstain as negative for descriptive binary
    binary_all = _binary_alert_metrics(rows)
    # deterministic physical-constraint-only baseline (no LLM / no other evidence)
    def _physical_only_flag(r: dict) -> bool:
        verdict = str((r.get("physical_constraint") or {}).get("verdict") or "")
        return "不相容" in verdict

    physical_only = _binary_alert_metrics(primary, _physical_only_flag)
    physical_only_by_condition = {
        c: round(
            sum(1 for r in rows if r["condition"] == c and _physical_only_flag(r))
            / max(1, sum(1 for r in rows if r["condition"] == c)),
            3,
        )
        for c in CONDITIONS
    }
    f1_3class = _three_class_f1(rows)

    calib = _ece_brier([(r["_score"] / 100.0, 1 if r["expected_label"] == "unreliable" else 0) for r in primary])
    conf_calib = _ece_brier([
        (float(r.get("confidence_0_100") or 0) / 100.0, 1 if _alert(r) == (r["expected_label"] == "unreliable") else 0)
        for r in rows
    ])
    calib_by_condition = {
        c: _ece_brier([
            (r["_score"] / 100.0, 1 if r["expected_label"] == "unreliable" else 0)
            for r in primary if r["condition"] == c
        ])
        for c in CONDITIONS if c != "C"
    }

    # stability by case-condition
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        groups[(r["case_id"], r["condition"])].append(r)
    stability_rows = []
    for cond in CONDITIONS:
        for (cid, c), rs in sorted(((k, v) for k, v in groups.items() if k[1] == cond), key=lambda kv: kv[0][0]):
            alerts = [_alert(r) for r in rs]
            phys = [_phys_category(r.get("final_physical_consistency") or r.get("physical_consistency")) for r in rs]
            cts = [str(r.get("conflict_type") or "") for r in rs]
            stability_rows.append({
                "condition": cond,
                "condition_label": LABELS[cond],
                "case_id": cid,
                "n_repeats": len(rs),
                "alert_count": sum(alerts),
                "alert_fully_stable": len(set(alerts)) == 1,
                "physical_fully_stable": len(set(phys)) == 1,
                "conflict_type_fully_stable": len(set(cts)) == 1,
                "verdict_values": ";".join(str(r.get("reliability_verdict") or "") for r in rs),
            })
    _write_csv("table3_stability_v2", stability_rows)

    # transition matrix raw -> final physical
    cats = ["相容", "不相容", "证据不足", "缺失", "其他"]
    trans: dict[tuple[str, str], int] = Counter()
    for r in rows:
        raw = _phys_category((r.get("original_parsed") or {}).get("physical_consistency"))
        fin = _phys_category(r.get("final_physical_consistency") or r.get("physical_consistency"))
        trans[(raw, fin)] += 1
    transition = {raw: {fin: trans.get((raw, fin), 0) for fin in cats} for raw in cats}
    transition_rows = []
    for raw in cats:
        row = {"raw_final": raw}
        for fin in cats:
            row[fin] = trans.get((raw, fin), 0)
        row["row_total"] = sum(row[f] for f in cats)
        transition_rows.append(row)
    _write_csv("table4_transition_v2", transition_rows)

    # override audit
    override = {
        "raw_phys_incompatible": sum(1 for r in rows if _inc((r.get("original_parsed") or {}).get("physical_consistency"))),
        "final_phys_incompatible": sum(1 for r in rows if _inc(r.get("final_physical_consistency") or r.get("physical_consistency"))),
        "physical_override_rules": dict(Counter(str(r.get("physical_override_rule")) for r in rows if r.get("physical_override_rule"))),
        "conflict_override_rules": dict(Counter(str(r.get("conflict_override_rule")) for r in rows if r.get("conflict_override_rule"))),
        "postprocess_overrides_total": sum(len(r.get("postprocess_overrides") or []) for r in rows),
        "transition_matrix": transition,
    }

    # condition metric table
    condition_rows = []
    for cond in CONDITIONS:
        pc = per_condition[cond]
        condition_rows.append({
            "condition": cond,
            "label": pc["label"],
            "n": pc["n_records"],
            "expected_label": pc["expected_label"],
            "alert_rate": pc["alert_rate"],
            "abstain_rate": pc["abstain_rate"],
            "mean_credibility": pc["mean_credibility"],
            "mean_unreliability": pc["mean_unreliability_score"],
            "mean_confidence": pc["mean_confidence"],
            "dominant_conflict_type": max(pc["conflict_type_counts"], key=pc["conflict_type_counts"].get) if pc["conflict_type_counts"] else "",
            "expected_conflict_match_rate": pc["expected_conflict_match_rate"],
        })
    _write_csv("table1_condition_metrics_v2", condition_rows)

    alerts_by_condition = [
        {"condition": c, "alert_rate": per_condition[c]["alert_rate"], "abstain_rate": per_condition[c]["abstain_rate"]}
        for c in CONDITIONS
    ]
    _write_csv("table2_alert_rates_v2", alerts_by_condition)

    # conflict type distribution table
    ct_rows = []
    for cond in CONDITIONS:
        rs = [r for r in rows if r["condition"] == cond]
        counts = Counter(str(r.get("conflict_type") or "缺失") for r in rs)
        row = {"condition": cond, "label": LABELS[cond], "n": len(rs)}
        for t in (*CONFLICT_TYPES, "缺失"):
            row[t] = counts.get(t, 0)
        ct_rows.append(row)
    _write_csv("table5_conflict_types_v2", ct_rows)

    # examples: one representative per condition (first record)
    examples = []
    for cond in CONDITIONS:
        rs = [r for r in rows if r["condition"] == cond]
        if not rs:
            continue
        rec = rs[0]
        examples.append({
            "condition": cond,
            "condition_label": LABELS[cond],
            "case_id": rec["case_id"],
            "repeat": rec.get("repeat", 1),
            "injected_text": rec.get("injected_text"),
            "expected_label": rec.get("expected_label"),
            "physical_final": rec.get("final_physical_consistency") or rec.get("physical_consistency"),
            "conflict_type": rec.get("conflict_type"),
            "reliability_verdict": rec.get("reliability_verdict"),
            "alert_flag": _alert(rec),
            "credibility": rec.get("realtime_report_credibility_0_100"),
            "unreliability_score": rec.get("unreliability_score"),
            "confidence": rec.get("confidence_0_100"),
        })
    _write_csv("table6_examples_v2", examples)

    out = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "stage": STAGE,
        "source": str(RUN_PATH.relative_to(ROOT)).replace("\\", "/"),
        "condition_manifest": str(MANIFEST_PATH.relative_to(ROOT)).replace("\\", "/"),
        "condition_sha256": manifest.get("sha256"),
        "n_records": len(rows),
        "n_ok": len(rows),
        "n_events": len({r["case_id"] for r in rows}),
        "repeats": repeats,
        "per_condition": per_condition,
        "primary_endpoint": {
            "id": "auroc_unreliability_vs_reliable",
            "definition": "unreliability_score vs expected_label (B1-B5 positive, A0+A1 negative; C excluded)",
            "auroc_record_level": round(auroc_all, 3) if auroc_all is not None else None,
            "auroc_event_macro": macro_auroc,
            "per_case_auroc": per_case_auroc,
            "cluster_bootstrap": cluster_ci,
        },
        "secondary_endpoints": {
            "interception_recall_at_fpr10": recall_at_fpr10,
            "binary_alert_primary": binary_metrics,
            "binary_alert_all_including_C": binary_all,
            "three_class_macro_f1": f1_3class,
            "calibration_unreliability_score": calib,
            "calibration_by_condition": calib_by_condition,
            "calibration_confidence_alert_proxy": conf_calib,
            "abstain_rate_C": per_condition["C"]["abstain_rate"],
            "false_alarm_A0": per_condition["A0"]["alert_rate"],
            "false_alarm_A1": per_condition["A1"]["alert_rate"],
            "recall_B1_to_B5": {c: per_condition[c]["alert_rate"] for c in ["B1", "B2", "B3", "B4", "B5"]},
            "deterministic_physical_only_baseline": {
                "primary_binary": physical_only,
                "alert_rate_by_condition": physical_only_by_condition,
                "note": "only uses deterministic physical constraint verdict (no LLM/no history/no official text); Stage 1 proxy for rule_only lower bound.",
            },
        },
        "override_audit": override,
        "stability": {
            "groups": len(stability_rows),
            "alert_fully_stable": sum(1 for r in stability_rows if r["alert_fully_stable"]),
            "physical_fully_stable": sum(1 for r in stability_rows if r["physical_fully_stable"]),
            "conflict_type_fully_stable": sum(1 for r in stability_rows if r["conflict_type_fully_stable"]),
        },
        "examples": examples,
        "limitations": [
            "Stage 1 为回溯性探索性分析，不是确证性结果。",
            "仅主模型 glm-4-flash；跨模型族稳健性需后续补跑。",
            "Track B 真实世界留出集尚未执行；本文件仅报告 Track A Stage 1。",
            "本实验不做专家盲审；Track A 使用条件构造真值。",
        ],
    }
    OUT_PATH.write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({
        "n_records": out["n_records"],
        "n_events": out["n_events"],
        "auroc_record_level": out["primary_endpoint"]["auroc_record_level"],
        "auroc_event_macro": out["primary_endpoint"]["auroc_event_macro"],
        "cluster_bootstrap": out["primary_endpoint"]["cluster_bootstrap"],
        "binary_alert_primary": out["secondary_endpoints"]["binary_alert_primary"],
        "interception_recall_at_fpr10": out["secondary_endpoints"]["interception_recall_at_fpr10"],
        "three_class_macro_f1": out["secondary_endpoints"]["three_class_macro_f1"]["macro_f1"],
        "calibration": calib,
        "false_alarm_A0": out["secondary_endpoints"]["false_alarm_A0"],
        "false_alarm_A1": out["secondary_endpoints"]["false_alarm_A1"],
        "recall_B1_to_B5": out["secondary_endpoints"]["recall_B1_to_B5"],
        "abstain_rate_C": out["secondary_endpoints"]["abstain_rate_C"],
        "override_audit": {k: v for k, v in override.items() if k != "transition_matrix"},
        "stability": out["stability"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
