"""CrewAI BaseTool 封装，便于在 Agent 中直接挂载。"""

from __future__ import annotations

import json

from crewai.tools import BaseTool

from eq_agent.building_context import get_local_building_data
from eq_agent.gem_buildings import get_gem_building_data
from eq_agent.osm_buildings import get_osm_building_data
from eq_agent.realtime_search import search_realtime_news
from eq_agent.tri_checker import run_tri_consistency_check
from eq_agent.usgs_pager import get_usgs_pager_summary
from eq_agent.pipeline import pager_meta_from_tool_output
from eq_agent.wiki_impact import get_wiki_history_impact
from eq_agent.wiki_impact_global import get_wiki_history_impact_global


class WikiHistoryImpactTool(BaseTool):
    name: str = "get_wiki_history_impact"
    description: str = (
        "查询英文维基「List of earthquakes in China」中与给定省份/地区及震级（±0.5）"
        "相近的历史条目，提取死亡与破坏文字，并可选生成 Notes 语义要点。"
    )

    def _run(self, location: str, magnitude: float) -> str:
        out = get_wiki_history_impact(location.strip(), float(magnitude))
        return json.dumps(out, ensure_ascii=False)


class GlobalWikiHistoryImpactTool(BaseTool):
    name: str = "get_wiki_history_impact_global"
    description: str = (
        "查询英文维基的「全球/国家地震列表」页面（例如 List of earthquakes in Japan / ...），"
        "自动定位候选页面并解析表格，筛选与给定震级（±0.5）相近的历史条目，提取死亡与破坏字段，"
        "并可选生成 Notes 语义要点。适用于海外事件；country_hint 可选。"
    )

    def _run(self, location: str, magnitude: float, country_hint: str = "") -> str:
        out = get_wiki_history_impact_global(
            location.strip(),
            float(magnitude),
            country_hint=(country_hint or "").strip(),
        )
        return json.dumps(out, ensure_ascii=False)


class LocalBuildingContextTool(BaseTool):
    name: str = "get_local_building_data"
    description: str = (
        "读取四类独立建筑库 CSV（城居/城非居/农居/农村公建）；"
        "列为 建筑物纬度、建筑物经度、结构类型（兼容 lat/lon/structure_type）。"
        "统计震中半径内结构类型总体与各分库占比。"
    )

    def _run(self, epicenter_lat: float, epicenter_lon: float, radius_km: float = 15.0) -> str:
        out = get_local_building_data(
            epicenter_lat=float(epicenter_lat),
            epicenter_lon=float(epicenter_lon),
            radius_km=float(radius_km),
        )
        return json.dumps(out, ensure_ascii=False)


class GemBuildingContextTool(BaseTool):
    name: str = "get_gem_building_data"
    description: str = (
        "读取 GEM 建筑暴露/结构 CSV（环境变量 EQ_BUILDINGS_GEM_CSV 或 data/buildings_gem.csv），"
        "列兼容 建筑物纬度/建筑物经度/结构类型 或 lat/lon/structure_type，亦兼容 GEM 原始 TAXONOMY/LATITUDE/LONGITUDE；"
        "支持 GEM 原始 BUILDINGS 列做加权占比；"
        "统计震中半径内结构类型占比。适用于海外，优先级建议高于 OSM。"
    )

    def _run(self, epicenter_lat: float, epicenter_lon: float, radius_km: float = 15.0) -> str:
        out = get_gem_building_data(
            epicenter_lat=float(epicenter_lat),
            epicenter_lon=float(epicenter_lon),
            radius_km=float(radius_km),
        )
        return json.dumps(out, ensure_ascii=False)


class OsmBuildingContextTool(BaseTool):
    name: str = "get_osm_building_data"
    description: str = (
        "从 OpenStreetMap（Overpass API）获取震中给定半径内的建筑 way/relation，"
        "按 building=*、building:material 等标签统计占比，生成中文脆弱性背景摘要。"
        "适用于美国等地区无项目内 CSV 建筑库时；环境变量 EQ_OVERPASS_URL 可指定镜像。"
    )

    def _run(self, epicenter_lat: float, epicenter_lon: float, radius_km: float = 15.0) -> str:
        out = get_osm_building_data(
            epicenter_lat=float(epicenter_lat),
            epicenter_lon=float(epicenter_lon),
            radius_km=float(radius_km),
        )
        return json.dumps(out, ensure_ascii=False)


class RealtimeNewsTool(BaseTool):
    name: str = "search_realtime_news"
    description: str = (
        "使用 Tavily 检索地震相关报道。**既往事件**须在 extra_terms 中写明日期（如 "
        "\"2023年10月23日 南澳 汕头\"），否则默认按「最新」即时新闻检索，历史震例易无结果。"
        "可选 start_date、end_date（YYYY-MM-DD）缩小时间窗。"
    )

    def _run(
        self,
        location: str,
        magnitude: float,
        extra_terms: str = "",
        start_date: str = "",
        end_date: str = "",
    ) -> str:
        sd = start_date.strip() or None
        ed = end_date.strip() or None
        out = search_realtime_news(
            location=location.strip(),
            magnitude=float(magnitude),
            extra_terms=extra_terms,
            start_date=sd,
            end_date=ed,
        )
        return json.dumps(out, ensure_ascii=False)


class UsgsPagerTool(BaseTool):
    name: str = "get_usgs_pager_summary"
    description: str = (
        "从 USGS Event API 自动匹配地震事件，并抓取官方 PAGER 快速评估摘要（若该事件提供）。"
        "用于把新闻叙事与官方快速估计做基准对比。回溯事件建议传入 start_time_utc/end_time_utc（UTC ISO8601），"
        "例如 2023-02-06T00:00:00Z。"
    )

    def _run(
        self,
        epicenter_lat: float,
        epicenter_lon: float,
        start_time_utc: str = "",
        end_time_utc: str = "",
        min_magnitude: float | None = None,
        max_radius_km: float = 150.0,
    ) -> str:
        out = get_usgs_pager_summary(
            epicenter_lat=float(epicenter_lat),
            epicenter_lon=float(epicenter_lon),
            start_time_utc=start_time_utc.strip() or None,
            end_time_utc=end_time_utc.strip() or None,
            min_magnitude=float(min_magnitude) if min_magnitude is not None else None,
            max_radius_km=float(max_radius_km),
        )
        return json.dumps(out, ensure_ascii=False)


class TriConsistencyTool(BaseTool):
    name: str = "run_tri_consistency_check"
    description: str = (
        "汇总维基、建筑库、新闻、USGS/PAGER，输出物理/历史/官方一致性与 0–100 置信度。"
        "必填：wiki_summary、building_summary、news_summary；pager_summary 为 PAGER 的 text 字段。"
        "强烈建议同时传入 pager_tool_json（get_usgs_pager_summary 的完整 JSON 字符串），"
        "以便结构化读取 has_pager 与 alertlevel。不得合并多步内容进单一参数。"
    )

    def _run(
        self,
        wiki_summary: str,
        building_summary: str = "",
        news_summary: str = "",
        pager_summary: str = "",
        pager_tool_json: str = "",
    ) -> str:
        pager_meta = None
        raw_json = (pager_tool_json or "").strip()
        if raw_json:
            try:
                data = json.loads(raw_json)
                if isinstance(data, dict):
                    pager_meta = pager_meta_from_tool_output(data)
            except json.JSONDecodeError:
                pass
        out = run_tri_consistency_check(
            wiki_summary=wiki_summary,
            building_summary=building_summary,
            news_summary=news_summary or "（无实时新闻摘要）",
            pager_summary=pager_summary.strip(),
            pager_meta=pager_meta,
        )
        return json.dumps(out, ensure_ascii=False)


def default_eq_tools() -> list[BaseTool]:
    return [
        WikiHistoryImpactTool(),
        GlobalWikiHistoryImpactTool(),
        LocalBuildingContextTool(),
        GemBuildingContextTool(),
        RealtimeNewsTool(),
        UsgsPagerTool(),
        TriConsistencyTool(),
    ]


def osm_us_tools() -> list[BaseTool]:
    """美国等地：OSM 建筑 + 新闻 + 三方对齐（不含中国维基表）。"""
    return [
        OsmBuildingContextTool(),
        RealtimeNewsTool(),
        UsgsPagerTool(),
        TriConsistencyTool(),
    ]
