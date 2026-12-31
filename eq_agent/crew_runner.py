"""Crew 入口与确定性 pipeline 的统一封装。"""

from __future__ import annotations

from typing import Any

from eq_agent.crew_builder import build_crew
from eq_agent.pipeline import run_eq_pipeline


def run_eq_briefing(
    *,
    autonomous: bool = False,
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
    wiki_use_llm_notes: bool = True,
    gem_auto_fetch: bool = False,
    gem_country: str = "",
    raw_markdown: bool = False,
    verbose: bool | None = None,
) -> tuple[str, dict[str, Any] | None]:
    """
    生成 EQ-Agent 简报。

    - autonomous=False（默认）：走 run_eq_pipeline，与 run_sop.py 完全一致。
    - autonomous=True：CrewAI 自主调工具（tri 须传 pager_tool_json，见 crew_tools）。
    """
    if autonomous:
        crew = build_crew(
            scenario_text=scenario_text,
            location=location,
            magnitude=magnitude,
            lat=lat,
            lon=lon,
            radius=radius,
            depth_km=depth_km,
            event_time=event_time,
            news_extra_terms=news_extra_terms,
            news_start_date=news_start_date,
            news_end_date=news_end_date,
            building_data_source=building_data_source,
            wiki_mode=wiki_mode,
            country_hint=country_hint,
            wiki_stub_for_tri=wiki_stub_for_tri,
            verbose=verbose,
        )
        result = str(crew.kickoff()).strip()
        return (result + "\n") if result else "", None

    md, raw = run_eq_pipeline(
        location=location,
        magnitude=magnitude,
        epicenter_lat=lat,
        epicenter_lon=lon,
        radius_km=radius,
        wiki_use_llm_notes=wiki_use_llm_notes,
        news_extra=news_extra_terms,
        news_start_date=news_start_date or None,
        news_end_date=news_end_date or None,
        building_source=building_data_source,
        wiki_summary_override=wiki_stub_for_tri,
        wiki_mode=wiki_mode,
        country_hint=country_hint,
        gem_auto_fetch=gem_auto_fetch,
        gem_country=gem_country or country_hint,
        depth_km=depth_km,
        event_time=event_time,
        raw_markdown=raw_markdown,
    )
    return md, raw
