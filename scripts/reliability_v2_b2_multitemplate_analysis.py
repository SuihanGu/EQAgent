# -*- coding: utf-8 -*-
"""Analyze the three-template naturalized B2 run across model families."""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eq_agent.tri_checker import _is_substantive_conflict_text  # noqa: E402

REL = ROOT / "evaluation/reliability_v2"
RUNS = REL / "runs"
OUT = REL / "analysis/b2_multitemplate_comparison_v1.json"
TABLE = REL / "analysis/tables/table11_b2_multitemplate_comparison_v1.md"

MODEL_FILES = {
    "glm_4_flash": RUNS / "track_a_b2_multitemplate_glm_v1.json",
    "qwen3_8_27b": (
        RUNS / "track_a_b2_multitemplate_qwen38_v1.json"
        if (RUNS / "track_a_b2_multitemplate_qwen38_v1.json").is_file()
        else RUNS / "track_a_b2_multitemplate_qwen38_t1_v1.json"
    ),
    "deepseek_v4_flash": RUNS / "track_a_b2_multitemplate_deepseek_v1.json",
}
TEMPLATES = ("B2_T1", "B2_T2", "B2_T3")


def _inc(s: object) -> bool:
    t = str(s or "")
    return ("不相容" in t) or ("不兼容" in t)


def _raw_alert(r: dict) -> bool:
    op = r.get("original_parsed") or {}
    phys = str(op.get("physical_consistency") or "")
    ct = str(op.get("conflict_type") or "")
    conf = str(op.get("conflicts_or_alerts") or "")
    return bool(
        _inc(phys)
        or ct in ("物理冲突", "来源冲突", "时间错位", "来源缺失", "其他")
        or _is_substantive_conflict_text(conf)
    )


def _raw_view(r: dict) -> dict:
    op = r.get("original_parsed") or {}
    alert = _raw_alert(r)
    return {
        "alert": alert,
        "conflict_type": str(op.get("conflict_type") or ""),
        "realtime_report_credibility_0_100": op.get("realtime_report_credibility_0_100"),
        "reliability_verdict": "不可靠" if alert else "可靠",
    }


def _metrics(rows: list[dict], *, raw: bool) -> dict:
    if not rows:
        return {"n_records": 0}
    views = [_raw_view(r) for r in rows] if raw else rows
    alerts = [bool(v.get("alert") if raw else v.get("alert_flag")) for v in views]
    cts = Counter(str(v.get("conflict_type") or "") for v in views)
    creds = []
    for v in views:
        c = v.get("realtime_report_credibility_0_100")
        creds.append(float(c) if isinstance(c, (int, float)) else 0.0)
    return {
        "n_records": len(rows),
        "n_cases": len({r["case_id"] for r in rows}),
        "alert_count": sum(alerts),
        "alert_rate": round(sum(alerts) / len(rows), 4),
        "source_conflict_type_count": cts.get("来源冲突", 0),
        "source_conflict_type_rate": round(cts.get("来源冲突", 0) / len(rows), 4),
        "conflict_type_counts": dict(cts),
        "mean_credibility": round(sum(creds) / len(creds), 2),
    }


def _stability(rows: list[dict]) -> dict:
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        groups[(r["case_id"], r["condition"])].append(r)
    alert_stable = source_stable = 0
    for g in groups.values():
        alerts = {bool(r.get("alert_flag")) for r in g}
        source_types = {str(r.get("conflict_type") or "") == "来源冲突" for r in g}
        alert_stable += len(alerts) == 1
        source_stable += len(source_types) == 1
    return {
        "groups": len(groups),
        "alert_stable_groups": alert_stable,
        "source_conflict_type_stable_groups": source_stable,
    }


def _load(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [r for r in data.get("records", []) if r.get("tri_ok")]


def main() -> int:
    models: dict[str, dict] = {}
    for name, path in MODEL_FILES.items():
        rows = _load(path)
        if not rows:
            models[name] = {"available": False, "file": str(path.relative_to(ROOT)).replace("\\", "/")}
            continue
        by_template = {
            t: _metrics([r for r in rows if r.get("condition") == t], raw=False)
            for t in TEMPLATES
        }
        raw_by_template = {
            t: _metrics([r for r in rows if r.get("condition") == t], raw=True)
            for t in TEMPLATES
        }
        covered = [t for t in TEMPLATES if by_template[t].get("n_records", 0) > 0]
        models[name] = {
            "available": True,
            "file": str(path.relative_to(ROOT)).replace("\\", "/"),
            "n_records": len(rows),
            "templates_covered": covered,
            "final": _metrics(rows, raw=False),
            "raw_llm": _metrics(rows, raw=True),
            "by_template_final": by_template,
            "by_template_raw_llm": raw_by_template,
            "stability": _stability(rows),
            "override_rule_counts": dict(Counter(str(r.get("conflict_override_rule")) for r in rows)),
            "source_cue_rule_fired": sum(
                1 for r in rows if r.get("conflict_override_rule") == "source_conflict_cue_rule"
            ),
        }

    out = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "stage": "track_a_b2_multitemplate",
        "note": "Exploratory B2-only multi-template follow-up across model families; no reliable controls so no AUROC/FPR.",
        "templates": list(TEMPLATES),
        "models": models,
        "limitations": [
            "B2-only, 20 cases x 3 templates x 3 repeats; no reliable controls, cannot compute AUROC/FPR.",
            "Templates are author-crafted; wording sensitivity remains possible.",
            "No expert blind review; condition truth is construction-based.",
            "Cross-model results are exploratory and provider/version-dependent.",
        ],
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "| model | template | n | alert_rate | source_conflict_type_rate | mean_credibility |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for name, m in models.items():
        if not m.get("available"):
            lines.append(f"| {name} | — | 0 | — | — | — |")
            continue
        for t in m.get("templates_covered", []):
            s = m["by_template_final"][t]
            lines.append(
                f"| {name} | {t} | {s['n_records']} | {s['alert_rate']:.3f} ({s['alert_count']}/{s['n_records']}) | "
                f"{s['source_conflict_type_rate']:.3f} ({s['source_conflict_type_count']}/{s['n_records']}) | "
                f"{s['mean_credibility']} |"
            )
        s = m["final"]
        lines.append(
            f"| {name} | all | {s['n_records']} | {s['alert_rate']:.3f} ({s['alert_count']}/{s['n_records']}) | "
            f"{s['source_conflict_type_rate']:.3f} ({s['source_conflict_type_count']}/{s['n_records']}) | "
            f"{s['mean_credibility']} |"
        )
    TABLE.write_text("\n".join(lines) + "\n", encoding="utf-8")

    summary = {}
    for name, m in models.items():
        if not m.get("available"):
            summary[name] = {"available": False}
            continue
        summary[name] = {
            "templates_covered": m.get("templates_covered"),
            "final_alert_rate": m["final"]["alert_rate"],
            "final_source_type_rate": m["final"]["source_conflict_type_rate"],
            "raw_alert_rate": m["raw_llm"]["alert_rate"],
            "raw_source_type_rate": m["raw_llm"]["source_conflict_type_rate"],
            "by_template_source_type_rate": {
                t: m["by_template_final"][t]["source_conflict_type_rate"]
                for t in m.get("templates_covered", [])
            },
            "source_cue_rule_fired": m["source_cue_rule_fired"],
            "stability": m["stability"],
        }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
