"""EQ-Agent 确定性研判流水线（SOP / Crew 共用）。

Wiki → 建筑 → Tavily 新闻 → USGS/PAGER → tri-checker → briefing_format。
国内地震自动走专用路由（历史库、新闻、官方基准、建筑回退）。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from eq_agent.building_context import get_local_building_data
from eq_agent.gem_buildings import get_gem_building_data
from eq_agent.osm_buildings import get_osm_building_data
from eq_agent.wiki_impact import get_wiki_history_impact
from eq_agent.wiki_impact_global import get_wiki_history_impact_global
from eq_agent.realtime_search import search_realtime_news
from eq_agent.tri_checker import run_tri_consistency_check
from eq_agent.physical_constraint import estimate_physical_constraint
from eq_agent.briefing_format import format_sop_briefing
from eq_agent.gem_fetch import fetch_gem_country_csv
from eq_agent.usgs_pager import get_usgs_pager_summary
from eq_agent.cenc_baseline import build_china_official_baseline
from eq_agent.region_context import (
    RegionProfile,
    build_china_news_extra,
    is_domestic_china,
    parse_event_date_window,
)

RIDGECREST_WIKI_STUB = (
    "本事件位于美国加利福尼亚州 Ridgecrest 一带（2019 年序列，含 M6.4 与 M7.1）。"
    "项目内「中国地震列表」维基锚点不适用；官方影响评估请以 USGS 事件页及 PAGER 为准。"
)


def pager_meta_from_tool_output(pager: dict[str, Any]) -> dict[str, Any]:
    """从 get_usgs_pager_summary 返回 dict 构造 tri-checker 所需的 pager_meta。"""
    return {
        "ok": pager.get("ok"),
        "has_pager": pager.get("has_pager"),
        "pager": pager.get("pager") or {},
        "event": pager.get("event") or {},
        "domestic_china": pager.get("domestic_china", False),
        "has_cenc_baseline": pager.get("has_cenc_baseline", False),
    }


def _resolve_building_data(
    *,
    src: str,
    epicenter_lat: float,
    epicenter_lon: float,
    radius_km: float,
    region: RegionProfile,
    raw: dict[str, Any],
    gem_auto_fetch: bool,
    gem_country: str,
    country_hint: str,
    gem_tag: str | None,
) -> dict[str, Any]:
    """按 building_source 获取建筑数据；国内 local 无覆盖时自动回退 OSM。"""
    gem_csv_path: str | None = None
    if src in {"gem", "auto"} and gem_auto_fetch:
        existing = (os.getenv("EQ_BUILDINGS_GEM_CSV") or "").strip()
        need_fetch = (not existing) or (not Path(existing).is_file())
        if need_fetch:
            ctry = (gem_country or country_hint or "").strip()
            if not ctry:
                raw["gem_prefetch"] = {
                    "ok": False,
                    "error": "GEM 自动拉取需要国家名：请设置 gem_country 或 country_hint",
                }
            else:
                tag = (gem_tag or os.getenv("EQ_GEM_TAG") or "").strip() or None
                pf = fetch_gem_country_csv(
                    country=ctry,
                    tag=tag,
                    epicenter_lat=float(epicenter_lat),
                    epicenter_lon=float(epicenter_lon),
                )
                raw["gem_prefetch"] = pf
                if pf.get("ok") and pf.get("extracted_csv"):
                    gem_csv_path = str(pf["extracted_csv"])
        else:
            gem_csv_path = existing

    def _pick_gem(csv_path: str | None = None) -> dict[str, Any]:
        g = get_gem_building_data(
            epicenter_lat=epicenter_lat,
            epicenter_lon=epicenter_lon,
            radius_km=radius_km,
            csv_path=csv_path,
        )
        g["selected_source"] = "gem"
        return g

    def _pick_osm(
        *,
        radius: float | None = None,
        http_timeout: int = 180,
        max_retries: int | None = None,
        exec_timeout_s: int | None = None,
    ) -> dict[str, Any]:
        o = get_osm_building_data(
            epicenter_lat=epicenter_lat,
            epicenter_lon=epicenter_lon,
            radius_km=radius if radius is not None else radius_km,
            timeout=http_timeout,
            max_retries=max_retries,
            exec_timeout_s=exec_timeout_s,
        )
        o["selected_source"] = "osm"
        return o

    def _pick_local() -> dict[str, Any]:
        loc = get_local_building_data(
            epicenter_lat=epicenter_lat,
            epicenter_lon=epicenter_lon,
            radius_km=radius_km,
        )
        loc["selected_source"] = "local"
        return loc

    if src == "auto":
        gem = _pick_gem(csv_path=gem_csv_path)
        if gem.get("ok") and int(gem.get("n") or 0) > 0:
            return gem
        osm = _pick_osm()
        osm["gem_fallback_error"] = gem.get("error", "")
        if int(gem.get("n") or 0) == 0 and gem.get("ok"):
            osm["auto_note"] = "GEM 半径内无命中，已回退 OSM"
        return osm
    if src == "gem":
        return _pick_gem(csv_path=gem_csv_path)
    if src == "osm":
        return _pick_osm()

    bld = _pick_local()
    if int(bld.get("n") or 0) == 0:
        # 本地 CSV 无覆盖时，国内/海外统一回退 OSM；可用 EQ_SKIP_OSM_FALLBACK 关闭。
        skip_osm = os.getenv(
            "EQ_SKIP_OSM_FALLBACK",
            os.getenv("EQ_CHINA_SKIP_OSM_FALLBACK", ""),
        ).strip().lower() in {
            "1",
            "true",
            "yes",
        }
        if skip_osm:
            bld["local_fallback_note"] = (
                "本地 CSV 无覆盖（已按配置跳过 OSM 回退）；不代表震区无建筑或低暴露。"
            )
            return bld
        osm_radius = min(float(radius_km), 25.0)
        fallback_timeout = int(os.getenv("EQ_OSM_FALLBACK_HTTP_TIMEOUT_S", "240").strip() or "240")
        fallback_exec = int(os.getenv("EQ_OSM_FALLBACK_EXEC_TIMEOUT_S", "60").strip() or "60")
        osm = _pick_osm(
            radius=osm_radius,
            http_timeout=max(30, fallback_timeout),
            max_retries=0,
            exec_timeout_s=max(25, fallback_exec),
        )
        if osm.get("ok"):
            osm["local_fallback_note"] = (
                f"本地 CSV 无覆盖，已自动使用 OSM（半径 {osm_radius} km）"
            )
            return osm
        bld["local_fallback_note"] = (
            "本地 CSV 无覆盖，OSM 查询未成功；不代表震区无建筑或低暴露。"
        )
        bld["selected_source"] = "local"
    return bld


def run_eq_pipeline(
    *,
    location: str,
    magnitude: float,
    epicenter_lat: float,
    epicenter_lon: float,
    radius_km: float,
    wiki_use_llm_notes: bool = True,
    news_extra: str = "",
    news_start_date: str | None = None,
    news_end_date: str | None = None,
    building_source: str = "local",
    wiki_summary_override: str = "",
    wiki_mode: str = "china",
    country_hint: str = "",
    gem_auto_fetch: bool = False,
    gem_tag: str | None = None,
    gem_country: str = "",
    depth_km: float | None = None,
    event_time: str = "",
    raw_markdown: bool = False,
    disabled_sources: set[str] | list[str] | str | None = None,
    use_tri_checker: bool = True,
) -> tuple[str, dict[str, Any]]:
    """执行五步流水线，返回 (Markdown 简报, 各步原始结果 dict)。

    disabled_sources / use_tri_checker 用于评测消融（leave-one-source-out 与
    no-alignment 对照），默认全部启用，不影响现有行为。
    """
    raw: dict[str, Any] = {}
    if isinstance(disabled_sources, str):
        disabled = {
            part.strip().lower()
            for part in disabled_sources.split(",")
            if part.strip()
        }
    else:
        disabled = {str(part).strip().lower() for part in (disabled_sources or []) if str(part).strip()}
    raw["ablation"] = {
        "disabled_sources": sorted(disabled),
        "use_tri_checker": bool(use_tri_checker),
    }

    region = is_domestic_china(
        epicenter_lat=epicenter_lat,
        epicenter_lon=epicenter_lon,
        location=location,
        wiki_mode=wiki_mode,
    )
    raw["region"] = region.to_dict()

    if "wiki" in disabled:
        wiki_block = "消融条件：未使用历史对比/维基证据源。"
        raw["wiki"] = {
            "ok": False,
            "disabled": True,
            "ablation": "wiki",
            "text": wiki_block,
            "error": "ablation_disabled",
        }
    elif (wiki_mode or "").strip().lower() == "stub":
        wiki_block = (wiki_summary_override or RIDGECREST_WIKI_STUB).strip()
        raw["wiki"] = {
            "ok": True,
            "skipped_china_wiki": True,
            "scope": "stub",
            "text": wiki_block,
            "rows": [],
        }
    else:
        mode = (wiki_mode or "china").strip().lower()
        if mode == "global":
            from eq_agent.catalog_history import get_catalog_history_impact
            wiki = get_catalog_history_impact(
                location,
                magnitude,
                country_hint=(country_hint or "").strip(),
                use_llm_notes=wiki_use_llm_notes,
            )
            if not (wiki.get("ok") and wiki.get("rows")):
                wiki = get_wiki_history_impact_global(
                    location,
                    magnitude,
                    country_hint=(country_hint or "").strip(),
                    use_llm_notes=wiki_use_llm_notes,
                )
        else:
            wiki = get_wiki_history_impact(
                location, magnitude, use_llm_notes=wiki_use_llm_notes
            )
        raw["wiki"] = wiki
        wiki_block = wiki.get("text") or str(wiki.get("error", "维基查询无输出"))

    if "building" in disabled:
        bld = {
            "ok": False,
            "disabled": True,
            "ablation": "building",
            "text": "消融条件：未使用建筑/脆弱性证据源。",
            "error": "ablation_disabled",
        }
    else:
        src = (building_source or "local").strip().lower()
        bld = _resolve_building_data(
            src=src,
            epicenter_lat=epicenter_lat,
            epicenter_lon=epicenter_lon,
            radius_km=radius_km,
            region=region,
            raw=raw,
            gem_auto_fetch=gem_auto_fetch,
            gem_country=gem_country,
            country_hint=country_hint,
            gem_tag=gem_tag,
        )
    raw["building"] = bld
    building_block = bld.get("text") or str(bld.get("error", "建筑数据无输出"))

    sd = (news_start_date or "").strip() or None
    ed = (news_end_date or "").strip() or None
    if "news" in disabled:
        news = {
            "ok": False,
            "disabled": True,
            "ablation": "news",
            "text": "消融条件：未使用实时新闻证据源。",
            "error": "ablation_disabled",
        }
    else:
        news_ex = (news_extra or "").strip()
        if region.is_domestic_china:
            if not news_ex:
                news_ex = build_china_news_extra(
                    location=location,
                    magnitude=magnitude,
                    event_time=event_time,
                )
            if not sd and not ed:
                sd, ed = parse_event_date_window(event_time)

        news = search_realtime_news(
            location=location,
            magnitude=magnitude,
            extra_terms=news_ex,
            start_date=sd,
            end_date=ed,
            china_domestic=region.is_domestic_china,
        )
    raw["news"] = news
    news_block = news.get("text") or str(news.get("error", "新闻检索无输出"))

    if "pager" in disabled:
        pager = {
            "ok": False,
            "disabled": True,
            "ablation": "pager",
            "text": "消融条件：未使用官方基准证据源。",
            "error": "ablation_disabled",
            "domestic_china": region.is_domestic_china,
        }
    elif region.is_domestic_china:
        pager = build_china_official_baseline(
            location=location,
            magnitude=magnitude,
            epicenter_lat=float(epicenter_lat),
            epicenter_lon=float(epicenter_lon),
            depth_km=depth_km,
            event_time=event_time,
            news=news,
        )
    else:
        pager = get_usgs_pager_summary(
            epicenter_lat=float(epicenter_lat),
            epicenter_lon=float(epicenter_lon),
            start_time_utc=f"{sd}T00:00:00Z" if sd else None,
            end_time_utc=f"{ed}T23:59:59Z" if ed else None,
            min_magnitude=float(magnitude - 0.5),
            max_radius_km=150.0,
        )
        pager["domestic_china"] = False
    raw["pager"] = pager
    pager_block = pager.get("text") or str(
        pager.get("error") or ("CENC 官方基准无输出" if region.is_domestic_china else "USGS/PAGER 无输出")
    )

    if not use_tri_checker:
        tri = {
            "ok": False,
            "disabled": True,
            "ablation": "tri_checker",
            "text": "消融条件：未执行三方对齐与置信度评估。",
            "error": "ablation_disabled",
        }
    else:
        physical = estimate_physical_constraint(
            magnitude=float(magnitude),
            depth_km=float(depth_km) if depth_km is not None else 10.0,
            lat=float(epicenter_lat),
            lon=float(epicenter_lon),
            region={"name": location, "is_domestic_china": region.is_domestic_china},
            claimed_damage=("" if "news" in disabled else news_block),
        )
        raw["physical_constraint"] = physical
        tri = run_tri_consistency_check(
            wiki_summary=wiki_block,
            building_summary=building_block,
            news_summary=news_block,
            pager_summary=pager_block,
            pager_meta=pager_meta_from_tool_output(pager),
            physical_constraint_summary=physical.get("physical_constraint_summary", ""),
            is_domestic_china=region.is_domestic_china,
        )
    raw["tri"] = tri
    tri_block = tri.get("text") or str(tri.get("error", "三方对齐未执行"))

    if raw_markdown:
        official_label = (
            "官方基准（CENC/国内通报）" if region.is_domestic_china else "官方基准（USGS/PAGER）"
        )
        md = f"""# 地震灾情研判简报（EQ-Agent SOP）

**事件**：{location}，M{magnitude}，震中 ({epicenter_lat}, {epicenter_lon})，分析半径 {radius_km} km
**区域路由**：{'国内专用' if region.is_domestic_china else '国际通用'}（{region.reason}）

## 历史对比（Step 1）

{wiki_block}

## 背景脆弱性（Step 2）

{building_block}

## 实时灾情研判（Step 3）

{news_block}

## {official_label}（Step 4）

{pager_block}

## 三方对齐与置信度（Step 5）

{tri_block}
"""
    else:
        md = format_sop_briefing(
            location=location,
            magnitude=magnitude,
            epicenter_lat=epicenter_lat,
            epicenter_lon=epicenter_lon,
            radius_km=radius_km,
            depth_km=depth_km,
            event_time=event_time,
            wiki=raw.get("wiki") or {},
            building=raw.get("building") or {},
            news=raw.get("news") or {},
            pager=raw.get("pager") or {},
            tri=raw.get("tri") or {},
            is_domestic_china=region.is_domestic_china,
        )
    return md, raw


run_sop = run_eq_pipeline
