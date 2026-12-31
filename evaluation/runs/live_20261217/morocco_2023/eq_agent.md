# 地震灾情研判简报

**事件**：摩洛哥阿尔豪兹 M6.8，震中 (31.058, -8.3847)，深度 19.0 km，2023-09-09 06:11（北京时间）

## 历史对比

候选页面均未解析到可用表格（最后错误：ReadTimeout: HTTPSConnectionPool(host='en.wikipedia.org', port=443): Read timed out. (read timeout=8)）。

## 背景脆弱性（建筑/区域）

半径 100.0 km 内无建筑记录（已扫描 4 个数据文件，合计 142884 行）。

**研判说明**：震区不在本地 CSV 覆盖范围内；物理一致性将主要依据震级、深度、官方通报与实时报道，不强行使用建筑占比。

## 实时灾情研判

（已按事件相关度过滤：16 → 8 条）

1. **Magnitude 6.8 earthquake in Morocco kills more than 2,000 people, damages historic sites | PBS News**（相关度 9）
   In historic Marrakech, people could be seen on state TV clustering in the streets , afraid to go back inside buildings that might still be unstable. The city's famous Koutoubia Mosque, built in the 12
   来源：https://www.pbs.org/newshour/world/magnitude-6-8-earthquake-in-morocco-kills-more-than-1000-people-damages-historic-sites

2. **Morocco earthquake: More than 2,000 dead; Marrakech residents sleep outdoors**（相关度 9）
   # Morocco earthquake: More than 2,000 dead; Marrakech residents sleep outdoors The number of deaths from Friday night’s 6.8-magnitude earthquake has surpassed 2,000, with another 2,000 injured. Death
   来源：https://www.nbcnews.com/news/world/blog/morocco-earthquake-live-updates-rcna104254

3. **EERI Response to September 8, 2023 M6.8 Morocco Earthquake | Earthquake Engineering Research Institute**（相关度 9）
   # EERI Response to September 8, 2023 M6.8 Morocco Earthquake EERI’s Learning From Earthquakes (LFE) program is currently monitoring the impacts of the destructive M 6.8 earthquake that struck near Ouk
   来源：https://www.eeri.org/about-eeri/news/18451-eeri-response-to-september-8-2023-m6-8-morocco-earthquake

4. **A powerful earthquake in Morocco has killed more than 800 people, government says | Georgia Public Broadcasting**（相关度 8）
   # A powerful earthquake in Morocco has killed more than 800 people, government says ## Primary Content The head of a town near the earthquake's epicenter told Moroccan news site 2M that several homes
   来源：https://www.gpb.org/news/2023/09/09/powerful-earthquake-in-morocco-has-killed-more-800-people-government-says

5. **Where in Morocco did the 6.8 magnitude earthquake strike? | Earthquakes News | Al Jazeera**（相关度 5）
   # Where in Morocco did the 6.8 magnitude earthquake strike? Deadly earthquake’s epicentre was recorded in the High Atlas Mountains in an area not usually associated with temblors. Morocco The earthq
   来源：https://www.aljazeera.com/news/2023/9/9/where-in-morocco-did-the-earthquake-strike

6. **Morocco earthquake latest updates: At least 2,100 dead**（相关度 5）
   People in Morocco slept in the streets of Marrakech for a third straight night as soldiers and international aid teams in trucks and helicopters began to fan into remote mountain towns hit hardest by
   来源：https://www.cnbc.com/2023/09/11/morocco-earthquake-latest-updates.html

## 官方基准（USGS/PAGER）

USGS/PAGER（官方快速评估）摘录：M 6.8 - Al Haouz, Morocco（M6.8，2023-09-08T22:11:01Z）
- PAGER 警报等级（alertlevel）：red
说明：PAGER 为快速估计，可能随模型与数据更新而变化；适合作为新闻叙事与背景约束的官方基准之一。

## 三方对齐与置信度

- **物理一致性**：无法基于本地建筑库校验（无覆盖）；结合震级与报道，暂无明显物理矛盾
- **历史一致性**：无法对齐（缺少国家/区域维基锚点）
- **官方一致性**：一致
- **冲突/预警**：无
- **实时报道可信度**：70 / 100
- **综合置信度**：**80 / 100**

**理由**：根据实时报道，地震造成了大量人员伤亡和建筑破坏，与建筑库中无建筑记录的情况存在矛盾。虽然历史震例参数无法获取，但根据实时报道的灾情描述，死亡人数和破坏程度与历史震例的数量级不一致。USGS/PAGER 官方快速评估提供了震级信息，与实时报道的震级一致。因此，尽管存在一些矛盾，但整体上对实时报道的可信度给予一定程度的认可。

*系统校正：historical_consistency: 按维基锚点语境重写；physical_consistency: 无建筑库覆盖时不判不相容*
