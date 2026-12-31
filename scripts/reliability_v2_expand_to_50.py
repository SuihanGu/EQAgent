# -*- coding: utf-8 -*-
"""Expand the reliability_v2 Track A event set from 20 to 50 events.

Adds 18 domestic Chinese events and 12 international events to
evaluation/cases.json, then runs the deterministic evidence pipeline
(without tri-checker) to create eq_agent.md / eq_agent_meta.json for each
new event under evaluation/runs/live_20261217/<case_id>/.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eq_agent.pipeline import run_eq_pipeline  # noqa: E402

CASES_PATH = ROOT / "evaluation/cases.json"
RUN_DIR = ROOT / "evaluation/runs/live_20261217"

# 18 mainland China events; total domestic becomes 25 with the existing 7.
DOMESTIC = [
    {
        "id": "dingri_2025",
        "location": "西藏日喀则市定日县",
        "magnitude": 6.8,
        "lat": 28.50,
        "lon": 87.45,
        "depth_km": 10.0,
        "event_time": "2025-01-07 09:05（北京时间）",
        "news_extra": "2025年1月7日 西藏日喀则市定日县 6.8级地震",
        "news_start_date": "2025-01-06",
        "news_end_date": "2025-01-09",
        "radius_km": 100.0,
    },
    {
        "id": "wushi_2024",
        "location": "新疆阿克苏地区乌什县",
        "magnitude": 7.1,
        "lat": 41.26,
        "lon": 78.63,
        "depth_km": 22.0,
        "event_time": "2024-01-23 02:09（北京时间）",
        "news_extra": "2024年1月23日 新疆阿克苏地区乌什县 7.1级地震",
        "news_start_date": "2024-01-22",
        "news_end_date": "2024-01-25",
        "radius_km": 120.0,
    },
    {
        "id": "maerkang_2022",
        "location": "四川阿坝州马尔康市",
        "magnitude": 5.8,
        "lat": 32.37,
        "lon": 101.87,
        "depth_km": 10.0,
        "event_time": "2022-06-10 00:03（北京时间）",
        "news_extra": "2022年6月10日 四川阿坝州马尔康市 5.8级地震",
        "news_start_date": "2022-06-09",
        "news_end_date": "2022-06-12",
        "radius_km": 75.0,
    },
    {
        "id": "lushan_2022",
        "location": "四川雅安市芦山县",
        "magnitude": 6.1,
        "lat": 30.37,
        "lon": 102.94,
        "depth_km": 17.0,
        "event_time": "2022-06-01 17:00（北京时间）",
        "news_extra": "2022年6月1日 四川雅安市芦山县 6.1级地震",
        "news_start_date": "2022-05-31",
        "news_end_date": "2022-06-03",
        "radius_km": 75.0,
    },
    {
        "id": "qinghai_2022",
        "location": "青海海西州德令哈市",
        "magnitude": 5.7,
        "lat": 38.54,
        "lon": 97.29,
        "depth_km": 10.0,
        "event_time": "2022-03-26 00:21（北京时间）",
        "news_extra": "2022年3月26日 青海海西州德令哈市 5.7级地震",
        "news_start_date": "2022-03-25",
        "news_end_date": "2022-03-28",
        "radius_km": 75.0,
    },
    {
        "id": "maduo_2021",
        "location": "青海果洛州玛多县",
        "magnitude": 7.4,
        "lat": 34.59,
        "lon": 98.26,
        "depth_km": 17.0,
        "event_time": "2021-05-22 02:04（北京时间）",
        "news_extra": "2021年5月22日 青海果洛州玛多县 7.4级地震",
        "news_start_date": "2021-05-21",
        "news_end_date": "2021-05-25",
        "radius_km": 120.0,
    },
    {
        "id": "hotan_2020",
        "location": "新疆和田地区于田县",
        "magnitude": 6.4,
        "lat": 35.60,
        "lon": 82.45,
        "depth_km": 10.0,
        "event_time": "2020-06-26 05:05（北京时间）",
        "news_extra": "2020年6月26日 新疆和田地区于田县 6.4级地震",
        "news_start_date": "2020-06-25",
        "news_end_date": "2020-06-28",
        "radius_km": 100.0,
    },
    {
        "id": "jiashi_2020",
        "location": "新疆喀什地区伽师县",
        "magnitude": 6.4,
        "lat": 39.83,
        "lon": 77.13,
        "depth_km": 16.0,
        "event_time": "2020-01-19 21:27（北京时间）",
        "news_extra": "2020年1月19日 新疆喀什地区伽师县 6.4级地震",
        "news_start_date": "2020-01-18",
        "news_end_date": "2020-01-22",
        "radius_km": 100.0,
    },
    {
        "id": "changning_2019",
        "location": "四川宜宾市长宁县",
        "magnitude": 6.0,
        "lat": 28.34,
        "lon": 104.90,
        "depth_km": 16.0,
        "event_time": "2019-06-17 22:55（北京时间）",
        "news_extra": "2019年6月17日 四川宜宾市长宁县 6.0级地震",
        "news_start_date": "2019-06-16",
        "news_end_date": "2019-06-20",
        "radius_km": 75.0,
    },
    {
        "id": "mojiang_2018",
        "location": "云南普洱市墨江县",
        "magnitude": 5.9,
        "lat": 23.32,
        "lon": 101.56,
        "depth_km": 11.0,
        "event_time": "2018-09-08 10:31（北京时间）",
        "news_extra": "2018年9月8日 云南普洱市墨江县 5.9级地震",
        "news_start_date": "2018-09-07",
        "news_end_date": "2018-09-10",
        "radius_km": 75.0,
    },
    {
        "id": "jinghe_2017",
        "location": "新疆博尔塔拉州精河县",
        "magnitude": 6.6,
        "lat": 44.27,
        "lon": 82.89,
        "depth_km": 11.0,
        "event_time": "2017-08-09 07:27（北京时间）",
        "news_extra": "2017年8月9日 新疆博尔塔拉州精河县 6.6级地震",
        "news_start_date": "2017-08-08",
        "news_end_date": "2017-08-11",
        "radius_km": 100.0,
    },
    {
        "id": "shihezi_2016",
        "location": "新疆昌吉州呼图壁县",
        "magnitude": 6.2,
        "lat": 43.83,
        "lon": 86.35,
        "depth_km": 6.0,
        "event_time": "2016-12-08 13:15（北京时间）",
        "news_extra": "2016年12月8日 新疆昌吉州呼图壁县 6.2级地震",
        "news_start_date": "2016-12-07",
        "news_end_date": "2016-12-10",
        "radius_km": 80.0,
    },
    {
        "id": "zangguy_2015",
        "location": "新疆和田地区皮山县",
        "magnitude": 6.5,
        "lat": 37.47,
        "lon": 78.15,
        "depth_km": 10.0,
        "event_time": "2015-07-03 09:07（北京时间）",
        "news_extra": "2015年7月3日 新疆和田地区皮山县 6.5级地震",
        "news_start_date": "2015-07-02",
        "news_end_date": "2015-07-05",
        "radius_km": 80.0,
    },
    {
        "id": "ludian_2014",
        "location": "云南昭通市鲁甸县",
        "magnitude": 6.5,
        "lat": 27.11,
        "lon": 103.34,
        "depth_km": 12.0,
        "event_time": "2014-08-03 16:30（北京时间）",
        "news_extra": "2014年8月3日 云南昭通市鲁甸县 6.5级地震",
        "news_start_date": "2014-08-02",
        "news_end_date": "2014-08-06",
        "radius_km": 80.0,
    },
    {
        "id": "jinggu_2014",
        "location": "云南普洱市景谷县",
        "magnitude": 6.6,
        "lat": 23.37,
        "lon": 100.46,
        "depth_km": 10.0,
        "event_time": "2014-10-07 21:49（北京时间）",
        "news_extra": "2014年10月7日 云南普洱市景谷县 6.6级地震",
        "news_start_date": "2014-10-06",
        "news_end_date": "2014-10-09",
        "radius_km": 80.0,
    },
    {
        "id": "lushan_2013",
        "location": "四川雅安市芦山县",
        "magnitude": 7.0,
        "lat": 30.31,
        "lon": 103.00,
        "depth_km": 13.0,
        "event_time": "2013-04-20 08:02（北京时间）",
        "news_extra": "2013年4月20日 四川雅安市芦山县 7.0级地震",
        "news_start_date": "2013-04-19",
        "news_end_date": "2013-04-23",
        "radius_km": 80.0,
    },
    {
        "id": "minxian_2013",
        "location": "甘肃定西市岷县",
        "magnitude": 6.6,
        "lat": 34.51,
        "lon": 104.20,
        "depth_km": 20.0,
        "event_time": "2013-07-22 07:45（北京时间）",
        "news_extra": "2013年7月22日 甘肃定西市岷县 6.6级地震",
        "news_start_date": "2013-07-21",
        "news_end_date": "2013-07-25",
        "radius_km": 80.0,
    },
    {
        "id": "xinyuan_2012",
        "location": "新疆伊犁州新源县",
        "magnitude": 6.6,
        "lat": 43.43,
        "lon": 84.78,
        "depth_km": 7.0,
        "event_time": "2012-06-30 05:07（北京时间）",
        "news_extra": "2012年6月30日 新疆伊犁州新源县 6.6级地震",
        "news_start_date": "2012-06-29",
        "news_end_date": "2012-07-02",
        "radius_km": 80.0,
    },
]

# 12 international events; total international becomes 25 with the existing 13.
INTERNATIONAL = [
    {
        "id": "tohoku_2011",
        "location": "日本本州东海岸附近海域",
        "magnitude": 9.0,
        "lat": 38.30,
        "lon": 142.37,
        "depth_km": 20.0,
        "event_time": "2011-03-11 13:46（北京时间）",
        "country_hint": "Japan",
        "news_extra": "2011 Tohoku Japan earthquake tsunami M9.0",
        "news_start_date": "2011-03-10",
        "news_end_date": "2011-03-14",
        "radius_km": 150.0,
    },
    {
        "id": "sumatra_2004",
        "location": "印度尼西亚苏门答腊岛西北近海",
        "magnitude": 9.1,
        "lat": 3.30,
        "lon": 95.98,
        "depth_km": 30.0,
        "event_time": "2004-12-26 08:58（北京时间）",
        "country_hint": "Indonesia",
        "news_extra": "2004 Sumatra Andaman earthquake tsunami M9.1",
        "news_start_date": "2004-12-25",
        "news_end_date": "2004-12-29",
        "radius_km": 150.0,
    },
    {
        "id": "chile_2010",
        "location": "智利马乌莱大区近海",
        "magnitude": 8.8,
        "lat": -36.12,
        "lon": -72.90,
        "depth_km": 22.9,
        "event_time": "2010-02-27 14:34（北京时间）",
        "country_hint": "Chile",
        "news_extra": "2010 Maule Chile earthquake M8.8 tsunami",
        "news_start_date": "2010-02-26",
        "news_end_date": "2010-03-02",
        "radius_km": 150.0,
    },
    {
        "id": "ecuador_2016",
        "location": "厄瓜多尔佩德纳莱斯附近",
        "magnitude": 7.8,
        "lat": 0.38,
        "lon": -79.92,
        "depth_km": 20.6,
        "event_time": "2016-04-17 07:58（北京时间）",
        "country_hint": "Ecuador",
        "news_extra": "2016 Ecuador Pedernales earthquake M7.8",
        "news_start_date": "2016-04-16",
        "news_end_date": "2016-04-19",
        "radius_km": 120.0,
    },
    {
        "id": "mexico_2017",
        "location": "墨西哥普埃布拉州",
        "magnitude": 7.1,
        "lat": 18.55,
        "lon": -98.49,
        "depth_km": 48.0,
        "event_time": "2017-09-20 02:14（北京时间）",
        "country_hint": "Mexico",
        "news_extra": "2017 Mexico Puebla earthquake M7.1",
        "news_start_date": "2017-09-19",
        "news_end_date": "2017-09-22",
        "radius_km": 100.0,
    },
    {
        "id": "newzealand_2016",
        "location": "新西兰南岛凯库拉附近",
        "magnitude": 7.8,
        "lat": -42.74,
        "lon": 173.05,
        "depth_km": 15.1,
        "event_time": "2016-11-13 19:02（北京时间）",
        "country_hint": "New Zealand",
        "news_extra": "2016 Kaikoura New Zealand earthquake M7.8",
        "news_start_date": "2016-11-12",
        "news_end_date": "2016-11-16",
        "radius_km": 120.0,
    },
    {
        "id": "alaska_2018",
        "location": "美国阿拉斯加州安克雷奇附近",
        "magnitude": 7.1,
        "lat": 61.35,
        "lon": -149.96,
        "depth_km": 46.7,
        "event_time": "2018-11-30 01:29（北京时间）",
        "country_hint": "USA",
        "news_extra": "2018 Anchorage Alaska earthquake M7.1",
        "news_start_date": "2018-11-29",
        "news_end_date": "2018-12-02",
        "radius_km": 100.0,
    },
    {
        "id": "albania_2019",
        "location": "阿尔巴尼亚都拉斯附近",
        "magnitude": 6.4,
        "lat": 41.51,
        "lon": 19.53,
        "depth_km": 22.0,
        "event_time": "2019-11-26 04:54（北京时间）",
        "country_hint": "Albania",
        "news_extra": "2019 Albania Durres earthquake M6.4",
        "news_start_date": "2019-11-25",
        "news_end_date": "2019-11-28",
        "radius_km": 80.0,
    },
    {
        "id": "croatia_2020",
        "location": "克罗地亚佩特里尼亚附近",
        "magnitude": 6.4,
        "lat": 45.42,
        "lon": 16.26,
        "depth_km": 10.0,
        "event_time": "2020-12-29 20:19（北京时间）",
        "country_hint": "Croatia",
        "news_extra": "2020 Petrinja Croatia earthquake M6.4",
        "news_start_date": "2020-12-28",
        "news_end_date": "2020-12-31",
        "radius_km": 80.0,
    },
    {
        "id": "mexico_2021",
        "location": "墨西哥格雷罗州阿卡普尔科附近",
        "magnitude": 7.0,
        "lat": 16.85,
        "lon": -99.82,
        "depth_km": 20.0,
        "event_time": "2021-09-08 09:47（北京时间）",
        "country_hint": "Mexico",
        "news_extra": "2021 Acapulco Mexico earthquake M7.0",
        "news_start_date": "2021-09-07",
        "news_end_date": "2021-09-10",
        "radius_km": 100.0,
    },
    {
        "id": "mexico_2022",
        "location": "墨西哥米却肯州",
        "magnitude": 7.6,
        "lat": 18.46,
        "lon": -102.96,
        "depth_km": 26.9,
        "event_time": "2022-09-20 02:05（北京时间）",
        "country_hint": "Mexico",
        "news_extra": "2022 Mexico Michoacan earthquake M7.6",
        "news_start_date": "2022-09-19",
        "news_end_date": "2022-09-22",
        "radius_km": 120.0,
    },
    {
        "id": "myanmar_2025",
        "location": "缅甸曼德勒省",
        "magnitude": 7.7,
        "lat": 22.01,
        "lon": 95.94,
        "depth_km": 10.0,
        "event_time": "2025-03-28 14:20（北京时间）",
        "country_hint": "Myanmar",
        "news_extra": "2025 Myanmar Mandalay earthquake M7.7",
        "news_start_date": "2025-03-27",
        "news_end_date": "2025-03-31",
        "radius_km": 120.0,
    },
]


def _case_entry(item: dict, template: dict, idx: int, *, domestic: bool) -> dict:
    event = {
        "location": item["location"],
        "magnitude": item["magnitude"],
        "lat": item["lat"],
        "lon": item["lon"],
        "depth_km": item["depth_km"],
        "event_time": item["event_time"],
    }
    pipeline = {
        "radius_km": item["radius_km"],
        "wiki_mode": "china" if domestic else "global",
        "country_hint": item.get("country_hint", ""),
        "building_source": "local",
        "news_extra": item["news_extra"],
        "news_start_date": item["news_start_date"],
        "news_end_date": item["news_end_date"],
    }
    return {
        "id": item["id"],
        "name": f"{item['location']} M{item['magnitude']}",
        "subtitle": f"{item['event_time']} · {item['location']}",
        "event": event,
        "pipeline": pipeline,
        "profile": "可靠性 v2 Stage 2 扩展事件",
        "generated_baselines": copy.deepcopy(template.get("generated_baselines") or []),
        "temporal_mode": "retrospective",
    }


def _ensure_case(item: dict, template: dict, idx: int) -> dict:
    domestic = item["id"] in {x["id"] for x in DOMESTIC}
    return _case_entry(item, template, idx, domestic=domestic)


def _run_evidence(case: dict) -> tuple[str, dict]:
    event = case["event"]
    pl = case["pipeline"]
    t0 = time.time()
    md, raw = run_eq_pipeline(
        location=event["location"],
        magnitude=float(event["magnitude"]),
        epicenter_lat=float(event["lat"]),
        epicenter_lon=float(event["lon"]),
        radius_km=float(pl["radius_km"]),
        wiki_mode=pl.get("wiki_mode", "china"),
        country_hint=pl.get("country_hint", ""),
        building_source=pl.get("building_source", "local"),
        news_extra=pl.get("news_extra", ""),
        news_start_date=pl.get("news_start_date"),
        news_end_date=pl.get("news_end_date"),
        depth_km=float(event.get("depth_km") or 10.0),
        event_time=event.get("event_time", ""),
        use_tri_checker=False,
        wiki_use_llm_notes=False,
    )
    meta = {
        "ran_at": datetime.now().isoformat(timespec="seconds"),
        "elapsed_s": round(time.time() - t0, 2),
        "raw": raw,
    }
    return md, meta


def main() -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--skip-evidence", action="store_true")
    ap.add_argument("--only", default="", help="comma-separated new case ids")
    args = ap.parse_args()

    payload = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    cases = payload.get("cases") or []
    existing_ids = {c["id"] for c in cases}
    template = cases[0] if cases else {}
    new_items = DOMESTIC + INTERNATIONAL
    if args.only.strip():
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        new_items = [x for x in new_items if x["id"] in wanted]

    added = 0
    for item in new_items:
        if item["id"] in existing_ids:
            continue
        cases.append(_ensure_case(item, template, len(cases)))
        existing_ids.add(item["id"])
        added += 1
    payload["cases"] = cases
    payload["note"] = payload.get("note") or ""
    CASES_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[cases] total={len(cases)} added={added}", flush=True)

    if args.skip_evidence:
        return 0

    to_run = [c for c in cases if c["id"] in {x["id"] for x in new_items}]
    pending = [c for c in to_run if not (RUN_DIR / c["id"] / "eq_agent.md").is_file() or not (RUN_DIR / c["id"] / "eq_agent_meta.json").is_file()]
    print(f"[evidence] new_cases={len(to_run)} pending={len(pending)}", flush=True)

    def work(case):
        t0 = time.time()
        md, meta = _run_evidence(case)
        d = RUN_DIR / case["id"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "eq_agent.md").write_text(md, encoding="utf-8")
        (d / "eq_agent_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        return case["id"], time.time() - t0

    failures = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = {ex.submit(work, c): c for c in pending}
        for i, fut in enumerate(as_completed(futs), 1):
            c = futs[fut]
            try:
                cid, elapsed = fut.result()
                print(f"  [{i}/{len(pending)}] {cid} done {elapsed:.1f}s", flush=True)
            except Exception as exc:  # noqa: BLE001
                failures.append((c["id"], f"{type(exc).__name__}: {exc}"))
                print(f"  [{i}/{len(pending)}] {c['id']} FAIL {type(exc).__name__}: {exc}", flush=True)
    if failures:
        print(json.dumps({"failures": failures}, ensure_ascii=False, indent=2), flush=True)
        return 1
    print("[OK] evidence complete", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
