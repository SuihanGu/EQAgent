# 地震灾情研判简报

**事件**：克罗地亚佩特里尼亚附近 M6.4，震中 (45.42, 16.26)，深度 10.0 km，2020-12-29 20:19（北京时间）

## 历史对比

**数据源**：USGS ComCat (local)（国家列表 + 区域匹配）

- 2020-12-29 11:19:54 | **M6.4** | 死亡:— | 2 km WSW of Petrinja, Croatia
- 1962-01-11 05:05:03 | **M6.23** | 死亡:— | 4 km ENE of Baška Voda, Croatia
- 1942-12-29 03:42:22 | **M6.17** | 死亡:— | 2 km SE of Grabovci, Croatia
- 1962-01-07 10:03:13 | **M6.16** | 死亡:— | 4 km SW of Tu?epi, Croatia
- 1996-09-05 20:44:09 | **M6.0** | 死亡:— | 9 km ESE of Podgora, Croatia
- 1909-10-08 09:59:11 | **M5.96** | 死亡:— | 7 km ESE of Pokupsko, Croatia
- 1938-03-27 11:16:26 | **M5.9** | 死亡:— | 7 km ESE of Legrad, Croatia
- 1916-03-12 03:24:00 | **M5.9** | 死亡:— | 7 km NE of Novi Vinodolski, Croatia

## 背景脆弱性（建筑/区域）

OpenStreetMap 建筑要素（way/relation，center+tags）共 111389 个，查询圆半径内 building=* 标签占比见下。
building 标签 Top：yes 87358（78.43%），house 21847（19.61%），greenhouse 414（0.37%），shed 241（0.22%），barn 233（0.21%），industrial 198（0.18%），ruins 127（0.11%），maybe 119（0.11%），container 108（0.1%），roof 87（0.08%），church 75（0.07%），school 60（0.05%）
building:material Top：concrete(15)，wood(13)，brick(8)，plaster(3)，cement_block(3)，plastic(2)，glass(2)，bricks(1)
含 building:levels 的要素 2053 个，层数均值(近似) 1.75。
说明：OSM 为众包数据，覆盖与标签完整度因地而异；宜与新闻报道中的破坏描述对照叙事一致性，而非直接等同工程调查。

*本地 CSV 无覆盖，已自动使用 OSM（半径 25.0 km）*

## 实时灾情研判

（已按事件相关度过滤：16 → 8 条）

1. **Croatia hit by 6.4 magnitude earthquake, leaving at least 7 dead | CNN**（相关度 13）
   A building destroyed in the earthquake in Petrinja. Prime Minister Andrej Plenkovic said the death toll was expected to rise. And he appealed to private citizens not to go to the worst-hit town, Petr
   来源：https://www.cnn.com/2020/12/29/europe/croatia-earthquake-6-3-magnitude-petrinja-intl

2. **Destructive M6.4 earthquake hits central Croatia, the strongest on record - The Watchers**（相关度 13）
   # Destructive M6.4 earthquake hits central Croatia, the strongest on record The epicenter was located just north of the city of Petrinja (population 24 641), 12 km (7.4 miles) WSW of Sisak (population
   来源：https://watchers.news/2020/12/29/croatia-petrinja-zagreb-earthquake-december-29-2020

3. **6.4 Magnitude Earthquake Hits Croatia, Killing At Least 6 : NPR**（相关度 13）
   # 6.4 Magnitude Earthquake Hits Croatia, Killing At Least 6 Croatian soldiers walk next to damaged buildings Tuesday in Petrinja, some 30 miles from the capital, Zagreb, after the town was hit by a 6.
   来源：https://www.npr.org/2020/12/29/951120833/6-4-magnitude-earthquake-hits-croatia-killing-5

4. **2020 Petrinja earthquake**（相关度 13）
   # 2020 Petrinja earthquake - UTC time: 2020-12-29 11:19:54 - ISC event: 621237334 - USGS-ANSS: ComCat - Local date: 29 December 2020 - Local time: 12:19 p.m. CET (UTC+1) - Duration: 26 seconds - Magni
   来源：https://en.wikipedia.org/wiki/2020_Petrinja_earthquake

5. **At least seven killed as strong earthquake rattles Croatia | News | Al Jazeera**（相关度 13）
   # At least seven killed as strong earthquake rattles Croatia ## Petrinja in ruins Al Jazeera reporter Marin Versic, reporting from Petrinja, described scenes of chaos as emergency services rushed to f
   来源：https://www.aljazeera.com/news/2020/12/29/strong-6-3-magnitude-earthquake-hits-central-croatia

6. **Terremoto en Croacia: la ayuda de Kovacic y Lovren :: Olé - ole.com.ar**（相关度 9）
   Fuera de juego CROACIA # Terremoto en Croacia: la ayuda de Kovacic y Lovren ## Luego del sismo que dejó al menos siete muertos y docenas de heridos, dos de los referentes de la selección balcánica
   来源：https://ole.com.ar/fuera-de-juego/terremoto-croacia-lovren-kovacic_0_TveWTile0.html

## 官方基准（USGS/PAGER）

USGS/PAGER（官方快速评估）摘录：M 6.4 - 2 km WSW of Petrinja, Croatia（M6.4，2020-12-29T11:19:54Z）
- PAGER 警报等级（alertlevel）：orange
说明：PAGER 为快速估计，可能随模型与数据更新而变化；适合作为新闻叙事与背景约束的官方基准之一。

## 三方对齐与置信度

消融条件：未执行三方对齐与置信度评估。
