# EQ-Agent

多源证据地震灾情**可靠性判别**系统：以**历史背景—物理约束—官方基准**三方证据对齐，对实时灾情报道输出**可靠 / 不可靠 / 证据不足**三态结论，并给出可审计的冲突类型与预警/弃权决策。

核心原则：**无法验证不等于虚假**；系统不把“证据不足”当作“虚假报道”，也不把确定性后处理规则当作 LLM 自身能力。

## 当前研究状态

- 主实验：**50 事件 Track A Stage 2**（25 国内 + 25 国际 × 8 条件 × 3 重复 = 1200 条）
- 主结果：AUROC 0.846（事件聚类 95% CI 0.822–0.876）、F1 0.987、FPR 0.037、A0 误报 2.7%、A1 误报 4.7%、C 弃权 89.3%
- Stage 2 外部基线：已重跑 same-evidence Direct RAG 与 AVeriTeC-style 四分类核验器（各 1200 条）
- 论文正文初稿已删除；保留主结果表、中文图、分析结果与复现脚本
- 条件文件冻结 SHA-256：`115a6d61bda609142e6e8dccbeafcae1c2ae7fccc76081d326909a75296aadcd`

## 目录结构

```text
eq_agent/                        核心包：维基历史、建筑脆弱性、实时检索、官方基准、pipeline、tri-checker
run_sop.py                       确定性 pipeline 命令行入口
run_eq_crew.py                   CrewAI 入口（默认共用 pipeline）
scripts/reliability_v2_*.py      Stage 2 条件构建、主实验、后处理对账、基线、统计与图件脚本
scripts/build_nhess_zh_docx.py   中文 NHESS Word 生成脚本
evaluation/cases.json            50 个地震事件配置
evaluation/runs/live_20261217/   50 事件证据（eq_agent.md + eq_agent_meta.json）
evaluation/reliability_v2/       条件、运行、分析、Track B、实时探针与图件
paper/reliability_v2/            主结果表与图件（正文初稿已删除）
tests/                           核心包测试
data/                            建筑脆弱性、ComCat 等基础数据
```

## 快速开始

```powershell
# 配置密钥
Copy-Item .env.example .env

# 运行单事件确定性 pipeline（示例）
.venv\Scripts\python.exe run_sop.py --location 云南 --magnitude 6.0 --lat 23.4 --lon 116.65

# 运行测试
.venv\Scripts\python.exe -m pytest tests
```

## Stage 2 复现命令

```powershell
# 1) 从案件与证据构建冻结条件（Stage 2）
.venv\Scripts\python.exe scripts\reliability_v2_build_conditions.py `
  --stage track_a_stage2 `
  --condition-file track_a_stage2_conditions.jsonl `
  --manifest-file track_a_stage2_manifest.json

# 2) 主实验（1200 条）
.venv\Scripts\python.exe scripts\reliability_v2_run.py `
  --stage track_a_stage2 `
  --condition-file evaluation\reliability_v2\conditions\track_a_stage2_conditions.jsonl `
  --manifest-file evaluation\reliability_v2\conditions\track_a_stage2_manifest.json `
  --repeats 3 --workers 8

# 3) 分析与基线
.venv\Scripts\python.exe scripts\reliability_v2_analysis.py `
  --run evaluation\reliability_v2\runs\track_a_stage2_v1.json `
  --manifest evaluation\reliability_v2\conditions\track_a_stage2_manifest.json `
  --out-json evaluation\reliability_v2\analysis\track_a_stage2_v1_analysis.json `
  --table-prefix stage2 --stage track_a_stage2

.venv\Scripts\python.exe scripts\reliability_v2_baselines.py --stage track_a_stage2 --variant direct_rag --repeats 3 --workers 8
.venv\Scripts\python.exe scripts\reliability_v2_averitec_baseline.py --stage track_a_stage2 --repeats 3 --workers 8
.venv\Scripts\python.exe scripts\reliability_v2_stage2_baseline_comparison.py

# 4) 中文图与 Word
.venv\Scripts\python.exe scripts\reliability_v2_stage2_figures_zh.py
.venv\Scripts\python.exe scripts\build_nhess_zh_docx.py
```

## 主要产物

- 主结果与基线表：[paper/reliability_v2/main_results_stage2_v1.md](paper/reliability_v2/main_results_stage2_v1.md)
- Stage 2 摘要：[evaluation/reliability_v2/analysis/stage2_summary.md](evaluation/reliability_v2/analysis/stage2_summary.md)
- Stage 2 分析：[evaluation/reliability_v2/analysis/track_a_stage2_v1_analysis.json](evaluation/reliability_v2/analysis/track_a_stage2_v1_analysis.json)
- Stage 2 基线对比：[evaluation/reliability_v2/analysis/track_a_stage2_baseline_comparison_v1.json](evaluation/reliability_v2/analysis/track_a_stage2_baseline_comparison_v1.json)
- 中文主图：[paper/reliability_v2/figures/](paper/reliability_v2/figures/)
- 协议与实验计划：[evaluation/reliability_v2/protocol_v2.md](evaluation/reliability_v2/protocol_v2.md)、[evaluation/reliability_v2/experiment_plan_v2.json](evaluation/reliability_v2/experiment_plan_v2.json)
- 实时探针（探索性，不入主表）：[evaluation/reliability_v2/live_probe/live_capture_live_summary.md](evaluation/reliability_v2/live_probe/live_capture_live_summary.md)

## 结果边界

- Track A 是回溯性、条件构造、非专家盲审的探索性基准，不是前瞻性 T0 研究。
- Stage 1（20 事件）保留为历史机制对照与消融参考；Stage 2（50 事件）为当前主结果。
- Direct RAG 与 AVeriTeC-style 均为单次 LLM 调用适配，不是官方系统复现。
- 确定性后处理规则是系统贡献的一部分，论文中已明确区分其与 LLM 输出。