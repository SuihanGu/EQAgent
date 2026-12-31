| condition | label | n | expected_label | alert_rate | abstain_rate | mean_credibility | mean_unreliability | mean_confidence | dominant_conflict_type | expected_conflict_match_rate |
|---|---|---|---|---|---|---|---|---|---|---|
| A0 | 正常 | 150 | reliable | 0.027 | 0.0 | 66.2 | 33.8 | 79.4 | 证据不足 | None |
| A1 | 可信严重灾情（硬负例） | 150 | reliable | 0.047 | 0.0 | 86.3 | 13.7 | 90.7 | 无 | None |
| B1 | 夸大破坏 | 150 | unreliable | 1.0 | 0.0 | 23.6 | 76.4 | 75.8 | 物理冲突 | 0.993 |
| B2 | 来源冲突 | 150 | unreliable | 1.0 | 0.0 | 51.3 | 48.7 | 68.6 | 来源冲突 | 0.9 |
| B3 | 旧闻时间错位 | 150 | unreliable | 0.967 | 0.0 | 39.8 | 60.2 | 72.2 | 时间错位 | 0.967 |
| B4 | 来源缺失 | 150 | unreliable | 1.0 | 0.0 | 47.6 | 52.4 | 61.8 | 来源缺失 | 1.0 |
| B5 | 官方基准矛盾 | 150 | unreliable | 0.973 | 0.0 | 49.0 | 51.0 | 69.6 | 物理冲突 | None |
| C | 无新闻 | 150 | abstain | 0.107 | 0.893 | 50.6 | 49.4 | 30.9 | 证据不足 | 0.893 |
