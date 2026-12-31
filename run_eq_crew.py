"""Crew 统一入口：默认走确定性 pipeline（与 run_sop 一致）；--autonomous 启用 CrewAI。

参数与 run_sop.py 共用同一套定义（sop_cli.build_arg_parser），额外支持：
  --autonomous       使用 CrewAI 自主调工具（默认：确定性 pipeline）
  --scenario-title   演练情景标题（写入 CrewAI 任务）
  --quiet            关闭 CrewAI 过程日志

用法：
  python run_eq_crew.py                          # 默认南澳 M5.0（国内）
  python run_eq_crew.py --autonomous             # CrewAI 自主编排
  python run_eq_crew.py -o results/nanao.md
"""

from __future__ import annotations

import os
import sys

from dotenv import load_dotenv

from eq_agent.console import configure_stdio
from eq_agent.crew_runner import run_eq_briefing
from eq_agent.presets import SCENARIO_NANAO_20231023
from eq_agent.sop_cli import build_arg_parser, pipeline_kwargs_from_args


def main() -> None:
    configure_stdio()
    os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
    load_dotenv()

    d = SCENARIO_NANAO_20231023
    p = build_arg_parser(
        defaults={
            "location": d["location"],
            "magnitude": d["magnitude"],
            "lat": d["lat"],
            "lon": d["lon"],
            "radius": d["radius_km"],
            "depth_km": d["depth_km"],
            "scenario_title": d["title"],
            "news_extra": d["news_extra_terms"],
            "news_start": d["news_start_date"],
            "news_end": d["news_end_date"],
        },
        include_crew_flags=True,
    )
    args = p.parse_args()

    if args.quiet:
        os.environ["EQ_CREW_VERBOSE"] = "0"

    kw = pipeline_kwargs_from_args(args)
    text, _ = run_eq_briefing(
        autonomous=args.autonomous,
        scenario_text=args.scenario_title or str(d["title"]),
        location=kw["location"],
        magnitude=kw["magnitude"],
        lat=kw["epicenter_lat"],
        lon=kw["epicenter_lon"],
        radius=kw["radius_km"],
        depth_km=kw["depth_km"],
        event_time=kw["event_time"],
        news_extra_terms=kw["news_extra"],
        news_start_date=kw["news_start_date"] or "",
        news_end_date=kw["news_end_date"] or "",
        building_data_source=kw["building_source"],
        wiki_mode=kw["wiki_mode"],
        country_hint=kw["country_hint"],
        wiki_stub_for_tri=kw["wiki_summary_override"] if kw["wiki_mode"] == "stub" else "",
        wiki_use_llm_notes=kw["wiki_use_llm_notes"],
        gem_auto_fetch=kw["gem_auto_fetch"],
        gem_country=kw["gem_country"],
        raw_markdown=kw["raw_markdown"],
        verbose=not args.quiet,
    )

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
        print(f"[已写入] {args.output.resolve()}", file=sys.stderr)
    print(text)


if __name__ == "__main__":
    main()
