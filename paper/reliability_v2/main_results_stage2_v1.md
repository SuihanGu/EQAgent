# reliability_v2 Stage 2（50 事件）主结果表（工作稿 v1）

> 50 事件 Stage 2 为当前主结果；20 事件 Stage 1 作为历史对照与机制消融保留在 `main_results_v1.md` / `stage1_summary.md`。

## 数据与设计

- 协议：`EQ-RELIABILITY-ALIGN-V2`
- 事件：50 个地震事件（25 国内 + 25 国际）
- 条件：A0/A1/B1–B5/C × 3 重复 = **1200 条记录**
- 主模型：`glm-4-flash`；完整 EQ-Agent tri-checker + 确定性后处理
- 条件文件：`evaluation/reliability_v2/conditions/track_a_stage2_conditions.jsonl`
- SHA-256：`115a6d61bda609142e6e8dccbeafcae1c2ae7fccc76081d326909a75296aadcd`
- 运行文件：`evaluation/reliability_v2/runs/track_a_stage2_v1.json`（1200/1200 成功）
- 分析文件：`evaluation/reliability_v2/analysis/track_a_stage2_v1_analysis.json`

### 表 1. Stage 2 分条件结果（每条件 150 条记录）

| 条件 | 期望 | 预警率 | 弃权率 | 主要最终冲突类型 |
|---|---|---:|---:|---|
| A0 | 可靠 | 2.7% | 0.0% | 证据不足 146/150、来源冲突 3、物理冲突 1 |
| A1 | 可靠（硬负例） | 4.7% | 0.0% | 无 113/150、证据不足 33、其他 3、物理冲突 1 |
| B1 | 不可靠 | 100.0% | 0.0% | 物理冲突 149/150、来源缺失 1 |
| B2 | 不可靠 | 100.0% | 0.0% | 来源冲突 135/150、时间错位 15 |
| B3 | 不可靠 | 96.7% | 0.0% | 时间错位 145/150、证据不足 5 |
| B4 | 不可靠 | 100.0% | 0.0% | 来源缺失 150/150 |
| B5 | 不可靠 | 97.3% | 0.0% | 物理冲突 96、来源冲突 38、时间错位 10、证据不足 4、来源缺失 2 |
| C | 证据不足/弃权 | 10.7% | 89.3% | 证据不足 134/150、来源缺失 14、时间错位 2 |

### 表 2. Stage 2 主指标（二分类指标排除 C）

| 指标 | 值 |
|---|---:|
| AUROC（不可靠 vs 可靠，记录级） | 0.846 |
| 事件级 macro AUROC | 0.906 |
| 事件聚类 bootstrap 95% CI | 0.822–0.876 |
| Precision / Recall / F1 | 0.985 / 0.988 / 0.987 |
| Specificity / balanced accuracy | 0.963 / 0.976 |
| FPR | 0.037 |
| A0 误报 / A1 误报 | 2.7% / 4.7% |
| C 弃权 | 89.3% |
| 三分类 macro-F1 | 0.962 |
| ECE / Brier | 0.292 / 0.208 |
| FPR≤10% 操作点 recall / FPR | 0.579 / 0.000 |
| 稳定性：物理 / 预警 / 冲突类型（400 组） | 400/400；369/400；341/400 |

### 表 3. Stage 2（50 事件）完整系统 vs direct RAG / AVeriTeC 风格基线并列对比

| 变体 | AUROC（95% CI） | Precision | Recall | F1 | FPR | A0 预警 | A1 预警 | B4 拦截 | C 弃权 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Full EQ-Agent | 0.846（0.822–0.876） | 0.985 | 0.988 | 0.987 | 0.037 | 2.7% | 4.7% | 100.0% | 89.3% |
| Direct RAG（同证据，单次调用） | 0.970（0.942–0.992） | 0.887 | 1.000 | 0.940 | 0.320 | 50.0% | 14.0% | 100.0% | 0.0% |
| AVeriTeC-style four-way | 0.968（0.956–0.979） | 1.000 | 0.748 | 0.856 | 0.000 | 0.0% | 0.0% | 0.0% | 76.0% |
| Tri raw LLM（无后处理） | 0.979（0.973–0.985） | 0.966 | 1.000 | 0.983 | 0.087 | 12.0% | 5.3% | 100.0% | 61.3% |
| Physical only（确定性物理规则） | 0.600 | 1.000 | 0.200 | 0.333 | 0.000 | 0.0% | 0.0% | 0.0% | 89.3% |

说明：Stage 2 上 Direct RAG 的 AUROC 仍最高（0.970），但 A0 误报 50.0%、A1 误报 14.0%、C 无弃权；AVeriTeC-style 保持 FPR 0、A0/A1 误报 0，但 recall 0.748、B4 来源缺失拦截 0%、C 弃权 76.0%。完整系统的优势仍是低误报操作点、B4 覆盖和弃权行为，而不是最高 AUROC。AVeriTeC-style verdict 分布：Refuted 429、Not Enough Evidence 371、Supported 268、Conflicting Evidence 132；它是单次四类证据核查适配，不是官方 AVeriTeC 系统复现。运行文件：`runs/track_a_stage2_direct_rag_v1.json`、`runs/track_a_stage2_averitec_v1.json`（均 1200/1200 成功，同一 Stage 2 条件 SHA-256）。

### 表 4. 20 事件 Stage 1 基线/消融（历史机制对照）

| 变体 | AUROC | Recall | FPR | A0 预警 | A1 预警 | B4 拦截 | C 弃权 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Stage 1 full EQ-Agent | 0.876 | 0.993 | 0.008 | 0.0% | 1.7% | 98.3% | 96.7% |
| no_physical | 0.868 | 0.987 | 0.092 | 10.0% | 8.3% | 95.0% | 91.7% |
| no_official | 0.950 | 0.930 | 0.067 | 0.0% | 13.3% | 100.0% | 100.0% |
| no_history | 0.887 | 0.983 | 0.008 | 0.0% | 1.7% | 100.0% | 100.0% |
| Direct RAG（同证据） | 0.975 | 1.000 | 0.200 | 35.0% | 5.0% | 100.0% | 0.0% |
| AVeriTeC-style four-way | 0.966 | 0.730 | 0.000 | 0.0% | 0.0% | 0.0% | 70.0% |
| Raw LLM（无后处理） | 0.972 | 0.743 | 0.008 | 0.0% | 1.7% | 5.0% | 96.7% |
| Physical only | 0.600 | 0.200 | 0.000 | 0.0% | 0.0% | 0.0% | 96.7% |
| DeepSeek-V4-Flash（full） | 0.966 | 0.973 | 0.742 | 73.3% | 75.0% | 96.7% | 18.3% |

### 表 5. Stage 2 后处理覆盖审计

- 原始物理不相容 318 → 最终 150；`physical_constraint:insufficient` 195 条；`physical_constraint:compatible` 1 条。
- 冲突类型覆盖：`normalize_no_conflict_text` 54、`evidence_only_no_support_rule` 24、`no_news_abstain_rule` 42、`clear_building_library_conflict` 1。
- 总后处理覆盖 2346 条（含规则叠加）。
- 解析失败/失败记录：0/1200。

### 图表

- 图 1 方法框图：`paper/reliability_v2/figures/fig1_method_framework_zh.png` / `.svg`
- 图 2 各条件预警率与弃权率：`paper/reliability_v2/figures/fig2_alert_abstain_zh.png` / `.svg`
- 图 3 最终冲突类型构成（100% 堆叠）：`paper/reliability_v2/figures/fig3_conflict_types_zh.png` / `.svg`
- 图 4 原始→最终物理标签三态转移：`paper/reliability_v2/figures/fig4_physical_transition_zh.png` / `.svg`
- 图 5 三种方法工作点对比：`paper/reliability_v2/figures/fig5_operating_points_zh.png` / `.svg`
- Stage 2 ROC 与分数分布（补充）：`evaluation/reliability_v2/analysis/figures/fig1_roc_stage2.png`、`fig3_unreliability_stage2.png`
- 生成脚本：`scripts/reliability_v2_stage2_figures_zh.py`

### 解释说明

Stage 2（50 事件）低于 Stage 1（20 事件），主要来自新增事件的历史背景、建筑覆盖和新闻来源异质性更强；这是更接近真实事件难度的结果，不应只报告 Stage 1 的高分。Stage 2 仍为回溯性、条件构造、非专家盲审的探索性分析。Direct RAG 与 AVeriTeC-style 已在 50 事件 Stage 2 上重跑，Stage 2 主表与基线对比表见上；Stage 1 表仅作为历史机制对照保留。
