# -*- coding: utf-8 -*-
"""Generate reliability_v2 Stage 1 figures (ROC, alert rates, score distribution)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
REL = ROOT / "evaluation/reliability_v2"
OUT = REL / "analysis/figures"
OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9.0, "axes.spines.top": False, "axes.spines.right": False})


def _save(fig, name: str) -> None:
    fig.savefig(OUT / f"{name}.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUT / f"{name}.svg", bbox_inches="tight")
    plt.close(fig)


def _roc(pairs: list[tuple[float, int]]) -> list[tuple[float, float]]:
    pos = sum(1 for _, y in pairs if y == 1)
    neg = len(pairs) - pos
    thresholds = [float("inf")] + sorted({s for s, _ in pairs}, reverse=True)
    pts = []
    for th in thresholds:
        tp = sum(1 for s, y in pairs if s >= th and y == 1)
        fp = sum(1 for s, y in pairs if s >= th and y == 0)
        pts.append((fp / neg if neg else 0.0, tp / pos if pos else 0.0))
    return pts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="evaluation/reliability_v2/runs/track_a_stage1_v1.json")
    ap.add_argument("--analysis", default="evaluation/reliability_v2/analysis/track_a_stage1_v1_analysis.json")
    ap.add_argument("--prefix", default="stage1")
    ap.add_argument("--stage-label", default="Stage 1")
    args = ap.parse_args()
    run_path = Path(args.run) if Path(args.run).is_absolute() else ROOT / args.run
    analysis_path = Path(args.analysis) if Path(args.analysis).is_absolute() else ROOT / args.analysis
    data = json.loads(run_path.read_text(encoding="utf-8"))
    analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
    recs = [r for r in data.get("records", []) if r.get("tri_ok")]
    primary = [r for r in recs if r.get("expected_label") in ("reliable", "unreliable")]
    pairs = [
        (
            float(r.get("unreliability_score", 100 - float(r.get("realtime_report_credibility_0_100") or 0))),
            1 if r.get("expected_label") == "unreliable" else 0,
        )
        for r in primary
    ]
    pts = _roc(pairs)
    auroc = analysis["primary_endpoint"]["auroc_record_level"]
    fig, ax = plt.subplots(figsize=(4.8, 4.2))
    ax.plot([p[0] for p in pts], [p[1] for p in pts], color="#0f766e", linewidth=1.8, label=f"EQ-Agent (AUC={auroc:.3f})")
    ax.plot([0, 1], [0, 1], linestyle="--", color="#94a3b8", linewidth=1.0)
    ax.axvline(0.10, color="#d97706", linestyle=":", linewidth=1.2, label="FPR = 10%")
    ax.set_xlabel("False positive rate (reliable A0+A1)")
    ax.set_ylabel("True positive rate (unreliable B1-B5)")
    ax.set_title(f"Track A {args.stage_label} ROC (records, C excluded)")
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(-0.02, 1.02)
    ax.legend(loc="lower right", fontsize=7.6, frameon=False)
    ax.grid(color="#e2e8f0", linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    _save(fig, f"fig1_roc_{args.prefix}")

    conds = ["A0", "A1", "B1", "B2", "B3", "B4", "B5", "C"]
    alert = [analysis["per_condition"][c]["alert_rate"] for c in conds]
    abstain = [analysis["per_condition"][c]["abstain_rate"] for c in conds]
    x = np.arange(len(conds))
    fig, ax = plt.subplots(figsize=(8.6, 3.8))
    ax.bar(x - 0.18, alert, width=0.36, color="#dc2626", label="Alert rate")
    ax.bar(x + 0.18, abstain, width=0.36, color="#64748b", label="Abstain rate")
    ax.set_xticks(x)
    ax.set_xticklabels(conds)
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("Rate")
    ax.set_title(f"{args.stage_label} alert and abstain rates by condition")
    ax.legend(fontsize=7.8, frameon=False)
    ax.grid(axis="y", color="#e2e8f0", linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    _save(fig, f"fig2_alert_abstain_{args.prefix}")

    fig, ax = plt.subplots(figsize=(8.6, 3.8))
    vals = [[float(r.get("unreliability_score", 50)) for r in recs if r["condition"] == c] for c in conds]
    bp = ax.boxplot(vals, patch_artist=True, widths=0.5, medianprops={"color": "#0f172a", "linewidth": 1.2})
    colors = ["#64748b", "#0891b2", "#dc2626", "#d97706", "#7c3aed", "#2563eb", "#9333ea", "#475569"]
    for patch, color in zip(bp["boxes"], colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.45)
        patch.set_edgecolor(color)
    ax.set_xticks(range(1, len(conds) + 1))
    ax.set_xticklabels(conds)
    ax.set_ylabel("Unreliability score (0-100)")
    ax.set_title(f"{args.stage_label} unreliability score distribution by condition")
    ax.grid(axis="y", color="#e2e8f0", linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    _save(fig, f"fig3_unreliability_{args.prefix}")
    print("wrote figures to", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
