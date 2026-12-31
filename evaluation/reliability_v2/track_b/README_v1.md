# Track B 真实世界留出集：采集状态 v1

- 状态：**candidate search only，未冻结，未执行评估**
- 检索工具：Tavily（`scripts/reliability_v2_track_b_search.py`）
- 全局查询：12 组查询，保留候选结果 113 条（`search_candidates_v1.json`）；其中标题/URL 含事实核查/辟谣/false/hoax/rumor 等标记的候选 54 条；按标题/URL/摘要全文过滤得到 108 条（`candidates_factcheck_v1.json`，仍为候选，未核验）。
- 逐事件查询：按 20 个基准事件检索，保留候选 137 条（`search_candidates_by_event_v1.json`）；两批去重后共有 234 个不同 URL。
- 逐事件候选中约 71 条与对应事件地点/年份和事实核查关键词匹配，但仍需剔除“事实核查报道本身”与“原始虚假声明”的差异，不能直接作为无标签泄漏的评估输入。
- 来源示例：AFP Fact Check、Snopes、Rappler、USA Today、FactCheckCenter、Full Fact 等

## 为什么还不能直接冻结为 50+50

1. 当前搜索结果中大量是“旧视频/图片被误配到新地震”的视觉误配，而不是“灾情规模/伤亡/建筑破坏”的虚假报道；与 Track B 需要的灾情声明配对不完全一致。
2. 每条虚假报道需要配 1–2 条同事件可靠报道；当前候选尚未逐条核对同一事件参数、发布时间与可靠配对来源。
3. 需要逐条保存 `source_url / 判定摘录 / 发布日期 / 抓取时间 / sha256`，并剔除无法核对原文的条目。
4. 按用户决定不做专家盲审；Track B 使用公开事实核查/官方辟谣来源标签，并需明确记录来源选择偏差。

## 下一步

- 扩展查询到具体事件 + “rumor / false / fact check / 辟谣 / 不实”；
- 对 54 条 fact-check-like 候选逐条核验原文与事件参数；
- 为每条虚假报道匹配同事件可靠报道（官方通报/权威媒体）；
- 只有完成来源核验和配对后才写入 `conditions/track_b_v1.jsonl` 并冻结 SHA-256。

## 已执行的 Track B pilot（v1）

- 抽取脚本：`scripts/reliability_v2_track_b_extract.py`；从 71 条事件相关候选中抽取 50 条去标签错误声明，配对 50 条同事件官方基准可靠陈述；已冻结到 `conditions/track_b_pilot_conditions.jsonl`。
- 运行：`runs/track_b_pilot_v1.json`（300 条记录，300/300 成功；repeats=3）。
- 结果摘要：`analysis/track_b_pilot_summary.md`。
- Pilot 结果为探索性（AUROC 0.696、recall 0.467、可靠误报 9.3%），存在声明抽取噪声与官方配对同源性；不应据此做确证性结论。
