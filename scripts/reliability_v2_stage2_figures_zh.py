# -*- coding: utf-8 -*-
"""Generate the five Chinese Stage 2 figures for the EQ-Agent manuscript."""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
REL = ROOT / "evaluation/reliability_v2"
TABLES = REL / "analysis/tables"
OUT_PRIMARY = ROOT / "paper/reliability_v2/figures"
OUT_SECONDARY = REL / "analysis/figures"
OUT_PRIMARY.mkdir(parents=True, exist_ok=True)
OUT_SECONDARY.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "Microsoft YaHei",
    "font.size": 10,
    "axes.unicode_minus": False,
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def _save(fig, name: str) -> None:
    for out in (OUT_PRIMARY, OUT_SECONDARY):
        fig.savefig(out / f"{name}.png", dpi=300, bbox_inches="tight")
        fig.savefig(out / f"{name}.svg", bbox_inches="tight")
    plt.close(fig)


def _read_csv(name: str) -> list[dict]:
    with (TABLES / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _box(ax, x, y, w, h, text, fc, ec="#334155", fs=10, weight="normal", tc="#0f172a"):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.02,rounding_size=0.10",
        linewidth=1.2, edgecolor=ec, facecolor=fc,
    )
    ax.add_patch(patch)
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
            fontsize=fs, fontweight=weight, color=tc, linespacing=1.35)
    return (x, y, w, h)


def _arrow(ax, start, end, color="#475569", rad=0.0, lw=1.3):
    arrow = FancyArrowPatch(
        start, end, arrowstyle="-|>", mutation_scale=13,
        linewidth=lw, color=color, shrinkA=2, shrinkB=2,
        connectionstyle=f"arc3,rad={rad}",
    )
    ax.add_patch(arrow)


def fig1_method_framework() -> None:
    fig, ax = plt.subplots(figsize=(12.5, 7.8))
    ax.set_xlim(0, 12.5)
    ax.set_ylim(0, 7.8)
    ax.axis("off")
    ax.text(6.25, 7.45, "三方证据对齐方法框图", ha="center", va="center",
            fontsize=16, fontweight="bold", color="#0f172a")

    _box(ax, 0.4, 5.85, 3.2, 0.95,
         "历史背景\n维基/历史影响锚点", "#e0f2fe", fs=10.5)
    _box(ax, 4.65, 5.85, 3.2, 0.95,
         "物理约束\nMMI 估计 → PAGER-STR\n倒塌易损性", "#dcfce7", fs=10.0)
    _box(ax, 8.9, 5.85, 3.2, 0.95,
         "官方基线\nCENC / USGS PAGER", "#fef3c7", fs=10.5)

    _box(ax, 0.4, 3.75, 3.2, 1.15,
         "实时报道\n（被校验对象）", "#f1f5f9", fs=11, weight="bold")
    _box(ax, 4.15, 3.45, 3.9, 1.55,
         "tri-checker\n三方证据对齐 + 确定性后处理", "#ede9fe",
         fs=11, weight="bold")

    _box(ax, 0.4, 1.75, 3.4, 0.95, "相容 → 可靠 / 不预警", "#d1fae5", fs=10.2)
    _box(ax, 4.55, 1.75, 3.4, 0.95, "不相容 → 不可靠 / 预警", "#fee2e2", fs=10.2)
    _box(ax, 8.7, 1.75, 3.4, 0.95, "证据不足 → 弃权", "#e2e8f0", fs=10.2)

    for cx, rad in ((2.0, 0.10), (6.25, 0.0), (10.5, -0.10)):
        _arrow(ax, (cx, 5.85), (6.1, 5.0), rad=rad)
    _arrow(ax, (3.6, 4.25), (4.15, 4.25))
    for cx, rad in ((2.1, 0.12), (6.1, 0.0), (10.4, -0.12)):
        _arrow(ax, (6.1, 3.45), (cx, 2.7), rad=rad)

    _box(ax, 0.4, 0.35, 11.7, 0.85,
         "结构化输出：reliability_verdict / alert_flag / abstain_flag / conflict_type（物理冲突、来源冲突、时间错位、来源缺失、证据不足）",
         "#f8fafc", fs=10.2, ec="#64748b")
    for cx in (2.1, 6.25, 10.4):
        _arrow(ax, (cx, 1.75), (cx, 1.2))
    _save(fig, "fig1_method_framework_zh")


def fig2_alert_abstain() -> None:
    rows = _read_csv("stage2_table2_alert_rates_v2.csv")
    conds = [r["condition"] for r in rows]
    alert = [float(r["alert_rate"]) for r in rows]
    abstain = [float(r["abstain_rate"]) for r in rows]
    x = np.arange(len(conds))
    fig, ax = plt.subplots(figsize=(9.2, 4.2))
    b1 = ax.bar(x - 0.18, alert, width=0.36, color="#dc2626", label="预警率")
    b2 = ax.bar(x + 0.18, abstain, width=0.36, color="#64748b", label="弃权率")
    ax.set_xticks(x)
    ax.set_xticklabels(conds, fontsize=10.5)
    ax.set_ylim(0, 1.12)
    ax.set_ylabel("比例", fontsize=10.5)
    ax.set_title("各条件的预警率与弃权率", fontsize=13, fontweight="bold")
    ax.grid(axis="y", color="#e2e8f0", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.legend(fontsize=9, frameon=False, loc="upper left")
    for i, v in enumerate(alert):
        ax.text(i - 0.18, v + 0.02, f"{v * 100:.1f}%", ha="center", va="bottom",
                fontsize=8.2, color="#991b1b")
    if max(abstain) > 0:
        i = int(np.argmax(abstain))
        ax.text(i + 0.18, abstain[i] + 0.02, f"{abstain[i] * 100:.1f}%",
                ha="center", va="bottom", fontsize=8.2, color="#334155")
    fig.tight_layout()
    _save(fig, "fig2_alert_abstain_zh")


def fig3_conflict_types() -> None:
    rows = _read_csv("stage2_table5_conflict_types_v2.csv")
    conds = [r["condition"] for r in rows]
    cats = ["物理冲突", "来源冲突", "时间错位", "来源缺失", "证据不足", "其他", "无"]
    colors = ["#dc2626", "#d97706", "#7c3aed", "#2563eb", "#64748b", "#0d9488", "#cbd5e1"]
    data = np.array([[float(r.get(c) or 0) for c in cats] for r in rows])
    totals = data.sum(axis=1, keepdims=True)
    pct = data / np.where(totals == 0, 1, totals)

    fig, ax = plt.subplots(figsize=(9.4, 4.8))
    y = np.arange(len(conds))
    left = np.zeros(len(conds))
    for j, (cat, color) in enumerate(zip(cats, colors)):
        vals = pct[:, j] * 100
        ax.barh(y, vals, left=left, color=color, label=cat, height=0.62)
        for i in range(len(conds)):
            if vals[i] >= 12:
                ax.text(left[i] + vals[i] / 2, y[i], f"{int(data[i, j])}",
                        ha="center", va="center", fontsize=7.8,
                        color="white" if cat in ("物理冲突", "来源冲突", "时间错位", "来源缺失", "证据不足") else "#0f172a")
        left = left + vals
    ax.set_yticks(y)
    ax.set_yticklabels(conds)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("构成比例（%）", fontsize=10.5)
    ax.set_title("最终冲突类型构成（每条件 150 条）", fontsize=13, fontweight="bold")
    ax.legend(ncol=4, fontsize=8.5, frameon=False, loc="upper center",
              bbox_to_anchor=(0.5, -0.18))
    ax.grid(axis="x", color="#e2e8f0", linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    _save(fig, "fig3_conflict_types_zh")


def fig4_physical_transition() -> None:
    rows = _read_csv("stage2_table4_transition_v2.csv")
    label_map = {r["raw_final"]: r for r in rows}
    labels = ["相容", "不相容", "证据不足"]
    mat = np.array([
        [float(label_map[raw][final]) for final in labels]
        for raw in labels
    ])
    fig, ax = plt.subplots(figsize=(6.0, 5.2))
    im = ax.imshow(mat, cmap="Blues", vmin=0, vmax=mat.max())
    ax.set_xticks(range(3))
    ax.set_xticklabels(labels, fontsize=10.5)
    ax.set_yticks(range(3))
    ax.set_yticklabels(labels, fontsize=10.5)
    ax.set_xlabel("最终物理标签", fontsize=11)
    ax.set_ylabel("原始物理标签", fontsize=11)
    ax.set_title("原始物理标签 → 最终物理标签的三态转移", fontsize=12.5, fontweight="bold")
    for i in range(3):
        for j in range(3):
            color = "white" if mat[i, j] > mat.max() * 0.55 else "#0f172a"
            ax.text(j, i, f"{int(mat[i, j])}", ha="center", va="center",
                    fontsize=11 if mat[i, j] != 168 else 12,
                    color=color, fontweight="bold" if (i, j) == (1, 2) else "normal")
    ax.add_patch(plt.Rectangle((1.5, 0.5), 1, 1, fill=False, edgecolor="#dc2626", linewidth=2.4))
    cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label("记录数", fontsize=9.5)
    fig.text(0.5, 0.015,
             "红色框：原始“不相容”318 条中，150 条保留为“不相容”，168 条改判为“证据不足”。",
             ha="center", va="bottom", fontsize=9.2, color="#b91c1c")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    _save(fig, "fig4_physical_transition_zh")


def fig5_operating_points() -> None:
    comp_path = REL / "analysis/track_a_stage2_baseline_comparison_v1.json"
    comp = json.loads(comp_path.read_text(encoding="utf-8"))["comparison"]
    methods = [
        ("full_eq_agent", "完整 EQ-Agent", "#0f766e"),
        ("direct_rag_same_evidence", "Direct RAG", "#d97706"),
        ("averitec_style", "AVeriTeC 风格", "#7c3aed"),
    ]
    fig, ax = plt.subplots(figsize=(6.6, 5.0))
    xs, ys = [], []
    for key, label, color in methods:
        m = comp[key]
        b = m["binary_alert_primary"]
        fpr = b["false_alarm_rate"]
        recall = b["recall"]
        f1 = b["f1"]
        ax.scatter([fpr], [recall], s=110, color=color, zorder=3, edgecolor="white", linewidth=1.2)
        ax.annotate(f"{label}\nRecall={recall:.3f}, FPR={fpr:.3f}\nF1={f1:.3f}",
                    xy=(fpr, recall), xytext=(8, 10), textcoords="offset points",
                    fontsize=8.8, color=color, fontweight="bold")
        xs.append(fpr)
        ys.append(recall)
    ax.set_xlim(-0.02, 0.38)
    ax.set_ylim(0.70, 1.04)
    ax.set_xlabel("误报率 FPR（A0+A1）", fontsize=10.5)
    ax.set_ylabel("召回率 Recall（B1–B5）", fontsize=10.5)
    ax.set_title("三种方法的工作点对比（标注 F1）", fontsize=12.5, fontweight="bold")
    ax.grid(color="#e2e8f0", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.axvspan(0, 0.05, color="#dcfce7", alpha=0.45, zorder=0)
    ax.text(0.002, 0.71, "低误报区", fontsize=8.5, color="#166534")
    fig.tight_layout()
    _save(fig, "fig5_operating_points_zh")


def main() -> int:
    fig1_method_framework()
    fig2_alert_abstain()
    fig3_conflict_types()
    fig4_physical_transition()
    fig5_operating_points()
    print("wrote 5 Chinese Stage 2 figures to", OUT_PRIMARY, "and", OUT_SECONDARY)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
