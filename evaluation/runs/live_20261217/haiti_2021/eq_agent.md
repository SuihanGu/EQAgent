# 地震灾情研判简报

**事件**：海地 M7.2，震中 (18.4335, -73.4822)，深度 10.0 km，2021-08-14 20:29（北京时间）

## 历史对比

候选页面均未解析到可用表格（最后错误：ReadTimeout: HTTPSConnectionPool(host='en.wikipedia.org', port=443): Read timed out. (read timeout=8)）。

## 背景脆弱性（建筑/区域）

半径 100.0 km 内无建筑记录（已扫描 4 个数据文件，合计 142884 行）。

**研判说明**：震区不在本地 CSV 覆盖范围内；物理一致性将主要依据震级、深度、官方通报与实时报道，不强行使用建筑占比。

## 实时灾情研判

（已按事件相关度过滤：16 → 8 条）

1. **2021 Haiti earthquake**（相关度 14）
   # 2021 Haiti earthquake 7.2-magnitude earthquake in Tiburon Peninsula, Haiti - UTC time: 2021-08-14 12:29:08 - ISC event: 620986707 - USGS-ANSS: ComCat - Local date: 14 August 2021 - Local time: 08:29
   来源：https://en.wikipedia.org/wiki/2021_Haiti_earthquake

2. **Haiti Was Hit By Another Major Earthquake. Why Does This Keep Happening? : NPR**（相关度 13）
   # Why Earthquakes In Haiti Are So Catastrophic It happened again. Over the weekend, Haiti was hit by a magnitude 7.2 earthquake that crumbled homes and buildings and killed more than 1,200 people. R
   来源：https://www.npr.org/2021/08/16/1027990749/haiti-earthquake-why-deadly-explainer

3. **Launching a rapid, integrated, post-earthquake response to support health recovery in Haiti**（相关度 9）
   BACK On 14 August 2021, a 7.2 magnitude earthquake struck the southern peninsula of Haiti, killing over 2000 people and injuring more than 12 000. In all, 600 000 people required immediate humanitari
   来源：https://www.who.int/about/accountability/results/who-results-report-2020-mtr/country-story/2021/Haiti

4. **2010年ハイチ地震（M7.0），2021年ハイチ地震（M7.2）は長大断層の破壊進展過程を示しているのか． - Temblor.net**（相关度 9）
   # 2010年ハイチ地震（M7.0），2021年ハイチ地震（M7.2）は長大断層の破壊進展過程を示しているのか． 2010年１月12日M7.0の地震がハイチの首都ポルトープランス郊外のレオガン市を直撃した．この地震によって30万人以上が死亡し，ハイチ政府によると数十万人が家を失った．当初，カリビアンプレートとゴナーブマイクロプレートを境するエンリキロープランテインガーデン断層（Enriquillo
   来源：https://temblor.net/earthquake-insights/2010%E5%B9%B4%E3%83%8F%E3%82%A4%E3%83%81%E5%9C%B0%E9%9C%87%EF%BC%88m7-0%EF%BC%89%EF%BC%8C2021%E5%B9%B4%E3%83%8F%E3%82%A4%E3%83%81%E5%9C%B0%E9%9C%87%EF%BC%88m7-2%EF%BC%89%E3%81%AF%E9%95%B7%E5%A4%A7-13143

5. **14 August 2021 M7.2 Haiti Earthquake. Preliminary Satellite-Based Comprehensive Damage Assessment Report - Humanitarian Data Exchange**（相关度 9）
   Log in Search Clear View all results Home/United Nations Satellite Centre (UNOSAT)/14 August 2021 M7.2 Haiti Earthquake. Preliminary Satellite-Based Comprehensive Damage Assessment Report Archived
   来源：https://data.humdata.org/dataset/14-august-2021-m7-2-haiti-earthquake-preliminary-satellite-based-comprehensive-damage-asse

6. **EERI Response to M7.2 Earthquake in Nippes, Haiti | Earthquake Engineering Research Institute**（相关度 9）
   # EERI Response to M7.2 Earthquake in Nippes, Haiti On August 14, 2021, a M7.2 earthquake struck Nippes, Haiti. The EERI community extends its sympathy to the victims as rescue and relief work continu
   来源：https://www.eeri.org/about-eeri/news/9296-eeri-response-to-m7-2-earthquake-in-nippes-haiti

## 官方基准（USGS/PAGER）

USGS/PAGER（官方快速评估）摘录：M 7.2 - Nippes, Haiti（M7.2，2021-08-14T12:29:08Z）
- PAGER 警报等级（alertlevel）：red
说明：PAGER 为快速估计，可能随模型与数据更新而变化；适合作为新闻叙事与背景约束的官方基准之一。

## 三方对齐与置信度

- **物理一致性**：无法基于本地建筑库校验（无覆盖）；结合震级与报道，暂无明显物理矛盾
- **历史一致性**：无法对齐（缺少国家/区域维基锚点）
- **官方一致性**：一致
- **冲突/预警**：无
- **实时报道可信度**：50 / 100
- **综合置信度**：**70 / 100**

**理由**：建筑库显示半径100.0 km内无建筑记录，但实时报道中提到建筑被破坏，这表明可能存在建筑库数据缺失或建筑脆弱性未充分考虑的情况。历史事件与实时报道数量级不一致，可能因为历史事件记录可能不完全。官方快速评估提供的信息与实时报道的地震参数一致。实时报道的可信度中等，因为未提供详细的建筑结构信息，难以评估其与物理背景的一致性。对于整份三方对齐结论，有一定信心，但考虑到可能的数据缺失和破坏描述的夸大，信心度有所降低。

*系统校正：historical_consistency: 按维基锚点语境重写；physical_consistency: 无建筑库覆盖时不判不相容*
