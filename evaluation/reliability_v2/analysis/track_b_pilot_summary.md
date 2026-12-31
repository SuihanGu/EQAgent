# Track B pilot 结果摘要（探索性）

- 数据：50 条从事实核查/辟谣候选页抽取的无标签原始错误声明 × 3 重复 = 150 条；配对同事件官方基准可靠陈述 50 条 × 3 重复 = 150 条；共 300 条记录、50 个 pair、17 个 case。
- 条件文件：`conditions/track_b_pilot_conditions.jsonl`（SHA-256 `d5d900932a6c6344f8089449d4ebb6f4a29b530e03ccfca6217a9ebab101d2e1`）
- 运行：`runs/track_b_pilot_v1.json`（300/300 成功）
- 分析：`analysis/track_b_pilot_v1_analysis.json`、`analysis/tables/table8_track_b_pilot_v1.*`

## 主结果

| 指标 | 值 |
|---|---:|
| 不可靠 vs 可靠 AUROC | **0.696** |
| pair cluster bootstrap 95% CI | 0.654–0.743 |
| Precision | 0.833 |
| Recall | 0.467 |
| F1 | 0.598 |
| Specificity | 0.907 |
| Balanced accuracy | 0.687 |
| False alarm rate（可靠配对） | 0.093 |
| ECE | 0.196 |
| Brier | 0.246 |

- 不可靠声明预警率：46.7%（70/150）；主要冲突类型为物理冲突 46、证据不足 88、来源缺失 9、来源冲突 6、时间错位 1。
- 可靠官方配对误报率：9.3%（14/150）；其中 13 条误报冲突类型为物理冲突、1 条为来源冲突。
- 该结果显著弱于 Track A 控制注入（AUROC 0.874），说明真实世界声明抽取、事件上下文匹配和可靠配对仍有较强噪声；不能把 Track B 当作确证性结果。

## 局限

- 原始错误声明由 LLM 从事实核查页面标题/摘要抽取，可能混入背景事实、表述不完整或缺少原始社交帖文；不是人工逐条复核的原始帖子。
- 可靠配对使用现有官方基准摘要，不是独立检索的可靠新闻报道；这使可靠对可能与官方基准高度同源。
- 未做专家盲审，标签来自公开事实核查/官方辟谣来源。
- 仅 50 个 pair、17 个 case；pilot only，不能用于确证性结论。
