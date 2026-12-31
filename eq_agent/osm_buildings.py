"""震中周边 OpenStreetMap 建筑要素（Overpass）：用于无本地 CSV 时的脆弱性背景。"""

from __future__ import annotations

import math
import os
import time
from collections import Counter
from typing import Any

import requests


def _bbox_around(lat: float, lon: float, radius_km: float) -> tuple[float, float, float, float]:
    """(south, west, north, east)，WGS84。"""
    dlat = radius_km / 111.0
    cos_lat = math.cos(math.radians(lat))
    cos_lat = max(cos_lat, 0.2)
    dlon = radius_km / (111.0 * cos_lat)
    return (lat - dlat, lon - dlon, lat + dlat, lon + dlon)


def _overpass_building_query(south: float, west: float, north: float, east: float, *, overpass_timeout_s: int) -> str:
    # Overpass 的 [timeout:..] 是服务端执行超时；过大更容易触发公共实例 504/排队失败
    ot = max(25, min(int(overpass_timeout_s), 180))
    return f"""[out:json][timeout:{ot}];
(
  way["building"]({south},{west},{north},{east});
  relation["building"]({south},{west},{north},{east});
);
out center tags;
"""


def _summarize_osm(data: dict[str, Any]) -> dict[str, Any]:
    elements = data.get("elements") or []
    n = len(elements)
    building_vals = Counter()
    materials = Counter()
    levels_known = 0
    level_sum = 0.0
    for el in elements:
        tags = el.get("tags") or {}
        b = tags.get("building") or "yes"
        building_vals[str(b)] += 1
        m = tags.get("building:material")
        if m:
            materials[str(m)] += 1
        lv = tags.get("building:levels")
        if lv:
            try:
                level_sum += float(str(lv).replace(",", ".").split("-")[0])
                levels_known += 1
            except ValueError:
                pass
    avg_levels = (level_sum / levels_known) if levels_known else None
    top_b = building_vals.most_common(20)
    top_m = materials.most_common(12)
    pct: dict[str, float] = {}
    if n:
        for k, c in building_vals.items():
            pct[k] = round(100.0 * c / n, 2)
    lines = [
        f"OpenStreetMap 建筑要素（way/relation，center+tags）共 {n} 个，"
        f"查询圆半径内 building=* 标签占比见下。",
    ]
    if top_b:
        lines.append("building 标签 Top：" + "，".join(f"{k} {v}（{pct.get(k, 0)}%）" for k, v in top_b[:12]))
    if top_m:
        lines.append(
            "building:material Top：" + "，".join(f"{k}({v})" for k, v in top_m[:8])
        )
    if levels_known:
        lines.append(f"含 building:levels 的要素 {levels_known} 个，层数均值(近似) {avg_levels:.2f}。")
    lines.append(
        "说明：OSM 为众包数据，覆盖与标签完整度因地而异；"
        "宜与新闻报道中的破坏描述对照叙事一致性，而非直接等同工程调查。"
    )
    text = "\n".join(lines)
    return {
        "element_count": n,
        "building_counts": dict(building_vals),
        "building_percentages": pct,
        "building_tag_top": top_b,
        "building_material_top": top_m,
        "building_levels_tagged": levels_known,
        "building_levels_mean": avg_levels,
        "text": text,
    }


def get_osm_building_data(
    *,
    epicenter_lat: float,
    epicenter_lon: float,
    radius_km: float = 15.0,
    overpass_url: str | None = None,
    timeout: int = 180,
    max_retries: int | None = None,
    exec_timeout_s: int | None = None,
) -> dict[str, Any]:
    """
    以震中为圆心、``radius_km`` 为半径作 bbox，经 Overpass 拉取 ``building=*`` 的 way/relation。

    环境变量：
    - ``EQ_OVERPASS_URL``：优先使用的 Overpass 终端（单个 URL）
    - ``EQ_OVERPASS_URLS``：逗号分隔的候选列表（会按顺序依次尝试；适合公共实例不稳定时）
    - ``EQ_OVERPASS_RETRIES``：每个终端的重试次数（默认 2）
    - ``EQ_OVERPASS_BACKOFF_S``：重试退避秒数（默认 1.0）
    - ``EQ_OVERPASS_EXEC_TIMEOUT_S``：Overpass 服务端执行超时（默认 120）

    也可通过 ``max_retries`` / ``exec_timeout_s`` 显式覆盖（优先于环境变量）。
    """
    def _parse_urls(raw: str) -> list[str]:
        parts = [p.strip().rstrip("/") for p in raw.replace(";", ",").split(",")]
        return [p for p in parts if p.startswith("http")]

    primary = (overpass_url or os.getenv("EQ_OVERPASS_URL", "").strip() or "").strip()
    multi = os.getenv("EQ_OVERPASS_URLS", "").strip()
    defaults = [
        "https://overpass.openstreetmap.fr/api/interpreter",
        "https://overpass-api.de/api/interpreter",
        "https://overpass.kumi.systems/api/interpreter",
        "https://overpass.openstreetmap.ru/cgi/interpreter",
    ]
    urls: list[str] = []
    if primary:
        urls.append(primary)
    if multi:
        urls.extend(_parse_urls(multi))
    for u in defaults:
        if u not in urls:
            urls.append(u)

    if max_retries is None:
        retries = int(os.getenv("EQ_OVERPASS_RETRIES", "2").strip() or "2")
    else:
        retries = int(max_retries)
    retries = max(0, min(retries, 5))
    backoff = float(os.getenv("EQ_OVERPASS_BACKOFF_S", "1.0").strip() or "1.0")
    backoff = max(0.0, min(backoff, 10.0))

    if exec_timeout_s is None:
        overpass_exec_timeout = int(os.getenv("EQ_OVERPASS_EXEC_TIMEOUT_S", "120").strip() or "120")
    else:
        overpass_exec_timeout = int(exec_timeout_s)
    overpass_exec_timeout = max(25, min(overpass_exec_timeout, 180))

    south, west, north, east = _bbox_around(
        float(epicenter_lat), float(epicenter_lon), float(radius_km)
    )
    q = _overpass_building_query(south, west, north, east, overpass_timeout_s=overpass_exec_timeout)

    last_err = ""
    tried: list[dict[str, Any]] = []
    for url in urls:
        for attempt in range(retries + 1):
            try:
                r = requests.post(
                    url,
                    data=q.encode("utf-8"),
                    headers={
                        "Content-Type": "text/plain; charset=utf-8",
                        "User-Agent": os.getenv("EQ_OVERPASS_USER_AGENT", "EQ-Agent-research/1.0"),
                    },
                    timeout=timeout,
                )
                r.raise_for_status()
                raw = r.json()
                summ = _summarize_osm(raw)
                return {
                    "ok": True,
                    "text": summ["text"],
                    "n": summ["element_count"],
                    "counts": summ["building_counts"],
                    "percentages": summ["building_percentages"],
                    "building_tag_top": summ["building_tag_top"],
                    "building_material_top": summ["building_material_top"],
                    "building_levels_tagged": summ["building_levels_tagged"],
                    "building_levels_mean": summ["building_levels_mean"],
                    "bbox": {"south": south, "west": west, "north": north, "east": east},
                    "overpass_url": url,
                    "overpass_tried": tried + [{"url": url, "attempt": attempt, "ok": True}],
                    "source": "openstreetmap_overpass",
                }
            except requests.RequestException as e:
                last_err = f"{e}"
                tried.append({"url": url, "attempt": attempt, "ok": False, "error": last_err})
                if attempt < retries and backoff:
                    time.sleep(backoff * (attempt + 1))
            except ValueError as e:
                last_err = f"Overpass 响应非 JSON：{e}"
                tried.append({"url": url, "attempt": attempt, "ok": False, "error": last_err})
                break

    return {
        "ok": False,
        "error": f"Overpass 请求失败（已尝试 {len(urls)} 个终端，每终端最多 {retries} 次重试）：{last_err}",
        "text": "",
        "n": 0,
        "bbox": {"south": south, "west": west, "north": north, "east": east},
        "overpass_tried": tried,
    }
