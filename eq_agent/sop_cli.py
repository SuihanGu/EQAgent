"""SOP 命令行：参数定义与 pipeline 入参构造（run_sop / run_eq_crew 共用）。"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from eq_agent.pipeline import RIDGECREST_WIKI_STUB, run_eq_pipeline
from eq_agent.presets import RidgecrestM71Preset


def build_arg_parser(
    *,
    defaults: dict[str, Any] | None = None,
    include_crew_flags: bool = False,
) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="EQ-Agent 确定性 pipeline（维基→建筑→新闻→PAGER→对齐）",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--location", default="云南", help="省份/地区关键词")
    p.add_argument("--magnitude", type=float, default=6.0, help="震级 M")
    p.add_argument("--lat", type=float, default=23.4, help="震中纬度（WGS84）")
    p.add_argument("--lon", type=float, default=116.65, help="震中经度（WGS84）")
    p.add_argument("--radius", type=float, default=15.0, help="建筑统计半径（km）")
    p.add_argument("--depth-km", "--depth", dest="depth_km", type=float, default=None, help="震源深度（km）")
    p.add_argument("--event-time", default="", help="发震时间描述")
    p.add_argument(
        "--wiki-mode",
        choices=("china", "global", "stub"),
        default="china",
        help="china=中国列表；global=国家列表（需 country-hint）；stub=固定背景",
    )
    p.add_argument(
        "--country-hint",
        default="",
        help="wiki-mode=global 或 GEM 拉取时的国家名（如 Philippines/Chile）",
    )
    p.add_argument("--no-wiki-llm", action="store_true", help="维基 Notes 不做 LLM 摘要")
    p.add_argument("--wiki-summary-override", default="", help="wiki-mode=stub 时的背景段落")
    p.add_argument(
        "--skip-china-wiki",
        action="store_true",
        help="兼容旧参数：等效 --wiki-mode stub",
    )
    p.add_argument(
        "--building-source",
        choices=("local", "gem", "osm", "auto"),
        default="local",
        help="local/gem/osm/auto（auto=GEM 失败则 OSM）",
    )
    p.add_argument("--gem-auto-fetch", action="store_true", help="自动拉取 GEM CSV")
    p.add_argument("--gem-tag", default="", help="GEM release tag")
    p.add_argument("--gem-country", default="", help="GEM 国家目录名")
    p.add_argument("--news-extra", default="", help="附加新闻检索词")
    p.add_argument("--news-start", default="", help="Tavily start_date（YYYY-MM-DD）")
    p.add_argument("--news-end", default="", help="Tavily end_date（YYYY-MM-DD）")
    p.add_argument(
        "--ridgecrest-m71",
        action="store_true",
        help="Ridgecrest M7.1 回溯预设（覆盖 location/震级/新闻时间窗等）",
    )
    p.add_argument("--raw-markdown", action="store_true", help="Step 编号原始输出")
    p.add_argument(
        "-o",
        "--output",
        "--output-md",
        dest="output",
        type=Path,
        default=None,
        help="写入 Markdown 文件",
    )
    if include_crew_flags:
        p.add_argument("--scenario-title", default="", help="演练情景标题（写入 CrewAI 任务）")
        p.add_argument(
            "--autonomous",
            action="store_true",
            help="使用 CrewAI 自主调工具（默认：确定性 pipeline）",
        )
        p.add_argument("--quiet", action="store_true", help="关闭 CrewAI 过程日志")
    if defaults:
        p.set_defaults(**defaults)
    return p


def _resolve_wiki_mode(args: argparse.Namespace) -> str:
    if args.skip_china_wiki or args.ridgecrest_m71:
        return "stub"
    return str(args.wiki_mode).strip().lower()


def pipeline_kwargs_from_args(args: argparse.Namespace) -> dict[str, Any]:
    """将 argparse 命名空间转为 run_eq_pipeline 关键字参数。"""
    wiki_mode = _resolve_wiki_mode(args)

    loc = args.location.strip()
    mag = float(args.magnitude)
    elat, elon = float(args.lat), float(args.lon)
    r_km = float(args.radius)
    bsrc = str(args.building_source).strip().lower()
    news_ex = args.news_extra.strip()
    news_sd = args.news_start.strip() or None
    news_ed = args.news_end.strip() or None
    wiki_override = args.wiki_summary_override.strip()

    if args.ridgecrest_m71:
        rc = RidgecrestM71Preset()
        loc, mag, elat, elon, r_km = rc.location, rc.magnitude, rc.lat, rc.lon, rc.radius_km
        wiki_mode, bsrc = rc.wiki_mode, rc.building_source
        news_ex = news_ex or rc.news_extra
        news_sd, news_ed = rc.news_start, rc.news_end

    # 海外 global 模式：未指定建筑源时默认 auto（GEM→OSM）
    country = (args.country_hint or args.gem_country or "").strip()
    if wiki_mode == "global" and bsrc == "local" and country:
        bsrc = "auto"


    return {
        "location": loc,
        "magnitude": mag,
        "epicenter_lat": elat,
        "epicenter_lon": elon,
        "radius_km": r_km,
        "wiki_use_llm_notes": not args.no_wiki_llm,
        "news_extra": news_ex,
        "news_start_date": news_sd,
        "news_end_date": news_ed,
        "building_source": bsrc,
        "wiki_mode": wiki_mode,
        "wiki_summary_override": wiki_override or RIDGECREST_WIKI_STUB,
        "country_hint": args.country_hint.strip(),
        "gem_auto_fetch": bool(args.gem_auto_fetch),
        "gem_tag": args.gem_tag.strip() or None,
        "gem_country": args.gem_country.strip(),
        "depth_km": args.depth_km,
        "event_time": args.event_time.strip(),
        "raw_markdown": bool(args.raw_markdown),
    }


def run_sop_from_args(args: argparse.Namespace) -> tuple[str, dict[str, Any]]:
    return run_eq_pipeline(**pipeline_kwargs_from_args(args))
