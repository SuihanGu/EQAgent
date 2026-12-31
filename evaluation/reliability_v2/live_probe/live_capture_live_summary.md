# 严格实时抓取实验（自 2026-12-30 13:08 起，3 个事件）

## 运行与修复

- 2026-12-30 13:08 启动严格实时 watcher：`--lookback-hours 0 --poll-seconds 300 --max-events 3`。
- 运行约 20 小时后发现：由于 `lookback-hours=0` 每轮把 cutoff 设为当前时刻，轮询间隔内发生的事件会被排除，导致日志只有 `waiting`、未捕获事件。
- 已在脚本中新增 `--since-start`：固定以 watcher 启动时刻为 cutoff，后续轮询可捕获启动后发生的所有事件。
- 使用原始启动时刻对应的 20.5h 窗口回补并判别启动后发生的 3 个 M>5 事件，结果写入 `live_capture_live.json`；状态 `state_live.json`。

## 事件结果

| USGS ID | 震级 | 地点（北京时间） | 首选报道 | 判别 | 预警 | 弃权 | 冲突类型 |
|---|---:|---|---|---|---|---|---|
| us7000u9f6 | 5.4 | 62 km NNE of Hihifo, Tonga（12-31 04:25） | volcanodiscovery.com | 可靠 | 否 | 否 | 证据不足 |
| us7000u9ey | 5.1 | South Indian Ocean（12-31 03:56） | volcanodiscovery.com | 可靠 | 否 | 否 | 证据不足 |
| us7000u9d2 | 6.0 | 50 km WNW of San Antonio de los Cobres, Argentina（12-30 21:08） | quakemate.app | 可靠 | 否 | 否 | 证据不足 |

三个事件均未触发预警，均输出“证据不足”冲突类型。

## 备注

- 这 3 个事件均为启动后实际发生（USGS reviewed）的事件，满足“捕捉 M>5、处理 3 个即结束”。
- 首选来源中 volcanodiscovery / quakemate 更接近地震信息页而非传统新闻媒体，说明实时检索在偏远/海域事件上仍以地震聚合信息为主；后续可把这类来源单独标记为“信息页/非新闻媒体”。
- 该实验是严格时间窗的操作性演示，不用于计算 AUROC/FPR。
