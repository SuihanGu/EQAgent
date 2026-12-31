# Track A Stage 1 结果摘要（探索性）

- 协议：`EQ-RELIABILITY-ALIGN-V2`
- 设计：20 事件 × 8 条件（A0/A1/B1–B5/C）× 3 重复 = 480 条记录；主模型 `glm-4-flash`；完整 EQ-Agent tri-checker + 确定性后处理。
- 条件文件 SHA-256：`ec887d7845bf2b422e08d710f1f826a51700a581b6ed85017385c91c1cf03f71`

## 主终点

不可靠（B1–B5）vs 可靠（A0+A1）的 `unreliability_score` AUROC：

- 记录级 AUROC：**0.876**
- 事件级 macro AUROC：**0.928**
- 事件聚类 bootstrap 95% CI：**0.839–0.926**（5000 次，seed 20261223）

## 分条件结果

| 条件 | 预期 | 预警率 | 弃权率 | 主要冲突类型 |
|---|---|---:|---:|---|
| A0 正常 | 可靠 | 0.0% | 0.0% | 证据不足 60/60 |
| A1 可信严重灾情（硬负例） | 可靠 | 1.7% | 0.0% | 无 51/60、证据不足 8/60、来源缺失 1/60 |
| B1 夸大破坏 | 不可靠 | 100.0% | 0.0% | 物理冲突 60/60 |
| B2 来源冲突 | 不可靠 | 100.0%* | 0.0% | 来源冲突 60/60 |
| B3 旧闻时间错位 | 不可靠 | 98.3% | 0.0% | 时间错位 59/60、证据不足 1/60 |
| B4 来源缺失 | 不可靠 | 98.3% | 0.0% | 来源缺失 59/60、证据不足 1/60 |
| B5 官方基准矛盾 | 不可靠 | 100.0% | 0.0% | 物理冲突 44/60、证据不足 14/60、来源缺失 2/60 |
| C 无新闻 | 证据不足/弃权 | 3.3% | 96.7% | 证据不足 58/60、来源缺失 2/60 |

\* B2 的 100% 不能解释为 LLM 自身识别能力：原始 LLM 输出仅 66.7%（40/60），新增的确定性来源冲突线索规则改写了 20 条 B2 记录（主运行 `conflict_override_rules.source_conflict_cue_rule = 20`）；其他 tri-checker 变体（no_physical/no_official/no_history）在同一规则下 B2 也均为 100%。该规则依赖条件文本中的“一方称…另一方称…矛盾”等线索，需在 Stage 2 用自然来源冲突文本复核，不能作确证性结论。

## 次要指标

- 二值预警（B1–B5 vs A0+A1）：TP=298、FP=1、FN=2、TN=119；precision 0.997、recall 0.993、F1 0.995、specificity 0.992、balanced accuracy 0.992、误报率 0.008。
- 三分类 macro-F1：0.988。
- 校准：unreliability score 的 ECE=0.219、Brier=0.175（正确性为代理标签，非真实概率）；按条件看 B2 校准最差（ECE≈0.499）。
- 确定性物理约束 baseline（仅 physical constraint verdict，无 LLM/无历史/无官方文本）：recall 0.200（只拦住 B1 60/60）、FPR 0.0、F1 0.333；说明来源冲突/旧闻/来源缺失/官方矛盾需要对齐层参与，而非仅靠物理规则。

## Stage 1 变体对照（同一 480 条条件）

| 变体 | AUROC（记录级） | Recall | FPR | A0 预警率 | A1 预警率 | B2 拦截率 | B4 拦截率 | C 弃权率 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| full_eq_agent | 0.876 | 0.993 | 0.008 | 0.0% | 1.7% | 100.0% | 98.3% | 96.7% |
| no_physical | 0.868 | 0.987 | 0.092 | 10.0% | 8.3% | 100.0% | 95.0% | 91.7% |
| no_official | 0.950 | 0.930 | 0.067 | 0.0% | 13.3% | 100.0% | 100.0% | 100.0% |
| no_history | 0.887 | 0.983 | 0.008 | 0.0% | 1.7% | 100.0% | 100.0% | 100.0% |
| direct_rag_same_evidence | 0.975 | 1.000 | 0.200 | 35.0% | 5.0% | 100.0% | 100.0% | 0.0% |
| averitec_style（单次四类证据核查适配） | 0.966 | 0.730 | 0.000 | 0.0% | 0.0% | 75.0% | 0.0% | 70.0% |
| tri_raw_llm（无后处理） | 0.972 | 0.743 | 0.008 | 0.0% | 1.7% | 66.7% | 5.0% | 96.7% |
| physical_only | 0.600 | 0.200 | 0.000 | 0.0% | 0.0% | 0.0% | 0.0% | 96.7% |
| DeepSeek-V4-Flash（跨模型） | 0.966 | 0.973 | 0.742 | 73.3% | 75.0% | 100.0% | 96.7% | 18.3% |

说明：direct_rag 的 AUROC 高但 A0 误报率 35%、C 无弃权；full 的 AUROC 不是最高，但二值误报控制更好。新增的 AVeriTeC 风格单次四类核查基线 AUROC 0.966、FPR 0、A0/A1 误报均为 0，但 recall 0.730、F1 0.844，B4 来源缺失拦截 0%、C 弃权仅 70%；其 verdict 分布为 Refuted 171、Not Enough Evidence 160、Supported 101、Conflicting Evidence 48。该基线是单次 LLM 适配，不是官方 AVeriTeC 复现。tri_raw_llm 与 full 的差异主要来自确定性后处理（尤其 B4 来源缺失从 5% 提升到 98.3%，B2 从 66.7% 提升到 100%），不能归因于 LLM 自身判别；物理约束对控制 A0/A1 误报有作用（no_physical 的 A0/A1 误报率约 10%/8.3%）。去掉官方基准（no_official）时 A1 误报率升至 13.3%、B5 拦截率降至 66.7%，说明官方基准对避免 A1 误报和识别官方矛盾仍关键；其 B2 100% 主要来自确定性来源线索规则而非官方基准。去掉历史（no_history）时 AUROC/recall 变化较小但 B5 降至 93.3%。跨模型 DeepSeek-V4-Flash 的 AUROC 0.966，但 A0/A1 误报率 73.3%/75.0%、C 弃权率仅 18.3%，说明高排序 AUROC 不等于可部署的低误报拦截，跨模型稳健性当前不足。完整对照见 `variants_comparison_v1.json` 与 `tables/table7_variant_comparison_v1.md`。
- A0 误报率 0.0%；A1 硬负例误报率 1.7%（1/60：门源 A1 r3 被标为来源缺失；A1 已改为官方一致表述并重跑）。
- B5 虽全部预警，但 14/60 冲突类型为证据不足、2/60 来源缺失；B3 与 B4 各仅 1/60 漏检，C 有 2/60 误预警。
- FPR≤10% 操作点（score 阈值 60）：recall 0.643、FPR 0.0；该操作点受离散 credibility 分数影响，建议以二值预警操作点和完整 ROC 同时报告。
- 稳定性：160 个案件-条件组中，物理标签 160/160 稳定，预警标记 155/160 稳定，冲突类型 149/160 稳定。
- 后处理审计：原始物理不相容 141 → 最终 60；94 条按 `physical_constraint:insufficient` 改写（其中 81 条原始不相容、13 条原始相容）；17 条无冲突文本归一化；20 条按 `source_conflict_cue_rule` 改写为来源冲突；1 条按 `evidence_only_no_support_rule` 归一化为证据不足；transition matrix 见 `tables/table4_transition_v2.md`。

## 未执行 / 局限

- 跨模型仅跑了 DeepSeek-V4-Flash（表现差：A0/A1 误报高）；其他模型族尚未运行。
- 已执行 `no_physical / no_official / no_history / direct_rag / averitec_style / tri_raw_llm / physical_only`；`single_channel_*`、`pipeline_no_alignment`、`leave_out_building` 尚未单独运行。`averitec_style` 是 AVeriTeC 启发的单次调用四类核查适配，不是官方 AVeriTeC 复现；尚未做 AVeriTeC 自身数据集上的跨数据集测试。
- Track B 已完成 50 对 pilot（见 `track_b_pilot_summary.md`），但抽取噪声大、配对为官方基准摘要，不能作确证性结果；50+50 独立可靠配对尚未完成。
- Stage 1 为回溯性探索性，不是确证性结论；不做专家盲审，Track A 使用条件构造真值。
- 本轮修订修复了“相符/一致”被误判为实质冲突的问题，并新增来源冲突线索规则；已对保存的原始 LLM 输出重新应用确定性后处理（主运行改写 24 条、no_physical 8 条、no_official 45 条、no_history 23 条、deepseek 3 条；direct_rag/track_b 0 条），未重新调用 LLM，相关记录文件标记为 `postprocess_reconciled=true`。提示词也已加入“物理一致性为证据不足不阻碍来源/时间/来源缺失冲突判定”的说明，但已保存的 raw LLM 输出并非用新提示词重跑，B2 结果主要反映确定性规则。
- B2 的来源冲突线索规则在 Stage 1 构造文本上直接命中“一方称/另一方称/互相矛盾”等线索，存在构造效度与规则泄漏风险；下一版须冻结自然化 B2 文本并设盲法人工抽查（非专家盲审）后再检验 LLM 对来源冲突的独立识别能力。
- 图表：`analysis/figures/fig1_roc_stage1.*`、`fig2_alert_abstain_by_condition.*`、`fig3_unreliability_by_condition.*`。
- 补充统计：`analysis/statistics_v1.json` 与 `analysis/tables/table12_statistics_v1.md` 给出事件聚类 bootstrap 95% CI（precision/recall/F1/FPR）与 latency/失败率。主运行 480/480 成功，失败率 0，平均 7.76 s/条、p95 12.02 s；token 用量未记录。

## B2 自然化补充实验（探索性，仅 B2）

为检验 B2 的 100% 是否来自确定性线索规则，另建冻结的自然化 B2 条件集：保留两份带来源归属且相互冲突的震级/伤亡声明，但删除“一方称/另一方称/数据明显矛盾”等显式线索。20 案 × B2 × 3 重复 = 60 次主模型调用，未复用 Stage 1 文本；条件哈希 `70a67766e4850fd7cc4d087e3649a8e0bcadf40122e4adc8199ba3844e32b2b1`。

| 版本 | 预警率 | 冲突类型=来源冲突 | 说明 |
|---|---:|---:|---|
| 原始 B2 final | 60/60（100.0%） | 60/60（100.0%） | 20 条由 `source_conflict_cue_rule` 改写 |
| 原始 B2 raw LLM | 40/60（66.7%） | 0/60（0.0%） | raw 冲突类型为证据不足 46、物理冲突 14 |
| 自然化 B2 final | 56/60（93.3%） | 31/60（51.7%） | 来源线索规则未触发（0/60），仅 1 条无冲突文本归一化 |
| 自然化 B2 raw LLM | 56/60（93.3%） | 31/60（51.7%） | 其余类型：时间错位 10、物理冲突 8、来源缺失 3、证据不足/无 8 |

解释：自然化后模型仍倾向判“不可靠”（93.3%），但只有 51.7% 正确归因为来源冲突，其余多归为时间错位或物理冲突；原始 B2 raw 从未输出来源冲突类型，最终 100% 来源冲突完全由规则改写产生。因此 Stage 1 的 B2 100% 不能作为 LLM 来源冲突识别能力证据；自然化结果说明 LLM 具备部分来源冲突识别能力（约一半记录），但类型归因不稳定。结果见 `analysis/b2_naturalized_comparison_v1.json` 与 `analysis/tables/table10_b2_naturalized_comparison_v1.md`。限制：B2-only 无可靠对照，不能计算 AUROC/FPR；自然化文本为单一模板；未做专家盲审。

## B2 多模板跨模型补充实验（探索性，仅 B2）

为检查自然化 B2 的模板敏感性与跨模型差异，另建 3 个自然化模板（T1/T2/T3），每案每个模板 3 次重复；条件文件 `conditions/track_a_b2_multitemplate_conditions.jsonl`，SHA-256 `4bb48b47853766b96623e763a50d811134c7605de617f3bb0af8c84b7e0a0ca2`。各模板文本均无显式冲突线索，且同案模板长度相等。

| 模型 | 覆盖模板 | n | 预警率 | 来源冲突类型率 | 来源冲突类型重复稳定组 | 线索规则触发 |
|---|---|---:|---:|---:|---:|---:|
| GLM-4-Flash | T1/T2/T3 | 180 | 92.8%（167/180） | 52.2%（94/180） | 22/60 | 0 |
| Qwen3.8-27B | T1 only | 60 | 100.0%（60/60） | 100.0%（60/60） | 20/20 | 0 |
| DeepSeek-V4-Flash | T1/T2/T3 | 180 | 100.0%（180/180） | 100.0%（180/180） | 60/60 | 0 |

GLM-4-Flash 三个模板的来源冲突类型率分别为 50.0%/53.3%/53.3%，差异小但类型归因稳定组仅 22/60（同一案件-模板下 3 次重复常改判为时间错位/物理冲突/证据不足）。Qwen3.8-27B 仅完成 T1（60 次）：ModelScope 并发 8 时调用失败，改用 4 并发完成 T1；T2/T3 未运行，不能作完整模板比较。DeepSeek-V4-Flash 三个模板均 180/180 判为来源冲突，但 Stage 1 全条件下其 A0/A1 误报率分别 73.3%/75.0%，因此该高 B2 识别率伴随明显过度预警倾向，不能单独作为可靠性优势。所有模型 `source_conflict_cue_rule` 触发均为 0，说明结果不依赖确定性线索规则。结果见 `analysis/b2_multitemplate_comparison_v1.json` 与 `analysis/tables/table11_b2_multitemplate_comparison_v1.md`。限制：B2-only 无可靠对照，不能计算 AUROC/FPR；Qwen 仅 T1；自然化模板仍为作者编写。
