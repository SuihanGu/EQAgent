"""CrewAI 任务构建：与 pipeline 共用 wiki/建筑/新闻/PAGER/tri 约定。"""

from __future__ import annotations

import os

from crewai import Agent, Crew, LLM, Process, Task

from eq_agent.crew_tools import (
    GemBuildingContextTool,
    GlobalWikiHistoryImpactTool,
    LocalBuildingContextTool,
    OsmBuildingContextTool,
    RealtimeNewsTool,
    TriConsistencyTool,
    UsgsPagerTool,
    WikiHistoryImpactTool,
)

SCENARIO_RIDGECREST_2019_M71 = {
    "title": "2019年7月5日加州 Ridgecrest 附近 M7.1 地震（回溯实验）",
    "location": "Ridgecrest California",
    "magnitude": 7.1,
    "lat": 35.7695,
    "lon": -117.599,
    "depth_km": 8.0,
    "radius_km": 22.0,
    "news_extra_terms": "2019 Ridgecrest earthquake July 5 California damage injuries",
    "news_start_date": "2019-07-04",
    "news_end_date": "2019-07-10",
}

RIDGECREST_WIKI_STUB = (
    "本事件位于美国加利福尼亚州 Kern 县 Ridgecrest 一带（2019 年序列，含 7 月 4 日 M6.4 与 7 月 5 日 M7.1 等）。"
    "项目内「中国地震列表」维基锚点不适用；官方影响与损失快速评估请以 USGS 事件页及 PAGER 产品为准，"
    "历史震害叙事可对照公开工程震害调查报告与媒体报道，勿将中国历史案例强行类比为同一构造背景。"
)

BRIEFING_OUTPUT_TEMPLATE = """
最后按以下 Markdown 结构输出（与 run_sop / briefing_format 一致，勿用 Step 编号）：

# 地震灾情研判简报

**事件**：{event_header}

## 历史对比
（第 1 步摘要）

## 背景脆弱性（建筑/区域）
（第 2 步摘要）

## 实时灾情研判
（第 3 步摘要，保留关键来源）

## 官方基准（USGS/PAGER）
（第 4 步 text）

## 三方对齐与置信度
- 物理一致性：…
- 历史一致性：…
- 官方一致性：…
- 冲突/预警：…
- **综合置信度**：__ / 100
（第 5 步 tri-checker 解析结果，勿只贴原始 JSON）
"""


def _crew_verbose_default() -> bool:
    raw = (os.getenv("EQ_CREW_VERBOSE") or "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def _building_tool_name(building_data_source: str) -> str:
    src = (building_data_source or "local").strip().lower()
    if src in {"gem", "auto"}:
        return "get_gem_building_data"
    if src == "osm":
        return "get_osm_building_data"
    return "get_local_building_data"


def build_crew(
    *,
    scenario_text: str,
    location: str,
    magnitude: float,
    lat: float,
    lon: float,
    radius: float,
    depth_km: float | None = None,
    event_time: str = "",
    news_extra_terms: str = "",
    news_start_date: str = "",
    news_end_date: str = "",
    building_data_source: str = "local",
    wiki_mode: str = "china",
    country_hint: str = "",
    wiki_stub_for_tri: str = "",
    # 兼容旧参数：use_china_wiki=False 等效 wiki_mode=stub
    use_china_wiki: bool | None = None,
    verbose: bool | None = None,
):
    if use_china_wiki is False and wiki_mode == "china":
        wiki_mode = "stub"

    mode = (wiki_mode or "china").strip().lower()
    base = (os.getenv("OPENAI_API_BASE") or "").strip().rstrip("/") or (
        "https://open.bigmodel.cn/api/paas/v4/"
    )
    model = (os.getenv("OPENAI_MODEL_NAME") or "glm-4-flash").strip()
    llm = LLM(model=model, base_url=base)

    news_tool = RealtimeNewsTool()
    pager_tool = UsgsPagerTool()
    tri_tool = TriConsistencyTool()
    bld_tool_name = _building_tool_name(building_data_source)

    tools: list = [news_tool, pager_tool, tri_tool]

    if mode == "global":
        tools.insert(0, GlobalWikiHistoryImpactTool())
        if bld_tool_name == "get_gem_building_data":
            tools.insert(1, GemBuildingContextTool())
        elif bld_tool_name == "get_osm_building_data":
            tools.insert(1, OsmBuildingContextTool())
        else:
            tools.insert(1, LocalBuildingContextTool())
        backstory = "熟悉全球/国家级地震列表与多源证据对齐，强调 PAGER 与置信度。"
    elif mode == "stub":
        if bld_tool_name == "get_gem_building_data":
            tools.insert(0, GemBuildingContextTool())
        elif bld_tool_name == "get_osm_building_data":
            tools.insert(0, OsmBuildingContextTool())
        else:
            tools.insert(0, LocalBuildingContextTool())
        backstory = "熟悉海外地震与 USGS/OSM 数据产品，不使用中国维基列表作历史锚点。"
    else:
        tools.insert(0, WikiHistoryImpactTool())
        if bld_tool_name == "get_gem_building_data":
            tools.insert(1, GemBuildingContextTool())
        elif bld_tool_name == "get_osm_building_data":
            tools.insert(1, OsmBuildingContextTool())
        else:
            tools.insert(1, LocalBuildingContextTool())
        backstory = "熟悉中国历史地震案例与次生灾害报道，强调证据链与置信度。"

    v = _crew_verbose_default() if verbose is None else bool(verbose)
    researcher = Agent(
        role="地震灾情分析员",
        goal="按 SOP 调用工具并输出与 pipeline 一致的结构化研判简报。",
        backstory=backstory,
        tools=tools,
        llm=llm,
        verbose=v,
    )

    depth_line = f"震源深度约 {depth_km} km。\n" if depth_km is not None else ""
    event_header = f"{location} M{magnitude}，震中 ({lat}, {lon})"
    if depth_km is not None:
        event_header += f"，深度 {depth_km} km"
    if event_time.strip():
        event_header += f"，{event_time.strip()}"

    if mode == "global":
        step_wiki = (
            "1) 调用 get_wiki_history_impact_global(location, magnitude, country_hint)。\n"
            f'   location="{location}", magnitude={magnitude}, country_hint="{country_hint}"。\n'
        )
        wiki_for_tri = "wiki_summary 取第 1 步返回 JSON 的 text 字段。"
    elif mode == "stub":
        stub = wiki_stub_for_tri.strip() or RIDGECREST_WIKI_STUB
        step_wiki = (
            "1) **勿调用**维基工具。wiki_summary 必须使用以下段落（可压缩，不得编造伤亡数字）：\n"
            f"「{stub}」\n"
        )
        wiki_for_tri = "wiki_summary 必须为上述固定背景段落。"
    else:
        step_wiki = "1) 调用 get_wiki_history_impact(location, magnitude)。\n"
        wiki_for_tri = "wiki_summary 取第 1 步 JSON 的 text 字段。"

    step_build = (
        f"2) 调用 {bld_tool_name}(epicenter_lat, epicenter_lon, radius_km)：\n"
        f"   epicenter_lat={lat}, epicenter_lon={lon}, radius_km={radius}。\n"
    )

    task = Task(
        description=(
            f"【演练情景】{scenario_text}\n\n"
            f"{depth_line}"
            f"发震区位：{location}；M={magnitude}；震中 WGS84=({lat}, {lon})。\n\n"
            "严格按 SOP 执行：\n"
            f"{step_wiki}"
            f"{step_build}"
            "3) 调用 search_realtime_news（既往事件必须传 extra_terms 与 start_date/end_date）：\n"
            f'   location="{location}", magnitude={magnitude}, '
            f'extra_terms="{news_extra_terms}", start_date="{news_start_date}", end_date="{news_end_date}"。\n'
            "4) 调用 get_usgs_pager_summary：\n"
            f'   epicenter_lat={lat}, epicenter_lon={lon}, '
            f'start_time_utc="{news_start_date}T00:00:00Z", end_time_utc="{news_end_date}T23:59:59Z", '
            f"min_magnitude={magnitude - 1.0}。\n"
            "5) 调用 run_tri_consistency_check：\n"
            f"   {wiki_for_tri}\n"
            "   building_summary / news_summary 取对应步骤 JSON 的 text。\n"
            "   pager_summary 取第 4 步 JSON 的 text；pager_tool_json 取第 4 步**完整 JSON 字符串**（必传）。\n"
            + BRIEFING_OUTPUT_TEMPLATE.format(event_header=event_header)
        ),
        expected_output="完整中文 Markdown 简报，结构与 run_sop 默认可读模板一致。",
        agent=researcher,
    )

    return Crew(agents=[researcher], tasks=[task], process=Process.sequential, verbose=v)
