# -*- coding: utf-8 -*-
"""Compare original and naturalized B2 source-conflict condition results."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eq_agent.tri_checker import _is_substantive_conflict_text  # noqa: E402

REL = ROOT / "evaluation/reliability_v2"
RUNS = REL / "runs"
OUT = REL / "analysis/b2_naturalized_comparison_v1.json"
TABLE = REL / "analysis/tables/table10_b2_naturalized_comparison_v1.md"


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
    return {
        "alert": _raw_alert(r),
        "conflict_type": str(op.get("conflict_type") or ""),
        "physical_consistency": str(op.get("physical_consistency") or ""),
        "conflicts_or_alerts": str(op.get("conflicts_or_alerts") or ""),
        "realtime_report_credibility_0_100": op.get("realtime_report_credibility_0_100"),
        "reliability_verdict": "不可靠" if _raw_alert(r) else (
            "证据不足" if "新闻检索无输出" in str(r.get("injected_text") or "") else "可靠"
        ),
    }


def _summary(rows: list[dict], *, raw: bool) -> dict:
    views = [_raw_view(r) for r in rows] if raw else rows
    vals = []
    for r, v in zip(rows, views):
        cred = v.get("realtime_report_credibility_0_100") if raw else v.get("realtime_report_credibility_0_100")
        vals.append(float(cred) if isinstance(cred, (int, float)) else 0.0)
    alerts = [bool(v.get("alert") if raw else v.get("alert_flag")) for v in views]
    cts = Counter(str(v.get("conflict_type") or "") for v in views)
    verdicts = Counter(
        str(v.get("reliability_verdict") if raw else v.get("reliability_verdict"))
        for v in views
    )
    return {
        "n_records": len(rows),
        "n_cases": len({r["case_id"] for r in rows}),
        "alert_count": sum(alerts),
        "alert_rate": round(sum(alerts) / len(rows), 4) if rows else None,
        "source_conflict_type_count": cts.get("来源冲突", 0),
        "source_conflict_type_rate": round(cts.get("来源冲突", 0) / len(rows), 4) if rows else None,
        "conflict_type_counts": dict(cts),
        "verdict_counts": dict(verdicts),
        "mean_credibility": round(sum(vals) / len(vals), 2) if vals else None,
        "override_rule_counts": dict(Counter(str(r.get("conflict_override_rule")) for r in rows)),
    }


def _load_b2(name: str) -> list[dict]:
    data = json.loads((RUNS / name).read_text(encoding="utf-8"))
    return [r for r in data.get("records", []) if r.get("condition") == "B2" and r.get("tri_ok")]


def main() -> int:
    orig = _load_b2("track_a_stage1_v1.json")
    nat = _load_b2("track_a_b2_naturalized_v1.json")
    if len(orig) != 60 or len(nat) != 60:
        raise SystemExit(f"expected 60 B2 records each, got {len(orig)} and {len(nat)}")

    orig_map = {(r["case_id"], int(r["repeat"])): r for r in orig}
    nat_map = {(r["case_id"], int(r["repeat"])): r for r in nat}
    keys = sorted(set(orig_map) & set(nat_map))
    orig_raw = [_raw_view(orig_map[k]) for k in keys]
    nat_raw = [_raw_view(nat_map[k]) for k in keys]
    discordant = Counter()
    for a, b in zip(orig_raw, nat_raw):
        discordant[("orig" if a["alert"] else "orig_no") + "__" + ("nat" if b["alert"] else "nat_no")] += 1

    out = {
        "protocol_id": "EQ-RELIABILITY-ALIGN-V2",
        "stage": "track_a_b2_naturalized",
        "note": "Exploratory B2-only follow-up: original Stage 1 text has explicit conflict cues; naturalized text preserves two attributed conflicting claims without those cues.",
        "variants": {
            "original_final": _summary(orig, raw=False),
            "original_raw_llm": _summary(orig, raw=True),
            "naturalized_final": _summary(nat, raw=False),
            "naturalized_raw_llm": _summary(nat, raw=True),
        },
        "paired_raw_alert_discordance": dict(discordant),
        "source_cue_rule_fired_naturalized": any(
            r.get("conflict_override_rule") == "source_conflict_cue_rule" for r in nat
        ),
        "limitations": [
            "B2-only 60 records (20 events × 3 repeats); no reliable controls, so no AUROC/FPR.",
            "Naturalized text is a single author-crafted template; a different wording could change LLM behavior.",
            "No expert blind review; condition truth is construction-based.",
        ],
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "| variant | alert_rate | source_conflict_type_rate | mean_credibility |",
        "|---|---:|---:|---:|",
    ]
    for name, s in out["variants"].items():
        lines.append(
            f"| {name} | {s['alert_rate']:.3f} ({s['alert_count']}/{s['n_records']}) | "
            f"{s['source_conflict_type_rate']:.3f} ({s['source_conflict_type_count']}/{s['n_records']}) | "
            f"{s['mean_credibility']} |"
        )
    TABLE.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps({
        "original_final_alert": out["variants"]["original_final"]["alert_rate"],
        "original_raw_alert": out["variants"]["original_raw_llm"]["alert_rate"],
        "original_raw_source_type": out["variants"]["original_raw_llm"]["source_conflict_type_rate"],
        "naturalized_final_alert": out["variants"]["naturalized_final"]["alert_rate"],
        "naturalized_raw_alert": out["variants"]["naturalized_raw_llm"]["alert_rate"],
        "naturalized_raw_source_type": out["variants"]["naturalized_raw_llm"]["source_conflict_type_rate"],
        "source_cue_rule_fired_naturalized": out["source_cue_rule_fired_naturalized"],
        "discordance": dict(discordant),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
