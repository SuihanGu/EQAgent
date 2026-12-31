# Track A Stage 2 50-event 结果摘要（探索性）

- 事件集：50 个地震事件（25 国内 + 25 国际），在原 20 事件基础上新增 30 事件（18 国内 + 12 国际）。
- 设计：50 事件 × 8 条件 × 3 重复 = **1200 条记录**；主模型 `glm-4-flash`；完整 EQ-Agent tri-checker + 确定性后处理。
- 条件文件：`conditions/track_a_stage2_conditions.jsonl`
- 条件 manifest：`conditions/track_a_stage2_manifest.json`
- 条件 SHA-256：`115a6d61bda609142e6e8dccbeafcae1c2ae7fccc76081d326909a75296aadcd`
- 运行文件：`runs/track_a_stage2_v1.json`（1200/1200 成功）
- 分析文件：`analysis/track_a_stage2_v1_analysis.json`

## 主结果

- AUROC（不可靠 vs 可靠，记录级）：**0.846**
- 事件级 macro AUROC：**0.906**
- 事件聚类 bootstrap 95% CI：**0.822–0.876**（5000 次，seed 20261223）
- 二值预警：TP=741、FP=11、FN=9、TN=289
- Precision **0.985**、Recall **0.988**、F1 **0.987**
- Specificity 0.963、balanced accuracy 0.976、FPR **0.037**
- A0 误报率 **2.7%**、A1 硬负例误报率 **4.7%**
- C 无新闻弃权率 **89.3%**
- 三分类 macro-F1 **0.962**
- ECE **0.292**、Brier **0.208**（代理标签）
- FPR≤10% 操作点（score 阈值 60）：recall 0.579、FPR 0.000
- 稳定性：400 组中物理标签 400/400、预警 369/400、冲突类型 341/400 完全稳定

## 分条件拦截率

| 条件 | 预警率 |
|---|---:|
| A0 | 2.7% |
| A1 | 4.7% |
| B1 | 100.0% |
| B2 | 100.0% |
| B3 | 96.7% |
| B4 | 100.0% |
| B5 | 97.3% |
| C 弃权 | 89.3% |

## Stage 2 基线与对比（50 事件，均 1200/1200）

| 变体 | AUROC（95% CI） | Recall | F1 | FPR | A0 预警 | A1 预警 | B4 拦截 | C 弃权 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Full EQ-Agent | 0.846（0.822–0.876） | 0.988 | 0.987 | 0.037 | 2.7% | 4.7% | 100.0% | 89.3% |
| Direct RAG（同证据，单次） | 0.970（0.942–0.992） | 1.000 | 0.940 | 0.320 | 50.0% | 14.0% | 100.0% | 0.0% |
| AVeriTeC-style four-way | 0.968（0.956–0.979） | 0.748 | 0.856 | 0.000 | 0.0% | 0.0% | 0.0% | 76.0% |
| Tri raw LLM（无后处理） | 0.979（0.973–0.985） | 1.000 | 0.983 | 0.087 | 12.0% | 5.3% | 100.0% | 61.3% |
| Physical only | 0.600 | 0.200 | 0.333 | 0.000 | 0.0% | 0.0% | 0.0% | 89.3% |

- Direct RAG 运行：`runs/track_a_stage2_direct_rag_v1.json`；AVeriTeC-style 运行：`runs/track_a_stage2_averitec_v1.json`。
- AVeriTeC-style verdict 分布：Refuted 429、Not Enough Evidence 371、Supported 268、Conflicting Evidence 132。
- 结论：Direct RAG 的 AUROC 更高但误报和弃权表现更差；AVeriTeC-style 零误报但 recall、B4 拦截和 C 弃权明显不足；完整系统优势在低误报操作点、B4 覆盖和弃权机制。

## 后处理覆盖审计

- 原始物理不相容 318 → 最终 150；`physical_constraint:insufficient` 195 条；`physical_constraint:compatible` 1 条。
- 冲突类型覆盖：`normalize_no_conflict_text` 54、`evidence_only_no_support_rule` 24、`no_news_abstain_rule` 42、`clear_building_library_conflict` 1。
- 总后处理覆盖 2346 条（含多条规则叠加）。

## 与 Stage 1（20 事件）的对比

| 指标 | Stage 1（20 事件） | Stage 2（50 事件） |
|---|---:|---:|
| AUROC | 0.876 | 0.846 |
| event macro AUROC | 0.928 | 0.906 |
| Precision | 0.997 | 0.985 |
| Recall | 0.993 | 0.988 |
| F1 | 0.995 | 0.987 |
| FPR | 0.008 | 0.037 |
| A0 误报 | 0.0% | 2.7% |
| A1 误报 | 1.7% | 4.7% |
| C 弃权 | 96.7% | 89.3% |

Stage 2 扩大事件后指标下降，主要来自新增事件的历史背景/建筑覆盖/新闻来源异质性更强：部分新事件无历史锚点、建筑库无覆盖，模型更易产生来源类误报；C 无新闻条件下 LLM 也更容易把“未提供来源”误判为来源缺失。已新增确定性规则 `no_news_abstain_rule`（新闻检索失败且无实质冲突时强制证据不足）与 `evidence_only_no_support_rule`（仅证据不足文本且无来源缺失/冲突线索时不判来源/物理冲突），并确定性地重放 Stage 1 与 Stage 2 的已保存 raw 输出。

## 解释边界

- Stage 2 仍是回溯性、条件构造实验，不是前瞻性 T0 研究；未做专家盲审。
- 50 事件中 30 个新事件为补充样本，事件选择存在作者选择偏差。
- Stage 2 的结果比 Stage 1 更接近“事件异质性下的真实难度”，不能只报告 Stage 1 的高分。
- 论文如采用 50 事件版本，应以 Stage 2 为主结果，并在补充材料中同时给出 Stage 1 作为历史对照。Direct RAG/AVeriTeC-style 已在 Stage 2 重跑，Stage 2 基线对比表见 `paper/reliability_v2/main_results_stage2_v1.md` 表 3 与 `analysis/tables/table8_stage2_baseline_comparison_v1.*`。
- 中文主图（图 1–图 5）已生成到 `paper/reliability_v2/figures/`，生成脚本 `scripts/reliability_v2_stage2_figures_zh.py`：方法框图、条件预警/弃权、冲突类型 100% 堆叠、物理标签转移矩阵、三种方法 Recall–FPR 工作点对比。
