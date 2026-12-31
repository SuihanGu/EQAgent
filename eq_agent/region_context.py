"""区域上下文：自动识别国内地震并生成 pipeline 路由参数。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from eq_agent.geo_aliases import (
    CHINA_LOCATION_MARKERS as _CHINA_LOCATION_MARKERS,
    is_overseas_location,
)

# 中国大陆及邻区近似外包矩形（WGS84）
_CHINA_LAT = (18.0, 54.5)
_CHINA_LON = (73.0, 135.5)

# Tavily 国内权威源（优先检索）
CHINA_NEWS_INCLUDE_DOMAINS = (
    "news.cn",
    "xinhuanet.com",
    "chinanews.com.cn",
    "cctv.com",
    "people.com.cn",
    "ceic.ac.cn",
    "gov.cn",
    "chinadaily.com.cn",
    "thepaper.cn",
)


@dataclass(frozen=True)
class RegionProfile:
    """pipeline 路由用区域画像。"""

    is_domestic_china: bool
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"is_domestic_china": self.is_domestic_china, "reason": self.reason}


def is_domestic_china(
    *,
    epicenter_lat: float,
    epicenter_lon: float,
    location: str = "",
    wiki_mode: str = "china",
) -> RegionProfile:
    """根据坐标与地名判断是否为国内（中国大陆）地震事件。"""
    mode = (wiki_mode or "").strip().lower()
    if mode == "global":
        return RegionProfile(False, "wiki_mode=global")
    if mode == "stub":
        if is_overseas_location(location):
            return RegionProfile(False, "stub+海外地名")
        if any(m in location for m in _CHINA_LOCATION_MARKERS):
            return RegionProfile(True, "stub+国内地名")

    loc = (location or "").strip()
    if is_overseas_location(loc):
        return RegionProfile(False, "地名含海外标识")

    lat_ok = _CHINA_LAT[0] <= epicenter_lat <= _CHINA_LAT[1]
    lon_ok = _CHINA_LON[0] <= epicenter_lon <= _CHINA_LON[1]
    if lat_ok and lon_ok:
        return RegionProfile(True, "坐标位于中国范围")

    if any(m in loc for m in _CHINA_LOCATION_MARKERS):
        return RegionProfile(True, "地名含国内省份/地区")

    return RegionProfile(False, "默认海外/未识别")


def parse_event_date_window(event_time: str) -> tuple[str | None, str | None]:
    """从发震时间描述解析 Tavily 日期窗（YYYY-MM-DD），默认 ±1 天。"""
    s = (event_time or "").strip()
    if not s:
        return None, None

    m = re.search(r"(20\d{2})[-/年](\d{1,2})[-/月](\d{1,2})", s)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            mid = date(y, mo, d)
            return (mid - timedelta(days=1)).isoformat(), (mid + timedelta(days=1)).isoformat()
        except ValueError:
            pass

    m = re.search(r"(20\d{2})年(\d{1,2})月(?:(\d{1,2})日)?", s)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        d = m.group(3)
        if d:
            try:
                mid = date(y, mo, int(d))
                return (mid - timedelta(days=1)).isoformat(), (mid + timedelta(days=1)).isoformat()
            except ValueError:
                pass
        from calendar import monthrange

        last = monthrange(y, mo)[1]
        return f"{y}-{mo:02d}-01", f"{y}-{mo:02d}-{last:02d}"

    return None, None


def build_china_news_extra(
    *,
    location: str,
    magnitude: float,
    event_time: str = "",
) -> str:
    """为国内地震自动生成 Tavily 附加检索词。"""
    parts = [
        "中国地震台网",
        "CENC",
        location.strip(),
        f"M{magnitude}",
        f"{magnitude}级",
        "地震",
    ]
    if event_time.strip():
        parts.append(event_time.strip())
    return " ".join(p for p in parts if p)


def china_official_baseline_text(*, location: str, magnitude: float, event_time: str = "") -> str:
    """国内事件官方基准占位（替代 USGS/PAGER）。"""
    time_part = f"，发震时间 {event_time}" if event_time.strip() else ""
    return (
        f"本事件位于中国境内（{location}，M{magnitude}{time_part}）。\n"
        "国内正式测定与应急通报以中国地震台网（CENC）、中国地震局及地方政府发布为准；"
        "USGS/PAGER 通常不适用于或未及时覆盖国内陆地事件，不作为本简报官方基准主源。\n"
        "请结合实时新闻中的新华社、央视新闻、台网通稿及应急管理部通报进行研判。"
    )
