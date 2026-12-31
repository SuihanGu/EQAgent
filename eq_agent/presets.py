"""内置事件场景预设（CLI 与脚本共用）。"""

from __future__ import annotations

from dataclasses import dataclass

SCENARIO_NANAO_20231023: dict[str, object] = {
    "title": "2023年10月23日03时20分广东汕头市南澳县海域M5.0级地震",
    "location": "汕头南澳海域",
    "magnitude": 5.0,
    "lat": 23.32,
    "lon": 117.39,
    "depth_km": 10.0,
    "radius_km": 75.0,
    "news_extra_terms": "2023年10月23日 广东汕头南澳县海域",
    "news_start_date": "2023-10-22",
    "news_end_date": "2023-10-25",
}


@dataclass(frozen=True)
class RidgecrestM71Preset:
    location: str = "Ridgecrest California"
    magnitude: float = 7.1
    lat: float = 35.7695
    lon: float = -117.599
    radius_km: float = 22.0
    wiki_mode: str = "stub"
    building_source: str = "osm"
    news_extra: str = "2019 Ridgecrest earthquake July 5 California damage"
    news_start: str = "2019-07-04"
    news_end: str = "2019-07-10"
