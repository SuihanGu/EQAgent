# -*- coding: utf-8 -*-
"""Cluster-bootstrap confidence intervals, paired contrasts, and latency summaries.

Adds uncertainty estimates to the reliability_v2 Stage 1 results. Cases are the
resampling unit; all records for a selected case are included together.
"""

from __future__ import annotations

import json
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
for p in (ROOT, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from eq_agent.tri_checker import _is_substantive_conflict_text, _news_fetch_failed  # noqa: E402

REL = ROOT / "evaluation/reliability_v2"
RUNS = REL / "runs"
OUT = REL / "analysis/statistics_v1.json"
TABLE = REL / "analysis/tables/table12_statistics_v1.md"
N_BOOT = 5000
SEED = 20261223


def _pct(vals: list[float], q: float) -> float:
    vals = sorted(vals)
    if not vals:
        return 0.0
    idx = (len(vals) - 1) * q
    lo = int(idx)
    hi = min(lo + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (idx - lo)


def _ci(vals: list[float]) -> dict:
    return {
        "ci95_low": round(_pct(vals, 0.025), 4),
        "ci95_high": round(_pct(vals, 0.975), 4),
        "bootstrap_mean": round(statistics.mean(vals), 4) if vals else None,
    }


def _is_inc(s: object) -> bool:
    t = str(s or "")
    return ("不相容" in t) or ("不兼容" in t)


def _alert(r: dict) -> bool:
    if isinstance(r.get("alert_flag"), bool):
        return r["alert_flag"]
    if _is_inc(r.get("final_physical_consistency") or r.get("physical_consistency")):
        return True
    if str(r.get("conflict_type") or "") in ("物理冲突", "来源冲突", "时间错位", "来源缺失", "其他"):
        return True
    return _is_substantive_conflict_text(str(r.get("conflicts_or_alerts") or ""))


def _binary_metrics(recs: list[dict], flag_fn: Callable[[dict], bool] = _alert) -> dict:
    tp = fp = tn = fn = 0
    for r in recs:
        if r.get("expected_label") not in ("reliable", "unreliable"):
            continue
        pred = bool(flag_fn(r))
        actual = r.get("expected_label") == "unreliable"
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
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "specificity": specificity,
        "false_alarm_rate": fp / (fp + tn) if fp + tn else 0.0,
        "balanced_accuracy": (recall + specificity) / 2.0,
    }


def _cond_rate(recs: list[dict], cond: str, fn: Callable[[dict], bool]) -> float:
    rs = [r for r in recs if r.get("condition") == cond]
    return sum(1 for r in rs if fn(r)) / len(rs) if rs else 0.0


def _c_abstain(r: dict) -> bool:
    return str(r.get("reliability_verdict") or "") == "证据不足"


def _derive_raw_llm(main_recs: list[dict]) -> list[dict]:
    out = []
    for r in main_recs:
        op = r.get("original_parsed") or {}
        phys = str(op.get("physical_consistency") or "")
        ct = str(op.get("conflict_type") or "")
        conf = str(op.get("conflicts_or_alerts") or "")
        alert = bool(
            _is_inc(phys)
            or ct in ("物理冲突", "来源冲突", "时间错位", "来源缺失", "其他")
            or _is_substantive_conflict_text(conf)
        )
        try:
            cred = int(op.get("realtime_report_credibility_0_100") or 0)
        except (TypeError, ValueError):
            cred = 0
        verdict = "不可靠" if alert else ("证据不足" if _news_fetch_failed(str(r.get("injected_text") or "")) else "可靠")
        nr = dict(r)
        nr.update({
            "alert_flag": alert,
            "reliability_verdict": verdict,
            "unreliability_score": max(0, min(100, 100 - cred)),
        })
        out.append(nr)
    return out


def _derive_physical_only(main_recs: list[dict]) -> list[dict]:
    out = []
    for r in main_recs:
        v = str((r.get("physical_constraint") or {}).get("verdict") or "")
        flag = "不相容" in v
        nr = dict(r)
        nr["alert_flag"] = flag
        nr["unreliability_score"] = 100 if flag else 0
        out.append(nr)
    return out


def _load(name: str) -> list[dict]:
    p = RUNS / name
    if not p.is_file():
        return []
    d = json.loads(p.read_text(encoding="utf-8"))
    return [r for r in d.get("records", []) if r.get("tri_ok") and r.get("expected_label")]


def _cluster_bootstrap(
    recs: list[dict],
    variant_recs: list[dict],
    flag_fn: Callable[[dict], bool],
    n_boot: int = N_BOOT,
    seed: int = SEED,
) -> tuple[dict, dict]:
    by_case: dict[str, list[dict]] = defaultdict(list)
    v_by_case: dict[str, list[dict]] = defaultdict(list)
    for r in recs:
        by_case[r["case_id"]].append(r)
    for r in variant_recs:
        v_by_case[r["case_id"]].append(r)
    cases = sorted(by_case)
    rng = random.Random(seed)
    metric_names = ["precision", "recall", "f1", "specificity", "false_alarm_rate", "balanced_accuracy"]
    samples: dict[str, list[float]] = {m: [] for m in metric_names}
    extra: dict[str, list[float]] = {"A0_alert": [], "A1_alert": [], "C_abstain": []}
    diffs: dict[str, list[float]] = {m: [] for m in metric_names}
    for _ in range(n_boot):
        draw = [rng.choice(cases) for _ in cases]
        base_recs = []
        var_recs = []
        for cid in draw:
            base_recs.extend(by_case.get(cid, []))
            var_recs.extend(v_by_case.get(cid, []))
        bm = _binary_metrics(base_recs, flag_fn)
        vm = _binary_metrics(var_recs, flag_fn)
        for m in metric_names:
            samples[m].append(vm[m])
            diffs[m].append(vm[m] - bm[m])
        extra["A0_alert"].append(_cond_rate(var_recs, "A0", flag_fn))
        extra["A1_alert"].append(_cond_rate(var_recs, "A1", flag_fn))
        extra["C_abstain"].append(_cond_rate(var_recs, "C", _c_abstain))
    point = _binary_metrics(variant_recs, flag_fn)
    ci = {m: _ci(samples[m]) for m in metric_names}
    ci["A0_alert"] = _ci(extra["A0_alert"])
    ci["A1_alert"] = _ci(extra["A1_alert"])
    ci["C_abstain"] = _ci(extra["C_abstain"])
    point.update({
        "A0_alert": _cond_rate(variant_recs, "A0", flag_fn),
        "A1_alert": _cond_rate(variant_recs, "A1", flag_fn),
        "C_abstain": _cond_rate(variant_recs, "C", _c_abstain),
    })
    paired = {m: _ci(diffs[m]) for m in metric_names}
    return point, {"cluster_bootstrap": ci, "paired_diff_vs_full": paired}


def _latency(name: str) -> dict:
    p = RUNS / name
    if not p.is_file():
        return {"available": False}
    d = json.loads(p.read_text(encoding="utf-8"))
    recs = d.get("records") or []
    vals = [float(r["elapsed_s"]) for r in recs if isinstance(r.get("elapsed_s"), (int, float))]
    return {
        "available": True,
        "n_records": len(recs),
        "n_ok": sum(1 for r in recs if r.get("tri_ok")),
        "failure_rate": round(1 - sum(1 for r in recs if r.get("tri_ok")) / max(1, len(recs)), 4),
        "latency_s_mean": round(statistics.mean(vals), 3) if vals else None,
        "latency_s_median": round(statistics.median(vals), 3) if vals else None,
        "latency_s_p95": round(_pct(vals, 0.95), 3) if vals else None,
        "latency_s_total": round(sum(vals), 1) if vals else None,
        "token_usage": "not_recorded",
    }


def main() -> int:
    main_recs = _load("track_a_stage1_v1.json")
    if not main_recs:
        raise SystemExit("main run not found")
    # Primary analysis excludes C for binary metrics; keep C separately for abstention.
    primary_main = [r for r in main_recs if r.get("expected_label") in ("reliable", "unreliable")]
    variants: dict[str, list[dict]] = {
        "full_eq_agent": main_recs,
    }
    files = {
        "no_physical": "track_a_stage1_no_physical_v1.json",
        "no_official": "track_a_stage1_no_official_v1.json",
        "no_history": "track_a_stage1_no_history_v1.json",
        "direct_rag_same_evidence": "track_a_stage1_direct_rag_v1.json",
        "averitec_style": "track_a_stage1_averitec_v1.json",
        "deepseek_full_eq_agent": "track_a_stage1_deepseek_v1.json",
    }
    full_by_key = {(r["case_id"], r["condition"], int(r.get("repeat", 1))): r for r in primary_main}
    for name, fn in files.items():
        recs = _load(fn)
        if not recs:
            continue
        # Align to the same primary records by key (drops C). Keep C separately for abstention.
        aligned = [full_by_key[k] for k in full_by_key if k in {(r["case_id"], r["condition"], int(r.get("repeat", 1))) for r in recs}]
        variants[name] = [r for r in recs if r.get("expected_label") in ("reliable", "unreliable")]
        # For conditional rates (A0/A1/C), attach C records too.
        c_recs = [r for r in recs if r.get("condition") == "C"]
        variants[name] = variants[name] + c_recs
    variants["tri_raw_llm"] = _derive_raw_llm(main_recs)
    variants["physical_only"] = _derive_physical_only(main_recs)

    out = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "stage": "track_a_stage1",
        "n_boot": N_BOOT,
        "seed": SEED,
        "unit": "event_cluster",
        "variants": {},
        "latency": {},
        "note": "Cluster bootstrap resamples the 20 events with replacement and keeps all records of a selected event. Binary metrics exclude condition C; A0/A1/C rates are reported separately. Token usage is not recorded in saved runs.",
    }
    for name, recs in variants.items():
        point, uncertainty = _cluster_bootstrap(primary_main, recs, _alert)
        out["variants"][name] = {"point": point, **uncertainty}

    for name in (
        "track_a_stage1_v1.json",
        "track_a_stage1_no_physical_v1.json",
        "track_a_stage1_no_official_v1.json",
        "track_a_stage1_no_history_v1.json",
        "track_a_stage1_direct_rag_v1.json",
        "track_a_stage1_averitec_v1.json",
        "track_a_stage1_deepseek_v1.json",
    ):
        out["latency"][name] = _latency(name)

    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "| variant | precision [95% CI] | recall [95% CI] | F1 [95% CI] | FPR [95% CI] | A0 alert | A1 alert | C abstain |",
        "|---|---|---|---|---|---:|---:|---:|",
    ]
    for name, v in out["variants"].items():
        p = v["point"]
        ci = v["cluster_bootstrap"]
        lines.append(
            f"| {name} | {p['precision']:.3f} [{ci['precision']['ci95_low']:.3f}, {ci['precision']['ci95_high']:.3f}] | "
            f"{p['recall']:.3f} [{ci['recall']['ci95_low']:.3f}, {ci['recall']['ci95_high']:.3f}] | "
            f"{p['f1']:.3f} [{ci['f1']['ci95_low']:.3f}, {ci['f1']['ci95_high']:.3f}] | "
            f"{p['false_alarm_rate']:.3f} [{ci['false_alarm_rate']['ci95_low']:.3f}, {ci['false_alarm_rate']['ci95_high']:.3f}] | "
            f"{p['A0_alert']:.3f} | {p['A1_alert']:.3f} | {p['C_abstain']:.3f} |"
        )
    TABLE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({
        "out": str(OUT),
        "table": str(TABLE),
        "variants": list(out["variants"].keys()),
        "latency": {k: {kk: vv for kk, vv in v.items() if kk in ("n_records", "n_ok", "failure_rate", "latency_s_mean", "latency_s_p95")} for k, v in out["latency"].items()},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
